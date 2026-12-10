"""
Diagnóstico: todo lo que hace falta saber para entender un fallo, en un clic.

«Ayuda ▸ Copiar diagnóstico» pone en el portapapeles un texto listo para pegar
en un correo o en un chat: versiones, sistema, con qué intérprete corre la app,
si las notas del orador funcionan aquí y el registro de la sesión.

Nunca incluye claves de API: las que aparezcan en el registro se tachan.
"""

from __future__ import annotations

import importlib
import logging
import platform
import re
import sys
from datetime import datetime
from pathlib import Path

# (nombre que se muestra, módulo que se importa, ¿obligatorio?)
PAQUETES: tuple[tuple[str, str, bool], ...] = (
    ("PySide6", "PySide6", True),
    ("anthropic", "anthropic", True),
    ("openai", "openai", True),
    ("google-genai", "google.genai", True),
    ("pypdf", "pypdf", True),
    ("python-pptx", "pptx", True),
    ("Pillow", "PIL", False),
    ("pymupdf", "pymupdf", False),
    ("latex2mathml", "latex2mathml", False),
    ("mathml2omml", "mathml2omml", False),
)

# Anthropic, OpenAI (sk-…, sk-proj-…) y Google (AIza… y AQ.…).
_CLAVE = re.compile(
    r"sk-ant-[A-Za-z0-9_\-]{6,}|sk-[A-Za-z0-9_\-]{20,}|AIza[A-Za-z0-9_\-]{20,}|AQ\.[A-Za-z0-9_\-]{20,}"
)


def tachar_claves(texto: str) -> str:
    """Sustituye cualquier cosa con forma de clave de API por «sk-…(tachada)»."""
    return _CLAVE.sub("sk-…(tachada)", texto)


def _sin_usuario(texto: str) -> str:
    """Cambia la carpeta personal por «~» para no repartir el nombre de usuario."""
    casa = str(Path.home())
    return texto.replace(casa, "~") if casa and casa != "/" else texto


def _version(modulo: str) -> str | None:
    """La versión de un módulo, o None si no está instalado."""
    try:
        mod = importlib.import_module(modulo)
    except Exception:  # noqa: BLE001 - un módulo roto cuenta como «no disponible»
        logging.getLogger(__name__).debug("No he podido importar %s", modulo, exc_info=True)
        return None
    return str(getattr(mod, "__version__", None) or getattr(mod, "VersionBind", None) or "?")


def donde_corre() -> str:
    """«dentro de la app», «entorno virtual .venv» o «sin entorno virtual»."""
    if getattr(sys, "frozen", False):
        return "dentro de la app"
    if sys.prefix != getattr(sys, "base_prefix", sys.prefix):
        return f"entorno virtual {Path(sys.prefix).name}"
    return "sin entorno virtual"


def _formato_de_fecha(momento: datetime) -> str:
    return f"{momento:%d/%m/%Y %H:%M}"


def generada_el() -> str:
    """
    Cuándo se generó esta copia de la app, para saber de un vistazo si es la nueva.

    Empaquetada, lo dice el fichero `generada.txt` que `construir_app.sh` mete
    dentro (la hora del Mac que la construyó). Sin empaquetar no hay «generación»:
    se da la fecha del último fichero de código modificado, que es lo que se está
    ejecutando.
    """
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", "") or Path(sys.executable).parent)
        try:
            sello = (base / "generada.txt").read_text(encoding="utf-8").strip()
            return _formato_de_fecha(datetime.strptime(sello, "%Y-%m-%d %H:%M"))
        except (OSError, ValueError):
            return "no consta (la app no trae su fecha de generación)"
    aqui = Path(__file__).resolve().parent
    ficheros = [*aqui.glob("*.py"), *(aqui / "motor").glob("*.py")]
    if not ficheros:
        return "no consta"
    ultimo = max(f.stat().st_mtime for f in ficheros)
    return f"sin empaquetar · código modificado el {_formato_de_fecha(datetime.fromtimestamp(ultimo))}"


def entorno_breve() -> str:
    """«Python 3.13.1 · .venv · python-pptx 1.0.2»: la línea que va al registro."""
    version_pptx = _version("pptx") or "no instalado"
    return f"Python {platform.python_version()} · {donde_corre()} · python-pptx {version_pptx}"


def _dependencias() -> str:
    """Si las versiones instaladas son las de requirements.lock."""
    if getattr(sys, "frozen", False):
        return "las que lleva dentro la app empaquetada"
    try:
        import dependencias

        return dependencias.resumen()
    except Exception as exc:  # noqa: BLE001 - el diagnóstico no debe romperse por esto
        return f"no se pudo comprobar ({type(exc).__name__}: {exc})"


def probar_notas() -> str:
    """
    Comprueba que aquí se pueden escribir notas del orador.

    Es exactamente lo que falló en la app empaquetada: python-pptx no encontraba
    su plantilla de notas. Se hace con una presentación en memoria y con el mismo
    respaldo que usa el montaje; sin él, la app empaquetada daba un fallo falso.
    """
    try:
        from motor.respaldo_pptx import instalar_respaldo_pptx
        from pptx import Presentation

        instalar_respaldo_pptx()

        presentacion = Presentation()
        diapositiva = presentacion.slides.add_slide(presentacion.slide_layouts[6])
        diapositiva.notes_slide.notes_text_frame.text = "prueba"
    except Exception as exc:  # noqa: BLE001 - es justo lo que se quiere averiguar
        return f"FALLA ({type(exc).__name__}: {exc})"
    return "funcionan"


def texto_diagnostico(version_app: str, registro: str = "", version_motor: str = "?") -> str:
    """El diagnóstico completo, en texto plano."""
    lineas = [
        "Diagnóstico de PDF2PPTXMulti",
        f"Fecha: {datetime.now():%d/%m/%Y %H:%M:%S}",
        "",
        f"App: {version_app} · motor {version_motor}",
        f"Generada: {generada_el()}",
        f"Sistema: {platform.platform()}",
        f"Python: {platform.python_version()} ({platform.python_implementation()}) · {donde_corre()}",
        f"Ejecutable: {_sin_usuario(sys.executable)}",
        "",
        "Paquetes:",
    ]
    for nombre, modulo, obligatorio in PAQUETES:
        version = _version(modulo)
        if version is None:
            version = "NO INSTALADO" if obligatorio else "no instalado (opcional)"
        lineas.append(f"  {nombre}: {version}")
    lineas += ["", f"Dependencias: {_dependencias()}"]
    lineas += ["", f"Notas del orador: {probar_notas()}"]
    if registro.strip():
        lineas += ["", "Registro de la sesión:", registro.rstrip()]
    else:
        lineas += ["", "Registro de la sesión: (vacío)"]
    return tachar_claves(_sin_usuario("\n".join(lineas))) + "\n"
