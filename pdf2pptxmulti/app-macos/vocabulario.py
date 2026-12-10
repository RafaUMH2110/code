"""
Las palabras que ve el usuario, en un solo sitio.

Varios desplegables enseñan una cosa y envían otra: el motor y la API quieren
`medium` o `documento`, pero en pantalla se lee «Medium» y «Documento · el
modelo ve las figuras». Mantener las dos caras juntas evita que la etiqueta y
el valor se separen al tocar una de las dos, que es lo que pasaba cuando la
lista de esfuerzos estaba copiada en `ventana.py` y en `dialogos.py`.

Regla de la casa: **todo texto que lee el usuario empieza por mayúscula**, lo
escriba él o lo pongamos nosotros de ejemplo. Las dos excepciones son los
identificadores literales (`claude-sonnet-5-5`, `sk-ant-…`) y los nombres de
plantilla, que el programa obliga a escribir en minúsculas con guiones.
"""

from __future__ import annotations

from PySide6.QtWidgets import QComboBox

# ── Desplegables de valor fijo ───────────────────────────────────────────────
# (valor que viaja al motor, texto que se lee en pantalla)

# La escala entera; cada modelo enseña solo los suyos (ver opciones_modelo.py).
ESFUERZOS: list[tuple[str, str]] = [
    ("none", "None"),
    ("minimal", "Minimal"),
    ("low", "Low"),
    ("medium", "Medium"),
    ("high", "High"),
    ("xhigh", "Xhigh"),
    ("max", "Max"),
]

# Los tres siguientes solo existen en OpenAI y Google; «auto» = no se envía.
DETALLES_PDF: list[tuple[str, str]] = [
    ("auto", "Auto"),
    ("low", "Low · más barato"),
    ("medium", "Medium"),
    ("high", "High · letra pequeña"),
]

VERBOSIDADES: list[tuple[str, str]] = [
    ("auto", "Auto"),
    ("low", "Low · escueto"),
    ("medium", "Medium"),
    ("high", "High · extenso"),
]

SERVICIOS: list[tuple[str, str]] = [
    ("estandar", "Estándar"),
    ("flex", "Flex · mitad"),
]

MODOS: list[tuple[str, str]] = [
    ("auto", "Auto · decide el programa"),
    ("documento", "Documento · el modelo ve las figuras"),
    ("texto", "Texto · solo el texto, más barato"),
]

DESTINOS_REPASO: list[tuple[str, str]] = [
    ("diapositivas", "Al final del .pptx"),
    ("documento", "En un .md aparte"),
    ("ambos", "Las dos cosas"),
]

# ── Idioma ───────────────────────────────────────────────────────────────────
# El idioma es texto libre (va al prompt tal cual), pero en la práctica son
# siempre dos. El desplegable los ofrece hechos y «Otro…» deja escribir.
IDIOMAS: list[str] = ["Español", "Inglés"]
OTRO_IDIOMA = "Otro…"

SIN_PERFIL = "(Ninguno)"


def llenar(combo: QComboBox, pares: list[tuple[str, str]]) -> None:
    """Carga un desplegable de «valor → etiqueta» conservando el valor."""
    combo.clear()
    for valor, etiqueta in pares:
        combo.addItem(etiqueta, valor)


def elegir(combo: QComboBox, valor: str) -> None:
    """
    Selecciona la opción cuyo valor es `valor`.

    Acepta también la etiqueta y no distingue mayúsculas, porque en los ajustes
    guardados de antes de este cambio puede haber un «medium» donde ahora se
    lee «Medium», o un «español» donde ahora hay «Español».
    """
    buscado = (valor or "").strip().casefold()
    if not buscado:
        return
    for i in range(combo.count()):
        dato = combo.itemData(i)
        if buscado in {str(dato or "").casefold(), combo.itemText(i).casefold()}:
            combo.setCurrentIndex(i)
            return
    # No está en la lista: si el desplegable deja escribir, se respeta lo que
    # haya guardado el usuario en vez de cambiárselo por la primera opción.
    if combo.isEditable():
        combo.setCurrentText(valor)


def valor(combo: QComboBox) -> str:
    """
    Lo que hay que enviar al motor.

    En un desplegable cerrado es el dato de la opción; en uno que se puede
    escribir, lo escrito, salvo que coincida con una etiqueta conocida.
    """
    dato = combo.currentData()
    if dato is not None and combo.currentText() == combo.itemText(combo.currentIndex()):
        return str(dato)
    texto = combo.currentText().strip()
    for i in range(combo.count()):
        if combo.itemText(i).casefold() == texto.casefold():
            return str(combo.itemData(i) or texto)
    return texto
