"""
Módulo `constructor_figuras` del motor de PDF2PPTXMulti: reparto y colocación de figuras
en una diapositiva (imagen, SVG o hueco).
"""

from __future__ import annotations

import io
from typing import Any, NamedTuple
from collections.abc import Sequence

from . import cliente as _cliente
from .configuracion import (
    log,
)
from .constructor_dibujo import Lienzo
from .datos import (
    Diapositiva,
    Cancelado,
    ErrorDeUso,
)
from .ecuaciones import (
    _herramientas_de_ecuaciones,
    formula_ya_escrita,
    cuerpo_que_cabe,
    latex_a_omml,
    poner_ecuacion,
    transcribir_ecuaciones,
)
from .figuras_busqueda import (
    _proporcion,
)
from .figuras_imagen import (
    _aplanar,
)
from .figuras_propias import (
    ecuacion_de_figura,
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


def _textos_de(d: Diapositiva) -> list[str]:
    """Lo que se lee en una diapositiva y puede llevar fórmulas."""
    return [d.titulo, d.subtitulo, d.remate, *(p.texto for p in d.puntos)]


class _EcuacionPendiente(NamedTuple):
    """Una fórmula ya puesta como imagen que hay que intentar escribir como ecuación."""

    slide: Any
    imagen: Any
    datos: bytes
    cuerpo: float  # puntos que tendría su letra al tamaño al que se ha puesto
    alternativo: str


class FigurasMixin(Lienzo):
    """Colocar una o varias figuras en un rectángulo de la diapositiva."""

    ecuaciones: int
    ecuaciones_pendientes: list[_EcuacionPendiente]
    margen: float
    formulas_leidas: dict[bytes, str | None]  # LaTeX de cada imagen ya transcrita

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
        formula = ecuacion_de_figura(datos) if self.cfg.ecuaciones_editables else None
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
        if formula:
            ancho_pdf, cuerpo_pdf = formula
            cuerpo = cuerpo_pdf * ancho_final * 72 / max(1.0, ancho_pdf)
            self.ecuaciones_pendientes.append(
                _EcuacionPendiente(slide, imagen, datos, max(10.0, min(40.0, cuerpo)), alternativo)
            )

    @staticmethod
    def _formulas_candidatas(
        planes: list[tuple[Diapositiva, bytes | None, list[bytes]]], escrito: dict[int, list[str]]
    ) -> list[bytes]:
        """Las figuras que son una fórmula, en diapositivas cuya página ya escribe alguna en el texto."""
        candidatas: list[bytes] = []
        for d, figura, extras in planes:
            if any("$" in t for t in escrito[d.pagina]):
                candidatas += [f for f in (figura, *extras) if f and ecuacion_de_figura(f)]
        return candidatas

    @staticmethod
    def _se_queda_vacia(d: Diapositiva) -> bool:
        """¿Era una diapositiva solo para su fórmula? Sin ella no queda nada."""
        return d.tipo == "contenido" and not (d.subtitulo or d.remate or d.puntos or d.codigo or d.tabla)

    def _quitar_las_ya_escritas(
        self, planes: list[tuple[Diapositiva, bytes | None, list[bytes]]], escrito: dict[int, list[str]]
    ) -> tuple[int, list[int]]:
        """Quita de cada plan las fórmulas ya escritas; devuelve cuántas y qué diapositivas se quedan vacías."""
        quitadas = 0
        vacias: list[int] = []
        for i, (d, figura, extras) in enumerate(planes):
            quedan = []
            for datos in (f for f in (figura, *extras) if f):
                latex = self.formulas_leidas.get(_aplanar(datos)) if ecuacion_de_figura(datos) else None
                if latex and formula_ya_escrita(latex, escrito[d.pagina]):
                    quitadas += 1
                else:
                    quedan.append(datos)
            planes[i] = (d, quedan[0] if quedan else None, quedan[1:])
            if figura and not quedan and self._se_queda_vacia(d):
                vacias.append(i)
        return quitadas, vacias

    def _sin_formulas_repetidas(self, planes: list[tuple[Diapositiva, bytes | None, list[bytes]]]) -> None:
        """
        Quita las figuras que son una fórmula ya escrita en el texto de las diapositivas
        de su misma página.

        Se mira antes de dibujar, para que el texto ocupe el sitio que dejan.
        """
        if not self.cfg.ecuaciones_editables or self.cfg.figuras_hueco:
            return
        escrito: dict[int, list[str]] = {}  # textos de las diapositivas de cada página del PDF
        for d, _, _ in planes:
            escrito.setdefault(d.pagina, []).extend(_textos_de(d))
        candidatas = self._formulas_candidatas(planes, escrito)
        if not candidatas or _herramientas_de_ecuaciones() is None:
            return
        self._leer_formulas([_aplanar(f) for f in candidatas])
        quitadas, vacias = self._quitar_las_ya_escritas(planes, escrito)
        for i in reversed(vacias):
            del planes[i]
        if quitadas:
            log.info("∑ %d fórmula(s) del PDF ya escritas en el texto: no se repiten como figura", quitadas)

    def _leer_formulas(self, imagenes: Sequence[bytes]) -> None:
        """Pide al modelo el LaTeX de las imágenes que aún no se hayan leído."""
        nuevas = list(dict.fromkeys(i for i in imagenes if i not in self.formulas_leidas))
        if not nuevas:
            return
        log.info("→ leyendo %d ecuación(es) con el modelo", len(nuevas))
        try:
            cliente = _cliente.crear_cliente(self.cfg.clave, self.cfg.modelo)
            textos = transcribir_ecuaciones(cliente, self.cfg, nuevas)
        except Cancelado:
            raise
        except ErrorDeUso as exc:
            log.warning("⚠ No he podido leer las ecuaciones (%s): se quedan como imagen.", exc)
            textos = [None] * len(nuevas)
        self.formulas_leidas.update(zip(nuevas, textos, strict=True))

    def _convertir_ecuaciones(self) -> None:
        """
        Cambia por ecuaciones de PowerPoint las fórmulas puestas como imagen.

        Se hace al final, para leerlas todas en las menos llamadas posibles. La
        que no se pueda leer o convertir se queda como estaba, y un fallo aquí
        nunca deja sin presentación.
        """
        pendientes, self.ecuaciones_pendientes = self.ecuaciones_pendientes, []
        herramientas = _herramientas_de_ecuaciones() if pendientes else None
        if herramientas is None:
            return
        imagenes = [_aplanar(p.datos) for p in pendientes]
        self._leer_formulas(imagenes)
        for pendiente, leida in zip(pendientes, imagenes, strict=True):
            latex = self.formulas_leidas.get(leida)
            imagen = pendiente.imagen
            # Algo de holgura a los lados (Cambria Math es más ancha que otras letras),
            # sin pasar de los márgenes de la diapositiva.
            margen = int(Inches(self.margen))
            holgura = max(0, min(
                int(imagen.width * 0.08),
                imagen.left - margen,
                int(self.presentacion.slide_width) - margen - imagen.left - imagen.width,
            ))
            ancho = imagen.width + 2 * holgura
            ecuacion = (
                latex_a_omml(
                    latex, cuerpo_que_cabe(latex, pendiente.cuerpo, ancho / 12700),
                    herramientas, self.p.color("texto"),
                )
                if latex else None
            )
            if ecuacion is None:
                continue
            forma = pendiente.slide.shapes.add_textbox(imagen.left - holgura, imagen.top, ancho, imagen.height)
            forma._element.nvSpPr.cNvPr.set("descr", pendiente.alternativo)
            poner_ecuacion(forma, ecuacion, True, imagen)
            self.ecuaciones += 1
        log.info(
            "∑ Ecuaciones: %d editables, %d como imagen",
            self.ecuaciones, len(pendientes) - self.ecuaciones,
        )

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
