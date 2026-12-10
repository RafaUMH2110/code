"""
Que ningún fallo se quede mudo.

Una app empaquetada no tiene terminal: una excepción sin capturar se perdería y
solo se vería que «no pasa nada». Aquí se anota en la carpeta de registros y se
cuenta en una ventana, con los detalles para copiarlos.
"""

from __future__ import annotations

import logging
import sys
import threading
import traceback
from datetime import datetime
from pathlib import Path
from types import TracebackType

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QMessageBox

import diagnostico

FICHERO = "errores.log"
_AVISADORES: list = []  # hay que guardar el avisador: si no, lo recoge el GC


def anotar(detalles: str, carpeta: Path | None) -> Path | None:
    """Añade el fallo a errores.log. None si no se puede escribir."""
    if carpeta is None:
        return None
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        ruta = carpeta / FICHERO
        with ruta.open("a", encoding="utf-8") as f:
            f.write(f"── {datetime.now():%d/%m/%Y %H:%M:%S}\n{detalles}\n")
        return ruta
    except OSError:
        return None


def mostrar(titulo: str, mensaje: str, detalles: str = "") -> None:
    caja = QMessageBox()
    caja.setIcon(QMessageBox.Icon.Critical)
    caja.setWindowTitle(titulo)
    caja.setText(titulo)
    caja.setInformativeText(mensaje)
    if detalles:
        caja.setDetailedText(detalles)
    caja.exec()


class _Avisador(QObject):
    """Lleva al hilo de la interfaz los fallos que ocurran en cualquier otro."""

    fallo = Signal(str, str)

    def __init__(self) -> None:
        super().__init__()
        self.abierto = False
        self.fallo.connect(self._contar, Qt.ConnectionType.QueuedConnection)

    def _contar(self, resumen: str, detalles: str) -> None:
        if self.abierto:  # uno que se repite en cada repintado no debe apilar ventanas
            return
        self.abierto = True
        try:
            mostrar(
                "Ha habido un fallo inesperado",
                f"{resumen}\n\nLa app sigue abierta. Si algo se comporta de forma rara, "
                "ciérrala y vuelve a abrirla. Los detalles quedan en Ayuda → "
                "Abrir la carpeta de registros.",
                detalles,
            )
        finally:
            self.abierto = False


def instalar(carpeta: Path | None) -> None:
    """Se llama una vez, en el hilo principal, con la QApplication ya creada."""
    avisador = _Avisador()
    _AVISADORES[:] = [avisador]

    def contar(
        tipo: type[BaseException], valor: BaseException | None, traza: TracebackType | None
    ) -> None:
        if issubclass(tipo, KeyboardInterrupt):
            sys.__excepthook__(tipo, valor or tipo(), traza)
            return
        detalles = diagnostico.tachar_claves("".join(traceback.format_exception(tipo, valor, traza)))
        logging.getLogger(__name__).error("Fallo no capturado\n%s", detalles)
        anotar(detalles, carpeta)
        avisador.fallo.emit(diagnostico.tachar_claves(f"{tipo.__name__}: {valor}"), detalles)

    sys.excepthook = contar
    threading.excepthook = lambda a: contar(a.exc_type, a.exc_value, a.exc_traceback)
