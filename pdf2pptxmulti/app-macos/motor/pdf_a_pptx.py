"""
Fachada del motor: reúne en un solo sitio todo lo que antes vivía en `pdf_a_pptx.py`.

El código está repartido en los módulos de este paquete; quien importe `motor.pdf_a_pptx`
ve los mismos nombres de siempre. Las pocas cosas que se cambian en caliente
(carpetas de plantillas y salidas, la llamada al modelo, la caché y el historial) se leen
y se escriben directamente en el módulo que las define: ver `_EN_CALIENTE`.
"""

# ruff: noqa: F401, I001

from __future__ import annotations

import sys
from types import ModuleType
from typing import Any

import argparse
import base64
import contextlib
import hashlib
import io
import json
import logging
import math
import os
import random
import re
import shutil
import subprocess
import tempfile
import time
import unicodedata
from collections import Counter
from dataclasses import dataclass
from dataclasses import field
from dataclasses import replace
from datetime import date
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from collections.abc import Callable
from typing import Final
from collections.abc import Iterable
from collections.abc import Sequence
from typing import cast
from .terceros import (
    Emu,
    Inches,
    MSO_ANCHOR,
    MSO_AUTO_SIZE,
    MSO_LINE,
    MSO_SHAPE,
    OxmlElement,
    PP_ALIGN,
    Part,
    PdfReader,
    PdfWriter,
    Presentation,
    Pt,
    RGBColor,
    RT,
    anthropic,
    etree,
    qn,
)
from .configuracion import (
    AUTORIA,
    CAMBIO_EUR,
    CODIGO_LINEAS_MINIMAS,
    CODIGO_LINEAS_POR_DIAPOSITIVA,
    DESCUENTO_LOTE,
    DIAPOSITIVAS_POR_PAGINA_AUTO,
    DOCUMENTOS_EN_CACHE,
    EFFORT,
    FECHA_TARIFA,
    FIGURA_ANCHO_MAXIMO_PX,
    LOTES_PARALELO_AUTOMATICO,
    MAX_FIGURAS_POR_DIAPOSITIVA,
    MAX_LOTES_PARALELO,
    FIGURA_AREA_MAXIMA,
    FIGURA_AREA_MINIMA,
    FIGURA_DPI,
    FIGURA_DPI_MAXIMO,
    FIGURA_HUECO_PULGADAS,
    FIGURA_LADO_MINIMO_PT,
    FIGURA_MARGEN_CABECERA,
    FIGURA_ORIGINAL_MAXIMO_PX,
    FIGURA_PAGINAS_MUESTRA,
    FIGURA_PPP,
    FIGURA_PROPORCION,
    FIGURA_REPETICIONES_LOGOTIPO,
    FIGURA_TINTA_MINIMA,
    FIGURA_ZONA_TITULO,
    FUENTE_CODIGO,
    IDIOMA,
    INCLUIR_CIERRE,
    INCLUIR_FIGURAS,
    INCLUIR_INDICE,
    INCLUIR_NOTAS,
    LENGUAJES,
    LIMITE_MB_PETICION,
    LIMITE_PAGINAS_MODO_DOCUMENTO,
    MAX_AVISOS_MOSTRADOS,
    MAX_DIAPOSITIVAS,
    MAX_PAGINAS_VERIFICADAS,
    MAX_PUNTOS_POR_DIAPOSITIVA,
    MAX_TOKENS,
    MAX_TOKENS_MODELO,
    MAX_TOKENS_RESPALDO,
    MAX_TOKENS_TECHO,
    MAX_TRAMOS_REPESCA,
    MINIMO_AUTOMATICO,
    MODELO,
    MODELOS,
    MODO_LECTURA,
    PAGINAS_POR_LOTE,
    PARAMETROS_LEGADO,
    PLANTILLA,
    PLANTILLA_BASE,
    PRECIOS,
    PREFIJOS_MODELOS_LEGADO,
    PUBLICO,
    REINTENTOS,
    REPESCAR_PAGINAS,
    TABLA_COLUMNAS_MAXIMAS,
    TABLA_FILAS_POR_DIAPOSITIVA,
    TIEMPO_ESPERA_API,
    TIPOS_DIAPOSITIVA,
    TONO,
    UMBRAL_CARACTERES_POR_PAGINA,
    VERSION,
    _ENV_CARGADOS,
    carpeta_de_datos,
    carpeta_de_plantillas,
    carpeta_para_plantillas_nuevas,
    log,
)
from .datos import (
    Cancelado,
    Config,
    Contador,
    Diapositiva,
    ErrorDeUso,
    Guion,
    Plantilla,
    Pregunta,
    Punto,
    TopeDeCoste,
    _comprobar_tope,
    comprobar_cancelacion,
    copiar_hondo,
)
from .utiles import (
    RegistroEnFichero,
    _aviso_pymupdf,
    aclarar,
    cargar_env,
    configurar_registro,
    fundir,
    luminancia,
    nombres_de_env,
    normalizar_texto,
    preguntar,
    rgb,
    ruta_libre,
)
from .claves import (
    ClaveApi,
    _claves_externas,
    _estimados,
    _limites,
    ajustar_max_tokens,
    aviso_notas,
    claves_disponibles,
    comprobar_clave,
    describir_modelo,
    elegir_clave,
    max_tokens_del_modelo,
    olvidar_claves_externas,
    registrar_clave,
)
from .respaldo_pptx import (
    _carpeta_de_plantillas_pptx,
    _carpetas_con_plantillas_pptx,
    instalar_respaldo_pptx,
)
from .perfiles import (
    Perfil,
    _nombre_de_fichero,
    _nombre_de_perfil,
    borrar_perfil,
    cargar_perfil,
    carpeta_perfiles,
    exportar_perfiles,
    importar_perfiles,
    leer_perfiles,
    perfiles_repetidos,
    guardar_perfil,
    perfiles_disponibles,
)
from .historial import (
    Apunte,
    _recortar_historial,
    anotar_conversion,
    anotar_en_historial,
    borrar_historial,
    leer_historial,
    resumen_de_mes,
)
from .plantillas import (
    RasgosPptx,
    _rasgos_de_presentacion,
    cargar_plantilla,
    carpetas_plantillas,
    crear_plantilla_desde_pptx,
    listar_plantillas,
    plantillas_disponibles,
    saturacion,
)
from .notas import (
    completar_notas,
)
from .pdf_origen import (
    InfoPdf,
    _lectores,
    abrir_pdf,
    analizar_pdf,
    encabezado_de_pagina,
    encabezado_del_pdf,
    bloques_del_pdf,
    bloques_en_paginas,
    decidir_modo,
    partir_en_lotes,
    recortar_pdf,
    texto_de_lote,
    texto_de_pagina,
)
from .figuras_regiones import (
    Caja,
    ECUACION_FRAGMENTOS_MINIMO,
    ECUACION_FRAGMENTO_MAXIMO,
    ECUACION_HUECO_FRAGMENTOS,
    ECUACION_HUECO_LINEAS,
    ECUACION_HUECO_MATRICES,
    Extracto,
    FUENTES_MATEMATICAS,
    FUENTES_SIMBOLO,
    Figura,
    PATRON_ROTULO,
    _EXTRACTOS,
    _ROTULO_DE_PNG,
    _SVG_DE_PNG,
    _agrupar_ecuaciones,
    _area,
    _bloques_de_texto,
    _cajas_de_ecuacion,
    _cajas_de_ecuacion_fragmentada,
    _es_simbolo_de_formula,
    _candidatas,
    _candidatas_de_ecuacion,
    _cerrar_documento,
    _con_signos_sueltos,
    _con_sus_etiquetas,
    _documento,
    _documentos,
    _es_franja_de_pagina,
    _es_marco_fantasma,
    _es_signo,
    _figuras_pagina,
    _fusionar,
    _huellas_repetidas,
    _puntuar,
    _se_tocan,
    _solapan,
    _trozos_graficos,
    _union,
    _unir_a_la_misma_altura,
    liberar_documentos,
)
from .figuras_imagen import (
    _aplanar,
    _dpi_para,
    _huella,
    _identicas,
    _limpiar,
    _limpiar_con_marco,
    _miniatura,
    _misma_posicion,
    _normalizar,
    _original,
    _parecidas,
    _pillow,
    _rasterizar,
    _repetidas,
    _sobre_blanco,
    _tiene_alfa,
    _unica_imagen,
)
from .figuras_busqueda import (
    _figuras_pymupdf,
    _figuras_pypdf,
    _orden_de_figura,
    _proporcion,
    catalogo_de_figuras,
    figuras_de_pagina,
    misma_figura,
    ordenar_para_repartir,
    pide_figura,
)
from .figuras_propias import (
    ALT_MAXIMO,
    FORMATOS_PROPIOS,
    MAX_MB_FIGURA_PROPIA,
    _clave_png,
    _con_su_modo,
    cargar_figura_propia,
    imagen_de_pagina,
    recortar_imagen,
    rotulo_de_figura,
    svg_de_figura,
    svg_de_region,
    texto_alternativo,
)
from .extractos import (
    _FUENTE_MONO,
    _SENALES,
    _bloques_de_codigo,
    _componer_listado,
    _es_mono,
    _lineas_visuales,
    _renglon_de_codigo,
    _sin_anadidos,
    _tablas,
    detectar_lenguaje,
    extractos_de_pagina,
    limpiar_tabla,
    resumen_de_extractos,
    tabla_a_markdown,
)
from .reparto_figuras import (
    asignar_figuras,
    colocar_huerfanas,
    figuras_numeradas,
    resumen_de_figuras,
)
from .cobertura import (
    ESQUEMA_LOTE,
    ESQUEMA_MARCO,
    REGLA_BLOQUES_LIBRES,
    TEXTO_QUE_CUENTA,
    _como_en_el_pdf,
    _cortes_de_codigo,
    _lineas_utiles,
    _parecido_de_tablas,
    _rangos,
    _sin_espacios,
    _tabla_ya_puesta,
    ajustar_a_origen,
    es_un_indice,
    anadir_lo_que_falta,
    fusionar_pobres,
    informar_de_lo_que_falta,
    lo_que_queda_fuera,
    partir_codigo_y_tablas,
    tamanos_de_las_partes,
)
from .redaccion import (
    ESQUEMA_DIAPOSITIVA,
    ESQUEMA_PLAN,
    MATICES,
    MAX_PAGINAS_PLAN,
    _cupo_del_tramo,
    anunciar_plan,
    limpiar_plan,
    pedir_plan,
    plan_del_lote,
    prompt_lote,
    prompt_plan,
    prompt_repesca,
    tramos_del_plan,
)
from .repaso_preguntas import (
    ESQUEMA_PREGUNTAS,
    MAX_PREGUNTAS,
    PREGUNTAS_POR_BLOQUE,
    TITULO_PREGUNTAS,
    _gift,
    bloques_del_guion,
    generar_preguntas,
    preguntas_a_diapositivas,
    preguntas_a_gift,
    preguntas_a_markdown,
    prompt_preguntas,
)
from .salidas import (
    EXTRAS,
    _bloques_markdown,
    buscar_libreoffice,
    exportar_a_pdf,
    guardar_extras,
    guardar_preguntas,
    guion_a_markdown,
    guion_de_clase,
)
from .repesca import (
    agrupar_en_tramos,
    insertar_en_orden,
    paginas_sin_cubrir,
    prompt_marco,
    repescar_paginas,
)
from .cliente import (
    CARACTERES_POR_TOKEN,
    HORQUILLA,
    TOKENS_ANDAMIAJE,
    TOKENS_IMAGEN_PAGINA,
    TOKENS_POR_DIAPOSITIVA,
    TOKENS_POR_LINEA_DE_PLAN,
    adaptar_parametros,
    es_transitorio,
    explicar_error,
    tiempo_de_espera,
)
from .previsiones import (
    CARACTERES_PAGINA_CLARA,
    CARACTERES_PAGINA_DENSA,
    Estimacion,
    HORQUILLA_DIAPOSITIVAS,
    PrevisionDiapositivas,
    RITMO_PAGINA_CLARA,
    RITMO_PAGINA_DENSA,
    _codigo_limpio,
    _recorte_valido,
    comparar_modelos,
    convertir_diapositivas,
    dividir_largas,
    estimar_tokens,
    abrir_secciones,
    marcar_secciones,
    prever_diapositivas,
    quitar_separadores_vacios,
    rangos,
    tope_de,
)
from .erratas import (
    Errata,
    buscar_erratas,
)
from .revision import (
    avisar_de_erratas,
    PATRON_NUMERO,
    PATRON_SIGLA,
    SIGLAS_CORRIENTES,
    _normalizar_numero,
    _numeros_comprobables,
    _siglas_comprobables,
    avisos_del_guion,
    contraste,
    diapositivas_repetidas,
    revisar_accesibilidad,
    revisar_guion,
    verificar_contra_origen,
)
from .lotes import (
    MAX_PETICIONES_ENVIO,
    _EnCurso,
    _aplicar_lote,
    _aplicar_marco,
    _cerrar_guiones,
    _esperar_envio,
    _peticion_de_lote,
    _preparar_trabajos,
    _ronda_de_contenido,
    _ronda_de_preguntas,
    _ronda_del_marco,
    _ronda_del_plan,
    enviar_ronda,
    generar_guiones_por_lotes,
)
from .cache import (
    VERSION_CACHE,
    _purgar_cache,
    _ruta_cache,
    _ruta_de_guion_nuevo,
    clave_de_conversion,
    en_carpeta_json,
    escribir_cache,
    hay_cache_ecuaciones,
    huella_de_instrucciones,
    leer_cache,
    olvidar_conversion,
    tamano_cache,
    vaciar_cache,
    vaciar_cache_ecuaciones,
)
from .formulas_guion import (
    aprovechar_la_otra_forma,
)
from .guion import (
    _anunciar_conversion,
    _poner_marco,
    _poner_preguntas,
    _pulir_guion,
    _repartir_contenido,
    _adelantar_lotes,
    generar_guion,
    lotes_a_la_vez,
    prompt_rehacer,
    rehacer_diapositiva,
)
from .contenido import (
    construir_contenido,
)
from .idioma import (
    _CLAVES_DE,
    _COMENTARIO_DE,
    _ETIQUETA_POR_DEFECTO,
    _NOMBRES_DE_IDIOMA,
    _REGIONES_DE_IDIOMA,
    _TABLA_DE_NOMBRES,
    _clave_de_idioma,
    colorear,
    etiqueta_de_idioma,
)
from .constructor import (
    ConstructorPptx,
    disposicion_de_figuras,
)
from .texto_pptx import (
    ECUACIONES_ANCHO_MAXIMO,
    ECUACIONES_DPI,
    NS_A14,
    NS_MC,
    ResultadoCopia,
    _FUENTES_CONOCIDAS,
    _FUENTE_FORMULA,
    _FUNCIONES_MATEMATICAS,
    _Fila,
    _VINETAS,
    _cuadros,
    _dentro,
    _ecuaciones_en_linea,
    _es_prosa,
    _es_vineta,
    _escribir_tramo,
    _familia,
    _parrafos_de,
    _renglones,
    _sangria_de,
    _sin_control,
    _vineta_xml,
)
from .ecuaciones import (
    ECUACIONES_POR_LLAMADA,
    ESQUEMA_ECUACIONES,
    NS_DML,
    NS_MATE,
    PROMPT_ECUACIONES,
    _aviso_ecuaciones,
    _guardar_cache_ecuaciones,
    _herramientas_de_ecuaciones,
    _leer_cache_ecuaciones,
    latex_a_omml,
    transcribir_ecuaciones,
    PATRON_FORMULA,
    ecuaciones_en_el_texto,
    cuerpo_que_cabe,
    formula_ya_escrita,
    latex_a_texto,
    partes_de_formula,
)
from .copia_pptx import (
    _Copia,
    convertir_desde_pptx,
)
from .guion_json import (
    cargar_guion,
    convertir_preguntas,
    guardar_guion,
    guion_a_json,
    json_a_guion,
)
from .terminal import (
    _opciones_de_contenido,
    _opciones_de_diseno_y_salida,
    _opciones_de_encargo,
    _opciones_de_extras,
    _opciones_de_historial,
    _opciones_de_lectura,
    _opciones_de_lote_y_cache,
    _opciones_de_modelo,
    comprobar_clave_elegida,
    elegir_de_lista,
    guardar_perfil_desde_argumentos,
    listar_claves,
    listar_modelos,
    listar_perfiles,
    menu_interactivo,
    preguntar_si_no,
)
from .argumentos import (
    _figuras_propias,
    configurar,
    construir_parser,
    estimar_desde_argumentos,
    listar_bloques,
    listar_figuras,
    listar_historial,
    rehacer_desde_argumentos,
    resolver_salida,
    vaciar_historial,
)
from .carpeta import (
    CARPETA_PPTX,
    ResultadoDeFichero,
    _convertir_uno,
    pdfs_de_carpeta,
)
from .unir_traducir import (
    ESQUEMA_TRADUCCION,
    FigurasPorPdf,
    SUFIJOS_DE_TEXTO,
    TEXTOS_POR_LLAMADA,
    _ajustar_linea,
    _con_figuras_de,
    _huecos_de_texto,
    comparar_conversion,
    modificar_guion,
    texto_a_pdf,
    traducir_guion,
    unir_pdfs,
)
from .ejecucion import (
    _convertir_carpeta_por_lotes,
    _ejecutar,
    _por_lotes,
    carpeta_de_presentaciones,
    convertir_carpeta,
    ejecutar,
    ejecutar_carpeta,
    main,
    resumen_de_carpeta,
)

from . import cache as _cache
from . import carpeta as _carpeta
from . import cliente as _cliente
from . import configuracion as _configuracion
from . import ecuaciones as _ecuaciones
from . import historial as _historial
from . import lotes as _lotes
from . import perfiles as _perfiles
from . import redaccion as _redaccion
from . import respaldo_pptx as _respaldo_pptx
from . import utiles as _utiles

# Nombres que se cambian en caliente: viven en un solo módulo y la fachada los reenvía.
_EN_CALIENTE: dict[str, ModuleType] = {
    "DIR_PLANTILLAS": _configuracion,
    "DIR_PLANTILLAS_LOCAL": _configuracion,
    "DIR_PLANTILLAS_PPTX": _configuracion,
    "DIR_SALIDAS": _configuracion,
    "ESPERA_BASE_SEGUNDOS": _configuracion,
    "ESPERA_LOTE": _lotes,
    "MAX_APUNTES": _perfiles,
    "MAX_CONVERSIONES_CACHE": _cache,
    "MAX_REGISTROS": _utiles,
    "_plantillas_incrustadas": _respaldo_pptx,
    "_pymupdf": _utiles,
    "_ruta_cache_ecuaciones": _ecuaciones,
    "carpeta_cache": _cache,
    "carpeta_de_registros": _utiles,
    "convertir_uno": _carpeta,
    "crear_cliente": _cliente,
    "llamar_modelo": _cliente,
    "prompt_sistema": _redaccion,
    "ruta_historial": _historial,
}


def __getattr__(nombre: str) -> Any:
    modulo = _EN_CALIENTE.get(nombre)
    if modulo is None:
        raise AttributeError(f"module {__name__!r} has no attribute {nombre!r}")
    return getattr(modulo, nombre)


class _Fachada(ModuleType):
    """Escribir `fachada.DIR_PLANTILLAS = …` cambia el valor donde de verdad se usa."""

    def __setattr__(self, nombre: str, valor: Any) -> None:
        modulo = _EN_CALIENTE.get(nombre)
        if modulo is not None:
            setattr(modulo, nombre, valor)
        else:
            super().__setattr__(nombre, valor)


sys.modules[__name__].__class__ = _Fachada
