#!/usr/bin/env python3
"""
Revisa cómo lee el modelo las ecuaciones de un PDF, con LaTeX de verdad.

Para cada ecuación que la copia desde PowerPoint (--desde-pptx) habría dejado
como imagen, saca su recorte, le pide al modelo el LaTeX, lo compila con
pdflatex (MacTeX, TeX Live…) y junta en un informe HTML, una fila por ecuación:

    recorte del PDF   |   LaTeX compilado   |   el LaTeX   |   ¿pasa a ecuación de PowerPoint?

Mirar las dos imágenes lado a lado es la forma más rápida de ver si el modelo ha
entendido bien una fórmula. Sin pdflatex en el PATH el informe sale igual, solo
con el recorte y el texto del LaTeX.

Uso (desde esta carpeta):

    python3 revisar_ecuaciones.py ../ruta/documento.pdf
    python3 revisar_ecuaciones.py documento.pdf --paginas 3-6 --salida revision-ecuaciones
    python3 revisar_ecuaciones.py documento.pdf --modelo claude-sonnet-5

Usa la API (la clave de siempre: entorno, .env o llavero). Cuesta unos céntimos.
"""

from __future__ import annotations

import argparse
import html
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ.parent / "cli"))

import pdf_a_pptx as app  # noqa: E402

PLANTILLA_TEX = r"""\documentclass[border=6pt,varwidth=16cm]{standalone}
\usepackage{amsmath,amssymb,mathtools}
\begin{document}
$\displaystyle %s$
\end{document}
"""


def compilar(latex: str, destino: Path) -> bool:
    """Compila una ecuación a PNG con pdflatex. False si no hay pdflatex o falla."""
    if shutil.which("pdflatex") is None:
        return False
    import pymupdf

    with tempfile.TemporaryDirectory() as tmp:
        fuente = Path(tmp) / "ec.tex"
        fuente.write_text(PLANTILLA_TEX % latex, encoding="utf-8")
        try:
            subprocess.run(
                ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", fuente.name],
                cwd=tmp, capture_output=True, timeout=60, check=True,
            )
        except (subprocess.SubprocessError, OSError):
            return False
        pdf = Path(tmp) / "ec.pdf"
        if not pdf.is_file():
            return False
        with pymupdf.open(pdf) as doc:
            doc[0].get_pixmap(dpi=200, alpha=False).save(str(destino))
    return True


def recortes_del_pdf(pdf: Path, paginas: tuple[int, int] | None, contrasena: str | None):
    """(página, caja, tamaño, PNG) de cada ecuación que la copia habría dejado como imagen."""
    modulo = app._pymupdf()
    documento = app._documento(pdf, contrasena)
    if modulo is None or documento is None:
        raise SystemExit("Hace falta PyMuPDF (python -m pip install pymupdf).")
    desde, hasta = paginas or (1, documento.page_count)
    primera = documento[desde - 1].rect
    cfg = app.Config(pdf=pdf, contrasena=contrasena)
    copia = app._Copia(cfg, float(primera.width), float(primera.height))
    for numero in range(desde, min(hasta, documento.page_count) + 1):
        hoja = modulo.open()
        try:
            hoja.insert_pdf(documento, from_page=numero - 1, to_page=numero - 1)
            pagina = hoja[0]
            extractos = app.extractos_de_pagina(pdf, numero, contrasena)
            _filas, _imagenes, formulas = app._renglones(pagina, [e.caja for e in extractos])
            for region, tamano in copia._regiones_de_ecuacion(modulo, pagina, formulas):
                png = copia._recortar_ecuacion(pagina, region)
                if png:
                    yield numero, region, tamano, png
        finally:
            hoja.close()


def principal() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("pdf", type=Path)
    p.add_argument("--paginas", help="rango, por ejemplo 3-6")
    p.add_argument("--salida", type=Path, default=Path("revision-ecuaciones"))
    p.add_argument("--modelo", default=app.MODELO)
    p.add_argument("--clave", default="")
    p.add_argument("--contrasena")
    args = p.parse_args()

    rango = None
    if args.paginas:
        a, _, b = args.paginas.partition("-")
        rango = (int(a), int(b or a))
    items = list(recortes_del_pdf(args.pdf, rango, args.contrasena))
    if not items:
        print("No he encontrado ecuaciones en ese PDF (ninguna línea con fuente matemática).")
        return 0
    print(f"{len(items)} ecuación(es). Pidiendo el LaTeX al modelo…")

    cfg = app.Config(pdf=args.pdf, modelo=args.modelo, clave=args.clave, cache=False)
    latex = app.transcribir_ecuaciones(app.crear_cliente(args.clave), cfg, [it[3] for it in items])

    args.salida.mkdir(parents=True, exist_ok=True)
    filas = []
    con_tex = shutil.which("pdflatex") is not None
    herramientas = app._herramientas_de_ecuaciones()
    for n, ((pagina, _region, tamano, png), tex) in enumerate(zip(items, latex, strict=True), 1):
        (args.salida / f"{n:03d}-original.png").write_bytes(png)
        compilada = bool(tex) and compilar(tex, args.salida / f"{n:03d}-latex.png")
        omml = bool(tex) and herramientas is not None and app.latex_a_omml(tex, tamano, herramientas) is not None
        estado = (
            "✓ ecuación editable" if omml else
            "✗ no se convierte: se quedaría como imagen" if tex else
            "✗ el modelo no la lee: se quedaría como imagen"
        )
        original = f'<img src="{n:03d}-original.png" style="max-width:420px">'
        mia = f'<img src="{n:03d}-latex.png" style="max-width:420px">' if compilada else (
            "<i>sin compilar (falta pdflatex, o el LaTeX no compila)</i>" if tex else "")
        filas.append(
            f"<tr><td>{n}<br>pág. {pagina}</td><td>{original}</td><td>{mia}</td>"
            f"<td><code>{html.escape(tex or '')}</code></td><td>{estado}</td></tr>"
        )
    informe = args.salida / "informe.html"
    informe.write_text(
        "<!doctype html><meta charset=utf-8><title>Revisión de ecuaciones</title>"
        "<style>body{font:14px system-ui;margin:2em}td{border-top:1px solid #ccc;padding:8px;vertical-align:middle}"
        "code{font-size:12px}</style>"
        f"<h2>{html.escape(args.pdf.name)} · {len(items)} ecuaciones</h2>"
        + ("" if con_tex else "<p><b>pdflatex no está en el PATH:</b> no se ha compilado ningún LaTeX.</p>")
        + "<table><tr><th>#</th><th>Recorte del PDF</th><th>LaTeX compilado</th><th>LaTeX</th><th>PowerPoint</th></tr>"
        + "".join(filas) + "</table>",
        encoding="utf-8",
    )
    print(f"Informe: {informe}  ·  {cfg.contador.resumen()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
