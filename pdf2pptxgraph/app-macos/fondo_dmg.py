#!/usr/bin/env python3
"""
Dibuja el fondo de la ventana del .dmg: una instrucción arriba, una línea fina y
una flecha entre la app y «Aplicaciones».

    python3 fondo_dmg.py CARPETA NOMBRE_DE_LA_APP [--nota "texto"]

Escribe `fondo.png` (660×400) y `fondo@2x.png` (1320×800, para pantallas Retina) en
CARPETA. `crear_dmg.sh` los une en un .tiff con `tiffutil` y se los da a dmgbuild.
Las medidas de aquí tienen que coincidir con las de `dmg_ajustes.py`.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ANCHO, ALTO = 660, 400  # en puntos: el tamaño de la ventana
CENTRO_ICONOS_Y = 215  # donde dmg_ajustes.py pone el centro de los iconos
APP_X, CARPETA_X = 180, 480  # y de sus iconos
GRIS = (122, 122, 122)
GRIS_SUAVE = (190, 190, 190)

# Tipografías del sistema, de más a menos deseable (índice = cara dentro de la colección).
FUENTES_NEGRITA = [
    ("/System/Library/Fonts/Helvetica.ttc", 1),
    ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 0),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0),
]
FUENTES_NORMAL = [
    ("/System/Library/Fonts/Helvetica.ttc", 0),
    ("/System/Library/Fonts/Supplemental/Arial.ttf", 0),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 0),
]


def _fuente(candidatas: list[tuple[str, int]], tamano: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for ruta, cara in candidatas:
        try:
            return ImageFont.truetype(ruta, tamano, index=cara)
        except OSError:
            continue
    return ImageFont.load_default(tamano)


def _centrado(dibujo: ImageDraw.ImageDraw, texto: str, y: int, fuente, color, escala: int) -> None:
    caja = dibujo.textbbox((0, 0), texto, font=fuente)
    ancho = caja[2] - caja[0]
    dibujo.text(((ANCHO * escala - ancho) // 2 - caja[0], y), texto, font=fuente, fill=color)


def dibujar(escala: int, nombre: str, nota: str) -> Image.Image:
    """El fondo a `escala` píxeles por punto (1 normal, 2 Retina)."""
    imagen = Image.new("RGB", (ANCHO * escala, ALTO * escala), (255, 255, 255))
    d = ImageDraw.Draw(imagen)

    titulo = _fuente(FUENTES_NEGRITA, 20 * escala)
    _centrado(d, f"Arrastra {nombre} a la carpeta Aplicaciones", 38 * escala, titulo, GRIS, escala)
    d.line([(30 * escala, 82 * escala), ((ANCHO - 30) * escala, 82 * escala)], fill=GRIS_SUAVE, width=escala)

    # La flecha: un trazo grueso y una punta triangular, entre los dos iconos.
    y = CENTRO_ICONOS_Y * escala
    x0, x1 = (APP_X + 92) * escala, (CARPETA_X - 92) * escala
    grosor = 7 * escala
    punta = 22 * escala
    d.line([(x0, y), (x1 - punta + escala, y)], fill=GRIS, width=grosor)
    d.polygon([(x1, y), (x1 - punta, y - 15 * escala), (x1 - punta, y + 15 * escala)], fill=GRIS)

    lineas = nota.splitlines()
    for i, linea in enumerate(lineas):  # una línea, o dos más juntas
        y = (352 if len(lineas) == 1 else 344 + 20 * i) * escala
        _centrado(d, linea, y, _fuente(FUENTES_NORMAL, 13 * escala), GRIS, escala)
    return imagen


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("carpeta", type=Path)
    parser.add_argument("nombre")
    parser.add_argument("--nota", default="", help="línea pequeña al pie (p. ej. cómo abrirla sin firma)")
    args = parser.parse_args()
    args.carpeta.mkdir(parents=True, exist_ok=True)
    dibujar(1, args.nombre, args.nota).save(args.carpeta / "fondo.png")
    dibujar(2, args.nombre, args.nota).save(args.carpeta / "fondo@2x.png")


if __name__ == "__main__":
    main()
