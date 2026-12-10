"""
Campo de texto de varias líneas para lo que se escribe en frases: público, tono,
instrucciones adicionales.

Un `QLineEdit` obliga a escribir en una sola línea que se desplaza: lo que no
cabe queda oculto a la izquierda y no se puede releer sin mover el cursor. Este
campo ajusta el texto al ancho, tiene alto para varias líneas y saca su propia
barra de desplazamiento cuando el texto lo supera.
"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QLabel, QPlainTextEdit, QSizePolicy, QWidget


class CampoTexto(QPlainTextEdit):
    """Texto de varias líneas con ajuste de línea y barra vertical cuando hace falta."""

    def __init__(self, lineas: int = 3, una_linea_logica: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._una_linea_logica = una_linea_logica
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setTabChangesFocus(True)  # Tab pasa al campo siguiente, no inserta un tabulador
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.fijar_lineas(lineas)

    def fijar_lineas(self, lineas: int) -> None:
        """Deja sitio para `lineas` líneas visibles antes de que aparezca la barra."""
        self._lineas = lineas
        self.ajustar_alto(1.0)

    def ajustar_alto(self, factor: float) -> None:
        """Recalcula el alto con la letra actual; `factor` < 1 lo estrecha (formulario compacto)."""
        metricas = self.fontMetrics()
        margenes = int(self.document().documentMargin() * 2) + 2 * self.frameWidth()
        lineas = max(1.0, getattr(self, "_lineas", 3) * factor)
        self.setMinimumHeight(int(metricas.lineSpacing() * lineas) + margenes + 4)

    def sizeHint(self) -> QSize:  # noqa: N802 - nombre de Qt
        """El alto justo de las líneas pedidas: el de un QPlainTextEdit normal (unas 10 líneas) sobra."""
        return QSize(super().sizeHint().width(), self.minimumHeight())

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - nombre de Qt
        """Sin esto, Qt exige 70 px como mínimo y un cuadro de dos líneas sale de tres."""
        return QSize(70, self.minimumHeight())

    # Misma interfaz que QLineEdit, para que el resto de la ventana no cambie.

    def text(self) -> str:
        """El texto. Con `una_linea_logica`, los saltos de línea se leen como espacios."""
        texto = self.toPlainText()
        return " ".join(texto.split()) if self._una_linea_logica else texto

    def setText(self, texto: str) -> None:
        self.setPlainText(texto)
        cursor = self.textCursor()
        cursor.movePosition(cursor.MoveOperation.Start)
        self.setTextCursor(cursor)  # se lee desde el principio, no desde el final


class EtiquetaAjustada(QLabel):
    """
    Etiqueta con ajuste de línea que siempre reserva el alto de su texto.

    Dentro de un grupo con política vertical `Maximum` y un `QFormLayout`, el
    alto por ancho no siempre se recalcula al cambiar el texto, y la etiqueta
    acaba pisada por la miniatura de encima. Aquí el alto mínimo se fija a mano
    cada vez que cambia el ancho o el texto.
    """

    def __init__(self, texto: str = "") -> None:
        super().__init__(texto)
        self.setWordWrap(True)

    def _reservar(self) -> None:
        ancho = self.width()
        if ancho > 0:
            self.setMinimumHeight(self.heightForWidth(ancho))

    def setText(self, texto: str) -> None:  # noqa: N802 - nombre de Qt
        super().setText(texto)
        self._reservar()

    def resizeEvent(self, evento) -> None:  # noqa: N802 - nombre de Qt
        super().resizeEvent(evento)
        self._reservar()
