"""
Ventana de ayuda: enseña los manuales en Markdown sin salir de la aplicación.

Qt dibuja el Markdown (`QTextDocument.setMarkdown`), pero no crea los destinos de
los enlaces internos: aquí se recorren los títulos para montar el índice lateral y
para que `[texto](#apartado)` salte como en GitHub.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path
from urllib.parse import unquote

from PySide6.QtCore import QEvent, QModelIndex, QObject, QPersistentModelIndex, QSize, Qt, QUrl
from PySide6.QtGui import (
    QDesktopServices,
    QFont,
    QKeySequence,
    QShortcut,
    QTextCursor,
    QTextDocument,
    QTextFrame,
    QTextTable,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSplitter,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTextBrowser,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

LETRA_MINIMA = 9
LETRA_MAXIMA = 24

# Aire alrededor de los títulos del texto, por nivel: (encima, debajo), en píxeles.
MARGENES_DE_TITULO = {2: (34, 16), 3: (24, 10), 4: (16, 8)}
# Y en el índice: lo que se añade al alto de un apartado y de un subapartado.
AIRE_APARTADO = 20
# Entre una tabla y lo que la rodea: Qt no aplica el margen de debajo del título anterior.
AIRE_TABLA = 14
AIRE_SUBAPARTADO = 8


def ancla(titulo: str) -> str:
    """El nombre de un apartado como lo forma GitHub: «2.1 Qué hace» → «21-qué-hace»."""
    limpio = re.sub(r"[^\w\- ]", "", titulo.strip().lower())
    return limpio.replace(" ", "-")


class _TitulosEnVariasLineas(QStyledItemDelegate):
    """
    Da a cada título del índice el alto que necesita al ancho que haya.

    `setWordWrap` solo no basta: Qt calcula el alto como si fuera una línea y
    corta el resto con «…».
    """

    def __init__(self, arbol: QTreeWidget) -> None:
        super().__init__(arbol)
        self.arbol = arbol

    def sizeHint(
        self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex
    ) -> QSize:
        sangrias, padre = 1, index.parent()
        while padre.isValid():
            sangrias, padre = sangrias + 1, padre.parent()
        ancho = max(80, self.arbol.viewport().width() - sangrias * self.arbol.indentation())
        propia = QStyleOptionViewItem(option)
        self.initStyleOption(propia, index)  # con la negrita de los apartados
        caja = propia.fontMetrics.boundingRect(
            0, 0, ancho - 12, 10_000, Qt.TextFlag.TextWordWrap, str(index.data())
        )
        aire = AIRE_SUBAPARTADO if index.parent().isValid() else AIRE_APARTADO
        return QSize(ancho, caja.height() + aire)


class VisorAyuda(QDialog):
    """Manual con índice, búsqueda, tamaño de letra y vuelta atrás."""

    def __init__(self, padre: QWidget | None, carpetas: Sequence[Path], ajustes=None) -> None:
        super().__init__(padre)
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        self.carpetas = [Path(c) for c in carpetas]
        self.ajustes = ajustes
        self.ruta: Path | None = None
        self.anclas: dict[str, int] = {}  # nombre del apartado → número de bloque
        self._atras: list[tuple[Path, int]] = []

        caja = QVBoxLayout(self)
        barra = QHBoxLayout()
        self.boton_atras = self._boton("← Atrás", "Volver a donde estabas", self.volver)
        self.boton_atras.setEnabled(False)
        barra.addWidget(self.boton_atras)
        self.buscador = QLineEdit()
        self.buscador.setPlaceholderText("Buscar en este manual…")
        self.buscador.setClearButtonEnabled(True)
        self.buscador.returnPressed.connect(self.buscar)
        barra.addWidget(self.buscador, 1)
        barra.addWidget(self._boton("Anterior", "Coincidencia anterior", lambda: self.buscar(True)))
        barra.addWidget(self._boton("Siguiente", "Coincidencia siguiente", self.buscar))
        self.aviso = QLabel()
        barra.addWidget(self.aviso)
        barra.addSpacing(16)
        barra.addWidget(self._boton("A−", "Letra más pequeña", lambda: self.cambiar_letra(-1)))
        barra.addWidget(self._boton("A+", "Letra más grande", lambda: self.cambiar_letra(1)))
        caja.addLayout(barra)

        self.indice = QTreeWidget()
        self.indice.setHeaderHidden(True)
        # Los títulos largos pasan de línea en vez de quedarse cortados con «…».
        self.indice.setWordWrap(True)
        self.indice.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.indice.setUniformRowHeights(False)
        self.indice.setItemDelegate(_TitulosEnVariasLineas(self.indice))
        self.indice.viewport().installEventFilter(self)  # al cambiar de ancho, otro alto
        self.indice.setAccessibleName("Índice del manual")
        self.indice.itemClicked.connect(lambda item, _columna: self._ir_desde_indice(item))
        self.indice.itemActivated.connect(lambda item, _columna: self._ir_desde_indice(item))

        self.texto = QTextBrowser()
        self.texto.setOpenLinks(False)  # los enlaces se resuelven aquí
        self.texto.anchorClicked.connect(self.seguir)
        self.texto.setAccessibleName("Texto del manual")

        division = QSplitter(Qt.Orientation.Horizontal)
        division.addWidget(self.indice)
        division.addWidget(self.texto)
        division.setStretchFactor(1, 1)
        division.setChildrenCollapsible(False)
        division.setSizes([320, 700])
        caja.addWidget(division, 1)

        QShortcut(QKeySequence.StandardKey.Find, self, self._enfocar_busqueda)
        QShortcut(QKeySequence.StandardKey.ZoomIn, self, lambda: self.cambiar_letra(1))
        QShortcut(QKeySequence.StandardKey.ZoomOut, self, lambda: self.cambiar_letra(-1))
        self._poner_letra(self._letra_guardada())

        pantalla = QApplication.primaryScreen()
        if pantalla is not None:
            zona = pantalla.availableGeometry()
            self.resize(min(1050, zona.width() - 60), min(850, zona.height() - 60))

    def eventFilter(self, objeto: QObject, evento: QEvent) -> bool:
        if evento.type() == QEvent.Type.Resize and objeto is self.indice.viewport():
            self.indice.scheduleDelayedItemsLayout()
        return super().eventFilter(objeto, evento)

    @staticmethod
    def _boton(texto: str, ayuda: str, accion) -> QPushButton:
        boton = QPushButton(texto)
        boton.setToolTip(ayuda)
        boton.setAutoDefault(False)  # Intro en el buscador no debe pulsar otro botón
        boton.clicked.connect(lambda _marcado=False: accion())
        return boton

    # ── Abrir y moverse ─────────────────────────────────────────────────────

    def abrir(self, ruta: Path, apartado: str = "", recordar: bool = True) -> bool:
        """Carga un manual y, si se pide, salta a un apartado. False si no se puede leer."""
        try:
            markdown = Path(ruta).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return False
        if recordar:
            self._recordar()
        self.ruta = Path(ruta)
        # Sin HTML: un «<nombre>» suelto en el texto se enseña, no se interpreta.
        documento = self.texto.document()
        documento.setMarkdown(
            markdown,
            QTextDocument.MarkdownFeature.MarkdownDialectGitHub
            | QTextDocument.MarkdownFeature.MarkdownNoHTML,
        )
        self._dar_forma_a_las_tablas(documento.rootFrame())
        self._partir_lineas_de_codigo(documento)
        self._separar_titulos(documento)
        self._montar_indice()
        # Al cargar, el cursor queda al final: sin esto el manual se abre por abajo.
        self.texto.moveCursor(QTextCursor.MoveOperation.Start)
        self.texto.verticalScrollBar().setValue(0)
        self.aviso.clear()
        self.setWindowTitle(f"Ayuda · {self.indice_titulo or self.ruta.name}")
        if apartado:
            self.ir_a(apartado)
        return True

    def ir_a(self, apartado: str) -> bool:
        numero = self.anclas.get(apartado)
        if numero is None:
            return False
        bloque = self.texto.document().findBlockByNumber(numero)
        self.texto.setTextCursor(QTextCursor(bloque))
        arriba = self.texto.document().documentLayout().blockBoundingRect(bloque).top()
        self.texto.verticalScrollBar().setValue(int(arriba))
        return True

    def seguir(self, url: QUrl) -> None:
        """Un enlace pulsado: apartado de este manual, otro manual o una web."""
        if url.scheme() in ("http", "https", "mailto"):
            QDesktopServices.openUrl(url)
            return
        destino, _, apartado = unquote(url.toString()).partition("#")
        if not destino:
            self._recordar()
            self.ir_a(apartado)
            return
        ruta = self._localizar(destino)
        if ruta is None or ruta.suffix.lower() != ".md" or not self.abrir(ruta, apartado):
            self.aviso.setText(f"«{Path(destino).name}» no va incluido en la ayuda")

    def volver(self) -> None:
        if not self._atras:
            return
        ruta, posicion = self._atras.pop()
        if ruta != self.ruta:
            self.abrir(ruta, recordar=False)
        self.texto.verticalScrollBar().setValue(posicion)
        self.boton_atras.setEnabled(bool(self._atras))

    def _recordar(self) -> None:
        if self.ruta is not None:
            self._atras.append((self.ruta, self.texto.verticalScrollBar().value()))
            self.boton_atras.setEnabled(True)

    def _localizar(self, destino: str) -> Path | None:
        """
        El fichero al que apunta un enlace relativo.

        En el repositorio vale la ruta tal cual. Empaquetada la app, los manuales
        quedan juntos: se busca por el nombre, salvo «MANUAL.md», que desde otra
        carpeta es otro manual (el de la línea de órdenes).
        """
        candidatas = []
        if self.ruta is not None:
            candidatas.append(self.ruta.parent / destino)
        candidatas += [carpeta / destino for carpeta in self.carpetas]
        nombre = Path(destino).name
        if nombre != "MANUAL.md":
            candidatas += [carpeta / nombre for carpeta in self.carpetas]
        return next((c.resolve() for c in candidatas if c.is_file()), None)

    # ── Índice y presentación ───────────────────────────────────────────────

    def _montar_indice(self) -> None:
        self.indice.clear()
        self.anclas = {}
        self.indice_titulo = ""
        padres: list[tuple[int, QTreeWidgetItem]] = []
        repetidos: dict[str, int] = {}
        bloque = self.texto.document().begin()
        while bloque.isValid():
            nivel = bloque.blockFormat().headingLevel()
            if nivel:
                titulo = bloque.text().strip()
                nombre = ancla(titulo)
                veces = repetidos.get(nombre, 0)
                repetidos[nombre] = veces + 1
                if veces:
                    nombre = f"{nombre}-{veces}"
                self.anclas[nombre] = bloque.blockNumber()
                if nivel == 1:
                    self.indice_titulo = self.indice_titulo or titulo
                elif nivel <= 3:
                    item = QTreeWidgetItem([titulo])
                    item.setData(0, Qt.ItemDataRole.UserRole, nombre)
                    item.setToolTip(0, titulo)
                    while padres and padres[-1][0] >= nivel:
                        padres.pop()
                    if padres:
                        padres[-1][1].addChild(item)
                    else:
                        negrita = QFont(self.indice.font())
                        negrita.setBold(True)
                        item.setFont(0, negrita)
                        self.indice.addTopLevelItem(item)
                    padres.append((nivel, item))
            bloque = bloque.next()
        self.indice.expandAll()

    def _ir_desde_indice(self, item: QTreeWidgetItem) -> None:
        self.ir_a(str(item.data(0, Qt.ItemDataRole.UserRole)))

    def _dar_forma_a_las_tablas(self, marco: QTextFrame) -> None:
        """Con borde fino y aire en las celdas: de fábrica salen apretadas."""
        for hijo in marco.childFrames():
            if isinstance(hijo, QTextTable):
                formato = hijo.format()
                formato.setCellPadding(6)
                formato.setCellSpacing(0)
                formato.setBorder(1)
                formato.setBorderCollapse(True)
                formato.setTopMargin(AIRE_TABLA)
                formato.setBottomMargin(AIRE_TABLA)
                hijo.setFormat(formato)
            self._dar_forma_a_las_tablas(hijo)

    @staticmethod
    def _partir_lineas_de_codigo(documento: QTextDocument) -> None:
        """Que una orden larga pase de línea en vez de obligar a desplazar en horizontal."""
        bloque = documento.begin()
        while bloque.isValid():
            formato = bloque.blockFormat()
            if formato.nonBreakableLines():
                formato.setNonBreakableLines(False)
                QTextCursor(bloque).setBlockFormat(formato)
            bloque = bloque.next()

    @staticmethod
    def _separar_titulos(documento: QTextDocument) -> None:
        """Que se vea dónde acaba un apartado y empieza el siguiente o su subapartado."""
        bloque = documento.begin()
        while bloque.isValid():
            formato = bloque.blockFormat()
            margenes = MARGENES_DE_TITULO.get(formato.headingLevel())
            if margenes:
                formato.setTopMargin(margenes[0])
                formato.setBottomMargin(margenes[1])
                QTextCursor(bloque).setBlockFormat(formato)
            bloque = bloque.next()

    # ── Búsqueda y letra ────────────────────────────────────────────────────

    def _enfocar_busqueda(self) -> None:
        self.buscador.setFocus()
        self.buscador.selectAll()

    def buscar(self, hacia_atras: bool = False) -> bool:
        """Siguiente (o anterior) coincidencia; al llegar al final, da la vuelta."""
        buscado = self.buscador.text().strip()
        self.aviso.clear()
        if not buscado:
            return False
        modo = QTextDocument.FindFlag.FindBackward if hacia_atras else QTextDocument.FindFlag(0)
        if self.texto.find(buscado, modo):
            return True
        cursor = self.texto.textCursor()
        cursor.movePosition(
            QTextCursor.MoveOperation.End if hacia_atras else QTextCursor.MoveOperation.Start
        )
        self.texto.setTextCursor(cursor)
        if self.texto.find(buscado, modo):
            return True
        self.aviso.setText("No está en este manual")
        return False

    def _letra_guardada(self) -> int:
        guardada = int(self.ajustes.obtener("letra_ayuda") or 0) if self.ajustes else 0
        return guardada or max(11, QApplication.font().pointSize() + 1)

    def _poner_letra(self, puntos: int) -> None:
        self._puntos = max(LETRA_MINIMA, min(LETRA_MAXIMA, puntos))
        fuente = QFont(self.texto.font())
        fuente.setPointSize(self._puntos)
        self.texto.setFont(fuente)
        self.texto.document().setDefaultFont(fuente)

    def cambiar_letra(self, pasos: int) -> None:
        self._poner_letra(self._puntos + pasos)
        if self.ajustes:
            self.ajustes.fijar("letra_ayuda", self._puntos)
