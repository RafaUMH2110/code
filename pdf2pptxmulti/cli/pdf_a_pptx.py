#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
pdf_a_pptx.py — Convierte un PDF en una presentación de PowerPoint con Claude, GPT o Gemini.

Es solo el lanzador de la línea de órdenes: el motor es el paquete `app-macos/motor/`,
que es **la única copia** (la usan igual este script y la app de escritorio).

Uso rápido
----------
    python pdf_a_pptx.py                                   # modo interactivo
    python pdf_a_pptx.py apunte.pdf                        # salida: apunte.pptx
    python pdf_a_pptx.py apunte.pdf -o tema3.pptx --max-diapositivas 20
    python pdf_a_pptx.py apunte.pdf --modelo claude-opus-5-5 --effort xhigh
    python pdf_a_pptx.py apunte.pdf --modelo gpt-6.2-sol --verbosidad low
    python pdf_a_pptx.py apunte.pdf --modelo gemini-4-hydrogen --detalle-pdf high --servicio flex
    python pdf_a_pptx.py apunte.pdf --plantilla umh-azul
    python pdf_a_pptx.py --listar-modelos / --listar-plantillas

Todas las opciones: `python pdf_a_pptx.py --help` y el MANUAL.md de esta carpeta.
Requisitos: ver requirements.txt. Claves de API: variables de entorno ANTHROPIC_API_KEY,
OPENAI_API_KEY o GEMINI_API_KEY (o fichero .env junto a este script).

Autor: Rafael Puerto · Departamento de Ingeniería de Sistemas y Automática, UMH
Generado con IA · Revisado por el autor
"""

from __future__ import annotations

import sys
from pathlib import Path

# El motor vive en ../app-macos/motor (una sola copia para el script y la app).
_APP = Path(__file__).resolve().parent.parent / "app-macos"
if str(_APP) not in sys.path:
    sys.path.insert(0, str(_APP))

from motor import pdf_a_pptx as _motor  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(_motor.main())

# Al importarlo (`import pdf_a_pptx`, como hacen las pruebas) se obtiene el propio motor.
sys.modules[__name__] = _motor
