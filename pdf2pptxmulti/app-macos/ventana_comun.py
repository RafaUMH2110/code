"""
Lo que comparten la ventana y sus mezclas: versión, nombres fijos y anchos de campo.

Vive aparte para que `ventana_*.py` puedan importarlo sin importar `ventana.py`
(que los importa a ellos).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, Qt, Signal, Slot
from PySide6.QtGui import QFont, QFontDatabase

import vocabulario as voc

VERSION = "1.10.10"
SIN_PLANTILLA = "(la incorporada)"
SIN_PERFIL = voc.SIN_PERFIL


def _fuente_monoespaciada(tamano: int) -> QFont:
    """
    La mejor fuente de ancho fijo que haya instalada.

    No se puede pedir «SF Mono» a secas: macOS la instala dentro de Terminal.app
    y no siempre está en el catálogo de fuentes, así que Qt avisa por consola de
    que la familia no existe. Se parte de la monoespaciada que declare el propio
    sistema (Menlo en macOS) y solo se cambia por otra si de verdad está.
    """
    fuente = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    instaladas = set(QFontDatabase.families())
    for preferida in ("SF Mono", "Menlo", "Monaco", "DejaVu Sans Mono"):
        if preferida in instaladas:
            fuente.setFamily(preferida)
            break
    fuente.setPointSize(tamano)
    return fuente


# Anchos mínimos de los campos, para que no se corte el texto que contienen.
ANCHO_RUTA = 220
ANCHO_TEXTO = 230
ANCHO_CORTO = 120


class _Despachador(QObject):
    """
    Un QObject del hilo principal que ejecuta aquí lo que le llegue de otro hilo.

    Las ranuras de la ventana viven en mezclas (`ventana_*.py`), que no son
    QObject: PySide no las registra en el metaobjeto y, según la versión de
    Python y de PySide, una señal del hilo de trabajo puede acabar llamándolas
    EN ESE HILO. Tocar widgets desde allí corrompe Qt y la app se cierra con un
    fallo de segmento mientras pinta el registro. Este objeto sí tiene una
    ranura registrada y una conexión en cola, así que el hilo de destino queda
    fijado por Qt y no por una suposición.
    """

    _pedido = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self._pedido.connect(self._ejecutar, Qt.ConnectionType.QueuedConnection)

    @Slot(object)
    def _ejecutar(self, tarea: Callable[[], None]) -> None:
        tarea()

    def pedir(self, tarea: Callable[[], None]) -> None:
        self._pedido.emit(tarea)


_despachador: _Despachador | None = None


def en_hilo_principal(senal: Any, funcion: Callable[..., None]) -> None:
    """
    Conecta `senal` a `funcion` garantizando que `funcion` corre en el hilo
    principal, emita quien emita. Hay que llamarla desde el hilo principal.
    """
    global _despachador
    if _despachador is None:
        _despachador = _Despachador()

    despachador = _despachador

    def reenviar(*args: Any) -> None:
        despachador.pedir(lambda: funcion(*args))

    senal.connect(reenviar)
