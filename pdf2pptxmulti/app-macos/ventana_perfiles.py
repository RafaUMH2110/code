"""
Perfiles de redacción, claves de API e idioma.

Se mezcla en `Ventana` (ventana.py); todos los métodos usan `self` de la ventana.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QThread, Qt, Slot
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QMenu,
    QMessageBox,
    QPushButton,
    QWidget,
)

import ajustes as aj
from motor import catalogo
import estilo
import vocabulario as voc
from motor import ErrorDeUso
from motor import pdf_a_pptx as nucleo
from dialogos import DialogoGuardarPerfil
from trabajador import ComprobadorClave


from ventana_comun import ANCHO_CORTO, SIN_PERFIL, SIN_PLANTILLA, en_hilo_principal


class PerfilesMixin:
    """Perfiles de redacción, claves de API e idioma."""

    #: De qué proveedor son las claves que hay ahora en el desplegable.
    _proveedor_de_las_claves: str = ""

    def _al_cambiar_clave(self, *_) -> None:
        if not self._cargando:
            # Se guarda al momento: cada proveedor recuerda la suya.
            self.ajustes.fijar(f"clave_{self._proveedor_actual()}", self._clave_elegida())
            self._actualizar_estado_clave()

    def _proveedor_actual(self) -> str:
        """El proveedor del modelo elegido (Anthropic mientras no se reconozca)."""
        return catalogo.proveedor_de(self.combo_modelo.currentText().strip()) or catalogo.ANTHROPIC

    def _clave_elegida(self) -> str:
        """Nombre de la clave de API seleccionada ("" = la preferida)."""
        return str(self.combo_clave.currentData() or "")

    def recargar_claves(self) -> None:
        """
        Rehace el desplegable de claves de API.

        Si solo hay una, la fila entera se esconde: elegir entre una cosa no
        es elegir. Se vuelve a llamar al guardar o borrar una del llavero.
        """
        proveedor = self._proveedor_actual()
        elegida = self._clave_elegida() if proveedor == self._proveedor_de_las_claves else ""
        elegida = elegida or str(self.ajustes.obtener(f"clave_{proveedor}"))
        self._proveedor_de_las_claves = proveedor
        disponibles = aj.claves_disponibles(self.carpeta_app, proveedor)
        estaba_cargando, self._cargando = self._cargando, True
        try:
            self.combo_clave.clear()
            for clave in disponibles:
                self.combo_clave.addItem(aj.nombre_visible(clave.nombre), clave.nombre)
                self.combo_clave.setItemData(
                    self.combo_clave.count() - 1,
                    f"Sale de {clave.origen}",
                    Qt.ItemDataRole.ToolTipRole,
                )
            if elegida:
                indice = self.combo_clave.findData(elegida)
                self.combo_clave.setCurrentIndex(max(0, indice))
        finally:
            self._cargando = estaba_cargando

        hay_donde_elegir = len(disponibles) > 1
        self.fila_clave.setVisible(hay_donde_elegir)
        self.etiqueta_fila_clave.setVisible(hay_donde_elegir)
        self._actualizar_estado_clave()

    def probar_clave(self) -> None:
        """Pregunta a la API si la clave elegida sirve. No gasta tokens."""
        proveedor = self._proveedor_actual()
        clave, _ = aj.clave_elegida(self.carpeta_app, self._clave_elegida(), proveedor)
        if not clave:
            QMessageBox.information(
                self, "Clave de API",
                f"No hay ninguna clave de {catalogo.nombre_proveedor(proveedor)} configurada.",
            )
            return
        if self._hilo_clave is not None and self._hilo_clave.isRunning():
            return
        self.boton_probar_clave.setEnabled(False)
        self.boton_probar_clave.setText("Probando…")
        self._hilo_clave = QThread(self)
        self._comprobador = ComprobadorClave(clave, proveedor)
        self._comprobador.moveToThread(self._hilo_clave)
        self._hilo_clave.started.connect(self._comprobador.ejecutar)
        en_hilo_principal(self._comprobador.terminado, self._al_probar_clave)
        self._comprobador.terminado.connect(self._hilo_clave.quit)
        en_hilo_principal(self._hilo_clave.finished, self._al_acabar_prueba_clave)
        self._hilo_clave.start()

    @Slot(bool, str)
    def _al_probar_clave(self, sirve: bool, mensaje: str) -> None:
        self._al_registrar(("✓ " if sirve else "✖ ") + mensaje)
        self.statusBar().showMessage(mensaje, 8000)
        if not sirve:
            QMessageBox.warning(self, "Clave de API", mensaje)

    @Slot()
    def _al_acabar_prueba_clave(self) -> None:
        self.boton_probar_clave.setEnabled(True)
        self.boton_probar_clave.setText("Probar")
        if self._hilo_clave is not None:
            self._hilo_clave.deleteLater()
        self._hilo_clave = None
        self._comprobador = None

    def recargar_perfiles(self) -> None:
        """Rehace el desplegable de perfiles de redacción."""
        elegido = self.combo_perfil.currentText() or str(self.ajustes.obtener("perfil"))
        estaba_cargando, self._cargando = self._cargando, True
        try:
            self.combo_perfil.clear()
            self.combo_perfil.addItem(SIN_PERFIL)
            for nombre in nucleo.perfiles_disponibles():
                self.combo_perfil.addItem(nombre)
            if elegido:
                indice = self.combo_perfil.findText(elegido)
                self.combo_perfil.setCurrentIndex(max(0, indice))
        finally:
            self._cargando = estaba_cargando

    def _idioma(self) -> str:
        """El idioma tal y como hay que mandarlo al motor."""
        texto = self.combo_idioma.currentText().strip()
        # «Otro…» es una invitación a escribir, no un idioma: si se queda sin
        # tocar, vale como no haber puesto nada.
        return "" if texto == voc.OTRO_IDIOMA else texto

    def _actualizar_etiqueta_idioma(self, *_) -> None:
        """
        «PowerPoint corregirá en es-ES», o el aviso de que no se reconoce.

        Es la misma función que usa el motor al construir el .pptx, así que lo
        que se lee aquí es exactamente lo que se escribirá en las diapositivas.
        """
        texto = self._idioma()
        etiqueta = nucleo.etiqueta_de_idioma(texto)
        if not texto:
            self.etiqueta_idioma.setText("Sin idioma: PowerPoint aplicará el suyo.")
            estilo.atenuar(self.etiqueta_idioma)
        elif etiqueta:
            self.etiqueta_idioma.setText(f"Etiqueta en el .pptx: {etiqueta} (corrector de PowerPoint)")
            estilo.atenuar(self.etiqueta_idioma)
        else:
            self.etiqueta_idioma.setText(
                f"⚠ No reconozco «{texto}»: los textos irán sin etiqueta y PowerPoint "
                "aplicará su idioma. Prueba con el nombre habitual (Francés) o un código (fr-FR)."
            )
            estilo.pintar(self.etiqueta_idioma, estilo.color("aviso", self))

    @Slot(int)
    def _al_elegir_idioma(self, indice: int) -> None:
        """Al elegir «Otro…», vacía el campo y deja el cursor dentro."""
        if self.combo_idioma.itemText(indice) != voc.OTRO_IDIOMA:
            return
        self.combo_idioma.setCurrentText("")
        self.combo_idioma.lineEdit().setFocus()

    def _al_elegir_perfil(self, *_) -> None:
        """Vuelca el perfil elegido en el formulario: público, tono, idioma, instrucciones y, si las trae, las opciones."""
        if self._cargando:
            return
        nombre = self.combo_perfil.currentText()
        if nombre == SIN_PERFIL:
            return
        try:
            perfil = nucleo.cargar_perfil(nombre)
        except ErrorDeUso as exc:
            QMessageBox.warning(self, "Perfil", str(exc))
            return
        if perfil.idioma:
            voc.elegir(self.combo_idioma, perfil.idioma)
        if perfil.publico:
            self.campo_publico.setText(perfil.publico)
        if perfil.tono:
            self.campo_tono.setText(perfil.tono)
        self.campo_instrucciones.setPlainText(perfil.instrucciones)
        faltan = self._aplicar_opciones_de_perfil(perfil.opciones)
        mensaje = f"Perfil «{nombre}» aplicado"
        if faltan:
            mensaje += f" · no encuentro la plantilla «{faltan}»"
        self.statusBar().showMessage(mensaje, 6000)

    def _filas_de_perfil(self, formulario: QFormLayout) -> None:
        """El desplegable de perfiles con sus botones: guardar, borrar, importar y exportar."""
        self.combo_perfil = QComboBox()
        self.combo_perfil.setMinimumWidth(ANCHO_CORTO)
        self.combo_perfil.setToolTip(
            "Público, tono, instrucciones adicionales y opciones de la presentación guardados juntos,\n"
            "para no reescribirlos en cada clase"
        )
        self.combo_perfil.currentIndexChanged.connect(self._al_elegir_perfil)
        guardar = QPushButton("Guardar…")
        guardar.setToolTip(
            "Guarda como perfil el público, el tono, las instrucciones y las opciones actuales\n"
            "(plantilla, figuras, repaso y extras)"
        )
        guardar.clicked.connect(self.guardar_perfil)
        borrar = QPushButton("Borrar")
        borrar.clicked.connect(self.borrar_perfil)
        formulario.addRow("Perfil:", self._con_boton(self.combo_perfil, guardar, borrar))

        self.boton_importar_perfiles = QPushButton("Importar…")
        self.boton_importar_perfiles.setToolTip("Añade los perfiles de un fichero .json exportado")
        self.boton_importar_perfiles.clicked.connect(lambda _=False: self.importar_perfiles())
        self.boton_exportar_perfiles = QPushButton("Exportar")
        self.boton_exportar_perfiles.setToolTip(
            "Guarda en un fichero .json el perfil elegido o todos, para llevarlos a otro equipo"
        )
        menu = QMenu(self.boton_exportar_perfiles)
        self.accion_exportar_elegido = menu.addAction("El perfil elegido…")
        self.accion_exportar_elegido.triggered.connect(lambda _=False: self.exportar_perfiles(False))
        self.accion_exportar_todos = menu.addAction("Todos los perfiles…")
        self.accion_exportar_todos.triggered.connect(lambda _=False: self.exportar_perfiles(True))
        menu.aboutToShow.connect(self._preparar_menu_exportar)
        self.boton_exportar_perfiles.setMenu(menu)
        fila = QWidget()
        caja = QHBoxLayout(fila)
        caja.setContentsMargins(0, 0, 0, 0)
        caja.setSpacing(6)
        caja.addWidget(self.boton_importar_perfiles)
        caja.addWidget(self.boton_exportar_perfiles)
        caja.addStretch(1)
        formulario.addRow("", fila)

    def _preparar_menu_exportar(self) -> None:
        nombre = self.combo_perfil.currentText()
        hay = nombre != SIN_PERFIL
        self.accion_exportar_elegido.setEnabled(hay)
        self.accion_exportar_elegido.setText(f"El perfil «{nombre}»…" if hay else "El perfil elegido…")
        self.accion_exportar_todos.setEnabled(self.combo_perfil.count() > 1)

    def exportar_perfiles(self, todos: bool) -> None:
        """Guarda en un fichero el perfil elegido o todos."""
        nucleo.DIR_PLANTILLAS = self.ajustes.carpeta("carpeta_plantillas")
        elegido = self.combo_perfil.currentText()
        nombres = list(nucleo.perfiles_disponibles()) if todos else [elegido]
        if nombres == [SIN_PERFIL] or not nombres:
            return
        sugerido = "perfiles.json" if todos else f"perfil-{nombres[0]}.json".replace("/", "-")
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar perfiles", str(Path.home() / sugerido), "Perfiles (*.json)"
        )
        if not ruta:
            return
        destino = Path(ruta) if ruta.lower().endswith(".json") else Path(ruta + ".json")
        try:
            cuantos = nucleo.exportar_perfiles(nombres, destino)
        except ErrorDeUso as exc:
            QMessageBox.warning(self, "Exportar perfiles", str(exc))
            return
        self.statusBar().showMessage(f"{cuantos} perfil(es) exportado(s) en {destino}", 8000)

    def importar_perfiles(self) -> None:
        """Añade los perfiles de un fichero; si alguno ya existe distinto, pregunta."""
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Importar perfiles", str(Path.home()), "Perfiles (*.json)"
        )
        if not ruta:
            return
        nucleo.DIR_PLANTILLAS = self.ajustes.carpeta("carpeta_plantillas")
        try:
            perfiles = nucleo.leer_perfiles(Path(ruta))
            repetidos = nucleo.perfiles_repetidos(perfiles)
            sustituir = False
            if repetidos:
                respuesta = self._preguntar_repetidos(repetidos)
                if respuesta is None:
                    return
                sustituir = respuesta
            nombres = nucleo.importar_perfiles(perfiles, sustituir)
        except ErrorDeUso as exc:
            self.recargar_perfiles()
            QMessageBox.warning(self, "Importar perfiles", str(exc))
            return
        self.recargar_perfiles()
        if nombres:
            mensaje = f"Importado(s): {', '.join(nombres)}. Elígelo en «Perfil» para aplicarlo."
        else:
            mensaje = "Esos perfiles ya los tenías: no ha cambiado nada."
        QMessageBox.information(self, "Importar perfiles", mensaje)

    def _preguntar_repetidos(self, nombres: list[str]) -> bool | None:
        """True: sustituirlos; False: conservar ambos; None: no importar nada."""
        aviso = QMessageBox(self)
        aviso.setWindowTitle("Importar perfiles")
        aviso.setText(f"Ya tienes con otro contenido: {', '.join(nombres)}.")
        sustituir = aviso.addButton("Sustituir", QMessageBox.ButtonRole.DestructiveRole)
        ambos = aviso.addButton("Conservar ambos", QMessageBox.ButtonRole.AcceptRole)
        aviso.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
        aviso.setDefaultButton(ambos)
        aviso.exec()
        pulsado = aviso.clickedButton()
        return True if pulsado is sustituir else False if pulsado is ambos else None

    def _opciones_de_perfil(self) -> dict[str, object]:
        """Las opciones del formulario que acompañan a un perfil: plantilla, figuras, repaso y extras."""
        return {
            "plantilla": self._plantilla_elegida(),
            "figuras": self.casilla_figuras.isChecked(),
            "figuras_hueco": self.casilla_hueco.isChecked(),
            "figuras_vectoriales": self.casilla_svg.isChecked(),
            "planificar": self.casilla_planificar.isChecked(),
            "repaso": self.casilla_repaso.isChecked(),
            "notas": self.casilla_notas.isChecked(),
            "indice": self.casilla_indice.isChecked(),
            "cierre": self.casilla_cierre.isChecked(),
            "guion_clase": self.casilla_guion_clase.isChecked(),
            "resumen": self.casilla_resumen.isChecked(),
            "preguntas": self.spin_preguntas.value(),
            "preguntas_destino": str(self.combo_preguntas.currentData() or "diapositivas"),
        }

    def _aplicar_opciones_de_perfil(self, opciones: dict[str, object]) -> str:
        """
        Pone en el formulario las opciones guardadas en un perfil.

        Solo se toca lo que el perfil trae: uno antiguo, sin opciones, deja el
        resto como estaba. Devuelve el nombre de la plantilla si ya no existe.
        """
        if not opciones:
            return ""
        faltante = ""
        if "plantilla" in opciones:
            nombre = str(opciones["plantilla"] or "")
            indice = self.combo_plantilla.findText(nombre or SIN_PLANTILLA)
            if indice >= 0:
                self.combo_plantilla.setCurrentIndex(indice)
            elif nombre:
                faltante = nombre
        casillas = {
            "figuras": self.casilla_figuras,
            "figuras_hueco": self.casilla_hueco,
            "figuras_vectoriales": self.casilla_svg,
            "planificar": self.casilla_planificar,
            "repaso": self.casilla_repaso,
            "notas": self.casilla_notas,
            "indice": self.casilla_indice,
            "cierre": self.casilla_cierre,
            "guion_clase": self.casilla_guion_clase,
            "resumen": self.casilla_resumen,
        }
        # Las figuras primero: de ellas dependen «hueco» y «SVG».
        for clave in ("figuras", "figuras_hueco", "figuras_vectoriales", "planificar", "repaso",
                      "notas", "indice",
                      "cierre", "guion_clase", "resumen"):
            if clave in opciones:
                casillas[clave].setChecked(bool(opciones[clave]))
        if "preguntas" in opciones:
            self.spin_preguntas.setValue(int(opciones["preguntas"] or 0))  # type: ignore[call-overload]
        if "preguntas_destino" in opciones:
            posicion = self.combo_preguntas.findData(str(opciones["preguntas_destino"]))
            if posicion >= 0:
                self.combo_preguntas.setCurrentIndex(posicion)
        return faltante

    def guardar_perfil(self) -> None:
        """Guarda público, tono, idioma, instrucciones y (si se quiere) las opciones con el nombre que se indique."""
        actual = self.combo_perfil.currentText()
        sugerido = "" if actual == SIN_PERFIL else actual
        dialogo = DialogoGuardarPerfil(self, sugerido)
        if dialogo.exec() != DialogoGuardarPerfil.DialogCode.Accepted or not dialogo.nombre():
            return
        perfil = nucleo.Perfil(
            nombre=dialogo.nombre(),
            descripcion=self.campo_publico.text().strip()[:80],
            idioma=self._idioma(),
            publico=self.campo_publico.text().strip(),
            tono=self.campo_tono.text().strip(),
            instrucciones=self.campo_instrucciones.toPlainText().strip(),
            opciones=self._opciones_de_perfil() if dialogo.con_opciones() else {},
        )
        try:
            nucleo.DIR_PLANTILLAS = self.ajustes.carpeta("carpeta_plantillas")
            ruta = nucleo.guardar_perfil(perfil)
        except ErrorDeUso as exc:
            QMessageBox.warning(self, "Perfil", str(exc))
            return
        self.recargar_perfiles()
        indice = self.combo_perfil.findText(perfil.nombre)
        if indice >= 0:
            self.combo_perfil.setCurrentIndex(indice)
        self.statusBar().showMessage(f"Perfil guardado en {ruta}", 6000)

    def borrar_perfil(self) -> None:
        """Quita el perfil elegido."""
        nombre = self.combo_perfil.currentText()
        if nombre == SIN_PERFIL:
            return
        if (
            QMessageBox.question(self, "Borrar perfil", f"¿Quito el perfil «{nombre}»?")
            != QMessageBox.StandardButton.Yes
        ):
            return
        nucleo.DIR_PLANTILLAS = self.ajustes.carpeta("carpeta_plantillas")
        if nucleo.borrar_perfil(nombre):
            self.recargar_perfiles()
            self.statusBar().showMessage(f"Perfil «{nombre}» borrado", 4000)
