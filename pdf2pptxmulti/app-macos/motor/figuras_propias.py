"""
Módulo `figuras_propias` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
from typing import Any
from typing import Final
from collections.abc import Sequence

from . import utiles as _utiles
from .configuracion import (
    FIGURA_ANCHO_MAXIMO_PX,
    log,
)
from .datos import (
    ErrorDeUso,
)
from .extractos import (
    extractos_de_pagina,
)
from .figuras_busqueda import (
    figuras_de_pagina,
    ordenar_para_repartir,
)
from .figuras_imagen import (
    _identicas,
    _miniatura,
    _parecidas,
    _pillow,
    _tiene_alfa,
)
from .figuras_regiones import (
    Caja,
    Figura,
    _ECUACION_DE_PNG,
    _ROTULO_DE_PNG,
    _SVG_DE_PNG,
    _documento,
    _solapan,
)

# ── Figuras puestas a mano: la propia, y el recorte ──────────────────────────
#
# La detección automática acierta casi siempre, pero hay dos casos que no puede
# resolver y que son justamente los que más molestan: la figura que uno tiene
# en mejor calidad por otro lado, y la que sale bien pero con medio pie de foto
# o un trozo de la página de al lado. Para eso están estas dos.

# Lo que se acepta como figura propia. Pillow abre más formatos, pero python-pptx
# no los inserta todos: esto es lo que seguro acaba bien en el .pptx.
FORMATOS_PROPIOS: Final[tuple[str, ...]] = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff")


MAX_MB_FIGURA_PROPIA: Final[float] = 25.0


def _con_su_modo(img: Any) -> Any:
    """Copia en un modo que PNG y PowerPoint entienden, sin perder la transparencia."""
    if _tiene_alfa(img):
        return img.convert("RGBA")
    return img.copy() if img.mode in ("RGB", "L") else img.convert("RGB")


def cargar_figura_propia(ruta: Path | str) -> bytes:
    """
    Lee una imagen del disco y la deja lista para meterla en una diapositiva.

    Se normaliza a PNG y se reduce si viene enorme, igual que las figuras
    extraídas del PDF: una foto de 6.000 píxeles de ancho engorda el .pptx
    varios megas sin verse mejor proyectada.
    """
    origen = Path(ruta).expanduser()
    if not origen.is_file():
        raise ErrorDeUso(f"No encuentro la imagen: {origen}")
    if origen.suffix.lower() not in FORMATOS_PROPIOS:
        admitidos = ", ".join(FORMATOS_PROPIOS)
        raise ErrorDeUso(f"«{origen.suffix}» no es un formato de imagen admitido ({admitidos}).")
    megas = origen.stat().st_size / 1_048_576
    if megas > MAX_MB_FIGURA_PROPIA:
        raise ErrorDeUso(
            f"La imagen ocupa {megas:.0f} MB, demasiado para una diapositiva "
            f"(el tope son {MAX_MB_FIGURA_PROPIA:.0f} MB)."
        )

    datos = origen.read_bytes()
    Image = _pillow()
    if Image is None:
        return datos  # sin Pillow se mete tal cual: python-pptx se apaña
    try:
        with Image.open(io.BytesIO(datos)) as original:
            img = _con_su_modo(original)
            if img.width > FIGURA_ANCHO_MAXIMO_PX:
                alto = round(img.height * FIGURA_ANCHO_MAXIMO_PX / img.width)
                img = img.resize((FIGURA_ANCHO_MAXIMO_PX, alto), Image.LANCZOS)
            memoria = io.BytesIO()
            img.save(memoria, format="PNG", optimize=True)
            return memoria.getvalue()
    except Exception as exc:  # noqa: BLE001 - un fichero con extensión mentirosa
        raise ErrorDeUso(f"No he podido leer la imagen «{origen.name}»: {exc}") from exc


def recortar_imagen(datos: bytes, recorte: Sequence[float]) -> bytes:
    """
    Aplica un recorte a una imagen ya cargada.

    El recorte va en proporciones de 0 a 1 (x0, y0, x1, y1), no en píxeles: así
    sigue valiendo aunque la figura se vuelva a extraer a otra resolución, que
    es justo lo que pasa al reabrir un guion guardado.
    """
    if len(recorte) != 4:
        return datos
    x0, y0, x1, y1 = (max(0.0, min(1.0, float(v))) for v in recorte)
    if x1 - x0 < 0.02 or y1 - y0 < 0.02:
        return datos  # un recorte de dos píxeles es un clic, no una intención
    Image = _pillow()
    if Image is None:
        return datos
    try:
        with Image.open(io.BytesIO(datos)) as original:
            img = _con_su_modo(original)
            caja = (
                round(x0 * img.width),
                round(y0 * img.height),
                round(x1 * img.width),
                round(y1 * img.height),
            )
            img = img.crop(caja)
            memoria = io.BytesIO()
            img.save(memoria, format="PNG", optimize=True)
            return memoria.getvalue()
    except Exception as exc:  # noqa: BLE001 - el recorte nunca debe tumbar el montaje
        log.debug("No he podido recortar la figura: %s", exc, exc_info=True)
        return datos


def _clave_png(datos: bytes) -> str:
    return hashlib.sha1(datos).hexdigest()


def svg_de_figura(png: bytes) -> bytes | None:
    """El SVG de esa figura, si se generó al elegirla; None si no hay."""
    return _SVG_DE_PNG.get(_clave_png(png))


ALT_MAXIMO: Final[int] = 250  # caracteres; más largo, los lectores de pantalla lo cortan


def rotulo_de_figura(datos: bytes) -> str:
    """El rótulo que llevaba esa figura en el PDF; cadena vacía si no tenía."""
    return _ROTULO_DE_PNG.get(_clave_png(datos), "")


def texto_alternativo(datos: bytes, titulo: str = "") -> str:
    """
    El texto alternativo de una figura, para lectores de pantalla.

    Su rótulo en el PDF si lo tenía («Figura 2.2: Clases de direcciones IP»); si no,
    una frase con el título de la diapositiva. Nunca vacío ni demasiado largo.
    """
    texto = " ".join(rotulo_de_figura(datos).split())
    if not texto:
        titulo = " ".join(titulo.split())
        texto = f"Figura de «{titulo}»" if titulo else "Figura"
    return texto if len(texto) <= ALT_MAXIMO else texto[: ALT_MAXIMO - 1].rstrip() + "…"


def svg_de_region(
    ruta: Path, numero: int, caja: Caja, contrasena: str | None = None, margen: float = 0.0
) -> bytes | None:
    """
    La región de una página como SVG, con el texto convertido en trazos.

    MuPDF escribe el SVG de la página entera aunque se recorte con la caja de
    página (83 KB por figura en un apunte sencillo), así que antes de exportar
    se borra todo lo que queda fuera de la región, en una copia de la página
    en memoria. Queda en una quinta parte y se ve igual. El texto va como
    trazos para que no dependa de las fuentes del equipo donde se abra.

    Keynote y PowerPoint enseñan el SVG en lugar del PNG, así que debe cubrir lo mismo: la
    `caja` de la figura es la del PNG (`margen` es un añadido opcional). Las imágenes ráster se
    recortan por píxeles, no se borran enteras: una que roza el borde (la mitad ráster de una
    figura doble) se quedaba fuera.

    Devuelve None si PyMuPDF falla (la figura seguirá yendo como PNG).
    """
    doc = _documento(ruta, contrasena)
    if doc is None or not 1 <= numero <= doc.page_count:
        return None
    try:
        pymupdf = _utiles._pymupdf()  # existe: `_documento` ya lo comprobó
        copia = pymupdf.open()
        copia.insert_pdf(doc, from_page=numero - 1, to_page=numero - 1)
        pagina = copia[0]
        pagina_rect = pagina.rect
        region = pymupdf.Rect(*caja) + (-margen, -margen, margen, margen)
        region &= pagina_rect
        # Un pequeño margen para que el borrado no roce los trazos del borde.
        conservar = pymupdf.Rect(region.x0 - 3, region.y0 - 3, region.x1 + 3, region.y1 + 3) & pagina_rect
        for fuera in (
            pymupdf.Rect(pagina_rect.x0, pagina_rect.y0, pagina_rect.x1, conservar.y0),
            pymupdf.Rect(pagina_rect.x0, conservar.y1, pagina_rect.x1, pagina_rect.y1),
            pymupdf.Rect(pagina_rect.x0, conservar.y0, conservar.x0, conservar.y1),
            pymupdf.Rect(conservar.x1, conservar.y0, pagina_rect.x1, conservar.y1),
        ):
            if fuera.width > 0 and fuera.height > 0:
                pagina.add_redact_annot(fuera)
        pagina.apply_redactions(
            images=pymupdf.PDF_REDACT_IMAGE_PIXELS,
            graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED,
            text=pymupdf.PDF_REDACT_TEXT_REMOVE,
        )
        pagina.set_cropbox(region)
        svg = str(pagina.get_svg_image(text_as_path=True))
    except Exception as exc:  # noqa: BLE001 - la figura seguirá yendo como PNG
        log.debug("No he podido exportar la figura como SVG: %s", exc, exc_info=True)
        return None
    return svg.encode("utf-8") if "<svg" in svg else None


def _cuerpo_de_letra(ruta: Path, pagina: int, caja: Caja, contrasena: str | None) -> float:
    """El cuerpo de letra que más se repite dentro de una región (12 si no se sabe)."""
    documento = _documento(ruta, contrasena)
    cuenta: dict[float, int] = {}
    try:
        bloques = documento.load_page(pagina - 1).get_text("dict", clip=caja)["blocks"] if documento else []
        for bloque in bloques:
            for linea in bloque.get("lines", []):
                for tramo in linea["spans"]:
                    cuerpo = round(float(tramo["size"]), 1)
                    cuenta[cuerpo] = cuenta.get(cuerpo, 0) + len(tramo["text"].strip())
    except Exception as exc:  # noqa: BLE001 - sin el cuerpo se usa el habitual
        log.debug("No he podido medir la letra de una ecuación: %s", exc, exc_info=True)
    return max(cuenta, key=lambda c: (cuenta[c], c)) if cuenta else 12.0


def ecuacion_de_figura(datos: bytes) -> tuple[float, float] | None:
    """(ancho, cuerpo de letra) si esa imagen es una ecuación recortada del PDF."""
    return _ECUACION_DE_PNG.get(_clave_png(datos))


def imagen_de_pagina(
    ruta: Path,
    pagina: int,
    contrasena: str | None = None,
    usadas: set[tuple[int, bytes]] | None = None,
    excluidas: set[int] | None = None,
    preferida: int | None = None,
    propia: str = "",
    recorte: Sequence[float] = (),
    vectorial: bool = False,
    reparto: int = 1,
) -> bytes | None:
    """
    Mejor figura de una página (PNG o JPEG), o None si no hay ninguna aprovechable.

    `reparto` es cuántas diapositivas se reparten las figuras de la página: con
    más de una se dan por orden de lectura (ver `ordenar_para_repartir`).

    `usadas` lleva las miniaturas de las figuras ya colocadas, para que dos
    diapositivas de la misma página no acaben con el mismo dibujo; la figura
    elegida se añade al conjunto.

    `excluidas` son las que se han descartado a mano en la galería: no se usan
    nunca. `preferida` es la huella de la que se ha elegido a mano para esta
    diapositiva o esta página, y se mira antes que la puntuación automática.

    `propia` es la ruta de una imagen del disco que sustituye a la del PDF: si
    está, no se mira el documento siquiera. `recorte` recorta lo que salga, en
    proporciones de 0 a 1.

    Con `vectorial`, la figura elegida que sea un dibujo vectorial (y no se
    recorte) deja además su SVG a mano para el montaje: ver `svg_de_figura`.
    """
    if propia:
        datos = cargar_figura_propia(propia)
        return recortar_imagen(datos, recorte) if recorte else datos

    candidatas = _candidatas_de_la_pagina(ruta, pagina, contrasena, excluidas, preferida, reparto)
    for figura in candidatas:
        if usadas is not None:
            miniatura = _miniatura(figura.datos)
            if any(_identicas(miniatura, previa) for previa in usadas):
                continue
            usadas.add(miniatura)
        log.debug(
            "Figura %s de la página %d (%d×%d px)%s",
            figura.tipo,
            figura.pagina,
            figura.ancho,
            figura.alto,
            f" · {figura.rotulo}" if figura.rotulo else "",
        )
        return _entregar_figura(ruta, figura, contrasena, recorte, vectorial)
    return None


def _candidatas_de_la_pagina(
    ruta: Path,
    pagina: int,
    contrasena: str | None,
    excluidas: set[int] | None,
    preferida: int | None,
    reparto: int,
) -> list[Figura]:
    """Las figuras de la página en el orden en que se ofrecen: sin lo ya escrito ni lo excluido."""
    candidatas = figuras_de_pagina(ruta, pagina, contrasena)
    if not preferida:
        # La foto de un listado o de una tabla sobra: ya van escritos.
        escritos = [e.caja for e in extractos_de_pagina(ruta, pagina, contrasena)]
        candidatas = [
            f for f in candidatas
            if not (f.caja and any(_solapan(f.caja, caja) > 0.6 for caja in escritos))
        ]
    if excluidas:
        candidatas = [
            f for f in candidatas if not any(_parecidas(f.huella, fuera) for fuera in excluidas)
        ]
    candidatas = ordenar_para_repartir(candidatas, reparto)
    if preferida:
        candidatas = sorted(
            candidatas, key=lambda f: (f.huella != preferida, not _parecidas(f.huella, preferida))
        )
    return candidatas


def _entregar_figura(
    ruta: Path, figura: Figura, contrasena: str | None, recorte: Sequence[float], vectorial: bool
) -> bytes:
    """La imagen de la figura (recortada si se pide), dejando a mano su SVG, rótulo y tamaño de ecuación."""
    if vectorial and not recorte and figura.caja and figura.tipo in ("vectorial", "mixta", "ecuación"):
        svg = svg_de_region(ruta, figura.pagina, figura.caja, contrasena)
        if svg:
            _SVG_DE_PNG[_clave_png(figura.datos)] = svg
    entregada = recortar_imagen(figura.datos, recorte) if recorte else figura.datos
    if figura.rotulo:
        _ROTULO_DE_PNG[_clave_png(entregada)] = figura.rotulo
    if figura.tipo == "ecuación" and not recorte and figura.caja:
        _ECUACION_DE_PNG[_clave_png(entregada)] = (
            figura.caja[2] - figura.caja[0],
            _cuerpo_de_letra(ruta, figura.pagina, figura.caja, contrasena),
        )
    return entregada
