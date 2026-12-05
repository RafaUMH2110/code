"""
Visor de las diapositivas generadas, sin salir de la app.

Dibuja cada diapositiva del guion con los colores y la tipografía de la
plantilla (el mismo dibujo de `VistaPlantilla`, con el texto real). No abre
PowerPoint ni LibreOffice: es una vista aproximada, para ver el reparto del
contenido, los títulos y los avisos antes de abrir el .pptx. Las figuras, las
tablas y la portada no se dibujan.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

import estilo
from motor import Guion, Plantilla
from vista_plantilla import VistaPlantilla

COLUMNAS = 3


class _Miniatura(QPushButton):
    """Diapositiva en miniatura que se puede pulsar para verla grande."""

    def __init__(self, plantilla: Plantilla, guion: Guion, indice: int) -> None:
        super().__init__()
        self.indice = indice
        self.setFlat(True)
        self.setCheckable(True)
        self.setAutoDefault(False)
        d = guion.diapositivas[indice]
        self.setToolTip(f"{indice + 1}. {d.titulo}" + (f"\n⚠ {len(d.avisos)} aviso(s)" if d.avisos else ""))
        caja = QVBoxLayout(self)
        caja.setContentsMargins(4, 4, 4, 4)
        caja.setSpacing(2)
        self.vista = VistaPlantilla(alto=118)
        self.vista.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.vista.mostrar(plantilla, d, indice + 1)
        caja.addWidget(self.vista)
        marca = " ⚠" if d.avisos else ""
        pie = QLabel(f"{indice + 1}. {d.titulo or '(sin título)'}{marca}")
        pie.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        pie.setWordWrap(False)
        pie.setMinimumWidth(10)
        caja.addWidget(pie)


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
            m.clicked.connect(lambda _=False, n=i: self.elegir(n))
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
            m.setChecked(m.indice == indice)
        self.grande.mostrar(self.plantilla, d, indice + 1)
        partes = []
        if d.avisos:
            partes.append("Avisos:\n" + "\n".join(f"⚠ {a}" for a in d.avisos))
        if d.notas:
            partes.append("Notas del ponente:\n" + d.notas)
        if d.pagina:
            partes.append(f"Página del PDF: {d.pagina}")
        self.notas.setPlainText("\n\n".join(partes))

