"""
Módulo `notas` del motor de PDF2PPTXMulti.

El modelo escribe las notas del ponente con cada diapositiva, pero las que crea
o parte después el programa (figuras sin sitio, continuaciones, código o tablas
recuperados) salen sin ellas. Aquí se piden las que faltan, con el contenido de
la diapositiva, el texto de su página y, si es solo una figura, la imagen.
"""

from __future__ import annotations

import base64
import hashlib
import json
from typing import Any
from typing import Final

from . import cliente as _cliente
from .configuracion import log
from .datos import (
    Cancelado,
    Config,
    Diapositiva,
    ErrorDeUso,
    Guion,
    comprobar_cancelacion,
)
from .figuras_busqueda import figuras_de_pagina
from .pdf_origen import (
    abrir_pdf,
    texto_de_pagina,
)

DIAPOSITIVAS_POR_LLAMADA: Final[int] = 10
LETRAS_DE_PAGINA: Final[int] = 3000
TIPOS_CON_NOTAS: Final[tuple[str, ...]] = ("contenido", "dos_columnas", "cita")

ESQUEMA_NOTAS: Final[dict[str, Any]] = {
    "type": "object",
    "properties": {
        "notas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"id": {"type": "integer"}, "texto": {"type": "string"}},
                "required": ["id", "texto"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["notas"],
    "additionalProperties": False,
}


def _sistema(cfg: Config) -> str:
    encargo = " ".join(
        f"{nombre}: {valor}." for nombre, valor in
        (("Público", cfg.publico), ("Tono", cfg.tono), ("Instrucciones del autor", cfg.instrucciones)) if valor
    )
    return (
        "Escribes las notas del ponente de diapositivas ya redactadas, en su mismo idioma: de 2 a 4 frases "
        "con lo que se dice en voz alta y no está escrito (el porqué, cómo leer la figura o la tabla, con qué "
        "enlaza). Apóyate solo en la diapositiva, el texto de la página y la imagen: no inventes datos ni "
        "cifras. Sin LaTeX ni formato. Si una continúa a otra, no repitas sus notas. Devuelve en «notas» un "
        f"elemento por diapositiva, con su id. {encargo}"
    ).strip()


def _ficha(d: Diapositiva, anteriores: str) -> dict[str, Any]:
    """Lo que se le cuenta al modelo de una diapositiva; lo vacío no se envía."""
    campos = {
        "titulo": d.titulo,
        "subtitulo": d.subtitulo,
        "puntos": [p.texto for p in d.puntos],
        "codigo": d.codigo,
        "tabla": d.tabla,
        "remate": d.remate,
        "pagina": d.pagina,
        "notas_de_la_anterior": anteriores,
    }
    return {clave: valor for clave, valor in campos.items() if valor}


def _imagenes(cfg: Config, d: Diapositiva) -> list[bytes]:
    """Las figuras de una diapositiva que no tiene otra cosa que enseñar."""
    if d.puntos or d.codigo or d.tabla or not (d.figura and d.pagina and cfg.pdf):
        return []
    suyas = {d.figura, *d.figuras_extra}
    return [f.datos for f in figuras_de_pagina(cfg.pdf, d.pagina, cfg.contrasena) if f.huella in suyas]


def _huella(d: Diapositiva) -> str:
    base = json.dumps([_ficha(d, ""), d.figura, d.figuras_extra], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:24]


def _pedir(
    cliente: Any, cfg: Config, grupo: list[tuple[Diapositiva, str]], paginas: dict[int, str]
) -> dict[int, str] | None:
    """{id: notas} de un grupo de diapositivas, o None si no se han podido pedir."""
    contenido: list[dict[str, Any]] = []
    for pagina in sorted({d.pagina for d, _ in grupo if paginas.get(d.pagina)}):
        contenido.append({"type": "text", "text": f"Texto de la página {pagina}:\n{paginas[pagina]}"})
    for i, (d, anteriores) in enumerate(grupo):
        ficha = json.dumps({"id": i, **_ficha(d, anteriores)}, ensure_ascii=False)
        contenido.append({"type": "text", "text": f"Diapositiva:\n{ficha}"})
        for datos in _imagenes(cfg, d):
            tipo = "image/jpeg" if datos[:2] == b"\xff\xd8" else "image/png"
            fuente = {"type": "base64", "media_type": tipo, "data": base64.b64encode(datos).decode("ascii")}
            contenido.append({"type": "image", "source": fuente})
    try:
        respuesta = _cliente.llamar_modelo(
            cliente, cfg, sistema=_sistema(cfg), contenido=contenido, esquema=ESQUEMA_NOTAS, etiqueta="notas",
        )
    except Cancelado:
        raise  # «Cancelar» y el tope de coste paran la conversión entera
    except ErrorDeUso as exc:
        log.warning("⚠ No he podido completar las notas (%s): esas diapositivas van sin ellas.", exc)
        return None
    lista = respuesta.get("notas")
    if not isinstance(lista, list):
        return None
    return {
        e["id"]: str(e.get("texto") or "").strip()
        for e in lista if isinstance(e, dict) and isinstance(e.get("id"), int)
    }


def _sin_notas(guion: Guion) -> list[tuple[Diapositiva, str]]:
    """Las diapositivas que no tienen notas, con las de la anterior si continúan en la misma página."""
    faltan: list[tuple[Diapositiva, str]] = []
    for i, d in enumerate(guion.diapositivas):
        if d.tipo in TIPOS_CON_NOTAS and not d.notas.strip():
            previa = guion.diapositivas[i - 1] if i else None
            continua = previa is not None and previa.pagina == d.pagina
            faltan.append((d, previa.notas if previa is not None and continua else ""))
    return faltan


def _textos_de_las_paginas(cfg: Config, nuevas: list[tuple[Diapositiva, str]]) -> dict[int, str]:
    """El texto de las páginas de origen de esas diapositivas."""
    paginas: dict[int, str] = {}
    if cfg.pdf:
        lector = abrir_pdf(cfg.pdf, cfg.contrasena)
        for numero in {d.pagina for d, _ in nuevas if 0 < d.pagina <= len(lector.pages)}:
            paginas[numero] = texto_de_pagina(lector, numero - 1)[:LETRAS_DE_PAGINA]
    return paginas


def _pedir_las_nuevas(
    cliente: Any,
    cfg: Config,
    nuevas: list[tuple[Diapositiva, str]],
    huellas: dict[int, str],
    guardadas: dict[str, str],
) -> None:
    """Pide las notas de las diapositivas nuevas por grupos y las apunta en `guardadas`."""
    log.info("→ notas del ponente para %d diapositiva(s) que no las tenían", len(nuevas))
    paginas = _textos_de_las_paginas(cfg, nuevas)
    for desde in range(0, len(nuevas), DIAPOSITIVAS_POR_LLAMADA):
        comprobar_cancelacion(cfg)
        grupo = nuevas[desde : desde + DIAPOSITIVAS_POR_LLAMADA]
        respuesta = _pedir(cliente, cfg, grupo, paginas)
        if respuesta is not None:
            for i, (d, _) in enumerate(grupo):
                guardadas[huellas[id(d)]] = respuesta.get(i, "")


def completar_notas(cliente: Any, cfg: Config, guion: Guion, guardadas: dict[str, str]) -> int:
    """
    Pone notas a las diapositivas que no las tienen. Devuelve cuántas ha completado.

    No toca las que ya hay. `guardadas` (huella → notas) es lo que ya se pidió en
    esta conversión; se amplía con lo nuevo para no pagarlo dos veces.
    """
    if not cfg.notas:
        return 0
    faltan = _sin_notas(guion)
    if not faltan:
        return 0
    huellas = {id(d): _huella(d) for d, _ in faltan}
    nuevas = [(d, a) for d, a in faltan if huellas[id(d)] not in guardadas]
    if nuevas:
        _pedir_las_nuevas(cliente, cfg, nuevas, huellas, guardadas)
    hechas = 0
    for d, _ in faltan:
        if texto := guardadas.get(huellas[id(d)], ""):
            d.notas = texto
            hechas += 1
    return hechas
