"""
El agente: el bucle «modelo → herramientas → modelo» de cada turno.

Un TURNO empieza cuando escribes un mensaje y termina cuando el modelo contesta
sin pedir más herramientas. Dentro hay un bucle de VUELTAS:

    1. enviamos la conversación al modelo;
    2. si pide herramientas (`stop_reason == "tool_use"`), las ejecutamos,
       añadimos sus resultados a la conversación y volvemos al paso 1;
    3. si no, el turno ha terminado.

La conversación (`self.mensajes`) es la lista de mensajes de la API: la única
memoria del modelo entre vueltas. Se guarda en el registro después de cada turno,
y por eso una sesión se puede reanudar.
"""

from __future__ import annotations

from typing import Any

from .cliente import ClienteModelo, Respuesta
from .config import Config
from .costes import Contador
from .exportar import ExportadorMarkdown
from .herramientas import DEFINICIONES, Herramientas
from .imagenes import TIPOS_IMAGEN, sin_imagenes
from .raices import CODIGO, Raices
from .registro import Registro
from .terminal import Terminal

PETICION_RESUMEN = (
    "Resume esta conversación para poder continuar el trabajo sin ella. Incluye, en este orden: "
    "1) el objetivo de Rafa; 2) lo que ya se ha hecho (ficheros leídos y modificados, con su estado); "
    "3) las decisiones tomadas y por qué; 4) lo que queda pendiente, ordenado; 5) cualquier dato que haya "
    "costado averiguar (rutas, nombres, líneas, resultados de pruebas). Sé completo y conciso."
)

PETICION_ANALISIS = (
    "Analiza los documentos de mejoras que hay en «docs/» frente al código actual de «codigo/». "
    "No edites nada todavía. Comprueba en el código qué de lo que dicen los documentos ya está hecho y qué falta, "
    "y entrégame: 1) una tabla con las tareas pendientes (esfuerzo y dependencias); 2) el orden lógico para "
    "hacerlas y por qué; 3) tus propuestas de mejora que no estén en los documentos; 4) por cuál empezarías. "
    "Anota con «anotar» las tareas pendientes y las decisiones de orden."
)


class Agente:
    def __init__(
        self,
        cfg: Config,
        cliente: ClienteModelo,
        herramientas: Herramientas,
        raices: Raices,
        registro: Registro,
        terminal: Terminal,
        contador: Contador,
    ) -> None:
        self.cfg = cfg
        self.cliente = cliente
        self.herramientas = herramientas
        self.raices = raices
        self.registro = registro
        self.terminal = terminal
        self.contador = contador
        self.mensajes: list[dict[str, Any]] = []
        self.resumen_modelo = ""  # lo que el modelo escribió con /traspaso resumen
        self.sistema = self.construir_sistema()
        self._avisado_contexto = False
        self.exportador = ExportadorMarkdown(cfg.carpeta_markdown, registro.id, terminal)
        self._textos_turno: list[str] = []
        # Imágenes preparadas con /imagen o --imagen que viajarán con el próximo mensaje: (nombre, bloque).
        self.adjuntos: list[tuple[str, dict[str, Any]]] = []  # lo que el modelo ha escrito en el turno en curso

    # ══════════════════════════════════════════════════════════════════════════
    #  Instrucciones del modelo
    # ══════════════════════════════════════════════════════════════════════════
    def construir_sistema(self) -> str:
        """
        Rellena `instrucciones/sistema.md` con lo que depende del proyecto: carpeta,
        documentos, estructura, normas del repo y ficheros gemelos.
        """
        plantilla = (self.cfg.carpeta_asistente / "instrucciones" / "sistema.md").read_text(encoding="utf-8")

        documentos = self.documentos()
        normas = []
        for fichero in self.cfg.contexto:
            if fichero.is_file():
                texto = fichero.read_text(encoding="utf-8")[:12_000]
                normas.append(f"## {fichero.name}\n\n{texto}")
        espejos = ""
        if self.cfg.espejos:
            pares = "\n".join(f"- `{a}` ≡ `{b}`" for a, b in self.cfg.espejos)
            espejos = (
                "## Ficheros gemelos\n\nEstos pares deben ser idénticos. Edita SIEMPRE el primero de cada par: "
                "la herramienta `editar` copia el resultado al segundo (y rechaza editar el segundo).\n\n" + pares
            )
        raiz = self.raices.resolver(CODIGO)
        return (
            plantilla.replace("{{OBJETIVO}}", str(self.cfg.objetivo))
            .replace("{{DOCUMENTOS}}", "\n".join(f"- docs/{d}" for d in documentos) or "- (ninguno todavía)")
            .replace("{{ARBOL}}", self.raices.arbol(raiz, 2))
            .replace("{{NORMAS}}", "\n\n".join(normas) or "(sin ficheros de normas configurados)")
            .replace("{{ESPEJOS}}", espejos)
            .replace("{{CAPTURAS}}", "\n".join(f"- capturas/{c}" for c in self.capturas()) or "- (ninguna todavía)")
        )

    def capturas(self) -> list[str]:
        """Nombres de las imágenes de la carpeta de capturas."""
        carpeta = self.cfg.carpeta_capturas
        if not carpeta.is_dir():
            return []
        return sorted(p.name for p in carpeta.iterdir() if p.is_file() and p.suffix.lower() in TIPOS_IMAGEN)

    def documentos(self) -> list[str]:
        """Nombres de los ficheros de la carpeta de documentos."""
        carpeta = self.cfg.documentos
        if not carpeta.is_dir():
            return []
        return sorted(p.name for p in carpeta.iterdir() if p.is_file() and not p.name.startswith("."))

    # ══════════════════════════════════════════════════════════════════════════
    #  Un turno completo
    # ══════════════════════════════════════════════════════════════════════════
    def turno(self, texto: str) -> None:
        """Procesa un mensaje del usuario hasta que el modelo deja de pedir herramientas."""
        adjuntos, self.adjuntos = self.adjuntos, []  # las imágenes pendientes viajan con este mensaje
        self.registro.evento("usuario", texto=texto, imagenes=[nombre for nombre, _ in adjuntos])
        if adjuntos:
            bloques = [bloque for _, bloque in adjuntos]
            self.mensajes.append({"role": "user", "content": [*bloques, {"type": "text", "text": texto}]})
        else:
            self.mensajes.append({"role": "user", "content": texto})
        coste_inicial = self.contador.coste_total()
        self._textos_turno = []
        try:
            self._bucle()
        except KeyboardInterrupt:
            self._reparar_pendientes()
            self.terminal.aviso("Turno interrumpido (Ctrl+C). La conversación sigue; puedes continuar.")
            self.registro.evento("interrumpido")
        finally:
            self.guardar()
            self._guardar_markdown()
        gastado = self.contador.coste_total() - coste_inicial
        self.terminal.coste(
            f"Turno: {self.contador.formatear(gastado)} · sesión: {self.contador.formatear(self.contador.coste_total())}"
        )

    def _bucle(self) -> None:
        for _ in range(self.cfg.max_iteraciones):
            if not self._presupuesto_ok():
                return
            respuesta = self.cliente.llamar(self.sistema, self.mensajes, DEFINICIONES)
            self._textos_turno.append(respuesta.texto)
            self._avisar_contexto(respuesta)

            if respuesta.stop_reason == "max_tokens":
                self._respuesta_cortada(respuesta)
                return

            self.mensajes.append({"role": "assistant", "content": respuesta.bloques})
            if respuesta.stop_reason == "tool_use":
                self.mensajes.append({"role": "user", "content": self._usar_herramientas(respuesta)})
            elif respuesta.stop_reason == "pause_turn":
                continue  # el servidor pidió seguir: se reenvía tal cual
            else:
                return  # end_turn (o stop_sequence/refusal): el modelo ha terminado
        self.terminal.aviso(
            f"Se alcanzó el máximo de {self.cfg.max_iteraciones} vueltas seguidas. "
            "Escribe «sigue» para continuar o súbelo en asistente.toml (agente.max_iteraciones)."
        )

    # ── Piezas del bucle ─────────────────────────────────────────────────────
    def _usar_herramientas(self, respuesta: Respuesta) -> list[dict[str, Any]]:
        """Ejecuta cada herramienta pedida y devuelve los bloques `tool_result` en el mismo orden."""
        resultados = []
        for bloque in respuesta.herramientas:
            resultado = self.herramientas.ejecutar(bloque["name"], bloque.get("input", {}))
            # Con imágenes, el resultado es una lista de bloques (texto + imagen); si no, solo texto.
            contenido: Any = (
                [{"type": "text", "text": resultado.texto}, *resultado.imagenes]
                if resultado.imagenes
                else resultado.texto
            )
            resultados.append(
                {"type": "tool_result", "tool_use_id": bloque["id"], "content": contenido, "is_error": resultado.error}
            )
        return resultados

    def _respuesta_cortada(self, respuesta: Respuesta) -> None:
        """
        La respuesta llegó al tope de `max_tokens`. Si traía herramientas, quedaron a medias y
        NO se ejecutan: se guarda solo el texto, para que la conversación siga siendo válida.
        """
        texto = respuesta.texto or "(respuesta cortada por el tope de tokens)"
        self.mensajes.append({"role": "assistant", "content": [{"type": "text", "text": texto}]})
        self.terminal.aviso(
            f"La respuesta se cortó en el tope de {self.cfg.max_tokens:,} tokens. "
            "Súbelo con /tokens N y pídele que continúe («sigue»)."
        )
        self.registro.evento("max_tokens", tokens=self.cfg.max_tokens)

    def _reparar_pendientes(self) -> None:
        """
        Si se interrumpió con herramientas pedidas y sin contestar, la API rechazaría la siguiente
        llamada. Se completan con un resultado «interrumpido» para dejar la conversación válida.
        """
        if not self.mensajes or self.mensajes[-1].get("role") != "assistant":
            return
        pendientes = [b for b in self.mensajes[-1]["content"] if b.get("type") == "tool_use"]
        if pendientes:
            self.mensajes.append(
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": b["id"],
                            "content": "Interrumpido por el usuario.",
                            "is_error": True,
                        }
                        for b in pendientes
                    ],
                }
            )

    def _presupuesto_ok(self) -> bool:
        """Comprueba el tope de gasto de la sesión; si se alcanza, pregunta si ampliarlo."""
        tope = self.cfg.presupuesto_usd
        if not tope or self.contador.coste_total() < tope:
            return True
        self.terminal.aviso(
            f"Presupuesto de la sesión alcanzado: {self.contador.formatear(self.contador.coste_total())} "
            f"de {self.contador.formatear(tope)}."
        )
        if (
            self.terminal.preguntar(f"¿Ampliar el tope en {self.contador.formatear(tope)} y continuar?", "sn", "n")
            == "s"
        ):
            self.cfg.presupuesto_usd += tope
            self.registro.evento("presupuesto_ampliado", nuevo=self.cfg.presupuesto_usd)
            return True
        return False

    def _avisar_contexto(self, respuesta: Respuesta) -> None:
        """Avisa una vez cuando el contexto crece mucho: cuesta más y el modelo rinde peor."""
        limite = self.cfg.aviso_contexto_tokens
        if limite and not self._avisado_contexto and respuesta.uso.contexto > limite:
            self._avisado_contexto = True
            self.terminal.aviso(
                f"El contexto ya ocupa unos {respuesta.uso.contexto:,} tokens. "
                "Con /compactar se sustituye la conversación por un resumen y sale más barato."
            )

    # ══════════════════════════════════════════════════════════════════════════
    #  Resúmenes (no usan herramientas)
    # ══════════════════════════════════════════════════════════════════════════
    def _resumir(self) -> str:
        """Pide al modelo un resumen de la conversación, sin guardar la petición en ella."""
        mensajes = [*self.mensajes, {"role": "user", "content": PETICION_RESUMEN}]
        return self.cliente.llamar(self.sistema, mensajes, []).texto

    def compactar(self) -> None:
        """Sustituye toda la conversación por un resumen. Reduce el contexto y el coste."""
        if not self.mensajes:
            self.terminal.info("No hay nada que compactar todavía.")
            return
        resumen = self._resumir()
        antes = len(self.mensajes)
        self.mensajes = [
            {"role": "user", "content": f"[Resumen de la conversación anterior]\n\n{resumen}"},
            {"role": "assistant", "content": [{"type": "text", "text": "Entendido. Continúo desde ese resumen."}]},
        ]
        self._avisado_contexto = False
        self.registro.evento("compactada", mensajes_antes=antes, resumen=self.registro.recortado(resumen))
        self.terminal.exito(f"Conversación compactada: {antes} mensajes → resumen.")
        self.guardar()

    def resumen_para_traspaso(self) -> str:
        """Pide al modelo el resumen y lo guarda para incluirlo en traspaso.md."""
        if not self.mensajes:
            return ""
        self.resumen_modelo = self._resumir()
        return self.resumen_modelo

    # ══════════════════════════════════════════════════════════════════════════
    #  Persistencia
    # ══════════════════════════════════════════════════════════════════════════
    def _guardar_markdown(self) -> None:
        """Guarda en un .md lo que el modelo ha escrito en este turno (si hay carpeta configurada)."""
        self.exportador.carpeta = self.cfg.carpeta_markdown  # por si se cambió con /markdown
        ruta = self.exportador.guardar_turno(self._textos_turno)
        if ruta:
            self.terminal.tenue(f"  Markdown guardado: {ruta}")
            self.registro.evento("markdown", ruta=str(ruta))

    def guardar(self) -> None:
        """Guarda el estado (para reanudar) y reescribe el traspaso."""
        # Sin imágenes: en base64 harían enormes el estado y el traspaso, y no hacen falta para seguir.
        mensajes = sin_imagenes(self.mensajes)
        self.registro.guardar_estado(mensajes, self.contador)
        self.registro.escribir_traspaso(mensajes, self.contador, self.resumen_modelo)
