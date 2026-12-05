"""
Visor de las diapositivas generadas, sin salir de la app.

Dibuja cada diapositiva del guion con los colores y la tipografía de la
plantilla (el mismo dibujo de `VistaPlantilla`, con el texto real). No abre
PowerPoint ni LibreOffice: es una vista aproximada, para ver el reparto del
contenido, los títulos y los avisos antes de abrir el .pptx. Las figuras, las
tablas y la portada no se dibujan.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFrame,
    QGridLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

import estilo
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


class DialogoDiapositivas(QDialog):
    """Cuadrícula de miniaturas y, debajo, la elegida en grande con sus notas."""

    def __init__(self, parent: QWidget | None, guion: Guion, plantilla: Plantilla, titulo: str = "") -> None:
        super().__init__(parent)
        self.guion = guion
        self.plantilla = plantilla
        self.setWindowTitle(f"Diapositivas · {titulo}" if titulo else "Diapositivas generadas")
        self.resize(900, 720)

        caja = QVBoxLayout(self)
        aviso = QLabel(
            "Vista aproximada dibujada con la plantilla: no incluye figuras, tablas ni la portada. "
            "El resultado exacto es el .pptx."
        )
        aviso.setWordWrap(True)
        aviso.setStyleSheet(f"color: {estilo.atenuado(self).name()};")
        caja.addWidget(aviso)

        zona = QScrollArea()
        zona.setWidgetResizable(True)
        interior = QWidget()
        rejilla = QGridLayout(interior)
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

        self.grande = VistaPlantilla(alto=250)
        caja.addWidget(self.grande)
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

    def elegir(self, indice: int) -> None:
        d = self.guion.diapositivas[indice]
        for m in self.miniaturas:
            m.marcar(m.indice == indice)
        self.grande.mostrar(self.plantilla, d, indice + 1)
        partes = []
        if d.avisos:
            partes.append("Avisos:\n" + "\n".join(f"⚠ {a}" for a in d.avisos))
        if d.notas:
            partes.append("Notas del ponente:\n" + d.notas)
        if d.pagina:
            partes.append(f"Página del PDF: {d.pagina}")
        self.notas.setPlainText("\n\n".join(partes))

