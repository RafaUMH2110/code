"""
Capturas de pantalla e imágenes para el modelo.

El modelo puede VER imágenes (PNG, JPG, GIF y WebP). Este módulo las prepara para enviarlas:
comprueba formato y tamaño, las codifica en base64 y estima cuántos tokens van a costar.
No depende de ninguna librería externa (ni Pillow): las dimensiones se leen de la cabecera
del propio fichero.

Dónde están: en la carpeta de capturas (`imagenes.carpeta`, por defecto `documentos/capturas/`),
que el modelo ve como la raíz de solo lectura «capturas/».

Cuánto cuesta: la API cuenta una imagen como ≈ ancho × alto / 750 tokens, y reduce por su
cuenta las imágenes cuyo lado mayor pasa de 1568 px o que saldrían por encima de ≈ 1.600
tokens. Por eso una captura enorme no cuesta más de eso: mandarla más grande solo gasta
ancho de banda. (Es una estimación: la cifra exacta es la que factura la API.)
"""

from __future__ import annotations

import base64
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Formato → tipo MIME que espera la API.
TIPOS_IMAGEN = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}
# Patrones de nombre de imagen (para no esconderlas en la raíz de capturas).
PATRONES_IMAGEN = tuple(f"*{extension}" for extension in TIPOS_IMAGEN)
# Lado mayor a partir del cual la API reduce la imagen.
LADO_MAXIMO_API = 1568
# Tope aproximado de tokens que cuenta una imagen (la API la reduce si pasaría de aquí).
TOKENS_MAXIMOS_IMAGEN = 1_600
# Tokens aproximados por píxel (1 token ≈ 750 píxeles).
PIXELES_POR_TOKEN = 750


class ErrorDeImagen(Exception):
    """Una imagen que no se puede enviar; el mensaje se le enseña al usuario o al modelo."""


@dataclass(frozen=True)
class Imagen:
    ruta_modelo: str  # «capturas/nombre.png»
    tipo: str  # tipo MIME
    base64: str
    ancho: int
    alto: int
    bytes: int

    @property
    def tokens_estimados(self) -> int:
        """Lo que costará en tokens de entrada (con la reducción que aplica la API)."""
        ancho, alto = self.ancho, self.alto
        mayor = max(ancho, alto)
        if mayor > LADO_MAXIMO_API:
            escala = LADO_MAXIMO_API / mayor
            ancho, alto = int(ancho * escala), int(alto * escala)
        # Además, la API reduce toda imagen que saldría por encima de ≈ 1.600 tokens.
        return max(1, min(ancho * alto // PIXELES_POR_TOKEN, TOKENS_MAXIMOS_IMAGEN))

    def bloque(self) -> dict[str, Any]:
        """El bloque de contenido que entiende la API."""
        return {"type": "image", "source": {"type": "base64", "media_type": self.tipo, "data": self.base64}}

    def descripcion(self) -> str:
        return f"{self.ruta_modelo} ({self.ancho}×{self.alto}, {self.bytes / 1024:,.0f} KB, ≈ {self.tokens_estimados:,} tokens)"


# ── Dimensiones desde la cabecera ────────────────────────────────────────────
def dimensiones(datos: bytes) -> tuple[int, int]:
    """(ancho, alto) de una imagen PNG, GIF, JPEG o WebP leyendo solo su cabecera."""
    try:
        if datos[:8] == b"\x89PNG\r\n\x1a\n":
            return struct.unpack(">II", datos[16:24])
        if datos[:6] in (b"GIF87a", b"GIF89a"):
            return struct.unpack("<HH", datos[6:10])
        if datos[:2] == b"\xff\xd8":
            return _dimensiones_jpeg(datos)
        if datos[:4] == b"RIFF" and datos[8:12] == b"WEBP":
            return _dimensiones_webp(datos)
    except (struct.error, IndexError):
        pass
    raise ErrorDeImagen("No reconozco el formato de la imagen (el fichero está dañado o no es PNG, JPG, GIF ni WebP).")


def _dimensiones_jpeg(datos: bytes) -> tuple[int, int]:
    """Recorre los marcadores hasta el de cabecera de imagen (SOF0…SOF15, salvo DHT/JPG/DAC)."""
    posicion = 2
    while posicion + 9 < len(datos):
        if datos[posicion] != 0xFF:
            posicion += 1
            continue
        marcador = datos[posicion + 1]
        if marcador in (0xD8, 0x01) or 0xD0 <= marcador <= 0xD7:  # marcadores sin longitud
            posicion += 2
            continue
        longitud = struct.unpack(">H", datos[posicion + 2 : posicion + 4])[0]
        if 0xC0 <= marcador <= 0xCF and marcador not in (0xC4, 0xC8, 0xCC):
            alto, ancho = struct.unpack(">HH", datos[posicion + 5 : posicion + 9])
            return ancho, alto
        posicion += 2 + longitud
    raise ErrorDeImagen("No encuentro las dimensiones de la imagen JPEG.")


def _dimensiones_webp(datos: bytes) -> tuple[int, int]:
    formato = datos[12:16]
    if formato == b"VP8 ":  # con pérdida
        ancho, alto = struct.unpack("<HH", datos[26:30])
        return ancho & 0x3FFF, alto & 0x3FFF
    if formato == b"VP8L":  # sin pérdida
        bits = struct.unpack("<I", datos[21:25])[0]
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if formato == b"VP8X":  # ampliado
        return int.from_bytes(datos[24:27], "little") + 1, int.from_bytes(datos[27:30], "little") + 1
    raise ErrorDeImagen("No encuentro las dimensiones de la imagen WebP.")


# ── Preparar una imagen ──────────────────────────────────────────────────────
def preparar_imagen(ruta: Path, ruta_modelo: str, max_mb: float) -> Imagen:
    """Lee la imagen, comprueba formato y tamaño y la deja lista para enviar."""
    tipo = TIPOS_IMAGEN.get(ruta.suffix.lower())
    if tipo is None:
        raise ErrorDeImagen(f"«{ruta_modelo}» no es una imagen que pueda enviar (formatos: {', '.join(TIPOS_IMAGEN)}).")
    if not ruta.is_file():
        raise ErrorDeImagen(f"No existe la imagen «{ruta_modelo}».")
    tamano = ruta.stat().st_size
    if tamano > max_mb * 1_000_000:
        raise ErrorDeImagen(
            f"«{ruta_modelo}» pesa {tamano / 1_000_000:.1f} MB y el tope es {max_mb:g} MB (imagenes.max_mb; "
            "la API no admite más de 5 MB por imagen). Redúcela o recórtala."
        )
    datos = ruta.read_bytes()
    ancho, alto = dimensiones(datos)
    return Imagen(ruta_modelo, tipo, base64.b64encode(datos).decode("ascii"), ancho, alto, tamano)


def sin_imagenes(mensajes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Copia de la conversación con cada imagen sustituida por una nota de texto.

    Se usa al guardar (estado, traspaso): las imágenes en base64 harían los ficheros enormes
    y no hacen falta para el seguimiento. Al reanudar una sesión, el modelo recuerda su
    análisis de la imagen pero no la vuelve a ver (se puede adjuntar de nuevo con /imagen).
    """

    def limpio(bloque: Any) -> Any:
        if isinstance(bloque, dict) and bloque.get("type") == "image":
            return {"type": "text", "text": "[imagen adjuntada en la sesión original; no se conserva]"}
        if isinstance(bloque, dict) and isinstance(bloque.get("content"), list):
            return {**bloque, "content": [limpio(b) for b in bloque["content"]]}
        return bloque

    return [
        {**m, "content": [limpio(b) for b in m["content"]]} if isinstance(m.get("content"), list) else m
        for m in mensajes
    ]
