"""
Diapositivas dibujadas por LibreOffice a partir del .pptx (solo en Linux).

LibreOffice convierte la presentación a PDF y PyMuPDF dibuja cada página. Es
opcional: sin LibreOffice o sin PyMuPDF, el visor se queda con la vista
aproximada. La conversión va en un proceso aparte para no parar la ventana.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QTimer, QUrl, Signal

ANCHO_PX = 1280
PLAZO_MS = 180_000


def buscar_soffice() -> str | None:
    """Ruta de LibreOffice, o None si no está o no estamos en Linux."""
    if not sys.platform.startswith("linux"):
        return None
    return shutil.which("soffice") or shutil.which("libreoffice")


def disponible() -> str | None:
    """Como `buscar_soffice`, pero exige además PyMuPDF para dibujar las páginas."""
    soffice = buscar_soffice()
    if soffice is None:
        return None
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        return None
    return soffice


def dibujar_paginas(pdf: Path, ancho: int = ANCHO_PX) -> list[bytes]:
    """Cada página del PDF como PNG de `ancho` píxeles."""
    import pymupdf

    with pymupdf.open(pdf) as documento:
        return [
            pagina.get_pixmap(matrix=pymupdf.Matrix(ancho / pagina.rect.width, ancho / pagina.rect.width),
                              alpha=False).tobytes("png")
            for pagina in documento
        ]


class Renderizador(QObject):
    """Convierte un .pptx en imágenes. Emite `listo` o `fallo`, una sola vez."""

    listo = Signal(list)  # un PNG (bytes) por diapositiva
    fallo = Signal(str)

    def __init__(self, soffice: str, pptx: Path, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.soffice = soffice
        self.pptx = Path(pptx).resolve()
        self._temporal: tempfile.TemporaryDirectory[str] | None = None
        self._acabado = False
        self.proceso = QProcess(self)
        self.proceso.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.proceso.finished.connect(self._al_terminar)
        self.proceso.errorOccurred.connect(self._al_fallar)
        self._plazo = QTimer(self)
        self._plazo.setSingleShot(True)
        self._plazo.timeout.connect(lambda: self._abandonar("LibreOffice tarda demasiado."))

    def empezar(self) -> None:
        self._temporal = tempfile.TemporaryDirectory(prefix="pdf2pptxmulti-vista-")
        carpeta = Path(self._temporal.name)
        # Perfil propio: con LibreOffice ya abierto, el del usuario está ocupado
        # y la conversión terminaría sin hacer nada.
        perfil = QUrl.fromLocalFile(str(carpeta / "perfil")).toString()
        self._plazo.start(PLAZO_MS)
        self.proceso.start(self.soffice, [
            f"-env:UserInstallation={perfil}", "--headless", "--norestore",
            "--convert-to", "pdf", "--outdir", str(carpeta), str(self.pptx),
        ])

    def cancelar(self) -> None:
        """Para la conversión sin avisar a nadie (se cierra el visor)."""
        self._acabado = True
        self._plazo.stop()
        if self.proceso.state() != QProcess.ProcessState.NotRunning:
            self.proceso.kill()
            self.proceso.waitForFinished(3000)
        self._limpiar()

    def _al_terminar(self, codigo: int, _estado: object = None) -> None:
        if self._acabado or self._temporal is None:
            return
        pdf = Path(self._temporal.name) / f"{self.pptx.stem}.pdf"
        if codigo != 0 or not pdf.is_file():
            salida = bytes(self.proceso.readAll().data()).decode("utf-8", "replace").strip()
            self._abandonar(salida[-300:] or "LibreOffice no ha generado el PDF.")
            return
        try:
            paginas = dibujar_paginas(pdf)
        except Exception as exc:  # noqa: BLE001 - se enseña y queda la vista aproximada
            self._abandonar(f"No se ha podido leer el PDF de LibreOffice: {exc}")
            return
        self._acabado = True
        self._plazo.stop()
        self._limpiar()
        self.listo.emit(paginas)

    def _al_fallar(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            self._abandonar("No se ha podido arrancar LibreOffice.")

    def _abandonar(self, motivo: str) -> None:
        if self._acabado:
            return
        self.cancelar()
        self.fallo.emit(motivo)

    def _limpiar(self) -> None:
        if self._temporal is not None:
            self._temporal.cleanup()
            self._temporal = None
