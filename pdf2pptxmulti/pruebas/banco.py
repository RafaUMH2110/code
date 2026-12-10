#!/usr/bin/env python3
"""
Banco de imágenes (fase 0): mide qué hace el motor con las figuras de un PDF.

    python3 banco.py                     corpus sintético, motor de ../cli
    python3 banco.py --motor RUTA        otro motor (para comparar antes/después)
    python3 banco.py mis.pdf otro.pdf    además, tus documentos

No llama a la API. Necesita PyMuPDF y Pillow.
"""

from __future__ import annotations

import argparse
import io
import random
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw

FUENTE_MATES = Path("/usr/share/fonts/truetype/dejavu/DejaVuMathTeXGyre.ttf")
ANCHO, ALTO = 600, 420  # puntos de la página sintética


def _foto(ancho: int, alto: int, semilla: int, modo: str = "RGB") -> Image.Image:
    azar = random.Random(semilla)
    img = Image.new("RGB", (ancho, alto), (210, 225, 235))
    dibujo = ImageDraw.Draw(img)
    for _ in range(60):
        x, y = azar.randrange(ancho), azar.randrange(alto)
        color = tuple(azar.randrange(20, 230) for _ in range(3))
        dibujo.ellipse((x, y, x + ancho // 7, y + alto // 7), fill=color)
    return img.convert(modo)


def _bytes(img: Image.Image, formato: str) -> bytes:
    memoria = io.BytesIO()
    img.save(memoria, format=formato, quality=92)
    return memoria.getvalue()


def _transparente() -> Image.Image:
    img = Image.new("RGBA", (900, 600), (0, 0, 0, 0))
    dibujo = ImageDraw.Draw(img)
    dibujo.ellipse((60, 60, 520, 520), fill=(30, 90, 170, 255))
    dibujo.rectangle((400, 200, 840, 480), fill=(220, 120, 40, 255))
    return img


# nombre → (bytes de la imagen original, caja en la página, rotación)
def casos_de_imagen() -> dict[str, tuple[bytes, tuple[float, float, float, float], int]]:
    caja = (100.0, 80.0, 460.0, 320.0)  # 3:2
    return {
        "jpeg-alta": (_bytes(_foto(2400, 1600, 1), "JPEG"), caja, 0),
        "jpeg-baja": (_bytes(_foto(360, 240, 2), "JPEG"), caja, 0),
        "png-transparente": (_bytes(_transparente(), "PNG"), caja, 0),
        "jpeg-cmyk": (_bytes(_foto(1200, 800, 3, "CMYK"), "JPEG"), caja, 0),
        "rotada-90": (_bytes(_foto(1200, 800, 4), "JPEG"), (180.0, 40.0, 420.0, 400.0), 90),
    }


def crear_corpus(carpeta: Path) -> list[tuple[str, Path, bytes | None, int]]:
    corpus = []
    for nombre, (datos, caja, giro) in casos_de_imagen().items():
        doc = pymupdf.open()
        pagina = doc.new_page(width=ANCHO, height=ALTO)
        pagina.insert_image(pymupdf.Rect(*caja), stream=datos, rotate=giro)
        ruta = carpeta / f"{nombre}.pdf"
        doc.save(ruta)
        corpus.append((nombre, ruta, datos, giro))
    return corpus


# Pares que NO son la misma figura aunque se parezcan mucho (una ecuación por página).
ECUACIONES = [
    ("x(k+1) = A x(k) + B u(k)", "x(k+1) = A x(k) + B w(k)"),
    ("y(k) = C x(k) + D u(k)", "y(k) = C x(k) + D e(k)"),
    ("G(s) = K / (s + a)", "G(s) = K / (s + b)"),
    ("M(z) = z^2 + p1 z + p2", "M(z) = z^3 + p1 z + p2"),
    ("u = Kp e + Ki s + Kd d", "u = Kp e - Ki s + Kd d"),
]


def pdf_de_ecuacion(ruta: Path, texto: str) -> None:
    doc = pymupdf.open()
    pagina = doc.new_page(width=ANCHO, height=ALTO)
    pagina.insert_font(fontname="mates", fontfile=str(FUENTE_MATES))
    pagina.insert_text((130, 220), texto, fontname="mates", fontsize=22)
    # Una raya debajo: el motor no busca nada en una página sin ningún trazo.
    pagina.draw_line((130, 232), (430, 232), width=0.8)
    doc.save(ruta)


def medir_imagen(motor, nombre: str, ruta: Path, original: bytes, giro: int) -> str:
    figuras = motor.figuras_de_pagina(ruta, 1)
    if not figuras:
        return f"{nombre:18} sin figura"
    figura = figuras[0]
    with Image.open(io.BytesIO(original)) as img:
        ancho, alto = img.size
        con_alfa = img.mode == "RGBA"
    if giro in (90, 270):
        ancho, alto = alto, ancho
    with Image.open(io.BytesIO(figura.datos)) as img:
        formato, modo = img.format, img.mode
    # La proporción se compara con la de la imagen tal como se ve en la página.
    with pymupdf.open(ruta) as doc:
        x0, y0, x1, y1 = doc[0].get_image_info()[0]["bbox"]
    error = abs((figura.alto / figura.ancho) / ((y1 - y0) / (x1 - x0)) - 1) * 100
    alfa = ("conservada" if "A" in modo else "PERDIDA") if con_alfa else "—"
    return (
        f"{nombre:18} original {ancho}×{alto} → {figura.ancho}×{figura.alto} {formato} {modo}"
        f" · {len(figura.datos) // 1024} KB · proporción {error:.1f} % · transparencia {alfa}"
    )


def medir_duplicados(motor, carpeta: Path) -> str:
    iguales_mal, lineas = 0, []
    for i, (una, otra) in enumerate(ECUACIONES):
        huellas = []
        for j, texto in enumerate((una, otra)):
            ruta = carpeta / f"ec{i}-{j}.pdf"
            pdf_de_ecuacion(ruta, texto)
            figuras = motor.figuras_de_pagina(ruta, 1)
            if figuras:
                huellas.append(figuras[0])
        if len(huellas) < 2:
            lineas.append(f"   {una!r}: no detectada")
            continue
        usadas: set[int] = set()
        motor.imagen_de_pagina(carpeta / f"ec{i}-0.pdf", 1, None, usadas)
        segunda = motor.imagen_de_pagina(carpeta / f"ec{i}-1.pdf", 1, None, usadas)
        iguales_mal += segunda is None
        lineas.append(f"   {una!r} / {otra!r}: {'DADAS POR IGUALES' if segunda is None else 'distintas'}")
    return f"Ecuaciones parecidas dadas por iguales: {iguales_mal} de {len(ECUACIONES)}\n" + "\n".join(lineas)


def medir_documento(motor, ruta: Path) -> str:
    tracemalloc.start()
    inicio = time.perf_counter()
    figuras = motor.catalogo_de_figuras(ruta)
    segundos = time.perf_counter() - inicio
    _, pico = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    tipos: dict[str, int] = {}
    for f in figuras:
        tipos[f.tipo] = tipos.get(f.tipo, 0) + 1
    kb = sum(len(f.datos) for f in figuras) // 1024
    return f"{ruta.name}: {len(figuras)} figuras {tipos} · {kb} KB · {segundos:.1f} s · pico Python {pico // 1_048_576} MB"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("pdfs", nargs="*", type=Path, help="documentos tuyos, además del corpus sintético")
    parser.add_argument("--motor", type=Path, default=Path(__file__).resolve().parent.parent / "cli")
    args = parser.parse_args()
    sys.path.insert(0, str(args.motor.resolve()))
    import pdf_a_pptx as motor

    with tempfile.TemporaryDirectory() as temporal:
        carpeta = Path(temporal)
        print("Imágenes")
        for nombre, ruta, original, giro in crear_corpus(carpeta):
            print("  " + medir_imagen(motor, nombre, ruta, original or b"", giro))
        if FUENTE_MATES.is_file():
            print(medir_duplicados(motor, carpeta))
        else:
            print(f"Sin la fuente {FUENTE_MATES.name}: no mido los duplicados de ecuaciones.")
    for ruta in args.pdfs:
        print(medir_documento(motor, ruta))
    return 0


if __name__ == "__main__":
    sys.exit(main())
