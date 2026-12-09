"""
Módulo `constructor_figuras` del motor de PDF2PPTXGraph: reparto y colocación de figuras
en una diapositiva (imagen, SVG o hueco).
"""

from __future__ import annotations

import io
from typing import Sequence

from .configuracion import (
    log,
)
from .constructor_dibujo import Lienzo
from .figuras_busqueda import (
    _proporcion,
)
from .figuras_imagen import (
    _aplanar,
)
from .figuras_propias import (
    svg_de_figura,
    texto_alternativo,
)
from .terceros import (
    MSO_ANCHOR,
    MSO_LINE,
    MSO_SHAPE,
    PP_ALIGN,
    RT,
    Inches,
    OxmlElement,
    Part,
    Pt,
    etree,
    qn,
)
from .utiles import (
    luminancia,
    rgb,
)


def disposicion_de_figuras(
    proporciones: Sequence[float], ancho: float, alto: float, hueco: float = 0.2
) -> tuple[float, list[tuple[float, float, float, float]]]:
    """
    Cómo repartir varias figuras en un rectángulo de `ancho` × `alto` (pulgadas).

    `proporciones` es el alto/ancho de cada figura. Se prueban una fila y una
    columna, con `hueco` entre ellas, y se queda la que deja las figuras más
    grandes. Devuelve el área que ocupan y, para cada figura en el mismo orden,
    su celda (izquierda, arriba, ancho, alto) relativa a la esquina del rectángulo,
    centrada. Con una sola figura es el ajuste de siempre: lo más grande que quepa.
    """
    n = len(proporciones)
    if n == 0 or ancho <= 0 or alto <= 0:
        return 0.0, [(0.0, 0.0, max(ancho, 0.01), max(alto, 0.01))] * n
    huecos = hueco * (n - 1)

    # Fila: todas con la misma altura.
    altura = min(alto, (ancho - huecos) / sum(1 / p for p in proporciones))
    anchos = [altura / p for p in proporciones]
    x = (ancho - sum(anchos) - huecos) / 2
    fila: list[tuple[float, float, float, float]] = []
    for w in anchos:
        fila.append((x, (alto - altura) / 2, w, altura))
        x += w + hueco
    area_fila = sum(w * altura for w in anchos) if altura > 0 else 0.0

    # Columna: todas con el mismo ancho.
    anchura = min(ancho, (alto - huecos) / sum(proporciones))
    altos = [anchura * p for p in proporciones]
    y = (alto - sum(altos) - huecos) / 2
    columna: list[tuple[float, float, float, float]] = []
    for h in altos:
        columna.append(((ancho - anchura) / 2, y, anchura, h))
        y += h + hueco
    area_columna = sum(anchura * h for h in altos) if anchura > 0 else 0.0

    if area_fila >= area_columna:
        return area_fila, fila
    return area_columna, columna


class FigurasMixin(Lienzo):
    """Colocar una o varias figuras en un rectángulo de la diapositiva."""

    def _insertar_figuras(
        self,
        slide,
        figuras: Sequence[bytes],
        proporciones: Sequence[float],
        x: float,
        y: float,
        ancho: float,
        alto: float,
        pagina: int,
        titulo: str,
    ) -> None:
        """Una o varias figuras repartidas en el rectángulo dado (ver `disposicion_de_figuras`)."""
        _, celdas = disposicion_de_figuras(proporciones, ancho, alto)
        for numero, (datos, (dx, dy, w, h)) in enumerate(zip(figuras, celdas, strict=True), 1):
            nombre = f"{titulo} ({numero}/{len(figuras)})" if len(figuras) > 1 else titulo
            self._insertar_figura(slide, datos, x + dx, y + dy, w, h, pagina, nombre)

    def _insertar_figura(
        self,
        slide,
        datos: bytes,
        x: float,
        y: float,
        ancho: float,
        alto: float,
        pagina: int = 0,
        titulo: str = "",
    ) -> None:
        """
        Coloca una imagen dentro del hueco dado, conservando su proporción.

        Lleva texto alternativo: el rótulo que tenía en el PDF o, si no, el `titulo`
        de la diapositiva.
        """
        alternativo = texto_alternativo(datos, titulo)
        proporcion = _proporcion(datos)
        ancho_final = min(ancho, alto / proporcion) if proporcion else ancho
        alto_final = ancho_final * proporcion
        izquierda = x + (ancho - ancho_final) / 2
        arriba = y + (alto - alto_final) / 2

        self.figuras_puestas += 1
        if self.cfg.figuras_hueco:
            self._hueco_de_figura(slide, izquierda, arriba, ancho_final, alto_final, pagina)
            return
        svg = svg_de_figura(datos) if self.cfg.figuras_vectoriales else None
        # Un esquema de trazo negro y fondo transparente no se vería en un fondo oscuro.
        if luminancia(self.p.color("fondo")) < 0.5:
            datos = _aplanar(datos)
        try:
            imagen = slide.shapes.add_picture(
                io.BytesIO(datos),
                Inches(izquierda),
                Inches(arriba),
                width=Inches(ancho_final),
            )
        except Exception as exc:  # noqa: BLE001 - imagen que python-pptx no acepta
            log.debug("No he podido insertar una figura: %s", exc, exc_info=True)
            return
        imagen._element.nvPicPr.cNvPr.set("descr", alternativo)
        if svg:
            self._adjuntar_svg(slide, imagen, svg)

    def _adjuntar_svg(self, slide, imagen, svg: bytes) -> None:
        """
        Añade a una imagen su versión vectorial (SVG), conservando el PNG.

        PowerPoint 2019/365 guarda así los SVG: la imagen es un PNG normal (la
        alternativa que ven las versiones antiguas, Keynote o LibreOffice) y
        dentro de `a:blip` una extensión `asvg:svgBlip` apunta al fichero SVG.
        Con «Convertir en forma» el dibujo se puede editar trazo a trazo.
        Si algo falla, la figura se queda como PNG, que es lo que había.
        """
        try:
            paquete = slide.part.package
            nombre = paquete.next_partname("/ppt/media/svg%d.svg")
            parte = Part(nombre, "image/svg+xml", paquete, svg)
            relacion = slide.part.relate_to(parte, RT.IMAGE)
            blip = imagen._element.blipFill.find(qn("a:blip"))
            lista = OxmlElement("a:extLst")
            extension = OxmlElement("a:ext")
            extension.set("uri", "{96DAC541-7B7A-43D3-8B79-37D633B846F1}")
            svg_blip = etree.SubElement(
                extension,
                "{http://schemas.microsoft.com/office/drawing/2016/SVG/main}svgBlip",
                nsmap={"asvg": "http://schemas.microsoft.com/office/drawing/2016/SVG/main"},
            )
            svg_blip.set(qn("r:embed"), relacion)
            lista.append(extension)
            blip.append(lista)
            self.figuras_svg += 1
        except Exception as exc:  # noqa: BLE001 - la figura se queda como PNG
            log.debug("No he podido adjuntar el SVG de una figura: %s", exc, exc_info=True)

    def _hueco_de_figura(
        self, slide, x: float, y: float, ancho: float, alto: float, pagina: int
    ) -> None:
        """
        Marco vacío con la forma y el sitio que tendría la figura.

        Para quien prefiere pegar la imagen a mano —porque la quiere en mejor
        calidad, porque la va a rehacer o porque no quiere copiar la del PDF—,
        pero sin perder la maqueta: el hueco ya tiene la proporción correcta y
        dice de qué página sale.
        """
        forma = slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(ancho), Inches(alto)
        )
        forma.fill.solid()
        forma.fill.fore_color.rgb = rgb(self.p.color("tarjeta"))
        forma.line.color.rgb = rgb(self.p.color("acento"))
        forma.line.width = Pt(1.25)
        forma.line.dash_style = MSO_LINE.DASH
        forma.shadow.inherit = False

        marco = forma.text_frame
        marco.word_wrap = True
        marco.vertical_anchor = MSO_ANCHOR.MIDDLE
        self._escribir(
            marco.paragraphs[0],
            f"Figura · página {pagina}" if pagina else "Figura",
            tamano=max(10, self.p.tam("pie") + 2),
            color=self.p.color("texto_suave"),
            fuente=self.p.fuente("cuerpo"),
            alineacion=PP_ALIGN.CENTER,
        )
