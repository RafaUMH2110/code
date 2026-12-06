"""
Registro detallado de la sesión y fichero de traspaso.

Cada ejecución crea una carpeta `sesiones/AAAA-MM-DD_HHMMSS/` con:

    eventos.jsonl     Cada cosa que pasa, una línea JSON por evento y en orden:
                      tus mensajes, cada llamada al modelo (parámetros, tokens,
                      coste, tiempo), cada herramienta con su entrada y su
                      resultado, ediciones, órdenes lanzadas, notas…
    estado.json       Todo lo necesario para REANUDAR la sesión tal cual: la
                      conversación completa, las notas, las ediciones y el gasto.
    traspaso.md       Resumen pensado para que una persona —o Claude en otra
                      conversación— retome el trabajo: objetivo, decisiones,
                      pendiente, ficheros cambiados con sus diffs, órdenes y gasto.
                      Se reescribe al final de cada turno.
    cambios.patch     Diff completo de todo lo modificado; se aplica con
                      `git apply` desde la carpeta del código.
    originales/       Copia de cada fichero ANTES de su primera modificación
                      (de ahí sale el diff y lo que usa /revertir).

La idea: si pegas `traspaso.md` (y, si hace falta, `cambios.patch`) en otra
conversación, quien lo lea sabe qué se hizo, por qué y qué falta.
"""

from __future__ import annotations

import difflib
import json
import shutil
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from . import VERSION
from .config import Config
from .costes import Contador

# Tipos de nota que el modelo puede anotar (herramienta «anotar») y cómo se titulan.
TIPOS_NOTA = {
    "decision": "Decisiones",
    "hecho": "Hecho",
    "pendiente": "Pendiente",
    "idea": "Ideas y propuestas",
}


def _ahora() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


@dataclass
class Nota:
    tipo: str
    titulo: str
    texto: str
    momento: str = field(default_factory=_ahora)


@dataclass
class Edicion:
    ruta: str  # «codigo/…»
    motivo: str
    aprobada: bool
    espejo: str | None = None  # a qué fichero gemelo se copió, si lo hubo
    momento: str = field(default_factory=_ahora)


@dataclass
class Orden:
    comando: str
    motivo: str
    codigo: int | None  # código de salida; None si no llegó a ejecutarse
    resumen: str  # últimas líneas de la salida
    momento: str = field(default_factory=_ahora)


def _texto_de(mensaje: dict[str, Any]) -> str:
    """El texto «humano» de un mensaje (ignora herramientas y razonamiento)."""
    contenido = mensaje.get("content")
    if isinstance(contenido, str):
        return contenido
    return "\n".join(b.get("text", "") for b in contenido or [] if isinstance(b, dict) and b.get("type") == "text")


def _recortar(texto: str, maximo: int) -> str:
    return texto if len(texto) <= maximo else texto[:maximo] + f"… [recortado, {len(texto):,} caracteres]"


class Registro:
    """Escribe el registro de una sesión y guarda/recupera su estado."""

    def __init__(self, cfg: Config, id_sesion: str | None = None) -> None:
        self.cfg = cfg
        self.id = id_sesion or datetime.now().strftime("%Y-%m-%d_%H%M%S")
        self.carpeta = cfg.carpeta_sesiones / self.id
        self.carpeta.mkdir(parents=True, exist_ok=True)
        (self.carpeta / "originales").mkdir(exist_ok=True)
        self.notas: list[Nota] = []
        self.ediciones: list[Edicion] = []
        self.ordenes: list[Orden] = []
        self.creados: list[str] = []  # ficheros que no existían antes de la sesión
        self.modificados: list[str] = []  # rutas «codigo/…» tocadas, en orden de aparición

    # ══════════════════════════════════════════════════════════════════════════
    #  Eventos
    # ══════════════════════════════════════════════════════════════════════════
    def evento(self, tipo: str, **datos: Any) -> None:
        """Añade una línea a eventos.jsonl. Se escribe al momento: sobrevive a un cierre brusco."""
        linea = {"t": _ahora(), "tipo": tipo, **datos}
        with (self.carpeta / "eventos.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(linea, ensure_ascii=False, default=str) + "\n")

    def recortado(self, texto: str) -> str:
        """Recorta un resultado largo para el registro de eventos."""
        return _recortar(texto, self.cfg.max_resultado_log)

    # ══════════════════════════════════════════════════════════════════════════
    #  Cambios en ficheros
    # ══════════════════════════════════════════════════════════════════════════
    def _copia_original(self, ruta_modelo: str) -> Path:
        return self.carpeta / "originales" / ruta_modelo

    def guardar_original(self, absoluta: Path, ruta_modelo: str) -> None:
        """
        Guarda una copia del fichero antes de tocarlo por primera vez. Si todavía
        no existe (lo va a crear la sesión) se anota como «creado».
        """
        if ruta_modelo not in self.modificados:
            self.modificados.append(ruta_modelo)
        copia = self._copia_original(ruta_modelo)
        if copia.exists() or ruta_modelo in self.creados:
            return
        if absoluta.exists():
            copia.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(absoluta, copia)
        else:
            self.creados.append(ruta_modelo)

    def original(self, ruta_modelo: str) -> str | None:
        """El contenido original de un fichero modificado (None si lo creó la sesión)."""
        copia = self._copia_original(ruta_modelo)
        return copia.read_text(encoding="utf-8") if copia.exists() else None

    def registrar_edicion(self, edicion: Edicion, diff: str) -> None:
        self.ediciones.append(edicion)
        self.evento("edicion", **asdict(edicion), diff=diff)

    def registrar_nota(self, nota: Nota) -> None:
        self.notas.append(nota)
        # «tipo» ya es el nombre del evento, por eso la clase de nota se registra como «clase».
        self.evento("nota", clase=nota.tipo, titulo=nota.titulo, texto=nota.texto)

    def registrar_orden(self, orden: Orden) -> None:
        self.ordenes.append(orden)
        self.evento("orden", **asdict(orden))

    def diff_de(self, ruta_modelo: str, actual: str | None) -> list[str]:
        """Diff unificado entre el original de la sesión y el contenido `actual`."""
        antes = self.original(ruta_modelo)
        ruta_git = ruta_modelo.split("/", 1)[-1]  # sin «codigo/»: sirve para `git apply`
        return list(
            difflib.unified_diff(
                (antes or "").splitlines(keepends=True),
                (actual or "").splitlines(keepends=True),
                fromfile="/dev/null" if antes is None else f"a/{ruta_git}",
                tofile=f"b/{ruta_git}",
            )
        )

    # ══════════════════════════════════════════════════════════════════════════
    #  Estado para reanudar
    # ══════════════════════════════════════════════════════════════════════════
    def guardar_estado(self, mensajes: list[dict[str, Any]], contador: Contador) -> None:
        estado = {
            "version": VERSION,
            "id": self.id,
            "guardado": _ahora(),
            "mensajes": mensajes,
            "contador": contador.a_dict(),
            "notas": [asdict(n) for n in self.notas],
            "ediciones": [asdict(e) for e in self.ediciones],
            "ordenes": [asdict(o) for o in self.ordenes],
            "creados": self.creados,
            "modificados": self.modificados,
        }
        temporal = self.carpeta / "estado.json.tmp"
        temporal.write_text(json.dumps(estado, ensure_ascii=False, default=str), encoding="utf-8")
        temporal.replace(self.carpeta / "estado.json")  # escritura atómica

    @classmethod
    def reanudar(cls, cfg: Config, id_sesion: str, contador: Contador) -> tuple[Registro, list[dict[str, Any]]]:
        """Recupera una sesión guardada. Devuelve el registro y la conversación."""
        if id_sesion == "ultima":
            id_sesion = cls.ultima(cfg) or ""
        ruta = cfg.carpeta_sesiones / id_sesion / "estado.json"
        if not id_sesion or not ruta.is_file():
            raise FileNotFoundError(f"No encuentro la sesión «{id_sesion or 'última'}» en {cfg.carpeta_sesiones}")
        estado = json.loads(ruta.read_text(encoding="utf-8"))
        registro = cls(cfg, id_sesion)
        registro.notas = [Nota(**n) for n in estado.get("notas", [])]
        registro.ediciones = [Edicion(**e) for e in estado.get("ediciones", [])]
        registro.ordenes = [Orden(**o) for o in estado.get("ordenes", [])]
        registro.creados = list(estado.get("creados", []))
        registro.modificados = list(estado.get("modificados", []))
        contador.cargar(estado.get("contador", {}))
        registro.evento("reanudada")
        return registro, list(estado.get("mensajes", []))

    @staticmethod
    def ultima(cfg: Config) -> str | None:
        """El identificador de la sesión más reciente que tenga estado guardado."""
        if not cfg.carpeta_sesiones.is_dir():
            return None
        guardadas = sorted(p.parent.name for p in cfg.carpeta_sesiones.glob("*/estado.json"))
        return guardadas[-1] if guardadas else None

    # ══════════════════════════════════════════════════════════════════════════
    #  Traspaso
    # ══════════════════════════════════════════════════════════════════════════
    def escribir_traspaso(self, mensajes: list[dict[str, Any]], contador: Contador, resumen_modelo: str = "") -> Path:
        """
        Reescribe `traspaso.md` y `cambios.patch`. `resumen_modelo` es el texto que
        el propio modelo haya escrito con /traspaso (si no, se omite esa sección).
        """
        cfg = self.cfg
        usuario = [_texto_de(m) for m in mensajes if m.get("role") == "user" and _texto_de(m).strip()]
        parches: dict[str, list[str]] = {}
        for ruta in self.modificados:
            absoluta = cfg.objetivo / ruta.split("/", 1)[-1]
            actual = absoluta.read_text(encoding="utf-8") if absoluta.exists() else None
            parches[ruta] = self.diff_de(ruta, actual)
        (self.carpeta / "cambios.patch").write_text(
            "".join("".join(lineas) for lineas in parches.values()), encoding="utf-8"
        )

        o: list[str] = []  # líneas del documento
        o += [f"# Traspaso de la sesión {self.id}", ""]
        o += [
            f"_Generado por el asistente de mejoras {VERSION} el {_ahora()}._",
            "",
            "Pega este documento al principio de una conversación nueva (con Claude o con el propio "
            "asistente mediante `--desde-traspaso`) para seguir trabajando donde se dejó.",
            "",
        ]

        o += ["## Contexto", "", *[f"- {linea}" for linea in cfg.resumen()], ""]
        o += [
            "## Gasto",
            "",
            f"- Llamadas al modelo: {contador.llamadas}",
            f"- Coste total: {contador.formatear(contador.coste_total())}",
        ]
        o += [f"- {linea}" for linea in contador.desglose()] + [""]

        o += ["## Qué se pidió", ""]
        if usuario:
            o += [f"1. {_recortar(usuario[0], 1500)}"]
            o += [f"{i}. {_recortar(t, 500)}" for i, t in enumerate(usuario[1:6], start=2)]
            if len(usuario) > 6:
                o += [f"… y {len(usuario) - 6} mensajes más (ver eventos.jsonl)."]
        else:
            o += ["_Todavía no se ha pedido nada._"]
        o += [""]

        if resumen_modelo.strip():
            o += ["## Resumen escrito por el modelo", "", resumen_modelo.strip(), ""]

        for tipo, titulo in TIPOS_NOTA.items():
            notas = [n for n in self.notas if n.tipo == tipo]
            if notas:
                o += [f"## {titulo}", ""]
                o += [f"- **{n.titulo}** — {n.texto}" for n in notas]
                o += [""]

        o += ["## Ficheros modificados", ""]
        if parches:
            for ruta, lineas in parches.items():
                suma = sum(1 for linea in lineas if linea.startswith("+") and not linea.startswith("+++"))
                resta = sum(1 for linea in lineas if linea.startswith("-") and not linea.startswith("---"))
                marca = " (nuevo)" if ruta in self.creados else ""
                o += [f"- `{ruta}`{marca}: +{suma} −{resta}"]
            o += ["", "El diff completo está en `cambios.patch`. Resumido:", ""]
            for ruta, lineas in parches.items():
                o += [f"### `{ruta}`", "", "```diff"]
                o += [linea.rstrip("\n") for linea in lineas[: cfg.max_diff_traspaso]]
                if len(lineas) > cfg.max_diff_traspaso:
                    o += [f"… ({len(lineas) - cfg.max_diff_traspaso} líneas más en cambios.patch)"]
                o += ["```", ""]
        else:
            o += ["_Ningún fichero modificado._", ""]

        rechazadas = [e for e in self.ediciones if not e.aprobada]
        if self.ediciones:
            o += ["## Ediciones, una a una", ""]
            for e in self.ediciones:
                estado = "aplicada" if e.aprobada else "RECHAZADA"
                espejo = f" (copiada a `{e.espejo}`)" if e.espejo else ""
                o += [f"- {e.momento} · `{e.ruta}` · {estado}{espejo} — {e.motivo}"]
            if rechazadas:
                o += ["", f"Hubo {len(rechazadas)} edición(es) rechazada(s): no están en los diffs."]
            o += [""]

        if self.ordenes:
            o += ["## Órdenes lanzadas", ""]
            for orden in self.ordenes:
                resultado = "no se ejecutó" if orden.codigo is None else f"código {orden.codigo}"
                o += [f"- `{orden.comando}` → {resultado} — {orden.motivo}"]
                if orden.codigo not in (0, None):
                    o += ["  ```", *[f"  {linea}" for linea in orden.resumen.splitlines()[-15:]], "  ```"]
            o += [""]

        o += ["## Última respuesta del asistente", ""]
        respuestas = [_texto_de(m) for m in mensajes if m.get("role") == "assistant" and _texto_de(m).strip()]
        o += [_recortar(respuestas[-1], 3000) if respuestas else "_Sin respuestas todavía._", ""]

        o += [
            "## Cómo continuar",
            "",
            f"- Reanudar la conversación exacta: `python -m asistente --reanudar {self.id}`",
            "- Empezar de cero con este resumen: `python -m asistente --desde-traspaso "
            f"sesiones/{self.id}/traspaso.md`",
            f"- Registro completo de eventos: `sesiones/{self.id}/eventos.jsonl`",
            "",
        ]
        ruta_traspaso = self.carpeta / "traspaso.md"
        ruta_traspaso.write_text("\n".join(o), encoding="utf-8")
        return ruta_traspaso
