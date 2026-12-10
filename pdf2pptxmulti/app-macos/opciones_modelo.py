"""
Lo que cambia en el formulario al cambiar de modelo.

La ventana principal y las preferencias enseñan los mismos desplegables de
modelo y de esfuerzo; las reglas (qué modelos hay, qué niveles admite cada uno,
qué parámetros existen en cada proveedor) salen de `motor.catalogo` y se
aplican aquí para que las dos hagan lo mismo.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox

import vocabulario as voc
from motor import catalogo


def llenar_modelos(combo: QComboBox, proveedor: str = "") -> None:
    """Los modelos de un proveedor o, sin él, todos, con una raya entre grupos."""
    combo.clear()
    for ficha in catalogo.PROVEEDORES.values():
        if proveedor and ficha.id != proveedor:
            continue
        if combo.count():
            combo.insertSeparator(combo.count())
        for nombre in catalogo.modelos_de(ficha.id):
            combo.addItem(nombre)
            combo.setItemData(
                combo.count() - 1,
                f"{ficha.nombre} · {catalogo.CATALOGO[nombre].descripcion}",
                Qt.ItemDataRole.ToolTipRole,
            )


def llenar_esfuerzos(combo: QComboBox, modelo: str, deseado: str) -> None:
    """
    Los niveles que admite el modelo, con el más parecido al deseado elegido.

    `deseado` es lo que eligió la persona, no lo que quedó tras el último
    cambio de modelo: pasar por uno que no llega a «max» no debe rebajarlo
    para siempre.
    """
    admitidos = catalogo.esfuerzos_de(modelo)
    elegido = catalogo.ajustar_esfuerzo(modelo, deseado) if deseado else ""
    if elegido not in admitidos:
        elegido = catalogo.esfuerzo_defecto(modelo)
    voc.llenar(combo, [par for par in voc.ESFUERZOS if par[0] in admitidos])
    voc.elegir(combo, elegido)


def ayuda_esfuerzo(modelo: str) -> str:
    nombres = {catalogo.ANTHROPIC: "effort", catalogo.OPENAI: "reasoning.effort",
               catalogo.GOOGLE: "thinking_level"}
    proveedor = catalogo.proveedor_de(modelo) or catalogo.ANTHROPIC
    return (
        "Cuánto piensa el modelo antes de responder: más es mejor, más lento y más caro.\n"
        f"En {catalogo.nombre_proveedor(proveedor)} el parámetro se llama «{nombres[proveedor]}»; "
        f"el valor por defecto de este modelo es «{catalogo.esfuerzo_defecto(modelo)}»."
    )


def tokens_al_cambiar(actual: int, modelo_anterior: str, modelo: str) -> int:
    """
    El «máx. tokens» que toca al pasar de un modelo a otro.

    Si estaba el propuesto para el anterior, pasa al propuesto para el nuevo
    (los de OpenAI y Google gastan parte del tope en razonar); si lo habías
    cambiado a mano, se respeta.
    """
    if modelo_anterior and actual == catalogo.max_tokens_defecto(modelo_anterior):
        return catalogo.max_tokens_defecto(modelo)
    return actual


def parametros_que_admite(modelo: str) -> dict[str, bool]:
    """Qué parámetros propios de OpenAI o Google tienen sentido con este modelo."""
    proveedor = catalogo.proveedor_de(modelo)
    return {
        "detalle_pdf": proveedor in (catalogo.OPENAI, catalogo.GOOGLE),
        "verbosidad": proveedor == catalogo.OPENAI,
        "servicio": catalogo.admite_flex(modelo),
        "modo_pro": proveedor == catalogo.OPENAI,
    }


def detalles_de(modelo: str) -> list[tuple[str, str]]:
    admitidos = catalogo.DETALLES_PDF.get(catalogo.proveedor_de(modelo) or "", ("auto",))
    return [par for par in voc.DETALLES_PDF if par[0] in admitidos]


def llenar_proveedores(combo: QComboBox, elegido: str = catalogo.ANTHROPIC) -> None:
    """Desplegable de proveedores."""
    voc.llenar(combo, [(f.id, f.nombre) for f in catalogo.PROVEEDORES.values()])
    voc.elegir(combo, elegido)


def seguir_a_la_clave(combo: QComboBox, clave: str) -> None:
    """Si por su principio se sabe de quién es la clave pegada, se elige ese proveedor."""
    proveedor = catalogo.proveedor_de_clave(clave)
    if proveedor:
        voc.elegir(combo, proveedor)
