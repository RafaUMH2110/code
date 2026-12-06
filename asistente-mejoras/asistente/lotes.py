"""
API por lotes de Anthropic (Message Batches): consultas más baratas pero NO inmediatas.

Qué es y qué no es
------------------
Un lote se envía, se procesa en los servidores (casi siempre en menos de una hora, como
máximo 24) y se recoge después. A cambio, cuesta la mitad que una llamada normal.

Como el resultado no llega al momento, aquí NO hay bucle de herramientas: el modelo no
puede «mirar un fichero y seguir». Por eso un lote es un único envío cuyo mensaje lleva
dentro todo el material (documentos de `docs/` y código de `codigo/`) y cuya respuesta
es de solo lectura: análisis, revisiones, propuestas. Aplicar los cambios se hace después,
en una sesión normal.

Flujo
-----
    enviar()    arma el mensaje, enseña qué lleva y cuánto costaría, y lo manda;
    consultar() dice en qué estado está (en curso, terminado…);
    esperar()   consulta cada cierto tiempo hasta que termina;
    recoger()   descarga la respuesta, anota el coste (con el 50 % de descuento),
                la guarda y la exporta a Markdown;
    listar() / cancelar() / ultimo_id()   gestión de los lotes enviados.

Cada lote deja una carpeta `lotes/<id>/` con `lote.json` (datos y estado), `mensaje.md`
(exactamente lo que se envió) y, al recogerlo, `respuesta.md`. Así se puede recoger desde
otra sesión o desde otro terminal.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from fnmatch import fnmatch
from pathlib import Path
from typing import TYPE_CHECKING, Any

import anthropic

from .cliente import ErrorDeApi
from .costes import DESCUENTO_LOTES, PRECIOS, SUFIJO_LOTES, Contador, Uso
from .exportar import ExportadorMarkdown
from .raices import CODIGO
from .registro import Registro
from .terminal import Terminal

if TYPE_CHECKING:  # solo para los tipos: evita un ciclo de importaciones
    from .agente import Agente

# Identificador de la única petición de cada lote.
ID_PETICION = "consulta-1"
# Aproximación para estimar tokens a partir de caracteres (código y español mezclados).
CARACTERES_POR_TOKEN = 3.5

# Lo que se pide con «/lote» o «--lote» sin texto: el análisis, sin herramientas.
PETICION_ANALISIS_LOTE = (
    "Analiza los documentos de mejoras («docs/») frente al código actual («codigo/»), que tienes completo "
    "más abajo. Comprueba en el código qué de lo que dicen los documentos ya está hecho y qué falta, y "
    "entrégame: 1) una tabla con las tareas pendientes (esfuerzo y dependencias); 2) el orden lógico para "
    "hacerlas y por qué; 3) tus propuestas de mejora que no estén en los documentos; 4) por cuál empezarías."
)

# Se añade a las instrucciones del modelo: las instrucciones normales hablan de herramientas.
NOTA_SIN_HERRAMIENTAS = """

## Modo por lotes (sin herramientas)

En esta consulta NO dispones de herramientas (ni `leer`, ni `editar`, ni `ejecutar`, ni `anotar`):
no ignores esto aunque las instrucciones anteriores las mencionen. Todo el material que necesitas
va dentro del mensaje, en etiquetas `<fichero ruta="…">`. Si algo no está, dilo en lugar de suponerlo.
No puedes modificar ficheros: cuando propongas cambios, escríbelos en tu respuesta como fragmentos o
diffs en Markdown, indicando la ruta y el lugar exacto, para aplicarlos después en una sesión normal.
"""


@dataclass
class Paquete:
    """El material de un lote: qué se envía y qué se ha dejado fuera."""

    sistema: str
    mensaje: str
    incluidos: list[tuple[str, int]] = field(default_factory=list)  # (ruta, caracteres)
    omitidos: list[tuple[str, str]] = field(default_factory=list)  # (ruta, motivo)

    @property
    def caracteres(self) -> int:
        return len(self.sistema) + len(self.mensaje)

    @property
    def tokens_estimados(self) -> int:
        return int(self.caracteres / CARACTERES_POR_TOKEN)


@dataclass
class ResultadoLote:
    """Lo que devuelve `recoger()`."""

    estado: str  # «correcto», «error», «cancelado», «caducado» o «en curso»
    texto: str = ""
    coste: float | None = None
    ya_recogido: bool = False  # True si salió de la copia local (sin coste nuevo)


class Lotes:
    def __init__(
        self,
        agente: Agente,
        api: Any,
        registro: Registro,
        contador: Contador,
        terminal: Terminal,
        exportador: ExportadorMarkdown,
        dormir: Callable[[float], None] = time.sleep,
    ) -> None:
        self.agente = agente
        self.cfg = agente.cfg
        self.api = api
        self.registro = registro
        self.contador = contador
        self.terminal = terminal
        self.exportador = exportador
        self._dormir = dormir

    # ══════════════════════════════════════════════════════════════════════════
    #  1. Preparar el material
    # ══════════════════════════════════════════════════════════════════════════
    def preparar(self, peticion: str) -> Paquete:
        """
        Arma las instrucciones y el mensaje.

        Entran siempre los documentos de `docs/`. Del código entran los ficheros cuyo nombre
        encaje con `lote.incluir`, en orden de ruta, hasta el tope de `lote.max_caracteres`; los
        que no caben se omiten (y se dicen). Un fichero gemelo idéntico a su original se omite:
        enviarlo dos veces solo gastaría tokens.
        """
        paquete = Paquete(sistema=self.agente.construir_sistema() + NOTA_SIN_HERRAMIENTAS, mensaje="")
        herramientas, raices = self.agente.herramientas, self.agente.raices
        partes = [peticion.strip(), "\n---\n# Material\n"]

        # Documentos: siempre, sin tope (los has puesto tú).
        for nombre in self.agente.documentos():
            ruta = raices.resolver(f"docs/{nombre}")
            try:
                texto = herramientas._leer_texto(ruta)
            except (ValueError, OSError, KeyError) as exc:
                paquete.omitidos.append((ruta.para_el_modelo, f"no se puede leer como texto ({exc})"))
                continue
            partes.append(f'<fichero ruta="{ruta.para_el_modelo}">\n{texto}\n</fichero>\n')
            paquete.incluidos.append((ruta.para_el_modelo, len(texto)))

        # Código: por orden de ruta y dentro del tope.
        gemelos = {b: a for a, b in self.cfg.espejos}  # copia → original
        usados = 0
        for fichero in raices.ficheros(raices.resolver(CODIGO)):
            relativa = fichero.relativa
            if not any(fnmatch(Path(relativa).name, patron) for patron in self.cfg.lote_incluir):
                continue
            if fichero.absoluta.stat().st_size > 2_000_000:
                paquete.omitidos.append((fichero.para_el_modelo, "demasiado grande"))
                continue
            try:
                texto = herramientas._leer_texto(fichero)
            except (ValueError, OSError, KeyError):
                continue  # binario: no es código
            original = gemelos.get(relativa)
            ruta_original = self.cfg.objetivo / original if original else None
            if ruta_original and ruta_original.is_file() and ruta_original.read_text("utf-8", "replace") == texto:
                paquete.omitidos.append((fichero.para_el_modelo, f"idéntico a codigo/{original}"))
                continue
            if usados + len(texto) > self.cfg.lote_max_caracteres:
                paquete.omitidos.append((fichero.para_el_modelo, "no cabe en lote.max_caracteres"))
                continue
            usados += len(texto)
            partes.append(f'<fichero ruta="{fichero.para_el_modelo}">\n{texto}\n</fichero>\n')
            paquete.incluidos.append((fichero.para_el_modelo, len(texto)))

        paquete.mensaje = "\n".join(partes)
        return paquete

    def _parametros(self, paquete: Paquete) -> dict[str, Any]:
        """Los parámetros de la única petición del lote (los mismos ajustes que en sesión)."""
        parametros: dict[str, Any] = {
            "model": self.cfg.modelo,
            "max_tokens": self.cfg.max_tokens,
            "system": paquete.sistema,
            "messages": [{"role": "user", "content": paquete.mensaje}],
        }
        if self.cfg.esfuerzo:
            parametros["output_config"] = {"effort": self.cfg.esfuerzo}
        return parametros

    def _estimar(self, paquete: Paquete) -> tuple[float | None, float | None]:
        """(coste de la entrada, coste máximo con la salida llena) en dólares, con el descuento."""
        tarifa = PRECIOS.get(self.cfg.modelo)
        if tarifa is None:
            return None, None
        entrada = paquete.tokens_estimados * tarifa[0] / 1_000_000 * DESCUENTO_LOTES
        maximo = entrada + self.cfg.max_tokens * tarifa[1] / 1_000_000 * DESCUENTO_LOTES
        return entrada, maximo

    # ══════════════════════════════════════════════════════════════════════════
    #  2. Enviar
    # ══════════════════════════════════════════════════════════════════════════
    def enviar(self, peticion: str = "", confirmar: bool = True) -> str | None:
        """Envía el lote y devuelve su ID (None si se cancela antes de enviar)."""
        peticion = peticion.strip() or PETICION_ANALISIS_LOTE
        paquete = self.preparar(peticion)

        t = self.terminal
        t.titulo("Lote (API por lotes · 50 % de descuento)")
        t.info(
            f"Modelo: {self.cfg.modelo} · max_tokens {self.cfg.max_tokens:,} · esfuerzo {self.cfg.esfuerzo or 'ninguno'}"
        )
        t.info(f"Ficheros incluidos: {len(paquete.incluidos)} · ≈ {paquete.tokens_estimados:,} tokens de entrada")
        for ruta, caracteres in paquete.incluidos[:12]:
            t.tenue(f"  + {ruta} ({caracteres:,} caracteres)")
        if len(paquete.incluidos) > 12:
            t.tenue(f"  … y {len(paquete.incluidos) - 12} más")
        for ruta, motivo in paquete.omitidos[:12]:
            t.aviso(f"  − {ruta}: {motivo}")
        if len(paquete.omitidos) > 12:
            t.aviso(f"  … y {len(paquete.omitidos) - 12} omitidos más")
        entrada, maximo = self._estimar(paquete)
        if entrada is not None and maximo is not None:
            t.info(
                f"Coste estimado: entrada ≈ {self.contador.formatear(entrada)}; "
                f"como máximo {self.contador.formatear(maximo)} si la respuesta llena max_tokens."
            )
        else:
            t.aviso(f"No conozco la tarifa de {self.cfg.modelo}: no puedo estimar el coste.")
        if not paquete.incluidos:
            raise ErrorDeApi("No hay nada que enviar: no hay documentos en docs/ ni ficheros de código que encajen.")
        if confirmar and t.preguntar("¿Enviar el lote?", "sn", "s") != "s":
            t.info("Lote no enviado.")
            return None

        try:
            lote = self.api.messages.batches.create(
                requests=[{"custom_id": ID_PETICION, "params": self._parametros(paquete)}]
            )
        except anthropic.AuthenticationError as exc:
            raise ErrorDeApi("La clave de API no es válida (ANTHROPIC_API_KEY).") from exc
        except anthropic.APIError as exc:
            raise ErrorDeApi(f"No he podido crear el lote: {exc}") from exc

        carpeta = self._carpeta(lote.id)
        carpeta.mkdir(parents=True, exist_ok=True)
        (carpeta / "mensaje.md").write_text(f"{paquete.sistema}\n\n=== MENSAJE ===\n\n{paquete.mensaje}\n", "utf-8")
        self._guardar_meta(
            lote.id,
            {
                "id": lote.id,
                "creado": datetime.now().isoformat(timespec="seconds"),
                "sesion": self.registro.id,
                "modelo": self.cfg.modelo,
                "max_tokens": self.cfg.max_tokens,
                "esfuerzo": self.cfg.esfuerzo,
                "peticion": peticion,
                "ficheros": [r for r, _ in paquete.incluidos],
                "omitidos": [f"{r}: {m}" for r, m in paquete.omitidos],
                "tokens_estimados": paquete.tokens_estimados,
                "estado": "enviado",
                "recogido": False,
                "coste_usd": None,
            },
        )
        self.registro.evento("lote_enviado", id=lote.id, modelo=self.cfg.modelo, ficheros=len(paquete.incluidos))
        t.exito(f"Lote enviado: {lote.id}")
        t.info(f"Para recogerlo:  /recoger   (o:  --lote-resultado {lote.id})")
        return str(lote.id)

    # ══════════════════════════════════════════════════════════════════════════
    #  3. Consultar y esperar
    # ══════════════════════════════════════════════════════════════════════════
    def consultar(self, id_lote: str) -> Any:
        """Pide a la API el estado del lote."""
        try:
            return self.api.messages.batches.retrieve(id_lote)
        except anthropic.AuthenticationError as exc:
            raise ErrorDeApi("La clave de API no es válida (ANTHROPIC_API_KEY).") from exc
        except anthropic.NotFoundError as exc:
            raise ErrorDeApi(f"No existe el lote {id_lote} en tu espacio de trabajo.") from exc
        except anthropic.APIError as exc:
            raise ErrorDeApi(f"No he podido consultar el lote: {exc}") from exc

    @staticmethod
    def resumen_estado(lote: Any) -> str:
        """«en curso · 1 procesando» / «terminado · 1 correcta»… en una línea."""
        c = lote.request_counts
        cuentas = [
            f"{n} {nombre}"
            for nombre, n in (
                ("procesando", c.processing),
                ("correcta(s)", c.succeeded),
                ("con error", c.errored),
                ("cancelada(s)", c.canceled),
                ("caducada(s)", c.expired),
            )
            if n
        ]
        estados = {"in_progress": "en curso", "canceling": "cancelándose", "ended": "terminado"}
        return f"{estados.get(str(lote.processing_status), str(lote.processing_status))} · {', '.join(cuentas) or 'sin datos'}"

    def esperar(self, id_lote: str) -> Any:
        """Consulta cada `lote.espera_segundos` hasta que el lote termina. Ctrl+C la interrumpe."""
        inicio = time.monotonic()
        while True:
            lote = self.consultar(id_lote)
            minutos = (time.monotonic() - inicio) / 60
            self.terminal.tenue(f"  {id_lote}: {self.resumen_estado(lote)} · esperando desde hace {minutos:.1f} min")
            if str(lote.processing_status) == "ended":
                return lote
            self._dormir(self.cfg.lote_espera_segundos)

    # ══════════════════════════════════════════════════════════════════════════
    #  4. Recoger
    # ══════════════════════════════════════════════════════════════════════════
    def recoger(self, id_lote: str) -> ResultadoLote:
        """
        Descarga la respuesta si el lote ha terminado, anota su coste y la guarda.

        Si ya se recogió antes, se devuelve la copia local SIN volver a contar el gasto
        (el cobro es uno solo, aunque leas el resultado varias veces).
        """
        meta = self._leer_meta(id_lote)
        copia = self._carpeta(id_lote) / "respuesta.md"
        if meta.get("recogido") and copia.is_file():
            return ResultadoLote("correcto", copia.read_text(encoding="utf-8"), meta.get("coste_usd"), ya_recogido=True)

        lote = self.consultar(id_lote)
        if str(lote.processing_status) != "ended":
            self.terminal.info(f"El lote sigue {self.resumen_estado(lote)}. Prueba más tarde.")
            return ResultadoLote("en curso")

        resultado = ResultadoLote("error")
        modelo = str(meta.get("modelo") or self.cfg.modelo)
        try:
            for entrada in self.api.messages.batches.results(id_lote):
                resultado = self._interpretar(entrada.result, modelo)
        except anthropic.APIError as exc:
            raise ErrorDeApi(f"No he podido descargar el resultado: {exc}") from exc

        meta.update(estado=resultado.estado, recogido=resultado.estado == "correcto", coste_usd=resultado.coste)
        self._guardar_meta(id_lote, meta)
        if resultado.estado == "correcto":
            copia.parent.mkdir(parents=True, exist_ok=True)
            copia.write_text(resultado.texto + "\n", encoding="utf-8")
            ruta = self.exportador.guardar_con_nombre(f"lote_{id_lote.removeprefix('msgbatch_')}", resultado.texto)
            if ruta:
                self.terminal.tenue(f"  Markdown guardado: {ruta}")
        self.registro.evento("lote_recogido", id=id_lote, estado=resultado.estado, coste_usd=resultado.coste)
        return resultado

    def _interpretar(self, resultado: Any, modelo: str) -> ResultadoLote:
        """Convierte el resultado de la API (correcto, error, cancelado o caducado)."""
        tipo = str(resultado.type)
        if tipo == "succeeded":
            mensaje = resultado.message
            texto = "".join(b.text for b in mensaje.content if getattr(b, "type", "") == "text")
            uso = Uso.de_respuesta(mensaje.usage)
            coste = self.contador.registrar(modelo + SUFIJO_LOTES, uso)
            self.terminal.coste(
                f"{uso.entrada:,} entrada · {uso.salida:,} salida · {self.contador.formatear(coste)} "
                f"(lote, 50 %) · sesión {self.contador.formatear(self.contador.coste_total())}"
            )
            if str(mensaje.stop_reason) == "max_tokens":
                self.terminal.aviso("La respuesta se cortó en max_tokens: súbelo con /tokens y envía otro lote.")
            return ResultadoLote("correcto", texto, coste)
        if tipo == "errored":
            detalle = getattr(getattr(resultado.error, "error", resultado.error), "message", resultado.error)
            return ResultadoLote("error", f"La API devolvió un error para este lote: {detalle}")
        if tipo == "canceled":
            return ResultadoLote("cancelado", "El lote se canceló antes de procesarse (no se cobra).")
        return ResultadoLote("caducado", "El lote caducó sin procesarse en 24 h (no se cobra).")

    # ══════════════════════════════════════════════════════════════════════════
    #  5. Gestión
    # ══════════════════════════════════════════════════════════════════════════
    def cancelar(self, id_lote: str) -> None:
        try:
            self.api.messages.batches.cancel(id_lote)
        except anthropic.APIError as exc:
            raise ErrorDeApi(f"No he podido cancelar el lote: {exc}") from exc
        meta = self._leer_meta(id_lote)
        if meta:
            meta["estado"] = "cancelación pedida"
            self._guardar_meta(id_lote, meta)
        self.registro.evento("lote_cancelado", id=id_lote)
        self.terminal.exito(f"Cancelación pedida para {id_lote}. Lo ya procesado puede cobrarse.")

    def listar(self, con_estado: bool = True) -> list[dict[str, Any]]:
        """Los lotes enviados (más recientes primero); con `con_estado`, consulta los pendientes."""
        lotes = sorted(
            (self._leer_meta(p.name) for p in self.cfg.carpeta_lotes.glob("msgbatch_*") if p.is_dir()),
            key=lambda m: str(m.get("creado", "")),
            reverse=True,
        )
        if con_estado:
            for meta in lotes[:10]:
                if not meta.get("recogido") and meta.get("estado") in ("enviado", "cancelación pedida"):
                    try:
                        meta["estado_api"] = self.resumen_estado(self.consultar(str(meta["id"])))
                    except ErrorDeApi:
                        meta["estado_api"] = "no disponible"
        return lotes

    def ultimo_id(self) -> str | None:
        lotes = self.listar(con_estado=False)
        return str(lotes[0]["id"]) if lotes else None

    def resolver_id(self, texto: str) -> str:
        """«», «ultimo» → el más reciente; si no, el ID tal cual."""
        if texto.strip() and texto.strip().lower() not in ("ultimo", "último", "ultima", "última"):
            return texto.strip()
        id_lote = self.ultimo_id()
        if id_lote is None:
            raise ErrorDeApi("Todavía no has enviado ningún lote (usa /lote o --lote).")
        return id_lote

    # ── Ficheros del lote ────────────────────────────────────────────────────
    def _carpeta(self, id_lote: str) -> Path:
        return self.cfg.carpeta_lotes / id_lote

    def _leer_meta(self, id_lote: str) -> dict[str, Any]:
        ruta = self._carpeta(id_lote) / "lote.json"
        if not ruta.is_file():
            return {}
        try:
            datos = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return datos if isinstance(datos, dict) else {}

    def _guardar_meta(self, id_lote: str, meta: dict[str, Any]) -> None:
        carpeta = self._carpeta(id_lote)
        carpeta.mkdir(parents=True, exist_ok=True)
        temporal = carpeta / "lote.json.tmp"
        temporal.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        temporal.replace(carpeta / "lote.json")  # escritura atómica
