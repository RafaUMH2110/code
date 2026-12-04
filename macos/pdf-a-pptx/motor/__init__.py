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
    ClaveApi,
    Config,
    ConstructorPptx,
    ErrorDeUso,
    Figura,
    Perfil,
    Plantilla,
    analizar_pdf,
    aviso_notas,
    cargar_guion,
    cargar_perfil,
    cargar_plantilla,
    claves_disponibles,
    comprobar_clave,
    crear_plantilla_desde_pptx,
    crear_cliente,
    decidir_modo,
    describir_modelo,
    elegir_clave,
    figuras_de_pagina,
    generar_guion,
    guardar_guion,
    olvidar_claves_externas,
    borrar_perfil,
    guardar_perfil,
    max_tokens_del_modelo,
    perfiles_disponibles,
    plantillas_disponibles,
    registrar_clave,
    resolver_salida,
)
from .pdf_a_pptx import PRECIOS  # noqa: F401 - tarifas, para enseñar el coste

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
    "ClaveApi",
    "Config",
    "ConstructorPptx",
    "ErrorDeUso",
    "Figura",
    "PRECIOS",
    "Perfil",
    "Plantilla",
    "analizar_pdf",
    "aviso_notas",
    "cargar_guion",
    "borrar_perfil",
    "cargar_perfil",
    "cargar_plantilla",
    "claves_disponibles",
    "comprobar_clave",
    "crear_cliente",
    "describir_modelo",
    "crear_plantilla_desde_pptx",
    "decidir_modo",
    "elegir_clave",
    "figuras_de_pagina",
    "generar_guion",
    "guardar_perfil",
    "max_tokens_del_modelo",
    "olvidar_claves_externas",
    "perfiles_disponibles",
    "registrar_clave",
    "guardar_guion",
    "plantillas_disponibles",
    "resolver_salida",
]
