"""
Módulo `respaldo_pptx` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import sys
from pathlib import Path

from . import configuracion as _configuracion
from .configuracion import (
    log,
)

def _carpetas_con_plantillas_pptx() -> list[Path]:
    """
    Dónde pueden haber acabado las plantillas XML de python-pptx.

    En una instalación normal están en `pptx/templates/` y no hay nada que
    buscar. Al empaquetar es otra cosa: son **datos** del paquete, y según
    cómo los coloque el empaquetador acaban en una carpeta de recursos que no
    es la que python-pptx mira, que la calcula a partir de `__file__`.
    """
    candidatas: list[Path] = []
    try:
        import pptx  # noqa: PLC0415

        candidatas.append(Path(pptx.__file__).resolve().parent / "templates")
    except Exception:  # noqa: BLE001 - sin python-pptx no hay nada que montar
        log.debug("Se ignora un fallo (sin python-pptx no hay nada que montar)", exc_info=True)
        pass

    # Nuestra copia, que viaja junto al motor por el mismo camino que
    # `plantillas/`: es el único sitio que no depende de dónde decida poner
    # las cosas el empaquetador, así que va de las primeras.
    candidatas.append(_configuracion.DIR_PLANTILLAS_PPTX)

    # Donde PyInstaller deja lo que se le añade con --add-data.
    base = getattr(sys, "_MEIPASS", "")
    if base:
        candidatas.append(Path(base) / "pptx" / "templates")
    # En un .app de macOS los datos pueden ir a Contents/Resources mientras el
    # código va a Contents/Frameworks, que es lo que `__file__` apunta.
    if getattr(sys, "frozen", False):
        try:
            contents = Path(sys.executable).resolve().parents[1]
            candidatas.append(contents / "Resources" / "pptx" / "templates")
            candidatas.append(contents / "Frameworks" / "pptx" / "templates")
        except IndexError:
            pass
    return candidatas


def _carpeta_de_plantillas_pptx() -> Path | None:
    """La primera carpeta candidata que tenga de verdad las plantillas."""
    for carpeta in _carpetas_con_plantillas_pptx():
        if (carpeta / "notesMaster.xml").is_file():
            return carpeta
    return None


def _plantillas_incrustadas() -> dict[str, bytes]:
    """Las plantillas que van dentro del propio código. {} si no están."""
    try:
        from .plantillas_pptx_incrustadas import PLANTILLAS  # noqa: PLC0415

        return dict(PLANTILLAS)
    except Exception:  # noqa: BLE001 - puede no estar generado
        log.debug("Se ignora un fallo (fallo inesperado)", exc_info=True)
        return {}


def instalar_respaldo_pptx() -> bool:
    """
    Hace que python-pptx encuentre sus plantillas aunque su ruta esté rota.

    `pptx.oxml.parse_from_template()` abre `<__file__>/../templates/NOMBRE.xml`.
    En una instalación normal funciona. En una app empaquetada con PyInstaller
    no: el código de `pptx.oxml` va dentro del archivo comprimido, así que su
    `__file__` apunta a una carpeta `oxml/` que **no existe en disco**, y el
    sistema falla al pasar por ella aunque `pptx/templates/` esté perfectamente
    en su sitio. Falla al crear la vista de notas y, hasta que se puso la red de
    seguridad, se llevaba por delante la conversión entera.

    Por eso aquí NO se comprueba si las plantillas «están donde deben»: esa
    comprobación mira la ruta directa, que sí existe, y se queda tranquila
    mientras python-pptx sigue fallando por la suya. El respaldo se instala
    siempre; es inocuo, porque primero se llama a la función original y solo si
    esta falla se busca en otro sitio:

    1. las carpetas candidatas (`_carpetas_con_plantillas_pptx`);
    2. las plantillas que viajan dentro del propio código, que ningún
       empaquetado puede dejar atrás.

    Es idempotente. Devuelve si el respaldo queda instalado.
    """
    try:
        import pptx.oxml as oxml  # noqa: PLC0415
        import pptx.oxml.slide as oxml_slide  # noqa: PLC0415
        import pptx.oxml.theme as oxml_tema  # noqa: PLC0415
    except Exception as exc:  # noqa: BLE001
        log.debug("No he podido preparar el respaldo de python-pptx: %s", exc, exc_info=True)
        return False

    if getattr(oxml.parse_from_template, "_respaldo_pptx", False):
        return True  # ya instalado

    original = oxml.parse_from_template

    def desde_donde_sea(nombre: str):
        try:
            return original(nombre)
        except OSError as fallo:
            for carpeta in _carpetas_con_plantillas_pptx():
                fichero = carpeta / f"{nombre}.xml"
                try:
                    if fichero.is_file():
                        return oxml.parse_xml(fichero.read_bytes())
                except OSError:
                    continue
            incrustada = _plantillas_incrustadas().get(nombre)
            if incrustada is not None:
                return oxml.parse_xml(incrustada)
            raise fallo

    desde_donde_sea._respaldo_pptx = True  # type: ignore[attr-defined]
    desde_donde_sea.__wrapped__ = original  # type: ignore[attr-defined]

    # `oxml.slide` y `oxml.theme` importan la función por su nombre, así que
    # cambiar solo `oxml.parse_from_template` no les llegaría.
    for modulo in (oxml, oxml_slide, oxml_tema):
        if getattr(modulo, "parse_from_template", None) is original:
            modulo.parse_from_template = desde_donde_sea  # type: ignore[attr-defined]  # python-pptx no lo declara
    log.debug("Respaldo de las plantillas de python-pptx instalado")
    return True
