#!/usr/bin/env python3
"""
Punto de entrada de la app.

Para ejecutarla desde VS Code: abre esta carpeta, pulsa F5 (la configuración
de `.vscode/launch.json` ya apunta aquí) o simplemente:

    python3 main.py

La primera vez, instala las dependencias:

    pip install -r requirements.txt
"""

from __future__ import annotations

import sys
from pathlib import Path

CARPETA_APP = Path(__file__).resolve().parent
if str(CARPETA_APP) not in sys.path:
    sys.path.insert(0, str(CARPETA_APP))


def main() -> int:
    try:
        from PySide6.QtCore import QCoreApplication, Qt
        from PySide6.QtGui import QIcon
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
    QCoreApplication.setApplicationName("pdf-a-pptx")

    aplicacion = QApplication(sys.argv)
    aplicacion.setApplicationDisplayName("PDF a PPTX")

    icono = CARPETA_APP / "recursos" / "icono.icns"
    if icono.is_file():
        aplicacion.setWindowIcon(QIcon(str(icono)))

    import ajustes as aj
    from ventana import Ventana

    # Si hay un .env junto a la app, que esté disponible desde el principio
    # (el llavero y la variable de entorno del sistema tienen prioridad).
    aj.cargar_env(CARPETA_APP)

    ajustes = aj.Ajustes()
    ventana = Ventana(ajustes, CARPETA_APP)
    ventana.show()

    return aplicacion.exec()


if __name__ == "__main__":
    raise SystemExit(main())
