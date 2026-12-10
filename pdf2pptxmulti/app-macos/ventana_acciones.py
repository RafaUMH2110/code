"""
Acciones de menú y botones que no lanzan una conversión: abrir, copiar, carpetas, diálogos.

Se mezcla en `Ventana` (ventana.py); todos los métodos usan `self` de la ventana.
"""

from __future__ import annotations

import platform
import subprocess
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import (
    QDesktopServices,
)
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QMessageBox,
)

import ajustes as aj
import diagnostico
import requisitos
import opciones_modelo as om
import vocabulario as voc
from dialogos import (
    DialogoBloques,
    DialogoHistorial,
    DialogoPreferencias,
)
from galeria import DialogoGaleria
from motor import ErrorDeUso, analizar_pdf
from motor import pdf_a_pptx as nucleo


from ventana_comun import VERSION
from visor_ayuda import VisorAyuda


class AccionesMixin:
    """Acciones de menú y botones que no lanzan una conversión: abrir, copiar, carpetas, diálogos."""

    def abrir_pdf(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Elige un PDF", str(self.ajustes.obtener("ultima_carpeta_pdf")), "Documentos PDF y texto (*.pdf *.md *.markdown *.txt)"
        )
        if ruta:
            self.cargar_pdf(Path(ruta))

    def cargar_pdf(self, ruta: Path) -> None:
        """Pone el PDF en el formulario y enseña sus datos. Un .md o .txt se pasa antes a PDF."""
        if ruta.suffix.lower() in nucleo.SUFIJOS_DE_TEXTO:
            try:
                ruta = nucleo.texto_a_pdf(ruta)
            except (ErrorDeUso, OSError) as exc:
                QMessageBox.warning(self, "Leer texto", str(exc))
                return
            self.statusBar().showMessage(f"Texto convertido a PDF: {ruta.name}", 8000)
        self._poner_ruta(self.campo_pdf, str(ruta))
        self._al_cambiar_pdf()

    def _al_cambiar_desde_pptx(self, copiar: bool) -> None:
        """Copiando un PowerPoint no hay modelo, guion ni plantilla: se apaga lo suyo."""
        for control in (*self.grupos_de_redaccion, self.casilla_guion, self.casilla_planificar,
                        self.casilla_repaso, self.casilla_verificar):
            control.setEnabled(not copiar)
        self._actualizar_casilla_ecuaciones()
        ocupado = self.hilo is not None and self.hilo.isRunning()
        self.boton_guion.setEnabled(not copiar and not ocupado)
        self.boton_regenerar.setEnabled(not ocupado)
        if self._info_pdf is not None:
            self._al_cambiar_pdf()  # repinta el aviso y la previsión
        else:
            self._actualizar_prevision()

    def _nombre_desde_pdf(self, ruta: Path) -> None:
        """
        Pone el nombre de salida según el PDF, sin pisar uno escrito a mano:
        solo se cambia si está vacío o si es el que se puso solo con el PDF anterior.
        """
        actual = self.campo_nombre.text().strip()
        automatico = getattr(self, "_nombre_automatico", "")
        if not actual or actual == automatico:
            nuevo = ruta.with_suffix(".pptx").name
            self.campo_nombre.setText(nuevo)
            self._nombre_automatico = nuevo

    def _al_cambiar_pdf(self) -> None:
        texto = self.campo_pdf.text().strip()
        if texto != getattr(self, "_pdf_anterior", None):
            # Las figuras descartadas eran de aquel documento, no de este.
            self.figuras_excluidas.clear()
            self.figuras_elegidas.clear()
            self.bloques.clear()
            self._actualizar_resumen_bloques()
            self._pdf_anterior = texto
            self._olvidar_guion_por_repasar()  # era de aquel documento
        if not texto:
            self._info_pdf = None
            self._pintar_info_pdf("Ningún PDF elegido todavía.", "atenuado")
            self._actualizar_prevision()
            self._actualizar_boton_galeria()
            return
        ruta = Path(texto).expanduser()
        if ruta.is_file():
            # En macOS esto pone el icono del documento en la barra de título.
            self.setWindowFilePath(str(ruta))
            self.setWindowTitle(f"PDF2PPTXMulti — {ruta.name}")
            self.ajustes.fijar("ultima_carpeta_pdf", str(ruta.parent))
            self._nombre_desde_pdf(ruta)
        try:
            info = analizar_pdf(ruta, self.campo_contrasena.text() or None)
        except ErrorDeUso as exc:
            self._info_pdf = None
            self._pintar_info_pdf(f"⚠ {exc}", "error")
            if "contraseña" in str(exc).lower():
                self.abrir_seccion("entrada")
            self._actualizar_prevision()
            self._actualizar_boton_galeria()
            return
        self._info_pdf = info
        resumen = (
            f"{info.paginas} páginas · {info.megabytes:.1f} MB · "
            f"~{info.caracteres_por_pagina:.0f} caracteres por página"
        )
        if info.parece_escaneado and not self.casilla_desde_pptx.isChecked():
            self._pintar_info_pdf(resumen + " · parece escaneado, se leerá como imagen", "aviso")
        else:
            self._pintar_info_pdf(resumen, "exito")
        self.ajustes.anotar_reciente(ruta)
        self._actualizar_prevision()
        self._actualizar_boton_galeria()

    def _actualizar_boton_galeria(self, *_) -> None:
        # Basta con tener un PDF: mirar las figuras no exige haber marcado antes
        # que se lleven a las diapositivas.
        self.boton_galeria.setEnabled(self._info_pdf is not None)

    def _mostrar_avanzado(self, abierto: bool) -> None:
        """Pliega o despliega esfuerzo, tokens, lote y máximo de diapositivas."""
        admite = om.parametros_que_admite(self.combo_modelo.currentText().strip())
        solo_si = {
            self.combo_detalle: admite["detalle_pdf"],
            self.combo_verbosidad: admite["verbosidad"],
            self.combo_servicio: admite["servicio"],
            self.casilla_pro: admite["modo_pro"],
        }
        for campo in self._filas_avanzadas:
            self._form_modelo.setRowVisible(campo, abierto and solo_si.get(campo, True))
        self.boton_avanzado.setText(("▾ " if abierto else "▸ ") + "Avanzado")
        self.resumen_avanzado.setVisible(not abierto)
        if hasattr(self, "area_parametros"):  # cambia lo que ocupa: se ajusta de nuevo
            self._nivel_compacto = None
            self._programar_ajuste()
        if self.boton_avanzado.isChecked() != abierto:
            self.boton_avanzado.setChecked(abierto)
        self._equilibrar_columnas()
        self._actualizar_resumen_avanzado()
        if getattr(self, "_guardado", None) is not None:  # aún no existe al construir el formulario
            self._programar_guardado()

    def _actualizar_resumen_avanzado(self, *_) -> None:
        """Con la sección plegada, sus valores se leen de un vistazo."""
        propios = self._parametros_del_proveedor()
        extras = "".join(
            f" · {texto}"
            for texto, puesto in (("flex", propios["servicio"] == "flex"), ("pro", propios["modo_pro"]))
            if puesto
        )
        self.resumen_avanzado.setText(
            f"{voc.valor(self.combo_effort)} · {self.spin_tokens.value():,} tokens · "
            f"{self.spin_lote.value()} págs./lote · {self.spin_diapositivas.value() or 'auto'} diap."
            .replace(",", ".") + extras
        )

    def _caben_ecuaciones(self) -> bool:
        """Hay fórmulas que escribir: copiando un PowerPoint o llevando las figuras."""
        return self.casilla_desde_pptx.isChecked() or (
            self.casilla_figuras.isChecked() and not self.casilla_hueco.isChecked()
        )

    def _actualizar_casilla_ecuaciones(self, *_) -> None:
        self.casilla_ecuaciones.setEnabled(self._caben_ecuaciones())

    def _actualizar_casilla_svg(self, *_) -> None:
        """El SVG solo tiene sentido con figuras de verdad (no con «hueco»)."""
        self.casilla_svg.setEnabled(
            self.casilla_figuras.isChecked() and not self.casilla_hueco.isChecked()
        )

    def ver_figuras(self) -> None:
        """Abre la galería para descartar figuras y elegir la buena de cada página."""
        texto = self.campo_pdf.text().strip()
        if not texto:
            return
        try:
            paginas = self._rango_paginas()
        except ErrorDeUso as exc:
            QMessageBox.warning(self, "Parámetros", str(exc))
            return
        dialogo = DialogoGaleria(
            self,
            Path(texto).expanduser(),
            self.campo_contrasena.text() or None,
            paginas,
            self.figuras_excluidas,
            self.figuras_elegidas,
        )
        if not dialogo.exec():
            return
        self.figuras_excluidas = dialogo.excluidas()
        self.figuras_elegidas = dialogo.elegidas()
        # Quien acepta una selección de figuras las quiere en la presentación.
        self.casilla_figuras.setChecked(True)
        self._contar_figuras_elegidas()

    def convertir_carpeta(self) -> None:
        """Convierte todos los PDF de una carpeta con los parámetros de ahora."""
        if self.casilla_desde_pptx.isChecked():
            QMessageBox.information(
                self,
                "Convertir una carpeta",
                "«El PDF viene de un PowerPoint» solo vale para un PDF cada vez.\n"
                "Desmárcala para convertir una carpeta.",
            )
            return
        if self._ocupado():
            return
        carpeta = QFileDialog.getExistingDirectory(
            self, "Elige la carpeta con los PDF", str(self.ajustes.obtener("ultima_carpeta_pdf"))
        )
        if not carpeta:
            return
        try:
            peticion = self._peticion_base()
        except ErrorDeUso as exc:
            QMessageBox.warning(self, "Parámetros", str(exc))
            return
        peticion.pdf = None  # cada fichero pone el suyo
        peticion.salida = None  # y cada uno su nombre
        peticion.tarea = "convertir"
        if not peticion.clave_api:
            self._avisar_sin_clave()
            return

        from cola import DialogoCola

        if self.dialogo_cola is not None:
            self.dialogo_cola.close()
        dialogo = DialogoCola(self, Path(carpeta), peticion)
        # Ventana independiente y no modal: con ella abierta se cambian los parámetros,
        # y la principal puede ponerse delante.
        dialogo.setWindowFlags(Qt.WindowType.Window)
        dialogo.setModal(False)
        dialogo.accepted.connect(lambda: self._convertir_lo_preparado(dialogo))
        self.dialogo_cola = dialogo
        # A la derecha de la principal, o hasta donde dé la pantalla, para no taparla.
        pantalla = self.screen().availableGeometry()
        dialogo.move(
            min(self.frameGeometry().right() + 8, pantalla.right() - dialogo.width()),
            max(pantalla.top(), self.frameGeometry().top()),
        )
        dialogo.show()

    def _convertir_lo_preparado(self, dialogo) -> None:
        """Lanza la cola con los parámetros que haya en la ventana en este momento."""
        if not dialogo.rutas or self._ocupado():
            return
        try:
            peticion = self._peticion_base()
        except ErrorDeUso as exc:
            QMessageBox.warning(self, "Parámetros", str(exc))
            dialogo.show()
            return
        if not peticion.clave_api:
            self._avisar_sin_clave()
            return
        peticion.pdf = None
        peticion.salida = None
        peticion.tarea = "convertir"
        peticion.modo_lote = dialogo.casilla_lote.isChecked()
        if dialogo.decisiones:  # quien decide sobre figuras las quiere
            peticion.figuras = True
        self._arrancar_cola(peticion, dialogo.rutas, dialogo.carpeta, dialogo.decisiones)

    def vaciar_cache(self) -> None:
        """Borra lo guardado de conversiones anteriores y lo leído de las ecuaciones."""
        cuantas, megas = nucleo.tamano_cache()
        ecuaciones = nucleo.hay_cache_ecuaciones()
        if not cuantas and not ecuaciones:
            QMessageBox.information(
                self,
                "La caché está vacía",
                "No hay nada guardado todavía. Se guarda cada lote en cuanto el modelo "
                "lo devuelve, para no volver a pagarlo si repites la conversión o si "
                "esta se corta a la mitad.",
            )
            return
        partes = []
        if cuantas:
            partes.append(f"{cuantas} conversión(es) guardadas, {megas:.1f} MB")
        if ecuaciones:
            partes.append("las ecuaciones que el modelo ya leyó")
        respuesta = QMessageBox.question(
            self,
            "Borrar la caché",
            f"Hay {' y '.join(partes)}.\n\n"
            "Si la borras, repetir cualquiera de ellas volverá a costar lo que costó. "
            "No se borra ninguna presentación ni ningún guion.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        borradas = nucleo.vaciar_cache()
        leidas = nucleo.vaciar_cache_ecuaciones()
        self._al_registrar(
            f"Caché borrada: {borradas} conversión(es)" + (" y las ecuaciones leídas." if leidas else ".")
        )

    def editar_plantilla(self) -> None:
        """Abre el editor con la plantilla que está puesta ahora."""
        from editor_plantilla import DialogoEditorPlantilla

        try:
            plantilla = nucleo.cargar_plantilla(self.combo_plantilla.currentText())
        except ErrorDeUso as exc:
            QMessageBox.warning(self, "Plantilla", str(exc))
            return
        dialogo = DialogoEditorPlantilla(self, plantilla)
        if not dialogo.exec() or dialogo.guardada is None:
            return
        nombre = dialogo.guardada.stem
        self._al_registrar(f"Plantilla «{nombre}» guardada en {dialogo.guardada}")
        self.recargar_plantillas()
        posicion = self.combo_plantilla.findText(nombre)
        if posicion >= 0:
            self.combo_plantilla.setCurrentIndex(posicion)

    def ver_historial(self) -> None:
        """Abre el historial de conversiones."""
        DialogoHistorial(self).exec()

    def elegir_bloques(self) -> None:
        """Abre el diálogo de bloques temáticos y guarda lo que se decida."""
        texto = self.campo_pdf.text().strip()
        dialogo = DialogoBloques(
            self,
            Path(texto).expanduser() if texto else None,
            self.campo_contrasena.text() or None,
            self.bloques,
        )
        if not dialogo.exec():
            return
        self.bloques = dialogo.bloques()
        self._actualizar_resumen_bloques()
        if self.bloques:
            self._al_registrar(f"Bloques fijados ({len(self.bloques)}): " + " · ".join(self.bloques))
        else:
            self._al_registrar("Bloques: los decide el modelo.")

    def abrir_asistente(self) -> None:
        """Abre el asistente de configuración y refresca lo que pudo cambiar."""
        from asistente import DialogoAsistente

        dialogo = DialogoAsistente(self, self.ajustes, self.carpeta_app)
        dialogo.exec()
        elegida = self.ajustes.carpeta("carpeta_salidas")
        self._poner_ruta(self.campo_carpeta, str(elegida) if elegida else "")
        self.recargar_claves()

    def asistente_si_toca(self) -> bool:
        """
        Abre el asistente la primera vez que se arranca sin ninguna clave.

        Quien ya tiene clave (usuarios de antes) no lo necesita: se marca como
        visto sin enseñárselo, y sigue disponible en Ayuda.
        """
        if self.ajustes.obtener("asistente_visto"):
            return False
        if aj.claves_disponibles(self.carpeta_app):
            self.ajustes.fijar("asistente_visto", True)
            return False
        self.abrir_asistente()
        return True

    def al_arrancar(self) -> None:
        """Con la ventana ya visible: requisitos y, la primera vez, el asistente."""
        self.revisar_requisitos_al_arrancar()
        self.asistente_si_toca()

    def _requisitos(self) -> list[requisitos.Requisito]:
        return requisitos.comprobar(
            nucleo.carpeta_de_datos(),
            self.ajustes.carpeta("carpeta_salidas"),
            bool(aj.claves_disponibles(self.carpeta_app)),
        )

    def revisar_requisitos_al_arrancar(self) -> None:
        """Lo que impide trabajar, en una ventana; lo demás, anotado en el registro."""
        lista = self._requisitos()
        pegas = [r for r in lista if r.estado != requisitos.OK]
        if pegas:
            self._al_registrar("Requisitos:\n" + requisitos.texto(pegas))
        graves = [r for r in pegas if r.estado == requisitos.ERROR]
        if graves:
            QMessageBox.warning(self, "Requisitos que no se cumplen", requisitos.texto(graves))

    def comprobar_requisitos(self) -> None:
        """Ayuda → Comprobar requisitos…: la lista entera."""
        lista = self._requisitos()
        mal = sum(r.estado == requisitos.ERROR for r in lista)
        regular = sum(r.estado == requisitos.AVISO for r in lista)
        caja = QMessageBox(self)
        caja.setWindowTitle("Requisitos")
        caja.setIcon(QMessageBox.Icon.Warning if mal else QMessageBox.Icon.Information)
        caja.setText(
            f"{mal} requisito(s) sin cumplir y {regular} aviso(s)." if mal or regular
            else "Se cumple todo lo que se puede comprobar."
        )
        caja.setInformativeText(requisitos.texto(lista))
        caja.addButton(QMessageBox.StandardButton.Close)
        caja.exec()

    def exportar_resultado_a_pdf(self) -> None:
        """La última presentación generada, como PDF a su lado (con LibreOffice)."""
        if self.ultima_salida is None or not self.ultima_salida.is_file():
            QMessageBox.information(self, "Exportar a PDF", "Todavía no hay ninguna presentación generada.")
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            pdf = nucleo.exportar_a_pdf(self.ultima_salida)
        except (ErrorDeUso, OSError) as exc:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Exportar a PDF", str(exc))
            return
        QApplication.restoreOverrideCursor()
        self._al_registrar(f"✓ PDF: {pdf}")
        self.statusBar().showMessage(f"Exportado {pdf.name}", 8000)

    def abrir_registros(self) -> None:
        """La carpeta con el registro de cada conversión."""
        carpeta = nucleo.carpeta_de_registros()
        carpeta.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(carpeta)))

    def abrir_carpeta_plantillas(self) -> None:
        carpeta = self.ajustes.carpeta("carpeta_plantillas")
        if carpeta is None or not carpeta.is_dir():
            QMessageBox.information(
                self,
                "Plantillas",
                "No has elegido ninguna carpeta de plantillas, así que se usan "
                "las que vienen con el programa.\n\nPara añadir las tuyas, "
                "elige una carpeta en Preferencias → Carpetas.",
            )
            return
        self._abrir_en_finder(carpeta)

    def _carpeta_de_guiones(self) -> str:
        """Los guiones se guardan en «json/», junto a las presentaciones: se empieza ahí si existe."""
        base = self._carpeta_de_partida()
        if base and (Path(base).expanduser() / "json").is_dir():
            return str(Path(base).expanduser() / "json")
        return base

    def _carpeta_de_partida(self) -> str:
        """Por dónde empiezan los diálogos de fichero: lo que haya más a mano."""
        for candidata in (
            self.campo_carpeta.text().strip(),
            str(Path(self.campo_pdf.text().strip()).expanduser().parent)
            if self.campo_pdf.text().strip()
            else "",
        ):
            if candidata and Path(candidata).expanduser().is_dir():
                return candidata
        return ""

    def abrir_carpeta_salidas(self) -> None:
        escrita = self.campo_carpeta.text().strip()
        if not escrita:
            # Sin carpeta fija, la presentación va junto a su PDF: se abre esa.
            pdf = self.campo_pdf.text().strip()
            if not pdf:
                QMessageBox.information(
                    self,
                    "Carpeta",
                    "No hay carpeta de salidas, así que cada presentación se "
                    "guarda junto a su PDF. Elige un PDF y vuelve a intentarlo.",
                )
                return
            escrita = str(Path(pdf).expanduser().parent)
        carpeta = Path(escrita).expanduser()
        if not carpeta.is_dir():
            QMessageBox.information(
                self, "Carpeta", f"Todavía no existe:\n{carpeta}\n\nSe crea al guardar la primera."
            )
            return
        self._abrir_en_finder(carpeta)

    def abrir_resultado(self) -> None:
        if self.ultima_salida and self.ultima_salida.is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.ultima_salida)))

    def ver_diapositivas(self) -> None:
        """Abre el visor de miniaturas con el último resultado."""
        vista = getattr(self, "vista_resultado", None)
        if not vista:
            return
        from vista_resultado import DialogoDiapositivas

        guion, plantilla = vista
        nombre = self.ultima_salida.name if self.ultima_salida else ""
        DialogoDiapositivas(self, guion, plantilla, nombre, self.ultima_salida).exec()

    def mostrar_en_finder(self) -> None:
        if not (self.ultima_salida and self.ultima_salida.is_file()):
            QMessageBox.information(self, "Resultado", "Todavía no hay ninguna presentación generada.")
            return
        if platform.system() == "Darwin":
            subprocess.run(["/usr/bin/open", "-R", str(self.ultima_salida)], check=False)
        else:
            self._abrir_en_finder(self.ultima_salida.parent)

    @staticmethod
    def _abrir_en_finder(carpeta: Path) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(carpeta)))

    def _abrir_doc(self, relativo: str) -> None:
        # Empaquetada, los manuales viajan dentro del .app; sin empaquetar
        # están junto al programa. Se miran los dos sitios: así la ayuda
        # funciona igual desde VS Code que desde ~/Applications.
        for carpeta in (aj.carpeta_de_recursos(), self.carpeta_app):
            ruta = carpeta / relativo
            if ruta.is_file() and self._mostrar_ayuda(ruta):
                return
        QMessageBox.information(
            self,
            "Ayuda",
            f"No encuentro {relativo}.\n\nSi has construido la app tú, "
            "vuelve a construirla con su construir_app.sh: los manuales van dentro.",
        )

    def _mostrar_ayuda(self, ruta: Path) -> bool:
        """Enseña el manual en la ventana de ayuda, que es una sola y no bloquea."""
        if getattr(self, "visor_ayuda", None) is None:
            carpetas = (aj.carpeta_de_recursos(), self.carpeta_app)
            self.visor_ayuda = VisorAyuda(self, carpetas, self.ajustes)
        if not self.visor_ayuda.abrir(ruta):
            return False
        self.visor_ayuda.show()
        self.visor_ayuda.raise_()
        self.visor_ayuda.activateWindow()
        return True

    def preferencias(self) -> None:
        dialogo = DialogoPreferencias(self, self.ajustes, self.carpeta_app)
        # La clave que se vaya a pegar suele ser la del proveedor elegido en la ventana.
        voc.elegir(dialogo.combo_proveedor, self._proveedor_actual())
        if dialogo.exec():
            elegida = self.ajustes.carpeta("carpeta_salidas")
            self._poner_ruta(self.campo_carpeta, str(elegida) if elegida else "")
            self.recargar_plantillas()
            self.recargar_claves()
            self.aplicar_letras()

    def copiar_orden(self) -> None:
        """Pone en el portapapeles la orden de terminal equivalente."""
        QApplication.clipboard().setText(self._orden_equivalente())
        self.statusBar().showMessage("Orden copiada al portapapeles", 4000)

    def copiar_registro(self) -> None:
        QApplication.clipboard().setText(self.registro.toPlainText())
        self.statusBar().showMessage("Registro copiado", 4000)

    def copiar_diagnostico(self) -> None:
        """Versiones, sistema y registro, listos para pegar en un correo."""
        texto = diagnostico.texto_diagnostico(
            VERSION, self.registro.toPlainText(), nucleo.VERSION
        )
        QApplication.clipboard().setText(texto)
        self.statusBar().showMessage("Diagnóstico copiado al portapapeles", 4000)

    def registro_limpiar(self) -> None:
        self.registro.clear()
