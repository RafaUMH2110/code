"""
Módulo `historial` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from collections.abc import Sequence

from . import perfiles as _perfiles
from .configuracion import (
    carpeta_de_datos,
    carpeta_de_plantillas,
    log,
)
from .datos import (
    Config,
    Guion,
)

@dataclass(frozen=True, slots=True)
class Apunte:
    """Una conversión, tal como queda anotada en el historial."""

    fecha: str  # ISO 8601 con zona, para poder ordenar y agrupar por mes
    pdf: str
    paginas: int
    diapositivas: int
    modelo: str
    modo: str
    plantilla: str
    salida: str
    entrada: int
    salida_tokens: int
    coste: float | None
    segundos: float

    def a_json(self) -> dict[str, Any]:
        return {
            "fecha": self.fecha,
            "pdf": self.pdf,
            "paginas": self.paginas,
            "diapositivas": self.diapositivas,
            "modelo": self.modelo,
            "modo": self.modo,
            "plantilla": self.plantilla,
            "salida": self.salida,
            "entrada": self.entrada,
            "salida_tokens": self.salida_tokens,
            "coste": self.coste,
            "segundos": round(self.segundos, 1),
        }

    @staticmethod
    def desde_json(datos: dict[str, Any]) -> Apunte:
        return Apunte(
            fecha=str(datos.get("fecha") or ""),
            pdf=str(datos.get("pdf") or ""),
            paginas=int(datos.get("paginas") or 0),
            diapositivas=int(datos.get("diapositivas") or 0),
            modelo=str(datos.get("modelo") or ""),
            modo=str(datos.get("modo") or ""),
            plantilla=str(datos.get("plantilla") or ""),
            salida=str(datos.get("salida") or ""),
            entrada=int(datos.get("entrada") or 0),
            salida_tokens=int(datos.get("salida_tokens") or 0),
            coste=None if datos.get("coste") is None else float(datos["coste"]),
            segundos=float(datos.get("segundos") or 0.0),
        )

    @property
    def mes(self) -> str:
        """«2026-12», para agrupar. Vacío si la fecha no se entiende."""
        return self.fecha[:7] if len(self.fecha) >= 7 else ""

    def coste_escrito(self) -> str:
        if self.coste is None:
            return "—"
        if self.coste < 0.01:
            return "<0,01 $"
        return f"{self.coste:.2f} $".replace(".", ",")


def ruta_historial() -> Path:
    """El fichero del historial, junto a las plantillas y los perfiles."""
    carpeta = carpeta_de_plantillas()
    if carpeta is None or not carpeta.is_dir():
        carpeta = carpeta_de_datos()
    return carpeta / "historial.jsonl"


def anotar_en_historial(apunte: Apunte, ruta: Path | None = None) -> Path | None:
    """
    Añade un apunte al historial. Nunca interrumpe una conversión.

    Si el fichero no se puede escribir —carpeta de solo lectura, disco lleno—
    se avisa y se sigue: el historial es una comodidad, no parte del trabajo.
    """
    destino = ruta or ruta_historial()
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        with destino.open("a", encoding="utf-8") as fichero:
            fichero.write(json.dumps(apunte.a_json(), ensure_ascii=False) + "\n")
    except OSError as exc:
        log.debug("No he podido anotar en el historial (%s): %s", destino, exc)
        return None
    _recortar_historial(destino)
    return destino


def _recortar_historial(ruta: Path) -> None:
    """Deja solo los MAX_APUNTES más recientes, si se ha pasado."""
    try:
        lineas = ruta.read_text(encoding="utf-8").splitlines()
        if len(lineas) <= _perfiles.MAX_APUNTES:
            return
        ruta.write_text("\n".join(lineas[-_perfiles.MAX_APUNTES:]) + "\n", encoding="utf-8")
    except OSError:
        pass


def leer_historial(ruta: Path | None = None) -> list[Apunte]:
    """
    Los apuntes del historial, del más reciente al más antiguo.

    Una línea que no se entienda se salta: un fichero a medio escribir no debe
    impedir ver las cien conversiones anteriores.
    """
    origen = ruta or ruta_historial()
    if not origen.is_file():
        return []
    apuntes: list[Apunte] = []
    try:
        lineas = origen.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        log.debug("No he podido leer el historial: %s", exc)
        return []
    for linea in lineas:
        linea = linea.strip()
        if not linea:
            continue
        try:
            datos = json.loads(linea)
        except json.JSONDecodeError:
            continue
        if isinstance(datos, dict):
            apuntes.append(Apunte.desde_json(datos))
    apuntes.sort(key=lambda a: a.fecha, reverse=True)
    return apuntes


def borrar_historial(ruta: Path | None = None) -> bool:
    """Vacía el historial. Devuelve si había algo que borrar."""
    destino = ruta or ruta_historial()
    if not destino.is_file():
        return False
    try:
        destino.unlink()
    except OSError:
        return False
    return True


def resumen_de_mes(apuntes: Sequence[Apunte], mes: str = "") -> tuple[int, float, bool]:
    """
    Cuántas conversiones y cuánto en ese mes («2026-12»; vacío = el actual).

    El tercer valor dice si algún apunte no tenía coste conocido (un modelo sin
    tarifa en su día), para no dar por exacto un total que no lo es.
    """
    objetivo = mes or datetime.now().strftime("%Y-%m")
    delmes = [a for a in apuntes if a.mes == objetivo]
    total = sum(a.coste for a in delmes if a.coste is not None)
    incompleto = any(a.coste is None for a in delmes)
    return len(delmes), total, incompleto


def anotar_conversion(
    cfg: Config, guion: Guion, salida: Path, segundos: float, paginas: int = 0
) -> Path | None:
    """
    Anota en el historial una conversión que acaba de terminar bien.

    Toma el nombre del PDF de la propia Config para que la pueda llamar
    cualquiera de los caminos que acaban en un .pptx —conversión entera, guion
    repasado, reconstrucción desde JSON— sin arrastrar un InfoPdf hasta allí.
    """
    if not cfg.historial:
        return None
    apunte = Apunte(
        fecha=datetime.now().astimezone().isoformat(timespec="seconds"),
        pdf=cfg.pdf.name if cfg.pdf else (guion.origen or "—"),
        paginas=paginas,
        diapositivas=len(guion.diapositivas),
        modelo=cfg.modelo,
        modo=cfg.modo,
        plantilla=str(getattr(cfg.plantilla, "nombre", "") or ""),
        salida=str(salida),
        entrada=cfg.contador.entrada,
        salida_tokens=cfg.contador.salida,
        coste=cfg.contador.coste(cfg.modelo),
        segundos=segundos,
    )
    return anotar_en_historial(apunte)
