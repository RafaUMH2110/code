# ruff: noqa: F401
"""Dependencias de terceros del motor, con un mensaje claro si falta alguna."""

from __future__ import annotations

import sys

try:
    import anthropic
    from pypdf import PdfReader
    from pypdf import PdfWriter
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.dml import MSO_LINE
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.shapes import PP_PLACEHOLDER
    from pptx.enum.text import MSO_ANCHOR
    from pptx.enum.text import MSO_AUTO_SIZE
    from pptx.enum.text import PP_ALIGN
    from lxml import etree
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    from pptx.opc.package import Part
    from pptx.oxml.ns import qn
    from pptx.oxml.xmlchemy import OxmlElement
    from pptx.util import Emu
    from pptx.util import Inches
    from pptx.util import Pt
except ModuleNotFoundError as exc:  # pragma: no cover - solo en instalación incompleta
    print(
        f"Falta la dependencia «{exc.name}».\n"
        "Instala todo con:\n"
        "    python -m pip install -r requirements.txt",
        file=sys.stderr,
    )
    raise SystemExit(2) from exc
