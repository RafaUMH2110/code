"""
Módulo `constructor` del motor de PDF2PPTXGraph.
"""

from __future__ import annotations

import io
import math
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any
from typing import Sequence

from .terceros import (  # noqa: F401
    Emu,
    Inches,
    MSO_ANCHOR,
    MSO_LINE,
    MSO_SHAPE,
    OxmlElement,
    MSO_AUTO_SIZE,
    PP_ALIGN,
    PP_PLACEHOLDER,
    Part,
    Presentation,
    Pt,
    RT,
    etree,
    qn,
)

from .cobertura import (
    informar_de_lo_que_falta,
)
from .configuracion import (
    MAX_FIGURAS_POR_DIAPOSITIVA,
    AUTORIA,
    FUENTE_CODIGO,
    log,
)
from .datos import (
    Config,
    Diapositiva,
    ErrorDeUso,
    Guion,
    Punto,
)
from .figuras_busqueda import (
    _proporcion,
    pide_figura,
)
from .figuras_imagen import (
    _aplanar,
)
from .figuras_propias import (
    imagen_de_pagina,
    svg_de_figura,
    texto_alternativo,
)
from .idioma import (
    colorear,
    etiqueta_de_idioma,
)
from .respaldo_pptx import (
    _carpetas_con_plantillas_pptx,
    instalar_respaldo_pptx,
)
from .utiles import (
    aclarar,
    luminancia,
    rgb,
    ruta_libre,
)

_TIPOS_TITULO = (PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE)
_TIPOS_CUERPO = (PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT)
# Fecha, pie y número no se clonan al crear una diapositiva.
_TIPOS_SIN_CLONAR = (PP_PLACEHOLDER.DATE, PP_PLACEHOLDER.FOOTER, PP_PLACEHOLDER.SLIDE_NUMBER)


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


class ConstructorPptx:
    """
    Convierte un Guion en un fichero .pptx siguiendo una plantilla.

    Las diapositivas se dibujan sobre el diseño en blanco, con posiciones y
    tamaños calculados aquí: el resultado no depende de la plantilla por defecto
    de PowerPoint. Todo lo que es «aspecto» (colores, tipografías, tamaños, si la
    portada es oscura, si hay etiqueta de sección o banda de remate) sale del
    objeto `Plantilla`, de modo que cambiar de diseño no toca este código.

    Si la plantilla declara un `base_pptx`, se parte de ese fichero: se heredan su
    patrón, su tema y sus fondos, y se borran sus diapositivas.
    """

    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.p = cfg.plantilla
        if cfg.color:  # --color manda sobre la plantilla
            self.p.datos.setdefault("colores", {})["principal"] = cfg.color.lstrip("#").upper()

        base = self.p.base_pptx
        self.presentacion = Presentation(str(base)) if base else Presentation()
        if base:
            self._vaciar()
            log.info("Plantilla «%s» sobre el patrón de %s", self.p.nombre, base.name)
        self.hereda_patron = base is not None
        self._disenos: dict[bool, Any] = {}  # diseño con título (False) o con título y cuerpo (True)
        # Etiqueta de idioma (es-ES, fr-FR…) que se escribe en todos los textos.
        self.lang = etiqueta_de_idioma(cfg.idioma)
        if cfg.idioma and not self.lang:
            log.warning(
                "⚠ No reconozco el idioma «%s»: los textos irán sin etiqueta de idioma y "
                "PowerPoint les aplicará el suyo. Escribe el nombre habitual («Francés») "
                "o un código como fr-FR.",
                cfg.idioma,
            )
        # Se avisa una sola vez aunque fallen las cincuenta diapositivas.
        self.sin_notas = False
        if cfg.notas:
            instalar_respaldo_pptx()

        self.ancho: float = self.p.medida("ancho_pulgadas")
        self.alto: float = self.p.medida("alto_pulgadas")
        self.margen: float = self.p.medida("margen")
        self.presentacion.slide_width = Inches(self.ancho)
        self.presentacion.slide_height = Inches(self.alto)

        self.numero: int = 0  # número visible de diapositiva
        self.figuras_puestas: int = 0  # figuras que han acabado en una diapositiva
        self.figuras_svg: int = 0  # …y de ellas, las que llevan también su SVG
        self.titulo_presentacion: str = ""  # para el pie; se fija en construir()
        self.fuera: list[str] = []  # contenido del PDF que no ha entrado; ídem

    # ── Primitivas de dibujo ────────────────────────────────────────────────

    def _vaciar(self) -> None:
        """Borra las diapositivas del .pptx base, conservando patrón y tema."""
        lista = self.presentacion.slides._sldIdLst  # noqa: SLF001 - python-pptx no lo expone
        espacio = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
        for identificador in list(lista):
            self.presentacion.part.drop_rel(identificador.get(espacio))
            lista.remove(identificador)

    def _diseno(self, cuerpo: bool):
        """
        Diseño de la plantilla con marcador de título y, si `cuerpo`, uno de contenido.

        Se elige por su composición y no por su nombre, que cambia con el idioma de
        PowerPoint. Con `cuerpo` falso se busca el que solo tiene título; si la
        plantilla no tiene ninguno, se devuelve None y la diapositiva irá en blanco.
        """
        if cuerpo not in self._disenos:
            elegido = None
            mejor = 99
            for diseno in self.presentacion.slide_layouts:
                tipos = [
                    f.placeholder_format.type
                    for f in diseno.shapes
                    if f.is_placeholder and f.placeholder_format.type not in _TIPOS_SIN_CLONAR
                ]
                titulos = [t for t in tipos if t in _TIPOS_TITULO]
                resto = [t for t in tipos if t not in _TIPOS_TITULO]
                if len(titulos) != 1:
                    continue
                if cuerpo:
                    ok = len(resto) == 1 and resto[0] in _TIPOS_CUERPO
                else:
                    ok = not resto
                # Entre varios válidos, el de menos adornos (menos formas) y el primero.
                if ok and len(diseno.shapes) < mejor:
                    elegido, mejor = diseno, len(diseno.shapes)
            self._disenos[cuerpo] = elegido
        return self._disenos[cuerpo]

    def _lienzo(self, fondo: str | None = None, *, titulo: bool = False, cuerpo: bool = False):
        """
        Diapositiva nueva. Con `titulo` (y `cuerpo`) usa un diseño con marcadores reales
        de PowerPoint, para que el esquema, la accesibilidad y «Restablecer» funcionen;
        si no, el diseño en blanco (índice 6 de la plantilla).
        """
        diseno = self._diseno(cuerpo) if (titulo or cuerpo) else None
        if diseno is None:
            diseno = self.presentacion.slide_layouts[6]
        slide = self.presentacion.slides.add_slide(diseno)
        color = fondo or self.p.color("fondo")
        # Con un patrón heredado no se pinta el fondo claro: dejamos que se vea.
        if not (self.hereda_patron and color == "FFFFFF"):
            try:
                slide.background.fill.solid()
                slide.background.fill.fore_color.rgb = rgb(color)
            except Exception as exc:  # noqa: BLE001 - algún patrón no lo admite
                log.debug("No he podido fijar el fondo: %s", exc, exc_info=True)
        return slide

    def _rectangulo(self, slide, x: float, y: float, ancho: float, alto: float, color: str) -> None:
        """Rectángulo plano, sin borde ni texto: bandas, tarjetas y filetes."""
        forma = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(ancho), Inches(alto)
        )
        forma.fill.solid()
        forma.fill.fore_color.rgb = rgb(color)
        forma.line.fill.background()
        forma.shadow.inherit = False
        forma.text_frame.text = ""

    @staticmethod
    def _preparar_marco(marco, anclaje=MSO_ANCHOR.TOP):
        marco.word_wrap = True
        marco.vertical_anchor = anclaje
        marco.margin_left = marco.margin_right = 0
        marco.margin_top = marco.margin_bottom = 0
        return marco

    def _caja(self, slide, x: float, y: float, ancho: float, alto: float, *, anclaje=MSO_ANCHOR.TOP):
        """Cuadro de texto preparado para contenido con salto de línea."""
        caja = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(ancho), Inches(alto))
        return self._preparar_marco(caja.text_frame, anclaje)

    def _marcador(self, slide, tipos, x: float, y: float, ancho: float, alto: float, anclaje):
        """El marcador de la diapositiva (si lo hay y está vacío) colocado y listo; si no, None."""
        for forma in slide.placeholders:
            if forma.placeholder_format.type in tipos and not forma.text_frame.text:
                forma.left, forma.top = Inches(x), Inches(y)
                forma.width, forma.height = Inches(ancho), Inches(alto)
                marco = self._preparar_marco(forma.text_frame, anclaje)
                marco.auto_size = MSO_AUTO_SIZE.NONE  # el tamaño lo calculamos nosotros
                return marco
        return None

    def _marco_titulo(self, slide, x: float, y: float, ancho: float, alto: float, *, anclaje=MSO_ANCHOR.TOP):
        """Marco para un título: el marcador de título de la diapositiva o, sin él, un cuadro."""
        marco = self._marcador(slide, _TIPOS_TITULO, x, y, ancho, alto, anclaje)
        return marco or self._caja(slide, x, y, ancho, alto, anclaje=anclaje)

    def _marco_cuerpo(self, slide, x: float, y: float, ancho: float, alto: float, *, anclaje=MSO_ANCHOR.TOP):
        """Marco para el texto principal: el marcador de contenido o, sin él, un cuadro."""
        marco = self._marcador(slide, _TIPOS_CUERPO, x, y, ancho, alto, anclaje)
        return marco or self._caja(slide, x, y, ancho, alto, anclaje=anclaje)

    @staticmethod
    def _limpiar_marcadores(presentacion) -> None:
        """Quita los marcadores que se han quedado vacíos: en PowerPoint saldría «Haga clic para…»."""
        for slide in presentacion.slides:
            for forma in list(slide.placeholders):
                if forma.has_text_frame and not forma.text_frame.text.strip():
                    forma._element.getparent().remove(forma._element)  # noqa: SLF001

    @staticmethod
    def _escribir(
        parrafo,
        texto: str,
        *,
        tamano: int,
        color: str,
        fuente: str,
        negrita: bool = False,
        cursiva: bool = False,
        espacio_antes: int = 0,
        espacio_despues: int = 0,
        alineacion=PP_ALIGN.LEFT,
        interlineado: float = 1.0,
    ) -> None:
        """Rellena un párrafo con un solo formato."""
        parrafo.text = texto
        parrafo.alignment = alineacion
        parrafo.line_spacing = interlineado
        parrafo.space_before = Pt(espacio_antes)
        parrafo.space_after = Pt(espacio_despues)
        fuente_run = parrafo.runs[0].font if parrafo.runs else parrafo.font
        fuente_run.size = Pt(tamano)
        fuente_run.bold = negrita
        fuente_run.italic = cursiva
        fuente_run.name = fuente
        fuente_run.color.rgb = rgb(color)

    @staticmethod
    def _sangrar(parrafo, pulgadas: float, colgante: float = 0.0) -> None:
        """
        Sangra el párrafo de forma explícita, con sangría francesa opcional.

        En un cuadro de texto suelto, `paragraph.level` depende de los estilos de
        lista del patrón y no siempre se ve. Fijar marL/indent en el XML da el
        mismo resultado en PowerPoint, Keynote y LibreOffice.

        `colgante` es la anchura de la viñeta o del número: con ella, las líneas
        siguientes de un punto largo se alinean bajo el texto y no bajo la viñeta.
        """
        pPr = parrafo._p.get_or_add_pPr()
        pPr.set("marL", str(int(Emu(Inches(pulgadas + colgante)))))
        pPr.set("indent", str(-int(Emu(Inches(colgante)))) if colgante else "0")
        # En un marcador de contenido el patrón pone su propia viñeta: aquí va escrita en el texto.
        if pPr.find(qn("a:buNone")) is None:
            pPr.append(OxmlElement("a:buNone"))

    def _alto_texto(self, puntos: Sequence[Punto], ancho: float, tamano: int) -> float:
        """Pulgadas que ocuparán los puntos a ese tamaño (estimación prudente)."""
        alto = 0.0
        for i, punto in enumerate(puntos):
            cuerpo = max(self.p.tam("cuerpo_minimo"), tamano - punto.nivel * 2)
            util = max(1.0, ancho - 0.32 * punto.nivel - 0.26)
            por_linea = max(8, int(util * 72 / (cuerpo * 0.52)))
            lineas = max(1, math.ceil((len(punto.texto) + 2) / por_linea))
            alto += lineas * cuerpo * 1.26 / 72 + (0 if i == 0 else (10 if punto.nivel == 0 else 4) / 72)
        return alto

    def _tamano_cuerpo(self, puntos: Sequence[Punto], ancho: float, alto: float) -> int:
        """
        El mayor tamaño de letra con el que el texto cabe en el hueco.

        Crece por encima del de la plantilla (hasta 6 puntos más) cuando hay poco
        texto, y baja hasta su mínimo cuando hay mucho.
        """
        maximo, minimo = self.p.tam("cuerpo"), self.p.tam("cuerpo_minimo")
        for tamano in range(maximo + 6, minimo, -1):
            if self._alto_texto(puntos, ancho, tamano) <= alto * 0.94:
                return tamano
        return minimo

    # ── Elementos comunes ───────────────────────────────────────────────────

    def _kicker(self, slide, texto: str, y: float) -> float:
        """Etiqueta en mayúsculas sobre el título (el bloque temático)."""
        if not texto:
            return y
        marco = self._caja(slide, self.margen, y, self.ancho - 2 * self.margen, 0.3)
        self._escribir(
            marco.paragraphs[0],
            texto.upper(),
            tamano=self.p.tam("kicker"),
            color=self.p.color("acento"),
            fuente=self.p.fuente("titulos"),
            negrita=True,
        )
        return y + 0.34

    def _titulo(self, slide, texto: str, subtitulo: str = "", kicker: str = "") -> float:
        """Cabecera de la diapositiva. Devuelve la Y donde empieza el cuerpo."""
        y = 0.4 if (kicker and self.p.estilo("kicker")) else 0.5
        if self.p.estilo("kicker"):
            y = self._kicker(slide, kicker, y)

        base = self.p.tam("titulo")
        tamano = base if len(texto) <= 60 else base - 4 if len(texto) <= 85 else base - 8
        marco = self._marco_titulo(slide, self.margen, y, self.ancho - 2 * self.margen, 1.0)
        self._escribir(
            marco.paragraphs[0],
            texto,
            tamano=max(18, tamano),
            color=self.p.color("principal"),
            fuente=self.p.fuente("titulos"),
            negrita=True,
            interlineado=0.95,
        )
        y += 1.02 if tamano >= base - 4 else 1.12

        if self.p.estilo("filete"):
            self._rectangulo(slide, self.margen, y, 1.6, 0.045, self.p.color("acento"))
            y += 0.28
        if subtitulo:
            marco_sub = self._caja(slide, self.margen, y, self.ancho - 2 * self.margen, 0.4)
            self._escribir(
                marco_sub.paragraphs[0],
                subtitulo,
                tamano=self.p.tam("subtitulo"),
                color=self.p.color("texto_suave"),
                fuente=self.p.fuente("cuerpo"),
                cursiva=not self.p.estilo("kicker"),
            )
            y += 0.52
        return y + 0.18

    def _banda(self, slide, texto: str) -> float:
        """
        Banda inferior con la idea de cierre de la diapositiva.

        Devuelve la altura que ocupa, para que el cuerpo se acorte.
        """
        if not texto or not self.p.estilo("banda_remate"):
            return 0.0
        alto = 0.52 if len(texto) <= 95 else 0.74
        y = self.alto - 0.9 - alto  # deja aire sobre el pie
        self._rectangulo(slide, self.margen, y, self.ancho - 2 * self.margen, alto, self.p.color("banda"))
        marco = self._caja(
            slide, self.margen + 0.3, y, self.ancho - 2 * self.margen - 0.6, alto, anclaje=MSO_ANCHOR.MIDDLE
        )
        self._escribir(
            marco.paragraphs[0],
            texto,
            tamano=self.p.tam("banda"),
            color=self.p.color("principal"),
            fuente=self.p.fuente("cuerpo"),
            negrita=True,
            interlineado=1.0,
        )
        return alto + 0.22

    def _pie(self, slide, *, oscuro: bool = False) -> None:
        """Pie con el texto de la plantilla y el número de diapositiva."""
        color = self.p.color("sobre_oscuro") if oscuro else self.p.color("texto_suave")
        y = self.alto - 0.52
        texto = self.p.texto_pie(self.titulo_presentacion)
        if texto:
            marco = self._caja(slide, self.margen, y, self.ancho - 2 * self.margen - 0.8, 0.32)
            self._escribir(
                marco.paragraphs[0],
                texto,
                tamano=self.p.tam("pie"),
                color=color,
                fuente=self.p.fuente("cuerpo"),
            )
        if self.p.estilo("numero_diapositiva"):
            marco_num = self._caja(slide, self.ancho - self.margen - 0.8, y, 0.8, 0.32)
            self._escribir(
                marco_num.paragraphs[0],
                str(self.numero),
                tamano=self.p.tam("pie"),
                color=color,
                fuente=self.p.fuente("cuerpo"),
                alineacion=PP_ALIGN.RIGHT,
            )

    def _notas(self, slide, texto: str) -> None:
        """Pasa las notas del ponente a la vista de notas."""
        if not (texto and self.cfg.notas):
            return
        try:
            slide.notes_slide.notes_text_frame.text = texto
        except Exception as exc:  # noqa: BLE001 - ver el comentario
            # `notes_slide` construye la vista de notas a partir de una
            # plantilla de python-pptx; si falta, antes se perdía la
            # presentación entera con las llamadas a la API ya pagadas. Vale
            # más una presentación sin notas que ninguna presentación.
            if not self.sin_notas:
                self.sin_notas = True
                miradas = ", ".join(str(c) for c in _carpetas_con_plantillas_pptx())
                log.warning(
                    "⚠ No puedo escribir las notas del ponente (%s). La presentación "
                    "se monta sin ellas; el guion de clase sí las lleva.\n"
                    "  He buscado «notesMaster.xml» en: %s",
                    exc,
                    miradas,
                )

    def _cuerpo(
        self, marco, puntos: Sequence[Punto], ancho_caja: float, alto_caja: float, *,
        oscuro: bool = False, tamano: int = 0,
    ) -> None:
        """Escribe los puntos con viñeta, sangría y tamaño adaptado al hueco."""
        tamano = tamano or self._tamano_cuerpo(puntos, ancho_caja, alto_caja)
        # Con sitio de sobra se separan los puntos, para que no se apelotonen arriba.
        libre = alto_caja * 0.85 - self._alto_texto(puntos, ancho_caja, tamano)
        extra = int(min(22.0, max(0.0, libre * 72 / max(1, len(puntos)))))
        vinetas = list(self.p.estilo("vinetas")) or ["▪", "–", "·"]
        principal = self.p.color("texto_sobre_oscuro") if oscuro else self.p.color("texto")
        secundario = self.p.color("sobre_oscuro") if oscuro else self.p.color("texto_suave")
        for i, punto in enumerate(puntos):
            parrafo = marco.paragraphs[0] if i == 0 else marco.add_paragraph()
            self._escribir(
                parrafo,
                f"{vinetas[min(punto.nivel, len(vinetas) - 1)]}  {punto.texto}",
                tamano=max(self.p.tam("cuerpo_minimo"), tamano - punto.nivel * 2),
                color=principal if punto.nivel == 0 else secundario,
                fuente=self.p.fuente("cuerpo"),
                espacio_antes=0 if i == 0 else (10 + extra if punto.nivel == 0 else 4 + extra // 3),
                interlineado=1.05,
            )
            self._sangrar(parrafo, 0.32 * punto.nivel, colgante=0.26)

    # ── Tipos de diapositiva ────────────────────────────────────────────────

    def portada(self, guion: Guion) -> None:
        """Portada: banda o fondo de color, título, subtítulo y autoría."""
        oscura = bool(self.p.estilo("portada_oscura"))
        slide = self._lienzo(self.p.color("principal") if oscura else None, titulo=True)

        if oscura:
            x = self.margen + 0.2
            color_titulo, color_sub = "FFFFFF", self.p.color("sobre_oscuro")
            color_autor, color_dato = "FFFFFF", self.p.color("sobre_oscuro")
            self._rectangulo(slide, 0, self.alto - 0.14, self.ancho, 0.14, self.p.color("acento"))
        else:
            self._rectangulo(slide, 0, 0, 0.42, self.alto, self.p.color("principal"))
            self._rectangulo(slide, 0.42, 0, 0.1, self.alto, self.p.color("acento"))
            x = 1.25
            color_titulo, color_sub = self.p.color("principal"), self.p.color("texto_suave")
            color_autor, color_dato = self.p.color("texto"), self.p.color("texto_suave")

        ancho = self.ancho - x - self.margen
        if self.p.datos.get("asignatura"):
            marco_kicker = self._caja(slide, x, 1.5, ancho, 0.35)
            self._escribir(
                marco_kicker.paragraphs[0],
                str(self.p.datos["asignatura"]).upper(),
                tamano=self.p.tam("kicker") + 2,
                color=self.p.color("sobre_oscuro") if oscura else self.p.color("acento"),
                fuente=self.p.fuente("titulos"),
                negrita=True,
            )

        marco = self._marco_titulo(slide, x, 2.1, ancho, 2.4)
        base = self.p.tam("titulo_portada")
        self._escribir(
            marco.paragraphs[0],
            guion.titulo,
            tamano=base if len(guion.titulo) <= 55 else max(24, base - 8),
            color=color_titulo,
            fuente=self.p.fuente("titulos"),
            negrita=True,
            interlineado=0.95,
        )
        if guion.subtitulo:
            self._escribir(
                marco.add_paragraph(),
                guion.subtitulo,
                tamano=self.p.tam("subtitulo_portada"),
                color=color_sub,
                fuente=self.p.fuente("cuerpo"),
                espacio_antes=16,
                interlineado=1.1,
            )

        marco_autor = self._caja(slide, x, self.alto - 2.0, ancho, 1.3)
        for i, linea in enumerate((AUTORIA["nombre"], AUTORIA["departamento"], AUTORIA["email"])):
            parrafo = marco_autor.paragraphs[0] if i == 0 else marco_autor.add_paragraph()
            self._escribir(
                parrafo,
                linea,
                tamano=12 if i else 13,
                color=color_autor if i == 0 else color_dato,
                fuente=self.p.fuente("cuerpo"),
                negrita=i == 0,
                espacio_antes=0 if i == 0 else 2,
            )

        marco_pie = self._caja(slide, x, self.alto - 0.62, ancho, 0.35)
        origen = f" · a partir de {guion.origen}" if guion.origen else ""
        self._escribir(
            marco_pie.paragraphs[0],
            f"{date.today():%d/%m/%Y} · {AUTORIA['leyenda']}{origen}",
            tamano=self.p.tam("pie"),
            color=color_dato,
            fuente=self.p.fuente("cuerpo"),
        )

    def indice(self, entradas: Sequence[str]) -> None:
        """Índice numerado, en una o dos columnas según cuántas entradas haya."""
        if not entradas:
            return
        self.numero += 1
        slide = self._lienzo(titulo=True)
        y = self._titulo(slide, "Contenido", kicker="índice")
        dos_columnas = len(entradas) > 5
        ancho = (self.ancho - 2 * self.margen - 0.6) / 2 if dos_columnas else self.ancho - 2 * self.margen
        mitad = math.ceil(len(entradas) / 2) if dos_columnas else len(entradas)

        for columna, trozo in enumerate((entradas[:mitad], entradas[mitad:])):
            if not trozo:
                continue
            x = self.margen + columna * (ancho + 0.6)
            marco = self._caja(slide, x, y, ancho, self.alto - y - 0.8)
            for i, entrada in enumerate(trozo):
                parrafo = marco.paragraphs[0] if i == 0 else marco.add_paragraph()
                self._escribir(
                    parrafo,
                    f"{columna * mitad + i + 1}.  {entrada}",
                    tamano=18 if len(entradas) <= 6 else 16,
                    color=self.p.color("texto"),
                    fuente=self.p.fuente("cuerpo"),
                    espacio_antes=0 if i == 0 else 12,
                    interlineado=1.05,
                )
                self._sangrar(parrafo, 0.0, colgante=0.34)
        self._pie(slide)

    def seccion(self, diapositiva: Diapositiva, orden: int) -> None:
        """Separador de bloque: fondo de color, número grande y título."""
        self.numero += 1
        slide = self._lienzo(self.p.color("principal"), titulo=True)
        self._rectangulo(slide, 0, self.alto - 0.12, self.ancho, 0.12, self.p.color("acento"))

        marco_num = self._caja(slide, self.margen + 0.35, 2.35, 2.0, 1.2)
        self._escribir(
            marco_num.paragraphs[0],
            f"{orden:02d}",
            tamano=56,
            color=self.p.color("sobre_oscuro"),
            fuente=self.p.fuente("titulos"),
            negrita=True,
        )
        marco = self._marco_titulo(slide, self.margen + 0.45, 3.55, self.ancho - 2 * self.margen - 0.9, 1.6)
        self._escribir(
            marco.paragraphs[0],
            diapositiva.titulo,
            tamano=34 if len(diapositiva.titulo) <= 55 else 28,
            color="FFFFFF",
            fuente=self.p.fuente("titulos"),
            negrita=True,
            interlineado=1.0,
        )
        if diapositiva.subtitulo:
            self._escribir(
                marco.add_paragraph(),
                diapositiva.subtitulo,
                tamano=15,
                color=self.p.color("texto_sobre_oscuro"),
                fuente=self.p.fuente("cuerpo"),
                espacio_antes=12,
            )
        self._notas(slide, diapositiva.notas)

    def contenido(
        self, diapositiva: Diapositiva, figura: bytes | None = None, mas_figuras: Sequence[bytes] = ()
    ) -> None:
        """Título y, según lo que lleve, puntos, figura, código o tabla."""
        self.numero += 1
        slide = self._lienzo(titulo=True, cuerpo=bool(diapositiva.puntos))
        y = self._titulo(slide, diapositiva.titulo, diapositiva.subtitulo, diapositiva.seccion)
        alto_banda = self._banda(slide, diapositiva.remate)
        alto = self.alto - y - 0.75 - alto_banda
        if diapositiva.codigo:
            self._con_codigo(slide, diapositiva, y, alto)
        elif diapositiva.tabla:
            self._con_tabla(slide, diapositiva, y, alto)
        elif figura:
            self._con_figura(slide, diapositiva, figura, y, alto, mas_figuras)
        elif diapositiva.puntos:
            ancho = self.ancho - 2 * self.margen
            marco = self._marco_cuerpo(slide, self.margen, y, ancho, alto)
            self._cuerpo(marco, diapositiva.puntos, ancho, alto)
        self._pie(slide)
        self._notas(slide, diapositiva.notas)

    def _con_figura(
        self,
        slide,
        diapositiva: Diapositiva,
        figura: bytes,
        y: float,
        alto: float,
        mas_figuras: Sequence[bytes] = (),
    ) -> None:
        """
        Texto y figura(s) repartidos de modo que las figuras salgan lo más grandes posible.

        Se prueban dos disposiciones —texto a la izquierda con varias anchuras, o
        texto arriba y figuras debajo— sin dejar que la letra baje de 16 puntos.
        Con varias figuras, se ponen en fila o en columna, la que dé más tamaño.
        """
        ancho = self.ancho - 2 * self.margen
        puntos = diapositiva.puntos
        figuras = [figura, *mas_figuras]
        proporciones = [_proporcion(f) or 1.0 for f in figuras]
        if not puntos:
            self._insertar_figuras(
                slide, figuras, proporciones, self.margen, y, ancho, alto, diapositiva.pagina, diapositiva.titulo
            )
            return
        legible = min(16, self.p.tam("cuerpo"))

        def area(w: float, h: float) -> float:
            return disposicion_de_figuras(proporciones, w, h)[0]

        opciones: list[tuple[float, float, float]] = []  # (área, ancho texto, alto texto)
        for parte in (0.36, 0.44, 0.52, 0.60):
            ancho_texto = ancho * parte
            if self._alto_texto(puntos, ancho_texto, legible) <= alto:
                opciones.append((area(ancho - ancho_texto - 0.35, alto), ancho_texto, alto))
        alto_texto = self._alto_texto(puntos, ancho, legible) + 0.15
        if alto_texto <= alto * 0.55:
            opciones.append((area(ancho, alto - alto_texto - 0.15), ancho, alto_texto))
        _, ancho_texto, alto_texto = max(opciones, default=(0.0, ancho * 0.6, alto))

        marco = self._marco_cuerpo(slide, self.margen, y, ancho_texto, alto_texto)
        self._cuerpo(marco, puntos, ancho_texto, alto_texto)
        if ancho_texto >= ancho:
            self._insertar_figuras(
                slide, figuras, proporciones, self.margen, y + alto_texto + 0.15, ancho,
                alto - alto_texto - 0.15, diapositiva.pagina, diapositiva.titulo,
            )
        else:
            self._insertar_figuras(
                slide, figuras, proporciones, self.margen + ancho_texto + 0.35, y,
                ancho - ancho_texto - 0.35, alto, diapositiva.pagina, diapositiva.titulo,
            )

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

    def _texto_sobre(self, slide, puntos: Sequence[Punto], y: float, alto: float) -> tuple[float, float]:
        """Puntos breves encima de un bloque. Devuelve dónde empieza este y su alto."""
        if not puntos:
            return y, alto
        ancho = self.ancho - 2 * self.margen
        tamano = min(18, self.p.tam("cuerpo"))
        alto_texto = min(alto * 0.4, self._alto_texto(puntos, ancho, tamano) + 0.05)
        marco = self._marco_cuerpo(slide, self.margen, y, ancho, alto_texto)
        tamano = min(tamano, self._tamano_cuerpo(puntos, ancho, alto_texto / 0.94))
        self._cuerpo(marco, puntos, ancho, alto_texto, tamano=tamano)
        return y + alto_texto + 0.15, alto - alto_texto - 0.15

    def _con_codigo(self, slide, diapositiva: Diapositiva, y: float, alto: float) -> None:
        """Panel con el listado; los puntos, al lado si el código es estrecho."""
        ancho = self.ancho - 2 * self.margen
        lineas = diapositiva.codigo.split("\n")
        largo = max(map(len, lineas))
        x = self.margen
        if len(diapositiva.puntos) >= 2 and largo <= 52 and len(lineas) >= 7:
            ancho_texto = ancho * 0.36
            marco = self._caja(slide, x, y, ancho_texto, alto)
            self._cuerpo(
                marco, diapositiva.puntos, ancho_texto, alto,
                tamano=min(self.p.tam("cuerpo"), self._tamano_cuerpo(diapositiva.puntos, ancho_texto, alto)),
            )
            x, ancho = x + ancho_texto + 0.3, ancho - ancho_texto - 0.3
        else:
            y, alto = self._texto_sobre(slide, diapositiva.puntos, y, alto)

        # Una letra monoespaciada mide unos 0,6 de ancho y 1,2 de alto por punto.
        cabe_ancho = (ancho - 0.4) * 72 / (max(1, largo) * 0.6)
        cabe_alto = (alto - 0.3) * 72 / (len(lineas) * 1.2)
        tamano = int(max(9.0, min(22.0, cabe_ancho, cabe_alto)))
        alto = min(alto, len(lineas) * tamano * 1.2 / 72 + 0.4)

        fondo = self.p.color("tarjeta")
        self._rectangulo(slide, x, y, ancho, alto, fondo)
        self._rectangulo(slide, x, y, 0.06, alto, self.p.color("acento"))
        marco = self._caja(slide, x + 0.22, y + 0.15, ancho - 0.34, alto - 0.3)
        claro = luminancia(fondo) >= 0.5
        colores = {
            "": self.p.color("texto"),
            "clave": "0B5CAD" if claro else "7CC0FF",
            "cadena": "9A3412" if claro else "F4B183",
            "comentario": "2F7D32" if claro else "93C98E",
            "numero": "6D28D9" if claro else "C4A7FF",
        }
        fuente = str(self.p.datos.get("tipografia", {}).get("codigo") or FUENTE_CODIGO)
        for i, linea in enumerate(lineas):
            parrafo = marco.paragraphs[0] if i == 0 else marco.add_paragraph()
            parrafo.line_spacing = 1.0
            for texto, clase in colorear(linea, diapositiva.lenguaje):
                tramo = parrafo.add_run()
                tramo.text = texto
                tramo.font.size = Pt(tamano)
                tramo.font.name = fuente
                tramo.font.color.rgb = rgb(colores[clase])
                tramo.font._rPr.set("noProof", "1")  # sin subrayados del corrector
            if not linea:
                parrafo.font.size = Pt(tamano)

    def _con_tabla(self, slide, diapositiva: Diapositiva, y: float, alto: float) -> None:
        """Tabla de PowerPoint, editable, con la cabecera destacada."""
        y, alto = self._texto_sobre(slide, diapositiva.puntos, y, alto)
        filas = diapositiva.tabla
        columnas = len(filas[0])
        ancho = self.ancho - 2 * self.margen
        pesos = [min(40, max(5, max(len(f[c]) for f in filas))) for c in range(columnas)]
        anchos = [ancho * p / sum(pesos) for p in pesos]

        def altos(tamano: int) -> list[float]:
            return [
                max(
                    math.ceil(max(1, len(c)) / max(3, int((w - 0.16) * 72 / (tamano * 0.52))))
                    for c, w in zip(fila, anchos, strict=True)
                )
                * tamano * 1.2 / 72 + 0.14
                for fila in filas
            ]

        tamano = next((s for s in range(20, 10, -1) if sum(altos(s)) <= alto), 10)
        por_fila = altos(tamano)
        # Una tabla corta gana altura de fila para no quedar como una tira.
        sobra = max(0.0, min(0.22, (alto * 0.8 - sum(por_fila)) / len(filas)))
        por_fila = [h + sobra for h in por_fila]
        forma = slide.shapes.add_table(
            len(filas), columnas, Inches(self.margen), Inches(y), Inches(ancho),
            Inches(min(alto, sum(por_fila))),
        )
        tabla = forma.table
        for c, w in enumerate(anchos):
            tabla.columns[c].width = Inches(w)
        for f, fila in enumerate(filas):
            tabla.rows[f].height = Inches(por_fila[f])
            fondo = (
                self.p.color("principal") if f == 0
                else self.p.color("tarjeta") if f % 2 == 0 else self.p.color("fondo")
            )
            tinta = (
                ("FFFFFF" if luminancia(fondo) < 0.55 else "1A1A1A") if f == 0 else self.p.color("texto")
            )
            for c, texto in enumerate(fila):
                celda = tabla.cell(f, c)
                celda.fill.solid()
                celda.fill.fore_color.rgb = rgb(fondo)
                celda.vertical_anchor = MSO_ANCHOR.MIDDLE
                celda.margin_left = celda.margin_right = Inches(0.08)
                celda.margin_top = celda.margin_bottom = Inches(0.04)
                celda.text_frame.word_wrap = True
                self._escribir(
                    celda.text_frame.paragraphs[0], texto, tamano=tamano, color=tinta,
                    fuente=self.p.fuente("cuerpo"), negrita=f == 0,
                )

    def dos_columnas(self, diapositiva: Diapositiva) -> None:
        """Comparación en dos columnas (encabezados en «subtitulo», separados por |)."""
        self.numero += 1
        slide = self._lienzo(titulo=True)
        y = self._titulo(slide, diapositiva.titulo, kicker=diapositiva.seccion)
        alto_banda = self._banda(slide, diapositiva.remate)
        alto_cuerpo = self.alto - y - 0.75 - alto_banda
        ancho = (self.ancho - 2 * self.margen - 0.5) / 2
        encabezados = [h.strip() for h in diapositiva.subtitulo.split("|")] if diapositiva.subtitulo else []
        solido = self.p.estilo("encabezado_columna") == "solido"

        izquierda = [p for p in diapositiva.puntos if p.columna == 0]
        derecha = [p for p in diapositiva.puntos if p.columna == 1]
        if not derecha:
            # El modelo no ha repartido los puntos: los dividimos por la mitad.
            mitad = math.ceil(len(izquierda) / 2)
            izquierda, derecha = izquierda[:mitad], izquierda[mitad:]

        for columna, puntos in enumerate((izquierda, derecha)):
            if not puntos:
                continue
            x = self.margen + columna * (ancho + 0.5)
            if self.p.estilo("tarjetas_columnas"):
                self._rectangulo(slide, x, y, ancho, alto_cuerpo, self.p.color("tarjeta"))
            relleno = 0.22 if self.p.estilo("tarjetas_columnas") else 0.0
            desplazamiento = relleno
            if columna < len(encabezados) and encabezados[columna]:
                self._rectangulo(
                    slide,
                    x + relleno,
                    y + relleno,
                    ancho - 2 * relleno,
                    0.46,
                    self.p.color("acento") if solido else aclarar(self.p.color("principal"), 0.88),
                )
                marco_h = self._caja(
                    slide, x + relleno + 0.16, y + relleno + 0.06, ancho - 2 * relleno - 0.32, 0.34,
                    anclaje=MSO_ANCHOR.MIDDLE,
                )
                self._escribir(
                    marco_h.paragraphs[0],
                    encabezados[columna],
                    tamano=14,
                    color="FFFFFF" if solido else self.p.color("principal"),
                    fuente=self.p.fuente("titulos"),
                    negrita=True,
                    alineacion=PP_ALIGN.CENTER if solido else PP_ALIGN.LEFT,
                )
                desplazamiento = relleno + 0.66
            marco = self._caja(
                slide,
                x + relleno,
                y + desplazamiento,
                ancho - 2 * relleno,
                alto_cuerpo - desplazamiento - relleno,
            )
            self._cuerpo(marco, puntos, ancho - 2 * relleno, alto_cuerpo - desplazamiento - relleno)
        self._pie(slide)
        self._notas(slide, diapositiva.notas)

    def cita(self, diapositiva: Diapositiva) -> None:
        """Idea o definición destacada, centrada sobre un panel de color."""
        self.numero += 1
        slide = self._lienzo(self.p.color("tarjeta"))
        self._rectangulo(slide, self.margen, 2.1, 0.075, 3.0, self.p.color("acento"))

        texto = diapositiva.puntos[0].texto if diapositiva.puntos else diapositiva.titulo
        x = self.margen + 0.5
        marco = self._caja(slide, x, 2.1, self.ancho - x - self.margen, 3.0, anclaje=MSO_ANCHOR.MIDDLE)
        if diapositiva.titulo and diapositiva.puntos:
            self._escribir(
                marco.paragraphs[0],
                diapositiva.titulo.upper(),
                tamano=self.p.tam("kicker") + 2,
                color=self.p.color("acento"),
                fuente=self.p.fuente("titulos"),
                negrita=True,
                espacio_despues=10,
            )
            parrafo = marco.add_paragraph()
        else:
            parrafo = marco.paragraphs[0]
        base = self.p.tam("cita")
        self._escribir(
            parrafo,
            texto,
            tamano=base if len(texto) <= 120 else max(18, base - 6),
            color=self.p.color("principal"),
            fuente=self.p.fuente("titulos"),
            cursiva=True,
            interlineado=1.15,
        )
        if diapositiva.subtitulo:
            self._escribir(
                marco.add_paragraph(),
                f"— {diapositiva.subtitulo}",
                tamano=13,
                color=self.p.color("texto_suave"),
                fuente=self.p.fuente("cuerpo"),
                espacio_antes=14,
            )
        self._pie(slide)
        self._notas(slide, diapositiva.notas)

    def cierre(self, titulo: str, puntos: Sequence[str]) -> None:
        """Diapositiva final con las ideas para recordar y la leyenda de autoría."""
        if not puntos:
            return
        self.numero += 1
        oscuro = bool(self.p.estilo("cierre_oscuro"))
        slide = self._lienzo(self.p.color("principal") if oscuro else None, titulo=True)

        if oscuro:
            self._rectangulo(slide, 0, self.alto - 0.14, self.ancho, 0.14, self.p.color("acento"))
            y = 1.1
            marco_t = self._marco_titulo(slide, self.margen, y, self.ancho - 2 * self.margen, 1.0)
            self._escribir(
                marco_t.paragraphs[0],
                titulo,
                tamano=self.p.tam("titulo"),
                color="FFFFFF",
                fuente=self.p.fuente("titulos"),
                negrita=True,
            )
            y += 1.15
        else:
            y = self._titulo(slide, titulo)

        marco = self._caja(slide, self.margen, y, self.ancho - 2 * self.margen, self.alto - y - 1.3)
        self._cuerpo(
            marco, [Punto(texto=p) for p in puntos], self.ancho - 2 * self.margen,
            self.alto - y - 1.3, oscuro=oscuro,
        )

        marco_pie = self._caja(slide, self.margen, self.alto - 1.15, self.ancho - 2 * self.margen, 0.5)
        self._escribir(
            marco_pie.paragraphs[0],
            f"{AUTORIA['nombre']} · {AUTORIA['email']}",
            tamano=12,
            color="FFFFFF" if oscuro else self.p.color("texto"),
            fuente=self.p.fuente("cuerpo"),
            negrita=True,
        )
        self._escribir(
            marco_pie.add_paragraph(),
            AUTORIA["leyenda"],
            tamano=10,
            color=self.p.color("sobre_oscuro") if oscuro else self.p.color("texto_suave"),
            fuente=self.p.fuente("cuerpo"),
            cursiva=True,
            espacio_antes=3,
        )
        self._pie(slide, oscuro=oscuro)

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

    # ── Montaje y guardado ──────────────────────────────────────────────────

    def construir(self, guion: Guion) -> None:
        """Monta la presentación completa a partir del guion."""
        self.titulo_presentacion = guion.titulo
        self.portada(guion)
        if self.cfg.indice:
            self.indice(guion.indice)

        orden_seccion = 0
        # Miniaturas de las figuras ya colocadas: si dos diapositivas salen de la
        # misma página, la segunda recibe la siguiente figura, no la misma.
        usadas: set[tuple[int, bytes]] = set()
        repartos = Counter(d.pagina for d in guion.diapositivas if pide_figura(d))
        asignadas: dict[int, set[int]] = {}
        for d in guion.diapositivas:
            for huella in (d.figura, *d.figuras_extra):
                if huella:
                    asignadas.setdefault(d.pagina, set()).add(huella)
        for diapositiva in guion.diapositivas:
            figura = None
            mas_figuras: list[bytes] = []
            if (
                self.cfg.figuras
                and self.cfg.pdf
                and diapositiva.pagina
                and not diapositiva.sin_figura
                and diapositiva.tipo == "contenido"
                and not (diapositiva.codigo or diapositiva.tabla)
            ):
                figura = imagen_de_pagina(
                    self.cfg.pdf,
                    diapositiva.pagina,
                    self.cfg.contrasena,
                    usadas,
                    # La que otra diapositiva tiene asignada no se reparte.
                    self.cfg.figuras_excluidas
                    | (set() if diapositiva.figura else asignadas.get(diapositiva.pagina, set())),
                    diapositiva.figura or self.cfg.figuras_elegidas.get(diapositiva.pagina),
                    diapositiva.figura_propia
                    or self.cfg.figuras_propias.get(diapositiva.pagina, ""),
                    diapositiva.recorte,
                    vectorial=self.cfg.figuras_vectoriales and not self.cfg.figuras_hueco,
                    reparto=repartos[diapositiva.pagina],
                )
                mas_figuras = [
                    extra
                    for huella in diapositiva.figuras_extra[:MAX_FIGURAS_POR_DIAPOSITIVA - 1]
                    if figura
                    and (
                        extra := imagen_de_pagina(
                            self.cfg.pdf,
                            diapositiva.pagina,
                            self.cfg.contrasena,
                            usadas,
                            self.cfg.figuras_excluidas,
                            huella,
                            vectorial=False,
                            reparto=1,
                        )
                    )
                ]
            if diapositiva.tipo == "seccion":
                orden_seccion += 1
                self.seccion(diapositiva, orden_seccion)
            elif diapositiva.tipo == "dos_columnas":
                self.dos_columnas(diapositiva)
            elif diapositiva.tipo == "cita":
                self.cita(diapositiva)
            else:
                self.contenido(diapositiva, figura, mas_figuras)

        if self.cfg.cierre:
            self.cierre(guion.cierre_titulo, guion.cierre_puntos)

        self._limpiar_marcadores(self.presentacion)
        self.fuera = informar_de_lo_que_falta(guion.diapositivas, self.cfg, usadas)

        if self.cfg.figuras:
            que = "hueco(s) de figura" if self.cfg.figuras_hueco else "figura(s) del PDF"
            if self.figuras_puestas:
                vectoriales = f" ({self.figuras_svg} también como SVG)" if self.figuras_svg else ""
                log.info("   %d %s en las diapositivas%s", self.figuras_puestas, que, vectoriales)
            elif usadas:
                log.info(
                    "   Se han encontrado %d figura(s), pero ninguna diapositiva de contenido "
                    "venía de esas páginas",
                    len(usadas),
                )
            else:
                log.info("   Sin figuras aprovechables en las páginas de origen")

    def _aplicar_idioma(self) -> int:
        """
        Escribe el idioma elegido en todos los textos de la presentación.

        Pone `lang` en cada tramo de las diapositivas y de sus notas, en el idioma
        del documento (`dc:language`) y en las etiquetas heredadas del patrón de
        notas. Sin esto PowerPoint toma el de la instalación, casi siempre inglés,
        y subraya en rojo un texto bien escrito. Devuelve cuántos tramos ha
        etiquetado.
        """
        if not self.lang:
            return 0
        pres = self.presentacion

        def etiquetar(raiz: Any) -> int:
            hechos = 0
            for tramo in raiz.iter(qn("a:r"), qn("a:br"), qn("a:fld")):
                rpr = tramo.find(qn("a:rPr"))
                if rpr is None:  # el rPr va siempre el primero
                    rpr = OxmlElement("a:rPr")
                    tramo.insert(0, rpr)
                rpr.set("lang", self.lang)
                hechos += 1
            for fin in raiz.iter(qn("a:endParaRPr")):
                fin.set("lang", self.lang)
            return hechos

        total = 0
        for diapositiva in pres.slides:
            total += etiquetar(diapositiva._element)
            if diapositiva.has_notes_slide:
                total += etiquetar(diapositiva.notes_slide._element)

        # El patrón de notas viene con «en-US» en sus párrafos vacíos y en la
        # fecha: se cambia solo si ya existe (acceder a él lo crearía).
        if any(r.reltype == RT.NOTES_MASTER for r in pres.part.rels.values()):
            for el in pres.notes_master._element.iter(
                qn("a:rPr"), qn("a:endParaRPr"), qn("a:defRPr")
            ):
                if el.get("lang"):
                    el.set("lang", self.lang)

        pres.core_properties.language = self.lang
        return total

    def guardar(self, ruta: Path) -> Path:
        """Guarda el .pptx, sin sobrescribir uno existente."""
        destino = ruta_libre(ruta)
        try:
            self._aplicar_idioma()
        except Exception as exc:  # noqa: BLE001 - mejor sin etiquetas que sin fichero
            log.warning("⚠ No he podido marcar el idioma de los textos (%s).", exc)
        try:
            destino.parent.mkdir(parents=True, exist_ok=True)
            self.presentacion.save(str(destino))
        except PermissionError as exc:
            raise ErrorDeUso(
                f"No puedo escribir «{destino.name}»: ciérralo si lo tienes abierto en PowerPoint."
            ) from exc
        except OSError as exc:
            raise ErrorDeUso(f"No puedo escribir «{destino}»: {exc}") from exc
        return destino
