"""
Colores y detalles visuales de la app.

**Regla:** ningún color escrito a mano en la interfaz; todos salen de aquí, y
aquí se eligen según el tema del sistema. Es justo lo que falla al poner
`setStyleSheet("color: palette(mid)")`: en modo oscuro ese rol queda casi del
color del fondo y el texto desaparece. Los colores secundarios se calculan
mezclando el color real del texto con el real del fondo, así que son legibles
en cualquier tema, también si el usuario lo cambia con la app abierta.
"""

from __future__ import annotations

from typing import cast

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QWidget,
)

# Color de marca para cada tema: (claro, oscuro). El de modo claro es el acento
# de la plantilla «umh-azul»; el de modo oscuro es el mismo tono aclarado hasta
# tener contraste suficiente sobre un fondo oscuro.
_COLORES: dict[str, tuple[str, str]] = {
    "acento": ("#1F5FA8", "#7FB4F5"),
    "exito": ("#176B32", "#6FD38F"),
    "aviso": ("#8A5A00", "#E9B44C"),
    "error": ("#B3261E", "#FF9B92"),
}


# Tope de ancho para los campos cuyo contenido es corto y conocido: un número,
# un nivel de esfuerzo, un color. Con el formulario dejando crecer los campos,
# sin este tope un desplegable de cinco valores se estira hasta el borde de la
# ventana y queda peor que antes.
ANCHO_CORTO: int = 170


def acortar(*widgets: QWidget) -> None:
    """Impide que estos campos se estiren con el resto del formulario."""
    for widget in widgets:
        widget.setMaximumWidth(ANCHO_CORTO)


def sin_recortes(raiz: QWidget) -> None:
    """
    Da a los controles de `raiz` el alto que pide su letra y a las etiquetas su ancho.

    En macOS el estilo nativo calcula el alto de un botón o de un desplegable para la
    letra por defecto: con otro cuerpo de letra, o dentro de formularios apretados, el
    texto sale cortado por abajo, y una etiqueta corta («Presentaciones generadas:»)
    cede ancho a los campos y sale con puntos suspensivos.
    """
    for tipo, extra in ((QPushButton, 12), (QComboBox, 10), (QLineEdit, 10), (QSpinBox, 10), (QDoubleSpinBox, 10)):
        for control in raiz.findChildren(tipo):
            alto = control.fontMetrics().height() + extra
            control.setMinimumHeight(max(control.sizeHint().height(), alto))
    for etiqueta in raiz.findChildren(QLabel):
        if not etiqueta.wordWrap() and len(etiqueta.text()) < 48:
            etiqueta.setMinimumWidth(etiqueta.sizeHint().width())


def formulario() -> QFormLayout:
    """
    Un QFormLayout con el mismo reparto de espacio en toda la aplicación.

    Lo que de verdad importa aquí es `AllNonFixedFieldsGrow`: sin él, en macOS
    los campos se quedan en el ancho de su `sizeHint` —unos pocos caracteres— y
    no crecen aunque la ventana sea el triple de ancha, de modo que un correo o
    el nombre de un departamento se ven cortados y hay que desplazarlos con el
    cursor para leerlos.
    """
    disposicion = QFormLayout()
    disposicion.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    disposicion.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    disposicion.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    disposicion.setRowWrapPolicy(QFormLayout.RowWrapPolicy.DontWrapRows)
    disposicion.setHorizontalSpacing(10)
    disposicion.setVerticalSpacing(9)
    return disposicion


def _paleta(widget: QWidget | None = None) -> QPalette:
    if widget is not None:
        return widget.palette()
    app = QApplication.instance()
    return cast(QApplication, app).palette() if app is not None else QPalette()


def es_oscuro(widget: QWidget | None = None) -> bool:
    """¿Está el sistema en modo oscuro? Se mira el fondo real, no un ajuste."""
    return _paleta(widget).color(QPalette.ColorRole.Window).lightness() < 128


def color(nombre: str, widget: QWidget | None = None) -> QColor:
    """Color con significado: «acento», «exito», «aviso» o «error»."""
    claro, oscuro = _COLORES[nombre]
    return QColor(oscuro if es_oscuro(widget) else claro)


def _mezclar(uno: QColor, otro: QColor, proporcion: float) -> QColor:
    """Punto intermedio entre dos colores (0 = el primero, 1 = el segundo)."""
    return QColor(
        round(uno.red() + (otro.red() - uno.red()) * proporcion),
        round(uno.green() + (otro.green() - uno.green()) * proporcion),
        round(uno.blue() + (otro.blue() - uno.blue()) * proporcion),
    )


def _luminancia(color: QColor) -> float:
    """Luminancia relativa según la WCAG."""
    canales = []
    for valor in (color.redF(), color.greenF(), color.blueF()):
        canales.append(valor / 12.92 if valor <= 0.03928 else ((valor + 0.055) / 1.055) ** 2.4)
    return 0.2126 * canales[0] + 0.7152 * canales[1] + 0.0722 * canales[2]


def contraste(frente: QColor, fondo: QColor) -> float:
    """Relación de contraste entre dos colores (1:1 = iguales, 21:1 = máximo)."""
    uno, otro = _luminancia(frente), _luminancia(fondo)
    return (max(uno, otro) + 0.05) / (min(uno, otro) + 0.05)


# Mínimo de la WCAG para texto normal. Los textos de apoyo son pequeños, así
# que no se baja de aquí por mucho que se quiera un gris discreto.
CONTRASTE_MINIMO = 4.5


def atenuado(widget: QWidget | None = None) -> QColor:
    """
    Color del texto secundario (ayudas, notas, unidades).

    Se mezcla el color del texto con el del fondo —no se usa un rol fijo de la
    paleta— y se mezcla **lo máximo que permita** seguir cumpliendo el contraste
    mínimo. Así el texto queda en segundo plano sin volverse ilegible, y vale
    igual para el tema claro que para el oscuro.
    """
    paleta = _paleta(widget)
    texto = paleta.color(QPalette.ColorRole.WindowText)
    fondo = paleta.color(QPalette.ColorRole.Window)

    elegido = texto
    proporcion = 0.0
    while proporcion <= 0.60:
        candidato = _mezclar(texto, fondo, proporcion)
        if contraste(candidato, fondo) < CONTRASTE_MINIMO:
            break
        elegido = candidato
        proporcion += 0.05
    return elegido


def borde(widget: QWidget | None = None) -> QColor:
    """Línea suave para marcos y separadores."""
    paleta = _paleta(widget)
    return _mezclar(
        paleta.color(QPalette.ColorRole.Window),
        paleta.color(QPalette.ColorRole.WindowText),
        0.22,
    )


def pintar(widget: QWidget, tono: QColor, rol: QPalette.ColorRole = QPalette.ColorRole.WindowText) -> None:
    """Fija el color de un widget por paleta (no por hoja de estilo)."""
    paleta = widget.palette()
    paleta.setColor(rol, tono)
    widget.setPalette(paleta)


def atenuar(widget: QWidget) -> None:
    """Deja un texto en segundo plano, legible en claro y en oscuro."""
    pintar(widget, atenuado(widget))


def hoja_de_estilo(widget: QWidget | None = None) -> str:
    """
    Hoja de estilo de la ventana, con los colores ya resueltos para el tema.

    Se toca lo mínimo: los títulos de los grupos (que es donde entra el color),
    los marcos y la barra de progreso. Los botones se dejan como los pinta
    macOS — el sistema ya resalta en azul el botón por defecto.
    """
    acento = color("acento", widget).name()
    linea = borde(widget).name()
    # Texto del botón principal: el que más contraste dé sobre el acento.
    fondo = color("acento", widget)
    texto_acento = max(
        (QColor("#ffffff"), QColor("#000000")), key=lambda c: contraste(c, fondo)
    ).name()
    return f"""
    QGroupBox {{
        border: 1px solid {linea};
        border-radius: 8px;
        margin-top: 18px;
        padding: 14px 12px 12px 12px;
        font-weight: 600;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        subcontrol-position: top left;
        left: 12px;
        padding: 0 6px;
        color: {acento};
    }}
    QPushButton#botonConvertir {{
        background-color: {acento};
        color: {texto_acento};
        border: 1px solid {acento};
        border-radius: 6px;
        font-weight: 600;
        padding: 4px 14px;
    }}
    QPushButton#botonConvertir:disabled {{
        background-color: transparent;
        color: {linea};
        border: 1px solid {linea};
    }}
    QProgressBar {{
        border: 1px solid {linea};
        border-radius: 7px;
        text-align: center;
        min-height: 18px;
    }}
    QProgressBar::chunk {{
        background-color: {acento};
        border-radius: 6px;
        margin: 1px;
    }}
    QPlainTextEdit {{
        border: 1px solid {linea};
        border-radius: 8px;
        padding: 8px;
    }}
    """


def hoja_zona_de_soltar(widget: QWidget | None = None) -> str:
    """Igual que la anterior, pero marcando el panel al arrastrar un fichero."""
    return hoja_de_estilo(widget) + f"""
    QPlainTextEdit {{
        border: 2px dashed {color("acento", widget).name()};
    }}
    """
