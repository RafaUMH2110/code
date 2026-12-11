"""
Módulo `configuracion` del motor de PDF2PPTXGraph.
"""

from __future__ import annotations

import logging
import re
import sys
from pathlib import Path
from typing import Any
from typing import Final

# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 1. CONFIGURACIÓN — todo lo que normalmente querrás tocar está aquí       ║
# ╚═══════════════════════════════════════════════════════════════════════════╝

# ── 1.1 Modelo ───────────────────────────────────────────────────────────────
# Catálogo orientativo (identificador → para qué sirve). Puedes usar cualquier
# identificador que acepte tu cuenta, esté o no en esta lista: con
# `--listar-modelos` se consulta el catálogo real de la cuenta.
MODELOS: Final[dict[str, str]] = {
    "claude-opus-5-5": "El más capaz; PDF densos o con mucha figura",
    "claude-opus-5": "Muy capaz; buen criterio de síntesis",
    "claude-sonnet-5-5": "Por defecto: va bien para apuntes y artículos",
    "claude-sonnet-5": "El anterior por defecto",
    "claude-haiku-5-5": "El más rápido y económico; PDF sencillos",
}


MODELO: str = "claude-sonnet-5-5"


# ── 1.2 Parámetros de generación ─────────────────────────────────────────────
# IMPORTANTE (API de Anthropic, generación 5.x):
#   · El control de «cuánto se esfuerza» el modelo es `output_config.effort`,
#     con valores low | medium | high | xhigh | max. Sustituye a temperature.
#   · `temperature`, `top_p` y `top_k` SE ELIMINARON en los modelos 5.x: la
#     recomendación oficial es omitirlos y guiar al modelo con el prompt.
#     Se mantienen abajo solo para modelos antiguos (Claude 3.x / 4.5 o
#     anteriores); con un modelo 5.x el script los ignora y avisa.
EFFORT: str | None = "high"  # None = usar el valor por defecto del modelo


MAX_TOKENS: int = 16_000  # tope de salida por llamada (incluye el pensamiento)


MAX_TOKENS_TECHO: int = 64_000  # tope al reintentar una respuesta truncada


# Tope de salida de cada modelo. El valor de verdad lo da la propia API
# (`/v1/models` devuelve «max_tokens»), que es lo que se consulta en cuanto hay
# clave; esta tabla es solo el respaldo para cuando no se puede preguntar.
MAX_TOKENS_MODELO: Final[dict[str, int]] = {
    "claude-opus-5-5": 128_000,
    "claude-opus-5": 128_000,
    "claude-sonnet-5-5": 128_000,
    "claude-sonnet-5": 128_000,
    "claude-haiku-5-5": 128_000,
    "claude-fable-5-2": 128_000,
}


MAX_TOKENS_RESPALDO: Final[int] = 64_000  # para un modelo que no esté en la tabla


# ── 1.2 bis Precios, para estimar el coste ───────────────────────────────────
# Dólares por millón de tokens: (entrada, salida, caché escrita, caché leída).
# Tarifa de claude.com/pricing consultada el 3 de diciembre de 2026; los precios
# cambian, así que el coste se presenta siempre como aproximado. Si cambian,
# basta con corregir esta tabla y la fecha de al lado.
DESCUENTO_LOTE: Final[float] = 0.5  # la Batch API cobra la mitad de la tarifa


FECHA_TARIFA: Final[str] = "3-12-2026"


PRECIOS: Final[dict[str, tuple[float, float, float, float]]] = {
    "claude-opus-5-5": (4.0, 20.0, 5.0, 0.20),
    "claude-opus-5": (5.0, 25.0, 6.25, 0.50),
    "claude-sonnet-5-5": (2.0, 10.0, 2.50, 0.10),
    "claude-sonnet-5": (2.0, 10.0, 2.50, 0.20),
    "claude-haiku-5-5": (0.10, 0.50, 0.125, 0.01),  # tarifa de peticiones ≤100K
    "claude-fable-5-2": (8.0, 40.0, 10.0, 0.20),
}


# Si se rellena, el coste se muestra también en euros (p. ej. 0.92 = 1 USD).
CAMBIO_EUR: float | None = None


# Solo se envían si el modelo elegido es antiguo. None = no enviar.
PARAMETROS_LEGADO: Final[dict[str, float | int | None]] = {
    "temperature": None,  # p. ej. 0.4
    "top_p": None,  # p. ej. 0.9  (no usar junto con temperature)
    "top_k": None,  # p. ej. 40
}


# Prefijos de identificador que SÍ aceptan los parámetros de muestreo clásicos.
PREFIJOS_MODELOS_LEGADO: Final[tuple[str, ...]] = (
    "claude-3",
    "claude-opus-4-5",
    "claude-sonnet-4-5",
    "claude-haiku-4-5",
)


# ── 1.3 Cómo leer el PDF ─────────────────────────────────────────────────────
#   "documento" → se envía el PDF al modelo, que lee texto Y figuras (mejor
#                 resultado, imprescindible en PDF escaneados, más caro).
#   "texto"     → se extrae el texto en local con pypdf y se envía como texto
#                 (más barato y rápido, ignora el contenido visual).
#   "auto"      → documento si el PDF es corto o tiene poco texto extraíble;
#                 texto si es largo y rico en texto.
MODO_LECTURA: str = "auto"


PAGINAS_POR_LOTE: int = 12  # páginas que se envían en cada llamada
# Lotes que se redactan a la vez. Más de 4 casi siempre topa con los límites de la API
# (peticiones y tokens por minuto) y los reintentos se comen lo ganado.
MAX_LOTES_PARALELO: int = 4
LOTES_PARALELO_AUTOMATICO: int = 3  # con «Planificar antes de redactar» y varios lotes


LIMITE_PAGINAS_MODO_DOCUMENTO: int = 40  # por encima, "auto" elige modo texto


LIMITE_MB_PETICION: float = 28.0  # margen bajo el límite de la API (~32 MB)


UMBRAL_CARACTERES_POR_PAGINA: int = 180  # menos que esto ⇒ PDF escaneado


# ── 1.4 Qué presentación queremos ────────────────────────────────────────────
IDIOMA: str = "español"


PUBLICO: str = "alumnado universitario"


TONO: str = "docente, claro y concreto"


MAX_DIAPOSITIVAS: int = 30  # sin contar portada, índice y cierre


# Con el máximo en 0 (automático) el tope sale de las páginas: holgado, para no recortar.
DIAPOSITIVAS_POR_PAGINA_AUTO: int = 3


MINIMO_AUTOMATICO: int = 12


MAX_PUNTOS_POR_DIAPOSITIVA: int = 6  # si el modelo se pasa, se parte en dos


INCLUIR_NOTAS: bool = True  # notas del ponente en cada diapositiva


INCLUIR_INDICE: bool = True


INCLUIR_CIERRE: bool = True


INCLUIR_FIGURAS: bool = False  # intentar llevar imágenes del PDF a las diapositivas


REPESCAR_PAGINAS: bool = True  # reintentar las páginas que no dieron ninguna diapositiva


MAX_TRAMOS_REPESCA: int = 3  # tope de llamadas extra, para que la repesca no dispare el gasto


MAX_AVISOS_MOSTRADOS: int = 8  # diapositivas señaladas que se detallan en el informe


MAX_PAGINAS_VERIFICADAS: int = 400  # tope de páginas que se leen para contrastar


# ── 1.4 bis Cómo se buscan las figuras ───────────────────────────────────────
# Con PyMuPDF instalado se localizan las *regiones* con contenido gráfico de
# cada página (imágenes incrustadas Y dibujos vectoriales: esquemas, GRAFCET,
# gráficas…) y se rasteriza esa región tal como se ve. Sin PyMuPDF solo se
# pueden sacar las imágenes incrustadas, con pypdf.
FIGURA_DPI: int = 200  # resolución mínima al re-dibujar una región


FIGURA_DPI_MAXIMO: int = 600  # y máxima, para regiones muy pequeñas


FIGURA_PPP: int = 300  # píxeles por pulgada que se buscan al tamaño en que se verá


FIGURA_HUECO_PULGADAS: tuple[float, float] = (5.8, 5.0)  # mayor tamaño de una figura en la diapositiva


FIGURA_ANCHO_MAXIMO_PX: int = 1800  # se reduce por encima de esto (peso del .pptx)
MAX_FIGURAS_POR_DIAPOSITIVA: int = 3  # más no caben con letra legible


FIGURA_ORIGINAL_MAXIMO_PX: int = 4000  # una imagen original mayor se re-dibuja


DOCUMENTOS_EN_CACHE: int = 4  # PDF abiertos a la vez como mucho


FIGURA_LADO_MINIMO_PT: float = 55.0  # lado menor mínimo de una región, en puntos


FIGURA_AREA_MINIMA: float = 0.025  # fracción mínima de la página


FIGURA_AREA_MAXIMA: float = 0.93  # por encima es el fondo de la página, no una figura


FIGURA_PROPORCION: tuple[float, float] = (0.10, 9.0)  # alto/ancho admisible


FIGURA_MARGEN_CABECERA: float = 0.07  # banda superior e inferior que se descarta


FIGURA_TINTA_MINIMA: float = 0.006  # fracción de píxeles no-fondo: menos es papel en blanco


FIGURA_ZONA_TITULO: float = 0.21  # en una página apaisada (diapositiva), lo de aquí arriba es el título


FIGURA_PAGINAS_MUESTRA: int = 14  # páginas que se miran para detectar logotipos


FIGURA_REPETICIONES_LOGOTIPO: int = 3  # apariciones a partir de las cuales es un logotipo


# ── 1.4 ter Código y tablas ─────────────────────────────────────────────────
CODIGO_LINEAS_MINIMAS: int = 3  # menos que esto no se considera un listado


CODIGO_LINEAS_POR_DIAPOSITIVA: int = 20  # un listado más largo se reparte


TABLA_FILAS_POR_DIAPOSITIVA: int = 11  # contando la cabecera, que se repite


TABLA_COLUMNAS_MAXIMAS: int = 10


LENGUAJES: Final[tuple[str, ...]] = ("", "python", "c", "matlab", "otro")


FUENTE_CODIGO: str = "Consolas"  # la plantilla puede cambiarla en tipografia.codigo


# ── 1.5 Autoría del pie (convención de documentos académicos) ────────────────
AUTORIA: Final[dict[str, str]] = {
    "nombre": "Rafael Puerto",
    "departamento": "Departamento de Ingeniería de Sistemas y Automática, UMH",
    "email": "r.puerto@umh.es",
    "leyenda": "Generado con IA · Revisado por el autor",
}


# ── 1.6 Carpetas de trabajo ──────────────────────────────────────────────────
# Las dos son OPCIONALES, y de fábrica no hay ninguna: un programa recién
# instalado no debe dar por hecho carpetas del equipo de quien lo escribió.
#
#   · Plantillas. Sin ella se usan solo las que vienen con el programa. Se pone
#     una cuando se quieren añadir plantillas propias: entonces se ven las dos.
#   · Salidas. Sin ella, cada presentación se guarda junto a su PDF, que es
#     donde se espera encontrarla.
DIR_PLANTILLAS: Path | None = None


DIR_SALIDAS: Path | None = None


def carpeta_de_plantillas() -> Path | None:
    """La carpeta de plantillas del usuario, si ha puesto alguna."""
    return DIR_PLANTILLAS.expanduser() if DIR_PLANTILLAS else None


def carpeta_para_plantillas_nuevas() -> Path | None:
    """
    Dónde se guarda una plantilla que se acaba de crear.

    Solo la carpeta del usuario sirve: las que vienen con el programa son la
    referencia y, dentro de una app empaquetada, ni siquiera se pueden tocar.
    Devuelve None si no hay carpeta puesta, y entonces quien llame avisa.
    """
    return carpeta_de_plantillas()


def carpeta_de_datos() -> Path:
    """
    Dónde escribe el programa lo suyo cuando no hay carpeta de plantillas.

    El historial y la caché tienen que poder escribirse siempre. Dentro de la
    app empaquetada no se puede —va firmada y es de solo lectura—, así que sin
    carpeta propia se usa una del usuario, que siempre existe.
    """
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "pdf2pptxgraph"
    return Path.home() / ".pdf2pptxgraph"


# Se sube cada vez que cambia algo que se nota desde fuera. La app la enseña al
# empezar cada conversión: así, en una captura de pantalla se ve de un vistazo
# qué versión se está ejecutando, que no es poco cuando hay una copia instalada
# y otra recién construida.
VERSION: Final[str] = "1.7.0"


DIR_PLANTILLAS_LOCAL: Final[Path] = Path(__file__).resolve().parent / "plantillas"


# Copia de respaldo de las plantillas XML de python-pptx (ver su LEEME.md).
DIR_PLANTILLAS_PPTX: Final[Path] = Path(__file__).resolve().parent / "plantillas_pptx"


# ── 1.7 Diseño ───────────────────────────────────────────────────────────────
# Plantilla incorporada. Una plantilla en JSON (ver carpeta «plantillas/») puede
# redefinir cualquiera de estas claves; las que no aparezcan se heredan de aquí.
PLANTILLA: str = ""  # nombre de la plantilla por defecto; "" = la incorporada


PLANTILLA_BASE: Final[dict[str, Any]] = {
    "nombre": "clasica",
    "descripcion": "Diseño incorporado: sobrio, azul oscuro sobre blanco",
    "diapositiva": {
        "ancho_pulgadas": 13.333,  # 16:9
        "alto_pulgadas": 7.5,
        "margen": 0.85,
    },
    "colores": {
        "principal": "1F3864",  # títulos y fondos oscuros
        "acento": "2E74B5",  # filete, etiqueta de sección, encabezados
        "acento_claro": "6CA0DA",
        "sobre_oscuro": "9EC1E8",  # texto secundario sobre fondo oscuro
        "texto_sobre_oscuro": "DCE9F7",
        "tarjeta_oscura": "17294A",
        "tarjeta": "F4F6FA",  # paneles claros
        "banda": "EAF0F8",  # banda de remate
        "texto": "262626",
        "texto_suave": "595959",
        "fondo": "FFFFFF",
    },
    "tipografia": {"titulos": "Arial", "cuerpo": "Arial"},
    "tamanos": {
        "titulo_portada": 40,
        "subtitulo_portada": 18,
        "kicker": 12,
        "titulo": 30,
        "subtitulo": 15,
        "cuerpo": 20,
        "cuerpo_minimo": 12,
        "cita": 28,
        "banda": 14,
        "pie": 9,
    },
    "estilo": {
        "portada_oscura": False,  # portada con fondo de color
        "cierre_oscuro": False,
        "kicker": False,  # etiqueta de sección sobre el título
        "filete": True,  # filete de acento bajo el título
        "banda_remate": False,  # banda inferior con la idea de cierre
        "tarjetas_columnas": False,  # panel de fondo en las dos columnas
        "encabezado_columna": "suave",  # «suave» o «solido»
        "numero_diapositiva": True,
        "vinetas": ["▪", "–", "·"],  # una por nivel de sangría
    },
    # Texto del pie. Admite {titulo}, {asignatura}, {autor}, {departamento},
    # {email} y {fecha}. Si queda vacío tras sustituir, no se dibuja.
    "pie": "{autor} · {departamento}",
    "asignatura": "",
    "base_pptx": None,  # .pptx del que heredar patrón y tema (opcional)
}


# ── 1.8 Red y reintentos ─────────────────────────────────────────────────────
REINTENTOS: int = 4  # intentos ante errores pasajeros (429, 5xx, red)


ESPERA_BASE_SEGUNDOS: float = 2.0  # retroceso exponencial 2, 4, 8, 16 s (+ jitter)


TIEMPO_ESPERA_API: float = 600.0  # segundos por llamada


# ─────────────────────────────────────────────────────────────────────────────
# La clave «de siempre». Si en el entorno hay varias (una por cuenta, por
# ejemplo la del departamento y la personal), se pueden usar todas: ver el
# bloque «CLAVES DE API» y la opción --clave.
VARIABLE_CLAVE: Final[str] = "ANTHROPIC_API_KEY"


PREFIJO_CLAVE: Final[str] = "sk-ant-"


# Variables del entorno que se consideran claves: ANTHROPIC_API_KEY y sus
# variantes con sufijo o infijo (ANTHROPIC_API_KEY_UMH, ANTHROPIC_UMH_API_KEY…).
PATRON_VARIABLE_CLAVE: Final[re.Pattern[str]] = re.compile(r"^ANTHROPIC_[A-Z0-9_]*KEY[A-Z0-9_]*$")


_ENV_CARGADOS: set[str] = set()  # nombres que salieron de un fichero .env


TIPOS_DIAPOSITIVA: Final[tuple[str, ...]] = ("seccion", "contenido", "dos_columnas", "cita")


log = logging.getLogger("pdf_a_pptx")
