"""
Módulo `contenido` del motor de PDF2PPTXGraph.
"""

from __future__ import annotations

import base64
from typing import Any

from .configuracion import (
    LIMITE_MB_PETICION,
    log,
)
from .datos import (
    Config,
)
from .extractos import (
    resumen_de_extractos,
)
from .pdf_origen import (
    recortar_pdf,
    texto_de_lote,
)
from .reparto_figuras import (
    resumen_de_figuras,
)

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
