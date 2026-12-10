"""
Perfiles de redacción, claves de API e idioma.

Se mezcla en `Ventana` (ventana.py); todos los métodos usan `self` de la ventana.
"""

from __future__ import annotations


from PySide6.QtCore import QThread, Qt, Slot
from PySide6.QtWidgets import (
    QMessageBox,
)

import ajustes as aj
from motor import catalogo
import estilo
import vocabulario as voc
from motor import ErrorDeUso
from motor import pdf_a_pptx as nucleo
from dialogos import DialogoGuardarPerfil
from trabajador import ComprobadorClave


from ventana_comun import SIN_PERFIL, SIN_PLANTILLA, en_hilo_principal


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
