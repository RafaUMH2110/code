#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
pdf_a_pptx.py — Convierte un PDF en una presentación de PowerPoint con la API de Anthropic.

El PDF se lee (de forma nativa por el modelo, que ve también las figuras, o extrayendo
el texto en local), el modelo devuelve un guion de diapositivas en JSON validado por
esquema, y el guion se convierte en un .pptx con jerarquía visual cuidada.

Uso rápido
----------
    python pdf_a_pptx.py                                   # modo interactivo (botón ▶ / F5)
    python pdf_a_pptx.py apunte.pdf                        # salida: apunte.pptx
    python pdf_a_pptx.py apunte.pdf -o tema3.pptx --max-diapositivas 20
    python pdf_a_pptx.py apunte.pdf --modelo claude-opus-5-5 --effort xhigh
    python pdf_a_pptx.py apunte.pdf --plantilla umh-azul       # diseño guardado
    python pdf_a_pptx.py --listar-modelos / --listar-plantillas

Plantillas
----------
El aspecto (colores, tipografías, portada oscura, etiqueta de sección, banda de
remate…) vive en ficheros JSON dentro de la carpeta de plantillas. Para sacar una
de una presentación que ya tengas:

    python pdf_a_pptx.py --crear-plantilla presentacion.pptx --nombre-plantilla mi-estilo

Separación en dos fases (útil para revisar o repetir sin gastar tokens)
----------------------------------------------------------------------
    python pdf_a_pptx.py apunte.pdf --guion-salida guion.json   # 1) PDF  → guion JSON
    python pdf_a_pptx.py --desde-guion guion.json -o tema3.pptx # 2) guion → .pptx

Requisitos: ver requirements.txt.  Clave de API: variable de entorno ANTHROPIC_API_KEY
(o fichero .env junto al script).

Autor: Rafael Puerto · Departamento de Ingeniería de Sistemas y Automática, UMH
Generado con IA · Revisado por el autor
"""

from __future__ import annotations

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
import sys
import tempfile
import time
import unicodedata
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Final, Iterable, Sequence, cast

# ─────────────────────────────────────────────────────────────────────────────
# Dependencias de terceros. Se importan con un mensaje claro si falta alguna,
# en lugar de un ImportError pelado a mitad de la ejecución.
# ─────────────────────────────────────────────────────────────────────────────
try:
    import anthropic
    from pypdf import PdfReader, PdfWriter
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.dml import MSO_LINE
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
    from lxml import etree
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    from pptx.opc.package import Part
    from pptx.oxml.ns import qn
    from pptx.oxml.xmlchemy import OxmlElement
    from pptx.util import Emu, Inches, Pt
except ModuleNotFoundError as exc:  # pragma: no cover - solo en instalación incompleta
    print(
        f"Falta la dependencia «{exc.name}».\n"
        "Instala todo con:\n"
        "    python -m pip install -r requirements.txt",
        file=sys.stderr,
    )
    raise SystemExit(2) from exc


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
VERSION: Final[str] = "1.1.0"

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


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 2. MODELO DE DATOS                                                       ║
# ╚═══════════════════════════════════════════════════════════════════════════╝


@dataclass(slots=True)
class Plantilla:
    """
    Aspecto de la presentación: colores, tipografías, tamaños y detalles de
    maqueta. Se parte de `PLANTILLA_BASE` y se funde encima el JSON elegido.
    """

    datos: dict[str, Any] = field(default_factory=lambda: copiar_hondo(PLANTILLA_BASE))
    ruta: Path | None = None

    @property
    def nombre(self) -> str:
        return str(self.datos.get("nombre") or "clasica")

    @property
    def descripcion(self) -> str:
        return str(self.datos.get("descripcion") or "")

    def color(self, clave: str) -> str:
        """Color en hexadecimal; cae en la plantilla incorporada si falta."""
        colores = self.datos.get("colores", {})
        valor = colores.get(clave) or PLANTILLA_BASE["colores"].get(clave, "000000")
        return str(valor).lstrip("#").upper()

    def tam(self, clave: str) -> int:
        """Tamaño de letra en puntos."""
        valor = self.datos.get("tamanos", {}).get(clave)
        return int(valor if valor is not None else PLANTILLA_BASE["tamanos"][clave])

    def fuente(self, clave: str = "cuerpo") -> str:
        tipos = self.datos.get("tipografia", {})
        return str(tipos.get(clave) or PLANTILLA_BASE["tipografia"][clave])

    def estilo(self, clave: str) -> Any:
        valor = self.datos.get("estilo", {}).get(clave)
        return PLANTILLA_BASE["estilo"][clave] if valor is None else valor

    def medida(self, clave: str) -> float:
        valor = self.datos.get("diapositiva", {}).get(clave)
        return float(valor if valor is not None else PLANTILLA_BASE["diapositiva"][clave])

    @property
    def base_pptx(self) -> Path | None:
        """`.pptx` del que heredar el patrón, resuelto junto a la plantilla."""
        valor = self.datos.get("base_pptx")
        if not valor:
            return None
        ruta = Path(str(valor)).expanduser()
        if not ruta.is_absolute() and self.ruta is not None:
            ruta = self.ruta.parent / ruta
        return ruta if ruta.is_file() else None

    def texto_pie(self, titulo: str) -> str:
        """Pie de página con los campos sustituidos."""
        plantilla_pie = str(self.datos.get("pie", PLANTILLA_BASE["pie"]) or "")
        try:
            texto = plantilla_pie.format(
                titulo=titulo,
                asignatura=self.datos.get("asignatura", "") or "",
                autor=AUTORIA["nombre"],
                departamento=AUTORIA["departamento"],
                email=AUTORIA["email"],
                fecha=f"{date.today():%d/%m/%Y}",
            )
        except (KeyError, IndexError, ValueError):
            log.warning("⚠ El campo «pie» de la plantilla tiene un marcador desconocido.")
            return ""
        # Si falta un dato, el pie puede quedar con separadores sueltos.
        return re.sub(r"(^[\s·|–-]+)|([\s·|–-]+$)", "", re.sub(r"·\s*·", "·", texto))


@dataclass(slots=True)
class Punto:
    """Una línea del cuerpo de una diapositiva."""

    texto: str
    nivel: int = 0  # 0, 1 o 2
    columna: int = 0  # solo en diapositivas de dos columnas: 0 izquierda, 1 derecha


@dataclass(slots=True)
class Diapositiva:
    """Una diapositiva del guion, independiente de PowerPoint."""

    tipo: str = "contenido"
    titulo: str = ""
    subtitulo: str = ""
    puntos: list[Punto] = field(default_factory=list)
    remate: str = ""  # idea de cierre; la plantilla puede mostrarla en una banda
    notas: str = ""
    pagina: int = 0  # página del PDF de la que proviene (0 = sin determinar)
    seccion: str = ""  # bloque al que pertenece; se usa como etiqueta (kicker)
    sin_figura: bool = False  # quien repasa el guion ha dicho que aquí no va figura
    figura: int = 0  # huella de la figura elegida (0 = la que mejor puntúe)
    figura_id: str = ""  # la que ha pedido el modelo («F9.1»); no se guarda en el JSON
    figura_propia: str = ""  # ruta de una imagen del disco que sustituye a la del PDF
    recorte: list[float] = field(default_factory=list)  # (x0, y0, x1, y1) de 0 a 1
    codigo: str = ""  # listado que se enseña tal cual, con su sangría
    lenguaje: str = ""  # «python», «c», «matlab», «otro» o vacío
    tabla: list[list[str]] = field(default_factory=list)  # filas; la primera, la cabecera
    # Resultado de la verificación contra el PDF. No se guarda en el JSON del
    # guion: se recalcula, porque depende del documento y no de la diapositiva.
    avisos: list[str] = field(default_factory=list)

    def texto_completo(self) -> str:
        """Todo lo que se va a leer en la diapositiva, para revisarlo de una vez."""
        partes = [self.titulo, self.subtitulo, *(p.texto for p in self.puntos), self.remate]
        partes += [" ".join(fila) for fila in self.tabla]
        return "\n".join(p for p in partes if p)


@dataclass(slots=True)
class Pregunta:
    """
    Una pregunta de repaso sobre el material.

    Con `opciones` es de elección múltiple y `correcta` dice cuál lo es (desde
    0); sin ellas es abierta, para lanzarla en clase y que la contesten. En los
    dos casos `porque` es la justificación, que va a las notas del ponente: en
    la diapositiva no se enseña la respuesta.
    """

    enunciado: str = ""
    opciones: list[str] = field(default_factory=list)
    correcta: int = 0
    porque: str = ""
    bloque: str = ""
    pagina: int = 0

    @property
    def abierta(self) -> bool:
        return not self.opciones

    def respuesta(self) -> str:
        """La respuesta, escrita para leerla."""
        if self.abierta:
            return self.porque
        if 0 <= self.correcta < len(self.opciones):
            letra = chr(ord("a") + self.correcta)
            return f"{letra}) {self.opciones[self.correcta]}"
        return self.opciones[0] if self.opciones else ""


@dataclass(slots=True)
class Guion:
    """Guion completo: portada, cuerpo y cierre."""

    titulo: str = ""
    subtitulo: str = ""
    indice: list[str] = field(default_factory=list)
    diapositivas: list[Diapositiva] = field(default_factory=list)
    cierre_titulo: str = ""
    cierre_puntos: list[str] = field(default_factory=list)
    origen: str = ""  # nombre del PDF de partida
    preguntas: list[Pregunta] = field(default_factory=list)


@dataclass(slots=True)
class Contador:
    """Acumulado de tokens de la sesión (el coste en euros se calcula aparte)."""

    entrada: int = 0
    salida: int = 0
    cache_escritura: int = 0
    cache_lectura: int = 0
    llamadas: int = 0

    def sumar(self, uso: Any) -> None:
        self.llamadas += 1
        self.entrada += getattr(uso, "input_tokens", 0) or 0
        self.salida += getattr(uso, "output_tokens", 0) or 0
        self.cache_escritura += getattr(uso, "cache_creation_input_tokens", 0) or 0
        self.cache_lectura += getattr(uso, "cache_read_input_tokens", 0) or 0

    def resumen(self) -> str:
        return (
            f"{self.llamadas} llamada(s) · "
            f"entrada {self.entrada:,} · salida {self.salida:,} · "
            f"caché escrita {self.cache_escritura:,} · leída {self.cache_lectura:,}"
        ).replace(",", ".")

    def coste(self, modelo: str, por_lotes: bool = False) -> float | None:
        """
        Coste aproximado en dólares, o None si no se conoce la tarifa.

        La caché leída es mucho más barata que la entrada normal, y por eso se
        cuenta aparte: en una conversión de varios lotes es la mayor parte.

        `por_lotes` aplica el descuento de la Batch API, que cobra la mitad.
        """
        tarifa = PRECIOS.get(modelo)
        if tarifa is None:
            return None
        entrada, salida, escritura, lectura = tarifa
        bruto = (
            self.entrada * entrada
            + self.salida * salida
            + self.cache_escritura * escritura
            + self.cache_lectura * lectura
        ) / 1_000_000
        return bruto * DESCUENTO_LOTE if por_lotes else bruto

    def coste_escrito(self, modelo: str, por_lotes: bool = False) -> str:
        """El coste, listo para enseñarlo; cadena vacía si no se sabe."""
        dolares = self.coste(modelo, por_lotes)
        if dolares is None:
            return ""
        if dolares < 0.01:
            texto = "menos de 0,01 $"
        else:
            texto = f"{dolares:.2f} $".replace(".", ",")
            if CAMBIO_EUR:
                texto += f" (~{dolares * CAMBIO_EUR:.2f} €".replace(".", ",") + ")"
        return f"Coste aproximado {texto} · tarifa de {FECHA_TARIFA}"


@dataclass(slots=True)
class Config:
    """Configuración efectiva de una ejecución (constantes + línea de órdenes)."""

    pdf: Path | None = None
    salida: Path | None = None
    modelo: str = MODELO
    effort: str | None = EFFORT
    max_tokens: int = MAX_TOKENS
    modo: str = MODO_LECTURA
    paginas: tuple[int, int] | None = None  # rango 1-based inclusivo
    paginas_por_lote: int = PAGINAS_POR_LOTE
    max_diapositivas: int = MAX_DIAPOSITIVAS
    idioma: str = IDIOMA
    publico: str = PUBLICO
    tono: str = TONO
    notas: bool = INCLUIR_NOTAS
    indice: bool = INCLUIR_INDICE
    cierre: bool = INCLUIR_CIERRE
    figuras: bool = INCLUIR_FIGURAS
    figuras_hueco: bool = False  # dejar un marco vacío en vez de la imagen
    figuras_vectoriales: bool = False  # las figuras vectoriales, además, como SVG editable
    # Figuras descartadas a mano en la galería, por su huella. No se usan nunca.
    figuras_excluidas: set[int] = field(default_factory=set)
    # Figura elegida a mano para una página: {página: huella}. Manda sobre la
    # puntuación automática, pero no sobre `Diapositiva.figura`.
    figuras_elegidas: dict[int, int] = field(default_factory=dict)
    # Imagen propia que sustituye a la de una página: {página: ruta}.
    figuras_propias: dict[int, str] = field(default_factory=dict)
    repesca: bool = REPESCAR_PAGINAS  # reintentar las páginas sin diapositiva
    planificar: bool = False  # una llamada previa que reparte el contenido
    ecuaciones_editables: bool = False  # en la copia desde PowerPoint: las ecuaciones, como ecuaciones
    verificar: bool = True  # contrastar cifras y siglas con el PDF de origen
    instrucciones: str = ""  # instrucciones adicionales libres, que se añaden al prompt
    # Bloques temáticos decididos de antemano. Si están, el modelo reparte el
    # contenido entre ellos en vez de inventarse los suyos lote a lote.
    bloques: list[str] = field(default_factory=list)
    historial: bool = True  # anotar la conversión al terminar
    cache: bool = True  # reutilizar y guardar lo ya generado
    modo_lote: bool = False  # mandar por la Batch API: mitad de precio, sin prisa
    preguntas: int = 0  # preguntas de repaso por bloque (0 = ninguna)
    preguntas_destino: str = "diapositivas"  # diapositivas | documento | ambos
    extras: list[str] = field(default_factory=list)  # ver EXTRAS
    plantilla: Plantilla = field(default_factory=Plantilla)
    color: str = ""  # si se indica, sustituye al color principal de la plantilla
    guion_salida: Path | None = None
    contrasena: str | None = None
    clave: str = ""  # nombre de la clave de API a usar; "" = la preferida
    contador: Contador = field(default_factory=Contador)
    # Devuelve True para detener la conversión (lo usa la app de escritorio).
    cancelado: Callable[[], bool] | None = None
    # Tope duro de coste, en dólares, de esta conversión: al llegar a él se
    # para entre dos llamadas (0 = sin tope). Lo ya generado queda en la caché.
    tope_coste: float = 0.0
    # Dólares ya gastados en esta misma ejecución antes de esta Config: en una
    # cola de PDF, lo que costaron los anteriores. El tope vale para el total.
    coste_previo: float = 0.0

    @property
    def es_modelo_legado(self) -> bool:
        """¿El modelo acepta temperature/top_p/top_k (generación anterior a 5.x)?"""
        return self.modelo.startswith(PREFIJOS_MODELOS_LEGADO)


class ErrorDeUso(Exception):
    """Error previsible y explicable al usuario (no es un fallo del programa)."""


class Cancelado(ErrorDeUso):
    """La conversión se ha detenido a petición de quien la lanzó."""


class TopeDeCoste(Cancelado):
    """La conversión se ha parado sola porque el gasto ha llegado al tope fijado."""


def comprobar_cancelacion(cfg: Config) -> None:
    """
    Corta la conversión si quien la lanzó ha pedido pararla, o si el gasto ha
    llegado al tope de coste.

    `Config.cancelado` lo usa la app de escritorio para su botón «Cancelar»; en
    la línea de órdenes vale None y esa parte no hace nada. Se llama antes de
    cada llamada al modelo, así que el tope se respeta con un margen de, como
    mucho, una llamada.
    """
    if cfg.cancelado is not None and cfg.cancelado():
        raise Cancelado("Conversión cancelada.")
    if cfg.tope_coste > 0:
        propio = cfg.contador.coste(cfg.modelo, cfg.modo_lote)
        if propio is not None:  # sin tarifa conocida no se puede vigilar nada
            _comprobar_tope(cfg.tope_coste, propio + cfg.coste_previo)


def _comprobar_tope(tope: float, gastado: float) -> None:
    """Para la conversión si lo gastado ha llegado al tope."""
    if tope > 0 and gastado >= tope:
        llevas = f"{gastado:.2f}".replace(".", ",")
        limite = f"{tope:.2f}".replace(".", ",")
        raise TopeDeCoste(
            f"Parada por el tope de coste: llevas {llevas} $ y el tope es de {limite} $. "
            "Lo ya generado queda guardado: sube o quita el tope y repite la orden "
            "para seguir sin volver a pagarlo."
        )


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 3. UTILIDADES GENERALES                                                  ║
# ╚═══════════════════════════════════════════════════════════════════════════╝


def configurar_registro(verboso: bool) -> None:
    """Deja el registro en un formato legible en la consola de VS Code."""
    logging.basicConfig(
        level=logging.DEBUG if verboso else logging.INFO,
        format="%(message)s",
        stream=sys.stdout,
    )
    logging.getLogger("anthropic").setLevel(logging.WARNING)
    # httpx registra cada petición en INFO. Según el entorno el registro se
    # llama «httpx», «httpx2» o «httpcore», así que se callan todos.
    for nombre in logging.root.manager.loggerDict:
        if nombre.startswith(("httpx", "httpcore")):
            logging.getLogger(nombre).setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)


# Registros de conversiones que se guardan; al pasarse se borran los más antiguos.
MAX_REGISTROS: Final[int] = 30


def carpeta_de_registros() -> Path:
    return carpeta_de_datos() / "registros"


class RegistroEnFichero:
    """
    Copia en un fichero lo que va contando una conversión, para poder diagnosticarla.

    Se usa con `with`. Si la carpeta no se puede escribir, la conversión sigue
    igual y `ruta` queda en None. Una excepción que atraviese el bloque se
    apunta con su traza.
    """

    def __init__(self, nombre: str) -> None:
        self.nombre = nombre
        self.ruta: Path | None = None
        self._manejador: logging.Handler | None = None

    def __enter__(self) -> RegistroEnFichero:
        try:
            carpeta = carpeta_de_registros()
            carpeta.mkdir(parents=True, exist_ok=True)
            limpio = re.sub(r"[^\w.-]+", "_", self.nombre)[:60] or "conversion"
            ruta = carpeta / f"{datetime.now():%Y%m%d-%H%M%S-%f}-{limpio}.log"
            self._manejador = logging.FileHandler(ruta, encoding="utf-8")
            self.ruta = ruta
            for vieja in sorted(carpeta.glob("*.log"))[:-MAX_REGISTROS]:
                vieja.unlink(missing_ok=True)
        except OSError:
            log.debug("Se ignora un fallo (no se puede escribir el registro)", exc_info=True)
        if self._manejador is not None:
            self._manejador.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            log.addHandler(self._manejador)
            fitz = _pymupdf()
            self.anotar(
                f"{self.nombre} · versión {VERSION} · Python {sys.version.split()[0]} · {sys.platform}"
                f" · PyMuPDF {getattr(fitz, '__version__', 'no') if fitz else 'no'}"
            )
        return self

    def anotar(self, mensaje: str, excepcion: BaseException | None = None) -> None:
        """Escribe solo en el fichero, no en la consola ni en la ventana."""
        if self._manejador is None:
            return
        info = (type(excepcion), excepcion, excepcion.__traceback__) if excepcion else None
        nivel = logging.ERROR if excepcion else logging.INFO
        self._manejador.handle(log.makeRecord(log.name, nivel, __file__, 0, mensaje, (), info))

    def __exit__(self, tipo: Any, excepcion: BaseException | None, traza: Any) -> None:
        if self._manejador is None:
            return
        if excepcion is not None:
            self.anotar("La conversión no ha terminado", excepcion)
        log.removeHandler(self._manejador)
        self._manejador.close()
        self._manejador = None


def nombres_de_env(directorio: Path) -> set[str]:
    """Nombres de variable declarados en el `.env` (para saber de dónde sale cada clave)."""
    ruta = directorio / ".env"
    if not ruta.is_file():
        return set()
    try:
        texto = ruta.read_text(encoding="utf-8")
    except OSError:
        return set()
    nombres = set()
    for linea in texto.splitlines():
        linea = linea.strip()
        if linea and not linea.startswith("#") and "=" in linea:
            nombres.add(linea.partition("=")[0].strip())
    return nombres


def cargar_env(directorio: Path) -> None:
    """Carga un fichero .env (con python-dotenv si está, y si no a mano)."""
    ruta = directorio / ".env"
    if not ruta.is_file():
        return
    _ENV_CARGADOS.update(nombres_de_env(directorio))
    try:
        from dotenv import load_dotenv

        load_dotenv(ruta)
        log.debug("Variables cargadas de %s (python-dotenv)", ruta)
        return
    except ModuleNotFoundError:
        pass
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        nombre, _, valor = linea.partition("=")
        os.environ.setdefault(nombre.strip(), valor.strip().strip("'\""))
    log.debug("Variables cargadas de %s", ruta)


def ruta_libre(ruta: Path) -> Path:
    """Devuelve `ruta` o, si ya existe, la misma con sufijo -1, -2…"""
    if not ruta.exists():
        return ruta
    for n in range(1, 1000):
        candidata = ruta.with_name(f"{ruta.stem}-{n}{ruta.suffix}")
        if not candidata.exists():
            return candidata
    raise ErrorDeUso(f"Demasiados ficheros llamados {ruta.stem}-N{ruta.suffix}.")


def rgb(hexadecimal: str) -> RGBColor:
    """'1F3864' o '#1F3864' → RGBColor."""
    return RGBColor.from_string(hexadecimal.lstrip("#").upper())


def aclarar(hexadecimal: str, factor: float) -> str:
    """Aclara un color hacia el blanco (factor 0 = igual, 1 = blanco)."""
    h = hexadecimal.lstrip("#")
    canales = (int(h[i : i + 2], 16) for i in (0, 2, 4))
    return "".join(f"{round(c + (255 - c) * factor):02X}" for c in canales)


def normalizar_texto(valor: Any) -> str:
    """Convierte a texto plano de una línea, sin espacios sobrantes."""
    return re.sub(r"\s+", " ", str(valor or "")).strip()


def copiar_hondo(datos: dict[str, Any]) -> dict[str, Any]:
    """Copia un diccionario anidado de un solo nivel de profundidad."""
    return {k: (dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v) for k, v in datos.items()}


def fundir(base: dict[str, Any], encima: dict[str, Any]) -> dict[str, Any]:
    """Funde `encima` sobre `base` respetando los diccionarios anidados."""
    resultado = copiar_hondo(base)
    for clave, valor in encima.items():
        if isinstance(valor, dict) and isinstance(resultado.get(clave), dict):
            resultado[clave] = {**resultado[clave], **valor}
        else:
            resultado[clave] = valor
    return resultado


def luminancia(hexadecimal: str) -> float:
    """Luminancia percibida de un color (0 negro, 1 blanco)."""
    h = hexadecimal.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 3 bis. CLAVES DE API                                                     ║
# ╚═══════════════════════════════════════════════════════════════════════════╝
#
# Se puede tener más de una clave a mano —la del departamento y la personal,
# una por proyecto, una de prueba con poco saldo— y elegir cuál se usa en cada
# conversión, sin tocar el entorno ni editar ficheros.
#
# Se reconocen como claves las variables de entorno que se llamen
# ANTHROPIC_API_KEY o alguna variante suya (ANTHROPIC_API_KEY_UMH,
# ANTHROPIC_PERSONAL_API_KEY…), y también cualquier variable cuyo valor
# empiece por «sk-ant-». Las del fichero .env entran igual, y la app de
# escritorio añade a la lista las que haya guardado en el llavero de macOS.
#
# Una clave nunca se escribe entera en el registro ni en pantalla: se muestra
# su nombre y los cuatro últimos caracteres, que es lo que hace falta para
# distinguir dos claves sin enseñar ninguna.


@dataclass(frozen=True, slots=True)
class ClaveApi:
    """Una clave de API disponible, con su nombre y de dónde sale."""

    nombre: str  # ANTHROPIC_API_KEY_UMH, «llavero: personal»…
    valor: str
    origen: str  # "el entorno", "el fichero .env", "el llavero de macOS"

    @property
    def pista(self) -> str:
        """Los cuatro últimos caracteres. Ya no se enseña en ninguna parte; queda para quien lo use."""
        return f"…{self.valor[-4:]}" if len(self.valor) >= 4 else "…"

    @property
    def etiqueta(self) -> str:
        """
        Solo el nombre de la clave, sin de dónde sale.

        Las del llavero se registran como «llavero: ANTHROPIC_API_KEY_ARP»
        para que no choquen con una variable de entorno que se llame igual.
        Ese prefijo sirve para elegirla, no para enseñarla.
        """
        return self.nombre.split(": ", 1)[-1].strip() or self.nombre

    @property
    def descripcion(self) -> str:
        return f"{self.nombre} ({self.origen})"


# Claves que añade quien use el módulo (la app de escritorio, con el llavero).
_claves_externas: list[ClaveApi] = []


def registrar_clave(nombre: str, valor: str, origen: str) -> None:
    """Añade una clave a la lista de disponibles (la usa la app con el llavero)."""
    valor = (valor or "").strip()
    if not valor:
        return
    _claves_externas[:] = [c for c in _claves_externas if c.nombre != nombre]
    _claves_externas.append(ClaveApi(nombre=nombre, valor=valor, origen=origen))


def olvidar_claves_externas() -> None:
    """Vacía las claves añadidas con `registrar_clave`."""
    _claves_externas.clear()


def claves_disponibles() -> list[ClaveApi]:
    """
    Todas las claves a las que se puede echar mano, la preferida primero.

    Orden: la canónica ANTHROPIC_API_KEY, después el resto del entorno por
    orden alfabético, y al final las que haya registrado la app.
    """
    encontradas: list[ClaveApi] = []
    for nombre, valor in sorted(os.environ.items()):
        valor = (valor or "").strip()
        if not valor:
            continue
        es_clave = PATRON_VARIABLE_CLAVE.match(nombre) or (
            valor.startswith(PREFIJO_CLAVE) and "KEY" in nombre.upper()
        )
        if not es_clave:
            continue
        origen = "el fichero .env" if nombre in _ENV_CARGADOS else "el entorno"
        encontradas.append(ClaveApi(nombre=nombre, valor=valor, origen=origen))

    # La de siempre va primero; así, sin elegir nada, no cambia el comportamiento.
    encontradas.sort(key=lambda c: (c.nombre != VARIABLE_CLAVE, c.nombre))
    # Sin duplicar por valor: la misma clave en dos variables es una sola.
    vistas, unicas = set(), []
    for clave in [*encontradas, *_claves_externas]:
        if clave.valor not in vistas:
            vistas.add(clave.valor)
            unicas.append(clave)
    return unicas


def elegir_clave(nombre: str = "") -> ClaveApi:
    """
    Busca una clave por nombre; sin nombre, devuelve la preferida.

    El nombre puede ser el completo (`ANTHROPIC_API_KEY_UMH`), un sufijo
    cómodo de escribir (`UMH`) o la clave entera (útil para la app, que la
    saca del llavero).
    """
    disponibles = claves_disponibles()
    nombre = (nombre or "").strip()

    if nombre.startswith(PREFIJO_CLAVE):  # han pasado la clave entera
        conocida = next((c for c in disponibles if c.valor == nombre), None)
        return conocida or ClaveApi(nombre="clave indicada", valor=nombre, origen="quien llama")

    if not disponibles:
        raise ErrorDeUso(
            f"Falta la clave de API. Define {VARIABLE_CLAVE} en el entorno o en un\n"
            "fichero .env junto al script (copia .env.example). Se obtiene en\n"
            "https://console.anthropic.com → API Keys."
        )
    if not nombre:
        return disponibles[0]

    buscado = nombre.upper()
    for comparar in (
        lambda c: c.nombre.upper() == buscado,  # nombre exacto
        lambda c: c.nombre.upper().endswith("_" + buscado),  # sufijo: «UMH»
        lambda c: buscado in c.nombre.upper(),  # cualquier trozo
    ):
        elegida = next((c for c in disponibles if comparar(c)), None)
        if elegida is not None:
            return elegida

    lista = "\n".join(f"   · {c.nombre}  ({c.origen})" for c in disponibles)
    raise ErrorDeUso(f"No encuentro ninguna clave que se llame «{nombre}».\nDisponibles:\n{lista}")


_limites: dict[str, int] = {}
# Modelos cuyo tope sale del respaldo porque ni están en la tabla ni los ha
# dicho la API. Va aparte de `_limites` para que la interfaz pueda decir que
# el número es orientativo aunque ya esté en la caché.
_estimados: set[str] = set()


def max_tokens_del_modelo(modelo: str, clave: str = "", preguntar: bool = True) -> int:
    """
    Tope de tokens de salida que admite el modelo.

    Lo sabe la propia API: `/v1/models` devuelve «max_tokens» de cada modelo.
    Se consulta una vez por sesión (no gasta tokens) y se guarda en caché; si
    no hay clave o la consulta falla, se usa la tabla local, que puede
    quedarse corta cuando salga un modelo nuevo.
    """
    if modelo in _limites:
        return _limites[modelo]

    if preguntar:
        try:
            elegida = elegir_clave(clave)
            cliente = anthropic.Anthropic(api_key=elegida.valor, timeout=20.0, max_retries=1)
            for ficha in cliente.models.list(limit=100).data:
                tope = getattr(ficha, "max_tokens", None)
                if tope:
                    _limites[str(ficha.id)] = int(tope)
                    _estimados.discard(str(ficha.id))
            if modelo in _limites:
                log.debug("Tope de %s según la API: %d tokens", modelo, _limites[modelo])
                return _limites[modelo]
        except Exception as exc:  # noqa: BLE001 - sin red o sin clave: tabla local
            log.debug("No he podido preguntar los límites a la API: %s", exc, exc_info=True)

    tope = MAX_TOKENS_MODELO.get(modelo, MAX_TOKENS_RESPALDO)
    if modelo not in MAX_TOKENS_MODELO:
        _estimados.add(modelo)
    _limites[modelo] = tope
    return tope


def describir_modelo(modelo: str, clave: str = "", preguntar: bool = True) -> tuple[int, str]:
    """
    Tope de salida del modelo y una frase lista para enseñar en la interfaz.

    Devuelve `(tope, frase)`. Vive en el motor para que la ventana principal y
    las preferencias digan exactamente lo mismo, y para que baste con tocar
    MAX_TOKENS_MODELO y PRECIOS cuando cambien.
    """
    tope = max_tokens_del_modelo(modelo, clave, preguntar=preguntar)

    # Cada número se formatea por separado: un replace sobre la frase entera
    # cambiaría también la coma que separa los dos precios.
    miles = f"{tope:,}".replace(",", ".")
    tarifa = PRECIOS.get(modelo)
    precio = ""
    if tarifa:
        entrada = f"{tarifa[0]:.2f}".replace(".", ",")
        salida = f"{tarifa[1]:.2f}".replace(".", ",")
        precio = f" · {entrada} $/M de entrada y {salida} $/M de salida"

    frase = (
        f"{modelo or 'Este modelo'} admite hasta {miles} tokens de salida "
        f"por llamada{precio}"
    )
    if modelo in _estimados:
        # Ni está en la tabla ni lo ha dicho la API: no prometas un tope que no
        # sabemos. El motor consulta el de verdad al convertir.
        frase += " (estimado: este modelo no está en la tabla)"
    return tope, frase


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
    candidatas.append(DIR_PLANTILLAS_PPTX)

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
        from plantillas_pptx_incrustadas import PLANTILLAS  # noqa: PLC0415

        return dict(PLANTILLAS)
    except Exception:  # noqa: BLE001 - el script suelto puede no llevarlas
        try:
            from motor.plantillas_pptx_incrustadas import PLANTILLAS as DE_LA_APP  # noqa: PLC0415

            return dict(DE_LA_APP)
        except Exception:  # noqa: BLE001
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


def aviso_notas(cfg: Config) -> str:
    """
    Avisa si las notas del ponente no se van a poder escribir.

    python-pptx crea la vista de notas a partir de una plantilla suya
    (`templates/notesMaster.xml`). Es un dato del paquete, no código, así que
    un empaquetador que solo copie los `.py` deja la app sin ella y la
    conversión se cae **al final**, con la API ya pagada. Esto se mira antes de
    empezar; devuelve "" si está todo en su sitio.
    """
    if not cfg.notas:
        return ""
    try:
        instalar_respaldo_pptx()
        if _carpeta_de_plantillas_pptx() is not None or _plantillas_incrustadas():
            return ""
    except Exception as exc:  # noqa: BLE001 - informativo, nunca debe abortar
        log.debug("No he podido comprobar la plantilla de notas: %s", exc, exc_info=True)
        return ""
    miradas = "\n".join(f"     · {c}" for c in _carpetas_con_plantillas_pptx())
    return (
        "⚠ No encuentro «notesMaster.xml» en ninguna parte, así que la "
        "presentación se montará SIN notas del ponente.\n"
        "  He mirado en:\n" + miradas + "\n"
        "  Si usas la app empaquetada, reconstrúyela; si no, reinstala python-pptx."
    )


def ajustar_max_tokens(cfg: Config) -> None:
    """Baja `max_tokens` si se pasa del tope del modelo, avisando una vez."""
    tope = max_tokens_del_modelo(cfg.modelo, cfg.clave)
    if cfg.max_tokens > tope:
        log.warning(
            "⚠ %s admite como mucho %s tokens de salida por llamada; bajo el tope de %s a ese valor.",
            cfg.modelo,
            f"{tope:,}".replace(",", "."),
            f"{cfg.max_tokens:,}".replace(",", "."),
        )
        cfg.max_tokens = tope


def comprobar_clave(clave: str) -> tuple[bool, str]:
    """
    Pregunta a la API si la clave sirve, sin gastar tokens.

    Se pide la lista de modelos, que no consume nada, y se traduce el fallo a
    un motivo entendible. Devuelve (sirve, mensaje).
    """
    try:
        elegida = elegir_clave(clave)
    except ErrorDeUso as exc:
        return False, str(exc)
    try:
        cliente = anthropic.Anthropic(api_key=elegida.valor, timeout=30.0, max_retries=1)
        modelos = cliente.models.list(limit=1)
    except anthropic.AuthenticationError:
        return False, f"{elegida.nombre}: la clave no es válida o ha sido revocada."
    except anthropic.PermissionDeniedError:
        return False, f"{elegida.nombre}: la clave es válida pero no tiene permiso para esto."
    except anthropic.APIConnectionError:
        return False, f"{elegida.nombre}: no he podido conectar con la API (¿sin red?)."
    except Exception as exc:  # noqa: BLE001 - cualquier otro fallo, explicado
        log.debug("Se ignora un fallo (cualquier otro fallo, explicado)", exc_info=True)
        return False, f"{elegida.nombre}: {type(exc).__name__}: {exc}"
    cuantos = len(getattr(modelos, "data", []) or [])
    detalle = "y ve modelos disponibles" if cuantos else "aunque no ha devuelto modelos"
    return True, f"{elegida.nombre} funciona {detalle}."


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 3 quater. PERFILES DE REDACCIÓN                                          ║
# ╚═══════════════════════════════════════════════════════════════════════════╝
#
# Una plantilla dice cómo se ve la presentación; un perfil, cómo está escrita:
# para quién, con qué tono y con qué instrucciones adicionales. Son los parámetros que
# se repiten clase tras clase («alumnos de primero, sin base previa», «máster,
# con criterio de diseño») y que, escribiéndolos a mano cada vez, acaban
# saliendo distintos.
#
# Se guardan como JSON junto a las plantillas, para que viajen con ellas.


@dataclass(slots=True)
class Perfil:
    """Para quién y cómo se redacta: lo que no decide la plantilla."""

    nombre: str = ""
    descripcion: str = ""
    idioma: str = ""
    publico: str = ""
    tono: str = ""
    instrucciones: str = ""  # instrucciones adicionales, libres, que se añaden al prompt
    # Lo que la app de escritorio guarda además: plantilla, figuras, SVG, repaso
    # y extras. El motor no lo usa; lo conserva tal cual para que ida y vuelta
    # por el fichero no lo pierdan.
    opciones: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def desde_json(cls, datos: dict[str, Any], nombre: str) -> Perfil:
        opciones = datos.get("opciones")
        return cls(
            nombre=str(datos.get("nombre") or nombre),
            descripcion=str(datos.get("descripcion") or ""),
            idioma=str(datos.get("idioma") or ""),
            publico=str(datos.get("publico") or ""),
            tono=str(datos.get("tono") or ""),
            instrucciones=str(datos.get("instrucciones") or ""),
            opciones=dict(opciones) if isinstance(opciones, dict) else {},
        )

    def a_json(self) -> dict[str, Any]:
        datos: dict[str, Any] = {
            "nombre": self.nombre,
            "descripcion": self.descripcion,
            "idioma": self.idioma,
            "publico": self.publico,
            "tono": self.tono,
            "instrucciones": self.instrucciones,
        }
        if self.opciones:
            datos["opciones"] = self.opciones
        return datos

    def aplicar(self, cfg: Config) -> None:
        """Vuelca el perfil en la configuración, sin pisar lo que esté vacío."""
        if self.idioma:
            cfg.idioma = self.idioma
        if self.publico:
            cfg.publico = self.publico
        if self.tono:
            cfg.tono = self.tono
        if self.instrucciones:
            cfg.instrucciones = self.instrucciones


# ── Historial de conversiones ────────────────────────────────────────────────
#
# Una línea JSON por conversión, en un fichero que solo crece por el final. Al
# cabo de un cuatrimestre lo que se quiere saber es sencillo: qué convertí, con
# qué modelo, cuánto me costó y dónde quedó, y cuánto llevo este mes.
#
# Append-only y una línea por apunte a propósito: dos conversiones a la vez no
# se pisan, y una línea corrupta se salta sin perder el resto del fichero.

# Tope de apuntes que se guardan. Al pasarse se recortan los más antiguos: un
# historial de dos mil conversiones ya ha dejado de ser un historial.
MAX_APUNTES: Final[int] = 2_000


@dataclass(frozen=True, slots=True)
class Apunte:
    """Una conversión, tal como queda anotada en el historial."""

    fecha: str  # ISO 8601 con zona, para poder ordenar y agrupar por mes
    pdf: str
    paginas: int
    diapositivas: int
    modelo: str
    modo: str
    plantilla: str
    salida: str
    entrada: int
    salida_tokens: int
    coste: float | None
    segundos: float

    def a_json(self) -> dict[str, Any]:
        return {
            "fecha": self.fecha,
            "pdf": self.pdf,
            "paginas": self.paginas,
            "diapositivas": self.diapositivas,
            "modelo": self.modelo,
            "modo": self.modo,
            "plantilla": self.plantilla,
            "salida": self.salida,
            "entrada": self.entrada,
            "salida_tokens": self.salida_tokens,
            "coste": self.coste,
            "segundos": round(self.segundos, 1),
        }

    @staticmethod
    def desde_json(datos: dict[str, Any]) -> Apunte:
        return Apunte(
            fecha=str(datos.get("fecha") or ""),
            pdf=str(datos.get("pdf") or ""),
            paginas=int(datos.get("paginas") or 0),
            diapositivas=int(datos.get("diapositivas") or 0),
            modelo=str(datos.get("modelo") or ""),
            modo=str(datos.get("modo") or ""),
            plantilla=str(datos.get("plantilla") or ""),
            salida=str(datos.get("salida") or ""),
            entrada=int(datos.get("entrada") or 0),
            salida_tokens=int(datos.get("salida_tokens") or 0),
            coste=None if datos.get("coste") is None else float(datos["coste"]),
            segundos=float(datos.get("segundos") or 0.0),
        )

    @property
    def mes(self) -> str:
        """«2026-12», para agrupar. Vacío si la fecha no se entiende."""
        return self.fecha[:7] if len(self.fecha) >= 7 else ""

    def coste_escrito(self) -> str:
        if self.coste is None:
            return "—"
        if self.coste < 0.01:
            return "<0,01 $"
        return f"{self.coste:.2f} $".replace(".", ",")


def ruta_historial() -> Path:
    """El fichero del historial, junto a las plantillas y los perfiles."""
    carpeta = carpeta_de_plantillas()
    if carpeta is None or not carpeta.is_dir():
        carpeta = carpeta_de_datos()
    return carpeta / "historial.jsonl"


def anotar_en_historial(apunte: Apunte, ruta: Path | None = None) -> Path | None:
    """
    Añade un apunte al historial. Nunca interrumpe una conversión.

    Si el fichero no se puede escribir —carpeta de solo lectura, disco lleno—
    se avisa y se sigue: el historial es una comodidad, no parte del trabajo.
    """
    destino = ruta or ruta_historial()
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        with destino.open("a", encoding="utf-8") as fichero:
            fichero.write(json.dumps(apunte.a_json(), ensure_ascii=False) + "\n")
    except OSError as exc:
        log.debug("No he podido anotar en el historial (%s): %s", destino, exc)
        return None
    _recortar_historial(destino)
    return destino


def _recortar_historial(ruta: Path) -> None:
    """Deja solo los MAX_APUNTES más recientes, si se ha pasado."""
    try:
        lineas = ruta.read_text(encoding="utf-8").splitlines()
        if len(lineas) <= MAX_APUNTES:
            return
        ruta.write_text("\n".join(lineas[-MAX_APUNTES:]) + "\n", encoding="utf-8")
    except OSError:
        pass


def leer_historial(ruta: Path | None = None) -> list[Apunte]:
    """
    Los apuntes del historial, del más reciente al más antiguo.

    Una línea que no se entienda se salta: un fichero a medio escribir no debe
    impedir ver las cien conversiones anteriores.
    """
    origen = ruta or ruta_historial()
    if not origen.is_file():
        return []
    apuntes: list[Apunte] = []
    try:
        lineas = origen.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        log.debug("No he podido leer el historial: %s", exc)
        return []
    for linea in lineas:
        linea = linea.strip()
        if not linea:
            continue
        try:
            datos = json.loads(linea)
        except json.JSONDecodeError:
            continue
        if isinstance(datos, dict):
            apuntes.append(Apunte.desde_json(datos))
    apuntes.sort(key=lambda a: a.fecha, reverse=True)
    return apuntes


def borrar_historial(ruta: Path | None = None) -> bool:
    """Vacía el historial. Devuelve si había algo que borrar."""
    destino = ruta or ruta_historial()
    if not destino.is_file():
        return False
    try:
        destino.unlink()
    except OSError:
        return False
    return True


def resumen_de_mes(apuntes: Sequence[Apunte], mes: str = "") -> tuple[int, float, bool]:
    """
    Cuántas conversiones y cuánto en ese mes («2026-12»; vacío = el actual).

    El tercer valor dice si algún apunte no tenía coste conocido (un modelo sin
    tarifa en su día), para no dar por exacto un total que no lo es.
    """
    objetivo = mes or datetime.now().strftime("%Y-%m")
    delmes = [a for a in apuntes if a.mes == objetivo]
    total = sum(a.coste for a in delmes if a.coste is not None)
    incompleto = any(a.coste is None for a in delmes)
    return len(delmes), total, incompleto


def anotar_conversion(
    cfg: Config, guion: Guion, salida: Path, segundos: float, paginas: int = 0
) -> Path | None:
    """
    Anota en el historial una conversión que acaba de terminar bien.

    Toma el nombre del PDF de la propia Config para que la pueda llamar
    cualquiera de los caminos que acaban en un .pptx —conversión entera, guion
    repasado, reconstrucción desde JSON— sin arrastrar un InfoPdf hasta allí.
    """
    if not cfg.historial:
        return None
    apunte = Apunte(
        fecha=datetime.now().astimezone().isoformat(timespec="seconds"),
        pdf=cfg.pdf.name if cfg.pdf else (guion.origen or "—"),
        paginas=paginas,
        diapositivas=len(guion.diapositivas),
        modelo=cfg.modelo,
        modo=cfg.modo,
        plantilla=str(getattr(cfg.plantilla, "nombre", "") or ""),
        salida=str(salida),
        entrada=cfg.contador.entrada,
        salida_tokens=cfg.contador.salida,
        coste=cfg.contador.coste(cfg.modelo),
        segundos=segundos,
    )
    return anotar_en_historial(apunte)


def carpeta_perfiles() -> Path:
    """Dónde viven los perfiles: junto a las plantillas."""
    propia = carpeta_de_plantillas()
    if propia is not None and propia.is_dir():
        return propia / "perfiles"
    return carpeta_de_datos() / "perfiles"


def _nombre_de_perfil(ruta: Path) -> str:
    """El nombre que lleva dentro el perfil; si no se puede leer, el del fichero."""
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ruta.stem
    if not isinstance(datos, dict):
        return ruta.stem
    return str(datos.get("nombre") or "").strip() or ruta.stem


def perfiles_disponibles() -> dict[str, Path]:
    """
    Nombre → ruta de los perfiles guardados.

    El nombre es el que lleva dentro el JSON, que es como lo escribió quien lo
    guardó («SCTR»), no el del fichero, que va en minúsculas y con guiones
    porque tiene que valer a la vez como nombre de fichero y como argumento de
    `--perfil`. Si dos perfiles distintos se llamaran igual, el segundo se
    queda con el nombre de su fichero para no desaparecer de la lista.
    """
    encontrados: dict[str, Path] = {}
    for carpeta in (carpeta_perfiles(), DIR_PLANTILLAS_LOCAL / "perfiles"):
        if carpeta.is_dir():
            for ruta in sorted(carpeta.glob("*.json")):
                nombre = _nombre_de_perfil(ruta)
                if encontrados.get(nombre, ruta) != ruta:
                    nombre = ruta.stem
                encontrados.setdefault(nombre, ruta)
    return encontrados


def cargar_perfil(nombre: str) -> Perfil:
    """Carga un perfil por nombre o por ruta."""
    if not nombre:
        return Perfil()
    candidatas = [Path(nombre).expanduser()]
    for carpeta in (carpeta_perfiles(), DIR_PLANTILLAS_LOCAL / "perfiles"):
        candidatas += [carpeta / nombre, carpeta / f"{nombre}.json"]
    ruta = next((c for c in candidatas if c.is_file()), None)
    if ruta is None:
        # Puede llegar con el nombre que se lee en la lista («SCTR») en vez del
        # que tiene el fichero («sctr»): se busca también por ahí.
        guardados = perfiles_disponibles()
        buscado = nombre.strip().casefold()
        ruta = guardados.get(nombre) or next(
            (r for n, r in guardados.items() if n.casefold() == buscado), None
        )
    if ruta is None:
        disponibles = ", ".join(perfiles_disponibles()) or "ninguno"
        raise ErrorDeUso(
            f"No encuentro el perfil «{nombre}».\nDisponibles: {disponibles}.\n"
            f"Se buscan en {carpeta_perfiles()}."
        )
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ErrorDeUso(f"El perfil «{ruta.name}» no es un JSON válido: {exc}") from exc
    if not isinstance(datos, dict):
        raise ErrorDeUso(f"El perfil «{ruta.name}» debería ser un objeto JSON.")
    return Perfil.desde_json(datos, ruta.stem)


def _nombre_de_fichero(nombre: str) -> str:
    """
    El nombre de un perfil, convertido en algo que valga como nombre de fichero.

    Las tildes y la eñe se reducen a su letra de base antes de limpiar, porque
    si no desaparecían y dejaban agujeros: «Técnico» se guardaba como
    «t-cnico» y «Año 1» como «a-o-1».
    """
    base = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")


def guardar_perfil(perfil: Perfil, destino: Path | None = None) -> Path:
    """Guarda un perfil con el nombre que lleve dentro."""
    nombre = _nombre_de_fichero(perfil.nombre)
    if not nombre:
        raise ErrorDeUso("El perfil necesita un nombre.")
    carpeta = destino or carpeta_perfiles()
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
    except OSError:
        carpeta = DIR_PLANTILLAS_LOCAL / "perfiles"
        carpeta.mkdir(parents=True, exist_ok=True)
    # Si ya existe un perfil que se llama así, se actualiza el suyo aunque su
    # fichero tenga otro nombre: volver a guardar no debe dejar dos perfiles
    # iguales en la lista. Solo vale si vive en esta misma carpeta: los que
    # vienen dentro de la app no se tocan, se copian a la del usuario.
    anterior = perfiles_disponibles().get(perfil.nombre) if destino is None else None
    if anterior is not None and anterior.parent != carpeta:
        anterior = None
    ruta = anterior or carpeta / f"{nombre}.json"
    ruta.write_text(
        json.dumps(perfil.a_json(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return ruta


def borrar_perfil(nombre: str) -> bool:
    """Quita un perfil guardado. Devuelve si había algo que borrar."""
    ruta = perfiles_disponibles().get(nombre)
    if ruta is None:
        return False
    try:
        ruta.unlink()
    except OSError:
        return False
    return True


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 3 quinquies. PLANTILLAS                                                  ║
# ╚═══════════════════════════════════════════════════════════════════════════╝


def carpetas_plantillas() -> list[Path]:
    """Carpetas donde se buscan plantillas, en orden de preferencia."""
    propia = carpeta_de_plantillas()
    carpetas = ([propia] if propia else []) + [DIR_PLANTILLAS_LOCAL]
    vistas, unicas = set(), []
    for carpeta in carpetas:
        if carpeta.is_dir() and carpeta not in vistas:
            vistas.add(carpeta)
            unicas.append(carpeta)
    return unicas


def plantillas_disponibles() -> dict[str, Path]:
    """Nombre → ruta de las plantillas encontradas (la primera carpeta manda)."""
    encontradas: dict[str, Path] = {}
    for carpeta in carpetas_plantillas():
        for ruta in sorted(carpeta.glob("*.json")):
            encontradas.setdefault(ruta.stem, ruta)
    return encontradas


def cargar_plantilla(nombre: str) -> Plantilla:
    """
    Carga una plantilla por nombre o por ruta.

    Se busca, en este orden: la ruta tal cual, `<carpeta>/<nombre>` y
    `<carpeta>/<nombre>.json` en cada carpeta de plantillas.
    """
    if not nombre:
        return Plantilla()

    candidatas: list[Path] = [Path(nombre).expanduser()]
    for carpeta in carpetas_plantillas():
        candidatas += [carpeta / nombre, carpeta / f"{nombre}.json"]

    ruta = next((c for c in candidatas if c.is_file()), None)
    if ruta is None:
        disponibles = ", ".join(plantillas_disponibles()) or "ninguna"
        raise ErrorDeUso(
            f"No encuentro la plantilla «{nombre}».\n"
            f"Disponibles: {disponibles}.\n"
            f"Se buscan en {DIR_PLANTILLAS} y en {DIR_PLANTILLAS_LOCAL}."
        )

    if ruta.suffix.lower() == ".pptx":
        raise ErrorDeUso(
            f"«{ruta.name}» es una presentación, no una plantilla. Conviértela con:\n"
            f"    python pdf_a_pptx.py --crear-plantilla {ruta}"
        )
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ErrorDeUso(f"La plantilla «{ruta.name}» no es un JSON válido: {exc}") from exc
    if not isinstance(datos, dict):
        raise ErrorDeUso(f"La plantilla «{ruta.name}» debería ser un objeto JSON.")

    plantilla = Plantilla(datos=fundir(PLANTILLA_BASE, datos), ruta=ruta)
    plantilla.datos.setdefault("nombre", ruta.stem)

    for clave, valor in plantilla.datos.get("colores", {}).items():
        if not re.fullmatch(r"#?[0-9A-Fa-f]{6}", str(valor)):
            raise ErrorDeUso(
                f"El color «{clave}» de la plantilla «{ruta.name}» no es un hexadecimal "
                f"de 6 dígitos: {valor!r}"
            )
    log.debug("Plantilla «%s» cargada de %s", plantilla.nombre, ruta)
    return plantilla


def listar_plantillas() -> int:
    """Muestra las plantillas disponibles y de dónde salen."""
    disponibles = plantillas_disponibles()
    print("\nCarpetas de plantillas:")
    for carpeta in carpetas_plantillas():
        print(f"  {carpeta}")
    if not carpetas_plantillas():
        print("  (ninguna; se usan las plantillas que trae el programa)")

    print("\nPlantillas (--plantilla <nombre>):\n")
    print(f"  {'(sin plantilla)':20} {PLANTILLA_BASE['descripcion']}")
    for nombre, ruta in disponibles.items():
        try:
            descripcion = json.loads(ruta.read_text(encoding="utf-8")).get("descripcion", "")
        except Exception:  # noqa: BLE001 - el JSON roto se avisa al usarla
            log.debug("Se ignora un fallo (el JSON roto se avisa al usarla)", exc_info=True)
            descripcion = "(no se ha podido leer)"
        print(f"  {nombre:20} {descripcion}")
    print(
        "\nPara crear una a partir de una presentación tuya:\n"
        "  python pdf_a_pptx.py --crear-plantilla presentacion.pptx\n"
    )
    return 0


def saturacion(hexadecimal: str) -> float:
    """Diferencia entre el canal mayor y el menor: 0 en los grises."""
    h = hexadecimal.lstrip("#")
    canales = [int(h[i : i + 2], 16) for i in (0, 2, 4)]
    return (max(canales) - min(canales)) / 255


@dataclass(slots=True)
class RasgosPptx:
    """Lo que se puede medir de una presentación para deducir su plantilla."""

    texto: Counter = field(default_factory=Counter)  # color de texto → veces
    relleno: Counter = field(default_factory=Counter)  # color de relleno → veces
    fondos: Counter = field(default_factory=Counter)  # fondo de diapositiva → veces
    tamanos: Counter = field(default_factory=Counter)  # cuerpo en puntos → veces
    fuentes: Counter = field(default_factory=Counter)
    repetidos: Counter = field(default_factory=Counter)  # textos que salen en casi todas
    color_mayor: str = ""  # color del texto más grande (suele ser el del título)
    tamano_mayor: int = 0


def _rasgos_de_presentacion(presentacion: Any) -> RasgosPptx:  # Any: `Presentation` de python-pptx es una función, no un tipo
    """Recorre el .pptx y recoge colores, tamaños, tipografías y textos fijos."""
    r = RasgosPptx()
    for slide in presentacion.slides:
        try:
            if slide.background.fill.type == 1:
                r.fondos[str(slide.background.fill.fore_color.rgb)] += 1
        except Exception:  # noqa: BLE001 - el fondo puede heredarse del patrón
            log.debug("Se ignora un fallo (el fondo puede heredarse del patrón)", exc_info=True)
            pass
        for forma in slide.shapes:
            try:
                if forma.fill.type == 1:
                    r.relleno[str(forma.fill.fore_color.rgb)] += 1
            except Exception:  # noqa: BLE001 - degradados, imágenes, herencia
                log.debug("Se ignora un fallo (degradados, imágenes, herencia)", exc_info=True)
                pass
            if not forma.has_text_frame:
                continue
            entero = normalizar_texto(forma.text_frame.text)
            if 10 < len(entero) < 120:
                r.repetidos[entero] += 1
            for parrafo in forma.text_frame.paragraphs:
                if not parrafo.text.strip():
                    continue
                fuente = parrafo.runs[0].font if parrafo.runs else parrafo.font
                if fuente.name:
                    r.fuentes[fuente.name] += 1
                puntos = round(fuente.size.pt) if fuente.size else 0
                if puntos:
                    r.tamanos[puntos] += 1
                try:
                    color = str(fuente.color.rgb)
                except Exception:  # noqa: BLE001 - colores de tema, sin RGB directo
                    log.debug("Se ignora un fallo (colores de tema, sin RGB directo)", exc_info=True)
                    continue
                r.texto[color] += 1
                if puntos > r.tamano_mayor:
                    r.tamano_mayor, r.color_mayor = puntos, color
    return r


def crear_plantilla_desde_pptx(origen: Path, nombre: str | None, destino: Path | None) -> int:
    """
    Deduce una plantilla JSON a partir de una presentación existente.

    Mira los colores, tipografías y tamaños más repetidos y los reparte entre
    los papeles que usa el script. Es un punto de partida: conviene abrir el
    JSON y ajustarlo.
    """
    if not origen.is_file():
        raise ErrorDeUso(f"No encuentro la presentación: {origen}")
    if origen.suffix.lower() not in {".pptx", ".potx"}:
        raise ErrorDeUso(f"«{origen.name}» no es un .pptx.")
    try:
        presentacion = Presentation(str(origen))
    except Exception as exc:  # noqa: BLE001 - fichero corrupto o no soportado
        raise ErrorDeUso(f"No puedo abrir «{origen.name}»: {exc}") from exc
    if not presentacion.slides:
        raise ErrorDeUso(f"«{origen.name}» no tiene diapositivas que analizar.")

    r = _rasgos_de_presentacion(presentacion)
    if not r.texto:
        raise ErrorDeUso(
            f"«{origen.name}» no usa colores de texto explícitos (van por tema), "
            "así que no puedo deducir la plantilla. Créala a mano copiando una de ejemplo."
        )

    textos = [c for c, _ in r.texto.most_common()]
    rellenos = [c for c, _ in r.relleno.most_common()]
    fondos_oscuros = [c for c, _ in r.fondos.most_common() if luminancia(c) < 0.3]

    # El principal es el azul (o el color que sea) de los fondos oscuros; si no
    # hay ninguno, el del texto más grande, que casi siempre es el del título.
    principal = fondos_oscuros[0] if fondos_oscuros else (r.color_mayor or textos[0])

    # El acento aparece a la vez como texto y como relleno: etiquetas, iconos,
    # encabezados. Eso lo distingue del color del cuerpo de texto.
    acento = next(
        (c for c in textos if c in r.relleno and c != principal and 0.08 < luminancia(c) < 0.6),
        next((c for c in rellenos if 0.08 < luminancia(c) < 0.6 and c != principal), principal),
    )
    texto = next((c for c in textos if luminancia(c) < 0.35 and c not in {principal, acento}), principal)
    suave = next(
        (c for c in textos if 0.25 < luminancia(c) < 0.72 and saturacion(c) < 0.35 and c != acento),
        "595959",
    )
    claros = [c for c in rellenos if luminancia(c) > 0.86 and c != "FFFFFF"]
    tarjeta = claros[0] if claros else "F4F6FA"
    banda = next((c for c in claros if c != tarjeta), tarjeta)
    oscura = next((c for c in rellenos if luminancia(c) < 0.25 and c != principal), principal)
    sobre_oscuro = next((c for c in textos if 0.55 < luminancia(c) < 0.95), "8DB8E8")
    texto_sobre_oscuro = next(
        (c for c in textos if 0.7 < luminancia(c) < 0.99 and c != sobre_oscuro), sobre_oscuro
    )
    acento_claro = next(
        (c for c in rellenos if 0.4 < luminancia(c) < 0.8 and saturacion(c) > 0.2), sobre_oscuro
    )

    tipografia = r.fuentes.most_common(1)[0][0] if r.fuentes else "Arial"

    # Tamaños: el mayor es el de la portada; el del título es el mayor que se
    # repite; el pie, el más pequeño; el cuerpo, el mayor de los intermedios.
    umbral = max(3, round(0.04 * sum(r.tamanos.values())))
    habituales = sorted(t for t, n in r.tamanos.items() if n >= umbral)
    titulo_portada = r.tamano_mayor or 40
    titulo = max((t for t in habituales if t <= titulo_portada - 4), default=max(24, titulo_portada - 8))
    pie = min(habituales, default=9)
    kicker = next((t for t in habituales if t > pie), pie + 1)
    cuerpo = max((t for t in habituales if 14 <= t <= 22), default=18)

    # Un texto corto que se repite en casi todas las diapositivas es el pie.
    pie_detectado = next(
        (t for t, n in r.repetidos.most_common(3) if n >= max(3, len(presentacion.slides) * 0.5)), ""
    )
    asignatura = ""
    if "·" in pie_detectado:
        # «Título de la presentación · Asignatura» → se generaliza con marcadores
        # para que el pie siga valiendo en otras presentaciones.
        asignatura = pie_detectado.split("·")[-1].strip()
        pie_detectado = "{titulo} · {asignatura}"

    try:  # ¿la primera diapositiva tiene fondo oscuro?
        portada_oscura = luminancia(str(presentacion.slides[0].background.fill.fore_color.rgb)) < 0.35
    except Exception:  # noqa: BLE001 - fondo heredado del patrón
        log.debug("Se ignora un fallo (fondo heredado del patrón)", exc_info=True)
        portada_oscura = bool(fondos_oscuros)

    nombre_final = nombre or re.sub(r"[^a-z0-9]+", "-", origen.stem.lower()).strip("-") or "plantilla"
    datos = {
        "nombre": nombre_final,
        "descripcion": f"Deducida de {origen.name} el {date.today():%d/%m/%Y}",
        "diapositiva": {
            "ancho_pulgadas": round((presentacion.slide_width or 0) / 914400, 3),
            "alto_pulgadas": round((presentacion.slide_height or 0) / 914400, 3),
            "margen": 0.6,
        },
        "colores": {
            "principal": principal,
            "acento": acento,
            "acento_claro": acento_claro,
            "sobre_oscuro": sobre_oscuro,
            "texto_sobre_oscuro": texto_sobre_oscuro,
            "tarjeta_oscura": oscura,
            "tarjeta": tarjeta,
            "banda": banda,
            "texto": texto,
            "texto_suave": suave,
            "fondo": "FFFFFF",
        },
        "tipografia": {"titulos": tipografia, "cuerpo": tipografia},
        "tamanos": {
            "titulo_portada": titulo_portada,
            "subtitulo_portada": max(16, round(titulo_portada * 0.5)),
            "kicker": kicker,
            "titulo": titulo,
            "subtitulo": max(12, kicker + 3),
            "cuerpo": cuerpo,
            "cuerpo_minimo": max(11, cuerpo - 6),
            "cita": max(20, titulo - 4),
            "banda": max(13, cuerpo - 3),
            "pie": pie,
        },
        "estilo": {
            "portada_oscura": portada_oscura,
            "cierre_oscuro": portada_oscura,
            "kicker": True,
            "filete": False,
            "banda_remate": bool(banda and banda != tarjeta),
            "tarjetas_columnas": True,
            "encabezado_columna": "solido",
            "numero_diapositiva": True,
            "vinetas": ["▪", "–", "·"],
        },
        "pie": pie_detectado or "{titulo} · {asignatura}",
        "asignatura": asignatura,
        "base_pptx": None,
    }

    propia = DIR_PLANTILLAS.expanduser() if DIR_PLANTILLAS else None
    carpeta = destino or (propia if propia is not None and propia.is_dir() else DIR_PLANTILLAS_LOCAL)
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ErrorDeUso(f"No puedo crear la carpeta de plantillas «{carpeta}»: {exc}") from exc
    ruta = ruta_libre(carpeta / f"{nombre_final}.json")
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n✓ Plantilla «{ruta.stem}» creada en {ruta}\n")
    print(f"  Tipografía   {tipografia}")
    print(f"  Principal    #{principal}      Acento   #{acento}")
    print(f"  Texto        #{texto}      Suave    #{suave}")
    print(f"  Tarjeta      #{tarjeta}      Banda    #{banda}")
    print(f"  Portada      {'oscura' if portada_oscura else 'clara'}")
    if pie_detectado:
        print(f"  Pie          «{pie_detectado}»")
    print(
        "\n  Es una deducción: abre el JSON y ajusta lo que no encaje.\n"
        f"  Úsala con:  python pdf_a_pptx.py apunte.pdf --plantilla {ruta.stem}\n"
    )
    return 0


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 4. LECTURA DEL PDF                                                       ║
# ╚═══════════════════════════════════════════════════════════════════════════╝


@dataclass(slots=True)
class InfoPdf:
    """Lo que necesitamos saber del PDF antes de decidir cómo procesarlo."""

    ruta: Path
    paginas: int
    megabytes: float
    caracteres: int
    titulo_metadatos: str = ""

    @property
    def caracteres_por_pagina(self) -> float:
        return self.caracteres / self.paginas if self.paginas else 0.0

    @property
    def parece_escaneado(self) -> bool:
        return self.caracteres_por_pagina < UMBRAL_CARACTERES_POR_PAGINA


_lectores: dict[tuple[str, str | None], PdfReader] = {}


def abrir_pdf(ruta: Path, contrasena: str | None = None) -> PdfReader:
    """
    Abre el PDF (descifrándolo si hace falta) y lo deja en caché.

    La caché evita releer el fichero en cada lote y en cada figura, que es lo
    que más veces se hace durante una conversión.
    """
    clave = (str(ruta.resolve() if ruta.exists() else ruta), contrasena)
    if clave in _lectores:
        return _lectores[clave]

    if not ruta.is_file():
        raise ErrorDeUso(f"No encuentro el fichero: {ruta}")
    if ruta.suffix.lower() != ".pdf":
        raise ErrorDeUso(f"«{ruta.name}» no parece un PDF (extensión {ruta.suffix!r}).")
    try:
        lector = PdfReader(str(ruta))
    except Exception as exc:  # pypdf lanza excepciones variadas
        raise ErrorDeUso(f"No puedo leer «{ruta.name}»: {exc}") from exc

    if lector.is_encrypted:
        candidatas = [c for c in (contrasena, "") if c is not None]
        for intento in candidatas:
            try:
                if lector.decrypt(intento):
                    break
            except Exception:  # noqa: BLE001 - da igual el motivo, probamos la siguiente
                log.debug("Se ignora un fallo (da igual el motivo, probamos la siguiente)", exc_info=True)
                continue
        else:
            raise ErrorDeUso(
                f"«{ruta.name}» está protegido con contraseña. "
                "Pásala con --contrasena o guarda una copia sin protección."
            )

    if not lector.pages:
        raise ErrorDeUso(f"«{ruta.name}» no tiene páginas.")
    _lectores[clave] = lector
    return lector


def texto_de_pagina(lector: PdfReader, indice: int) -> str:
    """Texto de una página; cadena vacía si no se puede extraer."""
    try:
        return (lector.pages[indice].extract_text() or "").strip()
    except Exception as exc:  # noqa: BLE001 - una página rota no debe abortar todo
        log.debug("Página %d sin texto extraíble: %s", indice + 1, exc, exc_info=True)
        return ""


def analizar_pdf(ruta: Path, contrasena: str | None = None) -> InfoPdf:
    """Recoge número de páginas, tamaño y cantidad de texto extraíble."""
    lector = abrir_pdf(ruta, contrasena)
    # Muestreamos hasta 10 páginas repartidas: evita leer un PDF enorme entero.
    total = len(lector.pages)
    muestras = min(10, total)
    indices = sorted({round(i * (total - 1) / max(1, muestras - 1)) for i in range(muestras)})
    muestra = sum(len(texto_de_pagina(lector, i)) for i in indices)
    caracteres = round(muestra * total / max(len(indices), 1))
    titulo = ""
    try:
        titulo = normalizar_texto(str(getattr(lector.metadata, "title", None) or ""))
    except Exception:  # noqa: BLE001 - metadatos corruptos
        log.debug("Se ignora un fallo (metadatos corruptos)", exc_info=True)
        pass
    return InfoPdf(
        ruta=ruta,
        paginas=total,
        megabytes=ruta.stat().st_size / 1_048_576,
        caracteres=caracteres,
        titulo_metadatos=titulo,
    )


def decidir_modo(info: InfoPdf, pedido: str) -> str:
    """Resuelve el modo de lectura definitivo y explica la decisión."""
    if pedido not in {"auto", "documento", "texto"}:
        raise ErrorDeUso(f"Modo de lectura desconocido: {pedido!r}")

    if info.parece_escaneado:
        if pedido == "texto":
            log.warning(
                "⚠ El PDF apenas tiene texto extraíble (%.0f caracteres por página): "
                "uso el modo «documento» aunque hayas pedido «texto».",
                info.caracteres_por_pagina,
            )
        return "documento"

    if pedido != "auto":
        return pedido

    if info.paginas <= LIMITE_PAGINAS_MODO_DOCUMENTO and info.megabytes <= LIMITE_MB_PETICION:
        return "documento"
    log.info(
        "PDF largo (%d páginas): leo solo el texto para abaratar la conversión. "
        "Usa --modo documento si quieres que el modelo vea también las figuras.",
        info.paginas,
    )
    return "texto"


def partir_en_lotes(total: int, tamano: int, rango: tuple[int, int] | None) -> list[tuple[int, int]]:
    """Divide las páginas en lotes [inicio, fin] 1-based inclusivos."""
    primera, ultima = rango or (1, total)
    primera, ultima = max(1, primera), min(total, ultima)
    if primera > ultima:
        raise ErrorDeUso(f"Rango de páginas vacío: {primera}-{ultima} de {total}.")
    return [(i, min(i + tamano - 1, ultima)) for i in range(primera, ultima + 1, tamano)]


def bloques_del_pdf(ruta: Path, contrasena: str | None = None) -> list[tuple[str, int]]:
    """
    Bloques temáticos del PDF según su propio índice, con su página de inicio.

    Muchos apuntes y transparencias traen marcadores (el índice lateral que
    enseña el lector de PDF). Cuando están, son la mejor fuente posible de los
    bloques: los escribió quien hizo el documento. Se toman solo los de primer
    nivel; los subapartados harían una presentación con una sección cada dos
    diapositivas.

    Si el PDF no trae marcadores se devuelve una lista vacía, y entonces los
    bloques los escribe quien convierte (o no se usan y decide el modelo).
    """
    lector = abrir_pdf(ruta, contrasena)
    try:
        indice = lector.outline
    except Exception:  # noqa: BLE001 - marcadores corruptos o ausentes
        log.debug("Se ignora un fallo (marcadores corruptos o ausentes)", exc_info=True)
        return []

    bloques: list[tuple[str, int]] = []
    for entrada in indice or []:
        if isinstance(entrada, list):
            continue  # es un subnivel del marcador anterior: no nos interesa
        titulo = normalizar_texto(getattr(entrada, "title", "") or "")
        if not titulo:
            continue
        try:
            destino_pagina = lector.get_destination_page_number(entrada)
            if destino_pagina is None:
                continue
            pagina = destino_pagina + 1
        except Exception:  # noqa: BLE001 - destino roto
            log.debug("Se ignora un fallo (destino roto)", exc_info=True)
            pagina = 0
        bloques.append((titulo, pagina))
    return bloques


def bloques_en_paginas(
    bloques: Sequence[str], indice: Sequence[tuple[str, int]], desde: int, hasta: int
) -> list[str]:
    """
    Qué bloques caen dentro de [desde, hasta], para decírselo al lote.

    Sin páginas conocidas (bloques escritos a mano) se devuelven todos: el
    modelo tiene que poder elegir cualquiera.
    """
    paginas = {titulo: pagina for titulo, pagina in indice if pagina}
    if not paginas:
        return list(bloques)
    ordenados = sorted(((paginas.get(b, 0), b) for b in bloques), key=lambda par: par[0])
    dentro: list[str] = []
    for posicion, (pagina, titulo) in enumerate(ordenados):
        fin = ordenados[posicion + 1][0] - 1 if posicion + 1 < len(ordenados) else hasta
        if pagina <= hasta and fin >= desde:
            dentro.append(titulo)
    return dentro or list(bloques)


def recortar_pdf(ruta: Path, desde: int, hasta: int, contrasena: str | None) -> bytes:
    """Extrae las páginas [desde, hasta] (1-based) como un PDF nuevo en memoria."""
    lector = abrir_pdf(ruta, contrasena)
    escritor = PdfWriter()
    for i in range(desde - 1, hasta):
        escritor.add_page(lector.pages[i])
    buffer = io.BytesIO()
    escritor.write(buffer)
    return buffer.getvalue()


def texto_de_lote(ruta: Path, desde: int, hasta: int, contrasena: str | None) -> str:
    """Texto de las páginas [desde, hasta], con marcas de página para citar origen."""
    lector = abrir_pdf(ruta, contrasena)
    partes: list[str] = []
    for i in range(desde - 1, hasta):
        contenido = texto_de_pagina(lector, i)
        if contenido:
            partes.append(f"--- Página {i + 1} ---\n{contenido}")
    return "\n\n".join(partes)


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 4 bis. FIGURAS DEL PDF                                                   ║
# ╚═══════════════════════════════════════════════════════════════════════════╝
#
# La figura buena de una página casi nunca es «la imagen incrustada más
# grande». En unos apuntes técnicos los esquemas (GRAFCET, diagramas de
# bloques, gráficas, tablas) son **dibujo vectorial**, sin ninguna imagen
# dentro del PDF; y las imágenes que sí hay suelen venir troceadas en mosaico
# o ser el logotipo de la cabecera, que se repite en todas las páginas.
#
# Por eso aquí no se buscan imágenes, sino *regiones con contenido gráfico*:
#
#   1. se localizan los rásteres y los trazos vectoriales de la página y se
#      fusionan los que se tocan (así un mosaico o un esquema suelto en
#      veinte líneas vuelven a ser una sola figura);
#   2. se descartan cabeceras, pies, filetes, fondos de página y bloques que
#      en realidad son párrafos enmarcados;
#   3. se puntúan las que quedan y se rasteriza la región tal como se ve, con
#      su rótulo si lo lleva («Figura 3: …»);
#   4. se recorta el blanco de alrededor y se tira lo que salga casi vacío;
#   5. se le toma una huella visual, para no repetir la misma figura en varias
#      diapositivas y para reconocer el logotipo que sale en todas las páginas.
#
# Todo esto necesita PyMuPDF. Sin él se cae al método antiguo —solo imágenes
# incrustadas, con pypdf— avisando una vez de lo que se está perdiendo.


@dataclass(slots=True)
class Figura:
    """Una figura lista para ponerla en una diapositiva."""

    pagina: int
    datos: bytes  # PNG, o JPEG si es el original incrustado
    ancho: int  # píxeles
    alto: int
    tipo: str  # "vectorial" | "imagen" | "mixta" | "ecuación"
    puntuacion: float
    huella: int  # huella visual (dHash de 64 bits)
    rotulo: str = ""  # «Figura 3: …», si la lleva
    caja: Caja | None = None  # la región que ocupa en la página, ya sin el blanco de alrededor
    original: bool = False  # son los píxeles incrustados en el PDF, sin re-dibujar


Caja = tuple[float, float, float, float]  # (x0, y0, x1, y1) en puntos

PATRON_ROTULO: Final[re.Pattern[str]] = re.compile(
    r"^\s*(fig(?:\.|ura)?|tabla|cuadro|esquema|gr[áa]fic[ao]|imagen|diagrama)\b[\s.:nº]*\d*",
    re.IGNORECASE,
)

_aviso_pymupdf = False
_documentos: dict[tuple[str, str | None], Any] = {}
_figuras_pagina: dict[tuple[str, str | None, int], list[Figura]] = {}
_huellas_repetidas: dict[tuple[str, str | None], tuple[list[int], list[Caja]]] = {}


def _pymupdf() -> Any:
    """Módulo PyMuPDF, o None si no está instalado (avisando una sola vez)."""
    global _aviso_pymupdf
    for nombre in ("pymupdf", "fitz"):  # nombre nuevo y nombre histórico
        try:
            return __import__(nombre)
        except ModuleNotFoundError:
            continue
    if not _aviso_pymupdf:
        _aviso_pymupdf = True
        log.warning(
            "⚠ Sin PyMuPDF solo puedo sacar imágenes incrustadas: los esquemas "
            "vectoriales (GRAFCET, diagramas, gráficas) se quedarán fuera.\n"
            "  Instálalo con:  python -m pip install pymupdf"
        )
    return None


def _documento(ruta: Path, contrasena: str | None) -> Any:
    """Documento de PyMuPDF, en caché; None si no se puede abrir."""
    modulo = _pymupdf()
    if modulo is None:
        return None
    clave = (str(ruta.resolve() if ruta.exists() else ruta), contrasena)
    if clave in _documentos:
        _documentos[clave] = _documentos.pop(clave)  # el último usado, al final
    else:
        try:
            doc = modulo.open(str(ruta))
            if doc.needs_pass and not doc.authenticate(contrasena or ""):
                log.debug("PyMuPDF no ha podido descifrar «%s».", ruta.name)
                return None
        except Exception as exc:  # noqa: BLE001 - PyMuPDF lanza excepciones variadas
            log.debug("PyMuPDF no ha podido abrir «%s»: %s", ruta.name, exc, exc_info=True)
            return None
        _documentos[clave] = doc
        while len(_documentos) > DOCUMENTOS_EN_CACHE:
            _cerrar_documento(next(iter(_documentos)))
    return _documentos[clave]


def _cerrar_documento(clave: tuple[str, str | None]) -> None:
    """Cierra un PDF y olvida lo calculado sobre él."""
    doc = _documentos.pop(clave, None)
    if doc is not None:
        try:
            doc.close()
        except Exception as exc:  # noqa: BLE001 - cerrar nunca debe tumbar nada
            log.debug("No he podido cerrar un PDF: %s", exc, exc_info=True)
    for pagina in [c for c in _figuras_pagina if c[:2] == clave]:
        del _figuras_pagina[pagina]
    _huellas_repetidas.pop(clave, None)
    _lectores.pop(clave, None)


def liberar_documentos() -> None:
    """Cierra todos los PDF abiertos y vacía las cachés de figuras."""
    for clave in list(_documentos):
        _cerrar_documento(clave)
    _figuras_pagina.clear()
    _huellas_repetidas.clear()
    _lectores.clear()
    _SVG_DE_PNG.clear()
    _ROTULO_DE_PNG.clear()
    _EXTRACTOS.clear()


# ── Geometría de regiones ───────────────────────────────────────────────────


def _area(caja: Caja) -> float:
    return max(0.0, caja[2] - caja[0]) * max(0.0, caja[3] - caja[1])


def _union(una: Caja, otra: Caja) -> Caja:
    return (min(una[0], otra[0]), min(una[1], otra[1]), max(una[2], otra[2]), max(una[3], otra[3]))


def _solapan(una: Caja, otra: Caja) -> float:
    """Área común a las dos cajas."""
    ancho = min(una[2], otra[2]) - max(una[0], otra[0])
    alto = min(una[3], otra[3]) - max(una[1], otra[1])
    return ancho * alto if ancho > 0 and alto > 0 else 0.0


def _se_tocan(una: Caja, otra: Caja, holgura: float) -> bool:
    """¿Se tocan, o se quedan a menos de «holgura» puntos?"""
    return not (
        una[0] - holgura > otra[2]
        or otra[0] - holgura > una[2]
        or una[1] - holgura > otra[3]
        or otra[1] - holgura > una[3]
    )


def _con_signos_sueltos(region: Caja, tamano: float, palabras: Sequence[tuple[Caja, str]]) -> Caja:
    """
    Amplía una ecuación aislada con los paréntesis grandes y signos sueltos que
    la rodean y que no llegaron a contarse como fórmula. Si junto a la región
    hay palabras, es una fórmula en línea y no se toca.
    """
    banda = (region[1], region[3])

    def en_banda(c: Caja) -> bool:
        return min(c[3], banda[1]) - max(c[1], banda[0]) > 0.4 * (c[3] - c[1])

    alcance = 2.0 * tamano
    for lado in (0, 1):
        vecinas = [
            (c, t) for c, t in palabras
            if en_banda(c) and (
                (c[2] <= region[0] and region[0] - c[2] <= alcance) if lado == 0
                else (c[0] >= region[2] and c[0] - region[2] <= alcance)
            )
        ]
        if not vecinas or any(sum(ch.isalnum() for ch in t) >= 1 and not _es_signo(t) for _c, t in vecinas):
            continue
        for c, t in vecinas:
            if all(not ch.isalnum() for ch in t):
                region = _union(region, c)
    return region


def _es_signo(texto: str) -> bool:
    return all(not ch.isalnum() for ch in texto)


def _agrupar_ecuaciones(
    formulas: Sequence[tuple[Caja, float]], palabras: Sequence[tuple[Caja, str]] = ()
) -> list[tuple[Caja, float]]:
    """
    Junta los trozos de una misma ecuación.

    Una ecuación suele llegar partida en varias líneas de texto: el miembro
    izquierdo y la fracción, un sumatorio y sus límites, el exponente... Se unen
    los que están en la misma franja y a poca distancia (menos de ~0,7 veces el
    tamaño de letra), los que se apilan alineados (fracciones, límites) y los
    que se solapan. Si entre dos trozos de la misma franja hay un hueco algo
    mayor pero solo hay signos sueltos (un paréntesis grande, un punto de
    producto) también se unen. Las fórmulas en línea separadas por palabras
    quedan aparte. `palabras` son las (caja, texto) de la página.
    Devuelve (caja, tamaño medio de letra).
    """
    grupos: list[list[Any]] = [[c, t, 1] for c, t in formulas]  # caja, suma de tamaños, n

    def juntar(a: list[Any], b: list[Any]) -> bool:
        ca, cb = a[0], b[0]
        tam = min(a[1] / a[2], b[1] / b[2]) or 12.0
        alto_a, alto_b = ca[3] - ca[1], cb[3] - cb[1]
        ancho_a, ancho_b = ca[2] - ca[0], cb[2] - cb[0]
        sobre_v = min(ca[3], cb[3]) - max(ca[1], cb[1])
        sobre_h = min(ca[2], cb[2]) - max(ca[0], cb[0])
        if sobre_v > 0 and sobre_h > 0 and sobre_v * sobre_h >= 0.2 * min(alto_a * ancho_a, alto_b * ancho_b):
            return True
        hueco_h = -sobre_h
        hueco_v = -sobre_v
        if sobre_v >= 0.4 * max(0.1, min(alto_a, alto_b)):
            if hueco_h <= 0.7 * tam:
                return True
            if hueco_h <= 1.8 * tam:
                hueco = (min(ca[2], cb[2]), max(ca[1], cb[1]), max(ca[0], cb[0]), min(ca[3], cb[3]))
                if not any(
                    _solapan(hueco, caja_p) > 0 and sum(ch.isalpha() for ch in texto) >= 1
                    and (len(texto) >= 2 or texto.lower() in {"y", "o", "e", "u", "a"})
                    for caja_p, texto in palabras
                ):
                    return True
        if sobre_h < 0.6 * max(0.1, min(ancho_a, ancho_b)) or hueco_v > 0.5 * tam:
            return False
        # Apilados de verdad (fracción, límites de un sumatorio): el estrecho
        # queda centrado sobre el ancho. Dos renglones de un párrafo no.
        centro_a, centro_b = (ca[0] + ca[2]) / 2, (cb[0] + cb[2]) / 2
        return abs(centro_a - centro_b) <= 0.2 * max(ancho_a, ancho_b)

    cambio = True
    while cambio and len(grupos) > 1:
        cambio = False
        for i in range(len(grupos)):
            for j in range(i + 1, len(grupos)):
                if juntar(grupos[i], grupos[j]):
                    a, b = grupos[i], grupos[j]
                    grupos[i] = [_union(a[0], b[0]), a[1] + b[1], a[2] + b[2]]
                    del grupos[j]
                    cambio = True
                    break
            if cambio:
                break
    return [(g[0], float(g[1] / g[2]) or 12.0) for g in grupos]


def _fusionar(cajas: Sequence[Caja], holgura: float) -> list[Caja]:
    """
    Une en un solo rectángulo los trozos que se tocan.

    Es lo que vuelve a juntar una imagen partida en mosaico, o las decenas de
    trazos sueltos de un esquema vectorial, en una única figura.
    """
    grupos: list[Caja] = []
    for caja in cajas:
        fusionada, sueltos = caja, []
        for grupo in grupos:
            if _se_tocan(fusionada, grupo, holgura):
                fusionada = _union(fusionada, grupo)
            else:
                sueltos.append(grupo)
        grupos = [*sueltos, fusionada]
    # Una segunda pasada cierra las cadenas que la primera dejó a medias.
    if len(grupos) > 1:
        for _ in range(3):
            reducidos: list[Caja] = []
            for caja in grupos:
                fusionada, sueltos = caja, []
                for grupo in reducidos:
                    if _se_tocan(fusionada, grupo, holgura):
                        fusionada = _union(fusionada, grupo)
                    else:
                        sueltos.append(grupo)
                reducidos = [*sueltos, fusionada]
            if len(reducidos) == len(grupos):
                break
            grupos = reducidos
    return grupos


def _es_franja_de_pagina(caja: Caja, pagina: Caja) -> bool:
    """La banda de color de la cabecera o del pie de una plantilla: pegada al borde y a todo lo ancho."""
    ancho_pagina, alto_pagina = pagina[2] - pagina[0], pagina[3] - pagina[1]
    ancho, alto = caja[2] - caja[0], caja[3] - caja[1]
    al_borde = caja[1] <= pagina[1] + 2.0 or caja[3] >= pagina[3] - 2.0
    return al_borde and ancho >= ancho_pagina * 0.75 and alto <= alto_pagina * 0.12


def _es_marco_fantasma(dibujo: dict[str, Any], area_pagina: float) -> bool:
    """
    Un rectángulo grande, sin relleno y de trazo finísimo: no se ve.

    PowerPoint exporta así los contenedores de las ecuaciones y de los cuadros
    de texto. Uno de ellos, grande, une con sus trazos todo lo que tiene
    dentro —el esquema, las fórmulas, la cabecera— y la página entera sale como
    una sola región del 97 %, que se descarta por ser «el fondo».
    """
    caja = dibujo["rect"]
    sin_trazo = dibujo.get("color") is None or dibujo.get("stroke_opacity") == 0
    sin_relleno = dibujo.get("fill") is None or dibujo.get("fill_opacity") == 0
    if sin_trazo and sin_relleno:
        return True  # transparente del todo: no se dibuja nada
    if dibujo.get("fill") is None and dibujo.get("stroke_opacity") == 0:
        return True  # el contenedor invisible de una ecuación, del tamaño que sea
    if caja.width * caja.height < area_pagina * 0.12:
        return False
    if dibujo.get("fill") is not None:
        return False
    anchura = dibujo.get("width")
    if anchura is not None and float(anchura) > 0.5:
        return False  # un marco de verdad se ve: se queda
    return all(elemento[0] == "re" for elemento in dibujo.get("items", ()))


def _trozos_graficos(pagina: Any) -> list[tuple[Caja, str]]:
    """Rásteres y trazos vectoriales de la página, cada uno con su tipo."""
    area_pagina = _area(tuple(pagina.rect)) or 1.0
    trozos: list[tuple[Caja, str]] = []
    ancho_p, alto_p = float(pagina.rect.width), float(pagina.rect.height)
    # En una diapositiva el título a veces viene troceado en imágenes (cada
    # fórmula de un título lo es): no son figuras y, si se dejan, se pegan a lo
    # que haya justo debajo.
    limite_titulo = alto_p * FIGURA_ZONA_TITULO if ancho_p > alto_p else -1.0

    try:
        for imagen in pagina.get_image_info():
            caja = cast(Caja, tuple(float(v) for v in imagen["bbox"]))
            if 4.0 < _area(caja) < area_pagina * 1.02 and caja[3] > limite_titulo:
                trozos.append((caja, "imagen"))
    except Exception as exc:  # noqa: BLE001 - alguna página rara no lo admite
        log.debug("Sin información de imágenes en una página: %s", exc, exc_info=True)

    try:
        for dibujo in pagina.get_drawings():
            caja = cast(Caja, tuple(float(v) for v in dibujo["rect"]))
            ancho, alto = caja[2] - caja[0], caja[3] - caja[1]
            # Por el largo, no por el área: una línea recta mide cero de ancho
            # y es justo lo que une las etapas de un GRAFCET o las celdas de
            # una tabla. Si se descartan, el esquema se deshace en trozos.
            if max(ancho, alto) < 8.0:  # motas y puntos sueltos
                continue
            if ancho * alto > area_pagina * 0.85:  # el fondo de la página
                continue
            if _es_marco_fantasma(dibujo, area_pagina):
                continue
            if _es_franja_de_pagina(caja, tuple(pagina.rect)) or caja[3] <= limite_titulo:
                continue
            trozos.append((caja, "vectorial"))
    except Exception as exc:  # noqa: BLE001 - idem
        log.debug("Sin dibujos vectoriales en una página: %s", exc, exc_info=True)

    return trozos


def _bloques_de_texto(pagina: Any) -> list[tuple[Caja, str]]:
    """Bloques de texto de la página, para no confundir un párrafo con una figura."""
    try:
        return [
            ((float(b[0]), float(b[1]), float(b[2]), float(b[3])), str(b[4]))
            for b in pagina.get_text("blocks")
            if len(b) > 6 and b[6] == 0 and str(b[4]).strip()
        ]
    except Exception as exc:  # noqa: BLE001 - página sin texto extraíble
        log.debug("Sin bloques de texto en una página: %s", exc, exc_info=True)
        return []


FUENTES_MATEMATICAS: Final[tuple[str, ...]] = ("math", "cmmi", "cmsy", "cmex", "stix", "symbol")
ECUACION_HUECO_LINEAS: Final[float] = 16.0  # separación máxima entre líneas de una misma ecuación
# Word/MathType escribe cada símbolo suelto («(», «=», «x», «Bu»…), sin una sola
# línea que sea «casi toda matemática». Se reconoce por los fragmentos cortos
# alrededor de un símbolo de esas fuentes.
FUENTES_SIMBOLO: Final[tuple[str, ...]] = ("symbolmt", "mt-extra", "mtextra", "mt extra")
ECUACION_FRAGMENTO_MAXIMO: Final[int] = 6  # letras de un fragmento que es parte de una fórmula
ECUACION_FRAGMENTOS_MINIMO: Final[int] = 6  # fragmentos para que sea una ecuación y no un símbolo suelto
ECUACION_HUECO_MATRICES: Final[float] = 40.0  # separación máxima entre las partes de una misma fila de matrices
ECUACION_HUECO_FRAGMENTOS: Final[float] = 7.0  # separación máxima entre fragmentos de una misma fórmula


def _cajas_de_ecuacion(pagina: Any) -> list[Caja]:
    """
    Ecuaciones «de exposición» de la página: líneas escritas casi todas en una
    fuente matemática (Cambria Math, Computer Modern…), juntando las que están
    una bajo otra. Las fórmulas dentro de una frase no cuentan: en ellas la
    fuente matemática es una parte pequeña de la línea.
    """
    try:
        bloques = pagina.get_text("dict")["blocks"]
    except Exception as exc:  # noqa: BLE001 - página sin texto extraíble
        log.debug("Sin texto estructurado para buscar ecuaciones: %s", exc, exc_info=True)
        return []
    lineas: list[Caja] = []
    for bloque in bloques:
        for linea in bloque.get("lines", ()):
            spans = linea.get("spans", ())
            total = sum(len(s["text"].strip()) for s in spans)
            mates = sum(
                len(s["text"].strip()) for s in spans if any(f in s["font"].lower() for f in FUENTES_MATEMATICAS)
            )
            if total >= 5 and mates >= 3 and mates / total >= 0.4:
                x0, y0, x1, y1 = (float(v) for v in linea["bbox"])
                lineas.append((x0, y0, x1, y1))
    lineas.extend(_cajas_de_ecuacion_fragmentada(bloques))
    return _fusionar(lineas, holgura=ECUACION_HUECO_LINEAS / 2)


def _cajas_de_ecuacion_fragmentada(bloques: Sequence[Any]) -> list[Caja]:
    """
    Ecuaciones escritas símbolo a símbolo (Word con MathType o con el editor
    de ecuaciones antiguo): decenas de líneas de una o dos letras repartidas
    en dos dimensiones. Se parte de los símbolos de las fuentes «Symbol» y
    «MT Extra» y se les suman los fragmentos cortos que tienen pegados.
    """
    fragmentos: list[tuple[Caja, bool]] = []  # (caja, es_simbolo)
    largas: list[Caja] = []
    for bloque in bloques:
        for linea in bloque.get("lines", ()):
            spans = linea.get("spans", ())
            texto = "".join(s["text"] for s in spans).strip()
            if not texto:
                continue
            caja: Caja = tuple(float(v) for v in linea["bbox"])  # type: ignore[assignment]
            # Una fila de números («0  −2  1  0») es parte de una matriz; una
            # frase, con palabras de cuatro letras o más, no.
            es_prosa = re.search(r"[^\W\d_]{4,}", texto) is not None
            if len(texto.replace(" ", "")) > ECUACION_FRAGMENTO_MAXIMO and (es_prosa or len(texto) > 40):
                largas.append(caja)
                continue
            simbolo = any(any(f in s["font"].lower() for f in FUENTES_SIMBOLO) for s in spans)
            fragmentos.append((caja, simbolo))
    if sum(1 for _c, simbolo in fragmentos if simbolo) < 2:
        return []
    # Se agrupan los fragmentos que se tocan (con una holgura corta).
    grupos: list[list[tuple[Caja, bool]]] = []
    for item in fragmentos:
        caja = item[0]
        ampliada = (
            caja[0] - ECUACION_HUECO_FRAGMENTOS, caja[1] - ECUACION_HUECO_FRAGMENTOS / 2,
            caja[2] + ECUACION_HUECO_FRAGMENTOS, caja[3] + ECUACION_HUECO_FRAGMENTOS / 2,
        )
        tocados = [g for g in grupos if any(_solapan(ampliada, c) > 0 for c, _s in g)]
        nuevo = [item]
        for g in tocados:
            nuevo.extend(g)
            grupos.remove(g)
        grupos.append(nuevo)
    # Cada grupo con su caja; los que comparten altura se unen (los números de
    # una matriz quedan entre el «=» y el vector, a más distancia que una letra).
    cajas_grupo: list[Caja] = []
    for grupo in grupos:
        union = grupo[0][0]
        for caja, _s in grupo[1:]:
            union = _union(union, caja)
        cajas_grupo.append(union)
    resultado: list[Caja] = []
    for union in _unir_a_la_misma_altura(cajas_grupo, ECUACION_HUECO_MATRICES):
        dentro = [(c, s_) for g in grupos for c, s_ in g if _solapan(union, c) > 0]
        if len(dentro) < ECUACION_FRAGMENTOS_MINIMO or not any(simbolo for _c, simbolo in dentro):
            continue
        # Un párrafo entero que pasa por debajo no es parte de la fórmula.
        if any(_solapan(union, larga) > _area(larga) * 0.3 for larga in largas):
            continue
        resultado.append(union)
    return resultado


def _unir_a_la_misma_altura(cajas: list[Caja], hueco: float) -> list[Caja]:
    """Une las cajas que comparten altura y están a poca distancia (matrices con su «=» y su vector)."""
    cajas = list(cajas)
    cambio = True
    while cambio:
        cambio = False
        for i, a in enumerate(cajas):
            for b in cajas[i + 1:]:
                alto_comun = min(a[3], b[3]) - max(a[1], b[1])
                menor = min(a[3] - a[1], b[3] - b[1])
                separacion = max(a[0] - b[2], b[0] - a[2])
                if menor > 0 and alto_comun >= menor * 0.5 and separacion <= hueco:
                    cajas.remove(a)
                    cajas.remove(b)
                    cajas.append(_union(a, b))
                    cambio = True
                    break
            if cambio:
                break
    return cajas


def _candidatas_de_ecuacion(
    pagina: Any, trozos: Sequence[tuple[Caja, str]], cabecera: Caja, pie: Caja
) -> list[tuple[Caja, str, str]]:
    """Cada ecuación de exposición como región recortable, con su marco y sus barras de fracción."""
    caja_pagina: Caja = tuple(float(v) for v in pagina.rect)  # type: ignore[assignment]
    area_pagina = _area(caja_pagina)
    resultado: list[tuple[Caja, str, str]] = []
    for base in _cajas_de_ecuacion(pagina):
        region = (base[0] - 6.0, base[1] - 4.0, base[2] + 6.0, base[3] + 4.0)
        # Barras de fracción, radicales, corchetes y el recuadro que la rodea.
        for caja, tipo in trozos:
            if tipo == "vectorial" and _area(caja) < area_pagina * 0.2 and _solapan(region, caja) > 0:
                region = _union(region, caja)
        ancho, alto = region[2] - region[0], region[3] - region[1]
        if ancho < 40.0 or alto < 12.0 or _area(region) > area_pagina * 0.4:
            continue
        if (_solapan(region, cabecera) + _solapan(region, pie)) > _area(region) * 0.7:
            continue
        resultado.append((region, "ecuación", ""))
    # Una ecuación dentro de un recuadro que ya es otra ecuación: se queda la grande.
    unidas = _fusionar([r for r, _t, _x in resultado], holgura=-0.5)
    return [(region, "ecuación", "") for region in unidas]


def _con_sus_etiquetas(region: Caja, bloques: Sequence[tuple[Caja, str]], area_original: float) -> Caja:
    """
    Amplía la región para que no corte ningún texto por la mitad.

    Se absorben los bloques que la región ya toca (si no, saldrían recortados)
    y los que están pegados a un lado a la misma altura, que es donde van las
    etiquetas de un esquema. Un párrafo entero no se absorbe nunca: se
    reconoce porque es grande comparado con la figura.
    """
    for _ in range(2):  # dos pasadas: una etiqueta puede arrastrar a otra
        crecida = region
        for caja, texto in bloques:
            # Un rótulo es corto y pequeño. Un párrafo del cuerpo, aunque esté
            # pegado a la figura, no forma parte de ella: absorberlo convierte
            # la figura en un recorte de la página con el texto partido.
            if len(" ".join(texto.split())) > 80 or _area(caja) > area_original * 0.35:
                continue
            if _solapan(region, caja) > 0:
                crecida = _union(crecida, caja)
                continue
            # Pegada al lado y a la misma altura que la figura.
            alto_comun = min(region[3], caja[3]) - max(region[1], caja[1])
            if alto_comun <= 0 or alto_comun < (caja[3] - caja[1]) * 0.5:
                continue
            hueco = max(region[0] - caja[2], caja[0] - region[2])
            if 0 <= hueco <= 40:
                crecida = _union(crecida, caja)
        # Y un tope de crecimiento: los rótulos ensanchan un poco la figura, no
        # la convierten en media página. Si se pasa, se deja como estaba.
        if _area(crecida) > area_original * 1.6:
            break
        if crecida == region:
            break
        region = crecida
    return region


def _candidatas(pagina: Any, con_ecuaciones: bool = True) -> list[tuple[Caja, str, str]]:
    """
    Regiones de la página que pueden ser una figura: (caja, tipo, rótulo).

    Aquí solo se hace geometría —no se rasteriza nada—, porque esto también lo
    usa la pasada que detecta el logotipo repetido de la cabecera.
    """
    caja_pagina: Caja = tuple(float(v) for v in pagina.rect)  # type: ignore[assignment]
    area_pagina = _area(caja_pagina)
    if area_pagina <= 0:
        return []
    alto_pagina = caja_pagina[3] - caja_pagina[1]
    banda = alto_pagina * FIGURA_MARGEN_CABECERA
    cabecera = (caja_pagina[0], caja_pagina[1], caja_pagina[2], caja_pagina[1] + banda)
    pie = (caja_pagina[0], caja_pagina[3] - banda, caja_pagina[2], caja_pagina[3])

    trozos = _trozos_graficos(pagina)
    # Una página sin ningún trazo puede tener ecuaciones: son solo texto.
    if not trozos and not con_ecuaciones:
        return []
    bloques = _bloques_de_texto(pagina)

    candidatas: list[tuple[Caja, str, str]] = []
    for region in _fusionar([caja for caja, _ in trozos], holgura=12.0):
        area = _area(region)
        ancho, alto = region[2] - region[0], region[3] - region[1]
        if area < area_pagina * FIGURA_AREA_MINIMA or area > area_pagina * FIGURA_AREA_MAXIMA:
            continue
        if min(ancho, alto) < FIGURA_LADO_MINIMO_PT:
            continue
        proporcion = alto / ancho if ancho else 0.0
        if not FIGURA_PROPORCION[0] <= proporcion <= FIGURA_PROPORCION[1]:
            continue
        # Lo que vive casi entero en la cabecera o en el pie es membrete.
        if (_solapan(region, cabecera) + _solapan(region, pie)) > area * 0.7:
            continue
        dentro = [(caja, tipo) for caja, tipo in trozos if _solapan(region, caja) > 0]
        vectoriales = sum(1 for _, tipo in dentro if tipo == "vectorial")
        rasteres = len(dentro) - vectoriales

        # Cuánto de la región es texto. Cuánto se admite depende de lo que
        # haya dibujado: una tabla es casi todo texto y aun así es una figura
        # que merece ir a la diapositiva, pero un párrafo dentro de un marco
        # no lo es. Lo que los distingue es el número de trazos: una rejilla
        # lleva unos cuantos; un recuadro, cuatro.
        cubierto = sum(_solapan(region, caja) for caja, _ in bloques)
        if vectoriales >= 5:
            tope = 1.30  # tabla o esquema rotulado: el texto vive dentro
        elif rasteres:
            tope = 0.60  # imagen con su pie o sus etiquetas
        else:
            tope = 0.30  # cuatro trazos y mucho texto: un párrafo enmarcado
        if cubierto > area * tope:
            continue

        tipos = {tipo for _, tipo in dentro}
        tipo = "mixta" if len(tipos) > 1 else next(iter(tipos), "imagen")

        # Las etiquetas de un esquema («Nivel de Usuario», «Llamadas del
        # Sistema») son bloques de texto, no trazos, así que quedan fuera de la
        # región y el recorte las parte por la mitad. Se absorben: las que toca
        # la región y las que están pegadas a su lado, a la misma altura.
        region = _con_sus_etiquetas(region, bloques, area)

        # El rótulo («Figura 3: …») se busca justo debajo, y si no, encima.
        rotulo = ""
        for caja, texto in bloques:
            debajo = 0 <= caja[1] - region[3] <= 34
            encima = 0 <= region[1] - caja[3] <= 24
            horizontal = _solapan((region[0], caja[1], region[2], caja[3]), caja) > 0
            if (debajo or encima) and horizontal and PATRON_ROTULO.match(texto):
                rotulo = " ".join(texto.split())[:160]
                if debajo:  # el rótulo forma parte de la figura: se incluye
                    region = _union(region, caja)
                break

        candidatas.append((region, tipo, rotulo))
    if con_ecuaciones:
        # Una ecuación no es mobiliario ni un esquema: va aparte, con menos
        # puntuación, para que un diagrama de la misma página gane siempre.
        for region, tipo, rotulo in _candidatas_de_ecuacion(pagina, trozos, cabecera, pie):
            for i, (ya, tipo_ya, rotulo_ya) in enumerate(candidatas):
                if _solapan(region, ya) > _area(region) * 0.3:
                    # La fórmula es parte de ese esquema (sus resultados, sus
                    # etiquetas): se incorpora, no se ofrece aparte.
                    candidatas[i] = (_union(ya, region), tipo_ya, rotulo_ya)
                    break
            else:
                candidatas.append((region, tipo, rotulo))
    return candidatas


def _puntuar(region: Caja, tipo: str, rotulo: str, caja_pagina: Caja) -> float:
    """Cuánto promete una región como figura de diapositiva."""
    area_pagina = _area(caja_pagina) or 1.0
    ancho, alto = region[2] - region[0], region[3] - region[1]
    puntos = 100.0 * _area(region) / area_pagina
    if tipo in {"vectorial", "mixta"}:
        puntos += 12.0  # un esquema explica más que una foto de adorno
    elif tipo == "ecuación":
        puntos -= 4.0  # vale como figura solo si la página no trae nada mejor
    if rotulo:
        puntos += 18.0  # si el autor la ha rotulado, es que importa
    proporcion = alto / ancho if ancho else 1.0
    if tipo != "ecuación" and (proporcion < 0.25 or proporcion > 4.0):
        puntos -= 15.0  # tiras muy alargadas: casi siempre adorno (una ecuación es así)
    centro = (region[0] + region[2]) / 2
    if abs(centro - (caja_pagina[0] + caja_pagina[2]) / 2) < (caja_pagina[2] - caja_pagina[0]) * 0.12:
        puntos += 6.0  # centrada en la caja de texto
    return puntos


# ── Rasterizado y limpieza ──────────────────────────────────────────────────


def _pillow() -> Any:
    """Módulo Image de Pillow, o None si no está instalado."""
    try:
        from PIL import Image

        return Image
    except ModuleNotFoundError:
        log.warning("⚠ Para extraer figuras hace falta Pillow: python -m pip install Pillow")
        return None


def _rasterizar(pagina: Any, region: Caja, dpi: int) -> bytes | None:
    """Dibuja la región tal como se ve (vectorial incluido) y la devuelve en PNG."""
    try:
        mapa = pagina.get_pixmap(clip=region, dpi=dpi, alpha=False)
        return bytes(mapa.tobytes("png"))
    except Exception as exc:  # noqa: BLE001 - alguna página no se deja rasterizar
        log.debug("No he podido rasterizar una región: %s", exc, exc_info=True)
        return None


def _dpi_para(region: Caja) -> int:
    """Resolución a la que re-dibujar una región, según el tamaño al que se verá."""
    ancho, alto = (region[2] - region[0]) / 72.0, (region[3] - region[1]) / 72.0
    if ancho <= 0 or alto <= 0:
        return FIGURA_DPI
    hueco_ancho, hueco_alto = FIGURA_HUECO_PULGADAS
    visto = min(hueco_ancho, hueco_alto * ancho / alto)
    return max(FIGURA_DPI, min(FIGURA_DPI_MAXIMO, round(FIGURA_PPP * visto / ancho)))


def _tiene_alfa(img: Any) -> bool:
    return "A" in img.mode or "transparency" in img.info


def _sobre_blanco(img: Any) -> Any:
    """La imagen en RGB, con lo transparente en blanco (como se ve en el papel)."""
    if not _tiene_alfa(img):
        return img.convert("RGB")
    Image = _pillow()
    con_alfa = img.convert("RGBA")
    fondo = Image.new("RGBA", con_alfa.size, (255, 255, 255, 255))
    return Image.alpha_composite(fondo, con_alfa).convert("RGB")


def _aplanar(datos: bytes) -> bytes:
    """Quita la transparencia sobre blanco; si no la tiene, devuelve lo mismo."""
    Image = _pillow()
    if Image is None:
        return datos
    try:
        with Image.open(io.BytesIO(datos)) as img:
            if not _tiene_alfa(img):
                return datos
            memoria = io.BytesIO()
            _sobre_blanco(img).save(memoria, format="PNG", optimize=True)
            return memoria.getvalue()
    except Exception as exc:  # noqa: BLE001 - se queda como estaba
        log.debug("No he podido aplanar una figura: %s", exc, exc_info=True)
        return datos


def _unica_imagen(pagina: Any, region: Caja) -> tuple[dict[str, Any], Caja] | None:
    """
    La imagen incrustada que, ella sola, forma la figura de esa región.

    Devuelve None si hay otra imagen, un trazo o un texto encima o al lado
    (salvo el rótulo «Figura N»), o si está girada, volteada, deformada o se
    sale de la página: en todos esos casos lo fiel es re-dibujar la región.
    """
    tocan = []
    for info in pagina.get_image_info(xrefs=True):
        caja: Caja = tuple(float(v) for v in info["bbox"])  # type: ignore[assignment]
        if _solapan(region, caja) > 0:
            tocan.append((info, caja))
    if len(tocan) != 1 or pagina.rotation:
        return None
    info, caja = tocan[0]
    a, b, c, d, _e, _f = info["transform"]
    if not info.get("xref") or a <= 0 or d <= 0 or abs(b) > 1e-3 or abs(c) > 1e-3:
        return None
    limite = pagina.rect
    if caja[0] < limite.x0 - 1 or caja[1] < limite.y0 - 1 or caja[2] > limite.x1 + 1 or caja[3] > limite.y1 + 1:
        return None
    ancho, alto = caja[2] - caja[0], caja[3] - caja[1]
    if ancho <= 0 or alto <= 0 or abs((info["height"] / info["width"]) / (alto / ancho) - 1) > 0.01:
        return None

    for bloque in pagina.get_text("blocks"):
        zona: Caja = tuple(float(v) for v in bloque[:4])  # type: ignore[assignment]
        texto = str(bloque[4]).strip()
        if bloque[6] != 0 or not texto or _solapan(region, zona) <= 0:
            continue
        if _solapan(caja, zona) > 0 or not PATRON_ROTULO.match(texto):
            return None
    for dibujo in pagina.get_drawings():
        r = dibujo["rect"]
        zona = (float(r.x0), float(r.y0), float(r.x1), float(r.y1))
        fondo = zona[0] <= caja[0] and zona[1] <= caja[1] and zona[2] >= caja[2] and zona[3] >= caja[3]
        if not fondo and _se_tocan(region, zona, 0.0) and not _es_marco_fantasma(dibujo, _area(tuple(limite))):
            return None
    return info, caja


def _original(pagina: Any, region: Caja) -> tuple[bytes, int, int, Caja] | None:
    """
    Los píxeles tal como están en el PDF: (datos, ancho, alto, caja), o None.

    Antes de darlos por buenos se comparan con lo que se ve en la página; así
    se descartan recortes, máscaras y efectos que la imagen suelta no lleva.
    """
    Image, pymupdf = _pillow(), _pymupdf()
    if Image is None or pymupdf is None:
        return None
    try:
        hallada = _unica_imagen(pagina, region)
        if hallada is None:
            return None
        info, caja = hallada
        if info["width"] > FIGURA_ORIGINAL_MAXIMO_PX:
            return None
        doc, xref = pagina.parent, info["xref"]
        extraida = doc.extract_image(xref)
        mascara = extraida.get("smask")
        if not mascara and extraida.get("ext") in ("jpeg", "png") and extraida.get("colorspace") in (1, 3):
            datos = bytes(extraida["image"])
        else:
            mapa = pymupdf.Pixmap(doc, xref)
            if mapa.colorspace is None:  # una plantilla de recorte, no una imagen
                return None
            if mapa.colorspace.n not in (1, 3):
                mapa = pymupdf.Pixmap(pymupdf.csRGB, mapa)
            if mascara:
                mapa = pymupdf.Pixmap(mapa, pymupdf.Pixmap(doc, mascara))
            datos = bytes(mapa.tobytes("png"))

        with Image.open(io.BytesIO(datos)) as img:
            ancho, alto = img.size
            vista = _sobre_blanco(img)
        lado = min(200, ancho)
        medida = (lado, max(1, round(lado * alto / ancho)))
        dibujada = pagina.get_pixmap(clip=caja, dpi=max(72, round(lado * 144 / (caja[2] - caja[0]))), alpha=False)
        with Image.open(io.BytesIO(dibujada.tobytes("png"))) as img:
            referencia = img.convert("L").resize(medida, Image.Resampling.BOX)
        propia = vista.convert("L").resize(medida, Image.Resampling.BOX)
        diferencias = [abs(x - y) for x, y in zip(referencia.tobytes(), propia.tobytes(), strict=True)]
        if sum(diferencias) / len(diferencias) > 8 or sum(d > 64 for d in diferencias) > len(diferencias) * 0.02:
            log.debug("La imagen incrustada no se ve igual que en la página: la re-dibujo.")
            return None
        return datos, ancho, alto, caja
    except Exception as exc:  # noqa: BLE001 - se re-dibuja, como siempre
        log.debug("No he podido extraer la imagen original: %s", exc, exc_info=True)
        return None


def _miniatura(datos: bytes) -> tuple[int, bytes]:
    """Versión pequeña en grises, para saber si dos figuras son de verdad la misma."""
    Image = _pillow()
    if Image is None:
        return (0, datos)
    try:
        with Image.open(io.BytesIO(datos)) as img:
            alto = max(8, round(384 * img.height / img.width))
            return (alto, _sobre_blanco(img).convert("L").resize((384, alto), Image.Resampling.BOX).tobytes())
    except Exception:  # noqa: BLE001 - sin miniatura, solo es igual a sí misma
        log.debug("Sin miniatura de una figura", exc_info=True)
        return (0, datos)


def _identicas(una: tuple[int, bytes], otra: tuple[int, bytes]) -> bool:
    """
    ¿Es el mismo dibujo? Ningún punto puede pasar de negro a blanco.

    La huella de 64 bits confunde ecuaciones que solo cambian en una letra;
    aquí basta con que un trazo esté en una y no en la otra.
    """
    if una == otra:
        return True
    if not una[0] or not otra[0] or abs(una[0] - otra[0]) > max(2, una[0] // 50):
        return False
    comunes = min(len(una[1]), len(otra[1]))
    return all(abs(x - y) <= 160 for x, y in zip(una[1][:comunes], otra[1][:comunes], strict=True))


def _limpiar(datos: bytes, ancho_maximo: int = FIGURA_ANCHO_MAXIMO_PX) -> tuple[bytes, int, int] | None:
    """Como `_limpiar_con_marco`, sin decir qué trozo se ha conservado."""
    resultado = _limpiar_con_marco(datos, ancho_maximo)
    return None if resultado is None else resultado[:3]


def _limpiar_con_marco(
    datos: bytes, ancho_maximo: int = FIGURA_ANCHO_MAXIMO_PX
) -> tuple[bytes, int, int, tuple[int, int, int, int]] | None:
    """
    Recorta el blanco de alrededor, reduce si es enorme y descarta lo vacío.

    Devuelve (PNG, ancho, alto), o None si la región no tenía apenas tinta
    (un hueco en blanco, una trama de fondo…).
    """
    Image = _pillow()
    if Image is None:
        return None
    try:
        with Image.open(io.BytesIO(datos)) as original:
            img = original.convert("RGB")
            gris = img.convert("L")
            # Máscara de lo que no es papel: así medimos tinta y recortamos.
            tinta = gris.point(lambda p: 255 if p < 246 else 0)
            marco = tinta.getbbox()
            if marco is None:
                return None
            pintados = sum(tinta.histogram()[1:])
            if pintados / float(img.width * img.height or 1) < FIGURA_TINTA_MINIMA:
                return None

            margen = max(2, min(img.width, img.height) // 120)
            conservado = (
                max(0, marco[0] - margen),
                max(0, marco[1] - margen),
                min(img.width, marco[2] + margen),
                min(img.height, marco[3] + margen),
            )
            img = img.crop(conservado)
            if img.width > ancho_maximo:
                alto = max(1, round(img.height * ancho_maximo / img.width))
                img = img.resize((ancho_maximo, alto), Image.Resampling.LANCZOS)

            memoria = io.BytesIO()
            img.save(memoria, format="PNG", optimize=True)
            return memoria.getvalue(), img.width, img.height, conservado
    except Exception as exc:  # noqa: BLE001 - imagen que Pillow no sabe tratar
        log.debug("No he podido limpiar una figura: %s", exc, exc_info=True)
        return None


def _huella(datos: bytes) -> int:
    """
    Huella visual de 64 bits (dHash): compara figuras aunque cambie el tamaño.

    Se usa para no poner dos veces la misma figura y para reconocer el
    logotipo que aparece en todas las páginas.
    """
    Image = _pillow()
    if Image is None:
        return 0
    try:
        with Image.open(io.BytesIO(datos)) as original:
            gris = _sobre_blanco(original).convert("L").resize((9, 8), Image.Resampling.LANCZOS)
        # `getdata()` desaparece en Pillow 14; en modo «L» los bytes ya son los
        # valores de los píxeles, fila a fila, que es justo lo que hace falta.
        pixeles = list(gris.tobytes())
    except Exception:  # noqa: BLE001 - sin huella, se tratará como única
        log.debug("Se ignora un fallo (sin huella, se tratará como única)", exc_info=True)
        return 0
    bits = 0
    for fila in range(8):
        for columna in range(8):
            izquierda = pixeles[fila * 9 + columna]
            derecha = pixeles[fila * 9 + columna + 1]
            bits = (bits << 1) | int(izquierda > derecha)
    return bits


def _parecidas(una: int, otra: int, tolerancia: int = 6) -> bool:
    """¿Son la misma figura? (distancia de Hamming entre las dos huellas)"""
    return bool(una) and bool(otra) and bin(una ^ otra).count("1") <= tolerancia


def _normalizar(caja: Caja, pagina: Caja) -> Caja:
    """Caja en proporciones de la página, para comparar entre páginas distintas."""
    ancho = (pagina[2] - pagina[0]) or 1.0
    alto = (pagina[3] - pagina[1]) or 1.0
    return (
        (caja[0] - pagina[0]) / ancho,
        (caja[1] - pagina[1]) / alto,
        (caja[2] - pagina[0]) / ancho,
        (caja[3] - pagina[1]) / alto,
    )


def _misma_posicion(una: Caja, otra: Caja, minimo: float = 0.75) -> bool:
    """¿Son la misma caja, en el mismo sitio? (índice de Jaccard)"""
    comun = _solapan(una, otra)
    union = _area(una) + _area(otra) - comun
    return union > 0 and comun / union >= minimo


def _repetidas(ruta: Path, contrasena: str | None) -> tuple[list[int], list[Caja]]:
    """
    El mobiliario de la página: logotipos, membretes, cabeceras decorativas.

    Se miran unas cuantas páginas repartidas por el documento, rasterizando a
    baja resolución (para comparar sobra, y cuesta poco), y se buscan dos
    clases de repetición:

    - **Por aspecto** (huella visual): el mismo logotipo en todas las páginas.
    - **Por posición** (caja en proporciones de página): el mismo rectángulo
      en el mismo sitio, aunque lo de dentro cambie. Esto es lo que caza el
      adorno de cabecera de una plantilla de transparencias, que lleva el
      título de cada página dentro y por eso nunca es idéntico.

    Repetirse no basta para ser mobiliario: un apunte puede llevar el mismo
    tipo de esquema en todas las páginas. Solo cuenta lo que además es
    **pequeño** o vive en la banda de cabecera o de pie.
    """
    clave = (str(ruta.resolve() if ruta.exists() else ruta), contrasena)
    if clave in _huellas_repetidas:
        return _huellas_repetidas[clave]

    doc = _documento(ruta, contrasena)
    repetidas: list[int] = []
    marcos: list[Caja] = []
    if doc is None:
        _huellas_repetidas[clave] = (repetidas, marcos)
        return repetidas, marcos

    total = doc.page_count
    if total >= 3:
        paso = max(1, total // FIGURA_PAGINAS_MUESTRA)
        muestra = list(range(0, total, paso))[:FIGURA_PAGINAS_MUESTRA]
        vistas: list[dict[str, Any]] = []
        for indice in muestra:
            try:
                pagina = doc.load_page(indice)
            except Exception:  # noqa: BLE001 - página ilegible
                log.debug("Se ignora un fallo (página ilegible)", exc_info=True)
                continue
            caja_pagina: Caja = tuple(float(v) for v in pagina.rect)  # type: ignore[assignment]
            area_pagina = _area(caja_pagina) or 1.0
            banda = (caja_pagina[3] - caja_pagina[1]) * FIGURA_MARGEN_CABECERA
            cabecera = (caja_pagina[0], caja_pagina[1], caja_pagina[2], caja_pagina[1] + banda * 1.8)
            pie = (caja_pagina[0], caja_pagina[3] - banda * 1.8, caja_pagina[2], caja_pagina[3])
            for region, _tipo, _rotulo in _candidatas(pagina, con_ecuaciones=False):
                datos = _rasterizar(pagina, region, dpi=50)
                limpia = _limpiar(datos, ancho_maximo=180) if datos else None
                if limpia is None:
                    continue
                huella = _huella(limpia[0])
                area = _area(region)
                rasgos: dict[str, Any] = {
                    "huella": huella,
                    "marco": _normalizar(region, caja_pagina),
                    "veces": 1,
                    "fraccion": area / area_pagina,
                    "en_banda": (_solapan(region, cabecera) + _solapan(region, pie)) > area * 0.5,
                }
                for conocida in vistas:
                    # Vale con parecerse en el dibujo o en el sitio que ocupa.
                    if _parecidas(huella, conocida["huella"], tolerancia=4) or _misma_posicion(
                        rasgos["marco"], conocida["marco"]
                    ):
                        conocida["veces"] += 1
                        conocida["fraccion"] = min(conocida["fraccion"], rasgos["fraccion"])
                        conocida["en_banda"] = conocida["en_banda"] or rasgos["en_banda"]
                        break
                else:
                    vistas.append(rasgos)
        minimo = min(FIGURA_REPETICIONES_LOGOTIPO, max(2, len(muestra) // 2))
        # Una cabecera decorativa es ancha y plana, aunque ocupe bastante área:
        # también cuenta como mobiliario si es una franja a lo ancho de la página.
        for v in vistas:
            if v["veces"] < minimo:
                continue
            marco = v["marco"]
            franja = (marco[2] - marco[0]) > 0.75 and (marco[3] - marco[1]) < 0.22
            if v["fraccion"] < 0.12 or v["en_banda"] or franja:
                repetidas.append(v["huella"])
                marcos.append(marco)
        if marcos:
            log.debug("%d elemento(s) de mobiliario de página: no los llevo a las diapositivas.", len(marcos))

    _huellas_repetidas[clave] = (repetidas, marcos)
    return repetidas, marcos


# ── Punto de entrada ────────────────────────────────────────────────────────


def _orden_de_figura(figura: Figura) -> tuple[bool, float]:
    """Primero lo que no es una ecuación, y dentro de cada grupo, lo que más promete."""
    return (figura.tipo == "ecuación", -figura.puntuacion)


def _figuras_pymupdf(ruta: Path, numero: int, contrasena: str | None) -> list[Figura]:
    """Figuras de una página buscando regiones gráficas (rásteres y vectorial)."""
    doc = _documento(ruta, contrasena)
    if doc is None or not 1 <= numero <= doc.page_count:
        return []
    try:
        pagina = doc.load_page(numero - 1)
    except Exception as exc:  # noqa: BLE001 - página ilegible
        log.debug("No he podido abrir la página %d: %s", numero, exc, exc_info=True)
        return []

    caja_pagina: Caja = tuple(float(v) for v in pagina.rect)  # type: ignore[assignment]
    membretes, marcos = _repetidas(ruta, contrasena)
    figuras: list[Figura] = []
    for region, tipo, rotulo in _candidatas(pagina):
        # El mobiliario se descarta por su sitio antes de molestarse en pintarlo.
        if any(_misma_posicion(_normalizar(region, caja_pagina), marco) for marco in marcos):
            continue
        original = _original(pagina, region) if tipo == "imagen" else None
        if original is not None:
            png, ancho, alto, caja_figura = original
        else:
            dpi = _dpi_para(region)
            datos = _rasterizar(pagina, region, dpi=dpi)
            limpia = _limpiar_con_marco(datos) if datos else None
            if limpia is None:
                continue
            png, ancho, alto, conservado = limpia
            # Lo conservado está en píxeles de la región a «dpi»: de vuelta a puntos.
            punto = 72.0 / dpi
            caja_figura = (
                region[0] + conservado[0] * punto,
                region[1] + conservado[1] * punto,
                region[0] + conservado[2] * punto,
                region[1] + conservado[3] * punto,
            )
        huella = _huella(png)
        if any(_parecidas(huella, membrete, tolerancia=4) for membrete in membretes):
            continue  # el logotipo de la cabecera, otra vez
        figuras.append(
            Figura(
                pagina=numero,
                datos=png,
                ancho=ancho,
                alto=alto,
                tipo=tipo,
                puntuacion=_puntuar(region, tipo, rotulo, caja_pagina),
                huella=huella,
                rotulo=rotulo,
                caja=caja_figura,
                original=original is not None,
            )
        )
    figuras.sort(key=_orden_de_figura)
    return figuras


def _figuras_pypdf(ruta: Path, numero: int, contrasena: str | None) -> list[Figura]:
    """Repliegue sin PyMuPDF: solo las imágenes incrustadas, con pypdf."""
    Image = _pillow()
    if Image is None:
        return []
    try:
        lector = abrir_pdf(ruta, contrasena)
        if not 1 <= numero <= len(lector.pages):
            return []
        figuras: list[Figura] = []
        for imagen in lector.pages[numero - 1].images:
            try:
                with Image.open(io.BytesIO(imagen.data)) as img:
                    ancho, alto = img.size
            except Exception:  # noqa: BLE001 - formato que Pillow no abre
                log.debug("Se ignora un fallo (formato que Pillow no abre)", exc_info=True)
                continue
            if ancho < 200 or alto < 150 or not 0.12 < ancho / alto < 9:
                continue
            limpia = _limpiar(imagen.data)
            if limpia is None:
                continue
            png, ancho, alto = limpia
            figuras.append(
                Figura(
                    pagina=numero,
                    datos=png,
                    ancho=ancho,
                    alto=alto,
                    tipo="imagen",
                    puntuacion=float(ancho * alto),
                    huella=_huella(png),
                )
            )
        figuras.sort(key=lambda f: f.puntuacion, reverse=True)
        return figuras
    except Exception as exc:  # noqa: BLE001 - la extracción de imágenes es frágil
        log.debug("Sin figura utilizable en la página %d: %s", numero, exc, exc_info=True)
        return []


def _proporcion(datos: bytes) -> float:
    """Alto/ancho de una imagen (0,75 si no se puede medir)."""
    Image = _pillow()
    if Image is None:
        return 0.75
    try:
        with Image.open(io.BytesIO(datos)) as img:
            return img.height / img.width if img.width else 0.75
    except Exception:  # noqa: BLE001 - imagen que Pillow no abre
        log.debug("Se ignora un fallo (imagen que Pillow no abre)", exc_info=True)
        return 0.75


def figuras_de_pagina(ruta: Path, pagina: int, contrasena: str | None = None) -> list[Figura]:
    """Figuras utilizables de una página, de la que más promete a la que menos."""
    clave = (str(ruta.resolve() if ruta.exists() else ruta), contrasena, pagina)
    if clave not in _figuras_pagina:
        if _pymupdf() is not None:
            figuras = _figuras_pymupdf(ruta, pagina, contrasena)
        else:
            figuras = _figuras_pypdf(ruta, pagina, contrasena)
        _figuras_pagina[clave] = figuras
    return _figuras_pagina[clave]


def pide_figura(diapositiva: Any) -> bool:
    """¿Le tocará a esta diapositiva una figura elegida por el programa?"""
    d = diapositiva
    return bool(
        d.tipo == "contenido"
        and d.pagina
        and not (d.sin_figura or d.codigo or d.tabla or d.figura or d.figura_propia)
    )


def ordenar_para_repartir(figuras: Sequence[Figura], cuantas: int) -> list[Figura]:
    """
    Pone en orden de lectura las `cuantas` mejores figuras de una página.

    `figuras` llega de la que más promete a la que menos. Cuando varias
    diapositivas salen de la misma página («clase A», «clase B»), se llevan las
    mejores de arriba abajo, que es el orden en que las cuenta el texto, y no el
    de la puntuación, que las podía intercambiar.
    """
    if cuantas < 2:
        return list(figuras)
    primeras = sorted(
        figuras[:cuantas],
        key=lambda f: (f.tipo == "ecuación", f.caja[1] if f.caja else 0.0, f.caja[0] if f.caja else 0.0),
    )
    return primeras + list(figuras[cuantas:])


def misma_figura(una: int, otra: int) -> bool:
    """
    ¿Son la misma figura estas dos huellas?

    Las huellas son dHash: dos rasterizaciones de la misma región no dan
    exactamente el mismo número, así que se comparan con holgura. Esto es lo
    que usan la galería y el panel de repaso para reconocer una figura que se
    eligió o se descartó en una ejecución anterior.
    """
    return _parecidas(una, otra)


def catalogo_de_figuras(
    ruta: Path,
    contrasena: str | None = None,
    paginas: tuple[int, int] | None = None,
    progreso: Callable[[int, int], None] | None = None,
    cancelado: Callable[[], bool] | None = None,
) -> list[Figura]:
    """
    Todas las figuras aprovechables del PDF, en orden de página.

    Es lo mismo que mira la conversión cuando coloca una figura en cada
    diapositiva, pero de una vez y para enseñarlo: la galería de la app lo usa
    para que se pueda descartar lo que no sirva antes de gastar un token.

    Recorrer un PDF largo rasterizando cada región lleva su tiempo, así que
    `progreso(hecho, total)` se llama al acabar cada página y `cancelado()`
    permite abandonar a medias.
    """
    total_paginas = len(abrir_pdf(ruta, contrasena).pages)
    primera, ultima = paginas or (1, total_paginas)
    primera, ultima = max(1, primera), min(total_paginas, ultima)
    cuantas = max(0, ultima - primera + 1)

    encontradas: list[Figura] = []
    for hechas, pagina in enumerate(range(primera, ultima + 1), 1):
        if cancelado is not None and cancelado():
            raise Cancelado("Búsqueda de figuras cancelada.")
        encontradas.extend(figuras_de_pagina(ruta, pagina, contrasena))
        if progreso is not None:
            progreso(hechas, cuantas)
    log.info("%d figura(s) en %d página(s).", len(encontradas), cuantas)
    return encontradas


# ── Figuras puestas a mano: la propia, y el recorte ──────────────────────────
#
# La detección automática acierta casi siempre, pero hay dos casos que no puede
# resolver y que son justamente los que más molestan: la figura que uno tiene
# en mejor calidad por otro lado, y la que sale bien pero con medio pie de foto
# o un trozo de la página de al lado. Para eso están estas dos.

# Lo que se acepta como figura propia. Pillow abre más formatos, pero python-pptx
# no los inserta todos: esto es lo que seguro acaba bien en el .pptx.
FORMATOS_PROPIOS: Final[tuple[str, ...]] = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff")
MAX_MB_FIGURA_PROPIA: Final[float] = 25.0


def _con_su_modo(img: Any) -> Any:
    """Copia en un modo que PNG y PowerPoint entienden, sin perder la transparencia."""
    if _tiene_alfa(img):
        return img.convert("RGBA")
    return img.copy() if img.mode in ("RGB", "L") else img.convert("RGB")


def cargar_figura_propia(ruta: Path | str) -> bytes:
    """
    Lee una imagen del disco y la deja lista para meterla en una diapositiva.

    Se normaliza a PNG y se reduce si viene enorme, igual que las figuras
    extraídas del PDF: una foto de 6.000 píxeles de ancho engorda el .pptx
    varios megas sin verse mejor proyectada.
    """
    origen = Path(ruta).expanduser()
    if not origen.is_file():
        raise ErrorDeUso(f"No encuentro la imagen: {origen}")
    if origen.suffix.lower() not in FORMATOS_PROPIOS:
        admitidos = ", ".join(FORMATOS_PROPIOS)
        raise ErrorDeUso(f"«{origen.suffix}» no es un formato de imagen admitido ({admitidos}).")
    megas = origen.stat().st_size / 1_048_576
    if megas > MAX_MB_FIGURA_PROPIA:
        raise ErrorDeUso(
            f"La imagen ocupa {megas:.0f} MB, demasiado para una diapositiva "
            f"(el tope son {MAX_MB_FIGURA_PROPIA:.0f} MB)."
        )

    datos = origen.read_bytes()
    Image = _pillow()
    if Image is None:
        return datos  # sin Pillow se mete tal cual: python-pptx se apaña
    try:
        with Image.open(io.BytesIO(datos)) as original:
            img = _con_su_modo(original)
            if img.width > FIGURA_ANCHO_MAXIMO_PX:
                alto = round(img.height * FIGURA_ANCHO_MAXIMO_PX / img.width)
                img = img.resize((FIGURA_ANCHO_MAXIMO_PX, alto), Image.LANCZOS)
            memoria = io.BytesIO()
            img.save(memoria, format="PNG", optimize=True)
            return memoria.getvalue()
    except Exception as exc:  # noqa: BLE001 - un fichero con extensión mentirosa
        raise ErrorDeUso(f"No he podido leer la imagen «{origen.name}»: {exc}") from exc


def recortar_imagen(datos: bytes, recorte: Sequence[float]) -> bytes:
    """
    Aplica un recorte a una imagen ya cargada.

    El recorte va en proporciones de 0 a 1 (x0, y0, x1, y1), no en píxeles: así
    sigue valiendo aunque la figura se vuelva a extraer a otra resolución, que
    es justo lo que pasa al reabrir un guion guardado.
    """
    if len(recorte) != 4:
        return datos
    x0, y0, x1, y1 = (max(0.0, min(1.0, float(v))) for v in recorte)
    if x1 - x0 < 0.02 or y1 - y0 < 0.02:
        return datos  # un recorte de dos píxeles es un clic, no una intención
    Image = _pillow()
    if Image is None:
        return datos
    try:
        with Image.open(io.BytesIO(datos)) as original:
            img = _con_su_modo(original)
            caja = (
                round(x0 * img.width),
                round(y0 * img.height),
                round(x1 * img.width),
                round(y1 * img.height),
            )
            img = img.crop(caja)
            memoria = io.BytesIO()
            img.save(memoria, format="PNG", optimize=True)
            return memoria.getvalue()
    except Exception as exc:  # noqa: BLE001 - el recorte nunca debe tumbar el montaje
        log.debug("No he podido recortar la figura: %s", exc, exc_info=True)
        return datos


# El SVG de cada figura que se ha entregado como PNG, por la huella SHA-1 de ese PNG.
# `imagen_de_pagina` devuelve solo bytes (lo que consume el montaje); el SVG viaja
# aparte y el montaje lo recoge con `svg_de_figura` si la figura sigue siendo la
# misma. Si la figura se ha recortado o sustituido, los bytes cambian y el SVG ya
# no se encuentra: justo lo que se quiere, porque ya no sería la misma imagen.
_SVG_DE_PNG: dict[str, bytes] = {}


def _clave_png(datos: bytes) -> str:
    return hashlib.sha1(datos).hexdigest()


def svg_de_figura(png: bytes) -> bytes | None:
    """El SVG de esa figura, si se generó al elegirla; None si no hay."""
    return _SVG_DE_PNG.get(_clave_png(png))


# El rótulo («Figura 3: …») de cada figura entregada, por la huella de sus bytes, para
# el texto alternativo. Igual que el SVG, viaja aparte porque `imagen_de_pagina` solo
# devuelve bytes. Aquí sí vale una figura recortada: sigue siendo la misma figura.
_ROTULO_DE_PNG: dict[str, str] = {}
ALT_MAXIMO: Final[int] = 250  # caracteres; más largo, los lectores de pantalla lo cortan


def rotulo_de_figura(datos: bytes) -> str:
    """El rótulo que llevaba esa figura en el PDF; cadena vacía si no tenía."""
    return _ROTULO_DE_PNG.get(_clave_png(datos), "")


def texto_alternativo(datos: bytes, titulo: str = "") -> str:
    """
    El texto alternativo de una figura, para lectores de pantalla.

    Su rótulo en el PDF si lo tenía («Figura 2.2: Clases de direcciones IP»); si no,
    una frase con el título de la diapositiva. Nunca vacío ni demasiado largo.
    """
    texto = " ".join(rotulo_de_figura(datos).split())
    if not texto:
        titulo = " ".join(titulo.split())
        texto = f"Figura de «{titulo}»" if titulo else "Figura"
    return texto if len(texto) <= ALT_MAXIMO else texto[: ALT_MAXIMO - 1].rstrip() + "…"


def svg_de_region(ruta: Path, numero: int, caja: Caja, contrasena: str | None = None) -> bytes | None:
    """
    La región de una página como SVG, con el texto convertido en trazos.

    MuPDF escribe el SVG de la página entera aunque se recorte con la caja de
    página (83 KB por figura en un apunte sencillo), así que antes de exportar
    se borra todo lo que queda fuera de la región, en una copia de la página
    en memoria. Queda en una quinta parte y se ve igual. El texto va como
    trazos para que no dependa de las fuentes del equipo donde se abra.

    Devuelve None si PyMuPDF falla (la figura seguirá yendo como PNG).
    """
    doc = _documento(ruta, contrasena)
    if doc is None or not 1 <= numero <= doc.page_count:
        return None
    try:
        pymupdf = _pymupdf()  # existe: `_documento` ya lo comprobó
        copia = pymupdf.open()
        copia.insert_pdf(doc, from_page=numero - 1, to_page=numero - 1)
        pagina = copia[0]
        region = pymupdf.Rect(*caja)
        pagina_rect = pagina.rect
        # Un pequeño margen para que el borrado no roce los trazos del borde.
        conservar = pymupdf.Rect(region.x0 - 3, region.y0 - 3, region.x1 + 3, region.y1 + 3) & pagina_rect
        for fuera in (
            pymupdf.Rect(pagina_rect.x0, pagina_rect.y0, pagina_rect.x1, conservar.y0),
            pymupdf.Rect(pagina_rect.x0, conservar.y1, pagina_rect.x1, pagina_rect.y1),
            pymupdf.Rect(pagina_rect.x0, conservar.y0, conservar.x0, conservar.y1),
            pymupdf.Rect(conservar.x1, conservar.y0, pagina_rect.x1, conservar.y1),
        ):
            if fuera.width > 0 and fuera.height > 0:
                pagina.add_redact_annot(fuera)
        pagina.apply_redactions(
            images=pymupdf.PDF_REDACT_IMAGE_REMOVE,
            graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED,
            text=pymupdf.PDF_REDACT_TEXT_REMOVE,
        )
        pagina.set_cropbox(region)
        svg = str(pagina.get_svg_image(text_as_path=True))
    except Exception as exc:  # noqa: BLE001 - la figura seguirá yendo como PNG
        log.debug("No he podido exportar la figura como SVG: %s", exc, exc_info=True)
        return None
    return svg.encode("utf-8") if "<svg" in svg else None


def imagen_de_pagina(
    ruta: Path,
    pagina: int,
    contrasena: str | None = None,
    usadas: set[tuple[int, bytes]] | None = None,
    excluidas: set[int] | None = None,
    preferida: int | None = None,
    propia: str = "",
    recorte: Sequence[float] = (),
    vectorial: bool = False,
    reparto: int = 1,
) -> bytes | None:
    """
    Mejor figura de una página (PNG o JPEG), o None si no hay ninguna aprovechable.

    `reparto` es cuántas diapositivas se reparten las figuras de la página: con
    más de una se dan por orden de lectura (ver `ordenar_para_repartir`).

    `usadas` lleva las miniaturas de las figuras ya colocadas, para que dos
    diapositivas de la misma página no acaben con el mismo dibujo; la figura
    elegida se añade al conjunto.

    `excluidas` son las que se han descartado a mano en la galería: no se usan
    nunca. `preferida` es la huella de la que se ha elegido a mano para esta
    diapositiva o esta página, y se mira antes que la puntuación automática.

    `propia` es la ruta de una imagen del disco que sustituye a la del PDF: si
    está, no se mira el documento siquiera. `recorte` recorta lo que salga, en
    proporciones de 0 a 1.

    Con `vectorial`, la figura elegida que sea un dibujo vectorial (y no se
    recorte) deja además su SVG a mano para el montaje: ver `svg_de_figura`.
    """
    if propia:
        datos = cargar_figura_propia(propia)
        return recortar_imagen(datos, recorte) if recorte else datos

    candidatas = figuras_de_pagina(ruta, pagina, contrasena)
    if not preferida:
        # La foto de un listado o de una tabla sobra: ya van escritos.
        escritos = [e.caja for e in extractos_de_pagina(ruta, pagina, contrasena)]
        candidatas = [
            f for f in candidatas
            if not (f.caja and any(_solapan(f.caja, caja) > 0.6 for caja in escritos))
        ]
    if excluidas:
        candidatas = [
            f for f in candidatas if not any(_parecidas(f.huella, fuera) for fuera in excluidas)
        ]
    candidatas = ordenar_para_repartir(candidatas, reparto)
    if preferida:
        candidatas = sorted(
            candidatas, key=lambda f: (f.huella != preferida, not _parecidas(f.huella, preferida))
        )
    for figura in candidatas:
        if usadas is not None:
            miniatura = _miniatura(figura.datos)
            if any(_identicas(miniatura, previa) for previa in usadas):
                continue
            usadas.add(miniatura)
        log.debug(
            "Figura %s de la página %d (%d×%d px)%s",
            figura.tipo,
            figura.pagina,
            figura.ancho,
            figura.alto,
            f" · {figura.rotulo}" if figura.rotulo else "",
        )
        if vectorial and not recorte and figura.caja and figura.tipo in ("vectorial", "mixta", "ecuación"):
            svg = svg_de_region(ruta, figura.pagina, figura.caja, contrasena)
            if svg:
                _SVG_DE_PNG[_clave_png(figura.datos)] = svg
        entregada = recortar_imagen(figura.datos, recorte) if recorte else figura.datos
        if figura.rotulo:
            _ROTULO_DE_PNG[_clave_png(entregada)] = figura.rotulo
        return entregada
    return None


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 4 ter. CÓDIGO Y TABLAS DEL PDF                                           ║
# ╚═══════════════════════════════════════════════════════════════════════════╝
#
# El modelo lee bien el código y las tablas, pero al copiarlos puede perder la
# sangría (en Python lo es todo) o bailar una celda; y en modo «texto» solo le
# llega el texto plano. Por eso se extraen aquí con PyMuPDF: el código, por la
# letra monoespaciada y la posición de cada trozo; las tablas, con su detector.
# Se le pasan al modelo y, al terminar, lo suyo se contrasta con esto.


@dataclass(slots=True)
class Extracto:
    """Un listado o una tabla tal como están en una página."""

    pagina: int
    tipo: str  # «codigo» o «tabla»
    caja: Caja
    codigo: str = ""
    lenguaje: str = ""
    filas: list[list[str]] = field(default_factory=list)


_EXTRACTOS: dict[tuple[str, str | None, float, int], list[Extracto]] = {}

_FUENTE_MONO: Final[re.Pattern[str]] = re.compile(
    r"courier|mono|consol|menlo|cmtt|lmtt|sftt|inconsolata|typewriter|sourcecode|nimbusmon|andale",
    re.IGNORECASE,
)

_SENALES: Final[dict[str, tuple[str, ...]]] = {
    "python": (
        r"^\s*(def|class)\s+\w+.*:\s*(#.*)?$",
        r"^\s*(from\s+[\w.]+\s+)?import\s+[\w.*]+",
        r"^\s*(if|elif|else|for|while|try|except|with)\b[^{;]*:\s*(#.*)?$",
        r"\bprint\(|\bself\.|\brange\(|\bNone\b|\bTrue\b",
        r"^\s*#(?!\s*(include|define|if|endif|pragma))",
    ),
    "c": (
        r"^\s*#\s*(include|define|ifdef|ifndef|endif|pragma)\b",
        r";\s*(//.*|/\*.*)?$",
        r"^\s*[{}]|[{]\s*$",
        r"\b(int|void|float|char|double|long|unsigned|static|struct|uint\d+_t)\b\s+\*?\w+",
        r"//|/\*|\bprintf\(|->",
    ),
    "matlab": (
        r"^\s*%",
        r"^\s*end\s*;?\s*(%.*)?$",
        r"^\s*function\b",
        r"\b(plot|zeros|ones|disp|linspace|figure|xlabel|ylabel|subplot|clc|clear|tf|step|size|length)\b\s*(\(|all|;|$)",
        r"\.\*|\.\^|\./|\[[^\]]*;[^\]]*\]",
    ),
}


def detectar_lenguaje(codigo: str) -> str:
    """«python», «c», «matlab» o cadena vacía, por las señales de cada uno."""
    lineas = codigo.splitlines()
    puntos = {
        lenguaje: sum(1 for patron in patrones for linea in lineas if re.search(patron, linea))
        for lenguaje, patrones in _SENALES.items()
    }
    mejor = max(puntos, key=lambda k: puntos[k])
    return mejor if puntos[mejor] >= 2 else ""


def _lineas_visuales(pagina: Any) -> list[tuple[float, list[dict[str, Any]]]]:
    """Los trozos de texto de la página, juntados por renglón (línea base)."""
    trozos: list[dict[str, Any]] = []
    for bloque in pagina.get_text("dict").get("blocks", []):
        for linea in bloque.get("lines", []):
            trozos.extend(s for s in linea.get("spans", []) if s.get("text", "").strip())
    trozos.sort(key=lambda s: (s["origin"][1], s["origin"][0]))
    renglones: list[tuple[float, list[dict[str, Any]]]] = []
    for trozo in trozos:
        base = float(trozo["origin"][1])
        if renglones and abs(base - renglones[-1][0]) <= 2.0:
            renglones[-1][1].append(trozo)
        else:
            renglones.append((base, [trozo]))
    return [(base, sorted(grupo, key=lambda s: s["origin"][0])) for base, grupo in renglones]


def _es_mono(trozo: dict[str, Any]) -> bool:
    return bool(int(trozo.get("flags", 0)) & 8) or bool(_FUENTE_MONO.search(str(trozo.get("font", ""))))


def _renglon_de_codigo(grupo: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
    """Los trozos monoespaciados del renglón, si el renglón es código."""
    # El número de línea de un listado suele ir en otra letra: se quita.
    if len(grupo) > 1 and not _es_mono(grupo[0]) and grupo[0]["text"].strip().isdigit():
        grupo = grupo[1:]
    total = sum(len(s["text"].replace(" ", "")) for s in grupo)
    mono = sum(len(s["text"].replace(" ", "")) for s in grupo if _es_mono(s))
    return grupo if total and mono / total >= 0.85 else None


def _componer_listado(renglones: list[tuple[float, list[dict[str, Any]]]]) -> tuple[str, Caja]:
    """El texto de un listado, con la sangría deducida de la posición."""
    anchos = sorted(
        (s["bbox"][2] - s["bbox"][0]) / len(s["text"]) for _, g in renglones for s in g if len(s["text"]) > 1
    )
    ancho = anchos[len(anchos) // 2] if anchos else 6.0

    def inicio(trozo: dict[str, Any]) -> float:
        texto = trozo["text"]
        return float(trozo["bbox"][0]) + (len(texto) - len(texto.lstrip())) * ancho

    izquierda = min(inicio(g[0]) for _, g in renglones)
    saltos = sorted(b2 - b1 for (b1, _), (b2, _) in zip(renglones, renglones[1:], strict=False))
    paso = saltos[len(saltos) // 4] if saltos else 12.0
    lineas: list[str] = []
    previa: float | None = None
    for base, grupo in renglones:
        if previa is not None and paso > 0:
            lineas += [""] * min(2, max(0, round((base - previa) / paso) - 1))
        previa = base
        linea = ""
        for trozo in grupo:
            columna = max(0, round((inicio(trozo) - izquierda) / ancho))
            linea += " " * max(0, columna - len(linea)) + trozo["text"].strip()
            if trozo["text"].endswith(" "):
                linea += " "
        lineas.append(linea.rstrip())
    # Números de línea escritos en la misma letra monoespaciada.
    con_texto = [x for x in lineas if x.strip()]
    numeros = [re.match(r"\s*(\d{1,4})(\s|$)", x) for x in con_texto]
    if len(con_texto) > 2 and all(numeros):
        valores = [int(m.group(1)) for m in numeros if m]
        if valores == list(range(valores[0], valores[0] + len(valores))):
            lineas = [re.sub(r"^\s*\d{1,4} ?", "", x) for x in lineas]
            sobra = min(len(x) - len(x.lstrip()) for x in lineas if x.strip())
            lineas = [x[sobra:] for x in lineas]
    cajas = [s["bbox"] for _, g in renglones for s in g]
    caja = (
        min(c[0] for c in cajas), min(c[1] for c in cajas),
        max(c[2] for c in cajas), max(c[3] for c in cajas),
    )
    return "\n".join(lineas).strip("\n"), caja


def _bloques_de_codigo(pagina: Any, numero: int) -> list[Extracto]:
    grupos: list[list[tuple[float, list[dict[str, Any]]]]] = [[]]
    for base, grupo in _lineas_visuales(pagina):
        mono = _renglon_de_codigo(grupo)
        if mono is None:
            grupos.append([])
            continue
        actual = grupos[-1]
        if actual and base - actual[-1][0] > 3.5 * float(mono[0].get("size", 10)):
            grupos.append([])
        grupos[-1].append((base, mono))
    bloques: list[Extracto] = []
    for renglones in grupos:
        if len(renglones) < CODIGO_LINEAS_MINIMAS:
            continue
        codigo, caja = _componer_listado(renglones)
        lineas = [x for x in codigo.splitlines() if x.strip()]
        lenguaje = detectar_lenguaje(codigo)
        simbolos = sum(1 for x in lineas if re.search(r"[=(){};\[\]]", x))
        if len(lineas) >= CODIGO_LINEAS_MINIMAS and (lenguaje or simbolos >= len(lineas) / 2):
            bloques.append(Extracto(numero, "codigo", caja, codigo=codigo, lenguaje=lenguaje))
    return bloques


def limpiar_tabla(crudas: Any) -> list[list[str]]:
    """Filas rectangulares de texto, sin filas ni columnas vacías; [] si no es tabla."""
    if not isinstance(crudas, (list, tuple)):
        return []
    filas = [
        [normalizar_texto(str(c).replace("\n", " ")) if c is not None else "" for c in fila]
        for fila in crudas
        if isinstance(fila, (list, tuple))
    ]
    columnas = max((len(f) for f in filas), default=0)
    filas = [f + [""] * (columnas - len(f)) for f in filas if any(f)]
    utiles = [i for i in range(columnas) if any(f[i] for f in filas)]
    filas = [[f[i] for i in utiles[:TABLA_COLUMNAS_MAXIMAS]] for f in filas]
    return filas if len(filas) >= 2 and len(utiles) >= 2 else []


def _sin_anadidos(pagina: Any, tabla: Any) -> Any:
    """
    La tabla sin lo que el detector le haya pegado alrededor.

    Unas cajas o flechas junto a una tabla pueden contarse como parte de ella
    (filas vacías y columnas de más): se vuelve a buscar en una copia de la página
    sin los trazos que quedan fuera del primer tramo de filas con texto.
    """
    con_texto = [any(str(c or "").strip() for c in fila) for fila in tabla.extract()]
    modulo = _pymupdf()
    if True not in con_texto or modulo is None:
        return tabla
    inicio = con_texto.index(True)
    fin = next((i for i in range(inicio, len(con_texto)) if not con_texto[i]), len(con_texto))
    if True not in con_texto[fin:]:
        return tabla
    arriba, abajo = tabla.rows[inicio].bbox[1], tabla.rows[fin - 1].bbox[3]
    copia = modulo.open()
    try:
        copia.insert_pdf(pagina.parent, from_page=pagina.number, to_page=pagina.number)
        sola = copia[0]
        marco = sola.rect
        for fuera in ((0, 0, marco.width, arriba - 10), (0, abajo + 10, marco.width, marco.height)):
            if fuera[3] > fuera[1]:
                sola.add_redact_annot(modulo.Rect(fuera), fill=False)
        sola.apply_redactions(
            images=modulo.PDF_REDACT_IMAGE_NONE,
            graphics=modulo.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
        )
        otras = sola.find_tables().tables
        if not otras:
            return tabla
        mejor = max(otras, key=lambda x: x.row_count * x.col_count)
        celdas = mejor.extract()
        filas = [SimpleNamespace(bbox=tuple(f.bbox), cells=list(f.cells)) for f in mejor.rows]
        return SimpleNamespace(bbox=tuple(mejor.bbox), rows=filas, extract=lambda: celdas)
    finally:
        copia.close()


def _tablas(pagina: Any, numero: int, ocupado: Sequence[Caja]) -> list[Extracto]:
    buscar = getattr(pagina, "find_tables", None)
    if buscar is None:
        return []
    # PyMuPDF puede escribir recomendaciones por la salida estándar.
    with contextlib.redirect_stdout(io.StringIO()):
        encontradas = [_sin_anadidos(pagina, t) for t in buscar().tables]
    tablas: list[Extracto] = []
    for tabla in encontradas:
        caja: Caja = tuple(float(v) for v in tabla.bbox)  # type: ignore[assignment]
        filas = limpiar_tabla(tabla.extract())
        if not filas or any(_solapan(caja, otra) > 0.5 for otra in ocupado):
            continue
        celdas = [c for f in filas for c in f]
        llenas = [c for c in celdas if c]
        # Un diagrama con cajas parece una tabla medio vacía; un párrafo
        # enmarcado, una tabla de celdas larguísimas.
        if len(llenas) / len(celdas) < 0.7 or sum(map(len, llenas)) / len(llenas) > 90:
            continue
        # Una caja con sombra (un organigrama) parece una rejilla de 2×2 y, según
        # la versión de PyMuPDF, sale como tabla con el mismo texto repetido.
        if len(set(llenas)) < 2:
            continue
        tablas.append(Extracto(numero, "tabla", caja, filas=filas))
    return tablas


def extractos_de_pagina(ruta: Path, numero: int, contrasena: str | None = None) -> list[Extracto]:
    """Listados y tablas de una página; lista vacía sin PyMuPDF."""
    try:
        marca = ruta.stat().st_mtime
    except OSError:
        return []
    clave = (str(ruta), contrasena, marca, numero)
    if clave not in _EXTRACTOS:
        encontrados: list[Extracto] = []
        doc = _documento(ruta, contrasena)
        if doc is not None and 1 <= numero <= doc.page_count:
            try:
                pagina = doc.load_page(numero - 1)
                codigo = _bloques_de_codigo(pagina, numero)
                encontrados = codigo + _tablas(pagina, numero, [e.caja for e in codigo])
            except Exception as exc:  # noqa: BLE001 - la página se queda sin extractos
                log.debug("No he podido buscar código y tablas (pág. %d): %s", numero, exc, exc_info=True)
        _EXTRACTOS[clave] = encontrados
    return _EXTRACTOS[clave]


def tabla_a_markdown(filas: Sequence[Sequence[str]]) -> str:
    if not filas:
        return ""

    def linea(fila: Sequence[str]) -> str:
        return "| " + " | ".join(c.replace("|", "\\|") for c in fila) + " |"

    return "\n".join([linea(filas[0]), linea(["---"] * len(filas[0])), *map(linea, filas[1:])])


def resumen_de_extractos(ruta: Path, desde: int, hasta: int, contrasena: str | None) -> str:
    """Lo detectado en esas páginas, para añadirlo al encargo del lote."""
    trozos: list[str] = []
    largo = 0
    for numero in range(desde, hasta + 1):
        for e in extractos_de_pagina(ruta, numero, contrasena):
            if e.tipo == "codigo":
                trozo = f"[página {numero} · código {e.lenguaje}]\n```\n{e.codigo}\n```"
            else:
                trozo = f"[página {numero} · tabla]\n{tabla_a_markdown(e.filas)}"
            if largo + len(trozo) <= 24_000:
                trozos.append(trozo)
                largo += len(trozo)
    if not trozos:
        return ""
    return (
        "\n\nCÓDIGO Y TABLAS DETECTADOS EN ESTAS PÁGINAS (cópialos en «codigo» o «tabla» "
        "tal como están aquí; si alguno no es lo que parece, ignóralo):\n\n" + "\n\n".join(trozos)
    )


def figuras_numeradas(
    ruta: Path, desde: int, hasta: int, contrasena: str | None = None
) -> dict[str, Figura]:
    """
    Las figuras de esas páginas con un identificador estable: «F9.1» es la primera
    de la página 9 en orden de lectura. No entran las ecuaciones ni la foto de un
    listado o de una tabla, que ya van escritos.
    """
    salida: dict[str, Figura] = {}
    for numero in range(desde, hasta + 1):
        escritos = [e.caja for e in extractos_de_pagina(ruta, numero, contrasena)]
        suyas = [
            f for f in figuras_de_pagina(ruta, numero, contrasena)
            if f.tipo != "ecuación"
            and not (f.caja and any(_solapan(f.caja, caja) > 0.6 for caja in escritos))
        ]
        suyas.sort(key=lambda f: (f.caja[1], f.caja[0]) if f.caja else (0.0, 0.0))
        for orden, figura in enumerate(suyas, 1):
            salida[f"F{numero}.{orden}"] = figura
    return salida


def resumen_de_figuras(ruta: Path, desde: int, hasta: int, contrasena: str | None) -> str:
    """La lista de figuras, para que el modelo diga cuál usa cada diapositiva."""
    lineas = [
        f"[{clave}] página {f.pagina}: {' '.join(f.rotulo.split()) or 'sin pie'}"
        for clave, f in figuras_numeradas(ruta, desde, hasta, contrasena).items()
    ]
    if not lineas:
        return ""
    return (
        "\n\nFIGURAS DE ESTAS PÁGINAS, numeradas en orden de lectura. En «figura_id» pon la "
        "que ilustra cada diapositiva de contenido, y en «pagina» su página. No repitas "
        "ninguna y procura que no quede sin usar la que enseñe algo:\n" + "\n".join(lineas)
    )


def asignar_figuras(diapositivas: Sequence[Diapositiva], cfg: Config) -> None:
    """
    Convierte la figura que ha pedido el modelo en la huella que usa el montaje.

    Manda lo decidido a mano en la galería, y cada figura va a una sola diapositiva.
    """
    if not (cfg.figuras and cfg.pdf):
        return
    catalogo: dict[int, dict[str, Figura]] = {}
    dadas: set[str] = set()
    for d in diapositivas:
        hallado = re.fullmatch(r"F(\d+)\.\d+", d.figura_id)
        if not hallado or d.tipo != "contenido" or d.codigo or d.tabla or d.sin_figura:
            continue
        pagina = int(hallado.group(1))
        if pagina not in catalogo:
            catalogo[pagina] = figuras_numeradas(cfg.pdf, pagina, pagina, cfg.contrasena)
        figura = catalogo[pagina].get(d.figura_id)
        if figura is None or d.figura_id in dadas:
            continue
        if pagina in cfg.figuras_elegidas or pagina in cfg.figuras_propias:
            continue
        d.figura, d.pagina = figura.huella, pagina
        dadas.add(d.figura_id)


def colocar_huerfanas(
    diapositivas: list[Diapositiva], cfg: Config, lotes: Sequence[tuple[int, int]]
) -> int:
    """
    Que ninguna figura se quede fuera. Las que no tienen dueña van a las
    diapositivas libres de su página y, si no bastan (dos figuras y una sola
    diapositiva), a una propia. Devuelve cuántas diapositivas ha añadido.

    En una página con figura elegida a mano en la galería no se reparte nada:
    allí decide quien la eligió, y solo se añade si no hay dónde ponerla.
    """
    if not (cfg.figuras and cfg.pdf):
        return 0
    puestas = [d.figura for d in diapositivas if d.figura]
    anadidas = 0
    for desde, hasta in lotes:
        por_pagina: dict[int, list[Figura]] = {}
        for figura in figuras_numeradas(cfg.pdf, desde, hasta, cfg.contrasena).values():
            if any(_parecidas(figura.huella, otra) for otra in [*puestas, *cfg.figuras_excluidas]):
                continue
            por_pagina.setdefault(figura.pagina, []).append(figura)
        for pagina, pendientes in por_pagina.items():
            libres = [d for d in diapositivas if d.pagina == pagina and pide_figura(d)]
            if pagina in cfg.figuras_elegidas or pagina in cfg.figuras_propias:
                if libres:
                    continue
            else:
                for diapositiva, figura in zip(libres, pendientes, strict=False):
                    diapositiva.figura = figura.huella
                    puestas.append(figura.huella)
                pendientes = pendientes[len(libres):]
            for figura in pendientes:
                suyas = [d.titulo for d in diapositivas if d.pagina == pagina and d.titulo]
                titulo = " ".join(figura.rotulo.split()) or (
                    suyas[-1] if suyas else f"Figura de la página {pagina}"
                )
                donde = next(
                    (i for i, d in enumerate(diapositivas) if d.pagina > pagina), len(diapositivas)
                )
                diapositivas.insert(
                    donde, Diapositiva(titulo=titulo[:70], pagina=pagina, figura=figura.huella)
                )
                puestas.append(figura.huella)
                anadidas += 1
    return anadidas


def _sin_espacios(linea: str) -> str:
    return "".join(linea.split())


def _lineas_utiles(codigo: str) -> list[str]:
    return [_sin_espacios(x) for x in codigo.splitlines() if x.strip()]


def _como_en_el_pdf(codigo: str, original: str) -> str | None:
    """El tramo del original que coincide con «codigo», con su sangría; None si no está."""
    busca = _lineas_utiles(codigo)
    lineas = original.splitlines()
    con_texto = [i for i, x in enumerate(lineas) if x.strip()]
    for a in range(len(con_texto) - len(busca) + 1):
        if busca and [_sin_espacios(lineas[i]) for i in con_texto[a : a + len(busca)]] == busca:
            return "\n".join(lineas[con_texto[a] : con_texto[a + len(busca) - 1] + 1])
    return None


def _parecido_de_tablas(una: Sequence[Sequence[str]], otra: Sequence[Sequence[str]]) -> float:
    celdas = {_sin_espacios(c).lower() for f in una for c in f if c.strip()}
    otras = {_sin_espacios(c).lower() for f in otra for c in f if c.strip()}
    return len(celdas & otras) / len(celdas) if celdas else 0.0


def _tabla_ya_puesta(
    tabla: Sequence[Sequence[str]], diapositivas: Sequence[Diapositiva]
) -> bool:
    """
    ¿Están ya en alguna diapositiva las filas de datos de esta tabla del PDF?

    Se compara fila con fila, no celdas sueltas: dos tablas distintas del mismo
    asunto (los rangos públicos y los privados) comparten muchas celdas, pero
    ninguna fila. Una fila está puesta si otra lleva más de la mitad de sus
    celdas, y la tabla, si lo están al menos la mitad de sus filas.
    """

    def celdas(fila: Sequence[str]) -> set[str]:
        return {_sin_espacios(c).lower() for c in fila if c.strip()}

    puestas = [celdas(f) for d in diapositivas for f in d.tabla]
    datos = [c for f in tabla[1:] or tabla if (c := celdas(f))]
    halladas = sum(any(len(f & otra) > len(f) / 2 for otra in puestas) for f in datos)
    return bool(datos) and halladas >= len(datos) / 2


def ajustar_a_origen(diapositivas: Sequence[Diapositiva], cfg: Config) -> None:
    """Sustituye el código y las tablas del modelo por los del PDF cuando coinciden."""
    if cfg.pdf is None:
        return
    for d in diapositivas:
        if not d.pagina or not (d.codigo or d.tabla):
            continue
        for e in extractos_de_pagina(cfg.pdf, d.pagina, cfg.contrasena):
            if d.codigo and e.tipo == "codigo":
                exacto = _como_en_el_pdf(d.codigo, e.codigo)
                if exacto is not None:
                    d.codigo, d.lenguaje = exacto, d.lenguaje or e.lenguaje
                    break
            elif d.tabla and e.tipo == "tabla":
                misma_forma = len(d.tabla) == len(e.filas) and len(d.tabla[0]) == len(e.filas[0])
                if misma_forma and _parecido_de_tablas(d.tabla, e.filas) >= 0.7:
                    d.tabla = [list(f) for f in e.filas]
                    break


def anadir_lo_que_falta(
    diapositivas: list[Diapositiva], cfg: Config, lotes: Sequence[tuple[int, int]]
) -> int:
    """
    Añade una diapositiva por cada listado o tabla detectados que no esté en ninguna.

    Solo hasta la última página que el guion ha llegado a tratar: si se cortó por
    el máximo de diapositivas, lo de detrás tampoco se pidió.
    """
    if cfg.pdf is None:
        return 0
    ultima = max((d.pagina for d in diapositivas), default=0)
    en_codigo = {x for d in diapositivas for x in _lineas_utiles(d.codigo)}
    anadidas = 0
    for desde, hasta in lotes:
        for numero in range(desde, min(hasta, ultima) + 1):
            for e in extractos_de_pagina(cfg.pdf, numero, cfg.contrasena):
                if e.tipo == "codigo":
                    lineas = _lineas_utiles(e.codigo)
                    if sum(x in en_codigo for x in lineas) >= len(lineas) / 2:
                        continue
                elif _tabla_ya_puesta(e.filas, diapositivas):
                    continue
                anteriores = [i for i, d in enumerate(diapositivas) if 0 < d.pagina <= numero]
                sitio = anteriores[-1] + 1 if anteriores else len(diapositivas)
                vecina = diapositivas[sitio - 1] if sitio else None
                que = "código" if e.tipo == "codigo" else "tabla"
                # Con varias en la misma página, la vecina es la recién añadida.
                base = re.sub(r"( \((código|tabla)\))+$", "", vecina.titulo) if vecina else ""
                titulo = (
                    f"{base} ({que})"
                    if vecina and vecina.pagina == numero and vecina.tipo != "seccion"
                    else f"{que.capitalize()} de la página {numero}"
                )
                diapositivas.insert(
                    sitio,
                    Diapositiva(
                        titulo=titulo,
                        pagina=numero,
                        codigo=e.codigo,
                        lenguaje=e.lenguaje,
                        tabla=[list(f) for f in e.filas],
                    ),
                )
                anadidas += 1
    return anadidas


def _rangos(numeros: Sequence[int]) -> str:
    """«3-5, 17» a partir de [3, 4, 5, 17]."""
    tramos: list[list[int]] = []
    for n in sorted(set(numeros)):
        if tramos and n == tramos[-1][1] + 1:
            tramos[-1][1] = n
        else:
            tramos.append([n, n])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in tramos)


# Caracteres a partir de los cuales una página sin diapositiva merece mencionarse.
TEXTO_QUE_CUENTA: Final[int] = 300


def lo_que_queda_fuera(
    diapositivas: Sequence[Diapositiva], cfg: Config, usadas: set[tuple[int, bytes]]
) -> list[str]:
    """
    Qué trae el PDF que no está en ninguna diapositiva, línea a línea.

    `usadas` son las miniaturas de las figuras colocadas en el montaje. Las
    figuras solo se miran si se pidieron.
    """
    citadas = {d.pagina for d in diapositivas if d.pagina and d.tipo != "seccion"}
    if cfg.pdf is None or not citadas:
        return []
    lector = abrir_pdf(cfg.pdf, cfg.contrasena)
    total = len(lector.pages)
    primera, ultima = cfg.paginas or (1, total)
    en_codigo = {x for d in diapositivas for x in _lineas_utiles(d.codigo)}
    figuras: list[int] = []
    tablas: list[int] = []
    listados: list[int] = []
    paginas: list[int] = []
    for numero in range(max(1, primera), min(total, ultima) + 1):
        comprobar_cancelacion(cfg)
        extractos = extractos_de_pagina(cfg.pdf, numero, cfg.contrasena)
        for e in extractos:
            if e.tipo == "codigo":
                lineas = _lineas_utiles(e.codigo)
                if sum(x in en_codigo for x in lineas) < len(lineas) / 2:
                    listados.append(numero)
            elif not _tabla_ya_puesta(e.filas, diapositivas):
                tablas.append(numero)
        if cfg.figuras:
            for f in figuras_de_pagina(cfg.pdf, numero, cfg.contrasena):
                if f.caja and any(_solapan(f.caja, e.caja) > 0.6 for e in extractos):
                    continue
                if any(_parecidas(f.huella, fuera) for fuera in cfg.figuras_excluidas):
                    continue
                miniatura = _miniatura(f.datos)
                if not any(_identicas(miniatura, previa) for previa in usadas):
                    figuras.append(numero)
        if numero not in citadas and len(texto_de_pagina(lector, numero - 1)) >= TEXTO_QUE_CUENTA:
            paginas.append(numero)
    lineas = []
    for nombre, hallados in (("Figuras", figuras), ("Tablas", tablas), ("Listados", listados)):
        if hallados:
            lineas.append(f"{nombre}: {len(hallados)} (pág. {_rangos(hallados)})")
    if paginas:
        lineas.append(f"Páginas con texto sin ninguna diapositiva: {_rangos(paginas)}")
    return lineas


def informar_de_lo_que_falta(
    diapositivas: Sequence[Diapositiva], cfg: Config, usadas: set[tuple[int, bytes]]
) -> list[str]:
    """Deja el informe en el registro como aviso. Nunca estropea una conversión."""
    try:
        lineas = lo_que_queda_fuera(diapositivas, cfg, usadas)
    except Cancelado:
        raise
    except Exception:  # noqa: BLE001 - el informe es un extra
        log.debug("Se ignora un fallo (informe de lo que queda fuera)", exc_info=True)
        return []
    if lineas:
        log.warning("⚠ Hay contenido del PDF que no está en la presentación:")
        for linea in lineas:
            log.warning("   %s", linea)
    return lineas


def _cortes_de_codigo(codigo: str, maximo: int) -> list[str]:
    """Parte un listado largo, a ser posible por una línea en blanco."""
    lineas = codigo.splitlines()
    trozos: list[str] = []
    while len(lineas) > maximo:
        corte = next((i for i in range(maximo, maximo // 2, -1) if not lineas[i].strip()), maximo)
        trozos.append("\n".join(lineas[:corte]).rstrip())
        lineas = lineas[corte:]
        while lineas and not lineas[0].strip():
            lineas = lineas[1:]
    if lineas:
        trozos.append("\n".join(lineas))
    return trozos


def partir_codigo_y_tablas(diapositivas: Sequence[Diapositiva]) -> list[Diapositiva]:
    """Reparte en varias diapositivas los listados y las tablas que no caben en una."""
    resultado: list[Diapositiva] = []
    for d in diapositivas:
        codigos = _cortes_de_codigo(d.codigo, CODIGO_LINEAS_POR_DIAPOSITIVA) if d.codigo else []
        tablas: list[list[list[str]]] = []
        if d.tabla:
            paso = TABLA_FILAS_POR_DIAPOSITIVA - 1
            tablas = [[d.tabla[0], *d.tabla[i : i + paso]] for i in range(1, len(d.tabla), paso)]
        # Código y tabla juntos no caben: cada cosa en la suya.
        piezas: list[tuple[str, list[list[str]]]] = [(c, []) for c in codigos] + [("", x) for x in tablas]
        if len(piezas) <= 1:
            resultado.append(d)
            continue
        for i, (codigo, tabla) in enumerate(piezas):
            resultado.append(
                replace(
                    d,
                    titulo=d.titulo if i == 0 else f"{d.titulo} (cont.)",
                    subtitulo=d.subtitulo if i == 0 else "",
                    puntos=list(d.puntos) if i == 0 else [],
                    remate=d.remate if i == len(piezas) - 1 else "",
                    notas=d.notas if i == 0 else "",
                    codigo=codigo,
                    tabla=tabla,
                    avisos=[],
                )
            )
    return resultado


def fusionar_pobres(
    diapositivas: Sequence[Diapositiva], maximo: int, con_figuras: bool
) -> list[Diapositiva]:
    """
    Une una diapositiva casi vacía con la contigua del mismo bloque.

    «Casi vacía» es de contenido, sin código ni tabla y con dos puntos o menos.
    El título de la segunda pasa a ser un punto, con los suyos sangrados debajo.
    Con figuras, solo se unen las de la misma página, para no perder la de otra.
    """

    def sencilla(d: Diapositiva) -> bool:
        return (
            d.tipo == "contenido"
            and not (d.codigo or d.tabla or d.figura or d.figura_propia or d.subtitulo)
            and bool(d.puntos)
        )

    resultado: list[Diapositiva] = []
    for d in diapositivas:
        previa = resultado[-1] if resultado else None
        if (
            previa is not None
            and sencilla(previa)
            and sencilla(d)
            and min(len(previa.puntos), len(d.puntos)) <= 2
            and len(previa.puntos) + len(d.puntos) + 1 <= maximo
            and (not con_figuras or previa.pagina == d.pagina)
        ):
            resultado[-1] = replace(
                previa,
                puntos=[
                    *previa.puntos,
                    Punto(texto=d.titulo.removesuffix(" (cont.)")),
                    *(replace(p, nivel=min(2, p.nivel + 1)) for p in d.puntos),
                ],
                remate=d.remate or previa.remate,
                notas="\n\n".join(x for x in (previa.notas, d.notas) if x),
            )
            log.debug("Diapositiva «%s» unida a «%s».", d.titulo, previa.titulo)
            continue
        resultado.append(d)
    return resultado


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 5. DIÁLOGO CON EL MODELO                                                 ║
# ╚═══════════════════════════════════════════════════════════════════════════╝

# Esquema del guion de un lote. Reglas de la salida estructurada de la API:
# todas las propiedades van en `required` (así el orden es estable) y los objetos
# llevan `additionalProperties: false`. No se admiten minimum/maximum, de modo
# que los límites numéricos se explican en la descripción.
ESQUEMA_LOTE: Final[dict[str, Any]] = {
    "type": "object",
    "properties": {
        "diapositivas": {
            "type": "array",
            "description": "Diapositivas de este lote, en orden de exposición.",
            "items": {
                "type": "object",
                "properties": {
                    "tipo": {
                        "type": "string",
                        "enum": list(TIPOS_DIAPOSITIVA),
                        "description": (
                            "seccion: separador de bloque temático. "
                            "contenido: título + puntos. "
                            "dos_columnas: comparación o antes/después. "
                            "cita: una idea o definición destacada."
                        ),
                    },
                    "titulo": {
                        "type": "string",
                        "description": "Título concreto e informativo, máximo 70 caracteres.",
                    },
                    "subtitulo": {
                        "type": "string",
                        "description": (
                            "Apoyo breve del título, o cadena vacía. "
                            "En dos_columnas, los dos encabezados separados por ' | '. "
                            "En cita, la fuente o el autor."
                        ),
                    },
                    "puntos": {
                        "type": "array",
                        "description": (
                            "Cuerpo de la diapositiva: de 3 a 6 puntos en contenido y "
                            "dos_columnas (de 0 a 3 si lleva código o tabla), 1 en cita, "
                            "ninguno en seccion."
                        ),
                        "items": {
                            "type": "object",
                            "properties": {
                                "texto": {
                                    "type": "string",
                                    "description": "Idea completa y autónoma, máximo 140 caracteres.",
                                },
                                "nivel": {
                                    "type": "integer",
                                    "enum": [0, 1, 2],
                                    "description": "Sangría: 0 principal, 1 detalle, 2 matiz.",
                                },
                                "columna": {
                                    "type": "integer",
                                    "enum": [0, 1],
                                    "description": "Solo en dos_columnas: 0 izquierda, 1 derecha.",
                                },
                            },
                            "required": ["texto", "nivel", "columna"],
                            "additionalProperties": False,
                        },
                    },
                    "codigo": {
                        "type": "string",
                        "description": (
                            "Listado de código del documento, copiado literalmente con su "
                            "sangría y sus saltos de línea. Cadena vacía si no hay."
                        ),
                    },
                    "lenguaje": {
                        "type": "string",
                        "enum": list(LENGUAJES),
                        "description": "Lenguaje de «codigo»; cadena vacía si no hay código.",
                    },
                    "tabla": {
                        "type": "array",
                        "description": (
                            "Tabla del documento: una lista por fila, la primera es la "
                            "cabecera, todas con las mismas columnas. Lista vacía si no hay."
                        ),
                        "items": {"type": "array", "items": {"type": "string"}},
                    },
                    "remate": {
                        "type": "string",
                        "description": (
                            "Una sola frase que cierre la diapositiva: la conclusión o la "
                            "advertencia que debe quedar. Máximo 110 caracteres. Cadena "
                            "vacía en las de tipo seccion y cita."
                        ),
                    },
                    "notas": {
                        "type": "string",
                        "description": "Notas del ponente: qué contar al exponer. Cadena vacía si no procede.",
                    },
                    "pagina": {
                        "type": "integer",
                        "description": "Página del PDF de la que sale el contenido; 0 si no se puede precisar.",
                    },
                    "figura_id": {
                        "type": "string",
                        "description": (
                            "Identificador, de la lista de figuras, de la que ilustra esta "
                            "diapositiva de contenido (por ejemplo F9.1). Cadena vacía si ninguna."
                        ),
                    },
                },
                "required": [
                    "tipo", "titulo", "subtitulo", "puntos", "codigo", "lenguaje", "tabla",
                    "remate", "notas", "pagina", "figura_id",
                ],
                "additionalProperties": False,
            },
        }
    },
    "required": ["diapositivas"],
    "additionalProperties": False,
}

# Esquema del marco: portada, índice y cierre, que se piden al final, cuando ya
# se conoce todo el contenido.
ESQUEMA_MARCO: Final[dict[str, Any]] = {
    "type": "object",
    "properties": {
        "titulo": {"type": "string", "description": "Título de la presentación, máximo 70 caracteres."},
        "subtitulo": {"type": "string", "description": "Subtítulo de una línea que sitúe el tema."},
        "indice": {
            "type": "array",
            "description": "De 3 a 8 bloques temáticos, en el orden en que se exponen.",
            "items": {"type": "string"},
        },
        "cierre_titulo": {"type": "string", "description": "Título de la diapositiva final."},
        "cierre_puntos": {
            "type": "array",
            "description": "De 3 a 5 ideas para recordar.",
            "items": {"type": "string"},
        },
    },
    "required": ["titulo", "subtitulo", "indice", "cierre_titulo", "cierre_puntos"],
    "additionalProperties": False,
}


REGLA_BLOQUES_LIBRES: Final[str] = (
    "Abre con una diapositiva «seccion» cada bloque temático, no solo el\n"
    "   primero: como referencia, una cada cuatro o seis diapositivas, y siempre que\n"
    "   el tema cambie de verdad. Su título es el del bloque, y es el que aparecerá\n"
    "   como etiqueta sobre las diapositivas siguientes: si solo hay un bloque, esa\n"
    "   etiqueta se repite en todas y deja de informar. Si el documento trae su\n"
    "   propio índice o sumario, úsalo para decidir los bloques."
)


def prompt_sistema(cfg: Config) -> str:
    """Instrucciones fijas. Se marcan para caché: se repiten en cada lote."""
    # El encargo del perfil va al final, donde pesa más, y con una regla propia
    # para que quede claro que manda sobre las anteriores si se contradicen.
    bloques = REGLA_BLOQUES_LIBRES
    if cfg.bloques:
        lista = "\n".join(f"     · {b}" for b in cfg.bloques)
        bloques = (
            "Los bloques temáticos de esta presentación ya están decididos. Son "
            f"estos, en este orden:\n{lista}\n"
            "   Abre cada bloque con una diapositiva «seccion» cuyo título sea EXACTAMENTE\n"
            "   el del bloque, tal como está escrito arriba, y mete después las diapositivas\n"
            "   que le correspondan. No inventes bloques nuevos, no cambies su redacción y\n"
            "   no los reordenes. Si en las páginas de un lote no empieza ningún bloque,\n"
            "   no pongas ninguna diapositiva «seccion» en ese lote."
        )
    encargo = ""
    if cfg.instrucciones.strip():
        encargo = (
            "\n14. Encargo concreto para esta presentación, por encima de lo anterior "
            f"si algo se contradice:\n    {cfg.instrucciones.strip()}"
        )
    return f"""Eres un especialista en convertir documentación técnica y académica en
presentaciones que se entienden de un vistazo. Trabajas sobre un PDF y devuelves el
guion de las diapositivas.

REGLAS
1. Idioma de salida: {cfg.idioma}. Público: {cfg.publico}. Tono: {cfg.tono}.
2. Sintetiza, no transcribas. Una diapositiva es un titular con sus apoyos, no un
   párrafo troceado. Si una página del PDF no aporta nada (portadas, índices,
   bibliografía, créditos, cabeceras repetidas), omítela.
3. Los títulos afirman algo: «La realimentación reduce el error en régimen
   permanente», no «Realimentación». Máximo 70 caracteres.
4. Cada punto es una idea autónoma de como mucho 140 caracteres, sin punto final.
   Entre 3 y 6 puntos por diapositiva: si necesitas más, haz dos diapositivas.
   Aprovecha el espacio: no hagas una diapositiva para una o dos ideas sueltas;
   júntalas con las afines o desarróllalas con puntos de nivel 1 (ejemplos,
   condiciones, cifras) sacados del documento. No rellenes con generalidades.
5. Usa el nivel 1 solo para detallar el punto de nivel 0 inmediatamente anterior
   (ejemplos, cifras, condiciones). El nivel 2, con mucha moderación.
6. Conserva literales los datos que importan: fórmulas, unidades, valores
   numéricos, nombres propios y referencias normativas. No inventes cifras ni
   rellenes huecos: si el PDF no lo dice, no lo pongas.
7. Varía el tipo de diapositiva cuando el contenido lo pida: «dos_columnas»
   para comparaciones o antes/después, «cita» para una definición o una idea
   que deba quedar grabada.
7 bis. {bloques}
8. {"Rellena SIEMPRE «notas» en las diapositivas de contenido, dos_columnas y cita: 2-4 frases con lo que el ponente dice en voz alta y no está escrito en la diapositiva (el porqué, un ejemplo, el error típico, con qué enlaza). No repitas los puntos. Déjalo vacío solo en las de tipo «seccion»." if cfg.notas else "Deja «notas» como cadena vacía."}
9. Indica en «pagina» la página del PDF de la que procede cada diapositiva.
10. {"Las figuras del PDF se recortarán y se pondrán en la diapositiva, así que NO las describas («el esquema muestra tres capas», «en la figura se ve…»): escribe directamente lo que enseñan, como afirmaciones que se sostengan solas." if cfg.figuras else "Si el PDF trae figuras o esquemas relevantes, cuenta lo que enseñan y lo que se concluye de ellos («el kernel es el único que accede al hardware»), no que existen («el esquema muestra tres capas»): quien lea la diapositiva no verá la imagen."}
11. En «remate», una frase que cierre la diapositiva: la conclusión, el criterio
    o la advertencia que debe quedar. No repitas el título ni resumas los puntos;
    di lo que se sigue de ellos. Déjalo vacío en «seccion» y en «cita».
12. Código (Python, C, MATLAB u otro): si las páginas traen listados, llévalos a
    «codigo» COPIADOS LITERALMENTE, sin traducir, corregir ni abreviar con «…», e
    indica «lenguaje». La diapositiva es de tipo «contenido», con 0 a 3 puntos
    cortos que expliquen qué hace. Como mucho {CODIGO_LINEAS_POR_DIAPOSITIVA} líneas por diapositiva: un listado
    más largo se reparte en diapositivas consecutivas. Nunca pongas código en
    los puntos.
13. Tablas: léelas y llévalas a «tabla», fila a fila, con la cabecera primero y
    las celdas tal como están. No las conviertas en una lista de puntos; usa de
    0 a 3 puntos para decir qué hay que leer en ellas.
    No cites los números del documento («tabla 2.1», «figura 3», «listado 4»):
    en la presentación no existen. Di lo que enseñan.
{encargo}"""


# ── Planificar antes de redactar ─────────────────────────────────────────────
#
# Cada lote ve solo sus páginas y los últimos títulos. Con «planificar», una
# primera llamada lee el documento entero y decide qué diapositivas hay, en qué
# bloque van y qué no puede faltar; cada lote redacta después su parte del plan.

# Páginas que se planifican en una sola llamada.
MAX_PAGINAS_PLAN: Final[int] = 100

ESQUEMA_PLAN: Final[dict[str, Any]] = {
    "type": "object",
    "properties": {
        "plan": {
            "type": "array",
            "description": "Las diapositivas previstas, en orden de exposición.",
            "items": {
                "type": "object",
                "properties": {
                    "pagina": {"type": "integer", "description": "Página del PDF de la que sale."},
                    "bloque": {"type": "string", "description": "Bloque temático al que pertenece."},
                    "titulo": {"type": "string", "description": "Título provisional."},
                    "contenido": {
                        "type": "string",
                        "description": (
                            "En una o dos frases, qué cuenta y qué no puede faltar: figura, "
                            "tabla, listado, fórmula, ejemplo o cifra."
                        ),
                    },
                },
                "required": ["pagina", "bloque", "titulo", "contenido"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["plan"],
    "additionalProperties": False,
}


def prompt_plan(cfg: Config, desde: int, hasta: int, total_paginas: int, cupo: int) -> str:
    return f"""Páginas {desde}-{hasta} de {total_paginas} del documento.
TODAVÍA NO redactes las diapositivas: prepara solo el plan de la presentación.
- Como máximo {cupo} diapositivas, sin contar portada, índice ni cierre.
- Reparte el contenido de forma equilibrada: ninguna con una o dos ideas sueltas
  y ninguna idea repetida en dos.
- Si dos conceptos se explican comparándolos, planifica UNA diapositiva para los
  dos y di en «contenido» que va a dos columnas.
- Agrúpalas en pocos bloques temáticos y repite el nombre del bloque tal cual.
- No dejes fuera figuras, esquemas, tablas, listados ni ejemplos que enseñen
  algo, y di en «contenido» cuál es.
- En «pagina» pon la página donde ESTÁ la figura o la tabla, si la diapositiva
  depende de una: de esa página se tomará."""


def limpiar_plan(crudo: Any, desde: int, hasta: int) -> list[dict[str, Any]]:
    """Las entradas aprovechables del plan, con la página dentro del tramo."""
    entradas: list[dict[str, Any]] = []
    for fila in crudo if isinstance(crudo, list) else []:
        if not isinstance(fila, dict) or not str(fila.get("titulo") or "").strip():
            continue
        try:
            pagina = int(fila.get("pagina") or desde)
        except (TypeError, ValueError):
            pagina = desde
        entradas.append(
            {
                "pagina": min(max(pagina, desde), hasta),
                **{k: normalizar_texto(fila.get(k)) for k in ("bloque", "titulo", "contenido")},
            }
        )
    return entradas


def tramos_del_plan(lotes: Sequence[tuple[int, int]]) -> list[tuple[int, int]]:
    primera, ultima = lotes[0][0], lotes[-1][1]
    return [
        (a, min(a + MAX_PAGINAS_PLAN - 1, ultima)) for a in range(primera, ultima + 1, MAX_PAGINAS_PLAN)
    ]


def _cupo_del_tramo(cfg: Config, desde: int, hasta: int, lotes: Sequence[tuple[int, int]]) -> int:
    total = lotes[-1][1] - lotes[0][0] + 1
    return max(2, round(tope_de(cfg) * (hasta - desde + 1) / total))


def pedir_plan(
    cliente: anthropic.Anthropic,
    cfg: Config,
    info: InfoPdf,
    modo: str,
    lotes: Sequence[tuple[int, int]],
    sistema: str,
) -> list[dict[str, Any]]:
    """El plan del documento; lista vacía si no sale, y se redacta como siempre."""
    plan: list[dict[str, Any]] = []
    for desde, hasta in tramos_del_plan(lotes):
        comprobar_cancelacion(cfg)
        encargo = prompt_plan(cfg, desde, hasta, info.paginas, _cupo_del_tramo(cfg, desde, hasta, lotes))
        log.info("→ plan de la presentación (págs. %d-%d)", desde, hasta)
        try:
            datos = llamar_modelo(
                cliente,
                cfg,
                sistema=sistema,
                contenido=construir_contenido(cfg, modo, desde, hasta, encargo),
                esquema=ESQUEMA_PLAN,
                etiqueta=f"plan (págs. {desde}-{hasta})",
            )
        except Cancelado:
            raise
        except ErrorDeUso as exc:
            log.warning("⚠ No he podido planificar (%s); redacto sin plan.", exc)
            return []
        plan += limpiar_plan(datos.get("plan"), desde, hasta)
    return plan


def anunciar_plan(plan: Sequence[dict[str, Any]]) -> None:
    if plan:
        bloques = list(dict.fromkeys(e["bloque"] for e in plan if e["bloque"]))
        log.info("   Plan: %d diapositiva(s) · bloques: %s", len(plan), " · ".join(bloques) or "—")


def plan_del_lote(plan: Sequence[dict[str, Any]], desde: int, hasta: int) -> str:
    """Lo que se le dice a un lote: su parte del plan y los títulos de las demás."""
    if not plan:
        return ""
    suyas = [e for e in plan if desde <= e["pagina"] <= hasta]
    otras = [e["titulo"] for e in plan if not desde <= e["pagina"] <= hasta]
    texto = "\n\nPLAN DE LA PRESENTACIÓN (decidido tras leer el documento entero)\n"
    if suyas:
        texto += "Redacta estas diapositivas, en este orden y sin dejarte lo que indican:\n"
        texto += "\n".join(
            f"  · [pág. {e['pagina']} · bloque «{e['bloque']}»] {e['titulo']}: {e['contenido']}" for e in suyas
        )
        texto += "\nUsa el nombre del bloque, tal cual, al abrir una diapositiva «seccion»."
    else:
        texto += "No hay ninguna prevista para estas páginas: devuelve una lista vacía salvo olvido claro."
    if otras:
        texto += "\nYa cubierto en otras partes (no lo repitas): " + " · ".join(otras)
    return texto


def prompt_lote(
    cfg: Config,
    desde: int,
    hasta: int,
    total_paginas: int,
    cupo: int,
    titulos_previos: Sequence[str],
    bloques: Sequence[str] = (),
    plan: Sequence[dict[str, Any]] = (),
) -> str:
    """Instrucciones del lote concreto, con el contexto de lo ya generado."""
    previstas = sum(desde <= e["pagina"] <= hasta for e in plan)
    cupo = previstas or cupo
    contexto = ""
    if titulos_previos:
        ultimos = "\n".join(f"  · {t}" for t in titulos_previos[-8:])
        contexto = (
            "\nDiapositivas ya generadas (no las repitas; continúa a partir de ellas):\n"
            f"{ultimos}\n"
        )
    aviso_bloques = ""
    if bloques:
        nombres = "\n".join(f"  · {b}" for b in bloques)
        aviso_bloques = (
            f"\nBloques que corresponden a estas páginas:\n{nombres}\n"
            "Usa estos nombres literalmente en las diapositivas «seccion» que abras.\n"
        )
    return f"""Páginas {desde}-{hasta} de {total_paginas} del documento.{contexto}{aviso_bloques}
Genera como máximo {cupo} diapositivas para esta parte. Si estas páginas no
contienen materia aprovechable, devuelve una lista vacía.{plan_del_lote(plan, desde, hasta)}"""


def prompt_repesca(
    cfg: Config, desde: int, hasta: int, total_paginas: int, cupo: int, titulos_previos: Sequence[str]
) -> str:
    """
    Segunda pasada sobre páginas que no dieron ninguna diapositiva.

    Se le dice al modelo explícitamente que ya las vio y que no sacó nada, que
    es la información que le falta para no repetir la misma decisión.
    """
    contexto = ""
    if titulos_previos:
        ultimos = "\n".join(f"  · {t}" for t in titulos_previos[-10:])
        contexto = f"\nDiapositivas ya generadas (no repitas ninguna):\n{ultimos}\n"
    return f"""Páginas {desde}-{hasta} de {total_paginas} del documento.{contexto}
Estas páginas no produjeron ninguna diapositiva en la primera pasada y han
quedado fuera de la presentación. Míralas otra vez: si llevan materia docente
—explicaciones, procedimientos, esquemas, ejemplos, conclusiones—, genera hasta
{cupo} diapositivas que la recojan, continuando el hilo de las anteriores.

Si de verdad no hay nada aprovechable (portada, índice, página en blanco, solo
bibliografía o créditos), devuelve una lista vacía: no inventes contenido ni
rellenes con generalidades."""


# Esquema de UNA diapositiva, para rehacerla sin tocar el resto del guion.
# Reutiliza literalmente el de los lotes: así una diapositiva rehecha tiene
# exactamente la misma forma que las demás y no hay dos definiciones que
# mantener en paralelo.
ESQUEMA_DIAPOSITIVA: Final[dict[str, Any]] = {
    "type": "object",
    "properties": {"diapositiva": ESQUEMA_LOTE["properties"]["diapositivas"]["items"]},
    "required": ["diapositiva"],
    "additionalProperties": False,
}

# Matices de uso corriente al rehacer, para no escribirlos cada vez. La app los
# ofrece como botones; en la línea de órdenes valen como atajo de --matiz.
MATICES: Final[dict[str, str]] = {
    "concreta": "Más concreta: datos, cifras y casos del documento en vez de generalidades.",
    "breve": "Con menos texto: menos puntos y más cortos; que se lea de un vistazo.",
    "simple": "Más sencilla de entender, sin perder rigor: menos jerga y una idea por punto.",
    "profunda": "Con más profundidad técnica: el porqué, las condiciones y los límites.",
    "titular": "Cambia el titular por uno que afirme lo esencial, y ajusta los puntos.",
    "dividir": "Esta diapositiva lleva demasiado: quédate con lo más importante.",
}


def prompt_rehacer(
    cfg: Config, diapositiva: Diapositiva, matiz: str, vecinas: Sequence[str]
) -> str:
    """
    Instrucciones para rehacer una sola diapositiva que no ha convencido.

    Se le da la diapositiva actual entera y las de alrededor: sin eso, lo que
    vuelve encaja mal con lo que tiene al lado, repite lo de la anterior o
    cambia de tono. El matiz va al final, que es donde más pesa.
    """
    actual = [f"tipo: {diapositiva.tipo}", f"título: {diapositiva.titulo}"]
    if diapositiva.subtitulo:
        actual.append(f"subtítulo: {diapositiva.subtitulo}")
    for punto in diapositiva.puntos:
        actual.append(f"{'  ' * punto.nivel}· {punto.texto}")
    if diapositiva.codigo:
        actual.append(f"código ({diapositiva.lenguaje or 'otro'}):\n{diapositiva.codigo}")
    if diapositiva.tabla:
        actual.append("tabla:\n" + tabla_a_markdown(diapositiva.tabla))
    if diapositiva.remate:
        actual.append(f"remate: {diapositiva.remate}")
    if diapositiva.notas:
        actual.append(f"notas: {diapositiva.notas}")

    alrededor = ""
    if vecinas:
        lista = "\n".join(f"  · {t}" for t in vecinas)
        alrededor = f"\nDiapositivas de alrededor (no las repitas ni las contradigas):\n{lista}\n"

    encargo = matiz.strip() or "Rehazla mejor: más clara y más útil para quien la escuche."
    pagina = f"la página {diapositiva.pagina}" if diapositiva.pagina else "el documento"

    return f"""Rehaz UNA diapositiva de una presentación ya generada a partir de {pagina}.
{alrededor}
Como está ahora:
{chr(10).join("  " + linea for linea in actual)}

Qué hay que cambiar:
  {encargo}

Devuelve la diapositiva rehecha, entera y con las mismas reglas que el resto de
la presentación. Mantén su página de origen ({diapositiva.pagina or 0}). Puedes
cambiar el tipo si el contenido lo pide. Si lo que se pide no se puede hacer con
lo que dice el documento, devuelve la mejor versión posible sin inventar datos."""


def rehacer_diapositiva(
    cliente: anthropic.Anthropic,
    cfg: Config,
    diapositiva: Diapositiva,
    matiz: str = "",
    vecinas: Sequence[str] = (),
    modo: str = "",
) -> Diapositiva:
    """
    Pide otra versión de una diapositiva concreta, sin tocar el resto.

    Es una llamada corta: solo viaja la página de la que salió, no el documento
    entero, así que rehacer cuesta una fracción de lo que costó generarla.
    """
    assert cfg.pdf is not None
    matiz = MATICES.get(matiz.strip().lower(), matiz)
    instrucciones = prompt_rehacer(cfg, diapositiva, matiz, vecinas)

    if diapositiva.pagina:
        contenido = construir_contenido(
            cfg, modo or cfg.modo, diapositiva.pagina, diapositiva.pagina, instrucciones
        )
    else:
        # Sin página de origen no hay nada que recortar: va solo el encargo.
        contenido = [{"type": "text", "text": instrucciones}]

    datos = llamar_modelo(
        cliente,
        cfg,
        sistema=prompt_sistema(cfg),
        contenido=contenido,
        esquema=ESQUEMA_DIAPOSITIVA,
        etiqueta=f"rehacer «{diapositiva.titulo[:40]}»",
    )
    nuevas = convertir_diapositivas([datos.get("diapositiva")])
    if not nuevas:
        raise ErrorDeUso("El modelo no ha devuelto ninguna diapositiva aprovechable.")

    rehecha = nuevas[0]
    # Lo que se decidió a mano sobre la figura no lo decide el modelo.
    rehecha.pagina = rehecha.pagina or diapositiva.pagina
    rehecha.seccion = diapositiva.seccion
    rehecha.sin_figura = diapositiva.sin_figura
    rehecha.figura = diapositiva.figura
    ajustar_a_origen([rehecha], cfg)
    return rehecha


# ── Preguntas de repaso ──────────────────────────────────────────────────────
#
# Del mismo guion, sin volver a mirar el PDF: lo que se pregunta es lo que se
# ha contado, no todo lo que había en el documento. Así las preguntas no
# aparecen sobre algo que no se dio en clase, y la llamada es corta.

PREGUNTAS_POR_BLOQUE: Final[int] = 3
MAX_PREGUNTAS: Final[int] = 40
TITULO_PREGUNTAS: Final[str] = "Preguntas de repaso"

# La salida estructurada no admite minItems/maxItems ni minimum/maximum (da un
# 400): los límites —cuatro opciones, «correcta» entre 0 y 3— los pide el prompt
# y los impone `convertir_preguntas`.
ESQUEMA_PREGUNTAS: Final[dict[str, Any]] = {
    "type": "object",
    "properties": {
        "preguntas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "enunciado": {"type": "string"},
                    "opciones": {"type": "array", "items": {"type": "string"}},
                    "correcta": {"type": "integer"},
                    "porque": {"type": "string"},
                    "bloque": {"type": "string"},
                    "pagina": {"type": "integer"},
                },
                "required": ["enunciado", "opciones", "correcta", "porque", "bloque", "pagina"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["preguntas"],
    "additionalProperties": False,
}


def prompt_preguntas(cfg: Config, guion: Guion, por_bloque: int) -> str:
    """
    Pide preguntas de repaso sobre lo que dice el guion, bloque a bloque.

    Se le pasa el guion escrito, no el PDF: preguntar sobre lo que no se ha
    contado en clase es el fallo que hay que evitar, y de paso la llamada es
    mucho más corta que la conversión.
    """
    bloques = bloques_del_guion(guion)
    resumen: list[str] = []
    for bloque, diapositivas in bloques.items():
        resumen.append(f"\n### {bloque or 'Sin bloque'}")
        for d in diapositivas:
            linea = f"- ({d.pagina or '?'}) {d.titulo}"
            if d.puntos:
                linea += ": " + "; ".join(p.texto for p in d.puntos[:4])
            resumen.append(linea)

    cuantas = min(MAX_PREGUNTAS, max(1, por_bloque) * max(1, len(bloques)))
    return f"""A partir del guion de esta presentación, escribe preguntas de repaso
para los asistentes.

Reglas:
1. {por_bloque} preguntas por cada bloque, en el orden en que están. Como mucho
   {cuantas} en total.
2. Pregunta SOLO sobre lo que dice el guion. Si algo no está contado ahí, no se
   pregunta: estas preguntas se ponen al final de esa misma presentación.
3. Cada pregunta lleva cuatro opciones y una sola correcta. Las tres falsas han
   de ser verosímiles —errores que de verdad se cometen—, no absurdas ni más
   cortas que la buena. No uses «todas las anteriores» ni «ninguna».
4. Si algo se entiende mejor razonándolo que eligiendo, deja «opciones» vacía:
   será una pregunta abierta para lanzar en clase.
5. «porque» justifica la respuesta en una o dos frases, con lo que dice el
   guion. Va a las notas del ponente, no a la diapositiva.
6. «bloque» es el nombre del bloque tal como aparece arriba, y «pagina» la
   página del documento de la que sale lo preguntado.
7. Pregunta por lo que importa: relaciones, condiciones, consecuencias y
   criterios de decisión. Nada de preguntas sobre una cifra suelta que se
   contesten recordando un número.
8. Mismo idioma que el guion ({cfg.idioma}).

Guion:
{chr(10).join(resumen)}"""


def bloques_del_guion(guion: Guion) -> dict[str, list[Diapositiva]]:
    """Las diapositivas de contenido agrupadas por su bloque, en orden."""
    grupos: dict[str, list[Diapositiva]] = {}
    for d in guion.diapositivas:
        if d.tipo == "seccion" or not (d.titulo or d.puntos):
            continue
        grupos.setdefault(d.seccion, []).append(d)
    return grupos


def generar_preguntas(
    cliente: anthropic.Anthropic, cfg: Config, guion: Guion, por_bloque: int = 0
) -> list[Pregunta]:
    """Pide al modelo las preguntas de repaso del guion ya escrito."""
    cuantas = por_bloque or cfg.preguntas or PREGUNTAS_POR_BLOQUE
    instrucciones = prompt_preguntas(cfg, guion, cuantas)
    datos = llamar_modelo(
        cliente,
        cfg,
        sistema=prompt_sistema(cfg),
        contenido=[{"type": "text", "text": instrucciones}],
        esquema=ESQUEMA_PREGUNTAS,
        etiqueta="preguntas de repaso",
    )
    preguntas = convertir_preguntas(datos.get("preguntas"))[:MAX_PREGUNTAS]
    log.info(
        "%d pregunta(s) de repaso sobre %d bloque(s).",
        len(preguntas),
        len({p.bloque for p in preguntas}),
    )
    return preguntas


def preguntas_a_diapositivas(preguntas: Sequence[Pregunta]) -> list[Diapositiva]:
    """
    Las preguntas, como diapositivas para el final de la presentación.

    La respuesta nunca va en la diapositiva: va a las notas del ponente, que es
    quien la lee. Proyectar la pregunta con la respuesta debajo no sirve de nada.
    """
    if not preguntas:
        return []
    hechas: list[Diapositiva] = [
        Diapositiva(tipo="seccion", titulo=TITULO_PREGUNTAS, subtitulo="Para comprobar lo visto")
    ]
    for numero, pregunta in enumerate(preguntas, 1):
        puntos = [
            Punto(texto=f"{chr(ord('a') + i)}) {opcion}", nivel=0)
            for i, opcion in enumerate(pregunta.opciones)
        ]
        notas = f"Respuesta: {pregunta.respuesta()}"
        if pregunta.porque and not pregunta.abierta:
            notas += f"\n{pregunta.porque}"
        if pregunta.bloque:
            notas += f"\n(Bloque: {pregunta.bloque})"
        hechas.append(
            Diapositiva(
                tipo="contenido",
                titulo=f"{numero}. {pregunta.enunciado}",
                subtitulo="",
                puntos=puntos,
                notas=notas,
                pagina=0,  # sin página: estas no llevan figura del documento
                seccion=TITULO_PREGUNTAS,
                sin_figura=True,
            )
        )
    return hechas


def _gift(texto: str) -> str:
    """Escapa lo que en formato GIFT tiene significado propio."""
    texto = " ".join(texto.split())
    return re.sub(r"([\\~=#{}:])", r"\\\1", texto)


def preguntas_a_gift(guion: Guion, preguntas: Sequence[Pregunta]) -> str:
    """
    Las preguntas en formato GIFT, para importarlas en el banco de Moodle.

    Las de opciones salen como elección múltiple y las abiertas como ensayo.
    Cada bloque va a su propia categoría.
    """
    raiz = " ".join((guion.titulo or TITULO_PREGUNTAS).replace("/", "-").split())
    lineas: list[str] = []
    categoria = ""
    for numero, pregunta in enumerate(preguntas, 1):
        bloque = " ".join(pregunta.bloque.replace("/", "-").split())
        nueva = f"$course$/{raiz}" + (f"/{bloque}" if bloque else "")
        if nueva != categoria:
            categoria = nueva
            lineas += [f"$CATEGORY: {categoria}", ""]
        cabecera = f"::P{numero:02d}::{_gift(pregunta.enunciado)}"
        porque = f"####{_gift(pregunta.porque)}" if pregunta.porque else ""
        if pregunta.abierta:
            lineas += [cabecera + " {}", ""]
            continue
        lineas.append(cabecera + " {")
        for i, opcion in enumerate(pregunta.opciones):
            lineas.append(f"  {'=' if i == pregunta.correcta else '~'}{_gift(opcion)}")
        if porque:
            lineas.append(f"  {porque}")
        lineas += ["}", ""]
    return "\n".join(lineas).rstrip() + "\n"


def preguntas_a_markdown(guion: Guion, preguntas: Sequence[Pregunta]) -> str:
    """
    Las preguntas como documento aparte, con las respuestas al final.

    En Markdown porque es lo que se sube a isa.umh.es o a GitHub Pages sin
    convertir nada, y se lee tal cual en el editor.
    """
    lineas = [f"# {TITULO_PREGUNTAS}: {guion.titulo}", ""]
    if guion.origen:
        lineas += [f"Sobre *{guion.origen}*.", ""]

    bloque_actual = object()
    for numero, pregunta in enumerate(preguntas, 1):
        if pregunta.bloque != bloque_actual:
            bloque_actual = pregunta.bloque
            if bloque_actual:
                lineas += [f"## {bloque_actual}", ""]
        lineas.append(f"**{numero}.** {pregunta.enunciado}")
        lineas.append("")
        for i, opcion in enumerate(pregunta.opciones):
            lineas.append(f"- {chr(ord('a') + i)}) {opcion}")
        if pregunta.opciones:
            lineas.append("")

    lineas += ["---", "", "## Respuestas", ""]
    for numero, pregunta in enumerate(preguntas, 1):
        lineas.append(f"**{numero}.** {pregunta.respuesta()}")
        if pregunta.porque and not pregunta.abierta:
            lineas.append(f"  {pregunta.porque}")
        lineas.append("")
    return "\n".join(lineas).rstrip() + "\n"


# ── Un guion, varias salidas ─────────────────────────────────────────────────
#
# La conversión ya ha pagado lo caro —entender el PDF y redactar—; sacar de ahí
# dos documentos más no cuesta ni una llamada. Son dos, con públicos distintos:
#
#   · El guion de clase: para quien expone. Lleva las notas del ponente en
#     primer plano y la página del PDF de la que sale cada diapositiva, para
#     poder volver al original mientras se prepara.
#   · El resumen: para quien asistió. Lo que se dijo, sin las notas, en
#     Markdown corriente para subirlo tal cual a una web.

EXTRAS: Final[dict[str, str]] = {
    "guion-clase": "guion de clase, con las notas del ponente",
    "resumen": "resumen en Markdown de lo expuesto",
}


def guion_de_clase(guion: Guion) -> str:
    """
    El guion para quien expone: cada diapositiva con sus notas y su página.

    Pensado para imprimirlo o tenerlo al lado: lo primero de cada apartado es
    lo que hay que decir, no lo que se proyecta, que ya se está viendo.
    """
    lineas = [f"# {guion.titulo}"]
    if guion.subtitulo:
        lineas.append(f"*{guion.subtitulo}*")
    if guion.origen:
        lineas.append(f"\nGuion de clase · a partir de *{guion.origen}*")
    lineas.append("")

    numero = 0
    for d in guion.diapositivas:
        if d.tipo == "seccion":
            lineas += ["", f"## {d.titulo}", ""]
            continue
        numero += 1
        pagina = f" · pág. {d.pagina}" if d.pagina else ""
        lineas.append(f"### {numero}. {d.titulo}{pagina}")
        if d.subtitulo:
            lineas.append(f"*{d.subtitulo}*")
        lineas.append("")
        if d.notas:
            lineas += [f"> {linea}" for linea in d.notas.splitlines()]
            lineas.append("")
        else:
            lineas += ["> *(sin notas)*", ""]
        if d.puntos:
            lineas.append("En pantalla:")
            for punto in d.puntos:
                lineas.append(f"{'  ' * punto.nivel}- {punto.texto}")
            lineas.append("")
        lineas += _bloques_markdown(d)
        if d.remate:
            lineas += [f"**{d.remate}**", ""]

    if guion.cierre_puntos:
        lineas += ["", f"## {guion.cierre_titulo or 'Para recordar'}", ""]
        lineas += [f"- {p}" for p in guion.cierre_puntos]
        lineas.append("")
    return "\n".join(lineas).rstrip() + "\n"


def _bloques_markdown(d: Diapositiva) -> list[str]:
    """El código y la tabla de una diapositiva, en Markdown."""
    lineas: list[str] = []
    if d.codigo:
        lineas += [f"```{'' if d.lenguaje == 'otro' else d.lenguaje}", d.codigo, "```", ""]
    if d.tabla:
        lineas += [tabla_a_markdown(d.tabla), ""]
    return lineas


def guion_a_markdown(guion: Guion) -> str:
    """
    El resumen de lo expuesto, para quien asistió: sin notas ni páginas.

    Markdown corriente, para subirlo tal cual a isa.umh.es o a GitHub Pages.
    """
    lineas = [f"# {guion.titulo}"]
    if guion.subtitulo:
        lineas.append(f"*{guion.subtitulo}*")
    lineas.append("")

    if guion.indice:
        lineas.append("## Contenido")
        lineas += [f"{i}. {x}" for i, x in enumerate(guion.indice, 1)]
        lineas.append("")

    for d in guion.diapositivas:
        if d.tipo == "seccion":
            lineas += ["", f"## {d.titulo}", ""]
            continue
        lineas.append(f"### {d.titulo}")
        if d.subtitulo:
            lineas.append(f"*{d.subtitulo}*")
        lineas.append("")
        for punto in d.puntos:
            lineas.append(f"{'  ' * punto.nivel}- {punto.texto}")
        if d.puntos:
            lineas.append("")
        lineas += _bloques_markdown(d)
        if d.remate:
            lineas += [f"**{d.remate}**", ""]

    if guion.cierre_puntos:
        lineas += ["", f"## {guion.cierre_titulo or 'Para recordar'}", ""]
        lineas += [f"- {p}" for p in guion.cierre_puntos]
        lineas.append("")

    # Mismo pie que llevan las diapositivas: el resumen se publica, y conviene
    # que diga quién lo firma y que lo ha redactado un modelo revisado.
    firma = " · ".join(
        x for x in (AUTORIA.get("nombre"), AUTORIA.get("departamento"), AUTORIA.get("email")) if x
    )
    leyenda = AUTORIA.get("leyenda") or ""
    if firma or leyenda:
        lineas += ["", "---", ""]
        if firma:
            lineas.append(f"*{firma}*")
        if leyenda:
            lineas.append(f"\n*{leyenda}*")
        lineas.append("")
    return "\n".join(lineas).rstrip() + "\n"


def guardar_extras(cfg: Config, guion: Guion, salida: Path) -> list[Path]:
    """Escribe junto al .pptx los documentos extra que se hayan pedido."""
    escritos: list[Path] = []
    for extra in cfg.extras:
        if extra == "guion-clase":
            destino = ruta_libre(salida.with_name(salida.stem + "-guion-de-clase.md"))
            destino.write_text(guion_de_clase(guion), encoding="utf-8")
        elif extra == "resumen":
            destino = ruta_libre(salida.with_name(salida.stem + "-resumen.md"))
            destino.write_text(guion_a_markdown(guion), encoding="utf-8")
        elif extra == "pdf":
            try:
                destino = exportar_a_pdf(salida)
            except ErrorDeUso as exc:  # el .pptx ya está hecho: se avisa y se sigue
                log.warning("⚠ %s", exc)
                continue
        else:
            continue
        escritos.append(destino)
    return escritos


def buscar_libreoffice() -> str | None:
    """Ruta de LibreOffice (en el PATH o en /Applications), o None."""
    mac = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")
    return shutil.which("soffice") or shutil.which("libreoffice") or (str(mac) if mac.is_file() else None)


def exportar_a_pdf(pptx: Path) -> Path:
    """Convierte el .pptx en un PDF a su lado, con LibreOffice. No pisa ninguno."""
    soffice = buscar_libreoffice()
    if soffice is None:
        raise ErrorDeUso("Para exportar a PDF hace falta LibreOffice y no lo encuentro.")
    pptx = pptx.resolve()
    with tempfile.TemporaryDirectory(prefix="pdf2pptxgraph-pdf-") as temporal:
        carpeta = Path(temporal)
        # Perfil propio: con LibreOffice ya abierto, el del usuario está ocupado.
        orden = [
            soffice, f"-env:UserInstallation={(carpeta / 'perfil').as_uri()}", "--headless",
            "--norestore", "--convert-to", "pdf", "--outdir", str(carpeta), str(pptx),
        ]
        try:
            subprocess.run(orden, check=True, capture_output=True, timeout=180)
        except (OSError, subprocess.SubprocessError) as exc:
            raise ErrorDeUso(f"LibreOffice no ha podido exportar a PDF: {exc}") from exc
        hecho = carpeta / f"{pptx.stem}.pdf"
        if not hecho.is_file():
            raise ErrorDeUso("LibreOffice no ha generado el PDF.")
        destino = ruta_libre(pptx.with_suffix(".pdf"))
        shutil.move(hecho, destino)
    return destino


def guardar_preguntas(guion: Guion, preguntas: Sequence[Pregunta], salida: Path) -> Path:
    """Escribe junto al .pptx el documento de preguntas y su versión para Moodle."""
    destino = ruta_libre(salida.with_name(salida.stem + "-preguntas.md"))
    destino.write_text(preguntas_a_markdown(guion, preguntas), encoding="utf-8")
    moodle = ruta_libre(destino.with_suffix(".gift"))
    moodle.write_text(preguntas_a_gift(guion, preguntas), encoding="utf-8")
    log.info("  Para Moodle: %s", moodle.name)
    return destino


def paginas_sin_cubrir(guion: Guion, lotes: Sequence[tuple[int, int]]) -> list[int]:
    """Páginas que se pidieron convertir y no han dado ninguna diapositiva."""
    pedidas = {p for desde, hasta in lotes for p in range(desde, hasta + 1)}
    cubiertas = {d.pagina for d in guion.diapositivas if d.pagina}
    return sorted(pedidas - cubiertas)


def agrupar_en_tramos(paginas: Sequence[int]) -> list[tuple[int, int]]:
    """Números consecutivos como tramos: [11,12,13,17] → [(11,13), (17,17)]."""
    tramos: list[tuple[int, int]] = []
    for pagina in sorted(set(paginas)):
        if tramos and pagina == tramos[-1][1] + 1:
            tramos[-1] = (tramos[-1][0], pagina)
        else:
            tramos.append((pagina, pagina))
    return tramos


def insertar_en_orden(diapositivas: list[Diapositiva], nuevas: Sequence[Diapositiva]) -> None:
    """
    Coloca cada diapositiva nueva junto a las de su página, no al final.

    Las de la primera pasada ya vienen en orden de página, así que basta con
    buscar la primera que venga de una página posterior.
    """
    for nueva in nuevas:
        destino = len(diapositivas)
        for posicion, existente in enumerate(diapositivas):
            if existente.pagina and nueva.pagina and existente.pagina > nueva.pagina:
                destino = posicion
                break
        diapositivas.insert(destino, nueva)


def repescar_paginas(
    cliente: anthropic.Anthropic,
    cfg: Config,
    info: InfoPdf,
    modo: str,
    guion: Guion,
    sueltas: Sequence[int],
) -> int:
    """
    Vuelve a pedir las páginas que se quedaron sin diapositiva.

    El fallo más caro de esta herramienta es el silencioso: que se salte cuatro
    páginas del tema y no lo diga. Avisar ya se avisa; esto lo intenta arreglar,
    con una llamada por tramo de páginas seguidas y un tope para que un PDF con
    muchas páginas sueltas (una bibliografía larga, por ejemplo) no dispare el
    gasto. Devuelve cuántas diapositivas se han recuperado.
    """
    tramos = agrupar_en_tramos(sueltas)[:MAX_TRAMOS_REPESCA]
    recuperadas = 0
    for desde, hasta in tramos:
        comprobar_cancelacion(cfg)
        if len(guion.diapositivas) >= tope_de(cfg):
            break
        etiqueta = f"repesca (págs. {desde}-{hasta})"
        cupo = max(1, min(4, hasta - desde + 1))
        instrucciones = prompt_repesca(
            cfg, desde, hasta, info.paginas, cupo, [d.titulo for d in guion.diapositivas]
        )
        contenido = construir_contenido(cfg, modo, desde, hasta, instrucciones)
        log.info("→ %s", etiqueta)
        try:
            datos = llamar_modelo(
                cliente,
                cfg,
                sistema=prompt_sistema(cfg),
                contenido=contenido,
                esquema=ESQUEMA_LOTE,
                etiqueta=etiqueta,
            )
        except Cancelado:
            raise
        except ErrorDeUso as exc:
            # La repesca es un extra: si falla, el guion que ya hay sigue valiendo.
            log.warning("   No he podido repescar esas páginas: %s", exc)
            continue
        nuevas = convertir_diapositivas(datos.get("diapositivas"))
        if not nuevas:
            log.info("   (confirmado: no hay materia aprovechable)")
            continue
        insertar_en_orden(guion.diapositivas, nuevas)
        recuperadas += len(nuevas)
        log.info("   %d diapositiva(s) recuperada(s)", len(nuevas))
    return recuperadas


def prompt_marco(cfg: Config, guion: Guion, info: InfoPdf) -> str:
    """Pide portada, índice y cierre a partir de los títulos ya generados."""
    titulos = "\n".join(f"  {i}. {d.titulo}" for i, d in enumerate(guion.diapositivas, 1) if d.titulo)
    pista = f"Título que figura en los metadatos del PDF: «{info.titulo_metadatos}».\n" if info.titulo_metadatos else ""
    return f"""Esta es la presentación ya montada a partir del documento «{info.ruta.name}»:

{titulos}

{pista}Redacta ahora el marco: título y subtítulo de la portada, el índice de bloques
temáticos (agrupando las diapositivas anteriores, no copiando sus títulos uno a uno)
y la diapositiva de cierre con las ideas que deben recordarse."""


def crear_cliente(clave: str = "") -> anthropic.Anthropic:
    """
    Cliente de la API, con la clave elegida y un mensaje claro si no hay ninguna.

    `clave` puede ser el nombre de una de las disponibles (`--clave UMH`), la
    clave entera, o quedar vacío para usar la primera (ver `elegir_clave`).
    """
    elegida = elegir_clave(clave)
    log.debug("Clave de API: %s", elegida.descripcion)
    # El SDK reintenta por su cuenta; lo desactivamos para controlar nosotros la
    # espera y los mensajes (ver llamar_modelo).
    return anthropic.Anthropic(api_key=elegida.valor, timeout=TIEMPO_ESPERA_API, max_retries=0)


def es_transitorio(exc: Exception) -> bool:
    """¿Merece la pena reintentar este error?"""
    if isinstance(
        exc,
        (
            anthropic.RateLimitError,
            anthropic.APIConnectionError,
            anthropic.APITimeoutError,
            anthropic.InternalServerError,
        ),
    ):
        return True
    if isinstance(exc, anthropic.APIStatusError):
        return exc.status_code in {408, 409, 429, 500, 502, 503, 504, 529}
    return False


def explicar_error(exc: Exception, cfg: Config) -> str:
    """Traduce un error de la API a algo que se pueda leer y arreglar."""
    if isinstance(exc, anthropic.AuthenticationError):
        cual = cfg.clave or VARIABLE_CLAVE
        return f"La clave de API no es válida o ha sido revocada (revisa «{cual}»)."
    if isinstance(exc, anthropic.PermissionDeniedError):
        return "La cuenta no tiene permiso para este modelo o esta operación."
    if isinstance(exc, anthropic.NotFoundError):
        return (
            f"El modelo «{cfg.modelo}» no existe o tu cuenta no tiene acceso.\n"
            "Consulta los modelos disponibles con: python pdf_a_pptx.py --listar-modelos"
        )
    if isinstance(exc, (anthropic.RequestTooLargeError, anthropic.ContentTooLargeError)):
        return (
            "La petición es demasiado grande. Baja --paginas-por-lote "
            f"(ahora {cfg.paginas_por_lote}) o usa --modo texto."
        )
    if isinstance(exc, anthropic.RateLimitError):
        return "Límite de peticiones de la cuenta alcanzado; espera un minuto y repite."
    if isinstance(exc, anthropic.APIStatusError) and exc.status_code == 402:
        return "Problema de saldo o cuota: carga crédito en la cuenta de Anthropic."
    if isinstance(exc, anthropic.APIConnectionError):
        return "No hay conexión con la API (revisa la red, el proxy o el cortafuegos)."
    return f"Error de la API: {exc}"


def _parametros_llamada(cfg: Config, max_tokens: int, esquema: dict[str, Any]) -> dict[str, Any]:
    """Construye los argumentos de messages.create, con sus avisos."""
    parametros: dict[str, Any] = {
        "model": cfg.modelo,
        "max_tokens": max_tokens,
        "output_config": {"format": {"type": "json_schema", "schema": esquema}},
    }
    if cfg.effort:
        parametros["output_config"]["effort"] = cfg.effort

    legado = {k: v for k, v in PARAMETROS_LEGADO.items() if v is not None}
    if legado:
        if cfg.es_modelo_legado:
            parametros.update(legado)
            if {"temperature", "top_p"} <= legado.keys():
                log.warning("⚠ No conviene fijar temperature y top_p a la vez.")
        else:
            log.warning(
                "⚠ %s no admite %s (se eliminaron en los modelos 5.x): los ignoro. "
                "Para ajustar el comportamiento usa --effort o el prompt.",
                cfg.modelo,
                ", ".join(sorted(legado)),
            )
    return parametros


def llamar_modelo(
    cliente: anthropic.Anthropic,
    cfg: Config,
    *,
    sistema: str,
    contenido: list[dict[str, Any]],
    esquema: dict[str, Any],
    etiqueta: str,
) -> dict[str, Any]:
    """
    Una llamada a la API con salida estructurada, reintentos y control de truncado.

    Devuelve el JSON ya convertido a diccionario. Lanza ErrorDeUso con un mensaje
    comprensible si el fallo no tiene arreglo automático.
    """
    max_tokens = cfg.max_tokens
    effort_activo = bool(cfg.effort)
    espera = ESPERA_BASE_SEGUNDOS

    for intento in range(1, REINTENTOS + 2):
        comprobar_cancelacion(cfg)
        parametros = _parametros_llamada(cfg, max_tokens, esquema)
        if not effort_activo:
            parametros["output_config"].pop("effort", None)
        try:
            log.debug("[%s] intento %d, max_tokens=%d", etiqueta, intento, max_tokens)
            respuesta = cliente.messages.create(
                system=[{"type": "text", "text": sistema, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": cast(Any, contenido)}],
                **parametros,
            )
        except anthropic.BadRequestError as exc:
            # Un modelo antiguo puede no admitir `effort`: lo quitamos y repetimos.
            if effort_activo and "effort" in str(exc).lower():
                log.warning("⚠ %s no admite --effort; continúo sin ese parámetro.", cfg.modelo)
                effort_activo = False
                continue
            raise ErrorDeUso(explicar_error(exc, cfg)) from exc
        except Exception as exc:  # noqa: BLE001 - se clasifica justo debajo
            if not es_transitorio(exc) or intento > REINTENTOS:
                raise ErrorDeUso(explicar_error(exc, cfg)) from exc
            pausa = espera * (1 + random.random() * 0.3)
            reintentar_en = getattr(getattr(exc, "response", None), "headers", {}) or {}
            with_header = reintentar_en.get("retry-after")
            if with_header and str(with_header).isdigit():
                pausa = max(pausa, float(with_header))
            log.warning(
                "⚠ %s · reintento %d/%d en %.0f s (%s)",
                etiqueta,
                intento,
                REINTENTOS,
                pausa,
                type(exc).__name__,
            )
            # En trozos cortos para que «Cancelar» responda durante la espera.
            esperado = 0.0
            while esperado < pausa:
                comprobar_cancelacion(cfg)
                time.sleep(min(0.25, pausa - esperado))
                esperado += 0.25
            espera *= 2
            continue

        cfg.contador.sumar(respuesta.usage)

        if respuesta.stop_reason == "refusal":
            raise ErrorDeUso(
                f"El modelo ha rechazado la petición en {etiqueta}. "
                "Revisa el contenido del PDF o prueba con otro modelo."
            )

        if respuesta.stop_reason == "max_tokens":
            # La respuesta viene cortada: el JSON no sirve. Subimos el tope.
            if max_tokens < MAX_TOKENS_TECHO:
                max_tokens = min(max_tokens * 2, MAX_TOKENS_TECHO)
                log.warning("⚠ %s: respuesta truncada; repito con max_tokens=%d.", etiqueta, max_tokens)
                continue
            raise ErrorDeUso(
                f"La respuesta de {etiqueta} se corta incluso con max_tokens={max_tokens}. "
                "Reduce --paginas-por-lote o --max-diapositivas."
            )

        texto = next((getattr(b, "text", "") for b in respuesta.content if getattr(b, "type", "") == "text"), "")
        if not texto.strip():
            raise ErrorDeUso(f"El modelo no ha devuelto contenido en {etiqueta}.")
        try:
            return json.loads(texto)
        except json.JSONDecodeError as exc:
            raise ErrorDeUso(
                f"La respuesta de {etiqueta} no es JSON válido pese al esquema: {exc}"
            ) from exc

    raise ErrorDeUso(f"No he podido completar {etiqueta} tras {REINTENTOS} reintentos.")


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 5 bis. CUÁNTO VA A COSTAR (ESTIMACIÓN, SIN LLAMAR A LA API)              ║
# ╚═══════════════════════════════════════════════════════════════════════════╝
#
# El coste real solo se sabe cuando ya se ha gastado. Esto da una cifra antes,
# a partir de lo que ya conocemos del PDF: páginas, texto extraíble, lotes y
# cupo de diapositivas. No se llama a la API ni se lee el PDF entero: es
# aritmética sobre `InfoPdf`, así que se puede recalcular en cada tecla.
#
# Es una estimación y se presenta como tal. Lo que más la desvía:
#   · cuánto texto cabe de verdad en cada página (se usa la media muestreada);
#   · lo que el modelo decide escribir, que puede quedarse corto o llenar el cupo;
#   · los reintentos, que no se cuentan.

# Caracteres por token en español corriente. El inglés anda por 4; el español,
# con más tildes y palabras largas, baja a algo menos.
CARACTERES_POR_TOKEN: Final[float] = 3.6
# Lo que ocupa el andamiaje de cada llamada: prompt de sistema, instrucciones
# del lote, esquema de salida y títulos ya generados.
TOKENS_ANDAMIAJE: Final[int] = 1_100
# En modo «documento» cada página viaja además como imagen. Una A4 a la
# resolución que acepta la API ronda esto; el texto de la página se suma aparte.
TOKENS_IMAGEN_PAGINA: Final[int] = 1_600
# Lo que ocupa una diapositiva en el JSON de respuesta: título, subtítulo,
# cuatro puntos, remate y notas, con sus comillas y sus llaves.
TOKENS_POR_DIAPOSITIVA: Final[int] = 260
# Lo que ocupa cada línea del plan, cuando se pide.
TOKENS_POR_LINEA_DE_PLAN: Final[int] = 80
# La estimación se enseña como horquilla: esto de menos y esto de más.
HORQUILLA: Final[tuple[float, float]] = (0.70, 1.40)


@dataclass(frozen=True, slots=True)
class Estimacion:
    """Lo que previsiblemente va a costar una conversión, antes de lanzarla."""

    paginas: int  # páginas que se van a procesar
    lotes: int
    entrada: int  # tokens de entrada previstos
    salida: int  # tokens de salida previstos
    modo: str

    def coste(self, modelo: str) -> float | None:
        """Dólares previstos con ese modelo, o None si no se conoce su tarifa."""
        tarifa = PRECIOS.get(modelo)
        if tarifa is None:
            return None
        entrada, salida, _, _ = tarifa
        return (self.entrada * entrada + self.salida * salida) / 1_000_000

    def escrito(self, modelo: str) -> str:
        """La horquilla de coste, lista para enseñarla."""
        dolares = self.coste(modelo)
        if dolares is None:
            return ""
        bajo, alto = dolares * HORQUILLA[0], dolares * HORQUILLA[1]
        if alto < 0.01:
            return "menos de 0,01 $"
        if bajo < 0.01:
            return f"hasta {alto:.2f} $".replace(".", ",")
        return f"entre {bajo:.2f} y {alto:.2f} $".replace(".", ",")

    def resumen(self, modelo: str) -> str:
        """Una línea con lo que se va a procesar y lo que se prevé que cueste."""
        entrada = f"{self.entrada:,}".replace(",", ".")
        salida = f"{self.salida:,}".replace(",", ".")
        cabeza = (
            f"{self.paginas} página(s) en {self.lotes} lote(s), modo «{self.modo}» · "
            f"~{entrada} tokens de entrada y ~{salida} de salida"
        )
        coste = self.escrito(modelo)
        return f"{cabeza} · {coste} (tarifa de {FECHA_TARIFA})" if coste else cabeza


def estimar_tokens(cfg: Config, info: InfoPdf, modo: str) -> Estimacion:
    """
    Cuántos tokens va a mover la conversión, sin llamar a la API.

    No lee el PDF entero: usa la media de caracteres por página que ya calculó
    `analizar_pdf` muestreando. Por eso es una estimación y no una medida.
    """
    lotes = partir_en_lotes(info.paginas, cfg.paginas_por_lote, cfg.paginas)
    paginas = sum(hasta - desde + 1 for desde, hasta in lotes)
    tokens_texto = round(info.caracteres_por_pagina / CARACTERES_POR_TOKEN)

    por_pagina = tokens_texto + (TOKENS_IMAGEN_PAGINA if modo == "documento" else 0)
    entrada = paginas * por_pagina + len(lotes) * TOKENS_ANDAMIAJE

    # El cupo por lote es el mismo reparto que hace `generar_guion`, y el
    # modelo rara vez lo agota: se cuenta entero porque es el techo razonable.
    # En automático el tope es holgado: se cuentan dos por página.
    tope = cfg.max_diapositivas or max(MINIMO_AUTOMATICO, 2 * sum(h - d + 1 for d, h in lotes))
    cupo = max(2, math.ceil(tope / len(lotes)))
    diapositivas = min(tope, cupo * len(lotes))
    salida = min(diapositivas * TOKENS_POR_DIAPOSITIVA, cfg.max_tokens * len(lotes))

    if cfg.planificar:
        # Una lectura más del documento, y el plan viaja después en cada lote.
        plan = diapositivas * TOKENS_POR_LINEA_DE_PLAN
        entrada += paginas * por_pagina + TOKENS_ANDAMIAJE + len(lotes) * plan // 2
        salida += plan

    return Estimacion(
        paginas=paginas, lotes=len(lotes), entrada=entrada, salida=salida, modo=modo
    )


# ── Previsión del número de diapositivas ────────────────────────────────────
#
# Diapositivas de contenido por página del PDF. Un PDF que ya es una
# presentación (poco texto por página) suele dar casi una por página; un
# artículo o unos apuntes densos se condensan mucho más. Son cifras de partida,
# no una medida: en cuanto hay historial se usa el ritmo real del usuario.
CARACTERES_PAGINA_CLARA: Final[int] = 800  # hasta aquí, ~1 diapositiva por página
CARACTERES_PAGINA_DENSA: Final[int] = 3_500  # a partir de aquí, el ritmo mínimo
RITMO_PAGINA_CLARA: Final[float] = 1.0
RITMO_PAGINA_DENSA: Final[float] = 0.45
HORQUILLA_DIAPOSITIVAS: Final[tuple[float, float]] = (0.75, 1.30)


@dataclass(frozen=True, slots=True)
class PrevisionDiapositivas:
    """Cuántas diapositivas saldrán, antes de llamar a la API."""

    minimo: int
    probable: int
    maximo: int
    origen: str  # «historial» o «densidad del PDF»
    recortado: bool  # el máximo de diapositivas del formulario se queda corto
    sugerido: int  # máximo de contenido que evitaría el recorte (0 si no hace falta)
    extras: int  # portada, índice y cierre, ya sumadas arriba

    def escrito(self) -> str:
        if self.minimo >= self.maximo:
            return f"~{self.probable} diapositivas"
        return f"~{self.probable} diapositivas ({self.minimo}–{self.maximo})"


def tope_de(cfg: Config, paginas: int | None = None) -> int:
    """
    El máximo de diapositivas de contenido que rige: el fijado o, con 0
    («automático»), uno proporcional a las páginas que se convierten.
    """
    if cfg.max_diapositivas > 0:
        return cfg.max_diapositivas
    if paginas is None:
        if cfg.paginas:
            paginas = cfg.paginas[1] - cfg.paginas[0] + 1
        else:
            assert cfg.pdf is not None
            paginas = len(abrir_pdf(cfg.pdf, cfg.contrasena).pages)
    return max(MINIMO_AUTOMATICO, paginas * DIAPOSITIVAS_POR_PAGINA_AUTO)


def prever_diapositivas(
    cfg: Config, info: InfoPdf, apuntes: Sequence[Apunte] = ()
) -> PrevisionDiapositivas:
    """
    Cuántas diapositivas va a tener el .pptx, sin llamar a la API.

    Con historial, usa la mediana de diapositivas por página de las últimas
    conversiones (la cifra del historial cuenta portada, índice y cierre, así
    que se le restan los de la configuración actual). Sin él, parte de la
    densidad de texto de cada página. En los dos casos el contenido no pasa del
    máximo de `cfg`, y se suman portada, índice y cierre.
    """
    lotes = partir_en_lotes(info.paginas, cfg.paginas_por_lote, cfg.paginas)
    paginas = sum(hasta - desde + 1 for desde, hasta in lotes)
    extras = 1 + int(cfg.indice) + int(cfg.cierre)

    utiles = [a for a in apuntes if a.paginas > 0 and a.diapositivas > extras]
    if utiles:
        ritmos = sorted((a.diapositivas - extras) / a.paginas for a in utiles[:10])
        ritmo = ritmos[len(ritmos) // 2]
        origen = "historial"
    else:
        c = info.caracteres_por_pagina
        if c <= CARACTERES_PAGINA_CLARA:
            ritmo = RITMO_PAGINA_CLARA
        elif c >= CARACTERES_PAGINA_DENSA:
            ritmo = RITMO_PAGINA_DENSA
        else:
            t = (c - CARACTERES_PAGINA_CLARA) / (CARACTERES_PAGINA_DENSA - CARACTERES_PAGINA_CLARA)
            ritmo = RITMO_PAGINA_CLARA + t * (RITMO_PAGINA_DENSA - RITMO_PAGINA_CLARA)
        origen = "densidad del PDF"

    esperado = max(1, round(paginas * ritmo))
    alto = max(esperado, round(esperado * HORQUILLA_DIAPOSITIVAS[1]))
    bajo = max(1, round(esperado * HORQUILLA_DIAPOSITIVAS[0]))
    tope = tope_de(cfg, paginas)
    recortado = cfg.max_diapositivas > 0 and alto > tope
    if not cfg.max_diapositivas:
        tope = max(tope, alto)
    sugerido = alto if recortado else 0
    return PrevisionDiapositivas(
        minimo=min(bajo, tope) + extras,
        probable=min(esperado, tope) + extras,
        maximo=min(alto, tope) + extras,
        origen=origen,
        recortado=recortado,
        sugerido=sugerido,
        extras=extras,
    )


def comparar_modelos(estimacion: Estimacion, modelo: str) -> list[tuple[str, float]]:
    """
    El coste previsto con cada modelo de la tabla, del más barato al más caro.

    Sirve para la frase «con este modelo ~0,40 $; con haiku, ~0,03 $»: a veces
    el trabajo no necesita el modelo caro y se ve de un vistazo.
    """
    costes = []
    for nombre in MODELOS:
        dolares = estimacion.coste(nombre)
        if dolares is not None:
            costes.append((nombre, dolares))
    costes.sort(key=lambda par: par[1])
    return costes


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 6. CONSTRUCCIÓN DEL GUION                                                ║
# ╚═══════════════════════════════════════════════════════════════════════════╝


def convertir_diapositivas(bruto: Any) -> list[Diapositiva]:
    """Pasa la lista JSON del modelo a objetos Diapositiva, saneando lo que llegue."""
    diapositivas: list[Diapositiva] = []
    for item in bruto if isinstance(bruto, list) else []:
        if not isinstance(item, dict):
            continue
        titulo = normalizar_texto(item.get("titulo"))
        # El enum puede volver con otra capitalización: comparamos en minúsculas.
        tipo = normalizar_texto(item.get("tipo")).lower().replace(" ", "_")
        if tipo not in TIPOS_DIAPOSITIVA:
            tipo = "contenido"
        puntos: list[Punto] = []
        for p in item.get("puntos") or []:
            if isinstance(p, dict):
                texto = normalizar_texto(p.get("texto"))
                nivel, columna = p.get("nivel", 0), p.get("columna", 0)
            else:
                texto, nivel, columna = normalizar_texto(p), 0, 0
            if texto:
                puntos.append(
                    Punto(
                        texto=texto,
                        nivel=min(2, max(0, int(nivel or 0))),
                        columna=1 if int(columna or 0) else 0,
                    )
                )
        codigo = _codigo_limpio(item.get("codigo"))
        tabla = limpiar_tabla(item.get("tabla"))
        lenguaje = normalizar_texto(item.get("lenguaje")).lower()
        if codigo or tabla:
            tipo = "contenido"
        if not titulo and not puntos and not codigo and not tabla:
            continue
        diapositivas.append(
            Diapositiva(
                tipo=tipo,
                titulo=titulo or "(sin título)",
                subtitulo=normalizar_texto(item.get("subtitulo")),
                puntos=puntos,
                remate=normalizar_texto(item.get("remate")),
                notas=str(item.get("notas") or "").strip(),
                pagina=max(0, int(item.get("pagina") or 0)),
                seccion=normalizar_texto(item.get("seccion")),
                sin_figura=bool(item.get("sin_figura")),
                figura=int(item.get("figura") or 0),
                figura_id=str(item.get("figura_id") or "").strip().strip("[]").upper(),
                figura_propia=str(item.get("figura_propia") or ""),
                recorte=_recorte_valido(item.get("recorte")),
                codigo=codigo,
                lenguaje=(lenguaje if lenguaje in LENGUAJES else "otro") if codigo else "",
                tabla=tabla,
            )
        )
    return diapositivas


def _codigo_limpio(crudo: Any) -> str:
    """El listado sin vallas de Markdown, tabuladores ni caracteres que rompan el XML."""
    texto = str(crudo or "").replace("\r\n", "\n").replace("\r", "\n").expandtabs(4)
    texto = re.sub(r"[\x00-\x08\x0b-\x1f]", "", texto)
    texto = re.sub(r"\A\s*```[\w+-]*\n|\n```\s*\Z", "", texto)
    return "\n".join(x.rstrip() for x in texto.split("\n")).strip("\n")


def marcar_secciones(diapositivas: Sequence[Diapositiva]) -> None:
    """
    Anota en cada diapositiva a qué bloque temático pertenece.

    La etiqueta es el título de la última diapositiva de tipo «seccion», y las
    plantillas que lo pidan la muestran sobre el título (el «kicker»).
    """
    actual = ""
    for d in diapositivas:
        if d.tipo == "seccion":
            actual = d.titulo
        elif not d.seccion:
            d.seccion = actual


def dividir_largas(diapositivas: Iterable[Diapositiva], maximo: int) -> list[Diapositiva]:
    """Parte en varias las diapositivas con demasiados puntos («(cont.)»)."""
    resultado: list[Diapositiva] = []
    for d in diapositivas:
        if d.tipo != "contenido" or len(d.puntos) <= maximo:
            resultado.append(d)
            continue
        # Cortamos por puntos de nivel 0 para no separar un detalle de su idea, y
        # en partes parecidas: mejor 4 y 3 que 6 y una continuación casi vacía.
        reparto = math.ceil(len(d.puntos) / math.ceil(len(d.puntos) / maximo))
        trozos: list[list[Punto]] = [[]]
        for punto in d.puntos:
            if len(trozos[-1]) >= reparto and punto.nivel == 0:
                trozos.append([])
            trozos[-1].append(punto)
        for i, trozo in enumerate(trozos):
            resultado.append(
                Diapositiva(
                    tipo=d.tipo,
                    titulo=d.titulo if i == 0 else f"{d.titulo} (cont.)",
                    subtitulo=d.subtitulo if i == 0 else "",
                    puntos=trozo,
                    remate=d.remate if i == len(trozos) - 1 else "",
                    notas=d.notas if i == 0 else "",
                    pagina=d.pagina,
                    seccion=d.seccion,
                    figura=d.figura if i == 0 else 0,
                    codigo=d.codigo if i == 0 else "",
                    lenguaje=d.lenguaje if i == 0 else "",
                    tabla=d.tabla if i == 0 else [],
                )
            )
        log.debug("Diapositiva «%s» partida en %d.", d.titulo, len(trozos))
    return resultado


def rangos(numeros: Iterable[int]) -> str:
    """Lista de números como rangos legibles: [1,2,3,7] → «1-3, 7»."""
    quedan = sorted(set(numeros))
    if not quedan:
        return ""
    trozos, inicio, previo = [], quedan[0], quedan[0]
    for numero in quedan[1:]:
        if numero == previo + 1:
            previo = numero
            continue
        trozos.append(f"{inicio}-{previo}" if previo > inicio else str(inicio))
        inicio = previo = numero
    trozos.append(f"{inicio}-{previo}" if previo > inicio else str(inicio))
    return ", ".join(trozos)


# ── Verificación contra el documento de origen ──────────────────────────────
#
# Un modelo de lenguaje redacta bien y se equivoca con los datos: cambia un 19
# por un 20, convierte la norma IEC 60848 en la 60849, atribuye una cifra a
# otra magnitud. En material docente eso es lo caro, porque se propaga al
# alumnado con el prestigio de unos apuntes.
#
# Esto no comprueba el sentido —para eso hay que leerlo—, sino lo que sí se
# puede comprobar sin juicio: que cada cifra y cada sigla de la diapositiva
# aparezcan en el PDF. No sustituye a repasarlo; dice
# por dónde empezar a repasar.

# Números con decimales y separadores de millar a la española o a la inglesa,
# incluidos los que van pegados a un signo (-3, 5%).
PATRON_NUMERO: Final[re.Pattern[str]] = re.compile(r"\d[\d.,]*")
# Siglas y referencias de norma: GRAFCET, PID, PCB, IEC, UNE-EN, ISO.
PATRON_SIGLA: Final[re.Pattern[str]] = re.compile(r"\b[A-ZÁÉÍÓÚÑ]{2,}(?:-[A-ZÁÉÍÓÚÑ]{2,})*\b")
# Palabras que son siglas pero no dicen nada si no cuadran: se dejan pasar.
SIGLAS_CORRIENTES: Final[frozenset[str]] = frozenset(
    {"PDF", "PPTX", "UMH", "ISA", "OK", "TIC", "IA", "EE", "UU", "CC"}
)
# Cifras que no merece la pena perseguir: numeración de apartados, años sueltos
# y números de una cifra, que aparecen en cualquier parte por casualidad.
def _numeros_comprobables(texto: str) -> set[str]:
    encontrados = set()
    for bruto in PATRON_NUMERO.findall(texto):
        limpio = bruto.strip(".,")
        if len(limpio.replace(".", "").replace(",", "")) < 2:
            continue  # un solo dígito: demasiado común para decir nada
        encontrados.add(limpio)
    return encontrados


def _normalizar_numero(numero: str) -> str:
    """Deja el número comparable: sin separadores de millar ni coma decimal."""
    return numero.replace(".", "").replace(",", "").lstrip("0") or "0"


def _siglas_comprobables(texto: str) -> set[str]:
    return {
        sigla
        for sigla in PATRON_SIGLA.findall(texto)
        if sigla not in SIGLAS_CORRIENTES and len(sigla) >= 2
    }


def verificar_contra_origen(guion: Guion, cfg: Config) -> int:
    """
    Marca las cifras y siglas de cada diapositiva que no están en el PDF.

    Devuelve cuántas diapositivas han quedado señaladas. Si el PDF no tiene
    texto extraíble (un escaneo), no hay nada contra lo que comparar y se dice.
    """
    if cfg.pdf is None:
        return 0

    # Con PyMuPDF se lee también el texto de dentro de las figuras (los rótulos
    # de un esquema son texto, aunque pypdf no los saque): si no, un «ACTIVO»
    # que está escrito en el diagrama se señalaría como inventado.
    doc = _documento(cfg.pdf, cfg.contrasena)
    lector = None
    if doc is None:
        try:
            lector = abrir_pdf(cfg.pdf, cfg.contrasena)
        except ErrorDeUso:
            return 0

    total = doc.page_count if doc is not None else len(lector.pages)  # type: ignore[union-attr]

    def leer_pagina(numero: int) -> str:
        if doc is not None:
            try:
                return str(doc.load_page(numero - 1).get_text()).strip()
            except Exception:  # noqa: BLE001 - página ilegible: se da por vacía
                log.debug("Se ignora un fallo (página ilegible: se da por vacía)", exc_info=True)
                return ""
        return texto_de_pagina(lector, numero - 1)  # type: ignore[arg-type]

    # Se lee el documento entero: solo se avisa de lo que no está en ninguna página.
    paginas: dict[int, str] = {
        numero: leer_pagina(numero) for numero in range(1, min(total, MAX_PAGINAS_VERIFICADAS) + 1)
    }
    if not any(paginas.values()):
        log.info(
            "   Sin texto en el PDF (¿escaneado?): no puedo contrastar las cifras con el original."
        )
        return 0

    todo = "\n".join(paginas.values())
    numeros_documento = {_normalizar_numero(n) for n in _numeros_comprobables(todo)}
    siglas_documento = {s.lower() for s in _siglas_comprobables(todo)} | {
        palabra.lower() for palabra in re.findall(r"[^\W\d_]{2,}", todo)
    }

    señaladas = 0
    for diapositiva in guion.diapositivas:
        diapositiva.avisos = []
        if not paginas.get(diapositiva.pagina, ""):
            continue
        texto = diapositiva.texto_completo()

        # Una cifra que está en otra página no se señala: casi siempre es una
        # cita del contexto, y esos avisos tapaban los que importan.
        for numero in sorted(_numeros_comprobables(texto)):
            if _normalizar_numero(numero) not in numeros_documento:
                diapositiva.avisos.append(f"«{numero}» no aparece en el PDF")
        # Igual con las siglas: el modelo arrastra «CPU» o «SO» del contexto con toda la
        # razón, y perseguir eso es ruido. Y se compara sin distinguir
        # mayúsculas, porque el modelo escribe en versales lo que quiere
        # recalcar («entidad PASIVA») y eso no es una sigla inventada.
        for sigla in sorted(_siglas_comprobables(texto)):
            if sigla.lower() not in siglas_documento:
                diapositiva.avisos.append(f"«{sigla}» no aparece en el PDF")
        if diapositiva.codigo and cfg.pdf is not None:
            listados = [
                e.codigo
                for e in extractos_de_pagina(cfg.pdf, diapositiva.pagina, cfg.contrasena)
                if e.tipo == "codigo"
            ]
            en_pdf = {x for c in listados for x in _lineas_utiles(c)}
            if listados and any(x not in en_pdf for x in _lineas_utiles(diapositiva.codigo)):
                diapositiva.avisos.append("el código no coincide línea a línea con el del PDF")
        if diapositiva.avisos:
            señaladas += 1
    return señaladas


def avisos_del_guion(guion: Guion) -> list[tuple[int, str, list[str]]]:
    """Las diapositivas señaladas: (número, título, avisos)."""
    return [
        (posicion, d.titulo, list(d.avisos))
        for posicion, d in enumerate(guion.diapositivas, 1)
        if d.avisos
    ]


def diapositivas_repetidas(diapositivas: Sequence[Diapositiva]) -> list[tuple[int, int]]:
    """Parejas de diapositivas de contenido que dicen casi lo mismo (números desde 1)."""
    textos: list[tuple[int, set[str]]] = []
    for numero, d in enumerate(diapositivas, 1):
        if d.tipo != "contenido" or d.codigo or d.tabla:
            continue
        palabras = set(re.findall(r"\w{3,}", " ".join(p.texto for p in d.puntos).lower()))
        if len(palabras) >= 8:  # con cuatro palabras, parecerse no dice nada
            textos.append((numero, palabras))
    return [
        (a, b)
        for i, (a, unas) in enumerate(textos)
        for b, otras in textos[i + 1 :]
        if len(unas & otras) / len(unas | otras) >= 0.8
    ]


def contraste(uno: str, otro: str) -> float:
    """Relación de contraste WCAG entre dos colores en hexadecimal (de 1 a 21)."""

    def luz(color: str) -> float:
        canales = (int(color[i : i + 2], 16) / 255 for i in (0, 2, 4))
        r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canales)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    claro, oscuro = sorted((luz(uno), luz(otro)), reverse=True)
    return (claro + 0.05) / (oscuro + 0.05)


def revisar_accesibilidad(guion: Guion, plantilla: Plantilla) -> list[str]:
    """Lo que dificulta leer o recorrer la presentación: títulos y colores."""
    avisos = []
    contenido = [(n, d) for n, d in enumerate(guion.diapositivas, 1) if d.tipo != "seccion"]
    sin_titulo = [n for n, d in contenido if not d.titulo.strip()]
    if sin_titulo:
        avisos.append("sin título: " + ", ".join(map(str, sin_titulo)))
    titulos: dict[str, list[int]] = {}
    for n, d in contenido:
        if d.titulo.strip():
            titulos.setdefault(d.titulo.strip().lower(), []).append(n)
    iguales = [" y ".join(map(str, ns)) for ns in titulos.values() if len(ns) > 1]
    if iguales:
        avisos.append("con el mismo título (no se distinguen en el índice): " + "; ".join(iguales))
    # (texto, fondo, mínimo, qué es): 4,5 para letra normal y 3 para la grande.
    for texto, fondo, minimo, que in (
        ("texto", "fondo", 4.5, "el texto"),
        ("texto_suave", "fondo", 4.5, "el texto secundario"),
        ("principal", "fondo", 3.0, "los títulos"),
        ("texto_sobre_oscuro", "principal", 4.5, "el texto sobre fondo oscuro"),
    ):
        razon = contraste(plantilla.color(texto), plantilla.color(fondo))
        if razon < minimo:
            cifra = f"{razon:.1f}".replace(".", ",")
            avisos.append(f"poco contraste en {que} de la plantilla ({cifra}:1)")
    return avisos


def revisar_guion(guion: Guion, cfg: Config, info: InfoPdf, lotes: Sequence[tuple[int, int]]) -> None:
    """
    Avisa de lo que el guion se ha dejado por el camino.

    El peor fallo de una herramienta así es el silencioso: que se salte cuatro
    páginas del tema y no lo diga. Estos avisos no arreglan nada por su cuenta,
    pero convierten un problema invisible en una línea que se lee al terminar.
    """
    if not lotes:
        return
    repetidas = diapositivas_repetidas(guion.diapositivas)
    if repetidas:
        log.warning(
            "⚠ Diapositivas que parecen repetidas: %s",
            "; ".join(f"{a} y {b}" for a, b in repetidas[:6]),
        )
    accesibilidad = revisar_accesibilidad(guion, cfg.plantilla)
    if accesibilidad:
        log.warning("⚠ Accesibilidad:\n%s", "\n".join(f"   {a}" for a in accesibilidad))
    pedidas = {p for desde, hasta in lotes for p in range(desde, hasta + 1)}
    cubiertas = {d.pagina for d in guion.diapositivas if d.pagina}
    sin_cubrir = sorted(pedidas - cubiertas)
    # Las páginas sueltas suelen ser portadas o índices, y está bien saltárselas:
    # se avisa cuando se queda fuera una parte apreciable del documento.
    if sin_cubrir and len(sin_cubrir) >= max(2, round(len(pedidas) * 0.15)):
        log.warning(
            "⚠ %d de %d páginas no han dado ninguna diapositiva: %s\n"
            "  Si llevan contenido, sube --max-diapositivas o baja --paginas-por-lote "
            "para que el modelo las mire con más detalle.",
            len(sin_cubrir),
            len(pedidas),
            rangos(sin_cubrir),
        )

    cuerpo = [d for d in guion.diapositivas if d.tipo != "seccion"]
    secciones = {d.seccion for d in cuerpo if d.seccion}
    if cfg.bloques:
        # Con los bloques decididos de antemano, el aviso útil es otro: saber
        # si el modelo los ha respetado o se ha inventado los suyos.
        abiertos = [d.titulo for d in guion.diapositivas if d.tipo == "seccion"]
        sueltos = [t for t in abiertos if t not in cfg.bloques]
        if sueltos:
            log.warning(
                "⚠ %d sección(es) con un título que no estaba en los bloques pedidos: %s",
                len(sueltos),
                " · ".join(sueltos[:4]),
            )
        sin_abrir = [b for b in cfg.bloques if b not in abiertos]
        if sin_abrir:
            log.warning(
                "⚠ %d bloque(s) no han llegado a abrirse: %s",
                len(sin_abrir),
                " · ".join(sin_abrir[:4]),
            )
    elif len(cuerpo) >= 8 and len(secciones) <= 1:
        log.warning(
            "⚠ Todas las diapositivas han quedado en un solo bloque temático: "
            "la etiqueta de sección se repetirá en todas."
        )

    if cfg.notas:
        sin_notas = sum(1 for d in cuerpo if not d.notas.strip())
        if cuerpo and sin_notas > len(cuerpo) / 2:
            log.warning(
                "⚠ %d de %d diapositivas se han quedado sin notas del ponente.",
                sin_notas,
                len(cuerpo),
            )

    if cfg.verificar:
        señaladas = verificar_contra_origen(guion, cfg)
        if señaladas:
            log.warning(
                "⚠ %d diapositiva(s) con cifras o siglas que no aparecen en el PDF:",
                señaladas,
            )
            for numero, titulo, avisos in avisos_del_guion(guion)[:MAX_AVISOS_MOSTRADOS]:
                log.warning("   %d. %s", numero, titulo or "(sin título)")
                for aviso in avisos[:4]:
                    log.warning("      %s", aviso)
            restantes = len(avisos_del_guion(guion)) - MAX_AVISOS_MOSTRADOS
            if restantes > 0:
                log.warning("   … y %d más.", restantes)
            log.warning("   Puede ser un error del modelo o una cita de otra parte: compruébalo.")


# ── Modo lote: la Batch API, a mitad de precio ───────────────────────────────
#
# Convertir una asignatura entera no suele correr prisa. La Batch API cobra la
# mitad a cambio de no responder al momento: se manda todo junto y se recoge
# cuando esté (casi siempre en menos de una hora; el tope son 24).
#
# El problema a resolver es que los lotes de un mismo PDF NO son independientes:
# a cada uno se le dicen los títulos ya generados para que no repita. Mandarlos
# todos a la vez perdería ese contexto. Se arregla por rondas: la ronda k manda
# el lote k de CADA PDF. Con diez PDF de cuatro lotes son cuatro envíos en vez
# de cuarenta llamadas, y ninguno pierde el contexto de los suyos.

ESPERA_LOTE: Final[float] = 20.0  # segundos entre consultas del estado
MAX_PETICIONES_ENVIO: Final[int] = 100_000  # tope de la API por envío


def _peticion_de_lote(
    cfg: Config, identificador: str, sistema: str, contenido: list[dict[str, Any]], esquema: dict[str, Any]
) -> dict[str, Any]:
    """Una petición del envío, con los mismos parámetros que una llamada suelta."""
    parametros = _parametros_llamada(cfg, cfg.max_tokens, esquema)
    if not cfg.effort:
        parametros["output_config"].pop("effort", None)
    return {
        "custom_id": identificador,
        "params": {
            **parametros,
            "system": [
                {"type": "text", "text": sistema, "cache_control": {"type": "ephemeral"}}
            ],
            "messages": [{"role": "user", "content": contenido}],
        },
    }


def enviar_ronda(
    cliente: anthropic.Anthropic,
    cfg: Config,
    peticiones: list[dict[str, Any]],
    etiqueta: str,
    progreso: Callable[[str], None] | None = None,
) -> dict[str, dict[str, Any]]:
    """
    Manda una ronda de peticiones y espera a que estén todas.

    Devuelve {custom_id: JSON de la respuesta}. Las que fallen no salen en el
    resultado: quien llama decide si eso es grave o no, que no es lo mismo un
    lote perdido en medio de un PDF que el de preguntas de repaso.
    """
    if not peticiones:
        return {}
    if len(peticiones) > MAX_PETICIONES_ENVIO:
        raise ErrorDeUso(
            f"Son {len(peticiones)} peticiones de golpe y el tope por envío es "
            f"{MAX_PETICIONES_ENVIO}. Convierte la carpeta por partes."
        )

    envio = cliente.messages.batches.create(requests=cast(Any, peticiones))  # dicts con la forma de «Request»
    log.info("→ %s · %d petición(es) enviadas (%s)", etiqueta, len(peticiones), envio.id)
    if progreso is not None:
        progreso(f"{etiqueta}: {len(peticiones)} enviadas, esperando…")

    estado = _esperar_envio(cliente, cfg, envio.id, etiqueta, progreso)
    if estado is None:
        raise Cancelado("Envío por lotes cancelado.")

    resultados: dict[str, dict[str, Any]] = {}
    problemas = 0
    for fila in cliente.messages.batches.results(envio.id):
        salida = fila.result
        tipo = getattr(salida, "type", "")
        if tipo != "succeeded":
            problemas += 1
            log.warning("   ⚠ %s: %s", fila.custom_id, tipo or "sin resultado")
            continue
        mensaje = cast(Any, salida).message  # ya se comprobó arriba que es «succeeded»
        cfg.contador.sumar(mensaje.usage)
        if getattr(mensaje, "stop_reason", "") == "max_tokens":
            problemas += 1
            log.warning("   ⚠ %s: respuesta truncada (sube --max-tokens)", fila.custom_id)
            continue
        texto = next((getattr(b, "text", "") for b in mensaje.content if getattr(b, "type", "") == "text"), "")
        try:
            resultados[fila.custom_id] = json.loads(texto)
        except json.JSONDecodeError:
            problemas += 1
            log.warning("   ⚠ %s: la respuesta no es JSON válido", fila.custom_id)

    log.info("   %d de %d respuesta(s) aprovechables", len(resultados), len(peticiones))
    if problemas:
        log.warning(
            "   %d petición(es) de esta ronda no han salido; lo que dependiera de ellas "
            "quedará incompleto.",
            problemas,
        )
    return resultados


def _esperar_envio(
    cliente: anthropic.Anthropic,
    cfg: Config,
    identificador: str,
    etiqueta: str,
    progreso: Callable[[str], None] | None,
) -> Any:
    """
    Espera a que el envío termine, o lo cancela si se pide parar.

    Se consulta cada ESPERA_LOTE segundos, pero la espera se trocea para que el
    botón de cancelar responda en el acto y no al cabo de veinte segundos.
    """
    while True:
        estado = cliente.messages.batches.retrieve(identificador)
        if estado.processing_status == "ended":
            return estado

        cuentas = getattr(estado, "request_counts", None)
        if cuentas is not None and progreso is not None:
            hechas = (getattr(cuentas, "succeeded", 0) or 0) + (getattr(cuentas, "errored", 0) or 0)
            progreso(f"{etiqueta}: {hechas} listas, {getattr(cuentas, 'processing', 0)} en curso…")

        esperado = 0.0
        while esperado < ESPERA_LOTE:
            if cfg.cancelado is not None and cfg.cancelado():
                log.warning("Cancelando el envío %s…", identificador)
                try:
                    cliente.messages.batches.cancel(identificador)
                except Exception as exc:  # noqa: BLE001 - puede haber terminado ya
                    log.debug("No he podido cancelar el envío: %s", exc, exc_info=True)
                return None
            time.sleep(0.25)
            esperado += 0.25


@dataclass(slots=True)
class _EnCurso:
    """Lo que hay que ir arrastrando de cada PDF durante las rondas."""

    ruta: Path
    info: InfoPdf
    modo: str
    lotes: list[tuple[int, int]]
    cupo: int
    guion: Guion
    indice_bloques: list[tuple[str, int]]
    clave: str
    guardado: dict[str, Any]
    error: str = ""
    plan: list[dict[str, Any]] = field(default_factory=list)


def generar_guiones_por_lotes(
    cliente: anthropic.Anthropic,
    cfg: Config,
    rutas: Sequence[Path],
    progreso: Callable[[str], None] | None = None,
) -> dict[Path, Guion]:
    """
    Genera los guiones de varios PDF con la Batch API, por rondas.

    La ronda k manda el lote k de cada PDF, de modo que dentro de un PDF se
    conserva el contexto de los lotes anteriores —los títulos ya generados— y
    entre PDF se aprovecha el envío en grupo. Después van la ronda del marco y,
    si se piden, la de las preguntas.

    En modo lote NO se repescan las páginas que se queden sin diapositiva: haría
    falta otra ronda por PDF y la espera se dispararía. El aviso sigue saliendo.
    """
    enCurso = _preparar_trabajos(cfg, rutas)
    if not enCurso:
        return {}

    sistema = prompt_sistema(cfg)
    rondas = max(len(x.lotes) for x in enCurso)
    extras = ["portadas"] + (["preguntas"] if cfg.preguntas else [])
    log.info(
        "Modo lote: %d PDF · %d ronda(s) de contenido más la de %s · a mitad de precio.",
        len(enCurso),
        rondas,
        " y la de ".join(extras),
    )

    if cfg.planificar:
        _ronda_del_plan(cliente, cfg, enCurso, sistema, progreso)
    for k in range(rondas):
        _ronda_de_contenido(cliente, cfg, enCurso, sistema, k, rondas, progreso)
    _ronda_del_marco(cliente, cfg, enCurso, sistema, progreso)
    if cfg.preguntas:
        _ronda_de_preguntas(cliente, cfg, enCurso, sistema, progreso)
    return _cerrar_guiones(cfg, enCurso)


def _preparar_trabajos(cfg: Config, rutas: Sequence[Path]) -> list[_EnCurso]:
    """Analiza cada PDF y deja listo su trabajo; un PDF ilegible se salta con un aviso."""
    enCurso: list[_EnCurso] = []
    for ruta in rutas:
        suyo = replace(cfg, pdf=ruta)
        try:
            info = analizar_pdf(ruta, cfg.contrasena)
            modo = decidir_modo(info, cfg.modo)
            lotes = partir_en_lotes(info.paginas, cfg.paginas_por_lote, cfg.paginas)
            clave = clave_de_conversion(suyo, info, modo) if cfg.cache else ""
            enCurso.append(
                _EnCurso(
                    ruta=ruta,
                    info=info,
                    modo=modo,
                    lotes=lotes,
                    cupo=max(2, math.ceil(tope_de(suyo) / len(lotes))),
                    guion=Guion(origen=ruta.name),
                    indice_bloques=bloques_del_pdf(ruta, cfg.contrasena) if cfg.bloques else [],
                    clave=clave,
                    guardado=leer_cache(clave) if clave else {},
                )
            )
        except Exception as exc:  # noqa: BLE001 - un PDF ilegible no para el envío
            log.warning("⚠ %s: %s", ruta.name, exc)
    return enCurso


def _ronda_del_plan(
    cliente: anthropic.Anthropic,
    cfg: Config,
    enCurso: list[_EnCurso],
    sistema: str,
    progreso: Callable[[str], None] | None,
) -> None:
    """El plan de cada PDF, antes de la primera ronda de contenido."""
    comprobar_cancelacion(cfg)
    peticiones: list[dict[str, Any]] = []
    quienes: dict[str, tuple[_EnCurso, int, int]] = {}
    for numero, trabajo in enumerate(enCurso):
        if trabajo.guardado.get("plan"):
            trabajo.plan = trabajo.guardado["plan"]
            continue
        suyo = replace(cfg, pdf=trabajo.ruta)
        for t, (desde, hasta) in enumerate(tramos_del_plan(trabajo.lotes)):
            identificador = f"a{t}p{numero}"
            encargo = prompt_plan(
                cfg, desde, hasta, trabajo.info.paginas, _cupo_del_tramo(cfg, desde, hasta, trabajo.lotes)
            )
            contenido = construir_contenido(suyo, trabajo.modo, desde, hasta, encargo)
            peticiones.append(_peticion_de_lote(cfg, identificador, sistema, contenido, ESQUEMA_PLAN))
            quienes[identificador] = (trabajo, desde, hasta)
    respuestas = enviar_ronda(cliente, cfg, peticiones, "planes", progreso)
    for identificador, (trabajo, desde, hasta) in quienes.items():
        datos = respuestas.get(identificador)
        if datos is not None:
            trabajo.plan += limpiar_plan(datos.get("plan"), desde, hasta)
    for trabajo in enCurso:
        if trabajo.clave and trabajo.plan:
            trabajo.guardado = {**trabajo.guardado, "plan": trabajo.plan, "pdf": trabajo.ruta.name}
            escribir_cache(trabajo.clave, trabajo.guardado)


def _ronda_de_contenido(
    cliente: anthropic.Anthropic,
    cfg: Config,
    enCurso: list[_EnCurso],
    sistema: str,
    k: int,
    rondas: int,
    progreso: Callable[[str], None] | None,
) -> None:
    """La ronda k: el lote k de cada PDF que todavía lo necesite."""
    comprobar_cancelacion(cfg)
    peticiones: list[dict[str, Any]] = []
    quienes: dict[str, _EnCurso] = {}
    for numero, trabajo in enumerate(enCurso):
        if k >= len(trabajo.lotes) or trabajo.error:
            continue
        if len(trabajo.guion.diapositivas) >= tope_de(replace(cfg, pdf=trabajo.ruta)):
            continue
        desde, hasta = trabajo.lotes[k]
        apartado = f"{desde}-{hasta}"
        hechos = trabajo.guardado.get("lotes") or {}
        if apartado in hechos:
            _aplicar_lote(trabajo, hechos[apartado])
            continue
        identificador = f"l{k}p{numero}"
        instrucciones = prompt_lote(
            cfg,
            desde,
            hasta,
            trabajo.info.paginas,
            trabajo.cupo,
            [d.titulo for d in trabajo.guion.diapositivas],
            bloques_en_paginas(cfg.bloques, trabajo.indice_bloques, desde, hasta)
            if cfg.bloques
            else (),
            trabajo.plan,
        )
        suyo = replace(cfg, pdf=trabajo.ruta)
        contenido = construir_contenido(suyo, trabajo.modo, desde, hasta, instrucciones)
        peticiones.append(
            _peticion_de_lote(cfg, identificador, sistema, contenido, ESQUEMA_LOTE)
        )
        quienes[identificador] = trabajo

    respuestas = enviar_ronda(
        cliente, cfg, peticiones, f"ronda {k + 1}/{rondas}", progreso
    )
    for identificador, trabajo in quienes.items():
        datos = respuestas.get(identificador)
        if datos is None:
            continue
        _aplicar_lote(trabajo, datos)
        if trabajo.clave:
            desde, hasta = trabajo.lotes[k]
            hechos = dict(trabajo.guardado.get("lotes") or {})
            hechos[f"{desde}-{hasta}"] = datos
            trabajo.guardado = {**trabajo.guardado, "lotes": hechos, "pdf": trabajo.ruta.name}
            escribir_cache(trabajo.clave, trabajo.guardado)


def _ronda_del_marco(
    cliente: anthropic.Anthropic,
    cfg: Config,
    enCurso: list[_EnCurso],
    sistema: str,
    progreso: Callable[[str], None] | None,
) -> None:
    """Portadas, índices y cierres: se parte lo largo, se marcan las secciones y se pide el marco."""
    comprobar_cancelacion(cfg)
    for trabajo in enCurso:
        _repartir_contenido(replace(cfg, pdf=trabajo.ruta), trabajo.guion, trabajo.lotes)

    peticiones = []
    quienes = {}
    for numero, trabajo in enumerate(enCurso):
        guardado_marco = trabajo.guardado.get("marco") if trabajo.clave else None
        if guardado_marco:
            _aplicar_marco(trabajo, guardado_marco)
            continue
        identificador = f"m{numero}"
        suyo = replace(cfg, pdf=trabajo.ruta)
        peticiones.append(
            _peticion_de_lote(
                cfg,
                identificador,
                sistema,
                [{"type": "text", "text": prompt_marco(suyo, trabajo.guion, trabajo.info)}],
                ESQUEMA_MARCO,
            )
        )
        quienes[identificador] = trabajo
    respuestas = enviar_ronda(cliente, cfg, peticiones, "portadas e índices", progreso)
    for identificador, trabajo in quienes.items():
        datos = respuestas.get(identificador)
        if datos is None:
            continue
        _aplicar_marco(trabajo, datos)
        if trabajo.clave:
            trabajo.guardado = {**trabajo.guardado, "marco": datos}
            escribir_cache(trabajo.clave, trabajo.guardado)


def _ronda_de_preguntas(
    cliente: anthropic.Anthropic,
    cfg: Config,
    enCurso: list[_EnCurso],
    sistema: str,
    progreso: Callable[[str], None] | None,
) -> None:
    """Las preguntas de repaso de cada PDF, en una sola ronda."""
    comprobar_cancelacion(cfg)
    peticiones = []
    quienes = {}
    for numero, trabajo in enumerate(enCurso):
        crudas = trabajo.guardado.get("preguntas") if trabajo.clave else None
        if crudas:
            trabajo.guion.preguntas = convertir_preguntas(crudas)
            continue
        identificador = f"q{numero}"
        peticiones.append(
            _peticion_de_lote(
                cfg,
                identificador,
                sistema,
                [
                    {
                        "type": "text",
                        "text": prompt_preguntas(cfg, trabajo.guion, cfg.preguntas),
                    }
                ],
                ESQUEMA_PREGUNTAS,
            )
        )
        quienes[identificador] = trabajo
    respuestas = enviar_ronda(cliente, cfg, peticiones, "preguntas de repaso", progreso)
    for identificador, trabajo in quienes.items():
        datos = respuestas.get(identificador)
        if datos is None:
            continue
        trabajo.guion.preguntas = convertir_preguntas(datos.get("preguntas"))
        if trabajo.clave:
            trabajo.guardado = {**trabajo.guardado, "preguntas": datos.get("preguntas", [])}
            escribir_cache(trabajo.clave, trabajo.guardado)


def _cerrar_guiones(cfg: Config, enCurso: list[_EnCurso]) -> dict[Path, Guion]:
    """Las preguntas a diapositivas, si se piden, y los avisos de cada guion."""
    guiones: dict[Path, Guion] = {}
    for trabajo in enCurso:
        if trabajo.guion.preguntas and cfg.preguntas_destino in ("diapositivas", "ambos"):
            trabajo.guion.diapositivas.extend(preguntas_a_diapositivas(trabajo.guion.preguntas))
        suyo = replace(cfg, pdf=trabajo.ruta)
        revisar_guion(trabajo.guion, suyo, trabajo.info, trabajo.lotes)
        guiones[trabajo.ruta] = trabajo.guion
    return guiones


def _aplicar_lote(trabajo: _EnCurso, datos: dict[str, Any]) -> None:
    """Añade al guion las diapositivas que ha devuelto un lote."""
    trabajo.guion.diapositivas.extend(convertir_diapositivas(datos.get("diapositivas")))


def _aplicar_marco(trabajo: _EnCurso, marco: dict[str, Any]) -> None:
    """Pone portada, índice y cierre en el guion."""
    guion, info = trabajo.guion, trabajo.info
    guion.titulo = normalizar_texto(marco.get("titulo")) or info.titulo_metadatos or info.ruta.stem
    guion.subtitulo = normalizar_texto(marco.get("subtitulo"))
    guion.indice = [normalizar_texto(x) for x in marco.get("indice") or [] if normalizar_texto(x)]
    guion.cierre_titulo = normalizar_texto(marco.get("cierre_titulo")) or "Para recordar"
    guion.cierre_puntos = [
        normalizar_texto(x) for x in marco.get("cierre_puntos") or [] if normalizar_texto(x)
    ]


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
    textos = [prompt_sistema(replace(cfg, figuras=con)) for con in (False, True)]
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
    ruta = _ruta_cache_ecuaciones()
    try:
        if ruta.is_file():
            ruta.unlink()
            return True
    except OSError as exc:
        log.debug("No he podido borrar la caché de ecuaciones: %s", exc)
    return False


def hay_cache_ecuaciones() -> bool:
    return _ruta_cache_ecuaciones().is_file()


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


def generar_guion(cliente: anthropic.Anthropic, cfg: Config, info: InfoPdf, modo: str) -> Guion:
    """Recorre el PDF por lotes y devuelve el guion completo."""
    assert cfg.pdf is not None
    lotes = partir_en_lotes(info.paginas, cfg.paginas_por_lote, cfg.paginas)
    cupo = max(2, math.ceil(tope_de(cfg) / len(lotes)))
    sistema = prompt_sistema(cfg)
    guion = Guion(origen=info.ruta.name)
    # Las páginas de cada bloque salen de los marcadores del PDF, si los trae:
    # con ellas se le dice a cada lote qué bloques le tocan y no todos.
    indice_bloques = bloques_del_pdf(cfg.pdf, cfg.contrasena) if cfg.bloques else []
    if cfg.bloques:
        log.info("Bloques temáticos fijados: %s", " · ".join(cfg.bloques))

    # Lo ya generado de esta misma conversión, si la hubo: una que se cortó a
    # medias, o la misma repetida con otra plantilla.
    clave = clave_de_conversion(cfg, info, modo) if cfg.cache else ""
    guardado = leer_cache(clave) if clave else {}
    hechos: dict[str, Any] = dict(guardado.get("lotes") or {})
    _anunciar_conversion(cfg, info, modo, lotes, hechos)

    tiempos: dict[str, float] = {}
    marca = time.monotonic()

    def cronometrar(fase: str) -> None:
        nonlocal marca
        ahora = time.monotonic()
        tiempos[fase] = ahora - marca
        marca = ahora

    plan: list[dict[str, Any]] = []
    if cfg.planificar:
        plan = guardado.get("plan") or pedir_plan(cliente, cfg, info, modo, lotes, sistema)
        anunciar_plan(plan)
        if clave and plan:
            guardado = {**guardado, "plan": plan, "pdf": info.ruta.name}
            escribir_cache(clave, guardado)
        cronometrar("plan")

    for n, (desde, hasta) in enumerate(lotes, 1):
        comprobar_cancelacion(cfg)
        etiqueta = f"lote {n}/{len(lotes)} (págs. {desde}-{hasta})"
        if len(guion.diapositivas) >= tope_de(cfg):
            log.info("Alcanzado el máximo de %d diapositivas; dejo el resto del PDF.", tope_de(cfg))
            break

        apartado = f"{desde}-{hasta}"
        if apartado in hechos:
            log.info("→ %s · ⚡ de la caché, sin llamar a la API", etiqueta)
            datos = hechos[apartado]
        else:
            instrucciones = prompt_lote(
                cfg,
                desde,
                hasta,
                info.paginas,
                cupo,
                [d.titulo for d in guion.diapositivas],
                bloques_en_paginas(cfg.bloques, indice_bloques, desde, hasta)
                if cfg.bloques
                else (),
                plan,
            )
            contenido = construir_contenido(cfg, modo, desde, hasta, instrucciones)

            gastado = cfg.contador.coste(cfg.modelo) if cfg.contador.llamadas else None
            log.info("→ %s%s", etiqueta, f" · van {gastado:.2f} $".replace(".", ",") if gastado else "")
            datos = llamar_modelo(
                cliente,
                cfg,
                sistema=sistema,
                contenido=contenido,
                esquema=ESQUEMA_LOTE,
                etiqueta=etiqueta,
            )
            if clave:
                # Se guarda en cuanto llega: si esto se corta en el lote
                # siguiente, lo de este ya no se vuelve a pagar.
                hechos[apartado] = datos
                escribir_cache(clave, {**guardado, "lotes": hechos, "pdf": info.ruta.name})
        nuevas = convertir_diapositivas(datos.get("diapositivas"))
        if not nuevas:
            log.info("   (sin contenido aprovechable en estas páginas)")
        else:
            log.info("   %d diapositiva(s)", len(nuevas))
        guion.diapositivas.extend(nuevas)

    if not guion.diapositivas:
        raise ErrorDeUso(
            "No se ha podido extraer contenido del PDF. Si es un PDF escaneado, "
            "prueba --modo documento con un modelo más capaz."
        )

    cronometrar("lotes")
    _pulir_guion(cliente, cfg, info, modo, guion, lotes)
    cronometrar("revisión")

    # Marco (portada, índice, cierre) con todo el contenido ya a la vista.
    comprobar_cancelacion(cfg)
    guardado = _poner_marco(cliente, cfg, info, guion, sistema, clave, guardado, hechos)
    cronometrar("marco")

    # Las preguntas se piden al final, con el guion entero escrito: así solo
    # preguntan por lo que se ha contado, y no por todo lo que había en el PDF.
    if cfg.preguntas:
        guardado = _poner_preguntas(cliente, cfg, guion, clave, guardado)
        cronometrar("preguntas")

    log.info("Tiempos: %s", " · ".join(f"{fase} {s:.1f} s" for fase, s in tiempos.items()))
    return guion


def _anunciar_conversion(
    cfg: Config, info: InfoPdf, modo: str, lotes: list[tuple[int, int]], hechos: dict[str, Any]
) -> None:
    """Lo que se dice al empezar: estado de la caché, qué se convierte y con qué clave."""
    if not cfg.cache:
        log.info("Caché desactivada: todos los lotes se piden a la API.")
    elif hechos:
        log.info(
            "⚡ Caché: %d de %d lote(s) ya estaban hechos y no se vuelven a pedir "
            "(en %s).",
            len(hechos),
            len(lotes),
            carpeta_cache(),
        )
    else:
        log.info(
            "Caché activada: cada lote se guarda al terminarlo, así que si esto "
            "se corta, al repetirlo solo se paga lo que falte."
        )

    log.info(
        "Convirtiendo «%s»: %d páginas en %d lote(s), modo «%s», modelo %s.",
        info.ruta.name,
        sum(h - d + 1 for d, h in lotes),
        len(lotes),
        modo,
        cfg.modelo,
    )
    # Con varias claves a mano conviene dejar por escrito cuál paga esto.
    if len(claves_disponibles()) > 1:
        try:
            log.info("   Clave de API: %s", elegir_clave(cfg.clave).descripcion)
        except ErrorDeUso:
            pass


def _pulir_guion(
    cliente: anthropic.Anthropic,
    cfg: Config,
    info: InfoPdf,
    modo: str,
    guion: Guion,
    lotes: list[tuple[int, int]],
) -> None:
    """Repesca las páginas sueltas, parte lo largo, marca secciones, recorta y avisa."""
    # Antes de dar el guion por bueno: ¿se ha quedado alguna página fuera? Se
    # avisa igual más abajo, pero avisar no es arreglar.
    sueltas = paginas_sin_cubrir(guion, lotes)
    pedidas = sum(hasta - desde + 1 for desde, hasta in lotes)
    if cfg.repesca and len(sueltas) >= max(2, round(pedidas * 0.15)):
        log.info("%d página(s) sin diapositiva (%s): las miro otra vez.", len(sueltas), rangos(sueltas))
        repescar_paginas(cliente, cfg, info, modo, guion, sueltas)

    _repartir_contenido(cfg, guion, lotes)
    revisar_guion(guion, cfg, info, lotes)


def _repartir_contenido(cfg: Config, guion: Guion, lotes: Sequence[tuple[int, int]]) -> None:
    """Coteja código y tablas, une lo pobre, parte lo que no cabe y marca secciones."""
    ajustar_a_origen(guion.diapositivas, cfg)
    asignar_figuras(guion.diapositivas, cfg)
    guion.diapositivas = fusionar_pobres(guion.diapositivas, MAX_PUNTOS_POR_DIAPOSITIVA, cfg.figuras)
    guion.diapositivas = dividir_largas(guion.diapositivas, MAX_PUNTOS_POR_DIAPOSITIVA)
    tope = tope_de(cfg)
    if len(guion.diapositivas) > tope:
        log.info("Recorto de %d a %d diapositivas.", len(guion.diapositivas), tope)
        guion.diapositivas = guion.diapositivas[:tope]
    # El código y las tablas del PDF no se pierden, aunque se pase del máximo.
    anadidas = anadir_lo_que_falta(guion.diapositivas, cfg, lotes)
    if anadidas:
        log.info("Añado %d diapositiva(s) con código o tablas que no estaban en el guion.", anadidas)
    guion.diapositivas = partir_codigo_y_tablas(guion.diapositivas)
    sueltas = colocar_huerfanas(guion.diapositivas, cfg, lotes)
    if sueltas:
        log.info("Añado %d diapositiva(s) con figuras que no tenían sitio.", sueltas)
    marcar_secciones(guion.diapositivas)


def _poner_marco(
    cliente: anthropic.Anthropic,
    cfg: Config,
    info: InfoPdf,
    guion: Guion,
    sistema: str,
    clave: str,
    guardado: dict[str, Any],
    hechos: dict[str, Any],
) -> dict[str, Any]:
    """Portada, índice y cierre, de la caché o del modelo. Devuelve lo guardado, puesto al día."""
    marco = guardado.get("marco") if clave else None
    if marco:
        log.info("→ portada, índice y cierre · ya estaban hechos")
    else:
        log.info("→ portada, índice y cierre")
        marco = llamar_modelo(
            cliente,
            cfg,
            sistema=sistema,
            contenido=[{"type": "text", "text": prompt_marco(cfg, guion, info)}],
            esquema=ESQUEMA_MARCO,
            etiqueta="marco",
        )
        if clave:
            guardado = {**guardado, "lotes": hechos, "marco": marco, "pdf": info.ruta.name}
            escribir_cache(clave, guardado)
    guion.titulo = normalizar_texto(marco.get("titulo")) or info.titulo_metadatos or info.ruta.stem
    guion.subtitulo = normalizar_texto(marco.get("subtitulo"))
    guion.indice = [normalizar_texto(x) for x in marco.get("indice") or [] if normalizar_texto(x)]
    guion.cierre_titulo = normalizar_texto(marco.get("cierre_titulo")) or "Para recordar"
    guion.cierre_puntos = [
        normalizar_texto(x) for x in marco.get("cierre_puntos") or [] if normalizar_texto(x)
    ]
    return guardado


def _poner_preguntas(
    cliente: anthropic.Anthropic,
    cfg: Config,
    guion: Guion,
    clave: str,
    guardado: dict[str, Any],
) -> dict[str, Any]:
    """Las preguntas de repaso, de la caché o del modelo. Devuelve lo guardado, puesto al día."""
    comprobar_cancelacion(cfg)
    crudas = guardado.get("preguntas") if clave else None
    if crudas:
        log.info("→ preguntas de repaso · ya estaban hechas")
        guion.preguntas = convertir_preguntas(crudas)
    else:
        log.info("→ preguntas de repaso")
        guion.preguntas = generar_preguntas(cliente, cfg, guion)
        if clave and guion.preguntas:
            guardado = {
                **guardado,
                "preguntas": guion_a_json(guion).get("preguntas", []),
            }
            escribir_cache(clave, guardado)
    if guion.preguntas and cfg.preguntas_destino in ("diapositivas", "ambos"):
        guion.diapositivas.extend(preguntas_a_diapositivas(guion.preguntas))
    return guardado


def construir_contenido(
    cfg: Config, modo: str, desde: int, hasta: int, instrucciones: str
) -> list[dict[str, Any]]:
    """Prepara el mensaje del lote: el PDF recortado o su texto, más instrucciones."""
    assert cfg.pdf is not None
    instrucciones += resumen_de_extractos(cfg.pdf, desde, hasta, cfg.contrasena)
    instrucciones += resumen_de_figuras(cfg.pdf, desde, hasta, cfg.contrasena)
    if modo == "documento":
        datos = recortar_pdf(cfg.pdf, desde, hasta, cfg.contrasena)
        megas = len(datos) * 4 / 3 / 1_048_576  # el base64 crece un tercio
        if megas <= LIMITE_MB_PETICION:
            return [
                {
                    "type": "document",
                    "source": {
                        "type": "base64",
                        "media_type": "application/pdf",
                        "data": base64.standard_b64encode(datos).decode("ascii"),
                    },
                    "title": f"{cfg.pdf.name} (páginas {desde}-{hasta})",
                },
                {"type": "text", "text": instrucciones},
            ]
        log.warning(
            "⚠ Las páginas %d-%d pesan %.1f MB en la petición: envío solo su texto. "
            "Baja --paginas-por-lote para que el modelo vea las figuras.",
            desde,
            hasta,
            megas,
        )

    texto = texto_de_lote(cfg.pdf, desde, hasta, cfg.contrasena)
    if not texto.strip():
        texto = "(estas páginas no tienen texto extraíble)"
    return [{"type": "text", "text": f"{instrucciones}\n\nTEXTO DEL DOCUMENTO\n\n{texto}"}]


# ── Idioma de los textos ─────────────────────────────────────────────────────
#
# PowerPoint decide con qué diccionario corrige un texto, y qué idioma enseña
# en «Revisar → Idioma», por el atributo `lang` de cada tramo (`<a:rPr
# lang="es-ES">`). python-pptx no lo escribe: un texto asignado con `.text = …`
# sale como `<a:r><a:t>…</a:t></a:r>`, sin idioma, y PowerPoint le aplica el de
# la instalación o el del patrón —casi siempre inglés (en-US)—. Eso se veía sobre
# todo en las notas del ponente, que es donde más se mira la corrección.
#
# `etiqueta_de_idioma` traduce lo que el usuario escribe («Español», «french»,
# «pt-BR», «Inglés británico») a la etiqueta que entiende PowerPoint, y
# `ConstructorPptx._aplicar_idioma` la escribe en todos los textos al guardar.

# Etiqueta por defecto de cada idioma cuando solo se da el código («fr» → fr-FR).
_ETIQUETA_POR_DEFECTO: Final[dict[str, str]] = {
    "es": "es-ES", "en": "en-US", "fr": "fr-FR", "de": "de-DE", "it": "it-IT",
    "pt": "pt-PT", "ca": "ca-ES", "gl": "gl-ES", "eu": "eu-ES", "nl": "nl-NL",
    "sv": "sv-SE", "da": "da-DK", "nb": "nb-NO", "no": "nb-NO", "fi": "fi-FI",
    "pl": "pl-PL", "cs": "cs-CZ", "sk": "sk-SK", "hu": "hu-HU", "ro": "ro-RO",
    "bg": "bg-BG", "el": "el-GR", "tr": "tr-TR", "ru": "ru-RU", "uk": "uk-UA",
    "hr": "hr-HR", "sl": "sl-SI", "lt": "lt-LT", "lv": "lv-LV", "et": "et-EE",
    "ar": "ar-SA", "he": "he-IL", "fa": "fa-IR", "hi": "hi-IN", "bn": "bn-IN",
    "ur": "ur-PK", "zh": "zh-CN", "ja": "ja-JP", "ko": "ko-KR", "th": "th-TH",
    "vi": "vi-VN", "id": "id-ID", "ms": "ms-MY", "ga": "ga-IE", "cy": "cy-GB",
    "sq": "sq-AL", "mk": "mk-MK", "is": "is-IS", "mt": "mt-MT",
}

# Cómo lo escribiría alguien: en español, en inglés o en el propio idioma. Cada
# nombre lleva la etiqueta completa, porque el valenciano no es «ca-ES».
_NOMBRES_DE_IDIOMA: Final[tuple[tuple[str, tuple[str, ...]], ...]] = (
    ("es-ES", ("español", "castellano", "spanish", "castilian", "espanol")),
    ("en-US", ("inglés", "english", "ingles")),
    ("fr-FR", ("francés", "french", "français", "frances", "francais")),
    ("de-DE", ("alemán", "german", "deutsch", "aleman")),
    ("it-IT", ("italiano", "italian")),
    ("pt-PT", ("portugués", "portuguese", "português", "portugues", "portugues")),
    ("ca-ES", ("catalán", "catalan", "català", "catala")),
    ("ca-ES-valencia", ("valenciano", "valencià", "valencia")),
    ("gl-ES", ("gallego", "galego", "galician")),
    ("eu-ES", ("euskera", "vasco", "basque", "euskara")),
    ("nl-NL", ("neerlandés", "neerlandes", "holandés", "holandes", "dutch", "nederlands")),
    ("sv-SE", ("sueco", "swedish", "svenska")),
    ("da-DK", ("danés", "danes", "danish", "dansk")),
    ("nb-NO", ("noruego", "norwegian", "norsk")),
    ("fi-FI", ("finlandés", "finlandes", "finnish", "suomi")),
    ("pl-PL", ("polaco", "polish", "polski")),
    ("cs-CZ", ("checo", "czech", "čeština", "cestina")),
    ("sk-SK", ("eslovaco", "slovak", "slovenčina")),
    ("hu-HU", ("húngaro", "hungaro", "hungarian", "magyar")),
    ("ro-RO", ("rumano", "rumano", "romanian", "română", "romana")),
    ("bg-BG", ("búlgaro", "bulgaro", "bulgarian", "български")),
    ("el-GR", ("griego", "greek", "ελληνικά")),
    ("tr-TR", ("turco", "turkish", "türkçe", "turkce")),
    ("ru-RU", ("ruso", "russian", "русский")),
    ("uk-UA", ("ucraniano", "ukrainian", "українська")),
    ("hr-HR", ("croata", "croatian", "hrvatski")),
    ("sl-SI", ("esloveno", "slovenian", "slovene", "slovenščina")),
    ("lt-LT", ("lituano", "lithuanian", "lietuvių")),
    ("lv-LV", ("letón", "leton", "latvian", "latviešu")),
    ("et-EE", ("estonio", "estonian", "eesti")),
    ("ar-SA", ("árabe", "arabe", "arabic", "العربية")),
    ("he-IL", ("hebreo", "hebrew", "עברית")),
    ("fa-IR", ("persa", "farsi", "persian", "فارسی")),
    ("hi-IN", ("hindi", "हिन्दी")),
    ("bn-IN", ("bengalí", "bengali", "bangla")),
    ("ur-PK", ("urdu", "اردو")),
    ("zh-CN", ("chino", "chinese", "mandarín", "mandarin", "中文")),
    ("ja-JP", ("japonés", "japones", "japanese", "日本語")),
    ("ko-KR", ("coreano", "korean", "한국어")),
    ("th-TH", ("tailandés", "tailandes", "thai", "ไทย")),
    ("vi-VN", ("vietnamita", "vietnamese")),
    ("id-ID", ("indonesio", "indonesian")),
    ("ms-MY", ("malayo", "malay")),
    ("ga-IE", ("irlandés", "irlandes", "irish", "gaeilge")),
    ("cy-GB", ("galés", "gales", "welsh", "cymraeg")),
    ("sq-AL", ("albanés", "albanes", "albanian", "shqip")),
    ("mk-MK", ("macedonio", "macedonian")),
    ("is-IS", ("islandés", "islandes", "icelandic")),
    ("mt-MT", ("maltés", "maltes", "maltese")),
)

# Variantes regionales por palabra suelta: «Español (México)», «English UK».
_REGIONES_DE_IDIOMA: Final[dict[str, dict[str, str]]] = {
    "es": {"mexico": "MX", "argentina": "AR", "colombia": "CO", "chile": "CL",
           "peru": "PE", "venezuela": "VE", "uruguay": "UY", "espana": "ES"},
    "en": {"uk": "GB", "britanico": "GB", "british": "GB", "gb": "GB",
           "australia": "AU", "australiano": "AU", "canada": "CA", "us": "US",
           "americano": "US", "american": "US", "irlanda": "IE", "ireland": "IE"},
    "pt": {"brasil": "BR", "brasileno": "BR", "brazil": "BR", "brazilian": "BR",
           "portugal": "PT"},
    "fr": {"canada": "CA", "canadiense": "CA", "belgica": "BE", "belgium": "BE",
           "suiza": "CH", "switzerland": "CH", "francia": "FR", "france": "FR"},
    "de": {"austria": "AT", "suiza": "CH", "switzerland": "CH", "alemania": "DE"},
    "zh": {"tradicional": "TW", "traditional": "TW", "taiwan": "TW",
           "simplificado": "CN", "simplified": "CN"},
}


def _clave_de_idioma(texto: str) -> str:
    """Minúsculas y sin tildes, para comparar «Inglés» con «ingles»."""
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)
    )
    return sin_tildes.casefold().strip()


_TABLA_DE_NOMBRES: Final[dict[str, str]] = {
    _clave_de_idioma(nombre): etiqueta
    for etiqueta, nombres in _NOMBRES_DE_IDIOMA
    for nombre in nombres
}


def etiqueta_de_idioma(idioma: str) -> str:
    """
    Etiqueta de idioma de PowerPoint para lo que el usuario ha escrito.

    Acepta el nombre («Español», «French», «Català»), el código («fr», «pt-BR»,
    «es_MX») o el nombre con una región («Español (México)», «English UK»).
    Devuelve `""` si no reconoce el idioma: es preferible no etiquetar un texto
    a etiquetarlo con un idioma equivocado, que es justo lo que se corrige aquí.
    """
    bruto = (idioma or "").strip()
    if not bruto:
        return ""

    # Un código: «fr», «pt-BR», «es_MX», «zh-Hant-TW».
    codigo = re.fullmatch(
        r"([A-Za-z]{2,3})(?:[-_]([A-Za-z]{4}))?(?:[-_]([A-Za-z]{2}|\d{3}))?", bruto
    )
    if codigo:
        lengua = codigo.group(1).lower()
        if lengua in _ETIQUETA_POR_DEFECTO:
            escritura, region = codigo.group(2), codigo.group(3)
            if not (escritura or region):
                return _ETIQUETA_POR_DEFECTO[lengua]
            partes = [lengua]
            if escritura:
                partes.append(escritura.title())
            partes.append(region.upper() if region else _ETIQUETA_POR_DEFECTO[lengua][3:5])
            return "-".join(partes)

    # Un nombre, con o sin región: se busca el primer idioma conocido.
    palabras = [w for w in re.split(r"[\s()\[\],;:·/|.-]+", _clave_de_idioma(bruto)) if w]
    for i, palabra in enumerate(palabras):
        etiqueta = _TABLA_DE_NOMBRES.get(palabra)
        if etiqueta is None:
            continue
        resto = palabras[:i] + palabras[i + 1 :]
        regiones = _REGIONES_DE_IDIOMA.get(etiqueta[:2], {})
        for otra in resto:
            if otra in regiones:
                return f"{etiqueta[:2]}-{regiones[otra]}"
        return etiqueta
    return ""


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 7. CONSTRUCCIÓN DEL .PPTX                                                ║
# ╚═══════════════════════════════════════════════════════════════════════════╝


_CLAVES_DE: Final[dict[str, str]] = {
    "python": "False None True and as assert async await break class continue def del elif else except "
    "finally for from global if import in is lambda nonlocal not or pass raise return try while with yield self",
    "c": "auto bool break case char const continue default do double else enum extern false float for "
    "goto if inline int long return short signed sizeof static struct switch true typedef union unsigned "
    "void volatile while uint8_t uint16_t uint32_t int8_t int16_t int32_t size_t include define",
    "matlab": "break case catch classdef continue else elseif end for function global if otherwise "
    "parfor persistent return spmd switch try while",
}
_COMENTARIO_DE: Final[dict[str, str]] = {"python": r"#.*", "c": r"//.*|/\*.*?(\*/|$)", "matlab": r"%.*"}


def colorear(linea: str, lenguaje: str) -> list[tuple[str, str]]:
    """Parte una línea de código en tramos (texto, clase) para colorearla."""
    if lenguaje not in _CLAVES_DE:
        return [(linea, "")] if linea else []
    # En MATLAB un apóstrofo tras un nombre es la traspuesta, no una cadena.
    comilla = r"(?<![\w\)\]\.])'(?:[^'])*'" if lenguaje == "matlab" else r"'(?:\\.|[^'\\])*'"
    patron = (
        rf'(?P<cadena>"(?:\\.|[^"\\])*"|{comilla})|(?P<comentario>{_COMENTARIO_DE[lenguaje]})'
        r"|(?P<numero>\b\d+(?:\.\d+)?\b)|(?P<palabra>[A-Za-z_]\w*)"
    )
    claves = set(_CLAVES_DE[lenguaje].split())
    tramos: list[tuple[str, str]] = []

    def anadir(texto: str, clase: str) -> None:
        if tramos and tramos[-1][1] == clase:
            tramos[-1] = (tramos[-1][0] + texto, clase)
        elif texto:
            tramos.append((texto, clase))

    hecho = 0
    for m in re.finditer(patron, linea):
        anadir(linea[hecho : m.start()], "")
        clase = str(m.lastgroup)
        if clase == "palabra":
            clase = "clave" if m.group() in claves else ""
        anadir(m.group(), clase)
        hecho = m.end()
    anadir(linea[hecho:], "")
    return tramos


class ConstructorPptx:
    """
    Convierte un Guion en un fichero .pptx siguiendo una plantilla.

    Las diapositivas se dibujan sobre el diseño en blanco, con posiciones y
    tamaños calculados aquí: el resultado no depende de la plantilla por defecto
    de PowerPoint. Todo lo que es «aspecto» (colores, tipografías, tamaños, si la
    portada es oscura, si hay etiqueta de sección o banda de remate) sale del
    objeto `Plantilla`, de modo que cambiar de diseño no toca este código.

    Si la plantilla declara un `base_pptx`, se parte de ese fichero: se heredan su
    patrón, su tema y sus fondos, y se borran sus diapositivas.
    """

    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.p = cfg.plantilla
        if cfg.color:  # --color manda sobre la plantilla
            self.p.datos.setdefault("colores", {})["principal"] = cfg.color.lstrip("#").upper()

        base = self.p.base_pptx
        self.presentacion = Presentation(str(base)) if base else Presentation()
        if base:
            self._vaciar()
            log.info("Plantilla «%s» sobre el patrón de %s", self.p.nombre, base.name)
        self.hereda_patron = base is not None
        # Etiqueta de idioma (es-ES, fr-FR…) que se escribe en todos los textos.
        self.lang = etiqueta_de_idioma(cfg.idioma)
        if cfg.idioma and not self.lang:
            log.warning(
                "⚠ No reconozco el idioma «%s»: los textos irán sin etiqueta de idioma y "
                "PowerPoint les aplicará el suyo. Escribe el nombre habitual («Francés») "
                "o un código como fr-FR.",
                cfg.idioma,
            )
        # Se avisa una sola vez aunque fallen las cincuenta diapositivas.
        self.sin_notas = False
        if cfg.notas:
            instalar_respaldo_pptx()

        self.ancho: float = self.p.medida("ancho_pulgadas")
        self.alto: float = self.p.medida("alto_pulgadas")
        self.margen: float = self.p.medida("margen")
        self.presentacion.slide_width = Inches(self.ancho)
        self.presentacion.slide_height = Inches(self.alto)

        self.numero: int = 0  # número visible de diapositiva
        self.figuras_puestas: int = 0  # figuras que han acabado en una diapositiva
        self.figuras_svg: int = 0  # …y de ellas, las que llevan también su SVG
        self.titulo_presentacion: str = ""  # para el pie; se fija en construir()
        self.fuera: list[str] = []  # contenido del PDF que no ha entrado; ídem

    # ── Primitivas de dibujo ────────────────────────────────────────────────

    def _vaciar(self) -> None:
        """Borra las diapositivas del .pptx base, conservando patrón y tema."""
        lista = self.presentacion.slides._sldIdLst  # noqa: SLF001 - python-pptx no lo expone
        espacio = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
        for identificador in list(lista):
            self.presentacion.part.drop_rel(identificador.get(espacio))
            lista.remove(identificador)

    def _lienzo(self, fondo: str | None = None):
        """Diapositiva nueva con el diseño en blanco (índice 6 de la plantilla)."""
        slide = self.presentacion.slides.add_slide(self.presentacion.slide_layouts[6])
        color = fondo or self.p.color("fondo")
        # Con un patrón heredado no se pinta el fondo claro: dejamos que se vea.
        if not (self.hereda_patron and color == "FFFFFF"):
            try:
                slide.background.fill.solid()
                slide.background.fill.fore_color.rgb = rgb(color)
            except Exception as exc:  # noqa: BLE001 - algún patrón no lo admite
                log.debug("No he podido fijar el fondo: %s", exc, exc_info=True)
        return slide

    def _rectangulo(self, slide, x: float, y: float, ancho: float, alto: float, color: str) -> None:
        """Rectángulo plano, sin borde ni texto: bandas, tarjetas y filetes."""
        forma = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(ancho), Inches(alto)
        )
        forma.fill.solid()
        forma.fill.fore_color.rgb = rgb(color)
        forma.line.fill.background()
        forma.shadow.inherit = False
        forma.text_frame.text = ""

    def _caja(self, slide, x: float, y: float, ancho: float, alto: float, *, anclaje=MSO_ANCHOR.TOP):
        """Cuadro de texto preparado para contenido con salto de línea."""
        caja = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(ancho), Inches(alto))
        marco = caja.text_frame
        marco.word_wrap = True
        marco.vertical_anchor = anclaje
        marco.margin_left = marco.margin_right = 0
        marco.margin_top = marco.margin_bottom = 0
        return marco

    @staticmethod
    def _escribir(
        parrafo,
        texto: str,
        *,
        tamano: int,
        color: str,
        fuente: str,
        negrita: bool = False,
        cursiva: bool = False,
        espacio_antes: int = 0,
        espacio_despues: int = 0,
        alineacion=PP_ALIGN.LEFT,
        interlineado: float = 1.0,
    ) -> None:
        """Rellena un párrafo con un solo formato."""
        parrafo.text = texto
        parrafo.alignment = alineacion
        parrafo.line_spacing = interlineado
        parrafo.space_before = Pt(espacio_antes)
        parrafo.space_after = Pt(espacio_despues)
        fuente_run = parrafo.runs[0].font if parrafo.runs else parrafo.font
        fuente_run.size = Pt(tamano)
        fuente_run.bold = negrita
        fuente_run.italic = cursiva
        fuente_run.name = fuente
        fuente_run.color.rgb = rgb(color)

    @staticmethod
    def _sangrar(parrafo, pulgadas: float, colgante: float = 0.0) -> None:
        """
        Sangra el párrafo de forma explícita, con sangría francesa opcional.

        En un cuadro de texto suelto, `paragraph.level` depende de los estilos de
        lista del patrón y no siempre se ve. Fijar marL/indent en el XML da el
        mismo resultado en PowerPoint, Keynote y LibreOffice.

        `colgante` es la anchura de la viñeta o del número: con ella, las líneas
        siguientes de un punto largo se alinean bajo el texto y no bajo la viñeta.
        """
        pPr = parrafo._p.get_or_add_pPr()
        pPr.set("marL", str(int(Emu(Inches(pulgadas + colgante)))))
        pPr.set("indent", str(-int(Emu(Inches(colgante)))) if colgante else "0")

    def _alto_texto(self, puntos: Sequence[Punto], ancho: float, tamano: int) -> float:
        """Pulgadas que ocuparán los puntos a ese tamaño (estimación prudente)."""
        alto = 0.0
        for i, punto in enumerate(puntos):
            cuerpo = max(self.p.tam("cuerpo_minimo"), tamano - punto.nivel * 2)
            util = max(1.0, ancho - 0.32 * punto.nivel - 0.26)
            por_linea = max(8, int(util * 72 / (cuerpo * 0.52)))
            lineas = max(1, math.ceil((len(punto.texto) + 2) / por_linea))
            alto += lineas * cuerpo * 1.26 / 72 + (0 if i == 0 else (10 if punto.nivel == 0 else 4) / 72)
        return alto

    def _tamano_cuerpo(self, puntos: Sequence[Punto], ancho: float, alto: float) -> int:
        """
        El mayor tamaño de letra con el que el texto cabe en el hueco.

        Crece por encima del de la plantilla (hasta 6 puntos más) cuando hay poco
        texto, y baja hasta su mínimo cuando hay mucho.
        """
        maximo, minimo = self.p.tam("cuerpo"), self.p.tam("cuerpo_minimo")
        for tamano in range(maximo + 6, minimo, -1):
            if self._alto_texto(puntos, ancho, tamano) <= alto * 0.94:
                return tamano
        return minimo

    # ── Elementos comunes ───────────────────────────────────────────────────

    def _kicker(self, slide, texto: str, y: float) -> float:
        """Etiqueta en mayúsculas sobre el título (el bloque temático)."""
        if not texto:
            return y
        marco = self._caja(slide, self.margen, y, self.ancho - 2 * self.margen, 0.3)
        self._escribir(
            marco.paragraphs[0],
            texto.upper(),
            tamano=self.p.tam("kicker"),
            color=self.p.color("acento"),
            fuente=self.p.fuente("titulos"),
            negrita=True,
        )
        return y + 0.34

    def _titulo(self, slide, texto: str, subtitulo: str = "", kicker: str = "") -> float:
        """Cabecera de la diapositiva. Devuelve la Y donde empieza el cuerpo."""
        y = 0.4 if (kicker and self.p.estilo("kicker")) else 0.5
        if self.p.estilo("kicker"):
            y = self._kicker(slide, kicker, y)

        base = self.p.tam("titulo")
        tamano = base if len(texto) <= 60 else base - 4 if len(texto) <= 85 else base - 8
        marco = self._caja(slide, self.margen, y, self.ancho - 2 * self.margen, 1.0)
        self._escribir(
            marco.paragraphs[0],
            texto,
            tamano=max(18, tamano),
            color=self.p.color("principal"),
            fuente=self.p.fuente("titulos"),
            negrita=True,
            interlineado=0.95,
        )
        y += 1.02 if tamano >= base - 4 else 1.12

        if self.p.estilo("filete"):
            self._rectangulo(slide, self.margen, y, 1.6, 0.045, self.p.color("acento"))
            y += 0.28
        if subtitulo:
            marco_sub = self._caja(slide, self.margen, y, self.ancho - 2 * self.margen, 0.4)
            self._escribir(
                marco_sub.paragraphs[0],
                subtitulo,
                tamano=self.p.tam("subtitulo"),
                color=self.p.color("texto_suave"),
                fuente=self.p.fuente("cuerpo"),
                cursiva=not self.p.estilo("kicker"),
            )
            y += 0.52
        return y + 0.18

    def _banda(self, slide, texto: str) -> float:
        """
        Banda inferior con la idea de cierre de la diapositiva.

        Devuelve la altura que ocupa, para que el cuerpo se acorte.
        """
        if not texto or not self.p.estilo("banda_remate"):
            return 0.0
        alto = 0.52 if len(texto) <= 95 else 0.74
        y = self.alto - 0.9 - alto  # deja aire sobre el pie
        self._rectangulo(slide, self.margen, y, self.ancho - 2 * self.margen, alto, self.p.color("banda"))
        marco = self._caja(
            slide, self.margen + 0.3, y, self.ancho - 2 * self.margen - 0.6, alto, anclaje=MSO_ANCHOR.MIDDLE
        )
        self._escribir(
            marco.paragraphs[0],
            texto,
            tamano=self.p.tam("banda"),
            color=self.p.color("principal"),
            fuente=self.p.fuente("cuerpo"),
            negrita=True,
            interlineado=1.0,
        )
        return alto + 0.22

    def _pie(self, slide, *, oscuro: bool = False) -> None:
        """Pie con el texto de la plantilla y el número de diapositiva."""
        color = self.p.color("sobre_oscuro") if oscuro else self.p.color("texto_suave")
        y = self.alto - 0.52
        texto = self.p.texto_pie(self.titulo_presentacion)
        if texto:
            marco = self._caja(slide, self.margen, y, self.ancho - 2 * self.margen - 0.8, 0.32)
            self._escribir(
                marco.paragraphs[0],
                texto,
                tamano=self.p.tam("pie"),
                color=color,
                fuente=self.p.fuente("cuerpo"),
            )
        if self.p.estilo("numero_diapositiva"):
            marco_num = self._caja(slide, self.ancho - self.margen - 0.8, y, 0.8, 0.32)
            self._escribir(
                marco_num.paragraphs[0],
                str(self.numero),
                tamano=self.p.tam("pie"),
                color=color,
                fuente=self.p.fuente("cuerpo"),
                alineacion=PP_ALIGN.RIGHT,
            )

    def _notas(self, slide, texto: str) -> None:
        """Pasa las notas del ponente a la vista de notas."""
        if not (texto and self.cfg.notas):
            return
        try:
            slide.notes_slide.notes_text_frame.text = texto
        except Exception as exc:  # noqa: BLE001 - ver el comentario
            # `notes_slide` construye la vista de notas a partir de una
            # plantilla de python-pptx; si falta, antes se perdía la
            # presentación entera con las llamadas a la API ya pagadas. Vale
            # más una presentación sin notas que ninguna presentación.
            if not self.sin_notas:
                self.sin_notas = True
                miradas = ", ".join(str(c) for c in _carpetas_con_plantillas_pptx())
                log.warning(
                    "⚠ No puedo escribir las notas del ponente (%s). La presentación "
                    "se monta sin ellas; el guion de clase sí las lleva.\n"
                    "  He buscado «notesMaster.xml» en: %s",
                    exc,
                    miradas,
                )

    def _cuerpo(
        self, marco, puntos: Sequence[Punto], ancho_caja: float, alto_caja: float, *,
        oscuro: bool = False, tamano: int = 0,
    ) -> None:
        """Escribe los puntos con viñeta, sangría y tamaño adaptado al hueco."""
        tamano = tamano or self._tamano_cuerpo(puntos, ancho_caja, alto_caja)
        # Con sitio de sobra se separan los puntos, para que no se apelotonen arriba.
        libre = alto_caja * 0.85 - self._alto_texto(puntos, ancho_caja, tamano)
        extra = int(min(22.0, max(0.0, libre * 72 / max(1, len(puntos)))))
        vinetas = list(self.p.estilo("vinetas")) or ["▪", "–", "·"]
        principal = self.p.color("texto_sobre_oscuro") if oscuro else self.p.color("texto")
        secundario = self.p.color("sobre_oscuro") if oscuro else self.p.color("texto_suave")
        for i, punto in enumerate(puntos):
            parrafo = marco.paragraphs[0] if i == 0 else marco.add_paragraph()
            self._escribir(
                parrafo,
                f"{vinetas[min(punto.nivel, len(vinetas) - 1)]}  {punto.texto}",
                tamano=max(self.p.tam("cuerpo_minimo"), tamano - punto.nivel * 2),
                color=principal if punto.nivel == 0 else secundario,
                fuente=self.p.fuente("cuerpo"),
                espacio_antes=0 if i == 0 else (10 + extra if punto.nivel == 0 else 4 + extra // 3),
                interlineado=1.05,
            )
            self._sangrar(parrafo, 0.32 * punto.nivel, colgante=0.26)

    # ── Tipos de diapositiva ────────────────────────────────────────────────

    def portada(self, guion: Guion) -> None:
        """Portada: banda o fondo de color, título, subtítulo y autoría."""
        oscura = bool(self.p.estilo("portada_oscura"))
        slide = self._lienzo(self.p.color("principal") if oscura else None)

        if oscura:
            x = self.margen + 0.2
            color_titulo, color_sub = "FFFFFF", self.p.color("sobre_oscuro")
            color_autor, color_dato = "FFFFFF", self.p.color("sobre_oscuro")
            self._rectangulo(slide, 0, self.alto - 0.14, self.ancho, 0.14, self.p.color("acento"))
        else:
            self._rectangulo(slide, 0, 0, 0.42, self.alto, self.p.color("principal"))
            self._rectangulo(slide, 0.42, 0, 0.1, self.alto, self.p.color("acento"))
            x = 1.25
            color_titulo, color_sub = self.p.color("principal"), self.p.color("texto_suave")
            color_autor, color_dato = self.p.color("texto"), self.p.color("texto_suave")

        ancho = self.ancho - x - self.margen
        if self.p.datos.get("asignatura"):
            marco_kicker = self._caja(slide, x, 1.5, ancho, 0.35)
            self._escribir(
                marco_kicker.paragraphs[0],
                str(self.p.datos["asignatura"]).upper(),
                tamano=self.p.tam("kicker") + 2,
                color=self.p.color("sobre_oscuro") if oscura else self.p.color("acento"),
                fuente=self.p.fuente("titulos"),
                negrita=True,
            )

        marco = self._caja(slide, x, 2.1, ancho, 2.4)
        base = self.p.tam("titulo_portada")
        self._escribir(
            marco.paragraphs[0],
            guion.titulo,
            tamano=base if len(guion.titulo) <= 55 else max(24, base - 8),
            color=color_titulo,
            fuente=self.p.fuente("titulos"),
            negrita=True,
            interlineado=0.95,
        )
        if guion.subtitulo:
            self._escribir(
                marco.add_paragraph(),
                guion.subtitulo,
                tamano=self.p.tam("subtitulo_portada"),
                color=color_sub,
                fuente=self.p.fuente("cuerpo"),
                espacio_antes=16,
                interlineado=1.1,
            )

        marco_autor = self._caja(slide, x, self.alto - 2.0, ancho, 1.3)
        for i, linea in enumerate((AUTORIA["nombre"], AUTORIA["departamento"], AUTORIA["email"])):
            parrafo = marco_autor.paragraphs[0] if i == 0 else marco_autor.add_paragraph()
            self._escribir(
                parrafo,
                linea,
                tamano=12 if i else 13,
                color=color_autor if i == 0 else color_dato,
                fuente=self.p.fuente("cuerpo"),
                negrita=i == 0,
                espacio_antes=0 if i == 0 else 2,
            )

        marco_pie = self._caja(slide, x, self.alto - 0.62, ancho, 0.35)
        origen = f" · a partir de {guion.origen}" if guion.origen else ""
        self._escribir(
            marco_pie.paragraphs[0],
            f"{date.today():%d/%m/%Y} · {AUTORIA['leyenda']}{origen}",
            tamano=self.p.tam("pie"),
            color=color_dato,
            fuente=self.p.fuente("cuerpo"),
        )

    def indice(self, entradas: Sequence[str]) -> None:
        """Índice numerado, en una o dos columnas según cuántas entradas haya."""
        if not entradas:
            return
        self.numero += 1
        slide = self._lienzo()
        y = self._titulo(slide, "Contenido", kicker="índice")
        dos_columnas = len(entradas) > 5
        ancho = (self.ancho - 2 * self.margen - 0.6) / 2 if dos_columnas else self.ancho - 2 * self.margen
        mitad = math.ceil(len(entradas) / 2) if dos_columnas else len(entradas)

        for columna, trozo in enumerate((entradas[:mitad], entradas[mitad:])):
            if not trozo:
                continue
            x = self.margen + columna * (ancho + 0.6)
            marco = self._caja(slide, x, y, ancho, self.alto - y - 0.8)
            for i, entrada in enumerate(trozo):
                parrafo = marco.paragraphs[0] if i == 0 else marco.add_paragraph()
                self._escribir(
                    parrafo,
                    f"{columna * mitad + i + 1}.  {entrada}",
                    tamano=18 if len(entradas) <= 6 else 16,
                    color=self.p.color("texto"),
                    fuente=self.p.fuente("cuerpo"),
                    espacio_antes=0 if i == 0 else 12,
                    interlineado=1.05,
                )
                self._sangrar(parrafo, 0.0, colgante=0.34)
        self._pie(slide)

    def seccion(self, diapositiva: Diapositiva, orden: int) -> None:
        """Separador de bloque: fondo de color, número grande y título."""
        self.numero += 1
        slide = self._lienzo(self.p.color("principal"))
        self._rectangulo(slide, 0, self.alto - 0.12, self.ancho, 0.12, self.p.color("acento"))

        marco_num = self._caja(slide, self.margen + 0.35, 2.35, 2.0, 1.2)
        self._escribir(
            marco_num.paragraphs[0],
            f"{orden:02d}",
            tamano=56,
            color=self.p.color("sobre_oscuro"),
            fuente=self.p.fuente("titulos"),
            negrita=True,
        )
        marco = self._caja(slide, self.margen + 0.45, 3.55, self.ancho - 2 * self.margen - 0.9, 1.6)
        self._escribir(
            marco.paragraphs[0],
            diapositiva.titulo,
            tamano=34 if len(diapositiva.titulo) <= 55 else 28,
            color="FFFFFF",
            fuente=self.p.fuente("titulos"),
            negrita=True,
            interlineado=1.0,
        )
        if diapositiva.subtitulo:
            self._escribir(
                marco.add_paragraph(),
                diapositiva.subtitulo,
                tamano=15,
                color=self.p.color("texto_sobre_oscuro"),
                fuente=self.p.fuente("cuerpo"),
                espacio_antes=12,
            )
        self._notas(slide, diapositiva.notas)

    def contenido(self, diapositiva: Diapositiva, figura: bytes | None = None) -> None:
        """Título y, según lo que lleve, puntos, figura, código o tabla."""
        self.numero += 1
        slide = self._lienzo()
        y = self._titulo(slide, diapositiva.titulo, diapositiva.subtitulo, diapositiva.seccion)
        alto_banda = self._banda(slide, diapositiva.remate)
        alto = self.alto - y - 0.75 - alto_banda
        if diapositiva.codigo:
            self._con_codigo(slide, diapositiva, y, alto)
        elif diapositiva.tabla:
            self._con_tabla(slide, diapositiva, y, alto)
        elif figura:
            self._con_figura(slide, diapositiva, figura, y, alto)
        elif diapositiva.puntos:
            ancho = self.ancho - 2 * self.margen
            marco = self._caja(slide, self.margen, y, ancho, alto)
            self._cuerpo(marco, diapositiva.puntos, ancho, alto)
        self._pie(slide)
        self._notas(slide, diapositiva.notas)

    def _con_figura(
        self, slide, diapositiva: Diapositiva, figura: bytes, y: float, alto: float
    ) -> None:
        """
        Texto y figura repartidos de modo que la figura salga lo más grande posible.

        Se prueban dos disposiciones —texto a la izquierda con varias anchuras, o
        texto arriba y figura debajo— sin dejar que la letra baje de 16 puntos.
        """
        ancho = self.ancho - 2 * self.margen
        puntos = diapositiva.puntos
        if not puntos:
            self._insertar_figura(
                slide, figura, self.margen, y, ancho, alto, diapositiva.pagina, diapositiva.titulo
            )
            return
        proporcion = _proporcion(figura) or 1.0
        legible = min(16, self.p.tam("cuerpo"))

        def area(w: float, h: float) -> float:
            lado = min(w, h / proporcion)
            return lado * lado * proporcion

        opciones: list[tuple[float, float, float]] = []  # (área, ancho texto, alto texto)
        for parte in (0.36, 0.44, 0.52, 0.60):
            ancho_texto = ancho * parte
            if self._alto_texto(puntos, ancho_texto, legible) <= alto:
                opciones.append((area(ancho - ancho_texto - 0.35, alto), ancho_texto, alto))
        alto_texto = self._alto_texto(puntos, ancho, legible) + 0.15
        if alto_texto <= alto * 0.55:
            opciones.append((area(ancho, alto - alto_texto - 0.15), ancho, alto_texto))
        _, ancho_texto, alto_texto = max(opciones, default=(0.0, ancho * 0.6, alto))

        marco = self._caja(slide, self.margen, y, ancho_texto, alto_texto)
        self._cuerpo(marco, puntos, ancho_texto, alto_texto)
        if ancho_texto >= ancho:
            self._insertar_figura(
                slide, figura, self.margen, y + alto_texto + 0.15, ancho,
                alto - alto_texto - 0.15, diapositiva.pagina, diapositiva.titulo,
            )
        else:
            self._insertar_figura(
                slide, figura, self.margen + ancho_texto + 0.35, y, ancho - ancho_texto - 0.35,
                alto, diapositiva.pagina, diapositiva.titulo,
            )

    def _texto_sobre(self, slide, puntos: Sequence[Punto], y: float, alto: float) -> tuple[float, float]:
        """Puntos breves encima de un bloque. Devuelve dónde empieza este y su alto."""
        if not puntos:
            return y, alto
        ancho = self.ancho - 2 * self.margen
        tamano = min(18, self.p.tam("cuerpo"))
        alto_texto = min(alto * 0.4, self._alto_texto(puntos, ancho, tamano) + 0.05)
        marco = self._caja(slide, self.margen, y, ancho, alto_texto)
        tamano = min(tamano, self._tamano_cuerpo(puntos, ancho, alto_texto / 0.94))
        self._cuerpo(marco, puntos, ancho, alto_texto, tamano=tamano)
        return y + alto_texto + 0.15, alto - alto_texto - 0.15

    def _con_codigo(self, slide, diapositiva: Diapositiva, y: float, alto: float) -> None:
        """Panel con el listado; los puntos, al lado si el código es estrecho."""
        ancho = self.ancho - 2 * self.margen
        lineas = diapositiva.codigo.split("\n")
        largo = max(map(len, lineas))
        x = self.margen
        if len(diapositiva.puntos) >= 2 and largo <= 52 and len(lineas) >= 7:
            ancho_texto = ancho * 0.36
            marco = self._caja(slide, x, y, ancho_texto, alto)
            self._cuerpo(
                marco, diapositiva.puntos, ancho_texto, alto,
                tamano=min(self.p.tam("cuerpo"), self._tamano_cuerpo(diapositiva.puntos, ancho_texto, alto)),
            )
            x, ancho = x + ancho_texto + 0.3, ancho - ancho_texto - 0.3
        else:
            y, alto = self._texto_sobre(slide, diapositiva.puntos, y, alto)

        # Una letra monoespaciada mide unos 0,6 de ancho y 1,2 de alto por punto.
        cabe_ancho = (ancho - 0.4) * 72 / (max(1, largo) * 0.6)
        cabe_alto = (alto - 0.3) * 72 / (len(lineas) * 1.2)
        tamano = int(max(9.0, min(22.0, cabe_ancho, cabe_alto)))
        alto = min(alto, len(lineas) * tamano * 1.2 / 72 + 0.4)

        fondo = self.p.color("tarjeta")
        self._rectangulo(slide, x, y, ancho, alto, fondo)
        self._rectangulo(slide, x, y, 0.06, alto, self.p.color("acento"))
        marco = self._caja(slide, x + 0.22, y + 0.15, ancho - 0.34, alto - 0.3)
        claro = luminancia(fondo) >= 0.5
        colores = {
            "": self.p.color("texto"),
            "clave": "0B5CAD" if claro else "7CC0FF",
            "cadena": "9A3412" if claro else "F4B183",
            "comentario": "2F7D32" if claro else "93C98E",
            "numero": "6D28D9" if claro else "C4A7FF",
        }
        fuente = str(self.p.datos.get("tipografia", {}).get("codigo") or FUENTE_CODIGO)
        for i, linea in enumerate(lineas):
            parrafo = marco.paragraphs[0] if i == 0 else marco.add_paragraph()
            parrafo.line_spacing = 1.0
            for texto, clase in colorear(linea, diapositiva.lenguaje):
                tramo = parrafo.add_run()
                tramo.text = texto
                tramo.font.size = Pt(tamano)
                tramo.font.name = fuente
                tramo.font.color.rgb = rgb(colores[clase])
                tramo.font._rPr.set("noProof", "1")  # sin subrayados del corrector
            if not linea:
                parrafo.font.size = Pt(tamano)

    def _con_tabla(self, slide, diapositiva: Diapositiva, y: float, alto: float) -> None:
        """Tabla de PowerPoint, editable, con la cabecera destacada."""
        y, alto = self._texto_sobre(slide, diapositiva.puntos, y, alto)
        filas = diapositiva.tabla
        columnas = len(filas[0])
        ancho = self.ancho - 2 * self.margen
        pesos = [min(40, max(5, max(len(f[c]) for f in filas))) for c in range(columnas)]
        anchos = [ancho * p / sum(pesos) for p in pesos]

        def altos(tamano: int) -> list[float]:
            return [
                max(
                    math.ceil(max(1, len(c)) / max(3, int((w - 0.16) * 72 / (tamano * 0.52))))
                    for c, w in zip(fila, anchos, strict=True)
                )
                * tamano * 1.2 / 72 + 0.14
                for fila in filas
            ]

        tamano = next((s for s in range(20, 10, -1) if sum(altos(s)) <= alto), 10)
        por_fila = altos(tamano)
        # Una tabla corta gana altura de fila para no quedar como una tira.
        sobra = max(0.0, min(0.22, (alto * 0.8 - sum(por_fila)) / len(filas)))
        por_fila = [h + sobra for h in por_fila]
        forma = slide.shapes.add_table(
            len(filas), columnas, Inches(self.margen), Inches(y), Inches(ancho),
            Inches(min(alto, sum(por_fila))),
        )
        tabla = forma.table
        for c, w in enumerate(anchos):
            tabla.columns[c].width = Inches(w)
        for f, fila in enumerate(filas):
            tabla.rows[f].height = Inches(por_fila[f])
            fondo = (
                self.p.color("principal") if f == 0
                else self.p.color("tarjeta") if f % 2 == 0 else self.p.color("fondo")
            )
            tinta = (
                ("FFFFFF" if luminancia(fondo) < 0.55 else "1A1A1A") if f == 0 else self.p.color("texto")
            )
            for c, texto in enumerate(fila):
                celda = tabla.cell(f, c)
                celda.fill.solid()
                celda.fill.fore_color.rgb = rgb(fondo)
                celda.vertical_anchor = MSO_ANCHOR.MIDDLE
                celda.margin_left = celda.margin_right = Inches(0.08)
                celda.margin_top = celda.margin_bottom = Inches(0.04)
                celda.text_frame.word_wrap = True
                self._escribir(
                    celda.text_frame.paragraphs[0], texto, tamano=tamano, color=tinta,
                    fuente=self.p.fuente("cuerpo"), negrita=f == 0,
                )

    def dos_columnas(self, diapositiva: Diapositiva) -> None:
        """Comparación en dos columnas (encabezados en «subtitulo», separados por |)."""
        self.numero += 1
        slide = self._lienzo()
        y = self._titulo(slide, diapositiva.titulo, kicker=diapositiva.seccion)
        alto_banda = self._banda(slide, diapositiva.remate)
        alto_cuerpo = self.alto - y - 0.75 - alto_banda
        ancho = (self.ancho - 2 * self.margen - 0.5) / 2
        encabezados = [h.strip() for h in diapositiva.subtitulo.split("|")] if diapositiva.subtitulo else []
        solido = self.p.estilo("encabezado_columna") == "solido"

        izquierda = [p for p in diapositiva.puntos if p.columna == 0]
        derecha = [p for p in diapositiva.puntos if p.columna == 1]
        if not derecha:
            # El modelo no ha repartido los puntos: los dividimos por la mitad.
            mitad = math.ceil(len(izquierda) / 2)
            izquierda, derecha = izquierda[:mitad], izquierda[mitad:]

        for columna, puntos in enumerate((izquierda, derecha)):
            if not puntos:
                continue
            x = self.margen + columna * (ancho + 0.5)
            if self.p.estilo("tarjetas_columnas"):
                self._rectangulo(slide, x, y, ancho, alto_cuerpo, self.p.color("tarjeta"))
            relleno = 0.22 if self.p.estilo("tarjetas_columnas") else 0.0
            desplazamiento = relleno
            if columna < len(encabezados) and encabezados[columna]:
                self._rectangulo(
                    slide,
                    x + relleno,
                    y + relleno,
                    ancho - 2 * relleno,
                    0.46,
                    self.p.color("acento") if solido else aclarar(self.p.color("principal"), 0.88),
                )
                marco_h = self._caja(
                    slide, x + relleno + 0.16, y + relleno + 0.06, ancho - 2 * relleno - 0.32, 0.34,
                    anclaje=MSO_ANCHOR.MIDDLE,
                )
                self._escribir(
                    marco_h.paragraphs[0],
                    encabezados[columna],
                    tamano=14,
                    color="FFFFFF" if solido else self.p.color("principal"),
                    fuente=self.p.fuente("titulos"),
                    negrita=True,
                    alineacion=PP_ALIGN.CENTER if solido else PP_ALIGN.LEFT,
                )
                desplazamiento = relleno + 0.66
            marco = self._caja(
                slide,
                x + relleno,
                y + desplazamiento,
                ancho - 2 * relleno,
                alto_cuerpo - desplazamiento - relleno,
            )
            self._cuerpo(marco, puntos, ancho - 2 * relleno, alto_cuerpo - desplazamiento - relleno)
        self._pie(slide)
        self._notas(slide, diapositiva.notas)

    def cita(self, diapositiva: Diapositiva) -> None:
        """Idea o definición destacada, centrada sobre un panel de color."""
        self.numero += 1
        slide = self._lienzo(self.p.color("tarjeta"))
        self._rectangulo(slide, self.margen, 2.1, 0.075, 3.0, self.p.color("acento"))

        texto = diapositiva.puntos[0].texto if diapositiva.puntos else diapositiva.titulo
        x = self.margen + 0.5
        marco = self._caja(slide, x, 2.1, self.ancho - x - self.margen, 3.0, anclaje=MSO_ANCHOR.MIDDLE)
        if diapositiva.titulo and diapositiva.puntos:
            self._escribir(
                marco.paragraphs[0],
                diapositiva.titulo.upper(),
                tamano=self.p.tam("kicker") + 2,
                color=self.p.color("acento"),
                fuente=self.p.fuente("titulos"),
                negrita=True,
                espacio_despues=10,
            )
            parrafo = marco.add_paragraph()
        else:
            parrafo = marco.paragraphs[0]
        base = self.p.tam("cita")
        self._escribir(
            parrafo,
            texto,
            tamano=base if len(texto) <= 120 else max(18, base - 6),
            color=self.p.color("principal"),
            fuente=self.p.fuente("titulos"),
            cursiva=True,
            interlineado=1.15,
        )
        if diapositiva.subtitulo:
            self._escribir(
                marco.add_paragraph(),
                f"— {diapositiva.subtitulo}",
                tamano=13,
                color=self.p.color("texto_suave"),
                fuente=self.p.fuente("cuerpo"),
                espacio_antes=14,
            )
        self._pie(slide)
        self._notas(slide, diapositiva.notas)

    def cierre(self, titulo: str, puntos: Sequence[str]) -> None:
        """Diapositiva final con las ideas para recordar y la leyenda de autoría."""
        if not puntos:
            return
        self.numero += 1
        oscuro = bool(self.p.estilo("cierre_oscuro"))
        slide = self._lienzo(self.p.color("principal") if oscuro else None)

        if oscuro:
            self._rectangulo(slide, 0, self.alto - 0.14, self.ancho, 0.14, self.p.color("acento"))
            y = 1.1
            marco_t = self._caja(slide, self.margen, y, self.ancho - 2 * self.margen, 1.0)
            self._escribir(
                marco_t.paragraphs[0],
                titulo,
                tamano=self.p.tam("titulo"),
                color="FFFFFF",
                fuente=self.p.fuente("titulos"),
                negrita=True,
            )
            y += 1.15
        else:
            y = self._titulo(slide, titulo)

        marco = self._caja(slide, self.margen, y, self.ancho - 2 * self.margen, self.alto - y - 1.3)
        self._cuerpo(
            marco, [Punto(texto=p) for p in puntos], self.ancho - 2 * self.margen,
            self.alto - y - 1.3, oscuro=oscuro,
        )

        marco_pie = self._caja(slide, self.margen, self.alto - 1.15, self.ancho - 2 * self.margen, 0.5)
        self._escribir(
            marco_pie.paragraphs[0],
            f"{AUTORIA['nombre']} · {AUTORIA['email']}",
            tamano=12,
            color="FFFFFF" if oscuro else self.p.color("texto"),
            fuente=self.p.fuente("cuerpo"),
            negrita=True,
        )
        self._escribir(
            marco_pie.add_paragraph(),
            AUTORIA["leyenda"],
            tamano=10,
            color=self.p.color("sobre_oscuro") if oscuro else self.p.color("texto_suave"),
            fuente=self.p.fuente("cuerpo"),
            cursiva=True,
            espacio_antes=3,
        )
        self._pie(slide, oscuro=oscuro)

    def _insertar_figura(
        self,
        slide,
        datos: bytes,
        x: float,
        y: float,
        ancho: float,
        alto: float,
        pagina: int = 0,
        titulo: str = "",
    ) -> None:
        """
        Coloca una imagen dentro del hueco dado, conservando su proporción.

        Lleva texto alternativo: el rótulo que tenía en el PDF o, si no, el `titulo`
        de la diapositiva.
        """
        alternativo = texto_alternativo(datos, titulo)
        proporcion = _proporcion(datos)
        ancho_final = min(ancho, alto / proporcion) if proporcion else ancho
        alto_final = ancho_final * proporcion
        izquierda = x + (ancho - ancho_final) / 2
        arriba = y + (alto - alto_final) / 2

        self.figuras_puestas += 1
        if self.cfg.figuras_hueco:
            self._hueco_de_figura(slide, izquierda, arriba, ancho_final, alto_final, pagina)
            return
        svg = svg_de_figura(datos) if self.cfg.figuras_vectoriales else None
        # Un esquema de trazo negro y fondo transparente no se vería en un fondo oscuro.
        if luminancia(self.p.color("fondo")) < 0.5:
            datos = _aplanar(datos)
        try:
            imagen = slide.shapes.add_picture(
                io.BytesIO(datos),
                Inches(izquierda),
                Inches(arriba),
                width=Inches(ancho_final),
            )
        except Exception as exc:  # noqa: BLE001 - imagen que python-pptx no acepta
            log.debug("No he podido insertar una figura: %s", exc, exc_info=True)
            return
        imagen._element.nvPicPr.cNvPr.set("descr", alternativo)
        if svg:
            self._adjuntar_svg(slide, imagen, svg)

    def _adjuntar_svg(self, slide, imagen, svg: bytes) -> None:
        """
        Añade a una imagen su versión vectorial (SVG), conservando el PNG.

        PowerPoint 2019/365 guarda así los SVG: la imagen es un PNG normal (la
        alternativa que ven las versiones antiguas, Keynote o LibreOffice) y
        dentro de `a:blip` una extensión `asvg:svgBlip` apunta al fichero SVG.
        Con «Convertir en forma» el dibujo se puede editar trazo a trazo.
        Si algo falla, la figura se queda como PNG, que es lo que había.
        """
        try:
            paquete = slide.part.package
            nombre = paquete.next_partname("/ppt/media/svg%d.svg")
            parte = Part(nombre, "image/svg+xml", paquete, svg)
            relacion = slide.part.relate_to(parte, RT.IMAGE)
            blip = imagen._element.blipFill.find(qn("a:blip"))
            lista = OxmlElement("a:extLst")
            extension = OxmlElement("a:ext")
            extension.set("uri", "{96DAC541-7B7A-43D3-8B79-37D633B846F1}")
            svg_blip = etree.SubElement(
                extension,
                "{http://schemas.microsoft.com/office/drawing/2016/SVG/main}svgBlip",
                nsmap={"asvg": "http://schemas.microsoft.com/office/drawing/2016/SVG/main"},
            )
            svg_blip.set(qn("r:embed"), relacion)
            lista.append(extension)
            blip.append(lista)
            self.figuras_svg += 1
        except Exception as exc:  # noqa: BLE001 - la figura se queda como PNG
            log.debug("No he podido adjuntar el SVG de una figura: %s", exc, exc_info=True)

    def _hueco_de_figura(
        self, slide, x: float, y: float, ancho: float, alto: float, pagina: int
    ) -> None:
        """
        Marco vacío con la forma y el sitio que tendría la figura.

        Para quien prefiere pegar la imagen a mano —porque la quiere en mejor
        calidad, porque la va a rehacer o porque no quiere copiar la del PDF—,
        pero sin perder la maqueta: el hueco ya tiene la proporción correcta y
        dice de qué página sale.
        """
        forma = slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(ancho), Inches(alto)
        )
        forma.fill.solid()
        forma.fill.fore_color.rgb = rgb(self.p.color("tarjeta"))
        forma.line.color.rgb = rgb(self.p.color("acento"))
        forma.line.width = Pt(1.25)
        forma.line.dash_style = MSO_LINE.DASH
        forma.shadow.inherit = False

        marco = forma.text_frame
        marco.word_wrap = True
        marco.vertical_anchor = MSO_ANCHOR.MIDDLE
        self._escribir(
            marco.paragraphs[0],
            f"Figura · página {pagina}" if pagina else "Figura",
            tamano=max(10, self.p.tam("pie") + 2),
            color=self.p.color("texto_suave"),
            fuente=self.p.fuente("cuerpo"),
            alineacion=PP_ALIGN.CENTER,
        )

    # ── Montaje y guardado ──────────────────────────────────────────────────

    def construir(self, guion: Guion) -> None:
        """Monta la presentación completa a partir del guion."""
        self.titulo_presentacion = guion.titulo
        self.portada(guion)
        if self.cfg.indice:
            self.indice(guion.indice)

        orden_seccion = 0
        # Miniaturas de las figuras ya colocadas: si dos diapositivas salen de la
        # misma página, la segunda recibe la siguiente figura, no la misma.
        usadas: set[tuple[int, bytes]] = set()
        repartos = Counter(d.pagina for d in guion.diapositivas if pide_figura(d))
        asignadas: dict[int, set[int]] = {}
        for d in guion.diapositivas:
            if d.figura:
                asignadas.setdefault(d.pagina, set()).add(d.figura)
        for diapositiva in guion.diapositivas:
            figura = None
            if (
                self.cfg.figuras
                and self.cfg.pdf
                and diapositiva.pagina
                and not diapositiva.sin_figura
                and diapositiva.tipo == "contenido"
                and not (diapositiva.codigo or diapositiva.tabla)
            ):
                figura = imagen_de_pagina(
                    self.cfg.pdf,
                    diapositiva.pagina,
                    self.cfg.contrasena,
                    usadas,
                    # La que otra diapositiva tiene asignada no se reparte.
                    self.cfg.figuras_excluidas
                    | (set() if diapositiva.figura else asignadas.get(diapositiva.pagina, set())),
                    diapositiva.figura or self.cfg.figuras_elegidas.get(diapositiva.pagina),
                    diapositiva.figura_propia
                    or self.cfg.figuras_propias.get(diapositiva.pagina, ""),
                    diapositiva.recorte,
                    vectorial=self.cfg.figuras_vectoriales and not self.cfg.figuras_hueco,
                    reparto=repartos[diapositiva.pagina],
                )
            if diapositiva.tipo == "seccion":
                orden_seccion += 1
                self.seccion(diapositiva, orden_seccion)
            elif diapositiva.tipo == "dos_columnas":
                self.dos_columnas(diapositiva)
            elif diapositiva.tipo == "cita":
                self.cita(diapositiva)
            else:
                self.contenido(diapositiva, figura)

        if self.cfg.cierre:
            self.cierre(guion.cierre_titulo, guion.cierre_puntos)

        self.fuera = informar_de_lo_que_falta(guion.diapositivas, self.cfg, usadas)

        if self.cfg.figuras:
            que = "hueco(s) de figura" if self.cfg.figuras_hueco else "figura(s) del PDF"
            if self.figuras_puestas:
                vectoriales = f" ({self.figuras_svg} también como SVG)" if self.figuras_svg else ""
                log.info("   %d %s en las diapositivas%s", self.figuras_puestas, que, vectoriales)
            elif usadas:
                log.info(
                    "   Se han encontrado %d figura(s), pero ninguna diapositiva de contenido "
                    "venía de esas páginas",
                    len(usadas),
                )
            else:
                log.info("   Sin figuras aprovechables en las páginas de origen")

    def _aplicar_idioma(self) -> int:
        """
        Escribe el idioma elegido en todos los textos de la presentación.

        Pone `lang` en cada tramo de las diapositivas y de sus notas, en el idioma
        del documento (`dc:language`) y en las etiquetas heredadas del patrón de
        notas. Sin esto PowerPoint toma el de la instalación, casi siempre inglés,
        y subraya en rojo un texto bien escrito. Devuelve cuántos tramos ha
        etiquetado.
        """
        if not self.lang:
            return 0
        pres = self.presentacion

        def etiquetar(raiz: Any) -> int:
            hechos = 0
            for tramo in raiz.iter(qn("a:r"), qn("a:br"), qn("a:fld")):
                rpr = tramo.find(qn("a:rPr"))
                if rpr is None:  # el rPr va siempre el primero
                    rpr = OxmlElement("a:rPr")
                    tramo.insert(0, rpr)
                rpr.set("lang", self.lang)
                hechos += 1
            for fin in raiz.iter(qn("a:endParaRPr")):
                fin.set("lang", self.lang)
            return hechos

        total = 0
        for diapositiva in pres.slides:
            total += etiquetar(diapositiva._element)
            if diapositiva.has_notes_slide:
                total += etiquetar(diapositiva.notes_slide._element)

        # El patrón de notas viene con «en-US» en sus párrafos vacíos y en la
        # fecha: se cambia solo si ya existe (acceder a él lo crearía).
        if any(r.reltype == RT.NOTES_MASTER for r in pres.part.rels.values()):
            for el in pres.notes_master._element.iter(
                qn("a:rPr"), qn("a:endParaRPr"), qn("a:defRPr")
            ):
                if el.get("lang"):
                    el.set("lang", self.lang)

        pres.core_properties.language = self.lang
        return total

    def guardar(self, ruta: Path) -> Path:
        """Guarda el .pptx, sin sobrescribir uno existente."""
        destino = ruta_libre(ruta)
        try:
            self._aplicar_idioma()
        except Exception as exc:  # noqa: BLE001 - mejor sin etiquetas que sin fichero
            log.warning("⚠ No he podido marcar el idioma de los textos (%s).", exc)
        try:
            destino.parent.mkdir(parents=True, exist_ok=True)
            self.presentacion.save(str(destino))
        except PermissionError as exc:
            raise ErrorDeUso(
                f"No puedo escribir «{destino.name}»: ciérralo si lo tienes abierto en PowerPoint."
            ) from exc
        except OSError as exc:
            raise ErrorDeUso(f"No puedo escribir «{destino}»: {exc}") from exc
        return destino


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 7 bis. PDF QUE VIENE DE UN POWERPOINT: COPIA DIAPOSITIVA A DIAPOSITIVA    ║
# ╚═══════════════════════════════════════════════════════════════════════════╝
#
# Si el PDF ya es una presentación exportada, no hay nada que resumir: cada
# página se rehace como una diapositiva, sin llamar a la API. El texto va en
# cuadros editables en su sitio; las tablas, como tablas; y todo lo dibujado
# (fotos, esquemas, fondos, fórmulas) como imágenes, renderizadas de una copia
# de la página a la que antes se le ha quitado el texto ya convertido.

_VINETAS: Final[str] = "•◦▪▫‣–—-●○■□◆◇➢➤➔→⚫✓✔·"
_FUENTE_FORMULA: Final[re.Pattern[str]] = re.compile(
    r"math|mtextra|cmmi|cmsy|cmex|msam|msbm|euclid", re.IGNORECASE
)
_FUENTES_CONOCIDAS: Final[dict[str, str]] = {
    "arial": "Arial", "arialnarrow": "Arial Narrow", "calibri": "Calibri",
    "calibrilight": "Calibri Light", "timesnewroman": "Times New Roman", "times": "Times New Roman",
    "couriernew": "Courier New", "courier": "Courier New", "segoeui": "Segoe UI",
    "centurygothic": "Century Gothic", "trebuchet": "Trebuchet MS", "trebuchetms": "Trebuchet MS",
    "gillsans": "Gill Sans MT", "helvetica": "Arial", "aptos": "Aptos",
}


@dataclass(slots=True)
class ResultadoCopia:
    """Lo que ha salido de copiar un PDF que venía de un PowerPoint."""

    salida: Path
    diapositivas: int
    imagenes: int
    ecuaciones: int = 0  # las que han salido como ecuación editable


@dataclass(slots=True)
class _Fila:
    """Un renglón: sus trozos de izquierda a derecha."""

    trozos: list[dict[str, Any]]
    x0: float
    x1: float
    y0: float
    y1: float
    base: float
    tamano: float
    suelta: bool = False  # renglón junto a una ecuación en línea: no se junta con otros


def _familia(fuente: str) -> str:
    """«ABCDEF+TimesNewRomanPS-BoldMT» → «Times New Roman»."""
    nombre = re.split(r"[-,]", fuente.split("+")[-1])[0]
    nombre = re.sub(r"(PSMT|MT|PS)$", "", nombre) or "Calibri"
    return _FUENTES_CONOCIDAS.get(nombre.lower(), re.sub(r"(?<=[a-z])(?=[A-Z])", " ", nombre))


def _es_vineta(trozo: dict[str, Any]) -> bool:
    texto = trozo["text"].strip()
    simbolo = bool(re.search(r"wingdings|symbol", str(trozo["font"]), re.IGNORECASE))
    return len(texto) == 1 and (texto in _VINETAS or simbolo)


def _sin_control(texto: str) -> str:
    return re.sub(r"[\x00-\x08\x0b-\x1f￾￿]", "", texto.replace("\t", " "))


def _dentro(caja: Sequence[float], zona: Sequence[float]) -> bool:
    x, y = (caja[0] + caja[2]) / 2, (caja[1] + caja[3]) / 2
    return zona[0] <= x <= zona[2] and zona[1] <= y <= zona[3]


_FUNCIONES_MATEMATICAS: Final[frozenset[str]] = frozenset(
    {"sen", "sin", "cos", "tan", "tg", "log", "ln", "exp", "min", "max", "lim", "det", "arg", "sup", "inf", "mod"}
)


def _es_prosa(texto: str) -> bool:
    """¿Hay alguna palabra de verdad (tres letras o más, que no sea «sen», «log»…)?"""
    return any(p.lower() not in _FUNCIONES_MATEMATICAS for p in re.findall(r"[^\W\d_]{3,}", texto))


def _ecuaciones_en_linea(trozos: Sequence[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """
    Tramos de una línea de texto que son fórmula: spans de fuente matemática
    seguidos (con, entre ellos, signos o letras sueltas como «(» o «=»).

    Devuelve la lista de tramos; cada uno es la lista de sus spans. Los signos
    sueltos de los extremos se quedan como texto.
    """
    tramos: list[list[dict[str, Any]]] = []
    actual: list[dict[str, Any]] = []
    for s in trozos:
        es_formula = bool(_FUENTE_FORMULA.search(str(s["font"])))
        suelto = not es_formula and len(s["text"].strip()) <= 3 and not _es_prosa(s["text"])
        if es_formula or (suelto and actual):
            actual.append(s)
        else:
            if actual:
                tramos.append(actual)
            actual = []
    if actual:
        tramos.append(actual)
    resultado = []
    for tramo in tramos:
        while tramo and not _FUENTE_FORMULA.search(str(tramo[-1]["font"])):
            tramo = tramo[:-1]
        if tramo:
            resultado.append(tramo)
    return resultado


def _renglones(
    pagina: Any, excluidas: Sequence[Caja]
) -> tuple[list[_Fila], list[Caja], list[tuple[Caja, float]]]:
    """
    Renglones que pasan a texto, cajas de lo escrito que se queda en imagen y,
    aparte, las cajas de las fórmulas con el tamaño de su letra (candidatas a
    ecuación editable; si no se convierten, se quedan en imagen).

    Una línea que es toda fórmula se queda entera como imagen. Una línea con
    texto y fórmulas dentro («para que el orden de E(z⁻¹) sea mínimo…») pasa a
    texto editable, y solo cada fórmula se queda como imagen, en su sitio: en
    una diapositiva no se puede meter una imagen dentro de una frase, así que
    el texto se parte en trozos con la ecuación en el hueco.
    """
    convertibles: list[dict[str, Any]] = []
    como_imagen: list[Caja] = []
    formulas: list[tuple[Caja, float]] = []
    cortes: list[Caja] = []  # fórmulas en línea: el texto no puede cruzarlas
    mixtas: set[int] = set()  # spans de líneas con fórmula en línea
    for bloque in pagina.get_text("dict").get("blocks", []):
        for linea in bloque.get("lines", []):
            trozos = [s for s in linea.get("spans", []) if s.get("text", "").strip()]
            if not trozos:
                continue
            girada = abs(linea.get("dir", (1, 0))[1]) > 0.02
            formula = any(_FUENTE_FORMULA.search(str(s["font"])) for s in trozos)
            ilegible = any("�" in s["text"] for s in trozos)
            if formula and not girada and not ilegible:
                texto_normal = " ".join(s["text"] for s in trozos if not _FUENTE_FORMULA.search(str(s["font"])))
                if _es_prosa(texto_normal):
                    tramos = _ecuaciones_en_linea(trozos)
                    en_formula = {id(s) for tramo in tramos for s in tramo}
                    for tramo in tramos:
                        caja = (
                            min(s["bbox"][0] for s in tramo), min(s["bbox"][1] for s in tramo),
                            max(s["bbox"][2] for s in tramo), max(s["bbox"][3] for s in tramo),
                        )
                        formulas.append((caja, float(max(x["size"] for x in tramo))))
                        cortes.append(caja)
                    texto = [s for s in trozos if id(s) not in en_formula]
                    mixtas.update(id(s) for s in texto)
                    convertibles.extend(s for s in texto if not any(_dentro(s["bbox"], z) for z in excluidas))
                    continue
            if formula and not girada and not ilegible:
                formulas.append((tuple(linea["bbox"]), float(max(x["size"] for x in trozos))))
                continue
            if girada or formula or ilegible:
                como_imagen.append(tuple(linea["bbox"]))
                continue
            convertibles.extend(s for s in trozos if not any(_dentro(s["bbox"], z) for z in excluidas))

    convertibles.sort(key=lambda s: (s["origin"][1], s["origin"][0]))
    grupos: list[list[dict[str, Any]]] = []
    for trozo in convertibles:
        if grupos and abs(trozo["origin"][1] - grupos[-1][0]["origin"][1]) <= 0.3 * trozo["size"]:
            grupos[-1].append(trozo)
        else:
            grupos.append([trozo])

    filas: list[_Fila] = []
    for grupo in grupos:
        grupo.sort(key=lambda s: s["bbox"][0])
        tramos = [[grupo[0]]]
        for trozo in grupo[1:]:
            previo = tramos[-1][-1]
            hueco = trozo["bbox"][0] - previo["bbox"][2]
            # Un hueco grande separa columnas; tras una viñeta es la sangría.
            cruza = any(
                c[0] >= previo["bbox"][2] - 1 and c[2] <= trozo["bbox"][0] + 1
                and min(c[3], trozo["bbox"][3]) - max(c[1], trozo["bbox"][1]) > 0
                for c in cortes
            )
            if (hueco > 2.5 * trozo["size"] or cruza) and not (len(tramos[-1]) == 1 and _es_vineta(previo)):
                tramos.append([trozo])
            else:
                tramos[-1].append(trozo)
        for tramo in tramos:
            principal = max(tramo, key=lambda s: len(s["text"]))
            filas.append(
                _Fila(
                    tramo,
                    min(s["bbox"][0] for s in tramo),
                    max(s["bbox"][2] for s in tramo),
                    min(s["bbox"][1] for s in tramo),
                    max(s["bbox"][3] for s in tramo),
                    float(principal["origin"][1]),
                    float(principal["size"]),
                    any(id(s) in mixtas for s in tramo),
                )
            )
    return filas, como_imagen, formulas


def _cuadros(filas: Sequence[_Fila]) -> list[list[_Fila]]:
    """Reúne en un mismo cuadro los renglones seguidos y alineados."""
    cuadros: list[list[_Fila]] = []
    for fila in sorted(filas, key=lambda f: (f.base, f.x0)):
        for cuadro in cuadros:
            ultima, izquierda = cuadro[-1], min(f.x0 for f in cuadro)
            if fila.suelta or ultima.suelta:
                continue
            salto = fila.base - ultima.base
            alineada = -2 <= fila.x0 - izquierda <= 5 * fila.tamano or abs(
                (fila.x0 + fila.x1) - (ultima.x0 + ultima.x1)
            ) < 4
            if (
                0 < salto <= 2.1 * max(fila.tamano, ultima.tamano)
                and 0.74 <= fila.tamano / ultima.tamano <= 1.35
                and alineada
                and fila.x0 < max(f.x1 for f in cuadro)
            ):
                cuadro.append(fila)
                break
        else:
            cuadros.append([fila])
    return cuadros


def _sangria_de(fila: _Fila) -> tuple[str, float, list[dict[str, Any]]]:
    """(viñeta o número, dónde empieza el texto, trozos sin la viñeta)."""
    primero = fila.trozos[0]
    texto = primero["text"].strip()
    if len(fila.trozos) > 1 and (_es_vineta(primero) or re.fullmatch(r"\d{1,2}[.)]", texto)):
        resto = fila.trozos[1:]
        return texto, float(resto[0]["bbox"][0]), resto
    unida = re.match(r"(\s*)([•◦▪▫‣–●■➢✓])\s+", primero["text"])
    if unida:
        corto = {**primero, "text": primero["text"][unida.end() :]}
        # Los espacios de delante son la sangría del nivel.
        marca_x = fila.x0 + len(unida.group(1)) * fila.tamano * 0.25
        fila.x0 = marca_x
        return unida.group(2), marca_x + fila.tamano * 0.8, [corto, *fila.trozos[1:]]
    return "", fila.x0, fila.trozos


def _parrafos_de(cuadro: Sequence[_Fila]) -> list[dict[str, Any]]:
    """Une los renglones cortados por el ancho; cada viñeta abre un párrafo."""
    derecha = max(f.x1 for f in cuadro)
    parrafos: list[dict[str, Any]] = []
    for fila in cuadro:
        marca, x_texto, trozos = _sangria_de(fila)
        previo = parrafos[-1] if parrafos else None
        if previo is not None and not marca:
            ultima: _Fila = previo["filas"][-1]
            palabra = trozos[0]["text"].split()[0] if trozos[0]["text"].split() else ""
            ancho_palabra = len(palabra) * fila.tamano * 0.5
            # La continuación empieza bajo el texto o, sin sangría francesa, bajo la viñeta.
            encaja = abs(x_texto - previo["x_texto"]) < 3 or (
                bool(previo["marca"]) and previo["x"] - 3 <= x_texto <= previo["x_texto"] + fila.tamano
            )
            seguida = (
                encaja
                and abs(fila.tamano - ultima.tamano) < 1
                and ultima.x1 + ancho_palabra >= derecha - fila.tamano
            )
            if seguida:
                previo["filas"].append(fila)
                previo["lineas"].append(trozos)
                continue
        parrafos.append(
            {"marca": marca, "x": fila.x0, "x_texto": x_texto, "filas": [fila], "lineas": [trozos]}
        )
    return parrafos


def _vineta_xml(parrafo: Any, marca: str, sangria: float, retroceso: float, fuente: str) -> None:
    """Viñeta o numeración de PowerPoint, con su sangría francesa."""
    ppr = parrafo._p.get_or_add_pPr()
    ppr.set("marL", str(int(Pt(sangria))))
    ppr.set("indent", str(int(-Pt(retroceso))))
    if not marca:
        return
    numero = re.fullmatch(r"(\d{1,2})([.)])", marca)
    if numero:
        auto = etree.SubElement(ppr, qn("a:buAutoNum"))
        auto.set("type", "arabicPeriod" if numero.group(2) == "." else "arabicParenR")
        auto.set("startAt", numero.group(1))
        return
    # Las viñetas de Wingdings llegan como códigos privados que otra letra no tiene.
    etree.SubElement(ppr, qn("a:buFont")).set("typeface", "Arial")
    etree.SubElement(ppr, qn("a:buChar")).set("char", "•" if marca >= "" or marca < "·" else marca)


def _escribir_tramo(
    parrafo: Any, trozo: dict[str, Any], texto: str, escala: float, enlaces: Sequence[tuple[Caja, str]]
) -> None:
    if not texto:
        return
    tramo = parrafo.add_run()
    tramo.text = texto
    letra = tramo.font
    letra.size = Pt(max(1.0, round(float(trozo["size"]) * escala * 2) / 2))
    fuente, marcas = str(trozo["font"]), int(trozo.get("flags", 0))
    letra.name = _familia(fuente)
    letra.bold = bool(marcas & 16) or "bold" in fuente.lower()
    letra.italic = bool(marcas & 2) or bool(re.search(r"italic|oblique", fuente, re.IGNORECASE))
    letra.color.rgb = rgb(f"{int(trozo.get('color', 0)) & 0xFFFFFF:06X}")
    if marcas & 1:
        letra._rPr.set("baseline", "30000")
    for caja, destino in enlaces:
        if _dentro(trozo["bbox"], caja):
            tramo.hyperlink.address = destino
            break


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 7 ter. ECUACIONES EDITABLES                                               ║
# ╚═══════════════════════════════════════════════════════════════════════════╝
#
# Con `ecuaciones_editables`, cada fórmula que la copia habría dejado como
# imagen se manda al modelo (que la lee como imagen y la escribe en LaTeX), el
# LaTeX se pasa a MathML y de ahí a OMML, que es el formato de las ecuaciones de
# PowerPoint, y se coloca en su sitio como una ecuación de verdad.
#
# PowerPoint guarda las ecuaciones dentro de `mc:AlternateContent`: la rama
# `a14` lleva la ecuación y la rama de reserva, para los programas que no la
# entienden (Keynote, Google Slides, LibreOffice), lleva su imagen. Así ninguna
# versión pierde la fórmula. Si una ecuación no se puede leer o convertir, se
# queda como imagen, como antes.

NS_MATE: Final[str] = "http://schemas.openxmlformats.org/officeDocument/2006/math"
NS_DML: Final[str] = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_A14: Final[str] = "http://schemas.microsoft.com/office/drawing/2010/main"
NS_MC: Final[str] = "http://schemas.openxmlformats.org/markup-compatibility/2006"
ECUACIONES_POR_LLAMADA: Final[int] = 12
ECUACIONES_DPI: Final[int] = 250
ECUACIONES_ANCHO_MAXIMO: Final[int] = 1400  # píxeles de la imagen que viaja al modelo
ESQUEMA_ECUACIONES: Final[dict[str, Any]] = {
    "type": "object",
    "properties": {
        "ecuaciones": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "latex": {"type": "string"},
                    "legible": {"type": "boolean"},
                },
                "required": ["id", "latex", "legible"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["ecuaciones"],
    "additionalProperties": False,
}
PROMPT_ECUACIONES: Final[str] = """\
Eres un transcriptor de ecuaciones. Recibes imágenes recortadas de fórmulas de
un documento técnico y devuelves cada una escrita en LaTeX.

Reglas:
1. Transcribe exactamente lo que se ve: ni simplifiques, ni resuelvas, ni completes.
2. Sin delimitadores (nada de $, \\[ ni \\( ) y sin \\displaystyle, \\label, \\tag, \\nonumber
   ni entornos align o equation. Una sola línea de LaTeX por ecuación; si la imagen tiene
   varias líneas, usa una matriz (\\begin{matrix}…\\end{matrix}) solo si de verdad lo es.
3. Usa órdenes básicas: \\frac, \\sqrt, ^, _, \\sum, \\int, \\prod, \\lim, letras
   griegas, \\left y \\right, \\cdot, \\times, \\pm, \\leq, \\geq, \\neq, \\approx,
   \\infty, \\partial, \\nabla, \\vec, \\hat, \\bar, \\dot, \\overline, \\mathbf,
   \\mathrm y las matrices pmatrix, bmatrix y matrix. El texto dentro de una fórmula, con \\text{}.
4. Respeta la tipografía: variables en cursiva (por defecto), funciones y unidades en
   recto (\\operatorname{sen}, \\mathrm{kg}), vectores y matrices en negrita (\\mathbf).
5. Los superíndices como z^{-1} van siempre con llaves.
6. Si la imagen no es una fórmula, está cortada o no se lee con seguridad, devuelve
   legible=false y latex vacío: es mejor no inventar nada.
Devuelve un elemento por imagen, con el mismo id que se te dio."""
_aviso_ecuaciones = False


def _herramientas_de_ecuaciones() -> tuple[Any, Any] | None:
    """(latex2mathml.converter, mathml2omml), o None —avisando una vez— si faltan."""
    global _aviso_ecuaciones
    try:
        import latex2mathml.converter as a_mathml
        import mathml2omml as a_omml
    except ImportError:
        if not _aviso_ecuaciones:
            _aviso_ecuaciones = True
            log.warning(
                "⚠ Faltan latex2mathml y mathml2omml: las ecuaciones se quedan como imagen.\n"
                "  Instálalos con:  python -m pip install latex2mathml mathml2omml"
            )
        return None
    return a_mathml, a_omml


def latex_a_omml(latex: str, tamano: float, herramientas: tuple[Any, Any] | None = None) -> Any | None:
    """
    Una ecuación de PowerPoint (elemento `m:oMath`) a partir de LaTeX, o None si no se puede.

    `tamano` es el cuerpo de letra en puntos. Cada tramo lleva su `a:rPr` con
    Cambria Math, que es lo que PowerPoint escribe él mismo.
    """
    herramientas = herramientas or _herramientas_de_ecuaciones()
    if herramientas is None or not latex.strip():
        return None
    a_mathml, a_omml = herramientas
    try:
        xml = a_omml.convert(a_mathml.convert(latex))
        raiz = etree.fromstring(f'<raiz xmlns:m="{NS_MATE}" xmlns:a="{NS_DML}">{xml}</raiz>')
    except Exception as exc:  # noqa: BLE001 - el LaTeX del modelo puede traer cualquier cosa
        log.debug("LaTeX que no se convierte (%s): %r", exc, latex, exc_info=True)
        return None
    ecuacion = raiz.find(f"{{{NS_MATE}}}oMath")
    tramos = list(raiz.iter(f"{{{NS_MATE}}}r"))
    if ecuacion is None or not tramos:
        return None
    for tramo in tramos:
        texto = tramo.find(f"{{{NS_MATE}}}t")
        if texto is None:
            continue
        rpr = etree.Element(f"{{{NS_DML}}}rPr")
        rpr.set("lang", "es-ES")
        rpr.set("sz", str(max(100, int(round(tamano * 100)))))
        letra = etree.SubElement(rpr, f"{{{NS_DML}}}latin")
        letra.set("typeface", "Cambria Math")
        letra.set("panose", "02040503050406030204")
        letra.set("pitchFamily", "18")
        letra.set("charset", "0")
        texto.addprevious(rpr)
    return ecuacion


def _ruta_cache_ecuaciones() -> Path:
    return carpeta_de_datos() / "ecuaciones.json"


def _leer_cache_ecuaciones() -> dict[str, str]:
    try:
        datos = json.loads(_ruta_cache_ecuaciones().read_text(encoding="utf-8"))
        return {str(k): str(v) for k, v in datos.items()} if isinstance(datos, dict) else {}
    except (OSError, ValueError):
        return {}


def _guardar_cache_ecuaciones(cache: dict[str, str]) -> None:
    try:
        ruta = _ruta_cache_ecuaciones()
        ruta.parent.mkdir(parents=True, exist_ok=True)
        recientes = dict(list(cache.items())[-5000:])
        ruta.write_text(json.dumps(recientes, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        log.debug("No he podido guardar la caché de ecuaciones: %s", exc)


def transcribir_ecuaciones(
    cliente: Any, cfg: Config, imagenes: Sequence[bytes], etiqueta: str = "ecuaciones"
) -> list[str | None]:
    """
    LaTeX de cada imagen (PNG), o None si el modelo no la lee con seguridad.

    Lo ya transcrito no se vuelve a pedir: la caché va por huella de la imagen
    y modelo. Las imágenes viajan en grupos de `ECUACIONES_POR_LLAMADA`.
    """
    cache = _leer_cache_ecuaciones() if cfg.cache else {}
    claves = [hashlib.sha256(img).hexdigest() + "|" + cfg.modelo for img in imagenes]
    resultado: list[str | None] = [cache.get(k) or None for k in claves]
    pendientes = [i for i, r in enumerate(resultado) if r is None and claves[i] not in cache]
    for trozo in range(0, len(pendientes), ECUACIONES_POR_LLAMADA):
        grupo = pendientes[trozo : trozo + ECUACIONES_POR_LLAMADA]
        contenido: list[dict[str, Any]] = []
        for orden, i in enumerate(grupo):
            contenido.append({"type": "text", "text": f"Imagen {orden}:"})
            contenido.append(
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": "image/png",
                        "data": base64.b64encode(imagenes[i]).decode("ascii"),
                    },
                }
            )
        contenido.append({"type": "text", "text": "Transcribe cada imagen a LaTeX, con el id de su número."})
        try:
            respuesta = llamar_modelo(
                cliente, cfg, sistema=PROMPT_ECUACIONES, contenido=contenido,
                esquema=ESQUEMA_ECUACIONES, etiqueta=etiqueta,
            )
        except ErrorDeUso as exc:
            log.warning("⚠ No he podido leer las ecuaciones (%s): se quedan como imagen.", exc)
            continue
        for elemento in respuesta.get("ecuaciones", []):
            orden = elemento.get("id")
            if not isinstance(orden, int) or not 0 <= orden < len(grupo):
                continue
            i = grupo[orden]
            latex = str(elemento.get("latex", "")).strip()
            valido = bool(elemento.get("legible")) and bool(latex)
            resultado[i] = latex if valido else None
            cache[claves[i]] = latex if valido else ""
    if cfg.cache and pendientes:
        _guardar_cache_ecuaciones(cache)
    return resultado


class _Copia:
    """Rehace las páginas de un PDF como diapositivas del mismo tamaño."""

    def __init__(self, cfg: Config, ancho: float, alto: float, cliente: Any = None) -> None:
        self.cfg = cfg
        self.cliente = cliente  # solo con ecuaciones editables
        self.ecuaciones = 0
        self.ecuaciones_fallidas = 0
        # El tamaño de la página, salvo que no sirva para una presentación.
        self.base = 1.0 if 360 <= ancho <= 1440 and 270 <= alto <= 1440 else 960.0 / ancho
        self.ancho, self.alto = ancho * self.base, alto * self.base
        self.presentacion = Presentation()
        self.presentacion.slide_width = Pt(self.ancho)
        self.presentacion.slide_height = Pt(self.alto)
        self.imagenes = 0
        self.con_texto = False
        # Letra original del código y las tablas, leída antes de borrar el texto.
        self._originales: dict[Caja, list[dict[str, Any]]] = {}
        self.escala, self.dx, self.dy = self.base, 0.0, 0.0

    def _caja(self, x0: float, y0: float, x1: float, y1: float) -> tuple[Any, Any, Any, Any]:
        e = self.escala
        return (
            Pt(self.dx + x0 * e), Pt(self.dy + y0 * e),
            Pt(max(1.0, (x1 - x0) * e)), Pt(max(1.0, (y1 - y0) * e)),
        )

    def pagina(self, modulo: Any, documento: Any, indice: int) -> None:
        copia = modulo.open()
        try:
            copia.insert_pdf(documento, from_page=indice, to_page=indice)
            self._montar(modulo, copia[0], indice + 1, bool(documento[indice].rotation))
        finally:
            copia.close()

    def _montar(self, modulo: Any, pagina: Any, numero: int, girada: bool) -> None:
        enlaces = [(tuple(x["from"]), str(x["uri"])) for x in pagina.get_links() if x.get("uri")]
        if girada:
            pagina.remove_rotation()
        ancho, alto = float(pagina.rect.width), float(pagina.rect.height)
        self.escala = min(self.ancho / ancho, self.alto / alto)
        self.dx = (self.ancho - ancho * self.escala) / 2
        self.dy = (self.alto - alto * self.escala) / 2

        assert self.cfg.pdf is not None
        extractos = [] if girada else extractos_de_pagina(self.cfg.pdf, numero, self.cfg.contrasena)
        tablas = [e for e in extractos if e.tipo == "tabla"]
        codigos = [e for e in extractos if e.tipo == "codigo"]
        filas, como_imagen, formulas = _renglones(pagina, [e.caja for e in extractos])

        self.con_texto = self.con_texto or bool(filas or extractos)

        # Rectángulos del texto que se va a escribir: se borra de la copia.
        escritos = [s["bbox"] for f in filas for s in f.trozos]
        for bloque in pagina.get_text("dict").get("blocks", []):
            for linea in bloque.get("lines", []):
                escritos += [
                    s["bbox"] for s in linea.get("spans", [])
                    if any(_dentro(s["bbox"], e.caja) for e in extractos)
                ]
        celdas = self._celdas(pagina, tablas)
        self._originales = {e.caja: self._trozos_en(pagina, e.caja) for e in extractos}
        for x0, y0, x1, y1 in escritos:
            margen = (y1 - y0) * 0.35
            pagina.add_redact_annot(
                modulo.Rect(x0 + 0.5, y0 + margen, max(x0 + 1, x1 - 0.5), y1 - margen), fill=False
            )
        if escritos:
            pagina.apply_redactions(
                images=modulo.PDF_REDACT_IMAGE_NONE, graphics=modulo.PDF_REDACT_LINE_ART_NONE
            )

        tiene_titulo = self._elegir_titulo(filas, alto)
        diseno = self.presentacion.slide_layouts[5 if tiene_titulo else 6]
        slide = self.presentacion.slides.add_slide(diseno)
        regiones = self._regiones_de_ecuacion(modulo, pagina, formulas)
        hechas = self._ecuaciones_editables(modulo, pagina, slide, regiones, ancho)
        # Lo que no se pudo convertir se queda como imagen, como siempre.
        como_imagen = [*como_imagen, *(r[0] for r in regiones if r[0] not in hechas)]
        self._graficos(modulo, pagina, slide, como_imagen, [e.caja for e in tablas], hechas)
        for extracto in tablas:
            self._tabla(slide, extracto, celdas.get(extracto.caja), pagina)
        for extracto in codigos:
            self._codigo(slide, extracto, pagina)

        if tiene_titulo:  # encima de las imágenes, no debajo
            slide.shapes._spTree.append(slide.shapes.title._element)

        cuadros = _cuadros(filas)
        titulo = None
        if tiene_titulo:
            mayor = max(f.tamano for f in filas)
            titulo = next(
                (c for c in cuadros if c[0].y0 < alto * 0.35 and c[0].tamano >= mayor * 0.95), None
            )
        if tiene_titulo and titulo is not None:
            marcador = slide.shapes.title
            self._texto(marcador.text_frame, titulo, ancho, enlaces)
            self._colocar(marcador, titulo, ancho)
        elif tiene_titulo:
            hueco = slide.shapes.title._element
            hueco.getparent().remove(hueco)
        for cuadro in cuadros:
            if cuadro is titulo:
                continue
            forma = slide.shapes.add_textbox(0, 0, Pt(10), Pt(10))
            self._texto(forma.text_frame, cuadro, ancho, enlaces)
            self._colocar(forma, cuadro, ancho)

    # ── Ecuaciones editables ────────────────────────────────────────────────

    @staticmethod
    def _regiones_de_ecuacion(modulo: Any, pagina: Any, formulas: Sequence[tuple[Caja, float]]) -> list[tuple[Caja, float]]:
        """
        Cada ecuación como región: las líneas que se tocan, con las barras de
        fracción y radicales que pasan por ellas. Devuelve (caja, tamaño de letra).
        """
        if not formulas:
            return []
        palabras = [
            ((w[0], w[1], w[2], w[3]), str(w[4])) for w in pagina.get_text("words")
        ]
        grupos = _agrupar_ecuaciones(formulas, palabras)
        area_pagina = float(pagina.rect.width * pagina.rect.height)
        trazos = [
            tuple(d["rect"]) for d in pagina.get_drawings()
            if d["rect"].width * d["rect"].height < area_pagina * 0.05
        ]
        regiones: list[tuple[Caja, float]] = []
        for caja, tamano in grupos:
            region = caja
            # Solo se absorben los trazos que casi caben dentro (barras de
            # fracción, radicales): una flecha o un marco que pasa al lado no.
            for trazo in trazos:
                if (
                    trazo[0] >= region[0] - 3 and trazo[2] <= region[2] + 3
                    and trazo[1] >= region[1] - 3 and trazo[3] <= region[3] + 3
                ):
                    region = _union(region, trazo)
            region = _con_signos_sueltos(region, tamano, palabras)
            regiones.append((region, tamano))
        return regiones

    def _recortar_ecuacion(self, pagina: Any, region: Caja) -> bytes | None:
        try:
            ancho = max(1.0, region[2] - region[0])
            dpi = max(110, min(ECUACIONES_DPI, int(ECUACIONES_ANCHO_MAXIMO * 72 / ancho)))
            margen = 2.0
            clip = (region[0] - margen, region[1] - margen, region[2] + margen, region[3] + margen)
            return bytes(pagina.get_pixmap(clip=clip, dpi=dpi, alpha=False).tobytes("png"))
        except Exception as exc:  # noqa: BLE001 - alguna región no se deja dibujar
            log.debug("No he podido recortar una ecuación: %s", exc, exc_info=True)
            return None

    def _ecuaciones_editables(
        self, modulo: Any, pagina: Any, slide: Any, regiones: Sequence[tuple[Caja, float]], ancho_pagina: float
    ) -> list[Caja]:
        """Coloca como ecuaciones las que se puedan leer; devuelve las regiones hechas."""
        if not regiones or not self.cfg.ecuaciones_editables or self.cliente is None:
            return []
        herramientas = _herramientas_de_ecuaciones()
        if herramientas is None:
            return []
        recortes = [self._recortar_ecuacion(pagina, r[0]) for r in regiones]
        validas = [i for i, png in enumerate(recortes) if png]
        imagenes = [png for png in recortes if png]
        latex = transcribir_ecuaciones(self.cliente, self.cfg, imagenes)
        por_region: dict[int, str | None] = dict(zip(validas, latex, strict=True))
        hechas: list[Caja] = []
        for i, (region, tamano) in enumerate(regiones):
            tex = por_region.get(i)
            ecuacion = latex_a_omml(tex, tamano * self.escala, herramientas) if tex else None
            if ecuacion is None:
                self.ecuaciones_fallidas += 1
                continue
            centrada = self._centrado([_Fila([], region[0], region[2], 0, 0, 0, 1)], ancho_pagina)
            self._poner_ecuacion(slide, region, ecuacion, recortes[i], centrada)
            hechas.append(region)
            self.ecuaciones += 1
        return hechas

    def _poner_ecuacion(self, slide: Any, region: Caja, ecuacion: Any, png: bytes | None, centrada: bool) -> None:
        """Un cuadro con la ecuación de PowerPoint y, de reserva, su imagen."""
        x0, y0, x1, y1 = region
        holgura = (x1 - x0) * 0.08 + 6
        izquierda, derecha = (x0 - holgura, x1 + holgura) if centrada else (x0, x1 + holgura)
        forma = slide.shapes.add_textbox(*self._caja(izquierda, y0, derecha, y1))
        marco = forma.text_frame
        marco.word_wrap = False
        marco.auto_size = MSO_AUTO_SIZE.NONE
        marco.vertical_anchor = MSO_ANCHOR.MIDDLE
        marco.margin_left = marco.margin_right = marco.margin_top = marco.margin_bottom = 0
        parrafo = marco.paragraphs[0]
        parrafo.alignment = PP_ALIGN.CENTER if centrada else PP_ALIGN.LEFT
        caja_a14 = etree.SubElement(parrafo._p, f"{{{NS_A14}}}m", nsmap={"a14": NS_A14, "m": NS_MATE})
        para = etree.SubElement(caja_a14, f"{{{NS_MATE}}}oMathPara")
        propiedades = etree.SubElement(para, f"{{{NS_MATE}}}oMathParaPr")
        etree.SubElement(propiedades, f"{{{NS_MATE}}}jc").set(f"{{{NS_MATE}}}val", "center" if centrada else "left")
        para.append(ecuacion)

        reserva = None
        if png:
            imagen = slide.shapes.add_picture(io.BytesIO(png), *self._caja(x0, y0, x1, y1))
            reserva = imagen._element
            reserva.getparent().remove(reserva)
        elemento = forma._element
        alterno = etree.Element(f"{{{NS_MC}}}AlternateContent", nsmap={"mc": NS_MC})
        eleccion = etree.SubElement(alterno, f"{{{NS_MC}}}Choice", nsmap={"a14": NS_A14})
        eleccion.set("Requires", "a14")
        elemento.addprevious(alterno)
        eleccion.append(elemento)
        if reserva is not None:
            etree.SubElement(alterno, f"{{{NS_MC}}}Fallback").append(reserva)

    @staticmethod
    def _elegir_titulo(filas: Sequence[_Fila], alto: float) -> bool:
        if not filas:
            return False
        mayor = max(f.tamano for f in filas)
        return any(f.y0 < alto * 0.35 and f.tamano >= mayor * 0.95 for f in filas)

    @staticmethod
    def _centrado(cuadro: Sequence[_Fila], ancho: float) -> bool:
        if any(abs((f.x0 + f.x1) / 2 - ancho / 2) > ancho * 0.012 for f in cuadro):
            return False
        return min(f.x0 for f in cuadro) > ancho * 0.08

    def _colocar(self, forma: Any, cuadro: Sequence[_Fila], ancho: float) -> None:
        x0, x1 = min(f.x0 for f in cuadro), max(f.x1 for f in cuadro)
        # Algo de holgura: la letra del equipo puede ser un poco más ancha.
        holgura = (x1 - x0) * 0.05 + 4
        if self._centrado(cuadro, ancho):
            x0, x1 = max(0.0, x0 - holgura), min(ancho, x1 + holgura)
        else:
            x1 = max(x1, min(ancho, x1 + holgura))
        forma.left, forma.top, forma.width, forma.height = self._caja(
            x0, cuadro[0].y0, x1, cuadro[-1].y1
        )

    def _texto(
        self, marco: Any, cuadro: Sequence[_Fila], ancho: float, enlaces: Sequence[tuple[Any, str]]
    ) -> None:
        parrafos = _parrafos_de(cuadro)
        marco.word_wrap = any(len(p["filas"]) > 1 for p in parrafos)
        marco.auto_size = MSO_AUTO_SIZE.NONE
        marco.vertical_anchor = MSO_ANCHOR.TOP
        marco.margin_left = marco.margin_right = marco.margin_top = marco.margin_bottom = 0
        centrado = self._centrado(cuadro, ancho)
        izquierda = min(f.x0 for f in cuadro)
        previa: _Fila | None = None
        for i, datos in enumerate(parrafos):
            parrafo = marco.paragraphs[0] if i == 0 else marco.add_paragraph()
            parrafo.alignment = PP_ALIGN.CENTER if centrado else PP_ALIGN.LEFT
            filas: list[_Fila] = datos["filas"]
            sangria = 0.0 if centrado else (datos["x_texto"] - izquierda) * self.escala
            retroceso = (datos["x_texto"] - datos["x"]) * self.escala if datos["marca"] else 0.0
            _vineta_xml(parrafo, datos["marca"], sangria, retroceso, str(filas[0].trozos[0]["font"]))
            paso = filas[1].base - filas[0].base if len(filas) > 1 else filas[0].tamano * 1.2
            parrafo.line_spacing = Pt(paso * self.escala)
            parrafo.space_before = Pt(
                max(0.0, filas[0].base - previa.base - paso) * self.escala if previa else 0.0
            )
            parrafo.space_after = Pt(0)
            previa = filas[-1]
            for n, trozos in enumerate(datos["lineas"]):
                borde: float | None = None
                for j, trozo in enumerate(trozos):
                    texto = _sin_control(trozo["text"])
                    if borde is not None and trozo["bbox"][0] - borde > 0.15 * trozo["size"]:
                        texto = " " + texto.lstrip()
                    if j == len(trozos) - 1 and n < len(datos["lineas"]) - 1:
                        texto = texto.rstrip() + " "
                    borde = trozo["bbox"][2]
                    _escribir_tramo(parrafo, trozo, texto, self.escala, enlaces)

    # ── Código y tablas ─────────────────────────────────────────────────────

    @staticmethod
    def _celdas(pagina: Any, tablas: Sequence[Extracto]) -> dict[Caja, list[float]]:
        """Bordes verticales de las columnas de cada tabla."""
        if not tablas:
            return {}
        with contextlib.redirect_stdout(io.StringIO()):
            encontradas = [_sin_anadidos(pagina, t) for t in pagina.find_tables().tables]
        bordes: dict[Caja, list[float]] = {}
        for extracto in tablas:
            for tabla in encontradas:
                if _solapan(extracto.caja, tuple(tabla.bbox)) < 0.8:
                    continue
                for fila in tabla.rows:
                    if all(fila.cells) and len(fila.cells) == len(extracto.filas[0]):
                        bordes[extracto.caja] = [c[0] for c in fila.cells] + [fila.cells[-1][2]]
                        break
        return bordes

    @staticmethod
    def _trozos_en(pagina: Any, caja: Caja) -> list[dict[str, Any]]:
        return [
            s
            for b in pagina.get_text("dict", clip=caja).get("blocks", [])
            for linea in b.get("lines", [])
            for s in linea.get("spans", [])
            if s.get("text", "").strip()
        ]

    def _tabla(self, slide: Any, extracto: Extracto, bordes: list[float] | None, pagina: Any) -> None:
        filas = extracto.filas
        columnas = len(filas[0])
        x0, y0, x1, y1 = extracto.caja
        bordes = bordes or [x0 + (x1 - x0) * i / columnas for i in range(columnas + 1)]
        forma = slide.shapes.add_table(len(filas), columnas, *self._caja(x0, y0, x1, y1))
        tabla = forma.table
        for c in range(columnas):
            tabla.columns[c].width = Pt(max(1.0, (bordes[c + 1] - bordes[c]) * self.escala))
        alto = (y1 - y0) / len(filas)
        # El color de cada celda se toma de la página, ya sin texto.
        fondo = pagina.get_pixmap(clip=extracto.caja, dpi=72)
        trozos = self._originales.get(extracto.caja, [])
        tamano = sorted(s["size"] for s in trozos)[len(trozos) // 2] if trozos else alto * 0.55
        for f, fila in enumerate(filas):
            tabla.rows[f].height = Pt(max(1.0, alto * self.escala))
            for c, texto in enumerate(fila):
                px = min(fondo.width - 1, max(0, int(bordes[c] - x0 + 3)))
                py = min(fondo.height - 1, max(0, int(f * alto + 3)))
                color = "%02X%02X%02X" % tuple(fondo.pixel(px, py)[:3])
                celda = tabla.cell(f, c)
                celda.fill.solid()
                celda.fill.fore_color.rgb = rgb(color)
                celda.vertical_anchor = MSO_ANCHOR.MIDDLE
                celda.margin_left = celda.margin_right = Pt(4)
                celda.margin_top = celda.margin_bottom = Pt(0)
                parrafo = celda.text_frame.paragraphs[0]
                tramo = parrafo.add_run()
                tramo.text = texto
                tramo.font.size = Pt(max(6.0, round(tamano * self.escala)))
                tramo.font.bold = f == 0
                tramo.font.name = _familia(str(trozos[0]["font"])) if trozos else "Calibri"
                tramo.font.color.rgb = rgb("FFFFFF" if luminancia(color) < 0.5 else "1A1A1A")

    def _codigo(self, slide: Any, extracto: Extracto, pagina: Any) -> None:
        trozos = self._originales.get(extracto.caja, [])
        tamano = sorted(s["size"] for s in trozos)[len(trozos) // 2] if trozos else 10.0
        x0, y0, x1, y1 = extracto.caja
        forma = slide.shapes.add_textbox(*self._caja(x0, y0, x1 + (x1 - x0) * 0.05 + 4, y1))
        marco = forma.text_frame
        marco.word_wrap = False
        marco.auto_size = MSO_AUTO_SIZE.NONE
        marco.margin_left = marco.margin_right = marco.margin_top = marco.margin_bottom = 0
        lineas = extracto.codigo.split("\n")
        paso = (y1 - y0) / max(1, len(lineas))
        # Sobre un fondo oscuro, los colores de resaltado claros.
        muestra = pagina.get_pixmap(clip=(x0, y0, x0 + 2, y0 + 2), dpi=72).pixel(0, 0)
        claro = luminancia("%02X%02X%02X" % tuple(muestra[:3])) >= 0.5
        colores = {
            "": "1F2328" if claro else "E6E6E6",
            "clave": "0B5CAD" if claro else "7CC0FF",
            "cadena": "9A3412" if claro else "F4B183",
            "comentario": "2F7D32" if claro else "93C98E",
            "numero": "6D28D9" if claro else "C4A7FF",
        }
        for i, linea in enumerate(lineas):
            parrafo = marco.paragraphs[0] if i == 0 else marco.add_paragraph()
            parrafo.line_spacing = Pt(paso * self.escala)
            parrafo.font.size = Pt(max(1.0, round(tamano * self.escala * 2) / 2))
            for texto, clase in colorear(linea, extracto.lenguaje):
                tramo = parrafo.add_run()
                tramo.text = texto
                tramo.font.size = parrafo.font.size
                tramo.font.name = FUENTE_CODIGO
                tramo.font.color.rgb = rgb(colores[clase])
                tramo.font._rPr.set("noProof", "1")

    # ── Dibujos e imágenes ──────────────────────────────────────────────────

    def _imagen(self, slide: Any, pagina: Any, caja: Sequence[float], dpi: int) -> None:
        x0, y0, x1, y1 = caja
        dpi = int(min(dpi, 3000 * 72 / max(1.0, x1 - x0, y1 - y0)))
        datos = pagina.get_pixmap(clip=caja, dpi=max(36, dpi), alpha=True).tobytes("png")
        slide.shapes.add_picture(io.BytesIO(datos), *self._caja(x0, y0, x1, y1))
        self.imagenes += 1

    def _graficos(
        self,
        modulo: Any,
        pagina: Any,
        slide: Any,
        como_imagen: Sequence[Caja],
        tablas: Sequence[Caja],
        ecuaciones: Sequence[Caja] = (),
    ) -> None:
        """El fondo de la diapositiva y, agrupado por zonas, todo lo dibujado."""
        marco = pagina.rect
        entera = marco.width * marco.height
        fondo_complejo = False
        zonas: list[Any] = []

        def anadir(caja: Any) -> None:
            r = modulo.Rect(caja)
            r = modulo.Rect(r.x0 - 1, r.y0 - 1, r.x1 + 1, r.y1 + 1) & marco
            if r.is_empty or any(_dentro(tuple(r), t) for t in tablas):
                return
            # Lo que ya es parte de una ecuación editable (barras de fracción…) no se repite.
            if any(_dentro(tuple(r), e) for e in ecuaciones):
                return
            zonas.append(r)

        for dibujo in pagina.get_drawings():
            visible = dibujo["rect"] & marco
            if visible.width * visible.height >= 0.9 * entera:
                color = dibujo.get("fill")
                trazos = [x[0] for x in dibujo["items"]]
                if color and len(trazos) <= 5 and set(trazos) <= {"re", "qu", "l"}:
                    relleno = slide.background.fill
                    relleno.solid()
                    relleno.fore_color.rgb = rgb("%02X%02X%02X" % tuple(round(c * 255) for c in color[:3]))
                else:
                    fondo_complejo = True
                continue
            anadir(dibujo["rect"])
        for imagen in pagina.get_image_info():
            visible = modulo.Rect(imagen["bbox"]) & marco
            if visible.width * visible.height >= 0.9 * entera:
                fondo_complejo = True
                continue
            anadir(imagen["bbox"])
        for caja in como_imagen:
            anadir(caja)

        unidas: list[Any] = []
        for zona in zonas:
            while True:
                tocada = next((u for u in unidas if u.intersects(zona)), None)
                if tocada is None:
                    break
                unidas.remove(tocada)
                zona = zona | tocada
            unidas.append(zona)

        resoluciones = [
            i["width"] * 72 / max(1.0, i["bbox"][2] - i["bbox"][0]) for i in pagina.get_image_info()
        ]
        dpi = int(min(300.0, max([200.0, *resoluciones])))
        # Un fondo con dibujo, o cientos de piezas sueltas: una sola imagen.
        if fondo_complejo or len(unidas) > 60:
            self._imagen(slide, pagina, tuple(marco), dpi)
            return
        for zona in sorted(unidas, key=lambda r: (r.y0, r.x0)):
            if zona.width >= 2.5 or zona.height >= 2.5:
                self._imagen(slide, pagina, tuple(zona), dpi)

def convertir_desde_pptx(cfg: Config, por_defecto: Path | None = None) -> ResultadoCopia:
    """
    Pasa a .pptx un PDF que venía de un PowerPoint: una diapositiva por página.

    No usa la API ni la plantilla: conserva el contenido y su colocación.
    """
    if cfg.pdf is None:
        raise ErrorDeUso("No has elegido ningún PDF.")
    info = analizar_pdf(cfg.pdf, cfg.contrasena)
    modulo = _pymupdf()
    documento = _documento(cfg.pdf, cfg.contrasena)
    if modulo is None or documento is None:
        raise ErrorDeUso(
            "Para copiar las diapositivas hace falta PyMuPDF (python -m pip install pymupdf)."
        )
    desde, hasta = cfg.paginas or (1, info.paginas)
    hasta = min(hasta, documento.page_count)
    if desde > hasta:
        raise ErrorDeUso(f"El PDF solo tiene {documento.page_count} páginas.")

    primera = documento[desde - 1].rect
    cliente = None
    if cfg.ecuaciones_editables and _herramientas_de_ecuaciones() is not None:
        cliente = crear_cliente(cfg.clave)
    copia = _Copia(cfg, float(primera.width), float(primera.height), cliente)
    total = hasta - desde + 1
    for numero in range(desde, hasta + 1):
        comprobar_cancelacion(cfg)
        log.info("→ página %d/%d", numero - desde + 1, total)
        copia.pagina(modulo, documento, numero - 1)
    if not copia.con_texto:
        log.warning("⚠ El PDF apenas tiene texto: las diapositivas serán imágenes, no texto editable.")

    destino = ruta_libre(resolver_salida(cfg.salida, por_defecto or cfg.pdf.with_suffix(".pptx")))
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        copia.presentacion.save(str(destino))
    except OSError as exc:
        raise ErrorDeUso(f"No he podido guardar {destino}: {exc}") from exc
    if cliente is not None:
        log.info(
            "∑ Ecuaciones: %d editables, %d como imagen · %s",
            copia.ecuaciones, copia.ecuaciones_fallidas, cfg.contador.resumen(),
        )
    return ResultadoCopia(destino, total, copia.imagenes, copia.ecuaciones)


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 8. GUION EN JSON (para revisar o reconstruir sin gastar tokens)          ║
# ╚═══════════════════════════════════════════════════════════════════════════╝


def guion_a_json(guion: Guion) -> dict[str, Any]:
    """Serializa el guion a un diccionario legible y editable a mano."""
    return {
        "titulo": guion.titulo,
        "subtitulo": guion.subtitulo,
        "origen": guion.origen,
        "indice": guion.indice,
        "cierre_titulo": guion.cierre_titulo,
        "cierre_puntos": guion.cierre_puntos,
        **(
            {
                "preguntas": [
                    {
                        "enunciado": p.enunciado,
                        "opciones": p.opciones,
                        "correcta": p.correcta,
                        "porque": p.porque,
                        "bloque": p.bloque,
                        "pagina": p.pagina,
                    }
                    for p in guion.preguntas
                ]
            }
            if guion.preguntas
            else {}
        ),
        "diapositivas": [
            {
                "tipo": d.tipo,
                "titulo": d.titulo,
                "subtitulo": d.subtitulo,
                "puntos": [{"texto": p.texto, "nivel": p.nivel, "columna": p.columna} for p in d.puntos],
                "remate": d.remate,
                "notas": d.notas,
                "pagina": d.pagina,
                "seccion": d.seccion,
                **({"sin_figura": True} if d.sin_figura else {}),
                **({"figura": d.figura} if d.figura else {}),
                **({"figura_propia": d.figura_propia} if d.figura_propia else {}),
                **({"recorte": [round(v, 4) for v in d.recorte]} if d.recorte else {}),
                **({"codigo": d.codigo, "lenguaje": d.lenguaje} if d.codigo else {}),
                **({"tabla": d.tabla} if d.tabla else {}),
            }
            for d in guion.diapositivas
        ],
    }


def json_a_guion(datos: dict[str, Any]) -> Guion:
    """Reconstruye un Guion desde el JSON (admite ediciones manuales)."""
    guion = Guion(
        titulo=normalizar_texto(datos.get("titulo")) or "Presentación",
        subtitulo=normalizar_texto(datos.get("subtitulo")),
        indice=[normalizar_texto(x) for x in datos.get("indice") or [] if normalizar_texto(x)],
        diapositivas=convertir_diapositivas(datos.get("diapositivas")),
        cierre_titulo=normalizar_texto(datos.get("cierre_titulo")),
        cierre_puntos=[
            normalizar_texto(x) for x in datos.get("cierre_puntos") or [] if normalizar_texto(x)
        ],
        origen=normalizar_texto(datos.get("origen")),
        preguntas=convertir_preguntas(datos.get("preguntas")),
    )
    marcar_secciones(guion.diapositivas)
    return guion


def _recorte_valido(crudo: Any) -> list[float]:
    """Un recorte del JSON, solo si son cuatro números entre 0 y 1 en orden."""
    try:
        valores = [float(v) for v in crudo or []]
    except (TypeError, ValueError):
        return []
    if len(valores) != 4:
        return []
    x0, y0, x1, y1 = (max(0.0, min(1.0, v)) for v in valores)
    return [x0, y0, x1, y1] if x1 > x0 and y1 > y0 else []


def convertir_preguntas(crudas: Any) -> list[Pregunta]:
    """Preguntas del JSON (del modelo o editadas a mano) a objetos."""
    preguntas: list[Pregunta] = []
    for item in crudas or []:
        if not isinstance(item, dict):
            continue
        enunciado = normalizar_texto(item.get("enunciado"))
        if not enunciado:
            continue
        opciones = [normalizar_texto(o) for o in item.get("opciones") or [] if normalizar_texto(o)][:4]
        correcta = int(item.get("correcta") or 0)
        if not 0 <= correcta < max(1, len(opciones)):
            correcta = 0
        preguntas.append(
            Pregunta(
                enunciado=enunciado,
                opciones=opciones,
                correcta=correcta,
                porque=normalizar_texto(item.get("porque")),
                bloque=normalizar_texto(item.get("bloque")),
                pagina=max(0, int(item.get("pagina") or 0)),
            )
        )
    return preguntas


def guardar_guion(guion: Guion, ruta: Path, sobrescribir: bool = False) -> Path:
    """
    Escribe el guion en JSON (UTF-8, indentado).

    Por norma nunca se pisa un fichero existente: si el nombre está cogido, se
    añade «-1». Al rehacer una diapositiva sí se sobrescribe, porque la gracia
    es que el guion corregido siga llamándose igual.
    """
    destino = ruta if sobrescribir else ruta_libre(ruta)
    destino.write_text(
        json.dumps(guion_a_json(guion), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return destino


def cargar_guion(ruta: Path) -> Guion:
    """Lee un guion en JSON con errores explicados."""
    if not ruta.is_file():
        raise ErrorDeUso(f"No encuentro el guion: {ruta}")
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ErrorDeUso(f"«{ruta.name}» no es un JSON válido: {exc}") from exc
    guion = json_a_guion(datos)
    if not guion.diapositivas:
        raise ErrorDeUso(f"«{ruta.name}» no contiene diapositivas.")
    return guion


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 9. MODELOS DISPONIBLES                                                   ║
# ╚═══════════════════════════════════════════════════════════════════════════╝


def listar_claves() -> int:
    """Muestra las claves de API disponibles, sin enseñar ninguna entera."""
    disponibles = claves_disponibles()
    if not disponibles:
        print(
            f"\nNo hay ninguna clave de API. Define {VARIABLE_CLAVE} en el entorno,\n"
            "o varias (ANTHROPIC_API_KEY_UMH, ANTHROPIC_API_KEY_PERSONAL…) para poder\n"
            "elegir con --clave. Se obtienen en https://console.anthropic.com → API Keys.\n"
        )
        return 1
    print("\nClaves de API disponibles (--clave <nombre o sufijo>):\n")
    for posicion, clave in enumerate(disponibles):
        marca = " ← la que se usa si no eliges" if posicion == 0 else ""
        print(f"  {clave.nombre:34} {clave.origen}{marca}")
    print(
        "\nEjemplos:\n"
        "  python pdf_a_pptx.py apunte.pdf --clave UMH\n"
        "  python pdf_a_pptx.py --clave UMH --comprobar-clave\n"
    )
    return 0


def listar_perfiles() -> int:
    """Muestra los perfiles de redacción guardados."""
    disponibles = perfiles_disponibles()
    if not disponibles:
        print(
            "\nNo hay ningún perfil guardado todavía. Para crear uno:\n"
            '  python pdf_a_pptx.py --guardar-perfil primero \\\n'
            '      --publico "alumnos de primero, sin base previa" \\\n'
            '      --tono "divulgativo, con ejemplos cotidianos"\n'
        )
        return 0
    print("\nPerfiles de redacción (--perfil <nombre>):\n")
    for nombre in disponibles:
        perfil = cargar_perfil(nombre)
        print(f"  {nombre}")
        if perfil.descripcion:
            print(f"      {perfil.descripcion}")
        for etiqueta, valor in (
            ("público", perfil.publico),
            ("tono", perfil.tono),
            ("idioma", perfil.idioma),
            ("instrucciones", perfil.instrucciones),
        ):
            if valor:
                recorte = valor if len(valor) <= 90 else valor[:87] + "…"
                print(f"      {etiqueta}: {recorte}")
    print(f"\n  Se guardan en {carpeta_perfiles()}\n")
    return 0


def guardar_perfil_desde_argumentos(args: argparse.Namespace) -> int:
    """Crea un perfil con el público, el tono y las instrucciones adicionales de la orden."""
    perfil = Perfil(
        nombre=args.guardar_perfil,
        descripcion=args.instrucciones[:80] if args.instrucciones else "",
        idioma=args.idioma,
        publico=args.publico,
        tono=args.tono,
        instrucciones=args.instrucciones,
    )
    ruta = guardar_perfil(perfil)
    print(f"\nPerfil «{perfil.nombre}» guardado en {ruta}")
    print(f"Úsalo con:  python pdf_a_pptx.py apunte.pdf --perfil {ruta.stem}\n")
    return 0


def comprobar_clave_elegida(nombre: str) -> int:
    """Comprueba contra la API que la clave elegida sirve. No gasta tokens."""
    print(f"\nComprobando {nombre or 'la clave preferida'}…")
    sirve, mensaje = comprobar_clave(nombre)
    print(("  ✓ " if sirve else "  ✖ ") + mensaje + "\n")
    return 0 if sirve else 1


def listar_modelos(clave: str = "") -> int:
    """Muestra el catálogo local y, si hay clave, los modelos reales de la cuenta."""
    print("\nCatálogo del script (--modelo <identificador>):\n")
    print(f"  {'modelo':22} {'máx. salida':>12}  {'$/M entrada':>11}  {'$/M salida':>10}")
    for nombre, descripcion in MODELOS.items():
        marca = " ← por defecto" if nombre == MODELO else ""
        tope = max_tokens_del_modelo(nombre, clave, preguntar=(nombre == MODELO))
        tarifa = PRECIOS.get(nombre)
        precios = f"{tarifa[0]:>11.2f}  {tarifa[1]:>10.2f}" if tarifa else f"{'?':>11}  {'?':>10}"
        tope_texto = f"{tope:,}".replace(",", ".")
        print(f"  {nombre:22} {tope_texto:>12}  {precios}")
        print(f"  {'':22} {descripcion}{marca}")
    print(f"\n  Tarifa de {FECHA_TARIFA}, en dólares por millón de tokens (claude.com/pricing).")

    print("\nModelos activos en tu cuenta:\n")
    try:
        cliente = crear_cliente(clave)
        for modelo in cliente.models.list(limit=100).data:
            print(f"  {modelo.id:30} {getattr(modelo, 'display_name', '')}")
    except ErrorDeUso as exc:
        print(f"  (no consultado: {exc.args[0].splitlines()[0]})")
    except Exception as exc:  # noqa: BLE001 - informativo, no debe abortar
        print(f"  (no se ha podido consultar: {exc})")
    print(
        "\nEl esfuerzo del modelo se ajusta con --effort "
        "(low, medium, high, xhigh, max).\n"
    )
    return 0


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 10. MODO INTERACTIVO (botón ▶ / F5 de VS Code)                           ║
# ╚═══════════════════════════════════════════════════════════════════════════╝


def preguntar(texto: str, por_defecto: str = "") -> str:
    """Pregunta en la consola, con valor por defecto entre corchetes."""
    sufijo = f" [{por_defecto}]" if por_defecto else ""
    try:
        respuesta = input(f"{texto}{sufijo}: ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise ErrorDeUso("Cancelado.") from None
    return respuesta or por_defecto


def preguntar_si_no(texto: str, por_defecto: bool) -> bool:
    """Pregunta de sí/no."""
    respuesta = preguntar(f"{texto} (s/n)", "s" if por_defecto else "n").lower()
    return respuesta.startswith(("s", "y"))


def elegir_de_lista(texto: str, opciones: Sequence[str], por_defecto: int = 0) -> str:
    """Elige una opción por número (o escribiendo otro valor)."""
    print(f"\n{texto}")
    for i, opcion in enumerate(opciones, 1):
        marca = " ←" if i - 1 == por_defecto else ""
        print(f"  {i}. {opcion}{marca}")
    elegido = preguntar("Número u otro valor", str(por_defecto + 1))
    if elegido.isdigit() and 1 <= int(elegido) <= len(opciones):
        return opciones[int(elegido) - 1]
    return elegido


def menu_interactivo(cfg: Config) -> Config:
    """Pide por consola lo imprescindible cuando se ejecuta sin argumentos."""
    print("\n" + "═" * 70)
    print("  PDF → PowerPoint con la API de Anthropic")
    print("═" * 70)

    while True:
        ruta = Path(preguntar("\nRuta del PDF").strip().strip("'\"")).expanduser()
        if ruta.is_file():
            cfg.pdf = ruta
            break
        print(f"  No encuentro «{ruta}». Arrastra el fichero a la terminal para pegar su ruta.")

    cfg.salida = Path(preguntar("Fichero .pptx de salida", cfg.pdf.with_suffix(".pptx").name))

    disponibles = list(plantillas_disponibles())
    if disponibles:
        elegida = elegir_de_lista(
            "Plantilla de diseño:", ["(la incorporada)"] + disponibles, 0
        )
        if elegida != "(la incorporada)":
            cfg.plantilla = cargar_plantilla(elegida)

    # Solo se pregunta si de verdad hay entre qué elegir.
    claves = claves_disponibles()
    if len(claves) > 1:
        cfg.clave = elegir_de_lista(
            "Clave de API (qué cuenta paga esta conversión):",
            [f"{c.nombre}  — {c.origen}" for c in claves],
            0,
        ).split("  —")[0].strip()

    cfg.modelo = elegir_de_lista(
        "Modelo:",
        [f"{n}  — {d}" for n, d in MODELOS.items()],
        list(MODELOS).index(MODELO),
    ).split("  —")[0].strip()

    cfg.effort = elegir_de_lista(
        "Esfuerzo del modelo (más esfuerzo = mejor síntesis, más lento y caro):",
        ["low", "medium", "high", "xhigh", "max"],
        2,
    )
    cfg.modo = elegir_de_lista(
        "Cómo leer el PDF:",
        ["auto", "documento  (el modelo ve texto y figuras)", "texto  (solo texto, más barato)"],
        0,
    ).split("  ")[0]

    maximo = preguntar("Número máximo de diapositivas", str(cfg.max_diapositivas))
    if maximo.isdigit() and int(maximo) > 0:
        cfg.max_diapositivas = int(maximo)

    cfg.notas = preguntar_si_no("¿Incluir notas del ponente?", cfg.notas)
    cfg.figuras = preguntar_si_no("¿Intentar llevar las figuras del PDF a las diapositivas?", cfg.figuras)
    print()
    return cfg


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 11. LÍNEA DE ÓRDENES Y PUNTO DE ENTRADA                                  ║
# ╚═══════════════════════════════════════════════════════════════════════════╝


def _opciones_de_modelo(parser: argparse.ArgumentParser) -> None:
    """Modelo, esfuerzo, tope de salida y claves de API."""
    g = parser.add_argument_group("modelo")
    g.add_argument("--modelo", default=MODELO, help=f"identificador del modelo (por defecto {MODELO})")
    g.add_argument(
        "--effort",
        choices=["low", "medium", "high", "xhigh", "max", "modelo"],
        default=EFFORT or "modelo",
        help="esfuerzo del modelo; «modelo» deja su valor por defecto",
    )
    g.add_argument("--max-tokens", type=int, default=MAX_TOKENS, help=f"tope de salida por llamada ({MAX_TOKENS})")
    g.add_argument("--listar-modelos", action="store_true", help="muestra los modelos y termina")
    g.add_argument(
        "--clave",
        default="",
        metavar="NOMBRE",
        help="qué clave de API usar cuando hay varias (nombre completo o sufijo, p. ej. UMH)",
    )
    g.add_argument("--listar-claves", action="store_true", help="muestra las claves disponibles y termina")
    g.add_argument(
        "--comprobar-clave",
        action="store_true",
        help="pregunta a la API si la clave elegida sirve (no gasta tokens) y termina",
    )


def _opciones_de_lectura(parser: argparse.ArgumentParser) -> None:
    """Cómo se lee el PDF: modo, páginas, lotes y contraseña."""
    g = parser.add_argument_group("lectura del PDF")
    g.add_argument("--modo", choices=["auto", "documento", "texto"], default=MODO_LECTURA, help="cómo leer el PDF")
    g.add_argument("--paginas", help="rango de páginas a convertir, p. ej. 5-30")
    g.add_argument(
        "--paginas-por-lote", type=int, default=PAGINAS_POR_LOTE, help=f"páginas por llamada ({PAGINAS_POR_LOTE})"
    )
    g.add_argument("--contrasena", help="contraseña del PDF, si está protegido")


def _opciones_de_contenido(g: argparse._ArgumentGroup) -> None:
    """Qué lleva la presentación: idioma, público, tono, partes y figuras."""
    g.add_argument(
        "--max-diapositivas", type=int, default=MAX_DIAPOSITIVAS, help=f"sin portada ni cierre; 0 = automático ({MAX_DIAPOSITIVAS})"
    )
    g.add_argument("--idioma", default=IDIOMA, help=f"idioma de la presentación ({IDIOMA})")
    g.add_argument("--publico", default=PUBLICO, help=f"a quién va dirigida ({PUBLICO})")
    g.add_argument("--tono", default=TONO, help=f"tono de la redacción ({TONO})")
    g.add_argument("--sin-notas", action="store_true", help="no generar notas del ponente")
    g.add_argument("--sin-indice", action="store_true", help="no incluir diapositiva de índice")
    g.add_argument("--sin-cierre", action="store_true", help="no incluir diapositiva final")
    g.add_argument("--figuras", action="store_true", help="llevar imágenes del PDF a las diapositivas")
    g.add_argument(
        "--sin-verificar",
        action="store_true",
        help="no contrastar las cifras y siglas de las diapositivas con el PDF",
    )
    g.add_argument(
        "--planificar",
        action="store_true",
        help="antes de redactar, una llamada más lee el documento y reparte el contenido",
    )
    g.add_argument(
        "--sin-repesca",
        action="store_true",
        help="no reintentar las páginas que no hayan dado ninguna diapositiva",
    )
    g.add_argument(
        "--figuras-hueco",
        action="store_true",
        help="en vez de la imagen, deja un marco vacío con su forma para pegarla a mano",
    )
    g.add_argument(
        "--figuras-vectoriales",
        action="store_true",
        help="las figuras que son dibujos vectoriales (GRAFCET, diagramas, gráficas) van además "
        "como SVG editable en PowerPoint, con el PNG como alternativa; implica --figuras",
    )


def _opciones_de_lote_y_cache(g: argparse._ArgumentGroup) -> None:
    """Batch API, carpetas enteras y caché de lo ya generado."""
    g.add_argument(
        "--modo-lote",
        action="store_true",
        help="manda el trabajo por la Batch API: la mitad de precio, pero sin respuesta inmediata",
    )
    g.add_argument(
        "--recursivo",
        action="store_true",
        help="al convertir una carpeta, baja también a sus subcarpetas",
    )
    g.add_argument(
        "--sin-cache",
        action="store_true",
        help="no reutiliza ni guarda lo ya generado: pide todos los lotes otra vez",
    )
    g.add_argument(
        "--limpiar-cache",
        action="store_true",
        help="vacía la caché de conversiones y termina",
    )


def _opciones_de_extras(g: argparse._ArgumentGroup) -> None:
    """Guion de clase, resumen, figura elegida y preguntas de repaso."""
    g.add_argument(
        "--guion-de-clase",
        action="store_true",
        help="escribe además un guion de clase en Markdown, con las notas del ponente",
    )
    g.add_argument(
        "--exportar-pdf",
        action="store_true",
        help="exporta además la presentación a PDF (necesita LibreOffice)",
    )
    g.add_argument(
        "--resumen",
        action="store_true",
        help="escribe además un resumen en Markdown de lo expuesto, para publicarlo",
    )
    g.add_argument(
        "--figura",
        action="append",
        metavar="PAGINA=RUTA",
        default=[],
        help="sustituye la figura de esa página por una imagen tuya (repetible)",
    )
    g.add_argument(
        "--preguntas",
        metavar="N",
        type=int,
        default=0,
        help="añade N preguntas de repaso por bloque al final (0 = ninguna)",
    )
    g.add_argument(
        "--preguntas-destino",
        choices=("diapositivas", "documento", "ambos"),
        default="diapositivas",
        help="dónde van las preguntas: al final del .pptx, en un .md aparte, o las dos cosas",
    )


def _opciones_de_historial(g: argparse._ArgumentGroup) -> None:
    """Historial de conversiones."""
    g.add_argument(
        "--historial",
        action="store_true",
        help="muestra el historial de conversiones con el total del mes, y termina",
    )
    g.add_argument(
        "--borrar-historial",
        action="store_true",
        help="vacía el historial de conversiones y termina",
    )
    g.add_argument(
        "--sin-historial",
        action="store_true",
        help="no anota esta conversión en el historial",
    )


def _opciones_de_encargo(g: argparse._ArgumentGroup) -> None:
    """Bloques, rehacer, estimar, figuras sueltas, perfiles e instrucciones."""
    g.add_argument(
        "--bloques",
        default="",
        metavar="\"A | B | C\"",
        help="bloques temáticos de la presentación, separados por «|»; el modelo reparte el contenido entre ellos",
    )
    g.add_argument(
        "--listar-bloques",
        action="store_true",
        help="muestra los bloques que trae el índice del PDF y termina",
    )
    g.add_argument(
        "--rehacer",
        metavar="N",
        type=int,
        default=0,
        help="rehace la diapositiva N de un guion (--desde-guion) y vuelve a guardarlo",
    )
    g.add_argument(
        "--matiz",
        default="",
        help="qué cambiar al rehacer: un atajo (concreta, breve, simple, profunda, titular, dividir) o una frase",
    )
    g.add_argument(
        "--estimar",
        action="store_true",
        help="calcula lo que costaría la conversión (sin llamar a la API) y termina",
    )
    g.add_argument(
        "--listar-figuras",
        action="store_true",
        help="muestra las figuras que se detectan en el PDF, con su página y puntuación, y termina",
    )
    g.add_argument(
        "--exportar-figuras",
        metavar="CARPETA",
        type=Path,
        default=None,
        help="además de listarlas, guarda las figuras como PNG en esa carpeta",
    )
    g.add_argument(
        "--tope-coste",
        type=float,
        default=0.0,
        metavar="DÓLARES",
        help="para la conversión si el coste llega a esta cantidad (0 = sin tope)",
    )
    g.add_argument("--perfil", default="", help="perfil de redacción guardado (público, tono, instrucciones adicionales)")
    g.add_argument("--listar-perfiles", action="store_true", help="muestra los perfiles guardados y termina")
    g.add_argument(
        "--guardar-perfil",
        metavar="NOMBRE",
        default="",
        help="guarda --idioma/--publico/--tono/--instrucciones como perfil con ese nombre y termina",
    )
    g.add_argument("--instrucciones", default="", help="instrucciones adicionales libres, que se añaden al prompt")


def _opciones_de_diseno_y_salida(parser: argparse.ArgumentParser) -> None:
    """Plantillas, color, guion JSON y registro."""
    g = parser.add_argument_group("diseño y salida")
    g.add_argument(
        "--desde-pptx",
        action="store_true",
        help="el PDF viene de un PowerPoint: copiar cada página como diapositiva, sin usar la API",
    )
    g.add_argument(
        "--ecuaciones-editables",
        action="store_true",
        help="con --desde-pptx: las ecuaciones salen como ecuaciones de PowerPoint, no como imagen "
        "(el modelo las lee y las escribe en LaTeX; usa la API y necesita latex2mathml y mathml2omml)",
    )
    g.add_argument(
        "--plantilla",
        default=PLANTILLA,
        help="nombre (o ruta) de la plantilla de diseño; sin ella se usa la incorporada",
    )
    g.add_argument("--listar-plantillas", action="store_true", help="muestra las plantillas y termina")
    g.add_argument(
        "--crear-plantilla",
        type=Path,
        metavar="PPTX",
        help="deduce una plantilla a partir de una presentación existente y termina",
    )
    g.add_argument("--nombre-plantilla", help="nombre de la plantilla creada con --crear-plantilla")
    g.add_argument("--color", default="", help="color principal en hexadecimal; manda sobre la plantilla")
    g.add_argument("--guion-salida", type=Path, help="guarda además el guion en JSON")
    g.add_argument("--desde-guion", type=Path, help="construye el .pptx desde un guion JSON (sin llamar a la API)")
    g.add_argument("--unir", type=Path, nargs="+", metavar="PDF", help="une estos PDF al de entrada y convierte el resultado")
    g.add_argument("--modificar", metavar="ORDEN", help="aplica un cambio en lenguaje natural al guion de --desde-guion")
    g.add_argument("--traducir", metavar="IDIOMA", help="traduce el guion de --desde-guion y monta la presentación")
    g.add_argument("--comparar", nargs="+", metavar="MODELO", help="convierte con cada uno de estos modelos y compara")
    g.add_argument("-v", "--verbose", action="store_true", help="registro detallado")


def construir_parser() -> argparse.ArgumentParser:
    """Define la interfaz de línea de órdenes, agrupada por temas."""
    parser = argparse.ArgumentParser(
        prog="pdf_a_pptx.py",
        description="Convierte un PDF en una presentación .pptx con la API de Anthropic.",
        epilog=(
            "Ejemplos:\n"
            "  python pdf_a_pptx.py                              (modo interactivo)\n"
            "  python pdf_a_pptx.py apunte.pdf\n"
            "  python pdf_a_pptx.py apunte.pdf -o tema3.pptx --max-diapositivas 18\n"
            "  python pdf_a_pptx.py apunte.pdf --modelo claude-opus-5-5 --effort xhigh\n"
            "  python pdf_a_pptx.py apunte.pdf --paginas 10-25 --modo documento --figuras\n"
            "  python pdf_a_pptx.py apunte.pdf --plantilla umh-azul\n"
            "  python pdf_a_pptx.py --listar-plantillas\n"
            "  python pdf_a_pptx.py --crear-plantilla mi_presentacion.pptx\n"
            "  python pdf_a_pptx.py apunte.pdf --guion-salida guion.json\n"
            "  python pdf_a_pptx.py --desde-guion guion.json -o tema3.pptx\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("pdf", nargs="?", type=Path, help="PDF de entrada")
    parser.add_argument("-o", "--salida", type=Path, help="fichero .pptx de salida")

    _opciones_de_modelo(parser)
    _opciones_de_lectura(parser)
    g = parser.add_argument_group("contenido")
    _opciones_de_contenido(g)
    _opciones_de_lote_y_cache(g)
    _opciones_de_extras(g)
    _opciones_de_historial(g)
    _opciones_de_encargo(g)
    _opciones_de_diseno_y_salida(parser)
    return parser

def configurar(args: argparse.Namespace) -> Config:
    """Traduce los argumentos a una Config validada."""
    cfg = Config(
        pdf=args.pdf,
        salida=args.salida,
        modelo=args.modelo,
        effort=None if args.effort == "modelo" else args.effort,
        max_tokens=args.max_tokens,
        modo=args.modo,
        paginas_por_lote=args.paginas_por_lote,
        max_diapositivas=args.max_diapositivas,
        idioma=args.idioma,
        publico=args.publico,
        tono=args.tono,
        notas=not args.sin_notas,
        indice=not args.sin_indice,
        cierre=not args.sin_cierre,
        figuras=args.figuras or args.figuras_hueco or args.figuras_vectoriales,
        figuras_hueco=args.figuras_hueco,
        figuras_vectoriales=args.figuras_vectoriales,
        repesca=not args.sin_repesca,
        planificar=args.planificar,
        ecuaciones_editables=args.ecuaciones_editables,
        verificar=not args.sin_verificar,
        instrucciones=args.instrucciones,
        bloques=[b.strip() for b in args.bloques.split("|") if b.strip()],
        historial=not args.sin_historial,
        cache=not args.sin_cache,
        modo_lote=args.modo_lote,
        tope_coste=max(0.0, args.tope_coste),
        preguntas=max(0, args.preguntas),
        preguntas_destino=args.preguntas_destino,
        extras=[
            *(["guion-clase"] if args.guion_de_clase else []),
            *(["resumen"] if args.resumen else []),
            *(["pdf"] if args.exportar_pdf else []),
        ],
        figuras_propias=_figuras_propias(args.figura),
        plantilla=cargar_plantilla(args.plantilla),
        color=args.color,
        guion_salida=args.guion_salida,
        contrasena=args.contrasena,
        clave=args.clave,
    )

    # El perfil rellena lo que no se haya pedido explícitamente: lo que se
    # escribe en la orden manda sobre lo guardado.
    if args.perfil:
        perfil = cargar_perfil(args.perfil)
        if args.idioma == IDIOMA:
            cfg.idioma = perfil.idioma or cfg.idioma
        if args.publico == PUBLICO:
            cfg.publico = perfil.publico or cfg.publico
        if args.tono == TONO:
            cfg.tono = perfil.tono or cfg.tono
        if not args.instrucciones:
            cfg.instrucciones = perfil.instrucciones
        log.info("Perfil «%s»: %s", perfil.nombre, perfil.descripcion or "sin descripción")

    if cfg.max_tokens < 1000:
        raise ErrorDeUso("--max-tokens debe ser al menos 1000.")
    if cfg.paginas_por_lote < 1:
        raise ErrorDeUso("--paginas-por-lote debe ser 1 o más.")
    if cfg.max_diapositivas < 0:
        raise ErrorDeUso("--max-diapositivas debe ser 1 o más, o 0 para automático.")
    if cfg.color and not re.fullmatch(r"#?[0-9A-Fa-f]{6}", cfg.color):
        raise ErrorDeUso(f"--color debe ser un hexadecimal de 6 dígitos, no {cfg.color!r}.")

    if args.paginas:
        coincidencia = re.fullmatch(r"\s*(\d+)\s*(?:[-:]\s*(\d+))?\s*", args.paginas)
        if not coincidencia:
            raise ErrorDeUso(f"--paginas no se entiende: {args.paginas!r}. Usa «5-30» o «7».")
        primera = int(coincidencia.group(1))
        ultima = int(coincidencia.group(2) or primera)
        if primera < 1 or ultima < primera:
            raise ErrorDeUso(f"Rango de páginas inválido: {args.paginas!r}.")
        cfg.paginas = (primera, ultima)
    return cfg


def resolver_salida(indicada: Path | None, por_defecto: Path) -> Path:
    """
    Decide dónde se escribe el .pptx.

    Una ruta con carpeta se respeta tal cual. Un nombre suelto va a DIR_SALIDAS
    si se ha puesto una y se puede escribir en ella; si no, junto al PDF de
    origen, que es donde se espera encontrar lo que sale de él.
    """
    nombre = (indicada or por_defecto).name
    if indicada is not None and (indicada.is_absolute() or len(indicada.parts) > 1):
        return indicada.expanduser()

    if DIR_SALIDAS:
        carpeta = DIR_SALIDAS.expanduser()
        try:
            carpeta.mkdir(parents=True, exist_ok=True)
            return carpeta / nombre
        except OSError as exc:
            log.debug("No puedo usar la carpeta de salidas %s: %s", carpeta, exc)
    return por_defecto.parent / nombre


def listar_historial() -> int:
    """Enseña las conversiones anotadas y lo que llevas gastado este mes."""
    apuntes = leer_historial()
    if not apuntes:
        print(
            f"\nEl historial está vacío ({ruta_historial()}).\n"
            "Se anota una línea por conversión; con --sin-historial no se anota.\n"
        )
        return 0

    print(f"\n{len(apuntes)} conversión(es) anotadas en {ruta_historial()}:\n")
    print(f"  {'Fecha':<17}{'PDF':<30}{'Modelo':<20}{'Diap.':>6}{'Coste':>10}")
    for apunte in apuntes[:40]:
        fecha = apunte.fecha[:16].replace("T", " ")
        pdf = apunte.pdf if len(apunte.pdf) <= 28 else apunte.pdf[:27] + "…"
        modelo = apunte.modelo.removeprefix("claude-")
        print(
            f"  {fecha:<17}{pdf:<30}{modelo:<20}"
            f"{apunte.diapositivas:>6}{apunte.coste_escrito():>10}"
        )
    if len(apuntes) > 40:
        print(f"  … y {len(apuntes) - 40} más.")

    cuantas, total, incompleto = resumen_de_mes(apuntes)
    mes = datetime.now().strftime("%Y-%m")
    cifra = f"{total:.2f} $".replace(".", ",")
    coletilla = " (alguna sin tarifa conocida)" if incompleto else ""
    print(f"\nEste mes ({mes}): {cuantas} conversión(es), {cifra}{coletilla}.")
    print("Los costes son aproximados, con la tarifa del día de cada conversión.\n")
    return 0


def vaciar_historial() -> int:
    """Borra el historial de conversiones."""
    if borrar_historial():
        print(f"\nHistorial vaciado ({ruta_historial()}).\n")
    else:
        print("\nNo había historial que vaciar.\n")
    return 0


def listar_bloques(cfg: Config) -> int:
    """Enseña los bloques que trae el índice del PDF, listos para copiar."""
    if cfg.pdf is None:
        raise ErrorDeUso("Falta el PDF del que listar los bloques.")
    bloques = bloques_del_pdf(cfg.pdf, cfg.contrasena)
    if not bloques:
        print(
            f"\n«{cfg.pdf.name}» no trae marcadores (el índice lateral del lector de PDF).\n"
            "Puedes escribir los bloques a mano:\n"
            '  --bloques "Transporte neumático | Transporte mecánico | Trazabilidad"\n'
        )
        return 0
    print(f"\n{len(bloques)} bloque(s) en el índice de «{cfg.pdf.name}»:\n")
    for titulo, pagina in bloques:
        print(f"  pág. {pagina:>4}  {titulo}")
    print("\nPara usarlos tal cual:\n  --bloques \"" + " | ".join(t for t, _ in bloques) + '"\n')
    return 0


def rehacer_desde_argumentos(cfg: Config, args: argparse.Namespace) -> int:
    """Rehace una diapositiva de un guion guardado y lo vuelve a escribir."""
    if not args.desde_guion:
        raise ErrorDeUso("--rehacer trabaja sobre un guion ya generado: añade --desde-guion GUION.json")
    guion = cargar_guion(args.desde_guion)
    numero = args.rehacer
    if not 1 <= numero <= len(guion.diapositivas):
        raise ErrorDeUso(
            f"La diapositiva {numero} no existe: el guion tiene {len(guion.diapositivas)}."
        )
    if cfg.pdf is None:
        raise ErrorDeUso("Falta el PDF de origen: --rehacer necesita volver a mirar su página.")

    posicion = numero - 1
    vieja = guion.diapositivas[posicion]
    vecinas = [d.titulo for d in guion.diapositivas[max(0, posicion - 2) : posicion + 3] if d is not vieja]
    info = analizar_pdf(cfg.pdf, cfg.contrasena)
    modo = decidir_modo(info, cfg.modo)
    ajustar_max_tokens(cfg)

    log.info("Rehaciendo la diapositiva %d: «%s»", numero, vieja.titulo)
    cliente = crear_cliente(cfg.clave)
    nueva = rehacer_diapositiva(cliente, cfg, vieja, args.matiz, vecinas, modo)
    guion.diapositivas[posicion] = nueva

    destino = guardar_guion(guion, args.desde_guion, sobrescribir=True)
    log.info("✓ «%s»\n  Guion actualizado en %s\n  %s", nueva.titulo, destino, cfg.contador.resumen())
    coste = cfg.contador.coste_escrito(cfg.modelo)
    if coste:
        log.info("  %s", coste)
    return 0


def _figuras_propias(crudos: Sequence[str]) -> dict[int, str]:
    """
    Traduce los «--figura 7=mapa.png» a {página: ruta}.

    Se comprueba aquí que el fichero existe y se puede leer, para fallar al
    arrancar y no a mitad del montaje, con la conversión ya pagada.
    """
    propias: dict[int, str] = {}
    for crudo in crudos or ():
        if "=" not in crudo:
            raise ErrorDeUso(f"«--figura {crudo}» se escribe así: --figura 7=ruta/imagen.png")
        pagina, _, ruta = crudo.partition("=")
        try:
            numero = int(pagina.strip())
        except ValueError as exc:
            raise ErrorDeUso(f"«{pagina.strip()}» no es un número de página.") from exc
        if numero < 1:
            raise ErrorDeUso("Las páginas se cuentan desde 1.")
        cargar_figura_propia(ruta.strip())  # si no vale, que se sepa ahora
        propias[numero] = str(Path(ruta.strip()).expanduser())
    return propias


def estimar_desde_argumentos(cfg: Config) -> int:
    """Enseña lo que costaría la conversión, y con qué otros modelos, sin gastar nada."""
    if cfg.pdf is None:
        raise ErrorDeUso("Falta el PDF que estimar.")
    info = analizar_pdf(cfg.pdf, cfg.contrasena)
    modo = decidir_modo(info, cfg.modo)
    estimacion = estimar_tokens(cfg, info, modo)

    print(f"\n{cfg.pdf.name}: {estimacion.resumen(cfg.modelo)}")
    previstas = prever_diapositivas(cfg, info, leer_historial())
    print(f"Diapositivas: {previstas.escrito()} · según {previstas.origen}")
    if previstas.recortado:
        print(f"  El máximo ({cfg.max_diapositivas}) se queda corto: con {previstas.sugerido} no se recortaría nada.")
    costes = comparar_modelos(estimacion, cfg.modelo)
    if costes:
        print("\nCon cada modelo:")
        for nombre, dolares in costes:
            marca = "→" if nombre == cfg.modelo else " "
            cifra = f"{dolares:.2f} $".replace(".", ",") if dolares >= 0.01 else "<0,01 $"
            print(f"  {marca} {nombre:<22} ~{cifra}")
    print(
        "\nEs una estimación, no un presupuesto: depende de cuánto texto tenga cada\n"
        "página de verdad y de lo que el modelo decida escribir. Los reintentos no\n"
        "se cuentan. El coste real se enseña al terminar la conversión.\n"
    )
    return 0


def listar_figuras(cfg: Config, exportar: Path | None = None) -> int:
    """Enseña las figuras que se detectan en el PDF, y opcionalmente las guarda."""
    if cfg.pdf is None:
        raise ErrorDeUso("Falta el PDF del que listar las figuras.")
    figuras = catalogo_de_figuras(cfg.pdf, cfg.contrasena, cfg.paginas)
    if not figuras:
        print("\nNo se ha detectado ninguna figura aprovechable.")
        if _pymupdf() is None:
            print("Instala PyMuPDF (pip install pymupdf) para reconocer los esquemas vectoriales.")
        return 0

    print(f"\n{len(figuras)} figura(s) en «{cfg.pdf.name}»:\n")
    print(f"  {'Pág.':>5}  {'Tipo':<10} {'Tamaño':>12}  {'Punt.':>6}  Rótulo")
    for figura in figuras:
        print(
            f"  {figura.pagina:>5}  {figura.tipo:<10} "
            f"{f'{figura.ancho}×{figura.alto}':>12}  {figura.puntuacion:>6.2f}  "
            f"{(figura.rotulo or '')[:48]}"
        )

    if exportar is not None:
        exportar.mkdir(parents=True, exist_ok=True)
        for numero, figura in enumerate(figuras, 1):
            extension = "jpg" if figura.datos.startswith(b"\xff\xd8") else "png"
            destino = exportar / f"p{figura.pagina:03d}-{numero:02d}-{figura.tipo}.{extension}"
            destino.write_bytes(figura.datos)
        print(f"\n{len(figuras)} imagen(es) en {exportar}")
    print()
    return 0


@dataclass(slots=True)
class ResultadoDeFichero:
    """Cómo ha acabado la conversión de un PDF, dentro de una cola."""

    pdf: Path
    salida: Path | None = None
    diapositivas: int = 0
    coste: float | None = None
    segundos: float = 0.0
    error: str = ""

    @property
    def bien(self) -> bool:
        return self.salida is not None and not self.error


def pdfs_de_carpeta(carpeta: Path, recursivo: bool = False) -> list[Path]:
    """
    Los PDF de una carpeta, en orden alfabético.

    Se saltan los ocultos y los que empiezan por «~» (los temporales que deja
    Word y compañía). Sin `recursivo`, solo el primer nivel: una carpeta de
    asignatura suele tener los PDF arriba y los recursos en subcarpetas.
    """
    if not carpeta.is_dir():
        raise ErrorDeUso(f"«{carpeta}» no es una carpeta.")
    patron = "**/*.pdf" if recursivo else "*.pdf"
    encontrados = [
        ruta
        for ruta in carpeta.glob(patron)
        if ruta.is_file() and not ruta.name.startswith((".", "~"))
    ]
    return sorted(encontrados, key=lambda p: str(p).lower())


def convertir_uno(cfg: Config) -> ResultadoDeFichero:
    """Un PDF de una cola, con su propio fichero de registro (ver `_convertir_uno`)."""
    assert cfg.pdf is not None
    with RegistroEnFichero(cfg.pdf.stem):
        return _convertir_uno(cfg)


def _convertir_uno(cfg: Config) -> ResultadoDeFichero:
    """
    Convierte un PDF y devuelve cómo ha ido, sin escribir en el registro final.

    Es el cuerpo que comparten la conversión suelta y la de una carpeta entera:
    así una cola de diez ficheros hace exactamente lo mismo que diez
    conversiones sueltas, sin una segunda versión del flujo que se desincronice.
    """
    assert cfg.pdf is not None
    inicio = time.monotonic()
    info = analizar_pdf(cfg.pdf, cfg.contrasena)
    modo = decidir_modo(info, cfg.modo)
    ajustar_max_tokens(cfg)
    if aviso := aviso_notas(cfg):
        log.warning(aviso)

    cliente = crear_cliente(cfg.clave)
    guion = generar_guion(cliente, cfg, info, modo)

    if cfg.guion_salida:
        destino = guardar_guion(guion, _ruta_de_guion_nuevo(cfg.guion_salida))
        log.info("Guion guardado en %s", destino)

    constructor = ConstructorPptx(cfg)
    constructor.construir(guion)
    salida = constructor.guardar(resolver_salida(cfg.salida, cfg.pdf.with_suffix(".pptx")))

    if guion.preguntas and cfg.preguntas_destino in ("documento", "ambos"):
        documento = guardar_preguntas(guion, guion.preguntas, salida)
        log.info("  %d preguntas de repaso en %s", len(guion.preguntas), documento.name)
    for extra in guardar_extras(cfg, guion, salida):
        log.info("  %s", extra.name)

    segundos = time.monotonic() - inicio
    anotar_conversion(cfg, guion, salida, segundos, info.paginas)
    return ResultadoDeFichero(
        pdf=cfg.pdf,
        salida=salida,
        diapositivas=len(constructor.presentacion.slides),
        coste=cfg.contador.coste(cfg.modelo),
        segundos=segundos,
    )


CARPETA_PPTX: Final[str] = "pptx"


# ── Unir, traducir y comparar ───────────────────────────────────────────────


def unir_pdfs(rutas: Sequence[Path], destino: Path) -> Path:
    """
    Junta varios PDF en uno, en el orden dado y con un marcador por fichero, que
    la conversión puede usar como bloques. No pisa nada: devuelve la ruta escrita.
    """
    if len(rutas) < 2:
        raise ErrorDeUso("Para unir hacen falta al menos dos PDF.")
    escritor = PdfWriter()
    for ruta in rutas:
        lector = abrir_pdf(ruta)  # avisa con claridad si falta o está protegido
        escritor.append(lector, outline_item=ruta.stem)
    destino = ruta_libre(destino)
    with destino.open("wb") as fichero:
        escritor.write(fichero)
    return destino


SUFIJOS_DE_TEXTO: Final[tuple[str, ...]] = (".md", ".markdown", ".txt")


def texto_a_pdf(ruta: Path, destino: Path | None = None) -> Path:
    """
    Convierte un .md o .txt en un PDF sencillo para poder usarlo como entrada.

    Respeta los títulos (#), las listas y los bloques de código; no pretende
    reproducir el formato. Con letra estándar de PDF: lo que no sea latino sale
    como «?», y las tablas de Markdown quedan como texto.
    """
    fitz = _pymupdf()
    if fitz is None:
        raise ErrorDeUso("Leer Markdown o texto necesita PyMuPDF (pip install pymupdf).")
    try:
        lineas = ruta.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        raise ErrorDeUso(f"No puedo leer «{ruta.name}» como texto UTF-8: {exc}") from exc
    if not any(linea.strip() for linea in lineas):
        raise ErrorDeUso(f"«{ruta.name}» está vacío.")

    ancho, alto, margen = 595.0, 842.0, 56.0
    utiles = ancho - 2 * margen
    documento = fitz.open()
    pagina = None
    y = alto

    def poner(texto: str, letra: str, tamano: float, sangria: float = 0.0, antes: float = 0.0) -> None:
        nonlocal pagina, y
        y += antes
        for trozo in _ajustar_linea(fitz, texto, letra, tamano, utiles - sangria):
            if pagina is None or y + tamano * 1.3 > alto - margen:
                pagina = documento.new_page(width=ancho, height=alto)
                y = margen
            y += tamano * 1.3
            pagina.insert_text((margen + sangria, y), trozo, fontname=letra, fontsize=tamano)

    en_codigo = False
    for linea in lineas:
        if linea.strip().startswith("```"):
            en_codigo = not en_codigo
            continue
        if en_codigo:
            poner(linea.replace("\t", "    "), "cour", 9.0, 12.0)
            continue
        limpia = linea.strip()
        if not limpia:
            y += 5
            continue
        titulo = re.match(r"(#{1,3})\s+(.*)", limpia)
        if titulo:
            nivel = len(titulo[1])
            poner(titulo[2], "hebo", (20.0, 16.0, 13.0)[nivel - 1], antes=8.0)
        elif re.match(r"[-*+]\s+", limpia):
            sangria = 12.0 + (len(linea) - len(linea.lstrip())) * 3.0
            poner("• " + re.sub(r"^[-*+]\s+", "", limpia), "helv", 11.0, sangria)
        else:
            poner(limpia, "helv", 11.0)
    destino = ruta_libre(destino or ruta.with_suffix(".pdf"))
    documento.save(str(destino))
    documento.close()
    return destino


def _ajustar_linea(fitz: Any, texto: str, letra: str, tamano: float, ancho: float) -> list[str]:
    """Parte un texto en renglones que quepan en `ancho`."""
    texto = texto.replace("**", "").replace("__", "").replace("`", "")
    renglones: list[str] = []
    actual = ""
    for palabra in texto.split(" "):
        prueba = f"{actual} {palabra}" if actual else palabra
        if actual and fitz.get_text_length(prueba, fontname=letra, fontsize=tamano) > ancho:
            renglones.append(actual)
            actual = palabra
        else:
            actual = prueba
    return [*renglones, actual]


def modificar_guion(
    cliente: anthropic.Anthropic, cfg: Config, guion: Guion, orden: str
) -> int:
    """
    Aplica una orden en lenguaje natural a todo el guion («pon los títulos como
    pregunta», «acorta los puntos»). Una consulta corta por diapositiva con texto;
    las de código y tabla no se tocan. Devuelve cuántas ha cambiado.
    """
    orden = orden.strip()
    if not orden:
        raise ErrorDeUso("Escribe qué quieres cambiar.")
    candidatas = [
        (i, d) for i, d in enumerate(guion.diapositivas)
        if d.tipo in ("contenido", "seccion") and not d.codigo and not d.tabla
    ]
    cambiadas = 0
    for n, (i, vieja) in enumerate(candidatas, 1):
        comprobar_cancelacion(cfg)
        vecinas = [d.titulo for d in guion.diapositivas[max(0, i - 2) : i + 3] if d is not vieja]
        instrucciones = prompt_rehacer(cfg, vieja, orden, vecinas) + (
            "\n\nEste cambio se aplica a TODA la presentación: haz solo lo pedido y deja "
            "igual lo que no tenga que cambiar. No tienes el documento original: no añadas datos."
        )
        datos = llamar_modelo(
            cliente,
            cfg,
            sistema=prompt_sistema(cfg),
            contenido=[{"type": "text", "text": instrucciones}],
            esquema=ESQUEMA_DIAPOSITIVA,
            etiqueta=f"modificar {n}/{len(candidatas)}",
        )
        nuevas = convertir_diapositivas([datos.get("diapositiva")])
        if not nuevas:
            continue
        nueva = nuevas[0]
        nueva.pagina = vieja.pagina
        nueva.seccion = vieja.seccion
        nueva.sin_figura, nueva.figura = vieja.sin_figura, vieja.figura
        nueva.figura_propia, nueva.recorte = vieja.figura_propia, vieja.recorte
        if nueva.tipo != vieja.tipo:  # la orden no cambia la estructura
            nueva.tipo = vieja.tipo
        guion.diapositivas[i] = nueva
        cambiadas += 1
    return cambiadas


TEXTOS_POR_LLAMADA: Final[int] = 120

ESQUEMA_TRADUCCION: Final[dict[str, Any]] = {
    "type": "object",
    "properties": {"traducciones": {"type": "array", "items": {"type": "string"}}},
    "required": ["traducciones"],
    "additionalProperties": False,
}


def _huecos_de_texto(guion: Guion) -> list[tuple[str, Callable[[str], None]]]:
    """Cada texto traducible del guion y cómo volver a ponerlo. El código no se toca."""
    huecos: list[tuple[str, Callable[[str], None]]] = []

    def atributo(objeto: Any, nombre: str) -> None:
        if texto := getattr(objeto, nombre):
            huecos.append((texto, lambda nuevo: setattr(objeto, nombre, nuevo)))

    def en_posicion(textos: list[str], i: int) -> Callable[[str], None]:
        def poner(nuevo: str) -> None:
            textos[i] = nuevo

        return poner

    def lista(textos: list[str]) -> None:
        huecos.extend((texto, en_posicion(textos, i)) for i, texto in enumerate(textos) if texto)

    for nombre in ("titulo", "subtitulo", "cierre_titulo"):
        atributo(guion, nombre)
    lista(guion.indice)
    lista(guion.cierre_puntos)
    for d in guion.diapositivas:
        for nombre in ("titulo", "subtitulo", "remate", "notas", "seccion"):
            atributo(d, nombre)
        for punto in d.puntos:
            atributo(punto, "texto")
        for fila in d.tabla:
            lista(fila)
    for pregunta in guion.preguntas:
        atributo(pregunta, "enunciado")
        atributo(pregunta, "porque")
        lista(pregunta.opciones)
    return huecos


def traducir_guion(cliente: anthropic.Anthropic, cfg: Config, guion: Guion, idioma: str) -> Guion:
    """
    Traduce el guion en el sitio. Cada texto distinto se pide una sola vez, así
    un título que se repite en el índice y en una sección queda igual.
    """
    huecos = _huecos_de_texto(guion)
    unicos = list(dict.fromkeys(texto for texto, _ in huecos))
    sistema = (
        f"Traduces al {idioma} los textos de una presentación docente. Devuelve en «traducciones» "
        "exactamente un elemento por cada texto recibido y en el mismo orden. No traduzcas código, "
        "nombres de órdenes, siglas técnicas ni fórmulas, y no añadas ni quites información."
    )
    hechas: dict[str, str] = {}
    tandas = range(0, len(unicos), TEXTOS_POR_LLAMADA)
    for n, desde in enumerate(tandas, 1):
        tanda = unicos[desde : desde + TEXTOS_POR_LLAMADA]
        etiqueta = f"traducción {n}/{len(tandas)}"
        log.info("→ %s", etiqueta)
        datos = llamar_modelo(
            cliente,
            cfg,
            sistema=sistema,
            contenido=[{"type": "text", "text": json.dumps(tanda, ensure_ascii=False)}],
            esquema=ESQUEMA_TRADUCCION,
            etiqueta=etiqueta,
        )
        nuevos = datos.get("traducciones") or []
        if len(nuevos) != len(tanda):
            raise ErrorDeUso(
                f"La {etiqueta} ha devuelto {len(nuevos)} textos en vez de {len(tanda)}: no la aplico."
            )
        hechas.update(zip(tanda, map(str, nuevos), strict=True))
    for texto, poner in huecos:
        poner(hechas[texto])
    cfg.idioma = idioma
    return guion


def comparar_conversion(cfg: Config, modelos: Sequence[str]) -> list[tuple[str, ResultadoDeFichero]]:
    """Convierte el mismo PDF con cada modelo, a ficheros distintos, y resume coste y tamaño."""
    assert cfg.pdf is not None
    if len(set(modelos)) < 2:
        raise ErrorDeUso("Para comparar hacen falta dos modelos distintos.")
    base = cfg.salida or cfg.pdf.with_suffix(".pptx")
    hechos: list[tuple[str, ResultadoDeFichero]] = []
    for modelo in dict.fromkeys(modelos):
        comprobar_cancelacion(cfg)
        log.info("\n── %s ──", modelo)
        suyo = replace(
            cfg,
            modelo=modelo,
            salida=base.with_name(f"{base.stem}-{modelo}.pptx"),
            guion_salida=None,
            contador=Contador(),
        )
        hechos.append((modelo, convertir_uno(suyo)))
    log.info("\nComparación:")
    for modelo, r in hechos:
        coste = "sin tarifa" if r.coste is None else f"{r.coste:.2f} $".replace(".", ",")
        log.info(
            "  %s · %d diapositivas · %s · %.0f s · %s",
            modelo,
            r.diapositivas,
            coste,
            r.segundos,
            r.salida.name if r.salida else r.error,
        )
    return hechos

# Por PDF: (figuras descartadas, figuras elegidas por página), ambas por huella.
FigurasPorPdf = dict[Path, tuple[set[int], dict[int, int]]]


def _con_figuras_de(cfg: Config, ruta: Path, figuras_por_pdf: FigurasPorPdf | None, **cambios: Any) -> Config:
    """La Config de un PDF de la cola: sus cambios y, si las tiene, sus decisiones de figuras."""
    if figuras_por_pdf and ruta in figuras_por_pdf:
        excluidas, elegidas = figuras_por_pdf[ruta]
        cambios["figuras_excluidas"] = set(excluidas)
        cambios["figuras_elegidas"] = dict(elegidas)
    return replace(cfg, pdf=ruta, **cambios)


def carpeta_de_presentaciones(carpeta: Path) -> Path:
    """`carpeta/pptx`, creándola si no existe: ahí van los .pptx de una carpeta entera."""
    destino = carpeta.expanduser() / CARPETA_PPTX
    try:
        destino.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ErrorDeUso(f"No puedo crear la carpeta «{destino}»: {exc}") from exc
    return destino


def convertir_carpeta(
    cfg: Config,
    rutas: Sequence[Path],
    progreso: Callable[[int, int, Path], None] | None = None,
    al_acabar: Callable[[ResultadoDeFichero], None] | None = None,
    carpeta: Path | None = None,
    figuras_por_pdf: FigurasPorPdf | None = None,
) -> list[ResultadoDeFichero]:
    """
    Convierte varios PDF seguidos, sin que uno malo se lleve a los demás.

    Cada fichero va con su propia Config —su PDF, su salida y su contador—, de
    modo que el coste y los avisos no se mezclan entre uno y otro. Un fallo se
    anota y se sigue: en una cola de diez, pararse en el tercero sería lo peor
    que podría pasar.

    Si se da la `carpeta` elegida, todos los .pptx se escriben en `carpeta/pptx`
    (que se crea si falta), también con subcarpetas. Sin ella, rige
    `resolver_salida`.

    `figuras_por_pdf` lleva, por PDF, las figuras descartadas y las elegidas
    (huellas, como en la galería); los PDF que no estén usan las de `cfg`.
    """
    destino = carpeta_de_presentaciones(carpeta) if carpeta is not None else None
    if cfg.modo_lote:
        return _convertir_carpeta_por_lotes(cfg, rutas, progreso, al_acabar, destino, figuras_por_pdf)

    resultados: list[ResultadoDeFichero] = []
    gastado_cola = 0.0  # dólares de los PDF ya convertidos, para el tope de coste
    for numero, ruta in enumerate(rutas, 1):
        comprobar_cancelacion(cfg)
        _comprobar_tope(cfg.tope_coste, gastado_cola)
        if progreso is not None:
            progreso(numero, len(rutas), ruta)
        log.info("\n[%d/%d] %s", numero, len(rutas), ruta.name)

        suyo = _con_figuras_de(
            cfg,
            ruta,
            figuras_por_pdf,
            # Cada uno con su nombre; si se fijó uno a mano, se ignora: no se
            # pueden escribir diez presentaciones sobre el mismo fichero.
            salida=destino / f"{ruta.stem}.pptx" if destino is not None else None,
            guion_salida=cfg.guion_salida.parent / f"{ruta.stem}.json" if cfg.guion_salida else None,
            contador=Contador(),
            coste_previo=gastado_cola,
        )
        try:
            resultado = convertir_uno(suyo)
        except Cancelado:
            raise
        except (ErrorDeUso, Exception) as exc:  # noqa: BLE001 - un PDF roto no para la cola
            log.warning("   ⚠ %s: %s", ruta.name, exc)
            resultado = ResultadoDeFichero(pdf=ruta, error=str(exc))
        else:
            log.info(
                "   ✓ %s · %d diapositivas · %.0f s",
                resultado.salida.name if resultado.salida else "",
                resultado.diapositivas,
                resultado.segundos,
            )
        resultados.append(resultado)
        gastado_cola += resultado.coste or 0.0
        if al_acabar is not None:
            al_acabar(resultado)
    return resultados


def _convertir_carpeta_por_lotes(
    cfg: Config,
    rutas: Sequence[Path],
    progreso: Callable[[int, int, Path], None] | None,
    al_acabar: Callable[[ResultadoDeFichero], None] | None,
    destino: Path | None = None,
    figuras_por_pdf: FigurasPorPdf | None = None,
) -> list[ResultadoDeFichero]:
    """El modo lote de una carpeta, con su fichero de registro."""
    with RegistroEnFichero("lote-carpeta"):
        return _por_lotes(cfg, rutas, progreso, al_acabar, destino, figuras_por_pdf)


def _por_lotes(
    cfg: Config,
    rutas: Sequence[Path],
    progreso: Callable[[int, int, Path], None] | None,
    al_acabar: Callable[[ResultadoDeFichero], None] | None,
    destino: Path | None = None,
    figuras_por_pdf: FigurasPorPdf | None = None,
) -> list[ResultadoDeFichero]:
    """
    Lo mismo que `convertir_carpeta`, pero con la Batch API: mitad de precio.

    El reparto del trabajo cambia por completo: primero se generan TODOS los
    guiones por rondas de envío, y solo después se montan las presentaciones.
    Montar no cuesta nada y es rápido, así que no merece la pena intercalarlo.
    """
    inicio = time.monotonic()
    cliente = crear_cliente(cfg.clave)
    guiones = generar_guiones_por_lotes(
        cliente,
        cfg,
        rutas,
        progreso=lambda texto: log.info("   %s", texto),
    )

    resultados: list[ResultadoDeFichero] = []
    reparto = (time.monotonic() - inicio) / max(1, len(guiones))
    # El contador es uno solo para todo el envío; se reparte a partes iguales
    # para que cada fichero tenga una cifra orientativa en el historial.
    coste_total = cfg.contador.coste(cfg.modelo, por_lotes=True)
    por_fichero = (coste_total / len(guiones)) if (coste_total and guiones) else None

    for numero, ruta in enumerate(rutas, 1):
        if progreso is not None:
            progreso(numero, len(rutas), ruta)
        guion = guiones.get(ruta)
        if guion is None:
            resultado = ResultadoDeFichero(pdf=ruta, error="No he podido generar su guion.")
        else:
            suyo = _con_figuras_de(
                cfg,
                ruta,
                figuras_por_pdf,
                salida=destino / f"{ruta.stem}.pptx" if destino is not None else None,
                contador=Contador(),
            )
            try:
                constructor = ConstructorPptx(suyo)
                constructor.construir(guion)
                salida = constructor.guardar(
                    resolver_salida(suyo.salida, ruta.with_suffix(".pptx"))
                )
                if guion.preguntas and cfg.preguntas_destino in ("documento", "ambos"):
                    guardar_preguntas(guion, guion.preguntas, salida)
                guardar_extras(suyo, guion, salida)
                anotar_conversion(suyo, guion, salida, reparto, 0)
                resultado = ResultadoDeFichero(
                    pdf=ruta,
                    salida=salida,
                    diapositivas=len(constructor.presentacion.slides),
                    coste=por_fichero,
                    segundos=reparto,
                )
                log.info("   ✓ %s · %d diapositivas", salida.name, resultado.diapositivas)
            except Exception as exc:  # noqa: BLE001 - un montaje fallido no para el resto
                log.warning("   ⚠ %s: %s", ruta.name, exc)
                resultado = ResultadoDeFichero(pdf=ruta, error=str(exc))
        resultados.append(resultado)
        if al_acabar is not None:
            al_acabar(resultado)
    return resultados


def resumen_de_carpeta(resultados: Sequence[ResultadoDeFichero]) -> str:
    """Una línea con cómo ha ido la cola entera."""
    bien = [r for r in resultados if r.bien]
    mal = [r for r in resultados if not r.bien]
    total = sum(r.coste or 0.0 for r in bien)
    cifra = f"{total:.2f} $".replace(".", ",") if total >= 0.01 else "menos de 0,01 $"
    partes = [f"{len(bien)} de {len(resultados)} convertidos", cifra]
    if mal:
        partes.append(f"{len(mal)} con problemas: " + ", ".join(r.pdf.name for r in mal[:3]))
    return " · ".join(partes)


def ejecutar_carpeta(cfg: Config, args: argparse.Namespace) -> int:
    """Convierte todos los PDF de una carpeta, uno detrás de otro."""
    assert cfg.pdf is not None
    rutas = pdfs_de_carpeta(cfg.pdf, args.recursivo)
    if not rutas:
        donde = "ni en sus subcarpetas" if args.recursivo else "(prueba con --recursivo)"
        print(f"\nNo hay ningún PDF en «{cfg.pdf}» {donde}.\n")
        return 0

    if cfg.modo_lote:
        print(
            "\nModo lote: se manda todo junto a la Batch API y se recoge cuando esté.\n"
            "Cuesta la mitad; casi siempre tarda menos de una hora, y el tope son 24.\n"
            "En modo lote no se repescan las páginas que se queden sin diapositiva."
        )
    print(f"\n{len(rutas)} PDF por convertir en «{cfg.pdf.name}»:\n")
    for ruta in rutas:
        print(f"  · {ruta.name}")
    print()

    inicio = time.monotonic()
    resultados = convertir_carpeta(cfg, rutas, carpeta=cfg.pdf)
    log.info(
        "\n%s · %.0f s",
        resumen_de_carpeta(resultados),
        time.monotonic() - inicio,
    )
    fallidos = [r for r in resultados if not r.bien]
    if fallidos:
        log.warning("Han quedado sin convertir:")
        for resultado in fallidos:
            log.warning("  · %s: %s", resultado.pdf.name, resultado.error)
        log.warning(
            "Lo ya generado de los demás está en la caché: al repetir, solo se pagan estos."
        )
    log.info("Revisa los resultados antes de usarlos: los ha redactado un modelo de lenguaje.")
    return 1 if fallidos else 0


def ejecutar(cfg: Config) -> int:
    """El flujo principal, dejando además el registro en un fichero."""
    with RegistroEnFichero(cfg.pdf.stem if cfg.pdf else "conversion") as registro:
        codigo = _ejecutar(cfg)
    if registro.ruta:
        log.info("  Registro: %s", registro.ruta)
    return codigo


def _ejecutar(cfg: Config) -> int:
    """Flujo principal: guion (del PDF o de un JSON) → .pptx."""
    if cfg.pdf is None:
        raise ErrorDeUso("Falta el PDF de entrada.")

    info = analizar_pdf(cfg.pdf, cfg.contrasena)
    log.info(
        "PDF: %d páginas, %.1f MB, ~%.0f caracteres por página%s",
        info.paginas,
        info.megabytes,
        info.caracteres_por_pagina,
        " (parece escaneado)" if info.parece_escaneado else "",
    )
    modo = decidir_modo(info, cfg.modo)
    ajustar_max_tokens(cfg)
    log.info("Previsión: %s", estimar_tokens(cfg, info, modo).resumen(cfg.modelo))

    inicio = time.monotonic()
    cliente = crear_cliente(cfg.clave)
    guion = generar_guion(cliente, cfg, info, modo)

    if cfg.guion_salida:
        destino = guardar_guion(guion, _ruta_de_guion_nuevo(cfg.guion_salida))
        log.info("Guion guardado en %s", destino)

    constructor = ConstructorPptx(cfg)
    constructor.construir(guion)
    salida = constructor.guardar(resolver_salida(cfg.salida, cfg.pdf.with_suffix(".pptx")))

    log.info(
        "\n✓ %s · %d diapositivas · plantilla «%s» · %.0f s\n  %s\n  %s",
        salida.name,
        len(constructor.presentacion.slides),
        cfg.plantilla.nombre,
        time.monotonic() - inicio,
        salida.parent,
        cfg.contador.resumen(),
    )
    if cfg.contador.llamadas == 0:
        log.info("  Todo estaba en la caché: esta conversión no ha costado nada.")
    else:
        coste = cfg.contador.coste_escrito(cfg.modelo)
        if coste:
            log.info("  %s", coste)

    if guion.preguntas and cfg.preguntas_destino in ("documento", "ambos"):
        documento = guardar_preguntas(guion, guion.preguntas, salida)
        log.info("  %d preguntas de repaso en %s", len(guion.preguntas), documento.name)

    for extra in guardar_extras(cfg, guion, salida):
        log.info("  %s", extra.name)

    anotar_conversion(cfg, guion, salida, time.monotonic() - inicio, info.paginas)
    log.info("  Revisa el resultado antes de usarlo: lo ha redactado un modelo de lenguaje.")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada: argumentos, modo interactivo y gestión de errores."""
    cargar_env(Path(__file__).resolve().parent)
    parser = construir_parser()
    args = parser.parse_args(argv)
    configurar_registro(args.verbose)

    try:
        if args.listar_claves:
            return listar_claves()
        if args.listar_perfiles:
            return listar_perfiles()
        if args.guardar_perfil:
            return guardar_perfil_desde_argumentos(args)
        if args.comprobar_clave:
            return comprobar_clave_elegida(args.clave)
        if args.listar_modelos:
            return listar_modelos(args.clave)
        if args.listar_plantillas:
            return listar_plantillas()
        if args.crear_plantilla:
            return crear_plantilla_desde_pptx(args.crear_plantilla, args.nombre_plantilla, None)

        cfg = configurar(args)
        if args.unir:
            if cfg.pdf is None:
                raise ErrorDeUso("--unir necesita además el primer PDF.")
            cfg.pdf = unir_pdfs([cfg.pdf, *args.unir], cfg.pdf.with_name(f"{cfg.pdf.stem}-unido.pdf"))
            log.info("PDF unido: %s", cfg.pdf)
        if cfg.pdf is not None and cfg.pdf.is_file() and cfg.pdf.suffix.lower() in SUFIJOS_DE_TEXTO:
            cfg.pdf = texto_a_pdf(cfg.pdf)
            log.info("Texto convertido a PDF: %s", cfg.pdf)
        if (args.traducir or args.modificar) and not args.desde_guion:
            raise ErrorDeUso("--traducir y --modificar trabajan sobre un guion: añade --desde-guion GUION.json")
        if args.comparar:
            if cfg.pdf is None:
                raise ErrorDeUso("--comparar necesita un PDF.")
            comparar_conversion(cfg, args.comparar)
            return 0

        if args.listar_bloques:
            return listar_bloques(cfg)
        if args.historial:
            return listar_historial()
        if args.borrar_historial:
            return vaciar_historial()
        if cfg.pdf is not None and cfg.pdf.is_dir():
            return ejecutar_carpeta(cfg, args)
        if args.limpiar_cache:
            cuantas = vaciar_cache()
            print(
                f"\nCaché vaciada: {cuantas} conversión(es) guardadas en {carpeta_cache()}.\n"
                if cuantas
                else "\nLa caché ya estaba vacía.\n"
            )
            return 0
        if args.rehacer:
            return rehacer_desde_argumentos(cfg, args)
        if args.estimar:
            return estimar_desde_argumentos(cfg)
        if args.listar_figuras or args.exportar_figuras:
            return listar_figuras(cfg, args.exportar_figuras)

        # Reconstrucción desde un guion ya revisado: no se llama a la API.
        if args.desde_guion:
            guion = cargar_guion(args.desde_guion)
            origen = args.desde_guion
            if args.modificar:
                hechas = modificar_guion(crear_cliente(cfg.clave), cfg, guion, args.modificar)
                origen = guardar_guion(guion, origen.with_name(f"{origen.stem}-mod.json"))
                log.info("Guion modificado (%d diapositivas): %s", hechas, origen)
            if args.traducir:
                traducir_guion(crear_cliente(cfg.clave), cfg, guion, args.traducir)
                origen = guardar_guion(
                    guion, origen.with_name(f"{origen.stem}-{args.traducir}.json")
                )
                log.info("Guion traducido: %s", origen)
            constructor = ConstructorPptx(cfg)
            constructor.construir(guion)
            salida = constructor.guardar(
                resolver_salida(cfg.salida, origen.with_suffix(".pptx"))
            )
            log.info(
                "✓ %s · plantilla «%s» (desde %s)\n  %s",
                salida.name,
                cfg.plantilla.nombre,
                args.desde_guion.name,
                salida.parent,
            )
            return 0

        if args.desde_pptx:
            if cfg.pdf is None:
                raise ErrorDeUso("--desde-pptx necesita un PDF.")
            hecho = convertir_desde_pptx(cfg)
            log.info(
                "✓ %s · %d diapositivas · %d imágenes · sin usar la API\n  %s",
                hecho.salida.name, hecho.diapositivas, hecho.imagenes, hecho.salida.parent,
            )
            return 0

        # Sin argumentos (caso típico del botón ▶ de VS Code): preguntamos.
        if cfg.pdf is None:
            if not sys.stdin or not sys.stdin.isatty():
                parser.print_help()
                return 2
            cfg = menu_interactivo(cfg)

        return ejecutar(cfg)

    except Cancelado as exc:
        log.warning("\n■ %s", exc)
        return 130
    except ErrorDeUso as exc:
        log.error("\n✖ %s", exc)
        return 1
    except KeyboardInterrupt:
        log.error("\nInterrumpido.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
