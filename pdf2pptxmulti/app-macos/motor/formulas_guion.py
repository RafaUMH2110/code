"""
Módulo `formulas_guion` del motor de PDF2PPTXMulti.

Marcar o desmarcar «Ecuaciones editables» cambia cómo se le piden las fórmulas
al modelo, pero no lo que cuenta la presentación. En vez de pedirla entera otra
vez, se parte de lo guardado con la casilla al revés y solo se reescriben las
fórmulas: al marcarla, con una llamada que lleva esos textos y no el PDF; al
desmarcarla, sin llamar.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import replace
from functools import partial
from typing import Any
from collections.abc import Callable
from typing import Final
from collections.abc import Iterator

from . import cliente as _cliente
from .cache import (
    clave_de_conversion,
    leer_cache,
)
from .configuracion import log
from .datos import (
    Config,
    ErrorDeUso,
    comprobar_cancelacion,
)
from .ecuaciones import (
    PATRON_FORMULA,
    latex_a_texto,
)
from .pdf_origen import InfoPdf

# Textos de una diapositiva que pueden llevar fórmulas; los títulos y el código, no.
CAMPOS_CON_FORMULAS: Final[frozenset[str]] = frozenset(
    {"texto", "puntos", "subtitulo", "remate", "tabla", "cierre_puntos"}
)
CAMPOS_INTOCABLES: Final[frozenset[str]] = frozenset({"codigo", "lenguaje", "tipo", "figura_id", "pdf"})
PINTA_DE_FORMULA: Final = re.compile(r"[=≤≥≠≈√∑∫π∞^]|[A-Za-z]\([sztk]\b|[A-Za-z]_\w")
TEXTOS_POR_LLAMADA: Final[int] = 60

ESQUEMA_FORMULAS: Final[dict[str, Any]] = {
    "type": "object",
    "properties": {"textos": {"type": "array", "items": {"type": "string"}}},
    "required": ["textos"],
    "additionalProperties": False,
}

SISTEMA_FORMULAS: Final[str] = (
    "Recibes textos de una presentación docente. Devuelve en «textos» exactamente un elemento por cada "
    "uno y en el mismo orden, igual que está pero con TODA expresión matemática escrita en LaTeX y entre "
    "signos de dólar, por ejemplo $G_p(z)=\\frac{z+1}{z(z-2)}$ o $T=0.5$. La expresión entera en un solo "
    "par de dólares; las palabras y las unidades, fuera. No cambies, añadas ni quites nada más; si un "
    "texto no lleva ninguna expresión, devuélvelo idéntico."
)


def _textos(nodo: Any, campo: str = "") -> Iterator[tuple[str, str, Callable[[str], None]]]:
    """(campo, texto, cómo cambiarlo) de cada cadena de lo guardado."""
    if isinstance(nodo, dict):
        pares: Any = nodo.items()
    elif isinstance(nodo, list):
        pares = enumerate(nodo)
    else:
        return
    for clave, valor in pares:
        suyo = clave if isinstance(clave, str) else campo
        if suyo in CAMPOS_INTOCABLES:
            continue
        if isinstance(valor, str):
            yield suyo, valor, partial(nodo.__setitem__, clave)
        else:
            yield from _textos(valor, suyo)


def _solo_cambia_las_formulas(antes: str, despues: str) -> bool:
    """Las mismas cifras y ninguna palabra nueva fuera de los dólares."""
    def cifras(t: str) -> Counter[str]:
        return Counter(c for c in t if c in "0123456789")

    def palabras(t: str) -> set[str]:
        return {p.casefold() for p in re.findall(r"[^\W\d_]{4,}", t)}

    return cifras(antes) == cifras(despues) and palabras(PATRON_FORMULA.sub(" ", despues)) <= palabras(antes)


def _poner_dolares(cliente: Any, cfg: Config, datos: dict[str, Any]) -> bool:
    """Pide en LaTeX las fórmulas de lo guardado. False si la respuesta no sirve."""
    huecos = [
        (texto, poner) for campo, texto, poner in _textos(datos)
        if campo in CAMPOS_CON_FORMULAS and "$" not in texto and PINTA_DE_FORMULA.search(texto)
    ]
    unicos = list(dict.fromkeys(texto for texto, _ in huecos))
    hechas: dict[str, str] = {}
    for desde in range(0, len(unicos), TEXTOS_POR_LLAMADA):
        comprobar_cancelacion(cfg)
        tanda = unicos[desde : desde + TEXTOS_POR_LLAMADA]
        respuesta = _cliente.llamar_modelo(
            cliente,
            cfg,
            sistema=SISTEMA_FORMULAS,
            contenido=[{"type": "text", "text": json.dumps(tanda, ensure_ascii=False)}],
            esquema=ESQUEMA_FORMULAS,
            etiqueta="fórmulas",
        )
        nuevos = respuesta.get("textos") or []
        if len(nuevos) != len(tanda):
            return False
        hechas.update(zip(tanda, map(str, nuevos), strict=True))
    for texto, poner in huecos:
        if _solo_cambia_las_formulas(texto, hechas[texto]):
            poner(hechas[texto])
    return True


def aprovechar_la_otra_forma(cliente: Any, cfg: Config, info: InfoPdf, modo: str) -> dict[str, Any]:
    """Lo guardado con «Ecuaciones editables» al revés, adaptado; vacío si no hay."""
    otra = replace(cfg, ecuaciones_editables=not cfg.ecuaciones_editables)
    datos = leer_cache(clave_de_conversion(otra, info, modo))
    if not datos.get("lotes"):
        return {}
    if cfg.ecuaciones_editables:
        log.info("⚡ El guion ya estaba escrito sin «Ecuaciones editables»: solo se reescriben sus fórmulas.")
        try:
            sirve = _poner_dolares(cliente, cfg, datos)
        except ErrorDeUso as exc:
            log.debug("No he podido reescribir las fórmulas: %s", exc, exc_info=True)
            sirve = False
        if not sirve:
            log.warning("⚠ No he podido reescribir las fórmulas: pido el guion entero.")
            return {}
    else:
        log.info("⚡ El guion ya estaba escrito con «Ecuaciones editables»: paso sus fórmulas a texto, sin llamar.")
        for _campo, texto, poner in _textos(datos):
            if "$" in texto:
                poner(PATRON_FORMULA.sub(lambda h: latex_a_texto(h[1]), texto))
    return datos
