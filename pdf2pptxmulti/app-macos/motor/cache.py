"""
Módulo `cache` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path
from typing import Any
from typing import Final

from . import ecuaciones as _ecuaciones
from . import redaccion as _redaccion
from .configuracion import (
    carpeta_de_datos,
    carpeta_de_plantillas,
    log,
)
from .datos import (
    Config,
)
from .pdf_origen import (
    InfoPdf,
)
from .redaccion import (
    prompt_lote,
    prompt_plan,
)

# ── Caché de lo ya generado, y reanudación ───────────────────────────────────
#
# Lo caro de una conversión son las llamadas, y son deterministas respecto a lo
# que se les pide: el mismo PDF con los mismos parámetros produce el mismo
# trabajo. Guardarlo arregla dos cosas distintas con un solo mecanismo:
#
#   · Una conversión que se corta a la mitad —se cae la red, se cancela, se
#     cierra el portátil— no tira los lotes ya pagados: al repetirla sigue
#     desde donde estaba.
#   · Repetir una conversión idéntica (otra plantilla, otro nombre de salida)
#     no cuesta nada.
#
# Se guarda la respuesta de cada lote por separado, no el guion entero, que es
# justo lo que permite reanudar a medias.

# Si cambia la forma de los prompts o del esquema, lo guardado deja de valer.
# Subir este número invalida la caché anterior sin tener que borrar nada.
VERSION_CACHE: Final[int] = 2


# Conversiones que se guardan. Al pasarse se borran las más antiguas.
MAX_CONVERSIONES_CACHE: Final[int] = 60


def carpeta_cache() -> Path:
    """Dónde vive la caché: junto a las plantillas y los perfiles."""
    carpeta = carpeta_de_plantillas()
    if carpeta is None or not carpeta.is_dir():
        carpeta = carpeta_de_datos()
    return carpeta / "cache"


def huella_de_instrucciones(cfg: Config) -> str:
    """
    Resumen de lo que el programa le pide al modelo, tal como está redactado hoy.

    Entra en la clave de la caché: al mejorar las instrucciones, lo generado con
    las anteriores deja de reutilizarse sin tener que acordarse de nada.
    """
    # Las dos redacciones de «figuras», siempre: marcar la casilla es cosa del
    # montaje y no debe invalidar lo generado, pero cambiar cualquiera de ellas sí.
    textos = [_redaccion.prompt_sistema(replace(cfg, figuras=con)) for con in (False, True)]
    textos.append(prompt_lote(cfg, 1, 2, 2, 10, []))
    if cfg.planificar:
        textos.append(prompt_plan(cfg, 1, 2, 2, 10))
    return hashlib.sha256("\x1f".join(textos).encode("utf-8")).hexdigest()[:16]


def clave_de_conversion(cfg: Config, info: InfoPdf, modo: str) -> str:
    """
    Identifica una conversión por todo lo que cambia su resultado.

    Entra el contenido del PDF, no su nombre ni su fecha: renombrar un fichero
    no debería invalidar nada, y editarlo sí. Entra también cada parámetro que
    llega al prompt. Lo que NO entra es lo que solo afecta al montaje —la
    plantilla, el nombre de salida, las figuras—, porque eso no se pide al
    modelo y volver a montarlo es gratis.
    """
    assert cfg.pdf is not None
    huella_pdf = hashlib.sha256(cfg.pdf.read_bytes()).hexdigest()[:32]
    partes = [
        str(VERSION_CACHE),
        huella_pdf,
        cfg.modelo,
        modo,
        cfg.idioma,
        cfg.publico,
        cfg.tono,
        cfg.instrucciones,
        str(cfg.effort or ""),
        "|".join(cfg.bloques),
        f"{cfg.paginas}",
        f"{cfg.paginas_por_lote}",
        f"{cfg.max_diapositivas}",
        f"{cfg.max_tokens}",
        f"{int(cfg.notas)}{int(cfg.indice)}{int(cfg.cierre)}",
        f"{cfg.preguntas}",
        f"{int(cfg.repesca)}",
    ]
    # Solo si se cambian: lo que quedó guardado sin ellos sigue valiendo.
    if cfg.detalle_pdf != "auto":
        partes.append(f"detalle={cfg.detalle_pdf}")
    if cfg.verbosidad != "auto":
        partes.append(f"verbosidad={cfg.verbosidad}")
    if cfg.modo_pro:
        partes.append("pro")
    if cfg.planificar:
        partes.append("plan")
    partes.append(huella_de_instrucciones(cfg))
    return hashlib.sha256("\x1f".join(partes).encode("utf-8")).hexdigest()[:24]


def _ruta_cache(clave: str) -> Path:
    return carpeta_cache() / f"{clave}.json"


def leer_cache(clave: str) -> dict[str, Any]:
    """Lo guardado de esa conversión, o un diccionario vacío."""
    ruta = _ruta_cache(clave)
    if not ruta.is_file():
        return {}
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return datos if isinstance(datos, dict) else {}


def escribir_cache(clave: str, datos: dict[str, Any]) -> None:
    """
    Guarda lo que llevamos de esa conversión. Nunca interrumpe el trabajo.

    Se escribe entero cada vez, sobre un temporal que después se renombra: si
    el proceso muere a media escritura, lo que queda en disco es la versión
    anterior completa, no un fichero a medias.
    """
    ruta = _ruta_cache(clave)
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        temporal = ruta.with_suffix(".json.tmp")
        temporal.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
        temporal.replace(ruta)
    except OSError as exc:
        log.debug("No he podido escribir la caché (%s): %s", ruta, exc)
        return
    _purgar_cache()


def _purgar_cache() -> None:
    """Deja solo las MAX_CONVERSIONES_CACHE más recientes."""
    try:
        ficheros = sorted(
            carpeta_cache().glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True
        )
        for sobrante in ficheros[MAX_CONVERSIONES_CACHE:]:
            sobrante.unlink(missing_ok=True)
    except OSError:
        pass


def olvidar_conversion(clave: str) -> bool:
    """Borra de la caché lo guardado de una sola conversión. True si había algo."""
    try:
        _ruta_cache(clave).unlink()
    except FileNotFoundError:
        return False
    except OSError as exc:
        log.debug("No he podido borrar la caché de %s: %s", clave, exc)
        return False
    return True


def vaciar_cache() -> int:
    """Borra la caché entera. Devuelve cuántas conversiones había."""
    carpeta = carpeta_cache()
    if not carpeta.is_dir():
        return 0
    cuantas = 0
    for fichero in carpeta.glob("*.json"):
        try:
            fichero.unlink()
            cuantas += 1
        except OSError:
            pass
    return cuantas


def vaciar_cache_ecuaciones() -> bool:
    """Borra lo que el modelo ya leyó de las ecuaciones. True si había algo."""
    ruta = _ecuaciones._ruta_cache_ecuaciones()
    try:
        if ruta.is_file():
            ruta.unlink()
            return True
    except OSError as exc:
        log.debug("No he podido borrar la caché de ecuaciones: %s", exc)
    return False


def hay_cache_ecuaciones() -> bool:
    return _ecuaciones._ruta_cache_ecuaciones().is_file()


def en_carpeta_json(ruta: Path) -> Path:
    """
    Lleva un guion nuevo a la carpeta «json» de al lado de la presentación.

    «salidas/tema.json» → «salidas/json/tema.json». Si ya está en una carpeta
    llamada «json» no se anida otra vez. La carpeta se crea al llamar.
    """
    ruta = ruta.expanduser()
    if ruta.parent.name.lower() == "json":
        destino = ruta
    else:
        destino = ruta.parent / "json" / ruta.name
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        log.debug("No puedo crear %s: %s", destino.parent, exc)
        return ruta
    return destino


def _ruta_de_guion_nuevo(ruta: Path) -> Path:
    """`--guion-salida`: un nombre suelto va a «json/»; una ruta con carpeta se respeta."""
    return en_carpeta_json(ruta) if len(ruta.parts) == 1 else ruta


def tamano_cache() -> tuple[int, float]:
    """Cuántas conversiones guardadas y cuántos MB ocupan."""
    carpeta = carpeta_cache()
    if not carpeta.is_dir():
        return 0, 0.0
    ficheros = list(carpeta.glob("*.json"))
    bytes_totales = sum(f.stat().st_size for f in ficheros if f.is_file())
    return len(ficheros), bytes_totales / 1_048_576
