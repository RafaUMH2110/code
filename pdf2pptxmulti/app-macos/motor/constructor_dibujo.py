"""
Módulo `constructor_dibujo` del motor de PDF2PPTXMulti: primitivas de dibujo y elementos comunes
(título, banda, pie, notas, cuerpo) que usan todos los tipos de diapositiva.
"""

from __future__ import annotations

import math
from typing import Any
from collections.abc import Sequence

from .configuracion import (
    log,
)
from .datos import (
    Config,
    Punto,
)
from .respaldo_pptx import (
    _carpetas_con_plantillas_pptx,
)
from .terceros import (
    MSO_ANCHOR,
    MSO_AUTO_SIZE,
    MSO_SHAPE,
    PP_ALIGN,
    PP_PLACEHOLDER,
    Emu,
    Inches,
    OxmlElement,
    Pt,
    qn,
)
from .utiles import (
    rgb,
)

_TIPOS_TITULO = (PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE)
_TIPOS_CUERPO = (PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT)
# Fecha, pie y número no se clonan al crear una diapositiva.
_TIPOS_SIN_CLONAR = (PP_PLACEHOLDER.DATE, PP_PLACEHOLDER.FOOTER, PP_PLACEHOLDER.SLIDE_NUMBER)


class Lienzo:
    """
    Lo que saben hacer todas las diapositivas: cajas, marcadores, texto, título, pie y notas.

    Es la base de `ConstructorPptx`, que rellena estos atributos en su `__init__`.
    """

    cfg: Config
    p: Any  # la `Plantilla`: colores, tipografías y medidas
    presentacion: Any
    hereda_patron: bool
    lang: str
    sin_notas: bool
    ancho: float
    alto: float
    margen: float
    numero: int
    figuras_puestas: int
    figuras_svg: int
    titulo_presentacion: str
    fuera: list[str]
    _disenos: dict[bool, Any]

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
