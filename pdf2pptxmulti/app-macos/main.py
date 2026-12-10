#!/usr/bin/env python3
"""
PDF2PPTXMulti · Punto de entrada de la app.

Última modificación: 2026-12-11 00:16 (hora de España)

Para ejecutarla desde VS Code: abre esta carpeta, pulsa F5 (la configuración
de `.vscode/launch.json` ya apunta aquí) o simplemente:

    python3 main.py

La primera vez, instala las dependencias:

    pip install -r requirements.txt
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

# Se actualiza junto con la línea «Última modificación» de la cabecera.
_ULTIMA_MODIFICACION = "última modificación 2026-12-11 00:16"

CARPETA_APP = Path(__file__).resolve().parent
if str(CARPETA_APP) not in sys.path:
    sys.path.insert(0, str(CARPETA_APP))


def _traducir_qt(aplicacion) -> None:
    """
    Pone en español los botones y menús que dibuja la propia Qt.

    Sin esto, los diálogos estándar salen con «Save», «Cancel», «Yes»… aunque
    todo lo demás de la app esté en español. Las traducciones vienen con
    PySide6; si no estuvieran, la app sigue funcionando en inglés.
    """
    from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator

    # También el formato de números: así los contadores salen «16.000» y no
    # «16,000», que es lo que pondría el inglés.
    QLocale.setDefault(QLocale(QLocale.Language.Spanish, QLocale.Country.Spain))

    carpeta = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    aplicacion.traductores = []  # hay que guardarlos: Qt no se queda con ellos
    for familia in ("qtbase", "qt"):
        traductor = QTranslator(aplicacion)
        if traductor.load(QLocale("es"), familia, "_", carpeta):
            aplicacion.installTranslator(traductor)
            aplicacion.traductores.append(traductor)


def _entorno_para_las_ordenes_del_sistema() -> None:
    """
    En Linux, empaquetada, PyInstaller apunta LD_LIBRARY_PATH a sus bibliotecas y
    las órdenes del sistema (xdg-open, secret-tool) las heredarían y podrían
    fallar. Se repone el valor original; a este proceso ya no le afecta.
    """
    if not (sys.platform.startswith("linux") and getattr(sys, "frozen", False)):
        return
    original = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
    if original is None:
        os.environ.pop("LD_LIBRARY_PATH", None)
    else:
        os.environ["LD_LIBRARY_PATH"] = original


def main() -> int:
    # Si Qt tumba el programa con un fallo de segmento, que al menos diga en qué
    # línea de Python estaba (sin esto solo se ve «segmentation fault»).
    import faulthandler

    faulthandler.enable()
    _entorno_para_las_ordenes_del_sistema()
    print(f"PDF2PPTXMulti · {_ULTIMA_MODIFICACION}", file=sys.stderr)

    try:
        from PySide6.QtCore import QCoreApplication, Qt  # noqa: F401 - se comprueba que Qt está instalado
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print(
            "Falta PySide6. Instala las dependencias primero:\n\n"
            "    pip install -r requirements.txt\n",
            file=sys.stderr,
        )
        return 1

    # Nombres usados por QSettings (ver ajustes.py) y por el Dock/menú de macOS.
    QCoreApplication.setOrganizationName("UMH · Ingeniería de Sistemas y Automática")
    QCoreApplication.setOrganizationDomain("es.umh.isa")
    QCoreApplication.setApplicationName("pdf2pptxmulti")

    # El SDK de Anthropic importa OpenTelemetry la primera vez que llama a la API,
    # y lo haría desde el hilo de trabajo mientras Qt anima la ventana. Se carga
    # aquí, en el hilo principal y antes de que haya ventana.
    try:
        import opentelemetry.propagate  # noqa: F401
    except Exception:  # noqa: BLE001 - es opcional: sin él, el SDK sigue funcionando
        logging.getLogger(__name__).debug("OpenTelemetry no se ha podido precargar", exc_info=True)
    # Por lo mismo, los SDK de OpenAI y Google (que el motor solo carga al usarlos).
    try:
        import openai  # noqa: F401
        from google import genai  # noqa: F401
    except Exception:  # noqa: BLE001 - si falta alguno, se dirá al elegir un modelo suyo
        logging.getLogger(__name__).debug("No he podido precargar un SDK", exc_info=True)

    aplicacion = QApplication(sys.argv)
    aplicacion.setApplicationDisplayName("PDF2PPTXMulti")
    if sys.platform.startswith("linux"):
        # Con esto el escritorio une la ventana con su lanzador y su icono.
        aplicacion.setDesktopFileName("es.umh.isa.pdf2pptxmulti")
    _traducir_qt(aplicacion)

    # Antes de cargar nada más: sin una biblioteca obligatoria la ventana ni se
    # podría construir, y la app se cerraría sin decir por qué.
    import errores
    import requisitos

    faltan = [r for r in requisitos.bibliotecas() if r.estado == requisitos.ERROR]
    if faltan:
        errores.mostrar("PDF2PPTXMulti no puede arrancar", requisitos.texto(faltan))
        return 1
    try:
        return _abrir(aplicacion)
    except BaseException as exc:  # el motor sale con SystemExit si le falta algo
        import traceback

        detalles = traceback.format_exc()
        print(detalles, file=sys.stderr)
        errores.mostrar(
            "PDF2PPTXMulti no puede arrancar",
            f"{type(exc).__name__}: {exc}\n\nPulsa «Mostrar detalles…» y envía ese texto.",
            detalles,
        )
        return 1


def _abrir(aplicacion) -> int:
    """Crea la ventana y atiende la app hasta que se cierre."""
    from PySide6.QtGui import QIcon

    import ajustes as aj
    import errores
    from motor.utiles import carpeta_de_registros
    from ventana import Ventana

    errores.instalar(carpeta_de_registros())

    # Empaquetada, la app se ejecuta desde una carpeta temporal: sus recursos
    # están ahí dentro, pero el `.env` del usuario está fuera, junto al .app.
    recursos = aj.carpeta_de_recursos()
    carpeta = aj.carpeta_junto_a_la_app()

    nombre = {"darwin": "icono.icns", "linux": "icono-linux.png"}.get(sys.platform, "icono.png")
    icono = recursos / "recursos" / nombre
    if icono.is_file():
        aplicacion.setWindowIcon(QIcon(str(icono)))

    # Si hay un .env junto a la app, que esté disponible desde el principio
    # (el llavero y la variable de entorno del sistema tienen prioridad).
    aj.cargar_env(carpeta)

    ajustes = aj.Ajustes()
    ventana = Ventana(ajustes, carpeta)
    ventana.show()
    # Con la ventana ya visible, y no antes, para que el asistente salga encima de ella.
    from PySide6.QtCore import QTimer

    QTimer.singleShot(0, ventana.al_arrancar)

    return aplicacion.exec()


if __name__ == "__main__":
    raise SystemExit(main())
