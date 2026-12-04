"""
Lo que comparten la ventana y sus mezclas: versión, nombres fijos y anchos de campo.

Vive aparte para que `ventana_*.py` puedan importarlo sin importar `ventana.py`
(que los importa a ellos).
"""

from __future__ import annotations

from PySide6.QtGui import QFont, QFontDatabase

import vocabulario as voc

VERSION = "1.1.0"
SIN_PLANTILLA = "(la incorporada)"
SIN_PERFIL = voc.SIN_PERFIL


def _fuente_monoespaciada(tamano: int) -> QFont:
    """
    La mejor fuente de ancho fijo que haya instalada.

    No se puede pedir «SF Mono» a secas: macOS la instala dentro de Terminal.app
    y no siempre está en el catálogo de fuentes, así que Qt avisa por consola de
    que la familia no existe. Se parte de la monoespaciada que declare el propio
    sistema (Menlo en macOS) y solo se cambia por otra si de verdad está.
    """
    fuente = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    instaladas = set(QFontDatabase.families())
    for preferida in ("SF Mono", "Menlo", "Monaco", "DejaVu Sans Mono"):
        if preferida in instaladas:
            fuente.setFamily(preferida)
            break
    fuente.setPointSize(tamano)
    return fuente


# Anchos mínimos de los campos, para que no se corte el texto que contienen.
ANCHO_RUTA = 300
ANCHO_TEXTO = 230
ANCHO_CORTO = 120
