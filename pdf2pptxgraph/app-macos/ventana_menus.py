"""
La barra de menús y los menús que cambian (recientes, plantillas).

Se mezcla en `Ventana` (ventana.py); todos los métodos usan `self` de la ventana.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QKeySequence,
)

import ajustes as aj
from dialogos import (
    mostrar_acerca_de,
)


from motor import pdf_a_pptx as nucleo
from ventana_comun import VERSION


class MenusMixin:
    """La barra de menús y los menús que cambian (recientes, plantillas)."""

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
        archivo.addAction(self._accion("Convertir una carpeta…", self.convertir_carpeta, "Ctrl+Shift+F"))
        # Activa solo cuando la última carpeta dejó PDF sin convertir (ventana_cola.py).
        self.accion_repetir_carpeta = self._accion(
            "Repetir los de la carpeta que no salieron", self.repetir_carpeta
        )
        self.accion_repetir_carpeta.setEnabled(False)
        archivo.addAction(self.accion_repetir_carpeta)
        archivo.addAction(self._accion("Construir desde un guion…", self.desde_guion, "Ctrl+Shift+O"))
        archivo.addAction(self._accion("Unir varios PDF…", self.unir_varios_pdf))
        archivo.addAction(self._accion("Traducir un guion…", self.traducir_un_guion))
        archivo.addAction(self._accion("Modificar un guion con palabras…", self.modificar_un_guion))
        archivo.addAction(self._accion("Comparar dos modelos…", self.comparar_modelos_con_el_pdf))
        if not aj.ES_MAC:  # necesita LibreOffice, que en el Mac no se usa
            archivo.addAction(self._accion("Exportar el resultado a PDF", self.exportar_resultado_a_pdf))
        archivo.addSeparator()
        archivo.addAction(self._accion("Abrir la carpeta de salidas", self.abrir_carpeta_salidas))
        archivo.addAction(
            self._accion(
                "Mostrar el resultado en el Finder" if aj.ES_MAC else "Abrir la carpeta del resultado",
                self.mostrar_en_finder,
                "Ctrl+Shift+J",
            )
        )
        archivo.addSeparator()
        archivo.addAction(
            self._accion("Historial de conversiones…", self.ver_historial, "Ctrl+Shift+H")
        )
        archivo.addAction(self._accion("Borrar la caché…", self.vaciar_cache))
        archivo.addSeparator()
        archivo.addAction(
            self._accion("Preferencias…", self.preferencias, "Ctrl+,", QAction.MenuRole.PreferencesRole)
        )
        archivo.addAction(self._accion("Salir", self.close, "Ctrl+Q", QAction.MenuRole.QuitRole))

        edicion = barra.addMenu("&Edición")
        edicion.addAction(self._accion("Copiar la orden equivalente", self.copiar_orden, "Ctrl+Shift+C"))
        edicion.addAction(self._accion("Copiar el registro", self.copiar_registro, "Ctrl+Shift+L"))
        edicion.addAction(self._accion("Limpiar el registro", self.registro_limpiar, "Ctrl+K"))
        edicion.addSeparator()
        edicion.addAction(self._accion("Restablecer los parámetros", self.restablecer_parametros))

        ver = barra.addMenu("&Ver")
        self.accion_ver_registro = QAction("Mostrar el registro", self)
        self.accion_ver_registro.setCheckable(True)
        self.accion_ver_registro.setChecked(True)
        self.accion_ver_registro.setShortcut(QKeySequence("Ctrl+L"))
        self.accion_ver_registro.toggled.connect(self.registro.setVisible)
        ver.addAction(self.accion_ver_registro)

        self.menu_plantillas = barra.addMenu("&Plantillas")
        self.menu_plantillas.aboutToShow.connect(self._rellenar_menu_plantillas)
        self.menu_plantillas.addAction(
            self._accion("Editar la plantilla elegida…", self.editar_plantilla, "Ctrl+Shift+E")
        )

        ejecutar = barra.addMenu("&Ejecutar")
        ejecutar.addAction(self._accion("Convertir", self.convertir, "Ctrl+R"))
        ejecutar.addAction(self._accion("Solo el guion", self.solo_guion, "Ctrl+Shift+R"))
        ejecutar.addAction(self._accion("Cancelar", self.cancelar, "Ctrl+."))

        ayuda = barra.addMenu("A&yuda")
        if not aj.ES_MAC:
            ayuda.addAction(self._accion("Manual para Linux", lambda: self._abrir_doc("MANUAL_LINUX.md")))
        ayuda.addAction(self._accion("Manual de la app", lambda: self._abrir_doc("MANUAL.md")))
        ayuda.addAction(
            self._accion("Manual para programarla", lambda: self._abrir_doc("MANUAL_VSCODE.md"))
        )
        ayuda.addAction(self._accion("Guía del código", lambda: self._abrir_doc("docs/GUIA_APP_MACOS.md")))
        ayuda.addSeparator()
        ayuda.addAction(self._accion("Asistente de configuración…", self.abrir_asistente))
        ayuda.addAction(self._accion("Comprobar requisitos…", self.comprobar_requisitos))
        ayuda.addAction(self._accion("Copiar diagnóstico", self.copiar_diagnostico))
        ayuda.addAction(self._accion("Abrir la carpeta de registros", self.abrir_registros))
        ayuda.addSeparator()
        ayuda.addAction(
            self._accion(
                "Acerca de PDF2PPTXGraph",
                lambda: mostrar_acerca_de(self, VERSION, nucleo.VERSION),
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
