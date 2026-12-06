"""
Vista previa de una plantilla: una diapositiva en miniatura.

Elegir plantilla por su nombre es adivinar. Esto pinta, con los colores, la
tipografía y los detalles de maqueta que declara el JSON, cómo va a quedar una
diapositiva de contenido, para verlo antes de gastar tokens.

No se usa python-pptx ni se genera nada: es un dibujo con `QPainter` que imita
lo que hace `ConstructorPptx`. Si cambia el constructor, esto solo deja de
parecerse un poco; nunca rompe una conversión.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

import estilo
from motor import Diapositiva, Plantilla

PROPORCION = 9 / 16  # las diapositivas que genera el motor son 16:9

# Las plantillas declaran la tipografía que debe llevar el .pptx, no la que
# haya en este Mac: «Calibri» es lo correcto para PowerPoint aunque macOS no la
# traiga (viene con Office). Para *dibujar la miniatura* hay que usar algo que
# exista, o Qt avisa por consola y recorre todos los alias en cada arranque.
EQUIVALENTES: dict[str, tuple[str, ...]] = {
    "Calibri": ("Carlito", "Lato", "Helvetica Neue", "Helvetica"),
    "Cambria": ("Caladea", "Georgia", "Times New Roman", "Times"),
    "Arial": ("Helvetica Neue", "Helvetica", "Liberation Sans"),
    "Times New Roman": ("Times", "Liberation Serif"),
    "Segoe UI": ("Helvetica Neue", "Helvetica"),
    "Corbel": ("Lato", "Helvetica Neue", "Helvetica"),
    "Garamond": ("Georgia", "Times New Roman", "Times"),
    "Candara": ("Lato", "Helvetica Neue", "Helvetica"),
    "Constantia": ("Georgia", "Times New Roman", "Times"),
}

_resueltas: dict[str, str] = {}


def familia_para_dibujar(pedida: str) -> str:
    """
    Familia instalada con la que dibujar, equivalente a la que pide la plantilla.

    El resultado se guarda en caché: consultar el catálogo de fuentes en cada
    repintado sería caro.
    """
    if pedida not in _resueltas:
        instaladas = set(QFontDatabase.families())
        elegida = pedida
        if pedida not in instaladas:
            elegida = next(
                (alt for alt in EQUIVALENTES.get(pedida, ()) if alt in instaladas),
                QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont).family(),
            )
        _resueltas[pedida] = elegida
    return _resueltas[pedida]


class VistaPlantilla(QWidget):
    """Miniatura de una diapositiva de contenido con la plantilla elegida."""

    def __init__(self, alto: int = 168) -> None:
        super().__init__()
        self.plantilla: Plantilla | None = None
        self.diapositiva: Diapositiva | None = None  # None → texto de muestra
        self.numero = 7
        self.aviso_fuente = ""  # qué sustitución se ha hecho, si alguna
        self.setFixedHeight(alto)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setToolTip("Así queda una diapositiva de contenido con esta plantilla")

    def mostrar(
        self, plantilla: Plantilla | None, diapositiva: Diapositiva | None = None, numero: int = 7
    ) -> None:
        """Con `diapositiva` pinta su contenido real; sin ella, un texto de muestra."""
        self.plantilla = plantilla
        self.diapositiva = diapositiva
        self.numero = numero
        self.aviso_fuente = ""
        if plantilla is not None:
            pedidas = {plantilla.fuente("titulos"), plantilla.fuente("cuerpo")}
            faltan = {f: familia_para_dibujar(f) for f in pedidas if familia_para_dibujar(f) != f}
            if faltan:
                nombres = ", ".join(sorted(faltan))
                self.aviso_fuente = (
                    f"{nombres} no está instalada en este equipo: la miniatura usa "
                    f"{', '.join(sorted(set(faltan.values())))}. La presentación sí la pedirá."
                )
            self.setToolTip(
                (plantilla.descripcion + "\n\n" + self.aviso_fuente).strip()
                if self.aviso_fuente
                else plantilla.descripcion
            )
        self.update()

    # ── Dibujo ──────────────────────────────────────────────────────────────

    def paintEvent(self, evento) -> None:  # noqa: N802 - nombre de Qt
        pintor = QPainter(self)
        # Se cierra siempre, también si algo falla o si no hay plantilla: un
        # QPainter vivo al destruirse el widget tumba Qt con un fallo de segmento
        # («Cannot destroy paint device that is being painted»).
        try:
            pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
            pintor.setRenderHint(QPainter.RenderHint.TextAntialiasing)

            marco = self._marco()
            if self.plantilla is None:
                self._pintar_vacio(pintor, marco)
            else:
                self._pintar_diapositiva(pintor, marco, self.plantilla)
        finally:
            pintor.end()

    def _marco(self) -> QRectF:
        """Rectángulo 16:9 centrado, con sitio para la sombra."""
        alto: float = self.height() - 8
        ancho = alto / PROPORCION
        if ancho > self.width() - 8:
            ancho = self.width() - 8
            alto = ancho * PROPORCION
        return QRectF((self.width() - ancho) / 2, (self.height() - alto) / 2, ancho, alto)

    def _pintar_vacio(self, pintor: QPainter, marco: QRectF) -> None:
        pintor.setPen(QPen(estilo.borde(self), 1, Qt.PenStyle.DashLine))
        pintor.setBrush(Qt.BrushStyle.NoBrush)
        pintor.drawRoundedRect(marco, 6, 6)
        pintor.setPen(estilo.atenuado(self))
        pintor.drawText(marco, Qt.AlignmentFlag.AlignCenter, "Sin vista previa")

    def _pintar_diapositiva(self, pintor: QPainter, marco: QRectF, p: Plantilla) -> None:
        def tono(clave: str) -> QColor:
            return QColor(f"#{p.color(clave)}")

        # La escala relaciona el tamaño real de la diapositiva con la miniatura,
        # para que los cuerpos de letra guarden su proporción.
        escala = marco.width() / (p.medida("ancho_pulgadas") * 72)
        margen = p.medida("margen") * 72 * escala

        def letra(familia: str, puntos: float, negrita: bool = False) -> QFont:
            fuente = QFont(familia_para_dibujar(familia))
            fuente.setPointSizeF(max(4.0, puntos * escala))
            fuente.setBold(negrita)
            return fuente

        # Sombra y fondo, recortando todo al rectángulo de la diapositiva.
        sombra = QPainterPath()
        sombra.addRoundedRect(marco.translated(0, 1.5), 5, 5)
        pintor.fillPath(sombra, QColor(0, 0, 0, 40))
        recorte = QPainterPath()
        recorte.addRoundedRect(marco, 5, 5)
        pintor.save()
        pintor.setClipPath(recorte)
        pintor.fillRect(marco, tono("fondo"))

        izquierda = marco.left() + margen
        ancho_util = marco.width() - 2 * margen
        y = marco.top() + margen * 0.8

        # Etiqueta de sección («kicker»), si la plantilla la usa.
        d = self.diapositiva
        etiqueta = "SECCIÓN" if d is None else d.seccion.upper()
        if p.estilo("kicker") and etiqueta:
            fuente = letra(p.fuente("titulos"), p.tam("kicker"), negrita=True)
            pintor.setFont(fuente)
            pintor.setPen(tono("acento"))
            alto = pintor.fontMetrics().height()
            pintor.drawText(QRectF(izquierda, y, ancho_util, alto), Qt.AlignmentFlag.AlignLeft, etiqueta)
            y += alto + 2 * escala * 4

        # Título.
        fuente = letra(p.fuente("titulos"), p.tam("titulo"), negrita=True)
        pintor.setFont(fuente)
        pintor.setPen(tono("principal"))
        alto_titulo = pintor.fontMetrics().height()
        pintor.drawText(
            QRectF(izquierda, y, ancho_util, alto_titulo),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            pintor.fontMetrics().elidedText(
                "Título de la diapositiva" if d is None else d.titulo,
                Qt.TextElideMode.ElideRight,
                int(ancho_util),
            ),
        )
        y += alto_titulo

        # Filete bajo el título, si lo lleva.
        if p.estilo("filete"):
            pintor.setPen(QPen(tono("acento"), max(1.0, 3 * escala)))
            pintor.drawLine(QPointF(izquierda, y + 3), QPointF(izquierda + ancho_util * 0.22, y + 3))
            y += 7

        # Subtítulo.
        subtitulo = "Subtítulo de apoyo" if d is None else d.subtitulo
        if subtitulo:
            pintor.setFont(letra(p.fuente("cuerpo"), p.tam("subtitulo")))
            pintor.setPen(tono("texto_suave"))
            alto_sub = pintor.fontMetrics().height()
            pintor.drawText(QRectF(izquierda, y, ancho_util, alto_sub), Qt.AlignmentFlag.AlignLeft, subtitulo)
            y += alto_sub + 4 * escala * 2

        # Viñetas, con el carácter que declare la plantilla.
        vinetas = p.estilo("vinetas") or ["•", "–", "·"]
        pintor.setFont(letra(p.fuente("cuerpo"), p.tam("cuerpo")))
        pintor.setPen(tono("texto"))
        alto_linea = pintor.fontMetrics().height() * 1.35
        if d is None:
            lineas = [(0, "Idea principal del apartado"), (1, "Matiz que la desarrolla"), (0, "Segunda idea")]
        else:
            lineas = [(min(max(pt.nivel, 0), 2), pt.texto) for pt in d.puntos]
        for nivel, texto in lineas:
            if y + alto_linea > marco.bottom() - margen * 0.9:
                break
            sangria = izquierda + nivel * 14 * escala * 2
            marca = str(vinetas[min(nivel, len(vinetas) - 1)])
            pintor.drawText(
                QRectF(sangria, y, ancho_util, alto_linea),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                pintor.fontMetrics().elidedText(
                    f"{marca}  {texto}", Qt.TextElideMode.ElideRight, int(ancho_util - nivel * 28 * escala)
                ),
            )
            y += alto_linea

        if d is not None and (d.codigo or d.tabla):
            fondo = QRectF(izquierda, y + 4, ancho_util, marco.bottom() - margen * 1.4 - y)
            if d.codigo:
                self._pintar_codigo(pintor, fondo, p, d, escala)
            else:
                self._pintar_tabla(pintor, fondo, p, d, escala)
            y = fondo.bottom()

        # El pie marca el suelo; la banda, si la hay, se apoya justo encima.
        # (Se calcula en este orden a propósito: al revés se solapaban.)
        pintor.setFont(letra(p.fuente("cuerpo"), p.tam("pie")))
        alto_pie = pintor.fontMetrics().height()
        fila_pie = QRectF(izquierda, marco.bottom() - margen * 0.5 - alto_pie, ancho_util, alto_pie)

        remate = "La frase que resume el apartado" if d is None else d.remate
        if p.estilo("banda_remate") and remate:
            pintor.setFont(letra(p.fuente("cuerpo"), p.tam("banda"), negrita=True))
            alto_banda = pintor.fontMetrics().height() * 1.5
            arriba = fila_pie.top() - 4 - alto_banda
            if arriba > y:
                banda = QRectF(izquierda, arriba, ancho_util, alto_banda)
                pintor.fillRect(banda, tono("banda"))
                pintor.setPen(tono("principal"))
                pintor.drawText(
                    banda.adjusted(alto_banda * 0.4, 0, -alto_banda * 0.4, 0),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    pintor.fontMetrics().elidedText(
                        remate, Qt.TextElideMode.ElideRight, int(ancho_util - alto_banda * 0.8)
                    ),
                )

        pintor.setFont(letra(p.fuente("cuerpo"), p.tam("pie")))
        pintor.setPen(tono("texto_suave"))
        pie = p.texto_pie("Presentación")
        if p.estilo("numero_diapositiva"):
            pintor.drawText(fila_pie, Qt.AlignmentFlag.AlignRight, str(self.numero))
            # Se recorta el pie para que nunca llegue a pisar el número.
            pie = pintor.fontMetrics().elidedText(
                pie, Qt.TextElideMode.ElideRight, int(ancho_util - alto_pie * 2)
            )
        pintor.drawText(fila_pie, Qt.AlignmentFlag.AlignLeft, pie)

        pintor.restore()
        pintor.setPen(QPen(estilo.borde(self), 1))
        pintor.setBrush(Qt.BrushStyle.NoBrush)
        pintor.drawRoundedRect(marco, 5, 5)

    def _pintar_codigo(
        self, pintor: QPainter, hueco: QRectF, p: Plantilla, d: Diapositiva, escala: float
    ) -> None:
        lineas = d.codigo.split("\n")
        fuente = QFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).family())
        alto = min(14 * escala * 1.2, (hueco.height() - 6) / max(1, len(lineas)))
        fuente.setPointSizeF(max(3.0, alto / 1.3))
        pintor.fillRect(hueco, QColor(f"#{p.color('tarjeta')}"))
        pintor.fillRect(QRectF(hueco.left(), hueco.top(), 2, hueco.height()), QColor(f"#{p.color('acento')}"))
        pintor.setFont(fuente)
        pintor.setPen(QColor(f"#{p.color('texto')}"))
        y = hueco.top() + 3
        for linea in lineas:
            if y + alto > hueco.bottom():
                break
            pintor.drawText(
                QRectF(hueco.left() + 7, y, hueco.width() - 9, alto), Qt.AlignmentFlag.AlignLeft, linea
            )
            y += alto

    def _pintar_tabla(
        self, pintor: QPainter, hueco: QRectF, p: Plantilla, d: Diapositiva, escala: float
    ) -> None:
        alto = min(30 * escala, hueco.height() / len(d.tabla))
        ancho = hueco.width() / len(d.tabla[0])
        fuente = QFont(familia_para_dibujar(p.fuente("cuerpo")))
        fuente.setPointSizeF(max(3.0, alto * 0.5))
        pintor.setFont(fuente)
        for f, fila in enumerate(d.tabla):
            y = hueco.top() + f * alto
            cabecera = f == 0
            fondo = p.color("principal") if cabecera else p.color("tarjeta" if f % 2 == 0 else "fondo")
            pintor.fillRect(QRectF(hueco.left(), y, hueco.width(), alto), QColor(f"#{fondo}"))
            pintor.setPen(QColor("#FFFFFF" if cabecera else f"#{p.color('texto')}"))
            for c, texto in enumerate(fila):
                celda = QRectF(hueco.left() + c * ancho + 3, y, ancho - 6, alto)
                pintor.drawText(
                    celda,
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    pintor.fontMetrics().elidedText(texto, Qt.TextElideMode.ElideRight, int(celda.width())),
                )
