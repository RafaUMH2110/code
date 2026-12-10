"""
Valores del formulario: guardarlos, cargarlos y las listas que se rellenan (plantillas, color).

Se mezcla en `Ventana` (ventana.py); todos los métodos usan `self` de la ventana.
"""

from __future__ import annotations



from PySide6.QtGui import (
    QColor,
)
from PySide6.QtWidgets import (
    QColorDialog,
    QFileDialog,
)

import ajustes as aj
import estilo
import vocabulario as voc
from motor import ErrorDeUso, cargar_plantilla, catalogo, plantillas_disponibles
from motor import pdf_a_pptx as nucleo


from ventana_comun import SIN_PLANTILLA


class ValoresMixin:
    """Valores del formulario: guardarlos, cargarlos y las listas que se rellenan (plantillas, color)."""

    def _conectar_autoguardado(self) -> None:
        """
        Guarda los parámetros en cuanto cambian, no solo al cerrar.

        Si la app se cierra de malas maneras (o se fuerza la salida), lo último
        que se tocó ya está guardado. El temporizador agrupa los cambios para
        no escribir en disco con cada tecla.
        """
        for campo in (
            self.campo_carpeta, self.campo_nombre, self.campo_paginas,
            self.campo_publico, self.campo_tono,
        ):
            campo.textChanged.connect(self._programar_guardado)
        self.campo_instrucciones.textChanged.connect(self._programar_guardado)
        for combo in (self.combo_modelo, self.combo_effort, self.combo_plantilla,
                      self.combo_clave, self.combo_perfil, self.combo_idioma,
                      self.combo_detalle, self.combo_verbosidad, self.combo_servicio):
            combo.currentTextChanged.connect(self._programar_guardado)
        self.casilla_pro.toggled.connect(self._programar_guardado)
        self.combo_servicio.currentIndexChanged.connect(self._actualizar_prevision)
        self.combo_modo.currentIndexChanged.connect(self._programar_guardado)
        self.combo_clave.currentIndexChanged.connect(self._al_cambiar_clave)
        for spin in (self.spin_tokens, self.spin_lote, self.spin_diapositivas):
            spin.valueChanged.connect(self._programar_guardado)
        for casilla in (
            self.casilla_notas, self.casilla_indice, self.casilla_cierre,
            self.casilla_figuras, self.casilla_hueco, self.casilla_svg, self.casilla_guion, self.casilla_color,
            self.casilla_planificar, self.casilla_repaso, self.casilla_verificar,
            self.casilla_guion_clase, self.casilla_resumen,
            self.casilla_ecuaciones,
        ):
            casilla.toggled.connect(self._programar_guardado)

        # Lo que cambia la previsión de coste: modelo, modo, páginas y cupos.
        self.combo_modelo.currentTextChanged.connect(self._actualizar_prevision)
        self.combo_modo.currentIndexChanged.connect(self._actualizar_prevision)
        self.campo_paginas.textChanged.connect(self._actualizar_prevision)
        for spin in (self.spin_tokens, self.spin_lote, self.spin_diapositivas):
            spin.valueChanged.connect(self._actualizar_prevision)
        self.casilla_planificar.toggled.connect(self._actualizar_prevision)
        self.casilla_ecuaciones.toggled.connect(self._actualizar_prevision)
        self.spin_preguntas.valueChanged.connect(self._programar_guardado)
        self.combo_preguntas.currentIndexChanged.connect(self._programar_guardado)

    def _programar_guardado(self, *_) -> None:
        if not self._cargando:
            self._guardado.start()

    def _refrescar_vista_plantilla(self, *_) -> None:
        """Dibuja la miniatura de la plantilla elegida."""
        try:
            plantilla = cargar_plantilla(self._plantilla_elegida())
        except ErrorDeUso:
            plantilla = None
        self.vista_plantilla.mostrar(plantilla)
        texto = plantilla.descripcion if plantilla else ""
        if self.vista_plantilla.aviso_fuente:
            texto = f"{texto}\n{self.vista_plantilla.aviso_fuente}".strip()
        self.descripcion_plantilla.setText(texto)

    def _cargar_valores(self) -> None:
        """Rellena el formulario con lo guardado en las preferencias."""
        self._cargando = True
        a = self.ajustes
        guardada = a.carpeta("carpeta_salidas")
        self._poner_ruta(self.campo_carpeta, str(guardada) if guardada else "")
        self.campo_paginas.setText(str(a.obtener("paginas")))
        self._esfuerzo_deseado = str(a.obtener("effort"))
        self._modelo_anterior = ""
        self.combo_modelo.setCurrentText(str(a.obtener("modelo")))
        self._al_cambiar_modelo()
        voc.elegir(self.combo_detalle, str(a.obtener("detalle_pdf")))
        voc.elegir(self.combo_verbosidad, str(a.obtener("verbosidad")))
        voc.elegir(self.combo_servicio, str(a.obtener("servicio")))
        self.casilla_pro.setChecked(bool(a.obtener("modo_pro")))
        self.spin_tokens.setValue(int(a.obtener("max_tokens")))
        indice = self.combo_modo.findData(str(a.obtener("modo")))
        self.combo_modo.setCurrentIndex(max(0, indice))
        self.spin_lote.setValue(int(a.obtener("paginas_por_lote")))
        self.spin_diapositivas.setValue(int(a.obtener("max_diapositivas")))
        voc.elegir(self.combo_idioma, str(a.obtener("idioma")))
        self.campo_publico.setText(str(a.obtener("publico")))
        self.campo_tono.setText(str(a.obtener("tono")))
        self.casilla_notas.setChecked(bool(a.obtener("notas")))
        self.casilla_indice.setChecked(bool(a.obtener("indice")))
        self.casilla_cierre.setChecked(bool(a.obtener("cierre")))
        self.casilla_figuras.setChecked(bool(a.obtener("figuras")))
        self.casilla_hueco.setChecked(bool(a.obtener("figuras_hueco")))
        self.casilla_hueco.setEnabled(self.casilla_figuras.isChecked())
        self.casilla_svg.setChecked(bool(a.obtener("figuras_vectoriales")))
        self._actualizar_casilla_svg()
        self._actualizar_casilla_ecuaciones()
        self.campo_instrucciones.setPlainText(str(a.obtener("instrucciones")))
        self.casilla_guion.setChecked(bool(a.obtener("guardar_guion")))
        self.casilla_planificar.setChecked(bool(a.obtener("planificar")))
        self.casilla_verificar.setChecked(bool(a.obtener("verificar")))
        self.casilla_ecuaciones.setChecked(bool(a.obtener("ecuaciones_editables")))
        self.casilla_repaso.setChecked(bool(a.obtener("repasar_guion")))
        self.casilla_guion_clase.setChecked(bool(a.obtener("guion_de_clase")))
        self.casilla_resumen.setChecked(bool(a.obtener("resumen")))
        self.spin_preguntas.setValue(int(a.obtener("preguntas") or 0))
        destino = str(a.obtener("preguntas_destino") or "diapositivas")
        posicion = self.combo_preguntas.findData(destino)
        self.combo_preguntas.setCurrentIndex(max(0, posicion))
        self._cargar_color(str(a.obtener("color")), bool(a.obtener("usar_color")))
        self._mostrar_avanzado(bool(a.obtener("avanzado_abierto")))
        abiertas = a.obtener("secciones_abiertas")
        for clave in self._secciones:
            self.abrir_seccion(clave, clave in abiertas)
        self._cargando = False

    def _guardar_valores(self) -> None:
        """Recuerda los parámetros para la próxima vez."""
        modelo = self.combo_modelo.currentText().strip()
        if catalogo.proveedor_de(modelo):  # para volver a él al elegir ese proveedor
            self.ajustes.fijar(f"modelo_{catalogo.proveedor_de(modelo)}", modelo)
        self.ajustes.guardar_varios(
            {
                "carpeta_salidas": self.campo_carpeta.text().strip(),
                "modelo": self.combo_modelo.currentText().strip(),
                "effort": voc.valor(self.combo_effort),
                "max_tokens": self.spin_tokens.value(),
                "modo": self.combo_modo.currentData(),
                "paginas_por_lote": self.spin_lote.value(),
                "max_diapositivas": self.spin_diapositivas.value(),
                "idioma": self._idioma(),
                "publico": self.campo_publico.text().strip(),
                "tono": self.campo_tono.text().strip(),
                "notas": self.casilla_notas.isChecked(),
                "indice": self.casilla_indice.isChecked(),
                "cierre": self.casilla_cierre.isChecked(),
                "figuras": self.casilla_figuras.isChecked(),
                "detalle_pdf": voc.valor(self.combo_detalle),
                "verbosidad": voc.valor(self.combo_verbosidad),
                "servicio": voc.valor(self.combo_servicio),
                "modo_pro": self.casilla_pro.isChecked(),
                "figuras_hueco": self.casilla_hueco.isChecked(),
                "figuras_vectoriales": self.casilla_svg.isChecked(),
                "avanzado_abierto": self.boton_avanzado.isChecked(),
                "secciones_abiertas": self._secciones_abiertas(),
                "instrucciones": self.campo_instrucciones.toPlainText().strip(),
                "perfil": self.combo_perfil.currentText(),
                "guardar_guion": self.casilla_guion.isChecked(),
                "planificar": self.casilla_planificar.isChecked(),
                "verificar": self.casilla_verificar.isChecked(),
                "ecuaciones_editables": self.casilla_ecuaciones.isChecked(),
                "repasar_guion": self.casilla_repaso.isChecked(),
                "guion_de_clase": self.casilla_guion_clase.isChecked(),
                "resumen": self.casilla_resumen.isChecked(),
                "preguntas": self.spin_preguntas.value(),
                "preguntas_destino": str(self.combo_preguntas.currentData() or "diapositivas"),
                "plantilla": self._plantilla_elegida(),
                "paginas": self.campo_paginas.text().strip(),
                "usar_color": self.casilla_color.isChecked(),
                "color": self.color_elegido,
            }
        )

    def restablecer_parametros(self) -> None:
        """Devuelve el formulario a los valores de fábrica."""
        for clave, valor in aj.POR_DEFECTO.items():
            if clave not in {"recientes", "claves_llavero"}:
                self.ajustes.fijar(clave, valor)
        self._cargar_valores()
        self.recargar_plantillas()
        self.statusBar().showMessage("Parámetros restablecidos", 4000)

    def _plantilla_elegida(self) -> str:
        texto = self.combo_plantilla.currentText()
        return "" if texto == SIN_PLANTILLA else texto

    def _elegir_carpeta_salida(self) -> None:
        carpeta = QFileDialog.getExistingDirectory(
            self, "Dónde se guardan las presentaciones", self.campo_carpeta.text()
        )
        if carpeta:
            self._poner_ruta(self.campo_carpeta, carpeta)

    def _cargar_color(self, hexadecimal: str, activo: bool) -> None:
        """Deja el selector de color en un estado coherente (y lo recuerda)."""
        self.color_elegido = hexadecimal.lstrip("#").upper() if activo else ""
        self.casilla_color.setChecked(activo)
        self.boton_color.setEnabled(activo)
        if self.color_elegido:
            self.boton_color.setText(f"#{self.color_elegido}")
            self.muestra_color.setStyleSheet(
                f"background:#{self.color_elegido};"
                f"border:1px solid {estilo.borde(self).name()}; border-radius:4px;"
            )
        else:
            self.boton_color.setText("Elegir…")
        self.muestra_color.setVisible(activo and bool(self.color_elegido))

    def _al_cambiar_casilla_color(self, activa: bool) -> None:
        # Al desmarcar se olvida el color, y el botón vuelve a decir «Elegir…»
        # en vez de quedarse con un hexadecimal que ya no se usa.
        self._cargar_color(self.color_elegido, activa)

    def _elegir_color(self) -> None:
        inicial = QColor(f"#{self.color_elegido}") if self.color_elegido else estilo.color("acento", self)
        color = QColorDialog.getColor(inicial, self, "Color principal")
        if color.isValid():
            self._cargar_color(color.name(), True)
            self._programar_guardado()

    def recargar_plantillas(self) -> None:
        """Vuelve a mirar la carpeta de plantillas y rehace el desplegable."""
        nucleo.DIR_PLANTILLAS = self.ajustes.carpeta("carpeta_plantillas")
        elegida = self._plantilla_elegida() or str(self.ajustes.obtener("plantilla"))
        estaba_cargando, self._cargando = self._cargando, True
        try:
            self.combo_plantilla.clear()
            self.combo_plantilla.addItem(SIN_PLANTILLA)
            for nombre in plantillas_disponibles():
                self.combo_plantilla.addItem(nombre)
            if elegida:
                indice = self.combo_plantilla.findText(elegida)
                self.combo_plantilla.setCurrentIndex(max(0, indice))
        finally:
            self._cargando = estaba_cargando
        self._refrescar_vista_plantilla()

    def _extras_elegidos(self) -> list[str]:
        """Los documentos extra marcados, con los nombres que entiende el motor."""
        elegidos = []
        if self.casilla_guion_clase.isChecked():
            elegidos.append("guion-clase")
        if self.casilla_resumen.isChecked():
            elegidos.append("resumen")
        return elegidos

    def _actualizar_resumen_bloques(self) -> None:
        """La línea que resume, junto al botón, qué bloques hay fijados."""
        if not self.bloques:
            self.resumen_bloques.setText("Los decide el modelo")
            return
        primero = self.bloques[0]
        if len(primero) > 28:
            primero = primero[:27] + "…"
        resto = f" (+{len(self.bloques) - 1})" if len(self.bloques) > 1 else ""
        self.resumen_bloques.setText(f"{len(self.bloques)} · {primero}{resto}")
        self.resumen_bloques.setToolTip("\n".join(f"· {b}" for b in self.bloques))

    def _contar_figuras_elegidas(self) -> None:
        """Deja constancia en el registro de lo que se ha decidido en la galería."""
        if not self.figuras_excluidas and not self.figuras_elegidas:
            self._al_registrar("Figuras: sin descartes; se usa la mejor de cada página.")
            return
        partes = []
        if self.figuras_excluidas:
            partes.append(f"{len(self.figuras_excluidas)} descartada(s)")
        if self.figuras_elegidas:
            paginas = nucleo.rangos(sorted(self.figuras_elegidas))
            partes.append(f"elegida a mano en {paginas}")
        self._al_registrar("Figuras: " + " · ".join(partes) + ".")
