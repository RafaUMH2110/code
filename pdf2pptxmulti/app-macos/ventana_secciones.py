"""
Secciones plegables del formulario: lo que se toca poco se ve solo al pedirlo.

Con todo a la vista la ventana ocupaba el alto entero de la pantalla. Cada sección
es una fila «▸ título» que enseña u oculta las filas de debajo; plegada, dice al
lado lo que haya puesto dentro, para que nada actúe sin verse.

Se mezcla en `Ventana` (ventana.py); todos los métodos usan `self` de la ventana.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFormLayout, QHBoxLayout, QLabel, QLayout, QPushButton, QWidget

import estilo

#: Lo más largo que se enseña al lado del título: más ensancharía la columna.
LARGO_RESUMEN = 34


@dataclass
class Seccion:
    formulario: QFormLayout
    filas: tuple[QWidget | QLayout, ...]
    titulo: str
    boton: QPushButton
    resumen: QLabel
    contar: Callable[[], str]


class SeccionesMixin:
    """Construye las secciones plegables y recuerda cuáles quedaron abiertas."""

    def _seccion(
        self,
        formulario: QFormLayout,
        clave: str,
        titulo: str,
        filas: tuple[QWidget | QLayout, ...],
        contar: Callable[[], str],
    ) -> None:
        """Pone la fila «▸ título» encima de la primera de `filas`, que quedan plegadas."""
        boton = QPushButton()
        boton.setCheckable(True)
        boton.setFlat(True)
        boton.setAutoDefault(False)
        boton.setCursor(Qt.CursorShape.PointingHandCursor)
        boton.setStyleSheet("QPushButton { border: none; background: transparent; padding: 2px 4px; }")
        boton.setAccessibleName(titulo)
        resumen = QLabel()
        estilo.atenuar(resumen)
        fila = QHBoxLayout()
        fila.setContentsMargins(0, 0, 0, 0)
        fila.addWidget(boton)
        fila.addWidget(resumen)
        fila.addStretch(1)
        primera = filas[0]
        posicion = (
            formulario.getWidgetPosition(primera) if isinstance(primera, QWidget)
            else formulario.getLayoutPosition(primera)
        )
        formulario.insertRow(posicion[0], fila)
        if not hasattr(self, "_secciones"):
            self._secciones: dict[str, Seccion] = {}
        self._secciones[clave] = Seccion(formulario, filas, titulo, boton, resumen, contar)
        boton.toggled.connect(lambda abierta, c=clave: self._plegar(c, abierta))
        self._plegar(clave, False)

    def seccion_abierta(self, clave: str) -> bool:
        seccion = getattr(self, "_secciones", {}).get(clave)
        return seccion is not None and seccion.boton.isChecked()

    def abrir_seccion(self, clave: str, abierta: bool = True) -> None:
        self._secciones[clave].boton.setChecked(abierta)

    def _plegar(self, clave: str, abierta: bool) -> None:
        seccion = self._secciones[clave]
        for fila in seccion.filas:
            seccion.formulario.setRowVisible(fila, abierta)
        seccion.boton.setText(("▾ " if abierta else "▸ ") + seccion.titulo)
        seccion.resumen.setVisible(not abierta)
        if hasattr(self, "area_parametros"):  # cambia lo que ocupa: se ajusta de nuevo
            self._nivel_compacto = None
            self._programar_ajuste()
        if getattr(self, "_guardado", None) is not None and not self._cargando:
            self._programar_guardado()

    def _secciones_abiertas(self) -> list[str]:
        return [clave for clave in self._secciones if self.seccion_abierta(clave)]

    def _actualizar_resumenes(self, *_) -> None:
        """Con una sección plegada, lo que tenga puesto se lee al lado de su título."""
        for seccion in getattr(self, "_secciones", {}).values():
            texto = seccion.contar()
            if len(texto) > LARGO_RESUMEN:
                texto = texto[: LARGO_RESUMEN - 1].rstrip() + "…"
            seccion.resumen.setText(texto)

    # --- Qué cuenta cada sección cuando está plegada ---

    def _resumen_paginas(self) -> str:
        paginas = self.campo_paginas.text().strip()
        partes = [f"páginas {paginas}"] if paginas else []
        if self.campo_contrasena.text():
            partes.append("con contraseña")
        return " · ".join(partes)

    def _resumen_color(self) -> str:
        return "color cambiado" if self.casilla_color.isChecked() else ""

    def _resumen_extras(self) -> str:
        preguntas = self.spin_preguntas.value()
        partes = [f"repaso {preguntas}"] if preguntas else []
        if self.casilla_figuras.isChecked() and self.casilla_hueco.isChecked():
            partes.append("con hueco")
        elif self.casilla_figuras.isChecked() and self.casilla_svg.isChecked():
            partes.append("SVG")
        return " · ".join(partes)

    def _resumen_textos(self) -> str:
        if self.campo_instrucciones.toPlainText().strip():
            return "con instrucciones"
        return self.campo_publico.text().strip()

    def _resumen_salida(self) -> str:
        nombre = self.campo_nombre.text().strip()
        partes = [nombre] if nombre else []
        if self.casilla_guion.isChecked():
            partes.append("guion JSON")
        return " · ".join(partes)

    def _conectar_resumenes(self) -> None:
        for campo in (self.campo_paginas, self.campo_contrasena, self.campo_publico, self.campo_nombre):
            campo.textChanged.connect(self._actualizar_resumenes)
        self.campo_instrucciones.textChanged.connect(self._actualizar_resumenes)
        for casilla in (self.casilla_color, self.casilla_figuras, self.casilla_hueco,
                        self.casilla_svg, self.casilla_guion):
            casilla.toggled.connect(self._actualizar_resumenes)
        self.spin_preguntas.valueChanged.connect(self._actualizar_resumenes)
        self._actualizar_resumenes()
