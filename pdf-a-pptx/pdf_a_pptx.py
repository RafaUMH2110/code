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
    python pdf_a_pptx.py --listar-modelos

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
import io
import json
import logging
import math
import os
import random
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Final, Iterable, Sequence

# ─────────────────────────────────────────────────────────────────────────────
# Dependencias de terceros. Se importan con un mensaje claro si falta alguna,
# en lugar de un ImportError pelado a mitad de la ejecución.
# ─────────────────────────────────────────────────────────────────────────────
try:
    import anthropic
    from pypdf import PdfReader, PdfWriter
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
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
    "claude-sonnet-5-5": "Equilibrio entre calidad, velocidad y coste",
    "claude-sonnet-5": "Por defecto: va bien para apuntes y artículos",
    "claude-haiku-5-5": "El más rápido y económico; PDF sencillos",
}

MODELO: str = "claude-sonnet-5"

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
MAX_PUNTOS_POR_DIAPOSITIVA: int = 6  # si el modelo se pasa, se parte en dos
INCLUIR_NOTAS: bool = True  # notas del ponente en cada diapositiva
INCLUIR_INDICE: bool = True
INCLUIR_CIERRE: bool = True
INCLUIR_FIGURAS: bool = False  # intentar llevar imágenes del PDF a las diapositivas

# ── 1.5 Autoría del pie (convención de documentos académicos) ────────────────
AUTORIA: Final[dict[str, str]] = {
    "nombre": "Rafael Puerto",
    "departamento": "Departamento de Ingeniería de Sistemas y Automática, UMH",
    "email": "r.puerto@umh.es",
    "leyenda": "Generado con IA · Revisado por el autor",
}

# ── 1.6 Diseño ───────────────────────────────────────────────────────────────
DISENO: Final[dict[str, Any]] = {
    "ancho_pulgadas": 13.333,  # 16:9
    "alto_pulgadas": 7.5,
    "color_principal": "1F3864",  # azul corporativo oscuro
    "color_acento": "2E74B5",
    "color_fondo_suave": "F4F6FA",
    "color_texto": "262626",
    "color_texto_suave": "595959",
    "tipografia_titulos": "Arial",  # disponible en Windows, macOS y Linux
    "tipografia_cuerpo": "Arial",
    "margen": 0.85,
    "vinetas": ("▪", "–", "·"),  # una por nivel de sangría
}

# ── 1.7 Red y reintentos ─────────────────────────────────────────────────────
REINTENTOS: int = 4  # intentos ante errores pasajeros (429, 5xx, red)
ESPERA_BASE_SEGUNDOS: float = 2.0  # retroceso exponencial 2, 4, 8, 16 s (+ jitter)
TIEMPO_ESPERA_API: float = 600.0  # segundos por llamada

# ─────────────────────────────────────────────────────────────────────────────
VARIABLE_CLAVE: Final[str] = "ANTHROPIC_API_KEY"
TIPOS_DIAPOSITIVA: Final[tuple[str, ...]] = ("seccion", "contenido", "dos_columnas", "cita")

log = logging.getLogger("pdf_a_pptx")


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 2. MODELO DE DATOS                                                       ║
# ╚═══════════════════════════════════════════════════════════════════════════╝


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
    notas: str = ""
    pagina: int = 0  # página del PDF de la que proviene (0 = sin determinar)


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
    color: str = DISENO["color_principal"]
    guion_salida: Path | None = None
    contrasena: str | None = None
    contador: Contador = field(default_factory=Contador)

    @property
    def es_modelo_legado(self) -> bool:
        """¿El modelo acepta temperature/top_p/top_k (generación anterior a 5.x)?"""
        return self.modelo.startswith(PREFIJOS_MODELOS_LEGADO)


class ErrorDeUso(Exception):
    """Error previsible y explicable al usuario (no es un fallo del programa)."""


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
    logging.getLogger("httpx").setLevel(logging.WARNING)


def cargar_env(directorio: Path) -> None:
    """Carga un fichero .env (con python-dotenv si está, y si no a mano)."""
    ruta = directorio / ".env"
    if not ruta.is_file():
        return
    try:
        from dotenv import load_dotenv  # type: ignore[import-not-found]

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
        log.debug("Página %d sin texto extraíble: %s", indice + 1, exc)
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
        titulo = normalizar_texto((lector.metadata or {}).get("/Title", ""))
    except Exception:  # noqa: BLE001 - metadatos corruptos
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


def imagen_de_pagina(ruta: Path, pagina: int, contrasena: str | None) -> bytes | None:
    """Imagen más grande de una página (para llevarla a la diapositiva), si hay alguna."""
    try:
        lector = abrir_pdf(ruta, contrasena)
        if not 1 <= pagina <= len(lector.pages):
            return None
        from PIL import Image  # import local: solo se necesita con --figuras

        mejor: tuple[int, bytes] | None = None
        for imagen in lector.pages[pagina - 1].images:
            datos = imagen.data
            try:
                with Image.open(io.BytesIO(datos)) as img:
                    ancho, alto = img.size
            except Exception:  # noqa: BLE001 - formato que Pillow no abre
                continue
            # Descartamos iconos, logotipos y tiras decorativas.
            if ancho < 220 or alto < 160 or not 0.2 < ancho / alto < 5:
                continue
            if mejor is None or ancho * alto > mejor[0]:
                mejor = (ancho * alto, datos)
        return mejor[1] if mejor else None
    except ModuleNotFoundError:
        log.warning("⚠ Para extraer figuras hace falta Pillow: pip install Pillow")
        return None
    except Exception as exc:  # noqa: BLE001 - la extracción de imágenes es frágil
        log.debug("Sin figura utilizable en la página %d: %s", pagina, exc)
        return None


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
                            "Cuerpo de la diapositiva: de 2 a 6 puntos en contenido y "
                            "dos_columnas, 1 en cita, ninguno en seccion."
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
                    "notas": {
                        "type": "string",
                        "description": "Notas del ponente: qué contar al exponer. Cadena vacía si no procede.",
                    },
                    "pagina": {
                        "type": "integer",
                        "description": "Página del PDF de la que sale el contenido; 0 si no se puede precisar.",
                    },
                },
                "required": ["tipo", "titulo", "subtitulo", "puntos", "notas", "pagina"],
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


def prompt_sistema(cfg: Config) -> str:
    """Instrucciones fijas. Se marcan para caché: se repiten en cada lote."""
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
   Entre 2 y 6 puntos por diapositiva: si necesitas más, haz dos diapositivas.
5. Usa el nivel 1 solo para detallar el punto de nivel 0 inmediatamente anterior
   (ejemplos, cifras, condiciones). El nivel 2, con mucha moderación.
6. Conserva literales los datos que importan: fórmulas, unidades, valores
   numéricos, nombres propios y referencias normativas. No inventes cifras ni
   rellenes huecos: si el PDF no lo dice, no lo pongas.
7. Varía el tipo de diapositiva cuando el contenido lo pida: «seccion» al empezar
   un bloque temático, «dos_columnas» para comparaciones o antes/después, «cita»
   para una definición o una idea que deba quedar grabada.
8. {"Rellena «notas» con lo que el ponente debe contar y no está escrito en la diapositiva (2-4 frases)." if cfg.notas else "Deja «notas» como cadena vacía."}
9. Indica en «pagina» la página del PDF de la que procede cada diapositiva.
10. Si el PDF incluye figuras, tablas o esquemas relevantes, explícalos en los
    puntos (qué muestran y qué se concluye), porque la diapositiva puede no
    llevar la imagen."""


def prompt_lote(
    cfg: Config,
    desde: int,
    hasta: int,
    total_paginas: int,
    cupo: int,
    titulos_previos: Sequence[str],
) -> str:
    """Instrucciones del lote concreto, con el contexto de lo ya generado."""
    contexto = ""
    if titulos_previos:
        ultimos = "\n".join(f"  · {t}" for t in titulos_previos[-8:])
        contexto = (
            "\nDiapositivas ya generadas (no las repitas; continúa a partir de ellas):\n"
            f"{ultimos}\n"
        )
    return f"""Páginas {desde}-{hasta} de {total_paginas} del documento.{contexto}
Genera como máximo {cupo} diapositivas para esta parte. Si estas páginas no
contienen materia aprovechable, devuelve una lista vacía."""


def prompt_marco(cfg: Config, guion: Guion, info: InfoPdf) -> str:
    """Pide portada, índice y cierre a partir de los títulos ya generados."""
    titulos = "\n".join(f"  {i}. {d.titulo}" for i, d in enumerate(guion.diapositivas, 1) if d.titulo)
    pista = f"Título que figura en los metadatos del PDF: «{info.titulo_metadatos}».\n" if info.titulo_metadatos else ""
    return f"""Esta es la presentación ya montada a partir del documento «{info.ruta.name}»:

{titulos}

{pista}Redacta ahora el marco: título y subtítulo de la portada, el índice de bloques
temáticos (agrupando las diapositivas anteriores, no copiando sus títulos uno a uno)
y la diapositiva de cierre con las ideas que deben recordarse."""


def crear_cliente() -> anthropic.Anthropic:
    """Cliente de la API con la clave del entorno y mensaje claro si falta."""
    clave = os.environ.get(VARIABLE_CLAVE, "").strip()
    if not clave:
        raise ErrorDeUso(
            f"Falta la clave de API. Define {VARIABLE_CLAVE} en el entorno o en un\n"
            "fichero .env junto al script (copia .env.example). Se obtiene en\n"
            "https://console.anthropic.com → API Keys."
        )
    # El SDK reintenta por su cuenta; lo desactivamos para controlar nosotros la
    # espera y los mensajes (ver llamar_modelo).
    return anthropic.Anthropic(api_key=clave, timeout=TIEMPO_ESPERA_API, max_retries=0)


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
        return f"La clave de API no es válida o ha sido revocada (revisa {VARIABLE_CLAVE})."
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
        parametros = _parametros_llamada(cfg, max_tokens, esquema)
        if not effort_activo:
            parametros["output_config"].pop("effort", None)
        try:
            log.debug("[%s] intento %d, max_tokens=%d", etiqueta, intento, max_tokens)
            respuesta = cliente.messages.create(
                system=[{"type": "text", "text": sistema, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": contenido}],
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
            time.sleep(pausa)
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

        texto = next((b.text for b in respuesta.content if getattr(b, "type", "") == "text"), "")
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
        if not titulo and not puntos:
            continue
        diapositivas.append(
            Diapositiva(
                tipo=tipo,
                titulo=titulo or "(sin título)",
                subtitulo=normalizar_texto(item.get("subtitulo")),
                puntos=puntos,
                notas=str(item.get("notas") or "").strip(),
                pagina=max(0, int(item.get("pagina") or 0)),
            )
        )
    return diapositivas


def dividir_largas(diapositivas: Iterable[Diapositiva], maximo: int) -> list[Diapositiva]:
    """Parte en varias las diapositivas con demasiados puntos («(cont.)»)."""
    resultado: list[Diapositiva] = []
    for d in diapositivas:
        if d.tipo != "contenido" or len(d.puntos) <= maximo:
            resultado.append(d)
            continue
        # Cortamos por puntos de nivel 0 para no separar un detalle de su idea.
        trozos: list[list[Punto]] = [[]]
        for punto in d.puntos:
            if len(trozos[-1]) >= maximo and punto.nivel == 0:
                trozos.append([])
            trozos[-1].append(punto)
        for i, trozo in enumerate(trozos):
            resultado.append(
                Diapositiva(
                    tipo=d.tipo,
                    titulo=d.titulo if i == 0 else f"{d.titulo} (cont.)",
                    subtitulo=d.subtitulo if i == 0 else "",
                    puntos=trozo,
                    notas=d.notas if i == 0 else "",
                    pagina=d.pagina,
                )
            )
        log.debug("Diapositiva «%s» partida en %d.", d.titulo, len(trozos))
    return resultado


def generar_guion(cliente: anthropic.Anthropic, cfg: Config, info: InfoPdf, modo: str) -> Guion:
    """Recorre el PDF por lotes y devuelve el guion completo."""
    assert cfg.pdf is not None
    lotes = partir_en_lotes(info.paginas, cfg.paginas_por_lote, cfg.paginas)
    cupo = max(2, math.ceil(cfg.max_diapositivas / len(lotes)))
    sistema = prompt_sistema(cfg)
    guion = Guion(origen=info.ruta.name)

    log.info(
        "Convirtiendo «%s»: %d páginas en %d lote(s), modo «%s», modelo %s.",
        info.ruta.name,
        info.paginas,
        len(lotes),
        modo,
        cfg.modelo,
    )

    for n, (desde, hasta) in enumerate(lotes, 1):
        etiqueta = f"lote {n}/{len(lotes)} (págs. {desde}-{hasta})"
        if len(guion.diapositivas) >= cfg.max_diapositivas:
            log.info("Alcanzado el máximo de %d diapositivas; dejo el resto del PDF.", cfg.max_diapositivas)
            break

        instrucciones = prompt_lote(
            cfg, desde, hasta, info.paginas, cupo, [d.titulo for d in guion.diapositivas]
        )
        contenido = construir_contenido(cfg, modo, desde, hasta, instrucciones)

        log.info("→ %s", etiqueta)
        datos = llamar_modelo(
            cliente,
            cfg,
            sistema=sistema,
            contenido=contenido,
            esquema=ESQUEMA_LOTE,
            etiqueta=etiqueta,
        )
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

    guion.diapositivas = dividir_largas(guion.diapositivas, MAX_PUNTOS_POR_DIAPOSITIVA)
    if len(guion.diapositivas) > cfg.max_diapositivas:
        log.info("Recorto de %d a %d diapositivas.", len(guion.diapositivas), cfg.max_diapositivas)
        guion.diapositivas = guion.diapositivas[: cfg.max_diapositivas]

    # Marco (portada, índice, cierre) con todo el contenido ya a la vista.
    log.info("→ portada, índice y cierre")
    marco = llamar_modelo(
        cliente,
        cfg,
        sistema=sistema,
        contenido=[{"type": "text", "text": prompt_marco(cfg, guion, info)}],
        esquema=ESQUEMA_MARCO,
        etiqueta="marco",
    )
    guion.titulo = normalizar_texto(marco.get("titulo")) or info.titulo_metadatos or info.ruta.stem
    guion.subtitulo = normalizar_texto(marco.get("subtitulo"))
    guion.indice = [normalizar_texto(x) for x in marco.get("indice") or [] if normalizar_texto(x)]
    guion.cierre_titulo = normalizar_texto(marco.get("cierre_titulo")) or "Para recordar"
    guion.cierre_puntos = [
        normalizar_texto(x) for x in marco.get("cierre_puntos") or [] if normalizar_texto(x)
    ]
    return guion


def construir_contenido(
    cfg: Config, modo: str, desde: int, hasta: int, instrucciones: str
) -> list[dict[str, Any]]:
    """Prepara el mensaje del lote: el PDF recortado o su texto, más instrucciones."""
    assert cfg.pdf is not None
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


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 7. CONSTRUCCIÓN DEL .PPTX                                                ║
# ╚═══════════════════════════════════════════════════════════════════════════╝


class ConstructorPptx:
    """
    Convierte un Guion en un fichero .pptx.

    Todas las diapositivas se dibujan sobre el diseño en blanco: así el resultado
    no depende de la plantilla por defecto de PowerPoint y la jerarquía visual
    (posiciones, tamaños y colores) queda controlada aquí.
    """

    def __init__(self, cfg: Config, diseno: dict[str, Any] | None = None) -> None:
        self.cfg = cfg
        self.d = {**DISENO, **(diseno or {})}
        self.d["color_principal"] = cfg.color.lstrip("#").upper()
        self.d["color_acento"] = aclarar(self.d["color_principal"], 0.25)
        self.presentacion = Presentation()
        self.presentacion.slide_width = Inches(self.d["ancho_pulgadas"])
        self.presentacion.slide_height = Inches(self.d["alto_pulgadas"])
        self.ancho: float = self.d["ancho_pulgadas"]
        self.alto: float = self.d["alto_pulgadas"]
        self.margen: float = self.d["margen"]
        self.numero: int = 0  # número visible de diapositiva

    # ── Primitivas de dibujo ────────────────────────────────────────────────

    def _lienzo(self):
        """Diapositiva nueva con el diseño en blanco (índice 6 de la plantilla)."""
        return self.presentacion.slides.add_slide(self.presentacion.slide_layouts[6])

    def _rectangulo(
        self, slide, x: float, y: float, ancho: float, alto: float, color: str
    ) -> None:
        """Rectángulo plano, sin borde ni texto: bandas y fondos."""
        forma = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(ancho), Inches(alto)
        )
        forma.fill.solid()
        forma.fill.fore_color.rgb = rgb(color)
        forma.line.fill.background()
        forma.shadow.inherit = False
        forma.text_frame.text = ""

    def _caja(
        self,
        slide,
        x: float,
        y: float,
        ancho: float,
        alto: float,
        *,
        anclaje=MSO_ANCHOR.TOP,
    ):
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

    def _tamano_cuerpo(self, puntos: Sequence[Punto], ancho_caja: float) -> int:
        """
        Elige el tamaño de letra del cuerpo para que el texto no se desborde.

        Estima las líneas que ocupará cada punto (unos 2,1 caracteres por
        milímetro a 18 pt) y baja de tamaño por tramos.
        """
        if not puntos:
            return 20
        caracteres_por_linea = max(20, int(ancho_caja * 8.6))
        lineas = sum(
            max(1, math.ceil(len(p.texto) / max(10, caracteres_por_linea - p.nivel * 6)))
            for p in puntos
        )
        for limite, tamano in ((6, 20), (8, 18), (10, 16), (13, 14)):
            if lineas <= limite:
                return tamano
        return 12

    # ── Elementos comunes ───────────────────────────────────────────────────

    def _titulo(self, slide, texto: str, subtitulo: str = "") -> float:
        """Título de diapositiva con filete de acento. Devuelve la Y del cuerpo."""
        marco = self._caja(slide, self.margen, 0.5, self.ancho - 2 * self.margen, 1.0)
        tamano = 30 if len(texto) <= 60 else 26 if len(texto) <= 85 else 22
        self._escribir(
            marco.paragraphs[0],
            texto,
            tamano=tamano,
            color=self.d["color_principal"],
            fuente=self.d["tipografia_titulos"],
            negrita=True,
            interlineado=0.95,
        )
        y = 1.52
        self._rectangulo(slide, self.margen, y, 1.6, 0.045, self.d["color_acento"])
        y += 0.28
        if subtitulo:
            marco_sub = self._caja(slide, self.margen, y, self.ancho - 2 * self.margen, 0.4)
            self._escribir(
                marco_sub.paragraphs[0],
                subtitulo,
                tamano=15,
                color=self.d["color_texto_suave"],
                fuente=self.d["tipografia_cuerpo"],
                cursiva=True,
            )
            y += 0.52
        return y + 0.18

    def _pie(self, slide, *, con_numero: bool = True) -> None:
        """Pie con la autoría y el número de diapositiva."""
        y = self.alto - 0.52
        marco = self._caja(slide, self.margen, y, self.ancho - 2 * self.margen - 0.8, 0.32)
        self._escribir(
            marco.paragraphs[0],
            f"{AUTORIA['nombre']} · {AUTORIA['departamento']}",
            tamano=9,
            color=self.d["color_texto_suave"],
            fuente=self.d["tipografia_cuerpo"],
        )
        if con_numero:
            marco_num = self._caja(slide, self.ancho - self.margen - 0.8, y, 0.8, 0.32)
            self._escribir(
                marco_num.paragraphs[0],
                str(self.numero),
                tamano=9,
                color=self.d["color_texto_suave"],
                fuente=self.d["tipografia_cuerpo"],
                alineacion=PP_ALIGN.RIGHT,
            )

    def _notas(self, slide, texto: str) -> None:
        """Pasa las notas del ponente a la vista de notas."""
        if texto and self.cfg.notas:
            slide.notes_slide.notes_text_frame.text = texto

    def _cuerpo(self, marco, puntos: Sequence[Punto], ancho_caja: float) -> None:
        """Escribe los puntos con viñeta, sangría y tamaño adaptado."""
        tamano = self._tamano_cuerpo(puntos, ancho_caja)
        vinetas = self.d["vinetas"]
        for i, punto in enumerate(puntos):
            parrafo = marco.paragraphs[0] if i == 0 else marco.add_paragraph()
            self._escribir(
                parrafo,
                f"{vinetas[punto.nivel]}  {punto.texto}",
                tamano=tamano - punto.nivel * 2,
                color=self.d["color_texto"] if punto.nivel == 0 else self.d["color_texto_suave"],
                fuente=self.d["tipografia_cuerpo"],
                negrita=False,
                espacio_antes=0 if i == 0 else (10 if punto.nivel == 0 else 4),
                interlineado=1.05,
            )
            self._sangrar(parrafo, 0.32 * punto.nivel, colgante=0.26)

    # ── Tipos de diapositiva ────────────────────────────────────────────────

    def portada(self, guion: Guion) -> None:
        """Portada: banda de color, título, subtítulo y autoría."""
        slide = self._lienzo()
        self._rectangulo(slide, 0, 0, 0.42, self.alto, self.d["color_principal"])
        self._rectangulo(slide, 0.42, 0, 0.1, self.alto, self.d["color_acento"])

        x = 1.25
        ancho = self.ancho - x - self.margen
        marco = self._caja(slide, x, 2.1, ancho, 2.2)
        self._escribir(
            marco.paragraphs[0],
            guion.titulo,
            tamano=40 if len(guion.titulo) <= 55 else 32,
            color=self.d["color_principal"],
            fuente=self.d["tipografia_titulos"],
            negrita=True,
            interlineado=0.95,
        )
        if guion.subtitulo:
            parrafo = marco.add_paragraph()
            self._escribir(
                parrafo,
                guion.subtitulo,
                tamano=18,
                color=self.d["color_texto_suave"],
                fuente=self.d["tipografia_cuerpo"],
                espacio_antes=16,
                interlineado=1.1,
            )

        marco_autor = self._caja(slide, x, self.alto - 2.0, ancho, 1.3)
        for i, linea in enumerate(
            (
                AUTORIA["nombre"],
                AUTORIA["departamento"],
                AUTORIA["email"],
            )
        ):
            parrafo = marco_autor.paragraphs[0] if i == 0 else marco_autor.add_paragraph()
            self._escribir(
                parrafo,
                linea,
                tamano=12 if i else 13,
                color=self.d["color_texto"] if i == 0 else self.d["color_texto_suave"],
                fuente=self.d["tipografia_cuerpo"],
                negrita=i == 0,
                espacio_antes=0 if i == 0 else 2,
            )

        marco_pie = self._caja(slide, x, self.alto - 0.62, ancho, 0.35)
        origen = f" · a partir de {guion.origen}" if guion.origen else ""
        self._escribir(
            marco_pie.paragraphs[0],
            f"{date.today():%d/%m/%Y} · {AUTORIA['leyenda']}{origen}",
            tamano=9,
            color=self.d["color_texto_suave"],
            fuente=self.d["tipografia_cuerpo"],
        )

    def indice(self, entradas: Sequence[str]) -> None:
        """Índice numerado, en una o dos columnas según cuántas entradas haya."""
        if not entradas:
            return
        self.numero += 1
        slide = self._lienzo()
        y = self._titulo(slide, "Contenido")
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
                    color=self.d["color_texto"],
                    fuente=self.d["tipografia_cuerpo"],
                    espacio_antes=0 if i == 0 else 12,
                    interlineado=1.05,
                )
                self._sangrar(parrafo, 0.0, colgante=0.34)
        self._pie(slide)

    def seccion(self, diapositiva: Diapositiva, orden: int) -> None:
        """Separador de bloque: fondo de color, número grande y título."""
        self.numero += 1
        slide = self._lienzo()
        self._rectangulo(slide, 0, 0, self.ancho, self.alto, self.d["color_principal"])
        self._rectangulo(slide, 0, self.alto - 0.12, self.ancho, 0.12, self.d["color_acento"])

        marco_num = self._caja(slide, 1.2, 2.35, 2.0, 1.2)
        self._escribir(
            marco_num.paragraphs[0],
            f"{orden:02d}",
            tamano=56,
            color=aclarar(self.d["color_principal"], 0.55),
            fuente=self.d["tipografia_titulos"],
            negrita=True,
        )
        marco = self._caja(slide, 1.3, 3.55, self.ancho - 2.6, 1.6)
        self._escribir(
            marco.paragraphs[0],
            diapositiva.titulo,
            tamano=34 if len(diapositiva.titulo) <= 55 else 28,
            color="FFFFFF",
            fuente=self.d["tipografia_titulos"],
            negrita=True,
            interlineado=1.0,
        )
        if diapositiva.subtitulo:
            parrafo = marco.add_paragraph()
            self._escribir(
                parrafo,
                diapositiva.subtitulo,
                tamano=15,
                color=aclarar(self.d["color_principal"], 0.75),
                fuente=self.d["tipografia_cuerpo"],
                espacio_antes=12,
            )
        self._notas(slide, diapositiva.notas)

    def contenido(self, diapositiva: Diapositiva, figura: bytes | None = None) -> None:
        """Diapositiva estándar: título, puntos y, si hay, una figura a la derecha."""
        self.numero += 1
        slide = self._lienzo()
        y = self._titulo(slide, diapositiva.titulo, diapositiva.subtitulo)
        alto_cuerpo = self.alto - y - 0.75
        ancho_total = self.ancho - 2 * self.margen
        ancho_cuerpo = ancho_total * 0.56 if figura else ancho_total

        if diapositiva.puntos:
            marco = self._caja(slide, self.margen, y, ancho_cuerpo, alto_cuerpo)
            self._cuerpo(marco, diapositiva.puntos, ancho_cuerpo)

        if figura:
            self._insertar_figura(slide, figura, self.margen + ancho_cuerpo + 0.35, y, ancho_total - ancho_cuerpo - 0.35, alto_cuerpo)
        self._pie(slide)
        self._notas(slide, diapositiva.notas)

    def dos_columnas(self, diapositiva: Diapositiva) -> None:
        """Comparación en dos columnas (encabezados en «subtitulo», separados por |)."""
        self.numero += 1
        slide = self._lienzo()
        y = self._titulo(slide, diapositiva.titulo)
        alto_cuerpo = self.alto - y - 0.75
        ancho = (self.ancho - 2 * self.margen - 0.5) / 2
        encabezados = [h.strip() for h in diapositiva.subtitulo.split("|")] if diapositiva.subtitulo else []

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
            desplazamiento = 0.0
            if columna < len(encabezados) and encabezados[columna]:
                self._rectangulo(slide, x, y, ancho, 0.46, aclarar(self.d["color_principal"], 0.88))
                marco_h = self._caja(slide, x + 0.16, y + 0.06, ancho - 0.32, 0.34, anclaje=MSO_ANCHOR.MIDDLE)
                self._escribir(
                    marco_h.paragraphs[0],
                    encabezados[columna],
                    tamano=14,
                    color=self.d["color_principal"],
                    fuente=self.d["tipografia_titulos"],
                    negrita=True,
                )
                desplazamiento = 0.66
            if puntos:
                marco = self._caja(slide, x, y + desplazamiento, ancho, alto_cuerpo - desplazamiento)
                self._cuerpo(marco, puntos, ancho)
        self._pie(slide)
        self._notas(slide, diapositiva.notas)

    def cita(self, diapositiva: Diapositiva) -> None:
        """Idea o definición destacada, centrada sobre fondo suave."""
        self.numero += 1
        slide = self._lienzo()
        self._rectangulo(slide, 0, 0, self.ancho, self.alto, self.d["color_fondo_suave"])
        self._rectangulo(slide, self.margen, 2.1, 0.075, 3.0, self.d["color_acento"])

        texto = diapositiva.puntos[0].texto if diapositiva.puntos else diapositiva.titulo
        x = self.margen + 0.5
        marco = self._caja(slide, x, 2.1, self.ancho - x - self.margen, 3.0, anclaje=MSO_ANCHOR.MIDDLE)
        if diapositiva.titulo and diapositiva.puntos:
            self._escribir(
                marco.paragraphs[0],
                diapositiva.titulo.upper(),
                tamano=13,
                color=self.d["color_acento"],
                fuente=self.d["tipografia_titulos"],
                negrita=True,
                espacio_despues=10,
            )
            parrafo = marco.add_paragraph()
        else:
            parrafo = marco.paragraphs[0]
        self._escribir(
            parrafo,
            texto,
            tamano=28 if len(texto) <= 120 else 22,
            color=self.d["color_principal"],
            fuente=self.d["tipografia_titulos"],
            cursiva=True,
            interlineado=1.15,
        )
        if diapositiva.subtitulo:
            fuente = marco.add_paragraph()
            self._escribir(
                fuente,
                f"— {diapositiva.subtitulo}",
                tamano=13,
                color=self.d["color_texto_suave"],
                fuente=self.d["tipografia_cuerpo"],
                espacio_antes=14,
            )
        self._pie(slide)
        self._notas(slide, diapositiva.notas)

    def cierre(self, titulo: str, puntos: Sequence[str]) -> None:
        """Diapositiva final con las ideas para recordar y la leyenda de autoría."""
        if not puntos:
            return
        self.numero += 1
        slide = self._lienzo()
        y = self._titulo(slide, titulo)
        marco = self._caja(slide, self.margen, y, self.ancho - 2 * self.margen, self.alto - y - 1.3)
        self._cuerpo(
            marco,
            [Punto(texto=p) for p in puntos],
            self.ancho - 2 * self.margen,
        )
        marco_pie = self._caja(slide, self.margen, self.alto - 1.15, self.ancho - 2 * self.margen, 0.5)
        self._escribir(
            marco_pie.paragraphs[0],
            f"{AUTORIA['nombre']} · {AUTORIA['email']}",
            tamano=12,
            color=self.d["color_texto"],
            fuente=self.d["tipografia_cuerpo"],
            negrita=True,
        )
        parrafo = marco_pie.add_paragraph()
        self._escribir(
            parrafo,
            AUTORIA["leyenda"],
            tamano=10,
            color=self.d["color_texto_suave"],
            fuente=self.d["tipografia_cuerpo"],
            cursiva=True,
            espacio_antes=3,
        )
        self._pie(slide)

    def _insertar_figura(
        self, slide, datos: bytes, x: float, y: float, ancho: float, alto: float
    ) -> None:
        """Coloca una imagen dentro del hueco dado, conservando su proporción."""
        try:
            from PIL import Image

            with Image.open(io.BytesIO(datos)) as img:
                proporcion = img.height / img.width
        except Exception:  # noqa: BLE001 - si no sabemos la proporción, cuadrada
            proporcion = 0.75

        ancho_final = min(ancho, alto / proporcion) if proporcion else ancho
        alto_final = ancho_final * proporcion
        try:
            slide.shapes.add_picture(
                io.BytesIO(datos),
                Inches(x + (ancho - ancho_final) / 2),
                Inches(y + (alto - alto_final) / 2),
                width=Inches(ancho_final),
            )
        except Exception as exc:  # noqa: BLE001 - imagen que python-pptx no acepta
            log.debug("No he podido insertar una figura: %s", exc)

    # ── Montaje y guardado ──────────────────────────────────────────────────

    def construir(self, guion: Guion) -> None:
        """Monta la presentación completa a partir del guion."""
        self.portada(guion)
        if self.cfg.indice:
            self.indice(guion.indice)

        orden_seccion = 0
        for diapositiva in guion.diapositivas:
            figura = None
            if self.cfg.figuras and self.cfg.pdf and diapositiva.pagina:
                figura = imagen_de_pagina(self.cfg.pdf, diapositiva.pagina, self.cfg.contrasena)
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

    def guardar(self, ruta: Path) -> Path:
        """Guarda el .pptx, sin sobrescribir uno existente."""
        destino = ruta_libre(ruta)
        destino.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.presentacion.save(str(destino))
        except PermissionError as exc:
            raise ErrorDeUso(
                f"No puedo escribir «{destino.name}»: ciérralo si lo tienes abierto en PowerPoint."
            ) from exc
        return destino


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
        "diapositivas": [
            {
                "tipo": d.tipo,
                "titulo": d.titulo,
                "subtitulo": d.subtitulo,
                "puntos": [{"texto": p.texto, "nivel": p.nivel, "columna": p.columna} for p in d.puntos],
                "notas": d.notas,
                "pagina": d.pagina,
            }
            for d in guion.diapositivas
        ],
    }


def json_a_guion(datos: dict[str, Any]) -> Guion:
    """Reconstruye un Guion desde el JSON (admite ediciones manuales)."""
    return Guion(
        titulo=normalizar_texto(datos.get("titulo")) or "Presentación",
        subtitulo=normalizar_texto(datos.get("subtitulo")),
        indice=[normalizar_texto(x) for x in datos.get("indice") or [] if normalizar_texto(x)],
        diapositivas=convertir_diapositivas(datos.get("diapositivas")),
        cierre_titulo=normalizar_texto(datos.get("cierre_titulo")),
        cierre_puntos=[
            normalizar_texto(x) for x in datos.get("cierre_puntos") or [] if normalizar_texto(x)
        ],
        origen=normalizar_texto(datos.get("origen")),
    )


def guardar_guion(guion: Guion, ruta: Path) -> Path:
    """Escribe el guion en JSON (UTF-8, indentado)."""
    destino = ruta_libre(ruta)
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


def listar_modelos() -> int:
    """Muestra el catálogo local y, si hay clave, los modelos reales de la cuenta."""
    print("\nCatálogo del script (--modelo <identificador>):\n")
    for nombre, descripcion in MODELOS.items():
        marca = " ← por defecto" if nombre == MODELO else ""
        print(f"  {nombre:22} {descripcion}{marca}")

    print("\nModelos activos en tu cuenta:\n")
    try:
        cliente = crear_cliente()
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

    por_defecto = cfg.pdf.with_suffix(".pptx").name
    cfg.salida = cfg.pdf.parent / preguntar("Fichero .pptx de salida", por_defecto)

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
            "  python pdf_a_pptx.py apunte.pdf --guion-salida guion.json\n"
            "  python pdf_a_pptx.py --desde-guion guion.json -o tema3.pptx\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("pdf", nargs="?", type=Path, help="PDF de entrada")
    parser.add_argument("-o", "--salida", type=Path, help="fichero .pptx de salida")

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

    g = parser.add_argument_group("lectura del PDF")
    g.add_argument("--modo", choices=["auto", "documento", "texto"], default=MODO_LECTURA, help="cómo leer el PDF")
    g.add_argument("--paginas", help="rango de páginas a convertir, p. ej. 5-30")
    g.add_argument(
        "--paginas-por-lote", type=int, default=PAGINAS_POR_LOTE, help=f"páginas por llamada ({PAGINAS_POR_LOTE})"
    )
    g.add_argument("--contrasena", help="contraseña del PDF, si está protegido")

    g = parser.add_argument_group("contenido")
    g.add_argument(
        "--max-diapositivas", type=int, default=MAX_DIAPOSITIVAS, help=f"sin portada ni cierre ({MAX_DIAPOSITIVAS})"
    )
    g.add_argument("--idioma", default=IDIOMA, help=f"idioma de la presentación ({IDIOMA})")
    g.add_argument("--publico", default=PUBLICO, help=f"a quién va dirigida ({PUBLICO})")
    g.add_argument("--tono", default=TONO, help=f"tono de la redacción ({TONO})")
    g.add_argument("--sin-notas", action="store_true", help="no generar notas del ponente")
    g.add_argument("--sin-indice", action="store_true", help="no incluir diapositiva de índice")
    g.add_argument("--sin-cierre", action="store_true", help="no incluir diapositiva final")
    g.add_argument("--figuras", action="store_true", help="llevar imágenes del PDF a las diapositivas")

    g = parser.add_argument_group("diseño y salida")
    g.add_argument("--color", default=DISENO["color_principal"], help="color principal en hexadecimal (1F3864)")
    g.add_argument("--guion-salida", type=Path, help="guarda además el guion en JSON")
    g.add_argument("--desde-guion", type=Path, help="construye el .pptx desde un guion JSON (sin llamar a la API)")
    g.add_argument("-v", "--verbose", action="store_true", help="registro detallado")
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
        figuras=args.figuras,
        color=args.color,
        guion_salida=args.guion_salida,
        contrasena=args.contrasena,
    )

    if cfg.max_tokens < 1000:
        raise ErrorDeUso("--max-tokens debe ser al menos 1000.")
    if cfg.paginas_por_lote < 1:
        raise ErrorDeUso("--paginas-por-lote debe ser 1 o más.")
    if cfg.max_diapositivas < 1:
        raise ErrorDeUso("--max-diapositivas debe ser 1 o más.")
    if not re.fullmatch(r"#?[0-9A-Fa-f]{6}", cfg.color):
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


def ejecutar(cfg: Config) -> int:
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

    inicio = time.monotonic()
    cliente = crear_cliente()
    guion = generar_guion(cliente, cfg, info, modo)

    if cfg.guion_salida:
        destino = guardar_guion(guion, cfg.guion_salida)
        log.info("Guion guardado en %s", destino)

    constructor = ConstructorPptx(cfg)
    constructor.construir(guion)
    salida = constructor.guardar(cfg.salida or cfg.pdf.with_suffix(".pptx"))

    log.info(
        "\n✓ %s · %d diapositivas · %.0f s\n  %s",
        salida.name,
        len(constructor.presentacion.slides),
        time.monotonic() - inicio,
        cfg.contador.resumen(),
    )
    log.info("  Revisa el resultado antes de usarlo: lo ha redactado un modelo de lenguaje.")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada: argumentos, modo interactivo y gestión de errores."""
    cargar_env(Path(__file__).resolve().parent)
    parser = construir_parser()
    args = parser.parse_args(argv)
    configurar_registro(args.verbose)

    try:
        if args.listar_modelos:
            return listar_modelos()

        cfg = configurar(args)

        # Reconstrucción desde un guion ya revisado: no se llama a la API.
        if args.desde_guion:
            guion = cargar_guion(args.desde_guion)
            constructor = ConstructorPptx(cfg)
            constructor.construir(guion)
            salida = constructor.guardar(cfg.salida or args.desde_guion.with_suffix(".pptx"))
            log.info("✓ %s (desde %s)", salida.name, args.desde_guion.name)
            return 0

        # Sin argumentos (caso típico del botón ▶ de VS Code): preguntamos.
        if cfg.pdf is None:
            if not sys.stdin or not sys.stdin.isatty():
                parser.print_help()
                return 2
            cfg = menu_interactivo(cfg)

        return ejecutar(cfg)

    except ErrorDeUso as exc:
        log.error("\n✖ %s", exc)
        return 1
    except KeyboardInterrupt:
        log.error("\nInterrumpido.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
