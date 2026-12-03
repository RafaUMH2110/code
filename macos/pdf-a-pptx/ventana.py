"""
Ventana principal: formulario de parámetros, registro y menús.

La ventana no sabe convertir nada: recoge los parámetros, se los pasa a un
`Trabajador` en otro hilo y va enseñando lo que este le cuenta por señales.
"""

from __future__ import annotations

import platform
import subprocess
from pathlib import Path
from typing import Any

from PySide6.QtCore import QThread, QUrl, Qt, Slot
from PySide6.QtGui import QAction, QActionGroup, QColor, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

import ajustes as aj
from dialogos import DialogoNuevaPlantilla, DialogoPreferencias, mostrar_acerca_de
from motor import MODELOS, ErrorDeUso, analizar_pdf, plantillas_disponibles
from motor import pdf_a_pptx as nucleo
from trabajador import Peticion, Trabajador

VERSION = "1.0.0"
SIN_PLANTILLA = "(la incorporada)"
MODOS = {
    "auto": "auto · decide el programa",
    "documento": "documento · el modelo ve las figuras",
    "texto": "texto · solo el texto, más barato",
}


class Ventana(QMainWindow):
    """Ventana única de la app."""

    def __init__(self, ajustes: aj.Ajustes, carpeta_app: Path) -> None:
        super().__init__()
        self.ajustes = ajustes
        self.carpeta_app = carpeta_app
        self.hilo: QThread | None = None
        self.trabajador: Trabajador | None = None
        self.ultima_salida: Path | None = None
        self.color_elegido = ""

        self.setWindowTitle("PDF a PPTX")
        self.setMinimumSize(980, 680)
        self.setAcceptDrops(True)

        self._construir_interfaz()
        self._crear_menus()
        self._cargar_valores()
        self.recargar_plantillas()
        self._actualizar_estado_clave()

    # ╔═══════════════════════════════════════════════════════════════════════╗
    # ║ Interfaz                                                             ║
    # ╚═══════════════════════════════════════════════════════════════════════╝

    def _construir_interfaz(self) -> None:
        division = QSplitter(Qt.Orientation.Horizontal)
        division.addWidget(self._panel_parametros())
        division.addWidget(self._panel_trabajo())
        division.setStretchFactor(0, 3)
        division.setStretchFactor(1, 4)
        division.setSizes([460, 520])
        self.setCentralWidget(division)
        self.statusBar().showMessage("Listo")

    def _panel_parametros(self) -> QWidget:
        """Columna izquierda: todo lo configurable, en un área con barra."""
        contenido = QWidget()
        caja = QVBoxLayout(contenido)
        caja.setSpacing(12)

        # ── Entrada ─────────────────────────────────────────────────────────
        grupo = QGroupBox("PDF de entrada")
        formulario = QFormLayout(grupo)
        self.campo_pdf = QLineEdit()
        self.campo_pdf.setPlaceholderText("Arrastra aquí un PDF o pulsa «Elegir…»")
        self.campo_pdf.editingFinished.connect(self._al_cambiar_pdf)
        boton_pdf = QPushButton("Elegir…")
        boton_pdf.clicked.connect(self.abrir_pdf)
        fila = QHBoxLayout()
        fila.addWidget(self.campo_pdf, 1)
        fila.addWidget(boton_pdf)
        formulario.addRow("Fichero:", fila)

        self.info_pdf = QLabel("—")
        self.info_pdf.setStyleSheet("color: palette(mid);")
        self.info_pdf.setWordWrap(True)
        formulario.addRow("", self.info_pdf)

        self.campo_paginas = QLineEdit()
        self.campo_paginas.setPlaceholderText("todas · por ejemplo 8-30")
        formulario.addRow("Páginas:", self.campo_paginas)

        self.campo_contrasena = QLineEdit()
        self.campo_contrasena.setEchoMode(QLineEdit.EchoMode.Password)
        self.campo_contrasena.setPlaceholderText("solo si el PDF está protegido")
        formulario.addRow("Contraseña:", self.campo_contrasena)
        caja.addWidget(grupo)

        # ── Salida ──────────────────────────────────────────────────────────
        grupo = QGroupBox("Dónde se guarda")
        formulario = QFormLayout(grupo)
        self.campo_carpeta = QLineEdit()
        boton_carpeta = QPushButton("Elegir…")
        boton_carpeta.clicked.connect(self._elegir_carpeta_salida)
        fila = QHBoxLayout()
        fila.addWidget(self.campo_carpeta, 1)
        fila.addWidget(boton_carpeta)
        formulario.addRow("Carpeta:", fila)

        self.campo_nombre = QLineEdit()
        self.campo_nombre.setPlaceholderText("se toma del PDF")
        formulario.addRow("Nombre:", self.campo_nombre)

        self.casilla_guion = QCheckBox("Guardar también el guion en JSON")
        formulario.addRow(self.casilla_guion)
        caja.addWidget(grupo)

        # ── Diseño ──────────────────────────────────────────────────────────
        grupo = QGroupBox("Diseño")
        formulario = QFormLayout(grupo)
        self.combo_plantilla = QComboBox()
        self.combo_plantilla.setMinimumWidth(220)
        boton_plantilla = QPushButton("Crear desde .pptx…")
        boton_plantilla.clicked.connect(self.crear_plantilla)
        fila = QHBoxLayout()
        fila.addWidget(self.combo_plantilla, 1)
        fila.addWidget(boton_plantilla)
        formulario.addRow("Plantilla:", fila)

        self.casilla_color = QCheckBox("Cambiar el color principal")
        self.casilla_color.toggled.connect(self._al_cambiar_casilla_color)
        self.boton_color = QPushButton("Elegir color…")
        self.boton_color.setEnabled(False)
        self.boton_color.clicked.connect(self._elegir_color)
        fila = QHBoxLayout()
        fila.addWidget(self.casilla_color)
        fila.addWidget(self.boton_color)
        fila.addStretch(1)
        formulario.addRow("Color:", fila)
        caja.addWidget(grupo)

        # ── Modelo ──────────────────────────────────────────────────────────
        grupo = QGroupBox("Modelo")
        formulario = QFormLayout(grupo)
        self.combo_modelo = QComboBox()
        self.combo_modelo.setEditable(True)
        for nombre, descripcion in MODELOS.items():
            self.combo_modelo.addItem(nombre)
            self.combo_modelo.setItemData(
                self.combo_modelo.count() - 1, descripcion, Qt.ItemDataRole.ToolTipRole
            )
        formulario.addRow("Modelo:", self.combo_modelo)

        self.combo_effort = QComboBox()
        self.combo_effort.addItems(["low", "medium", "high", "xhigh", "max"])
        self.combo_effort.setToolTip(
            "Cuánto piensa el modelo antes de responder. En los modelos 5.x "
            "sustituye a «temperature», que la API eliminó."
        )
        formulario.addRow("Esfuerzo:", self.combo_effort)

        self.spin_tokens = QSpinBox()
        self.spin_tokens.setRange(1000, 64_000)
        self.spin_tokens.setSingleStep(1000)
        self.spin_tokens.setGroupSeparatorShown(True)
        formulario.addRow("Máx. tokens:", self.spin_tokens)

        self.combo_modo = QComboBox()
        for clave, etiqueta in MODOS.items():
            self.combo_modo.addItem(etiqueta, clave)
        formulario.addRow("Lectura:", self.combo_modo)

        self.spin_lote = QSpinBox()
        self.spin_lote.setRange(1, 60)
        self.spin_lote.setToolTip("Páginas que se envían al modelo en cada llamada")
        formulario.addRow("Páginas por lote:", self.spin_lote)
        caja.addWidget(grupo)

        # ── Contenido ───────────────────────────────────────────────────────
        grupo = QGroupBox("Contenido")
        formulario = QFormLayout(grupo)
        self.spin_diapositivas = QSpinBox()
        self.spin_diapositivas.setRange(1, 200)
        formulario.addRow("Máx. diapositivas:", self.spin_diapositivas)

        self.campo_idioma = QLineEdit()
        formulario.addRow("Idioma:", self.campo_idioma)
        self.campo_publico = QLineEdit()
        self.campo_publico.setToolTip("Cambia el nivel de detalle y el vocabulario")
        formulario.addRow("Público:", self.campo_publico)
        self.campo_tono = QLineEdit()
        formulario.addRow("Tono:", self.campo_tono)

        self.casilla_notas = QCheckBox("Notas del ponente")
        self.casilla_indice = QCheckBox("Diapositiva de índice")
        self.casilla_cierre = QCheckBox("Diapositiva de cierre")
        self.casilla_figuras = QCheckBox("Llevar las figuras del PDF a las diapositivas")
        for casilla in (self.casilla_notas, self.casilla_indice, self.casilla_cierre, self.casilla_figuras):
            formulario.addRow(casilla)
        caja.addWidget(grupo)
        caja.addStretch(1)

        area = QScrollArea()
        area.setWidget(contenido)
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.Shape.NoFrame)
        return area

    def _panel_trabajo(self) -> QWidget:
        """Columna derecha: botones, progreso y registro."""
        panel = QWidget()
        caja = QVBoxLayout(panel)

        self.boton_convertir = QPushButton("Convertir")
        self.boton_convertir.setDefault(True)
        self.boton_convertir.clicked.connect(self.convertir)
        self.boton_guion = QPushButton("Solo el guion")
        self.boton_guion.setToolTip(
            "Genera el guion en JSON para revisarlo; luego se monta sin gastar tokens"
        )
        self.boton_guion.clicked.connect(self.solo_guion)
        self.boton_cancelar = QPushButton("Cancelar")
        self.boton_cancelar.setEnabled(False)
        self.boton_cancelar.clicked.connect(self.cancelar)
        fila = QHBoxLayout()
        fila.addWidget(self.boton_convertir, 2)
        fila.addWidget(self.boton_guion, 1)
        fila.addWidget(self.boton_cancelar, 1)
        caja.addLayout(fila)

        self.barra = QProgressBar()
        self.barra.setRange(0, 1)
        self.barra.setValue(0)
        self.barra.setTextVisible(True)
        self.barra.setFormat("listo")
        caja.addWidget(self.barra)

        self.registro = QPlainTextEdit()
        self.registro.setReadOnly(True)
        self.registro.setPlaceholderText(
            "Aquí se ve lo que va haciendo la conversión.\n\n"
            "Arrastra un PDF a la ventana para empezar."
        )
        fuente = self.registro.font()
        fuente.setFamilies(["SF Mono", "Menlo", "Monaco", "Courier New"])
        fuente.setPointSize(11)
        self.registro.setFont(fuente)
        caja.addWidget(self.registro, 1)

        self.boton_abrir = QPushButton("Abrir presentación")
        self.boton_abrir.setEnabled(False)
        self.boton_abrir.clicked.connect(self.abrir_resultado)
        self.boton_finder = QPushButton("Mostrar en el Finder")
        self.boton_finder.setEnabled(False)
        self.boton_finder.clicked.connect(self.mostrar_en_finder)
        fila = QHBoxLayout()
        fila.addWidget(self.boton_abrir)
        fila.addWidget(self.boton_finder)
        fila.addStretch(1)
        caja.addLayout(fila)
        return panel

    # ╔═══════════════════════════════════════════════════════════════════════╗
    # ║ Menús                                                                ║
    # ╚═══════════════════════════════════════════════════════════════════════╝

    def _accion(self, texto: str, metodo, atajo: str | None = None, rol=None) -> QAction:
        accion = QAction(texto, self)
        accion.triggered.connect(metodo)
        if atajo:
            accion.setShortcut(QKeySequence(atajo))
        if rol is not None:
            accion.setMenuRole(rol)
        return accion

    def _crear_menus(self) -> None:
        barra = self.menuBar()

        archivo = barra.addMenu("&Archivo")
        archivo.addAction(self._accion("Abrir PDF…", self.abrir_pdf, "Ctrl+O"))
        self.menu_recientes = archivo.addMenu("Abrir reciente")
        self.menu_recientes.aboutToShow.connect(self._rellenar_recientes)
        archivo.addSeparator()
        archivo.addAction(self._accion("Construir desde un guion…", self.desde_guion, "Ctrl+Shift+O"))
        archivo.addSeparator()
        archivo.addAction(self._accion("Abrir la carpeta de salidas", self.abrir_carpeta_salidas))
        archivo.addAction(self._accion("Mostrar el resultado en el Finder", self.mostrar_en_finder))
        archivo.addSeparator()
        archivo.addAction(
            self._accion("Preferencias…", self.preferencias, "Ctrl+,", QAction.MenuRole.PreferencesRole)
        )
        archivo.addAction(self._accion("Salir", self.close, "Ctrl+Q", QAction.MenuRole.QuitRole))

        edicion = barra.addMenu("&Edición")
        edicion.addAction(self._accion("Copiar la orden equivalente", self.copiar_orden, "Ctrl+Shift+C"))
        edicion.addAction(self._accion("Copiar el registro", self.copiar_registro))
        edicion.addAction(self._accion("Limpiar el registro", self.registro_limpiar))
        edicion.addSeparator()
        edicion.addAction(self._accion("Restablecer los parámetros", self.restablecer_parametros))

        self.menu_plantillas = barra.addMenu("&Plantillas")
        self.menu_plantillas.aboutToShow.connect(self._rellenar_menu_plantillas)

        ejecutar = barra.addMenu("&Ejecutar")
        ejecutar.addAction(self._accion("Convertir", self.convertir, "Ctrl+R"))
        ejecutar.addAction(self._accion("Solo el guion", self.solo_guion, "Ctrl+Shift+R"))
        ejecutar.addAction(self._accion("Cancelar", self.cancelar, "Ctrl+."))

        ayuda = barra.addMenu("A&yuda")
        ayuda.addAction(self._accion("Manual de la app", lambda: self._abrir_doc("MANUAL_VSCODE.md")))
        ayuda.addAction(self._accion("Guía del código", lambda: self._abrir_doc("docs/GUIA_APP_MACOS.md")))
        ayuda.addSeparator()
        ayuda.addAction(
            self._accion(
                "Acerca de PDF a PPTX",
                lambda: mostrar_acerca_de(self, VERSION),
                rol=QAction.MenuRole.AboutRole,
            )
        )

    def _rellenar_recientes(self) -> None:
        self.menu_recientes.clear()
        recientes = self.ajustes.recientes()
        if not recientes:
            vacio = self.menu_recientes.addAction("(ninguno)")
            vacio.setEnabled(False)
            return
        for ruta in recientes:
            self.menu_recientes.addAction(
                self._accion(Path(ruta).name, lambda _=False, r=ruta: self.cargar_pdf(Path(r)))
            )
        self.menu_recientes.addSeparator()
        self.menu_recientes.addAction(self._accion("Vaciar la lista", self.ajustes.olvidar_recientes))

    def _rellenar_menu_plantillas(self) -> None:
        self.menu_plantillas.clear()
        grupo = QActionGroup(self)
        grupo.setExclusive(True)
        for i in range(self.combo_plantilla.count()):
            nombre = self.combo_plantilla.itemText(i)
            accion = QAction(nombre, self, checkable=True)
            accion.setChecked(i == self.combo_plantilla.currentIndex())
            accion.triggered.connect(lambda _=False, n=i: self.combo_plantilla.setCurrentIndex(n))
            grupo.addAction(accion)
            self.menu_plantillas.addAction(accion)
        self.menu_plantillas.addSeparator()
        self.menu_plantillas.addAction(self._accion("Crear desde una presentación…", self.crear_plantilla))
        self.menu_plantillas.addAction(self._accion("Abrir la carpeta de plantillas", self.abrir_carpeta_plantillas))
        self.menu_plantillas.addAction(self._accion("Recargar la lista", self.recargar_plantillas))

    # ╔═══════════════════════════════════════════════════════════════════════╗
    # ║ Valores del formulario                                               ║
    # ╚═══════════════════════════════════════════════════════════════════════╝

    def _cargar_valores(self) -> None:
        """Rellena el formulario con lo guardado en las preferencias."""
        a = self.ajustes
        self.campo_carpeta.setText(str(a.carpeta("carpeta_salidas")))
        self.combo_modelo.setCurrentText(str(a.obtener("modelo")))
        self.combo_effort.setCurrentText(str(a.obtener("effort")))
        self.spin_tokens.setValue(int(a.obtener("max_tokens")))
        indice = self.combo_modo.findData(str(a.obtener("modo")))
        self.combo_modo.setCurrentIndex(max(0, indice))
        self.spin_lote.setValue(int(a.obtener("paginas_por_lote")))
        self.spin_diapositivas.setValue(int(a.obtener("max_diapositivas")))
        self.campo_idioma.setText(str(a.obtener("idioma")))
        self.campo_publico.setText(str(a.obtener("publico")))
        self.campo_tono.setText(str(a.obtener("tono")))
        self.casilla_notas.setChecked(bool(a.obtener("notas")))
        self.casilla_indice.setChecked(bool(a.obtener("indice")))
        self.casilla_cierre.setChecked(bool(a.obtener("cierre")))
        self.casilla_figuras.setChecked(bool(a.obtener("figuras")))
        self.casilla_guion.setChecked(bool(a.obtener("guardar_guion")))

    def _guardar_valores(self) -> None:
        """Recuerda los parámetros para la próxima vez."""
        self.ajustes.guardar_varios(
            {
                "carpeta_salidas": self.campo_carpeta.text().strip(),
                "modelo": self.combo_modelo.currentText().strip(),
                "effort": self.combo_effort.currentText(),
                "max_tokens": self.spin_tokens.value(),
                "modo": self.combo_modo.currentData(),
                "paginas_por_lote": self.spin_lote.value(),
                "max_diapositivas": self.spin_diapositivas.value(),
                "idioma": self.campo_idioma.text().strip(),
                "publico": self.campo_publico.text().strip(),
                "tono": self.campo_tono.text().strip(),
                "notas": self.casilla_notas.isChecked(),
                "indice": self.casilla_indice.isChecked(),
                "cierre": self.casilla_cierre.isChecked(),
                "figuras": self.casilla_figuras.isChecked(),
                "guardar_guion": self.casilla_guion.isChecked(),
                "plantilla": self._plantilla_elegida(),
            }
        )

    def restablecer_parametros(self) -> None:
        """Devuelve el formulario a los valores de fábrica."""
        for clave, valor in aj.POR_DEFECTO.items():
            if clave not in {"recientes"}:
                self.ajustes.fijar(clave, valor)
        self._cargar_valores()
        self.recargar_plantillas()
        self.statusBar().showMessage("Parámetros restablecidos", 4000)

    def _plantilla_elegida(self) -> str:
        texto = self.combo_plantilla.currentText()
        return "" if texto == SIN_PLANTILLA else texto

    # ╔═══════════════════════════════════════════════════════════════════════╗
    # ║ Acciones                                                             ║
    # ╚═══════════════════════════════════════════════════════════════════════╝

    def abrir_pdf(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(self, "Elige un PDF", "", "Documentos PDF (*.pdf)")
        if ruta:
            self.cargar_pdf(Path(ruta))

    def cargar_pdf(self, ruta: Path) -> None:
        """Pone el PDF en el formulario y enseña sus datos."""
        self.campo_pdf.setText(str(ruta))
        self._al_cambiar_pdf()

    def _al_cambiar_pdf(self) -> None:
        texto = self.campo_pdf.text().strip()
        if not texto:
            self.info_pdf.setText("—")
            return
        ruta = Path(texto).expanduser()
        if not self.campo_nombre.text().strip():
            self.campo_nombre.setText(ruta.with_suffix(".pptx").name)
        try:
            info = analizar_pdf(ruta, self.campo_contrasena.text() or None)
        except ErrorDeUso as exc:
            self.info_pdf.setText(f"⚠ {exc}")
            return
        aviso = " · parece escaneado, se leerá como imagen" if info.parece_escaneado else ""
        self.info_pdf.setText(
            f"{info.paginas} páginas · {info.megabytes:.1f} MB · "
            f"~{info.caracteres_por_pagina:.0f} caracteres por página{aviso}"
        )
        self.ajustes.anotar_reciente(ruta)

    def _elegir_carpeta_salida(self) -> None:
        carpeta = QFileDialog.getExistingDirectory(
            self, "Dónde se guardan las presentaciones", self.campo_carpeta.text()
        )
        if carpeta:
            self.campo_carpeta.setText(carpeta)

    def _al_cambiar_casilla_color(self, activa: bool) -> None:
        self.boton_color.setEnabled(activa)
        if not activa:
            self.color_elegido = ""
            self.boton_color.setText("Elegir color…")

    def _elegir_color(self) -> None:
        inicial = QColor(f"#{self.color_elegido}") if self.color_elegido else QColor("#1F3864")
        color = QColorDialog.getColor(inicial, self, "Color principal")
        if color.isValid():
            self.color_elegido = color.name().lstrip("#").upper()
            self.boton_color.setText(f"#{self.color_elegido}")

    def recargar_plantillas(self) -> None:
        """Vuelve a mirar la carpeta de plantillas y rehace el desplegable."""
        nucleo.DIR_PLANTILLAS = self.ajustes.carpeta("carpeta_plantillas")
        elegida = self._plantilla_elegida() or str(self.ajustes.obtener("plantilla"))
        self.combo_plantilla.clear()
        self.combo_plantilla.addItem(SIN_PLANTILLA)
        for nombre in plantillas_disponibles():
            self.combo_plantilla.addItem(nombre)
        if elegida:
            indice = self.combo_plantilla.findText(elegida)
            self.combo_plantilla.setCurrentIndex(max(0, indice))

    def abrir_carpeta_plantillas(self) -> None:
        carpeta = self.ajustes.carpeta("carpeta_plantillas")
        if not carpeta.is_dir():
            carpeta = nucleo.DIR_PLANTILLAS_LOCAL
        self._abrir_en_finder(carpeta)

    def abrir_carpeta_salidas(self) -> None:
        carpeta = Path(self.campo_carpeta.text()).expanduser()
        if not carpeta.is_dir():
            QMessageBox.information(
                self, "Carpeta", f"Todavía no existe:\n{carpeta}\n\nSe crea al guardar la primera."
            )
            return
        self._abrir_en_finder(carpeta)

    def abrir_resultado(self) -> None:
        if self.ultima_salida and self.ultima_salida.is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.ultima_salida)))

    def mostrar_en_finder(self) -> None:
        if not (self.ultima_salida and self.ultima_salida.is_file()):
            QMessageBox.information(self, "Finder", "Todavía no hay ninguna presentación generada.")
            return
        if platform.system() == "Darwin":
            subprocess.run(["/usr/bin/open", "-R", str(self.ultima_salida)], check=False)
        else:
            self._abrir_en_finder(self.ultima_salida.parent)

    @staticmethod
    def _abrir_en_finder(carpeta: Path) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(carpeta)))

    def _abrir_doc(self, relativo: str) -> None:
        ruta = self.carpeta_app / relativo
        if ruta.is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(ruta)))
        else:
            QMessageBox.information(self, "Ayuda", f"No encuentro {relativo} junto a la app.")

    def preferencias(self) -> None:
        dialogo = DialogoPreferencias(self, self.ajustes, self.carpeta_app)
        if dialogo.exec():
            self.campo_carpeta.setText(str(self.ajustes.carpeta("carpeta_salidas")))
            self.recargar_plantillas()
            self._actualizar_estado_clave()

    def copiar_orden(self) -> None:
        """Pone en el portapapeles la orden de terminal equivalente."""
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText(self._orden_equivalente())
        self.statusBar().showMessage("Orden copiada al portapapeles", 4000)

    def copiar_registro(self) -> None:
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText(self.registro.toPlainText())
        self.statusBar().showMessage("Registro copiado", 4000)

    def registro_limpiar(self) -> None:
        self.registro.clear()

    def _orden_equivalente(self) -> str:
        """La misma conversión, escrita para la línea de órdenes."""
        partes = ["python motor/pdf_a_pptx.py"]
        pdf = self.campo_pdf.text().strip()
        if pdf:
            partes.append(f'"{pdf}"')
        nombre = self.campo_nombre.text().strip()
        carpeta = self.campo_carpeta.text().strip()
        if nombre:
            partes.append(f'-o "{Path(carpeta) / nombre}"' if carpeta else f'-o "{nombre}"')
        partes += [
            f"--modelo {self.combo_modelo.currentText().strip()}",
            f"--effort {self.combo_effort.currentText()}",
            f"--max-tokens {self.spin_tokens.value()}",
            f"--modo {self.combo_modo.currentData()}",
            f"--paginas-por-lote {self.spin_lote.value()}",
            f"--max-diapositivas {self.spin_diapositivas.value()}",
        ]
        if self.campo_paginas.text().strip():
            partes.append(f"--paginas {self.campo_paginas.text().strip()}")
        if self._plantilla_elegida():
            partes.append(f"--plantilla {self._plantilla_elegida()}")
        if self.color_elegido:
            partes.append(f"--color {self.color_elegido}")
        for texto, opcion in (
            (self.campo_idioma.text().strip(), "--idioma"),
            (self.campo_publico.text().strip(), "--publico"),
            (self.campo_tono.text().strip(), "--tono"),
        ):
            if texto:
                partes.append(f'{opcion} "{texto}"')
        for casilla, opcion in (
            (self.casilla_notas, "--sin-notas"),
            (self.casilla_indice, "--sin-indice"),
            (self.casilla_cierre, "--sin-cierre"),
        ):
            if not casilla.isChecked():
                partes.append(opcion)
        if self.casilla_figuras.isChecked():
            partes.append("--figuras")
        if self.casilla_guion.isChecked():
            partes.append("--guion-salida guion.json")
        return " \\\n  ".join(partes)

    # ╔═══════════════════════════════════════════════════════════════════════╗
    # ║ Lanzar el trabajo                                                    ║
    # ╚═══════════════════════════════════════════════════════════════════════╝

    def _peticion_base(self) -> Peticion:
        """Parte común de cualquier petición: parámetros y entorno."""
        clave, _ = aj.origen_de_la_clave(self.carpeta_app)
        nombre = self.campo_nombre.text().strip()
        carpeta = self.campo_carpeta.text().strip()
        salida = Path(carpeta) / nombre if (carpeta and nombre) else (Path(nombre) if nombre else None)
        return Peticion(
            salida=salida,
            guardar_guion=self.casilla_guion.isChecked(),
            modelo=self.combo_modelo.currentText().strip(),
            effort=self.combo_effort.currentText(),
            max_tokens=self.spin_tokens.value(),
            modo=str(self.combo_modo.currentData()),
            paginas=self._rango_paginas(),
            paginas_por_lote=self.spin_lote.value(),
            max_diapositivas=self.spin_diapositivas.value(),
            idioma=self.campo_idioma.text().strip(),
            publico=self.campo_publico.text().strip(),
            tono=self.campo_tono.text().strip(),
            notas=self.casilla_notas.isChecked(),
            indice=self.casilla_indice.isChecked(),
            cierre=self.casilla_cierre.isChecked(),
            figuras=self.casilla_figuras.isChecked(),
            plantilla=self._plantilla_elegida(),
            color=self.color_elegido,
            contrasena=self.campo_contrasena.text(),
            clave_api=clave,
            autoria=self.ajustes.autoria(),
            carpeta_plantillas=self.ajustes.carpeta("carpeta_plantillas"),
            carpeta_salidas=Path(carpeta).expanduser() if carpeta else None,
        )

    def _rango_paginas(self) -> tuple[int, int] | None:
        """Interpreta el campo «Páginas» («8-30», «7» o vacío)."""
        texto = self.campo_paginas.text().strip()
        if not texto:
            return None
        import re

        coincidencia = re.fullmatch(r"\s*(\d+)\s*(?:[-:]\s*(\d+))?\s*", texto)
        if not coincidencia:
            raise ErrorDeUso(f"El rango de páginas no se entiende: {texto!r}. Usa «8-30» o «7».")
        primera = int(coincidencia.group(1))
        ultima = int(coincidencia.group(2) or primera)
        if primera < 1 or ultima < primera:
            raise ErrorDeUso(f"Rango de páginas inválido: {texto!r}.")
        return primera, ultima

    def convertir(self) -> None:
        self._lanzar_conversion("convertir")

    def solo_guion(self) -> None:
        self._lanzar_conversion("guion")

    def _lanzar_conversion(self, tarea: str) -> None:
        if self._ocupado():
            return
        pdf = self.campo_pdf.text().strip()
        if not pdf:
            QMessageBox.information(self, "Falta el PDF", "Elige primero un PDF que convertir.")
            return
        try:
            peticion = self._peticion_base()
        except ErrorDeUso as exc:
            QMessageBox.warning(self, "Parámetros", str(exc))
            return
        if not peticion.clave_api:
            if (
                QMessageBox.question(
                    self,
                    "Sin clave de API",
                    "No hay ninguna clave configurada, así que no se puede convertir.\n\n"
                    "¿Abro las preferencias para ponerla?",
                )
                == QMessageBox.StandardButton.Yes
            ):
                self.preferencias()
            return
        peticion.tarea = tarea
        peticion.pdf = Path(pdf).expanduser()
        self._guardar_valores()
        self._arrancar(peticion, "Convirtiendo" if tarea == "convertir" else "Generando el guion")

    def desde_guion(self) -> None:
        """Monta una presentación a partir de un guion ya revisado."""
        if self._ocupado():
            return
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Elige un guion", str(self.ajustes.carpeta("carpeta_salidas")), "Guiones (*.json)"
        )
        if not ruta:
            return
        peticion = self._peticion_base()
        peticion.tarea = "desde_guion"
        peticion.guion = Path(ruta)
        if not self.campo_nombre.text().strip():
            peticion.salida = None
        self._arrancar(peticion, "Montando la presentación")

    def crear_plantilla(self) -> None:
        """Deduce una plantilla a partir de una presentación existente."""
        if self._ocupado():
            return
        carpeta = self.ajustes.carpeta("carpeta_plantillas")
        dialogo = DialogoNuevaPlantilla(self, carpeta)
        if not dialogo.exec():
            return
        origen, nombre = dialogo.datos()
        peticion = self._peticion_base()
        peticion.tarea = "crear_plantilla"
        peticion.origen_plantilla = origen
        peticion.nombre_plantilla = nombre
        self._arrancar(peticion, "Analizando la presentación")

    def _ocupado(self) -> bool:
        if self.hilo is not None and self.hilo.isRunning():
            QMessageBox.information(
                self, "Un momento", "Ya hay una conversión en marcha. Espera o púlsale a «Cancelar»."
            )
            return True
        return False

    def _arrancar(self, peticion: Peticion, titulo: str) -> None:
        """Monta el hilo, conecta las señales y pone la interfaz en marcha."""
        self.registro.clear()
        self.ultima_salida = None
        self.boton_abrir.setEnabled(False)
        self.boton_finder.setEnabled(False)
        self._bloquear(True)
        self.barra.setRange(0, 0)  # indeterminada hasta el primer paso
        self.barra.setFormat(titulo)
        self.statusBar().showMessage(f"{titulo}…")

        self.hilo = QThread(self)
        self.trabajador = Trabajador(peticion)
        self.trabajador.moveToThread(self.hilo)
        self.hilo.started.connect(self.trabajador.ejecutar)
        self.trabajador.registro.connect(self._al_registrar)
        self.trabajador.paso.connect(self._al_paso)
        self.trabajador.terminado.connect(self._al_terminar)
        self.trabajador.fallo.connect(self._al_fallar)
        self.trabajador.detenido.connect(self._al_detener)
        for senal in (self.trabajador.terminado, self.trabajador.fallo, self.trabajador.detenido):
            senal.connect(self.hilo.quit)
        self.hilo.finished.connect(self._al_acabar_hilo)
        self.hilo.start()

    def cancelar(self) -> None:
        if self.trabajador is not None and self.hilo is not None and self.hilo.isRunning():
            self.trabajador.cancelar()
            self.boton_cancelar.setEnabled(False)
            self._al_registrar("■ Cancelando… (termina la llamada en curso)")

    def _bloquear(self, trabajando: bool) -> None:
        self.boton_convertir.setEnabled(not trabajando)
        self.boton_guion.setEnabled(not trabajando)
        self.boton_cancelar.setEnabled(trabajando)

    # ── Señales del trabajador ──────────────────────────────────────────────

    @Slot(str)
    def _al_registrar(self, linea: str) -> None:
        self.registro.appendPlainText(linea)
        barra = self.registro.verticalScrollBar()
        barra.setValue(barra.maximum())

    @Slot(str, int, int)
    def _al_paso(self, descripcion: str, hechos: int, total: int) -> None:
        self.barra.setRange(0, max(total, hechos))
        self.barra.setValue(hechos)
        self.barra.setFormat(f"%p% · {descripcion}")
        self.statusBar().showMessage(descripcion)

    @Slot(dict)
    def _al_terminar(self, resultado: dict[str, Any]) -> None:
        self.barra.setRange(0, 1)
        self.barra.setValue(1)
        self.barra.setFormat("terminado")
        tarea = resultado.get("tarea")

        if tarea == "crear_plantilla":
            self.recargar_plantillas()
            indice = self.combo_plantilla.findText(str(resultado.get("plantilla", "")))
            if indice >= 0:
                self.combo_plantilla.setCurrentIndex(indice)
            self.statusBar().showMessage("Plantilla creada", 6000)
            return

        if tarea == "guion":
            guion = resultado.get("guion")
            self.statusBar().showMessage(f"Guion con {resultado.get('diapositivas', 0)} diapositivas", 8000)
            if guion:
                self._al_registrar(f"\n✓ Guion listo: {guion}")
                self._al_registrar("  Revísalo y usa Archivo → Construir desde un guion…")
            return

        salida = resultado.get("salida")
        if isinstance(salida, Path):
            self.ultima_salida = salida
            self.boton_abrir.setEnabled(True)
            self.boton_finder.setEnabled(True)
            self._al_registrar(
                f"\n✓ {salida.name} · {resultado.get('diapositivas', 0)} diapositivas · "
                f"plantilla «{resultado.get('plantilla', '')}» · {resultado.get('segundos', 0)} s"
            )
            self._al_registrar(f"  {salida.parent}")
            self._al_registrar(f"  {resultado.get('uso', '')}")
            self._al_registrar("  Revisa el resultado: lo ha redactado un modelo de lenguaje.")
            self.statusBar().showMessage(f"Listo: {salida.name}", 10_000)
            if self.ajustes.obtener("abrir_al_terminar"):
                self.abrir_resultado()

    @Slot(str)
    def _al_fallar(self, mensaje: str) -> None:
        self.barra.setRange(0, 1)
        self.barra.setValue(0)
        self.barra.setFormat("con error")
        self._al_registrar(f"\n✖ {mensaje}")
        self.statusBar().showMessage("Ha fallado", 8000)
        QMessageBox.warning(self, "No he podido terminar", mensaje)

    @Slot()
    def _al_detener(self) -> None:
        self.barra.setRange(0, 1)
        self.barra.setValue(0)
        self.barra.setFormat("cancelado")
        self._al_registrar("\n■ Cancelado. No se ha escrito ninguna presentación.")
        self.statusBar().showMessage("Cancelado", 6000)

    @Slot()
    def _al_acabar_hilo(self) -> None:
        self._bloquear(False)
        if self.hilo is not None:
            self.hilo.deleteLater()
        self.hilo = None
        self.trabajador = None

    # ╔═══════════════════════════════════════════════════════════════════════╗
    # ║ Estado de la clave, arrastrar y soltar, cierre                       ║
    # ╚═══════════════════════════════════════════════════════════════════════╝

    def _actualizar_estado_clave(self) -> None:
        clave, origen = aj.origen_de_la_clave(self.carpeta_app)
        if clave:
            self.statusBar().showMessage(f"Clave de API: {origen}", 6000)
        else:
            self.statusBar().showMessage("Sin clave de API · Archivo → Preferencias")

    def dragEnterEvent(self, evento) -> None:  # noqa: N802 - nombre de Qt
        if evento.mimeData().hasUrls() and any(
            u.toLocalFile().lower().endswith((".pdf", ".json", ".pptx"))
            for u in evento.mimeData().urls()
        ):
            evento.acceptProposedAction()

    def dropEvent(self, evento) -> None:  # noqa: N802 - nombre de Qt
        for url in evento.mimeData().urls():
            ruta = Path(url.toLocalFile())
            if ruta.suffix.lower() == ".pdf":
                self.cargar_pdf(ruta)
                return
            if ruta.suffix.lower() == ".json":
                peticion = self._peticion_base()
                peticion.tarea = "desde_guion"
                peticion.guion = ruta
                self._arrancar(peticion, "Montando la presentación")
                return
            if ruta.suffix.lower() == ".pptx":
                self.statusBar().showMessage(
                    "Para usar esa presentación como plantilla: Plantillas → Crear desde…", 8000
                )
                return

    def closeEvent(self, evento) -> None:  # noqa: N802 - nombre de Qt
        if self.hilo is not None and self.hilo.isRunning():
            if (
                QMessageBox.question(
                    self,
                    "Hay una conversión en marcha",
                    "¿Salgo de todas formas? Se perderá lo que lleve hecho.",
                )
                != QMessageBox.StandardButton.Yes
            ):
                evento.ignore()
                return
            if self.trabajador is not None:
                self.trabajador.cancelar()
            self.hilo.quit()
            self.hilo.wait(5000)
        self._guardar_valores()
        evento.accept()
