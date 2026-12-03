"""
Motor de conversión PDF → PowerPoint.

`pdf_a_pptx.py` es una **copia** del script de línea de órdenes que está en
`pdf-a-pptx/` (en la raíz del repositorio). Las apps de este repositorio son
autocontenidas y no comparten ficheros, así que la app lleva el suyo.

Si cambias uno de los dos, replica el cambio en el otro. La tarea de VS Code
«Comprobar que el motor está al día» compara ambos ficheros y avisa si difieren.
"""

from __future__ import annotations

from .pdf_a_pptx import (  # noqa: F401 - se reexportan para la app
    AUTORIA,
    DIR_PLANTILLAS,
    DIR_SALIDAS,
    EFFORT,
    MAX_TOKENS,
    MODELO,
    MODELOS,
    PLANTILLA_BASE,
    Cancelado,
    Config,
    ConstructorPptx,
    ErrorDeUso,
    Plantilla,
    analizar_pdf,
    cargar_guion,
    cargar_plantilla,
    crear_plantilla_desde_pptx,
    crear_cliente,
    decidir_modo,
    generar_guion,
    guardar_guion,
    plantillas_disponibles,
    resolver_salida,
)

__all__ = [
    "AUTORIA",
    "DIR_PLANTILLAS",
    "DIR_SALIDAS",
    "EFFORT",
    "MAX_TOKENS",
    "MODELO",
    "MODELOS",
    "PLANTILLA_BASE",
    "Cancelado",
    "Config",
    "ConstructorPptx",
    "ErrorDeUso",
    "Plantilla",
    "analizar_pdf",
    "cargar_guion",
    "cargar_plantilla",
    "crear_cliente",
    "crear_plantilla_desde_pptx",
    "decidir_modo",
    "generar_guion",
    "guardar_guion",
    "plantillas_disponibles",
    "resolver_salida",
]
