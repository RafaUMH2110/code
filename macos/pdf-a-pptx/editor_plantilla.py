"""
Editor de plantillas: colores, tipografías y estilos, con la vista previa viva.

Hasta ahora, cambiar el azul de una plantilla obligaba a abrir su JSON, acertar
con el nombre de la clave y volver a convertir para ver el resultado. Aquí se
toca el color y la miniatura cambia al instante.

Dos cosas que hacen falta y no se ven a simple vista:

- **El contraste.** Una combinación bonita en la pantalla del portátil puede ser
  ilegible proyectada en un aula con luz. Cada pareja de colores que acaba junta
  se mide contra el mínimo de la WCAG (4,5:1) y lo que no llega se avisa, con su
  cifra, mientras se edita.
- **Las plantillas incorporadas no se tocan.** Editar una de ellas guarda una
  copia con otro nombre. Las que se han hecho aquí sí se sobrescriben.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFontComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

import estilo
from motor import pdf_a_pptx as nucleo
from vista_plantilla import VistaPlantilla

# Los colores, con el nombre que se entiende y una pista de dónde sale cada uno.
COLORES: list[tuple[str, str, str]] = [
    ("principal", "Principal", "Títulos, filetes y fondo de los separadores"),
    ("acento", "Acento", "Viñetas, subrayados y detalles"),
    ("acento_claro", "Acento claro", "Variante suave del acento"),
    ("sobre_oscuro", "Sobre oscuro", "Texto destacado encima del color principal"),
    ("texto_sobre_oscuro", "Texto sobre oscuro", "Texto corriente encima del principal"),
    ("tarjeta_oscura", "Tarjeta oscura", "Fondo de las tarjetas en diapositivas oscuras"),
    ("tarjeta", "Tarjeta", "Fondo de las tarjetas de dos columnas"),
    ("banda", "Banda", "Fondo de la banda de remate"),
    ("texto", "Texto", "El cuerpo de las diapositivas"),
    ("texto_suave", "Texto suave", "Subtítulos, pies y notas al margen"),
    ("fondo", "Fondo", "El fondo de las diapositivas de contenido"),
]

# Parejas que acaban una encima de la otra: son las que hay que medir.
PAREJAS: list[tuple[str, str, str]] = [
    ("texto", "fondo", "el cuerpo sobre el fondo"),
    ("texto_suave", "fondo", "los subtítulos sobre el fondo"),
    ("principal", "fondo", "los títulos sobre el fondo"),
    ("acento", "fondo", "el acento sobre el fondo"),
    ("texto_sobre_oscuro", "principal", "el texto sobre los separadores"),
    ("sobre_oscuro", "principal", "lo destacado sobre los separadores"),
    ("texto", "tarjeta", "el cuerpo dentro de una tarjeta"),
    ("texto", "banda", "el remate dentro de su banda"),
]

TAMANOS: list[tuple[str, str, int, int]] = [
    ("titulo_portada", "Título de portada", 20, 72),
    ("subtitulo_portada", "Subtítulo de portada", 10, 40),
    ("kicker", "Etiqueta de sección", 8, 24),
    ("titulo", "Título", 14, 54),
    ("subtitulo", "Subtítulo", 9, 32),
    ("cuerpo", "Cuerpo", 10, 36),
    ("cuerpo_minimo", "Cuerpo mínimo", 8, 24),
    ("cita", "Cita", 14, 54),
    ("banda", "Banda de remate", 8, 28),
    ("pie", "Pie", 6, 18),
]

INTERRUPTORES: list[tuple[str, str, str]] = [
    ("portada_oscura", "Portada oscura", "La portada va sobre el color principal"),
    ("cierre_oscuro", "Cierre oscuro", "La diapositiva de cierre, también"),
    ("kicker", "Etiqueta de sección", "El bloque temático, encima del título"),
    ("filete", "Filete bajo el título", "Una línea fina bajo cada título"),
    ("banda_remate", "Banda en el remate", "La frase de cierre, sobre una banda"),
    ("tarjetas_columnas", "Tarjetas en dos columnas", "Cada columna sobre su tarjeta"),
    ("numero_diapositiva", "Número de diapositiva", "Abajo a la derecha"),
]

CONTRASTE_MINIMO = 4.5


def _luminancia(hexadecimal: str) -> float:
    """Luminancia relativa de un color, como la define la WCAG."""
    limpio = hexadecimal.lstrip("#")
    canales = []
    for i in (0, 2, 4):
        valor = int(limpio[i : i + 2], 16) / 255.0
        canales.append(valor / 12.92 if valor <= 0.03928 else ((valor + 0.055) / 1.055) ** 2.4)
    return 0.2126 * canales[0] + 0.7152 * canales[1] + 0.0722 * canales[2]


def contraste(uno: str, otro: str) -> float:
    """
    Razón de contraste entre dos colores en hexadecimal: de 1 a 21.

    La fórmula vive en `estilo.contraste`, que es la que ya usaba el resto de
    la app; aquí solo se valida el hexadecimal —un color mal escrito devuelve 0
    en vez de reventar mientras alguien teclea— y se traduce a QColor.
    """
    try:
        _luminancia(uno), _luminancia(otro)  # valida los dos hexadecimales
    except (ValueError, IndexError):
        return 0.0
    return estilo.contraste(QColor(f"#{uno.lstrip('#')}"), QColor(f"#{otro.lstrip('#')}"))


class BotonColor(QPushButton):
    """
    Un botón que enseña el color y lo deja cambiar.

    Tiene señal propia en vez de reutilizar `clicked`: con `clicked` conectado
    al selector, cambiar el color desde el código volvería a abrir el selector,
    y el diálogo se quedaría colgado esperando a que alguien lo cerrara.
    """

    cambiado = Signal()

    def __init__(self, valor: str) -> None:
        super().__init__()
        self.setFixedWidth(118)
        self.setAutoDefault(False)
        self.valor = valor.lstrip("#").upper()
        self._pintar()
        self.clicked.connect(self._elegir)

    def _pintar(self) -> None:
        color = QColor(f"#{self.valor}")
        # Texto blanco o negro según lo oscuro que sea, para que se lea el código.
        letra = "#000000" if _luminancia(self.valor) > 0.45 else "#FFFFFF"
        self.setStyleSheet(
            f"background-color: #{self.valor}; color: {letra};"
            "border: 1px solid rgba(128,128,128,0.6); border-radius: 4px; padding: 4px;"
        )
        self.setText(f"#{self.valor}")
        self.setToolTip(f"R {color.red()} · G {color.green()} · B {color.blue()}")

    def _elegir(self) -> None:
        elegido = QColorDialog.getColor(QColor(f"#{self.valor}"), self, "Elige el color")
        if elegido.isValid():
            self.poner(elegido.name())

    def poner(self, valor: str) -> None:
        nuevo = valor.lstrip("#").upper()
        if nuevo != self.valor:
            self.valor = nuevo
            self._pintar()
            self.cambiado.emit()


class DialogoEditorPlantilla(QDialog):
    """Edita una plantilla con la vista previa actualizándose en vivo."""

    def __init__(self, padre: QWidget | None, plantilla: Any) -> None:
        super().__init__(padre)
        self.setWindowTitle("Editor de plantillas")
        # Se trabaja sobre una copia: cancelar no deja nada tocado.
        self.datos: dict[str, Any] = copy.deepcopy(plantilla.datos)
        self.ruta_origen: Path | None = getattr(plantilla, "ruta", None)
        self.guardada: Path | None = None
        self._cargando = True

        self._construir()
        self._cargando = False
        self._refrescar()
        self.resize(1020, 700)

    # ── Interfaz ────────────────────────────────────────────────────────────

    def _construir(self) -> None:
        caja = QVBoxLayout(self)

        fila_nombre = QHBoxLayout()
        self.campo_nombre = QLineEdit(str(self.datos.get("nombre") or "mi-plantilla"))
        self.campo_nombre.setToolTip("Con este nombre aparecerá en la lista de plantillas")
        fila_nombre.addWidget(QLabel("Nombre:"))
        fila_nombre.addWidget(self.campo_nombre, 1)
        self.campo_descripcion = QLineEdit(str(self.datos.get("descripcion") or ""))
        self.campo_descripcion.setPlaceholderText("Una línea sobre cómo es")
        fila_nombre.addWidget(QLabel("Descripción:"))
        fila_nombre.addWidget(self.campo_descripcion, 2)
        caja.addLayout(fila_nombre)

        cuerpo = QHBoxLayout()
        cuerpo.addWidget(self._pestanas(), 3)

        derecha = QVBoxLayout()
        self.vista = VistaPlantilla(alto=230)
        derecha.addWidget(self.vista)
        self.aviso_fuente = QLabel()
        self.aviso_fuente.setWordWrap(True)
        estilo.atenuar(self.aviso_fuente)
        derecha.addWidget(self.aviso_fuente)
        self.avisos = QLabel()
        self.avisos.setWordWrap(True)
        self.avisos.setTextFormat(Qt.TextFormat.RichText)
        self.avisos.setAlignment(Qt.AlignmentFlag.AlignTop)
        derecha.addWidget(self.avisos, 1)
        contenedor = QWidget()
        contenedor.setLayout(derecha)
        cuerpo.addWidget(contenedor, 2)
        caja.addLayout(cuerpo, 1)

        botones = QDialogButtonBox()
        self.boton_guardar = botones.addButton("Guardar", QDialogButtonBox.ButtonRole.AcceptRole)
        botones.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        botones.accepted.connect(self.guardar)
        botones.rejected.connect(self.reject)
        caja.addWidget(botones)

    def _pestanas(self) -> QTabWidget:
        pestanas = QTabWidget()
        pestanas.addTab(self._hoja(self._panel_colores()), "Colores")
        pestanas.addTab(self._hoja(self._panel_letras()), "Tipografía")
        pestanas.addTab(self._hoja(self._panel_estilo()), "Estilo")
        return pestanas

    @staticmethod
    def _hoja(dentro: QWidget) -> QScrollArea:
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(dentro)
        return area

    def _panel_colores(self) -> QWidget:
        panel = QWidget()
        formulario = estilo.formulario()
        panel.setLayout(formulario)
        self.botones_color: dict[str, BotonColor] = {}
        for clave, nombre, pista in COLORES:
            boton = BotonColor(self._color(clave))
            boton.cambiado.connect(self._refrescar)
            boton.setToolTip(f"{pista}\n\n{boton.toolTip()}")
            etiqueta = QLabel(f"{nombre}:")
            etiqueta.setToolTip(pista)
            self.botones_color[clave] = boton
            fila = QHBoxLayout()
            fila.setContentsMargins(0, 0, 0, 0)
            fila.addWidget(boton)
            ayuda = QLabel(pista)
            estilo.atenuar(ayuda)
            fila.addWidget(ayuda, 1)
            envoltorio = QWidget()
            envoltorio.setLayout(fila)
            formulario.addRow(etiqueta, envoltorio)
        return panel

    def _panel_letras(self) -> QWidget:
        panel = QWidget()
        formulario = estilo.formulario()
        panel.setLayout(formulario)
        self.combo_titulos = QFontComboBox()
        self.combo_titulos.setCurrentText(self._fuente("titulos"))
        self.combo_titulos.currentTextChanged.connect(self._refrescar)
        formulario.addRow("Títulos:", self.combo_titulos)
        self.combo_cuerpo = QFontComboBox()
        self.combo_cuerpo.setCurrentText(self._fuente("cuerpo"))
        self.combo_cuerpo.currentTextChanged.connect(self._refrescar)
        formulario.addRow("Cuerpo:", self.combo_cuerpo)

        nota = QLabel(
            "La tipografía se escribe tal cual en el .pptx. Si quien abra la "
            "presentación no la tiene instalada, PowerPoint pondrá otra."
        )
        nota.setWordWrap(True)
        estilo.atenuar(nota)
        formulario.addRow(nota)

        self.spins: dict[str, QSpinBox] = {}
        for clave, nombre, minimo, maximo in TAMANOS:
            spin = QSpinBox()
            spin.setRange(minimo, maximo)
            spin.setSuffix(" pt")
            spin.setValue(self._tam(clave))
            spin.valueChanged.connect(self._refrescar)
            self.spins[clave] = spin
            formulario.addRow(f"{nombre}:", spin)
        return panel

    def _panel_estilo(self) -> QWidget:
        panel = QWidget()
        formulario = estilo.formulario()
        panel.setLayout(formulario)
        self.casillas: dict[str, QCheckBox] = {}
        for clave, nombre, pista in INTERRUPTORES:
            casilla = QCheckBox(nombre)
            casilla.setToolTip(pista)
            casilla.setChecked(bool(self._estilo(clave)))
            casilla.toggled.connect(self._refrescar)
            self.casillas[clave] = casilla
            formulario.addRow(casilla)

        self.combo_encabezado = QComboBox()
        for valor, nombre in (("suave", "suave"), ("acento", "en color de acento"), ("", "sin encabezado")):
            self.combo_encabezado.addItem(nombre, valor)
        actual = self.combo_encabezado.findData(str(self._estilo("encabezado_columna") or ""))
        self.combo_encabezado.setCurrentIndex(max(0, actual))
        self.combo_encabezado.currentIndexChanged.connect(self._refrescar)
        formulario.addRow("Encabezado de columna:", self.combo_encabezado)

        self.campo_vinetas = QLineEdit(" ".join(self._vinetas()))
        self.campo_vinetas.setToolTip("Una viñeta por nivel, separadas por espacios")
        self.campo_vinetas.textChanged.connect(self._refrescar)
        formulario.addRow("Viñetas:", self.campo_vinetas)

        self.campo_pie = QLineEdit(str(self.datos.get("pie") or ""))
        self.campo_pie.setToolTip("Admite {autor}, {departamento}, {email} y {asignatura}")
        self.campo_pie.textChanged.connect(self._refrescar)
        formulario.addRow("Pie:", self.campo_pie)
        return panel

    # ── Lectura de la plantilla de partida ──────────────────────────────────

    def _color(self, clave: str) -> str:
        colores = self.datos.get("colores", {})
        valor = colores.get(clave) or nucleo.PLANTILLA_BASE["colores"].get(clave, "000000")
        return str(valor).lstrip("#").upper()

    def _fuente(self, clave: str) -> str:
        tipos = self.datos.get("tipografia", {})
        return str(tipos.get(clave) or nucleo.PLANTILLA_BASE["tipografia"][clave])

    def _tam(self, clave: str) -> int:
        valor = self.datos.get("tamanos", {}).get(clave)
        return int(valor if valor is not None else nucleo.PLANTILLA_BASE["tamanos"][clave])

    def _estilo(self, clave: str) -> Any:
        valor = self.datos.get("estilo", {}).get(clave)
        return nucleo.PLANTILLA_BASE["estilo"][clave] if valor is None else valor

    def _vinetas(self) -> list[str]:
        valor = self._estilo("vinetas")
        return [str(x) for x in valor] if isinstance(valor, list) else ["▪", "–", "·"]

    # ── Lo editado ──────────────────────────────────────────────────────────

    def plantilla_editada(self) -> Any:
        """Una Plantilla con lo que hay ahora mismo en el formulario."""
        datos = copy.deepcopy(self.datos)
        datos["nombre"] = self.campo_nombre.text().strip() or "mi-plantilla"
        datos["descripcion"] = self.campo_descripcion.text().strip()
        datos["colores"] = {clave: b.valor for clave, b in self.botones_color.items()}
        datos["tipografia"] = {
            "titulos": self.combo_titulos.currentText(),
            "cuerpo": self.combo_cuerpo.currentText(),
        }
        datos["tamanos"] = {clave: spin.value() for clave, spin in self.spins.items()}
        estilos = dict(datos.get("estilo") or {})
        estilos.update({clave: c.isChecked() for clave, c in self.casillas.items()})
        estilos["encabezado_columna"] = str(self.combo_encabezado.currentData() or "")
        vinetas = [x for x in self.campo_vinetas.text().split() if x]
        estilos["vinetas"] = vinetas or ["▪", "–", "·"]
        datos["estilo"] = estilos
        datos["pie"] = self.campo_pie.text()
        return nucleo.Plantilla(datos=datos, ruta=self.ruta_origen)

    def _refrescar(self, *_) -> None:
        """Repinta la miniatura y vuelve a medir los contrastes."""
        if self._cargando:
            return
        plantilla = self.plantilla_editada()
        self.vista.mostrar(plantilla)
        self.aviso_fuente.setText(getattr(self.vista, "aviso_fuente", "") or "")
        self._medir_contrastes()

    def _medir_contrastes(self) -> None:
        """Avisa de las parejas de colores que no llegan al mínimo legible."""
        flojas: list[tuple[str, float]] = []
        for arriba, abajo, descripcion in PAREJAS:
            razon = contraste(self.botones_color[arriba].valor, self.botones_color[abajo].valor)
            if razon < CONTRASTE_MINIMO:
                flojas.append((descripcion, razon))
        if not flojas:
            color = estilo.color("acento", self).name()
            self.avisos.setText(
                f"<span style='color:{color}'><b>Contraste correcto.</b></span><br>"
                "Todas las combinaciones que acaban juntas pasan del mínimo legible "
                f"({CONTRASTE_MINIMO:.1f}:1 de la WCAG), así que se leerá proyectada."
            )
            return
        color = estilo.color("aviso", self).name()
        lineas = "<br>".join(
            f"&nbsp;&nbsp;· {descripcion}: <b>{razon:.1f}:1</b>" for descripcion, razon in flojas
        )
        self.avisos.setText(
            f"<span style='color:{color}'><b>{len(flojas)} combinación(es) por debajo de "
            f"{CONTRASTE_MINIMO:.1f}:1</b><br>{lineas}</span><br>"
            "Se ve bien en la pantalla del portátil y mal proyectado en un aula con luz."
        )

    # ── Guardar ─────────────────────────────────────────────────────────────

    @staticmethod
    def comprobar_nombre(nombre: str) -> tuple[Path | None, str, str]:
        """
        A dónde iría esa plantilla, y qué problema hay, si lo hay.

        Devuelve (destino, título del problema, explicación). Está separado de
        `guardar()` y sin tocar la interfaz a propósito: así se puede comprobar
        sin abrir ventanas, que es lo que de verdad hay que verificar.
        """
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", nombre):
            return (
                None,
                "Ese nombre no me vale",
                "El nombre va en minúsculas, con guiones y sin espacios ni acentos: "
                "«esmeralda-moderna», «mi-plantilla».",
            )

        # Las que vienen con el programa no se pisan: son la referencia, y una
        # actualización las volvería a traer igualmente. Se mira el NOMBRE, no
        # la ruta: guardar una «grafito-tecnico» propia en otra carpeta la
        # taparía igual, y eso confunde más que ayuda.
        if (nucleo.DIR_PLANTILLAS_LOCAL / f"{nombre}.json").is_file():
            return (
                None,
                "Esa viene con el programa",
                f"«{nombre}» es una de las plantillas incorporadas y no se toca. "
                "Ponle otro nombre y se guarda como una tuya.",
            )

        carpeta = nucleo.carpeta_para_plantillas_nuevas()
        if carpeta is None:
            return (
                None,
                "Falta la carpeta de plantillas",
                "Las plantillas que vienen con el programa no se tocan. Para "
                "guardar las tuyas, elige una carpeta en Archivo → Preferencias "
                "→ Carpetas.",
            )
        return carpeta / f"{nombre}.json", "", ""

    def guardar(self) -> None:
        """Escribe la plantilla en la carpeta de plantillas."""
        nombre = self.campo_nombre.text().strip()
        destino, titulo, explicacion = self.comprobar_nombre(nombre)
        if destino is None:
            QMessageBox.warning(self, titulo, explicacion)
            return

        if destino.exists():
            respuesta = QMessageBox.question(
                self,
                "Ya existe",
                f"Ya hay una plantilla llamada «{nombre}». ¿La sustituyo?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if respuesta != QMessageBox.StandardButton.Yes:
                return

        datos = self.plantilla_editada().datos
        try:
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(
                json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
        except OSError as exc:
            QMessageBox.warning(self, "No he podido guardarla", f"{destino}: {exc}")
            return
        self.guardada = destino
        self.accept()
