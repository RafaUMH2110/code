"""
Galería de las figuras del PDF, para decidir cuáles se usan antes de convertir.

El motor puntúa las figuras y se queda con la mejor de cada página. Acierta casi
siempre, pero «casi» no sirve cuando la que sobra es la foto del pie de página y
la que falta es el esquema de al lado. Esta ventana enseña todas las candidatas
—su página, su tamaño y su puntuación— y deja hacer dos cosas:

- **Descartar** una figura: no se usará en ninguna diapositiva.
- **Elegir** cuál es la buena de una página, cuando hay varias.

Las dos decisiones viajan por la huella (el dHash que ya calcula el motor), no
por la posición, de modo que siguen valiendo si se vuelve a analizar el PDF.

Buscar las figuras de un PDF largo lleva su tiempo —hay que rasterizar cada
región—, así que la búsqueda va en su propio hilo, con barra de progreso y
botón de parar. La ventana se puede cerrar mientras busca.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

from PySide6.QtCore import QObject, QPoint, QRect, QSize, Qt, QThread, Signal, Slot
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

import estilo
from motor import pdf_a_pptx as nucleo

COLUMNAS = 3
ANCHO_MINIATURA = 300
ALTO_MINIATURA = 210


class Buscador(QObject):
    """Recorre el PDF buscando figuras, fuera del hilo de la interfaz."""

    progreso = Signal(int, int)
    terminado = Signal(list)
    fallo = Signal(str)

    def __init__(self, pdf: Path, contrasena: str | None, paginas: tuple[int, int] | None) -> None:
        super().__init__()
        self.pdf = pdf
        self.contrasena = contrasena
        self.paginas = paginas
        self._parar = False

    def parar(self) -> None:
        self._parar = True

    @Slot()
    def ejecutar(self) -> None:
        try:
            figuras = nucleo.catalogo_de_figuras(
                self.pdf,
                self.contrasena,
                self.paginas,
                progreso=lambda hechas, total: self.progreso.emit(hechas, total),
                cancelado=lambda: self._parar,
            )
        except nucleo.Cancelado:
            self.terminado.emit([])
        except Exception as exc:  # noqa: BLE001 - la galería nunca debe tumbar la app
            self.fallo.emit(str(exc))
        else:
            self.terminado.emit(figuras)


class Ficha(QFrame):
    """Una figura: su miniatura, sus datos y las dos decisiones sobre ella."""

    cambiada = Signal()

    def __init__(self, figura: Any, hay_hermanas: bool) -> None:
        super().__init__()
        self.figura = figura
        self.setFrameShape(QFrame.Shape.StyledPanel)

        caja = QVBoxLayout(self)
        caja.setSpacing(6)

        imagen = QLabel()
        imagen.setAlignment(Qt.AlignmentFlag.AlignCenter)
        imagen.setMinimumHeight(ALTO_MINIATURA)
        mapa = QImage.fromData(figura.datos)
        if not mapa.isNull():
            imagen.setPixmap(
                QPixmap.fromImage(mapa).scaled(
                    ANCHO_MINIATURA,
                    ALTO_MINIATURA,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        else:
            imagen.setText("(no se puede dibujar)")
            estilo.atenuar(imagen)
        caja.addWidget(imagen)

        datos = QLabel(
            f"<b>Página {figura.pagina}</b> · {figura.tipo} · "
            f"{figura.ancho}×{figura.alto} px · puntuación {figura.puntuacion:.0f}"
        )
        datos.setWordWrap(True)
        caja.addWidget(datos)

        if figura.rotulo:
            rotulo = QLabel(figura.rotulo)
            rotulo.setWordWrap(True)
            estilo.atenuar(rotulo)
            caja.addWidget(rotulo)

        # La preferida solo tiene sentido si su página tiene más de una.
        self.preferida = QRadioButton("Usar esta de la página")
        self.preferida.setAutoExclusive(False)  # la exclusión se lleva por página
        self.preferida.setVisible(hay_hermanas)
        self.preferida.toggled.connect(lambda: self.cambiada.emit())
        caja.addWidget(self.preferida)

        self.descartada = QCheckBox("Descartar")
        self.descartada.setToolTip("No se usará en ninguna diapositiva")
        self.descartada.toggled.connect(self._al_descartar)
        caja.addWidget(self.descartada)

    def _al_descartar(self, descartada: bool) -> None:
        if descartada and self.preferida.isChecked():
            self.preferida.setChecked(False)
        self.preferida.setEnabled(not descartada)
        self.cambiada.emit()


class DialogoGaleria(QDialog):
    """Todas las figuras del PDF, para descartar y elegir antes de convertir."""

    def __init__(
        self,
        padre: QWidget | None,
        pdf: Path,
        contrasena: str | None = None,
        paginas: tuple[int, int] | None = None,
        excluidas: set[int] | None = None,
        elegidas: dict[int, int] | None = None,
    ) -> None:
        super().__init__(padre)
        self.setWindowTitle("Figuras del PDF")
        self.pdf = pdf
        self.contrasena = contrasena
        self.paginas = paginas
        self.excluidas_previas = set(excluidas or ())
        self.elegidas_previas = dict(elegidas or {})
        self.fichas: list[Ficha] = []
        self.hilo: QThread | None = None
        self.buscador: Buscador | None = None

        self._construir()
        self.resize(1060, 740)
        self._buscar()

    # ── Interfaz ────────────────────────────────────────────────────────────

    def _construir(self) -> None:
        caja = QVBoxLayout(self)

        self.estado = QLabel("Buscando figuras en el PDF…")
        self.estado.setWordWrap(True)
        caja.addWidget(self.estado)

        self.barra = QProgressBar()
        self.barra.setFormat("%p% · página %v de %m")
        caja.addWidget(self.barra)

        self.rejilla_widget = QWidget()
        self.rejilla = QGridLayout(self.rejilla_widget)
        self.rejilla.setSpacing(12)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(self.rejilla_widget)
        caja.addWidget(area, 1)

        pie = QHBoxLayout()
        self.boton_parar = QPushButton("Parar la búsqueda")
        self.boton_parar.clicked.connect(self._parar)
        pie.addWidget(self.boton_parar)
        self.boton_todas = QPushButton("Descartar todas")
        self.boton_todas.setAutoDefault(False)
        self.boton_todas.setToolTip(
            "Marca todas las figuras como descartadas: la presentación no\n"
            "llevará ninguna imagen del PDF."
        )
        self.boton_todas.clicked.connect(self._descartar_todas)
        pie.addWidget(self.boton_todas)
        self.boton_ninguna = QPushButton("No descartar ninguna")
        self.boton_ninguna.setAutoDefault(False)
        self.boton_ninguna.clicked.connect(self._no_descartar_ninguna)
        pie.addWidget(self.boton_ninguna)
        pie.addStretch(1)
        caja.addLayout(pie)

        botones = QDialogButtonBox()
        self.boton_aplicar = botones.addButton(
            "Usar esta selección", QDialogButtonBox.ButtonRole.AcceptRole
        )
        botones.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        caja.addWidget(botones)

    # ── Búsqueda ────────────────────────────────────────────────────────────

    def _buscar(self) -> None:
        self.hilo = QThread(self)
        self.buscador = Buscador(self.pdf, self.contrasena, self.paginas)
        self.buscador.moveToThread(self.hilo)
        self.hilo.started.connect(self.buscador.ejecutar)
        self.buscador.progreso.connect(self._al_avanzar)
        self.buscador.terminado.connect(self._al_encontrar)
        self.buscador.fallo.connect(self._al_fallar)
        self.buscador.terminado.connect(self.hilo.quit)
        self.buscador.fallo.connect(self.hilo.quit)
        self.hilo.start()

    def _parar(self) -> None:
        if self.buscador is not None:
            self.buscador.parar()
            self.estado.setText("Parando…")

    @Slot(int, int)
    def _al_avanzar(self, hechas: int, total: int) -> None:
        self.barra.setMaximum(total)
        self.barra.setValue(hechas)

    @Slot(str)
    def _al_fallar(self, mensaje: str) -> None:
        self.barra.setVisible(False)
        self.boton_parar.setEnabled(False)
        self.estado.setText(f"No he podido buscar las figuras: {mensaje}")
        estilo.pintar(self.estado, estilo.color("error", self))

    @Slot(list)
    def _al_encontrar(self, figuras: list) -> None:
        self.barra.setVisible(False)
        self.boton_parar.setEnabled(False)
        if not figuras:
            self.estado.setText(
                "No se ha detectado ninguna figura aprovechable en este PDF. "
                "Con PyMuPDF instalado (pip install pymupdf) también se reconocen "
                "los esquemas vectoriales."
            )
            return
        self._poblar(figuras)

    def _poblar(self, figuras: list) -> None:
        por_pagina: dict[int, int] = {}
        for figura in figuras:
            por_pagina[figura.pagina] = por_pagina.get(figura.pagina, 0) + 1

        for posicion, figura in enumerate(figuras):
            ficha = Ficha(figura, hay_hermanas=por_pagina[figura.pagina] > 1)
            ficha.descartada.setChecked(
                any(nucleo.misma_figura(figura.huella, fuera) for fuera in self.excluidas_previas)
            )
            elegida = self.elegidas_previas.get(figura.pagina)
            if elegida and nucleo.misma_figura(figura.huella, elegida):
                ficha.preferida.setChecked(True)
            ficha.cambiada.connect(self._al_cambiar)
            self.rejilla.addWidget(ficha, posicion // COLUMNAS, posicion % COLUMNAS)
            self.fichas.append(ficha)
        self.rejilla.setRowStretch(self.rejilla.rowCount(), 1)
        self._al_cambiar()

    # ── Decisiones ──────────────────────────────────────────────────────────

    def _al_cambiar(self, *_) -> None:
        """Mantiene una sola preferida por página y actualiza el recuento."""
        emisor = self.sender()
        if isinstance(emisor, Ficha) and emisor.preferida.isChecked():
            for ficha in self.fichas:
                if ficha is not emisor and ficha.figura.pagina == emisor.figura.pagina:
                    ficha.preferida.setChecked(False)

        descartadas = sum(1 for f in self.fichas if f.descartada.isChecked())
        paginas = len({f.figura.pagina for f in self.fichas})
        trozos = [f"{len(self.fichas)} figura(s) en {paginas} página(s)"]
        if descartadas:
            trozos.append(f"{descartadas} descartada(s)")
        elegidas = sum(1 for f in self.fichas if f.preferida.isChecked())
        if elegidas:
            trozos.append(f"{elegidas} elegida(s) a mano")
        self.estado.setText(" · ".join(trozos))

    def _descartar_todas(self) -> None:
        for ficha in self.fichas:
            ficha.descartada.setChecked(True)

    def _no_descartar_ninguna(self) -> None:
        for ficha in self.fichas:
            ficha.descartada.setChecked(False)

    # ── Resultado ───────────────────────────────────────────────────────────

    def excluidas(self) -> set[int]:
        """Huellas de las figuras descartadas."""
        return {f.figura.huella for f in self.fichas if f.descartada.isChecked()}

    def elegidas(self) -> dict[int, int]:
        """Para cada página con una figura elegida a mano, su huella."""
        return {
            f.figura.pagina: f.figura.huella for f in self.fichas if f.preferida.isChecked()
        }

    def closeEvent(self, evento) -> None:  # noqa: N802 - nombre de Qt
        self._parar()
        if self.hilo is not None:
            self.hilo.quit()
            self.hilo.wait(3000)
        super().closeEvent(evento)


class DialogoElegirFigura(QDialog):
    """Las figuras de una página, para elegir cuál lleva una diapositiva."""

    def __init__(
        self, padre: QWidget | None, pdf: Path, pagina: int, contrasena: str | None, actual: int = 0
    ) -> None:
        super().__init__(padre)
        self.setWindowTitle(f"Figura de la página {pagina}")
        self.elegida = actual
        self.figuras = nucleo.figuras_de_pagina(pdf, pagina, contrasena)

        caja = QVBoxLayout(self)
        if not self.figuras:
            caja.addWidget(QLabel(f"No hay ninguna figura aprovechable en la página {pagina}."))
        else:
            caja.addWidget(QLabel("Elige cuál va en esta diapositiva:"))
            self.botones: list[QRadioButton] = []
            rejilla_widget = QWidget()
            rejilla = QGridLayout(rejilla_widget)
            for posicion, figura in enumerate(self.figuras):
                ficha = Ficha(figura, hay_hermanas=False)
                ficha.descartada.setVisible(False)
                boton = QRadioButton("Esta")
                boton.setChecked(
                    nucleo.misma_figura(figura.huella, actual) if actual else posicion == 0
                )
                cast(QVBoxLayout, ficha.layout()).addWidget(boton)
                self.botones.append(boton)
                rejilla.addWidget(ficha, posicion // 2, posicion % 2)
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setWidget(rejilla_widget)
            caja.addWidget(area, 1)

        botones = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        botones.accepted.connect(self._aceptar)
        botones.rejected.connect(self.reject)
        caja.addWidget(botones)
        self.resize(760, 560 if self.figuras else 160)

    def _aceptar(self) -> None:
        for boton, figura in zip(getattr(self, "botones", []), self.figuras, strict=False):
            if boton.isChecked():
                self.elegida = figura.huella
                break
        self.accept()

    def sizeHint(self) -> QSize:  # noqa: N802 - nombre de Qt
        return QSize(760, 560 if self.figuras else 160)


class LienzoRecorte(QLabel):
    """
    La figura, para marcar encima el trozo que interesa arrastrando el ratón.

    El recorte se guarda en proporciones de 0 a 1, no en píxeles de la
    miniatura: así vale igual si la figura se vuelve a extraer a otra
    resolución, que es lo que pasa al reabrir un guion guardado.
    """

    cambiado = Signal()

    def __init__(self, mapa: QPixmap) -> None:
        super().__init__()
        self.mapa = mapa
        self.setPixmap(mapa)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedSize(mapa.size())
        self.setCursor(Qt.CursorShape.CrossCursor)
        self._desde: QPoint | None = None
        self._hasta: QPoint | None = None

    # ── Ratón ───────────────────────────────────────────────────────────────

    def mousePressEvent(self, evento) -> None:  # noqa: N802 - nombre de Qt
        self._desde = evento.position().toPoint()
        self._hasta = self._desde
        self.update()

    def mouseMoveEvent(self, evento) -> None:  # noqa: N802 - nombre de Qt
        if self._desde is not None:
            self._hasta = evento.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, evento) -> None:  # noqa: N802 - nombre de Qt
        if self._desde is not None:
            self._hasta = evento.position().toPoint()
            self.update()
            self.cambiado.emit()

    # ── Dibujo ──────────────────────────────────────────────────────────────

    def paintEvent(self, evento) -> None:  # noqa: N802 - nombre de Qt
        super().paintEvent(evento)
        marco = self._marco()
        if marco is None:
            return
        pintor = QPainter(self)
        try:
            # Lo de fuera, velado: se ve de un vistazo qué se queda y qué se va.
            velo = QColor(0, 0, 0, 110)
            for trozo in (
                QRect(0, 0, self.width(), marco.top()),
                QRect(0, marco.bottom() + 1, self.width(), self.height() - marco.bottom()),
                QRect(0, marco.top(), marco.left(), marco.height()),
                QRect(marco.right() + 1, marco.top(), self.width() - marco.right(), marco.height()),
            ):
                pintor.fillRect(trozo, velo)
            # Doble línea, clara sobre oscura: un borde de un solo color desaparece
            # contra una figura blanca o contra el velo, según dónde caiga.
            pintor.setPen(QPen(QColor(0, 0, 0, 200), 3))
            pintor.drawRect(marco)
            pintor.setPen(QPen(QColor(255, 255, 255), 1))
            pintor.drawRect(marco)
        finally:
            pintor.end()

    def _marco(self) -> QRect | None:
        if self._desde is None or self._hasta is None:
            return None
        marco = QRect(self._desde, self._hasta).normalized()
        return marco.intersected(QRect(0, 0, self.width(), self.height()))

    # ── Resultado ───────────────────────────────────────────────────────────

    def recorte(self) -> list[float]:
        """El trozo marcado, en proporciones de 0 a 1. Vacío si no hay nada."""
        marco = self._marco()
        if marco is None or marco.width() < 8 or marco.height() < 8:
            return []
        ancho, alto = float(self.width()), float(self.height())
        return [
            marco.left() / ancho,
            marco.top() / alto,
            marco.right() / ancho,
            marco.bottom() / alto,
        ]

    def poner(self, recorte: list[float]) -> None:
        """Dibuja un recorte que ya venía puesto."""
        if len(recorte) != 4:
            self.limpiar()
            return
        x0, y0, x1, y1 = recorte
        self._desde = QPoint(round(x0 * self.width()), round(y0 * self.height()))
        self._hasta = QPoint(round(x1 * self.width()), round(y1 * self.height()))
        self.update()

    def limpiar(self) -> None:
        self._desde = self._hasta = None
        self.update()
        self.cambiado.emit()


class DialogoRecorte(QDialog):
    """Recorta a mano la figura de una diapositiva."""

    ANCHO = 760
    ALTO = 520

    def __init__(self, padre: QWidget | None, datos: bytes, recorte: list[float] | None = None) -> None:
        super().__init__(padre)
        self.setWindowTitle("Recortar la figura")

        imagen = QImage.fromData(datos)
        mapa = QPixmap.fromImage(imagen).scaled(
            self.ANCHO,
            self.ALTO,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )

        caja = QVBoxLayout(self)
        caja.addWidget(
            QLabel("Arrastra sobre la figura para quedarte solo con ese trozo.")
        )

        self.lienzo = LienzoRecorte(mapa)
        self.lienzo.cambiado.connect(self._al_cambiar)
        centrado = QHBoxLayout()
        centrado.addStretch(1)
        centrado.addWidget(self.lienzo)
        centrado.addStretch(1)
        caja.addLayout(centrado, 1)

        self.estado = QLabel()
        estilo.atenuar(self.estado)
        caja.addWidget(self.estado)

        fila = QHBoxLayout()
        boton_todo = QPushButton("Sin recorte")
        boton_todo.setAutoDefault(False)
        boton_todo.setToolTip("Devuelve la figura entera")
        boton_todo.clicked.connect(self.lienzo.limpiar)
        fila.addWidget(boton_todo)
        fila.addStretch(1)
        caja.addLayout(fila)

        botones = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        botones.button(QDialogButtonBox.StandardButton.Ok).setText("Aceptar")
        botones.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        caja.addWidget(botones)

        if recorte:
            self.lienzo.poner(list(recorte))
        self._al_cambiar()

    def _al_cambiar(self) -> None:
        recorte = self.lienzo.recorte()
        if not recorte:
            self.estado.setText("Sin recorte: se usa la figura entera.")
            return
        x0, y0, x1, y1 = recorte
        self.estado.setText(
            f"Te quedas con el {round((x1 - x0) * 100)} % del ancho y el "
            f"{round((y1 - y0) * 100)} % del alto."
        )

    def recorte(self) -> list[float]:
        return self.lienzo.recorte()
