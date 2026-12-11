"""
Visor de las diapositivas generadas, sin salir de la app.

Dibuja cada diapositiva del guion con los colores y la tipografía de la
plantilla (el mismo dibujo de `VistaPlantilla`, con el texto real): una vista
aproximada, sin figuras, tablas ni portada.

En Linux con LibreOffice, además, se sustituye en cuanto está lista por las
diapositivas reales del .pptx (ver `render_libreoffice`).
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFrame,
    QGridLayout,
    QLabel,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

import estilo
import render_libreoffice
from motor import Guion, Plantilla
from vista_plantilla import VistaPlantilla

COLUMNAS = 3


class _Miniatura(QFrame):
    """Diapositiva en miniatura que se puede pulsar para verla grande.

    Es un `QFrame` y no un `QPushButton` a propósito: un botón no cuenta el
    tamaño de lo que lleva dentro, así que la cuadrícula lo encogía hasta que
    el pie se montaba sobre el dibujo.
    """

    clicked = Signal()

    ALTO_DIBUJO = 118

    def __init__(self, plantilla: Plantilla, guion: Guion, indice: int) -> None:
        super().__init__()
        self.indice = indice
        self.setObjectName("miniatura")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFrameShape(QFrame.Shape.NoFrame)
        d = guion.diapositivas[indice]
        marca = " ⚠" if d.avisos else ""
        texto = f"{indice + 1}. {d.titulo or '(sin título)'}{marca}"
        self.setToolTip(texto + (f"\n{len(d.avisos)} aviso(s)" if d.avisos else ""))
        caja = QVBoxLayout(self)
        caja.setContentsMargins(6, 6, 6, 6)
        caja.setSpacing(4)
        self.vista = VistaPlantilla(alto=self.ALTO_DIBUJO)
        self.vista.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.vista.mostrar(plantilla, d, indice + 1)
        caja.addWidget(self.vista)
        self.pie = QLabel()
        letra = self.pie.font()
        letra.setPointSizeF(max(8.0, letra.pointSizeF() - 1.5))
        self.pie.setFont(letra)
        self.pie.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.pie.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self._texto = texto
        caja.addWidget(self.pie)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(self.ALTO_DIBUJO + 6 * 2 + 4 + self.pie.sizeHint().height())
        self.setMinimumWidth(150)
        self.marcar(False)

    def marcar(self, activa: bool) -> None:
        """Resalta la miniatura elegida."""
        borde = "palette(highlight)" if activa else "transparent"
        self.setStyleSheet(f"QFrame#miniatura {{ border: 2px solid {borde}; border-radius: 6px; }}")

    def resizeEvent(self, evento) -> None:  # noqa: N802 - nombre de Qt
        super().resizeEvent(evento)
        # El título se recorta al ancho disponible, no se corta ni se desborda.
        ancho = max(10, self.width() - 16)
        self.pie.setText(self.pie.fontMetrics().elidedText(self._texto, Qt.TextElideMode.ElideRight, ancho))

    def mousePressEvent(self, evento) -> None:  # noqa: N802 - nombre de Qt
        if evento.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(evento)


class _MiniaturaReal(_Miniatura):
    """Miniatura con la imagen de la diapositiva que ha dibujado LibreOffice."""

    def __init__(self, imagen: QPixmap, titulo: str, indice: int, con_avisos: bool) -> None:
        QFrame.__init__(self)
        self.indice = indice
        self.setObjectName("miniatura")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._texto = f"{indice + 1}. {titulo or '(sin título)'}{' ⚠' if con_avisos else ''}"
        self.setToolTip(self._texto)
        caja = QVBoxLayout(self)
        caja.setContentsMargins(6, 6, 6, 6)
        caja.setSpacing(4)
        self.dibujo = QLabel()
        self.dibujo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.dibujo.setPixmap(imagen.scaledToHeight(self.ALTO_DIBUJO, Qt.TransformationMode.SmoothTransformation))
        self.dibujo.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        caja.addWidget(self.dibujo)
        self.pie = QLabel()
        self.pie.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        caja.addWidget(self.pie)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(self.ALTO_DIBUJO + 6 * 2 + 4 + self.pie.sizeHint().height())
        self.setMinimumWidth(220)
        self.marcar(False)


def _normalizar(texto: str) -> str:
    return " ".join(texto.split()).casefold()


def _leer_pptx(ruta: Path) -> list[tuple[str, set[str], str]]:
    """De cada diapositiva visible: título, textos de sus cuadros y notas."""
    from pptx import Presentation

    hojas = []
    for hoja in Presentation(str(ruta)).slides:
        if hoja._element.get("show") == "0":  # LibreOffice no exporta las ocultas
            continue
        textos = [f.text_frame.text for f in hoja.shapes if f.has_text_frame and f.text_frame.text.strip()]
        # Los cuadros con ecuaciones tienen dos versiones y python-pptx no ve ninguna.
        for reserva in hoja._element.iter("{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"):
            parrafos = reserva.iter("{http://schemas.openxmlformats.org/drawingml/2006/main}p")
            texto = "\n".join("".join(t or "" for t in p.itertext()) for p in parrafos).strip()
            if texto:
                textos.append(texto)
        notas = ""
        if hoja.has_notes_slide and hoja.notes_slide.notes_text_frame is not None:
            notas = hoja.notes_slide.notes_text_frame.text
        titulo = textos[0].splitlines()[0] if textos else ""
        if hoja.shapes.title is not None and hoja.shapes.title.has_text_frame:
            titulo = hoja.shapes.title.text_frame.text or titulo
        hojas.append((titulo, {_normalizar(t) for t in textos}, notas))
    return hojas


def _situar(guion: Guion, hojas: list[tuple[str, set[str], str]]) -> tuple[dict[int, int], list[int]]:
    """
    Empareja las diapositivas del guion con las del .pptx, que tiene además
    portada, índice y cierre. Devuelve {hoja: diapositiva del guion} y las del
    guion que no se han localizado por su título.
    """
    situadas: dict[int, int] = {}
    sueltas: list[int] = []
    desde = 0
    for i, d in enumerate(guion.diapositivas):
        titulo = _normalizar(d.titulo)
        hoja = next((n for n in range(desde, len(hojas)) if titulo and titulo in hojas[n][1]), None)
        if hoja is None:
            sueltas.append(i)
        else:
            situadas[hoja] = i
            desde = hoja + 1
    return situadas, sueltas


class DialogoDiapositivas(QDialog):
    """Cuadrícula de miniaturas y, debajo, la elegida en grande con sus notas."""

    ALTO_GRANDE = 250

    def __init__(
        self, parent: QWidget | None, guion: Guion, plantilla: Plantilla, titulo: str = "",
        pptx: Path | None = None,
    ) -> None:
        super().__init__(parent)
        self.pptx = pptx
        self.imagenes: list[QPixmap] = []
        self.hojas: list[tuple[str, set[str], str]] = []
        self._situadas: dict[int, int] = {}
        self.renderizador: render_libreoffice.Renderizador | None = None
        self.guion = guion
        self.plantilla = plantilla
        self.setWindowTitle(f"Diapositivas · {titulo}" if titulo else "Diapositivas generadas")
        self.resize(900, 720)

        caja = QVBoxLayout(self)
        aviso = self.aviso = QLabel(
            "Vista aproximada dibujada con la plantilla: no incluye figuras, tablas ni la portada. "
            "El resultado exacto es el .pptx."
        )
        aviso.setWordWrap(True)
        aviso.setStyleSheet(f"color: {estilo.atenuado(self).name()};")
        caja.addWidget(aviso)

        zona = QScrollArea()
        zona.setWidgetResizable(True)
        interior = QWidget()
        rejilla = self.rejilla = QGridLayout(interior)
        rejilla.setSpacing(8)
        self.miniaturas: list[_Miniatura] = []
        for i in range(len(guion.diapositivas)):
            m = _Miniatura(plantilla, guion, i)
            m.clicked.connect(lambda n=i: self.elegir(n))
            self.miniaturas.append(m)
            rejilla.addWidget(m, i // COLUMNAS, i % COLUMNAS)
        for c in range(COLUMNAS):
            rejilla.setColumnStretch(c, 1)
        rejilla.setRowStretch(len(guion.diapositivas) // COLUMNAS + 1, 1)
        zona.setWidget(interior)
        caja.addWidget(zona, 3)

        self.grande = VistaPlantilla(alto=self.ALTO_GRANDE)
        caja.addWidget(self.grande)
        self.grande_real = QLabel()
        self.grande_real.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.grande_real.setFixedHeight(self.ALTO_GRANDE)
        self.grande_real.hide()
        caja.addWidget(self.grande_real)
        self.notas = QPlainTextEdit()
        self.notas.setReadOnly(True)
        self.notas.setMaximumHeight(110)
        self.notas.setPlaceholderText("Pulsa una diapositiva para verla en grande, con sus notas y avisos.")
        caja.addWidget(self.notas)

        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        botones.rejected.connect(self.reject)
        botones.button(QDialogButtonBox.StandardButton.Close).clicked.connect(self.accept)
        caja.addWidget(botones)

        if self.miniaturas:
            self.elegir(0)
        self._pedir_dibujo_real()

    def elegir(self, indice: int) -> None:
        for m in self.miniaturas:
            m.marcar(m.indice == indice)
        d = None
        notas = ""
        if self.imagenes:
            self.grande_real.setPixmap(self.imagenes[indice].scaledToHeight(
                self.ALTO_GRANDE, Qt.TransformationMode.SmoothTransformation))
            notas = self.hojas[indice][2]
            if indice in self._situadas:
                d = self.guion.diapositivas[self._situadas[indice]]
        else:
            d = self.guion.diapositivas[indice]
            notas = d.notas
            self.grande.mostrar(self.plantilla, d, indice + 1)
        partes = []
        if d and d.avisos:
            partes.append("Avisos:\n" + "\n".join(f"⚠ {a}" for a in d.avisos))
        if notas:
            partes.append("Notas del ponente:\n" + notas)
        if d and d.pagina:
            partes.append(f"Página del PDF: {d.pagina}")
        self.notas.setPlainText("\n\n".join(partes))

    def _pedir_dibujo_real(self) -> None:
        """En Linux con LibreOffice, dibuja en segundo plano las diapositivas del .pptx."""
        soffice = render_libreoffice.disponible()
        if soffice is None or self.pptx is None or not self.pptx.is_file():
            return
        self.aviso.setText("Vista aproximada. LibreOffice está dibujando las diapositivas reales…")
        self.renderizador = render_libreoffice.Renderizador(soffice, self.pptx, self)
        self.renderizador.listo.connect(self.mostrar_reales)
        self.renderizador.fallo.connect(self._sin_dibujo_real)
        self.finished.connect(self.renderizador.cancelar)
        self.renderizador.empezar()

    def _sin_dibujo_real(self, motivo: str) -> None:
        self.aviso.setText(
            "Vista aproximada: no incluye figuras, tablas ni la portada. "
            f"LibreOffice no ha podido dibujar la presentación. {motivo}"
        )

    def mostrar_reales(self, paginas: list[bytes]) -> None:
        """Cambia las miniaturas aproximadas por las imágenes de LibreOffice."""
        try:
            hojas = _leer_pptx(self.pptx) if self.pptx else []
        except Exception as exc:  # noqa: BLE001 - se enseña y queda la vista aproximada
            self._sin_dibujo_real(f"No se ha podido leer el .pptx: {exc}")
            return
        imagenes = []
        for datos in paginas:
            imagen = QPixmap()
            imagen.loadFromData(datos)
            imagenes.append(imagen)
        if not imagenes or len(imagenes) != len(hojas):
            self._sin_dibujo_real("El número de páginas no coincide con el de diapositivas.")
            return
        for m in self.miniaturas:
            self.rejilla.removeWidget(m)
            m.hide()
            m.deleteLater()
        self.rejilla.setRowStretch(len(self.guion.diapositivas) // COLUMNAS + 1, 0)
        self.imagenes, self.hojas = imagenes, hojas
        self._situadas, sueltas = _situar(self.guion, hojas)
        self.miniaturas = []
        for i, imagen in enumerate(imagenes):
            avisos = i in self._situadas and bool(self.guion.diapositivas[self._situadas[i]].avisos)
            m = _MiniaturaReal(imagen, hojas[i][0], i, avisos)
            m.clicked.connect(lambda n=i: self.elegir(n))
            self.miniaturas.append(m)
            self.rejilla.addWidget(m, i // COLUMNAS, i % COLUMNAS)
        self.rejilla.setRowStretch(len(imagenes) // COLUMNAS + 1, 1)
        texto = (
            "Diapositivas del .pptx dibujadas por LibreOffice. En PowerPoint pueden variar "
            "algo las fuentes y los saltos de línea."
        )
        perdidos = [f"⚠ {self.guion.diapositivas[i].titulo}: {a}"
                    for i in sueltas for a in self.guion.diapositivas[i].avisos]
        if perdidos:
            texto += "\nAvisos sin diapositiva localizada:\n" + "\n".join(perdidos)
        self.aviso.setText(texto)
        self.grande.hide()
        self.grande_real.show()
        self.elegir(0)

