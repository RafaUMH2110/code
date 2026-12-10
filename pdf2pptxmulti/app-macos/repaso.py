"""
Repasar el guion antes de montar la presentación.

El modelo redacta bien y se equivoca con los datos; quien sabe de la asignatura
es quien está delante. Hasta ahora el guion se montaba a ciegas y las
correcciones había que hacerlas en PowerPoint —o editando el JSON a mano—,
cuando el sitio natural para hacerlas es antes de montar nada.

Esta ventana enseña el guion diapositiva a diapositiva: a la izquierda la lista
con su tipo, su página de origen y una marca si la verificación encontró algo
raro; a la derecha, todo lo que se puede cambiar. Se puede reordenar, borrar,
cambiar de tipo y decir que una diapositiva no lleve figura. Al aceptar, el
guion corregido se monta sin volver a llamar a la API: no cuesta nada.

Los puntos se editan como texto corriente, una línea por punto, porque es más
rápido que una rejilla de celdas. La sangría marca el nivel: dos espacios por
nivel. En las diapositivas a dos columnas hay un cuadro por columna.
"""

from __future__ import annotations

import copy
import logging
import re
from pathlib import Path
from typing import Any

from PySide6.QtCore import QSize, Qt, QThread, Slot
from PySide6.QtGui import (
    QBrush,
    QFontDatabase,
    QIcon,
    QImage,
    QKeySequence,
    QPainter,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QFileDialog,
    QInputDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QScrollArea,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

import estilo
from motor import pdf_a_pptx as nucleo

# Lo que se puede elegir en «tipo», con el nombre que entiende el motor.
TIPOS: list[tuple[str, str]] = [
    ("contenido", "Contenido"),
    ("dos_columnas", "Dos columnas"),
    ("seccion", "Separador de sección"),
    ("cita", "Cita o definición"),
]
SANGRIA = "  "  # dos espacios por nivel

# Atajos para rehacer: lo que uno pide casi siempre, para no escribirlo cada
# vez. Las claves son las que entiende el motor (nucleo.MATICES); aquí van con
# el texto que se lee en el desplegable.
ORDEN_MATICES = ("concreta", "breve", "simple", "profunda", "titular", "dividir")
ATAJOS = {
    "concreta": "Más concreta: datos y casos del documento",
    "breve": "Con menos texto, que se lea de un vistazo",
    "simple": "Más sencilla de entender, sin perder rigor",
    "profunda": "Con más profundidad técnica",
    "titular": "Otro titular, que afirme lo esencial",
    "dividir": "Lleva demasiado: quédate con lo importante",
}


def puntos_a_texto(puntos: list[Any], columna: int) -> str:
    """Los puntos de una columna, como texto editable (sangría = nivel)."""
    return "\n".join(
        SANGRIA * p.nivel + p.texto for p in puntos if (p.columna or 0) == columna
    )


def texto_a_puntos(texto: str, columna: int = 0) -> list[Any]:
    """Lo contrario: cada línea un punto, contando la sangría como nivel."""
    puntos = []
    for linea in texto.splitlines():
        if not linea.strip():
            continue
        sin_sangria = linea.lstrip(" \t")
        espacios = len(linea) - len(sin_sangria)
        nivel = min(2, espacios // len(SANGRIA))
        puntos.append(nucleo.Punto(texto=sin_sangria.strip(), nivel=nivel, columna=columna))
    return puntos


def tabla_a_texto(filas: list[list[str]]) -> str:
    """Una fila por línea y las celdas separadas por «|»."""
    return "\n".join(" | ".join(c.replace("|", "\\|") for c in fila) for fila in filas)


def texto_a_tabla(texto: str) -> list[list[str]]:
    """Lo contrario; con menos de dos filas o dos columnas no hay tabla."""
    filas = [
        [c.replace("\\|", "|").strip() for c in re.split(r"(?<!\\)\|", linea)]
        for linea in texto.splitlines()
        if linea.strip()
    ]
    return nucleo.limpiar_tabla(filas)


class DialogoRepaso(QDialog):
    """Repasa y corrige el guion antes de montarlo."""

    def __init__(
        self,
        padre: QWidget | None,
        guion: Any,
        pdf: Path | None,
        con_figuras: bool,
        contrasena: str | None = None,
        peticion: Any = None,
    ) -> None:
        super().__init__(padre)
        self.setWindowTitle("Repasar el guion")
        self.guion = copy.deepcopy(guion)  # se trabaja sobre una copia: Cancelar no toca nada
        self.pdf = pdf
        self.con_figuras = con_figuras
        self.contrasena = contrasena
        # Con la petición a mano se puede pedir otra versión de una diapositiva
        # suelta, con los mismos parámetros que generaron el guion. Sin ella, el
        # panel sigue valiendo para todo lo demás: solo falta ese botón.
        self.peticion = peticion
        self._hilo_rehacer: QThread | None = None
        self._rehacedor: Any = None
        self._cargando = False
        self._indice = -1
        self._miniaturas: dict[tuple, QPixmap | None] = {}
        # Instantáneas del guion para deshacer/repetir cambios de estructura.
        self._pasado: list[tuple[list[Any], int]] = []
        self._futuro: list[tuple[list[Any], int]] = []

        self._construir()
        self._poblar_lista()
        if self.lista.count():  # se abre en la primera señalada, si la hay
            señalada = next((i for i, d in enumerate(self.guion.diapositivas) if d.avisos), 0)
            self.lista.setCurrentRow(señalada)
        self.resize(1180, 720)

    # ── Interfaz ────────────────────────────────────────────────────────────

    def _construir(self) -> None:
        caja = QVBoxLayout(self)

        self.resumen = QLabel()
        self.resumen.setWordWrap(True)
        self.resumen.linkActivated.connect(self._ir_a_la_señalada)
        caja.addWidget(self.resumen)

        division = QSplitter(Qt.Orientation.Horizontal)
        division.addWidget(self._panel_lista())
        division.addWidget(self._panel_edicion())
        division.setStretchFactor(0, 2)
        division.setStretchFactor(1, 3)
        division.setChildrenCollapsible(False)
        division.setSizes([380, 780])
        caja.addWidget(division, 1)

        botones = QDialogButtonBox()
        self.boton_montar = botones.addButton(
            "Montar la presentación", QDialogButtonBox.ButtonRole.AcceptRole
        )
        self.boton_montar.setToolTip("Monta el .pptx con el guion tal como está (no gasta tokens)")
        botones.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        botones.accepted.connect(self._aceptar)
        botones.rejected.connect(self.reject)
        caja.addWidget(botones)

        # Guardar los cambios de la diapositiva actual antes de cerrar con teclado.
        QShortcut(QKeySequence("Ctrl+Return"), self).activated.connect(self._aceptar)

    def _panel_lista(self) -> QWidget:
        panel = QWidget()
        caja = QVBoxLayout(panel)
        caja.setContentsMargins(0, 0, 0, 0)

        self.lista = QListWidget()
        self.lista.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.lista.setAlternatingRowColors(True)
        self.lista.setIconSize(QSize(64, 48))
        self.lista.currentRowChanged.connect(self._al_cambiar_de_diapositiva)
        caja.addWidget(self.lista, 1)

        fila = QHBoxLayout()
        for texto, ayuda, accion in (
            ("↑", "Subir", lambda: self._mover(-1)),
            ("↓", "Bajar", lambda: self._mover(1)),
            ("Duplicar", "Duplicar la diapositiva", self._duplicar),
            ("Borrar", "Quitar la diapositiva del guion", self._borrar),
        ):
            boton = QPushButton(texto)
            boton.setToolTip(ayuda)
            boton.setAutoDefault(False)
            boton.clicked.connect(accion)
            fila.addWidget(boton)
        fila.addStretch(1)
        caja.addLayout(fila)

        fila2 = QHBoxLayout()
        self.boton_partir = QPushButton("Partir")
        self.boton_partir.setToolTip(
            "Divide la diapositiva en dos: los puntos se reparten por la mitad\n"
            "y la segunda sale como «(cont.)»."
        )
        self.boton_unir = QPushButton("Unir con la siguiente")
        self.boton_unir.setToolTip(
            "Añade los puntos y las notas de la siguiente a esta y la quita.\n"
            "Solo con diapositivas de puntos."
        )
        self.boton_deshacer = QPushButton("Deshacer")
        self.boton_deshacer.setToolTip("Deshace el último cambio de orden, borrado, partido o unión (Ctrl+Z en la lista)")
        self.boton_rehacer_cambio = QPushButton("Repetir")
        self.boton_rehacer_cambio.setToolTip("Vuelve a aplicar lo que acabas de deshacer (Ctrl+Mayús+Z en la lista)")
        for boton, accion in (
            (self.boton_partir, self._partir),
            (self.boton_unir, self._unir),
            (self.boton_deshacer, self.deshacer),
            (self.boton_rehacer_cambio, self.repetir),
        ):
            boton.setAutoDefault(False)
            boton.clicked.connect(accion)
            fila2.addWidget(boton)
        fila2.addStretch(1)
        caja.addLayout(fila2)
        for secuencia, accion in (("Ctrl+Z", self.deshacer), ("Ctrl+Shift+Z", self.repetir)):
            atajo = QShortcut(QKeySequence(secuencia), self.lista)
            atajo.setContext(Qt.ShortcutContext.WidgetShortcut)
            atajo.activated.connect(accion)
        self._actualizar_deshacer()
        return panel

    def _panel_edicion(self) -> QWidget:
        panel = QWidget()
        caja = QVBoxLayout(panel)
        caja.setContentsMargins(0, 0, 0, 0)

        grupo = QGroupBox("Diapositiva")
        formulario = estilo.formulario()
        grupo.setLayout(formulario)

        self.combo_tipo = QComboBox()
        for valor, nombre in TIPOS:
            self.combo_tipo.addItem(nombre, valor)
        self.combo_tipo.currentIndexChanged.connect(self._al_cambiar_tipo)
        self.spin_pagina = QSpinBox()
        self.spin_pagina.setRange(0, 9999)
        self.spin_pagina.setSpecialValueText("sin determinar")
        self.spin_pagina.setToolTip("Página del PDF de la que sale: de ahí se toma su figura")
        fila_cabecera = QHBoxLayout()
        fila_cabecera.addWidget(self.combo_tipo, 1)
        fila_cabecera.addWidget(QLabel("Página:"))
        fila_cabecera.addWidget(self.spin_pagina)
        contenedor = QWidget()
        contenedor.setLayout(fila_cabecera)
        fila_cabecera.setContentsMargins(0, 0, 0, 0)
        formulario.addRow("Tipo:", contenedor)

        self.campo_titulo = QLineEdit()
        formulario.addRow("Título:", self.campo_titulo)
        self.campo_subtitulo = QLineEdit()
        formulario.addRow("Subtítulo:", self.campo_subtitulo)
        self.campo_seccion = QLineEdit()
        self.campo_seccion.setToolTip("Bloque al que pertenece; sale como etiqueta sobre el título")
        formulario.addRow("Sección:", self.campo_seccion)

        self.etiqueta_puntos = QLabel("Puntos:")
        self.campo_puntos = QPlainTextEdit()
        self.campo_puntos.setToolTip("Una línea por punto. Dos espacios al principio = un nivel más")
        formulario.addRow(self.etiqueta_puntos, self.campo_puntos)

        self.etiqueta_puntos2 = QLabel("Columna 2:")
        self.campo_puntos2 = QPlainTextEdit()
        formulario.addRow(self.etiqueta_puntos2, self.campo_puntos2)

        fija = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        self.etiqueta_codigo = QLabel("Código:")
        self.campo_codigo = QPlainTextEdit()
        self.campo_codigo.setFont(fija)
        self.campo_codigo.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.campo_codigo.setMinimumHeight(150)
        self.campo_codigo.setToolTip("El listado tal como saldrá, con su sangría")
        formulario.addRow(self.etiqueta_codigo, self.campo_codigo)

        self.etiqueta_tabla = QLabel("Tabla:")
        self.campo_tabla = QPlainTextEdit()
        self.campo_tabla.setFont(fija)
        self.campo_tabla.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.campo_tabla.setToolTip(
            "Una fila por línea y las celdas separadas por «|». La primera es la cabecera"
        )
        formulario.addRow(self.etiqueta_tabla, self.campo_tabla)

        self.campo_remate = QLineEdit()
        self.campo_remate.setToolTip("Frase de cierre; algunas plantillas la ponen en una banda")
        formulario.addRow("Remate:", self.campo_remate)

        self.campo_notas = QPlainTextEdit()
        self.campo_notas.setFixedHeight(70)
        self.campo_notas.setToolTip("Lo que dice el ponente y no está escrito en la diapositiva")
        formulario.addRow("Notas:", self.campo_notas)

        self.casilla_sin_figura = QCheckBox("En esta diapositiva no pongas figura")
        self.casilla_sin_figura.toggled.connect(self._al_cambiar_figura)
        self.boton_figura = QPushButton("Elegir otra figura…")
        self.boton_figura.setAutoDefault(False)
        self.boton_figura.setToolTip(
            "Si la página tiene varias figuras, elige cuál va en esta diapositiva"
        )
        self.boton_figura.clicked.connect(self.elegir_figura)
        self.boton_pagina = QPushButton("Ver la página")
        self.boton_pagina.setAutoDefault(False)
        self.boton_pagina.setToolTip("Enseña la página del PDF de la que sale esta diapositiva, para compararla")
        self.boton_pagina.clicked.connect(self.ver_pagina)
        self.boton_rehacer = QPushButton("Rehacer esta…")
        self.boton_rehacer.setAutoDefault(False)
        self.boton_rehacer.setToolTip(
            "Pide otra versión de esta diapositiva, diciendo qué cambiar.\n"
            "Es una llamada corta: solo viaja su página, no el documento entero."
        )
        self.boton_rehacer.clicked.connect(self.rehacer)
        fila_figura = QHBoxLayout()
        fila_figura.setContentsMargins(0, 0, 0, 0)
        fila_figura.addWidget(self.casilla_sin_figura)
        fila_figura.addStretch(1)
        fila_figura.addWidget(self.boton_pagina)
        fila_figura.addWidget(self.boton_rehacer)
        fila_figura.addWidget(self.boton_figura)
        contenedor_figura = QWidget()
        contenedor_figura.setLayout(fila_figura)
        formulario.addRow(contenedor_figura)

        self.boton_propia = QPushButton("Usar una imagen mía…")
        self.boton_propia.setAutoDefault(False)
        self.boton_propia.setToolTip(
            "Sustituye la figura del PDF por una imagen tuya: la misma en mejor\n"
            "calidad, o rehecha. Se guarda la ruta, así que si cambias el fichero\n"
            "y vuelves a montar, se usa la versión nueva."
        )
        self.boton_propia.clicked.connect(self.usar_imagen_propia)
        self.boton_recorte = QPushButton("Recortar…")
        self.boton_recorte.setAutoDefault(False)
        self.boton_recorte.setToolTip("Quédate solo con un trozo de la figura")
        self.boton_recorte.clicked.connect(self.recortar)
        fila_propia = QHBoxLayout()
        fila_propia.setContentsMargins(0, 0, 0, 0)
        self.etiqueta_propia = QLabel()
        estilo.atenuar(self.etiqueta_propia)
        fila_propia.addWidget(self.etiqueta_propia, 1)
        fila_propia.addWidget(self.boton_propia)
        fila_propia.addWidget(self.boton_recorte)
        contenedor_propia = QWidget()
        contenedor_propia.setLayout(fila_propia)
        formulario.addRow(contenedor_propia)

        caja.addWidget(grupo)

        self.avisos = QLabel()
        self.avisos.setWordWrap(True)
        self.avisos.setTextFormat(Qt.TextFormat.RichText)
        caja.addWidget(self.avisos)

        self.figura = QLabel()
        self.figura.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.figura.setMinimumHeight(150)
        caja.addWidget(self.figura)
        caja.addStretch(1)
        return panel

    # ── Lista ───────────────────────────────────────────────────────────────

    def _poblar_lista(self) -> None:
        anterior = self.lista.currentRow()
        self._cargando = True
        self.lista.clear()
        for numero, diapositiva in enumerate(self.guion.diapositivas, 1):
            nombre = dict(TIPOS).get(diapositiva.tipo, diapositiva.tipo)
            pagina = f" · pág. {diapositiva.pagina}" if diapositiva.pagina else ""
            marca = "⚠ " if diapositiva.avisos else ""
            item = QListWidgetItem(
                f"{marca}{numero:>2}. {diapositiva.titulo or '(sin título)'}\n      {nombre}{pagina}"
            )
            item.setSizeHint(QSize(0, 56))
            icono = self._icono_de_lista(diapositiva)
            if icono is not None:
                item.setIcon(icono)
            avisos = list(diapositiva.avisos)
            if avisos:
                item.setToolTip("\n".join(avisos))
                item.setForeground(QBrush(estilo.color("aviso", self)))
            self.lista.addItem(item)
        self._cargando = False
        if 0 <= anterior < self.lista.count():
            self.lista.setCurrentRow(anterior)
        self._actualizar_resumen()

    def _ir_a_la_señalada(self, numero: str) -> None:
        self.lista.setCurrentRow(int(numero) - 1)
        self.lista.scrollToItem(self.lista.currentItem(), QAbstractItemView.ScrollHint.PositionAtCenter)
        self.lista.setFocus()

    def _actualizar_resumen(self) -> None:
        total = len(self.guion.diapositivas)
        numeros = [n for n, d in enumerate(self.guion.diapositivas, 1) if d.avisos]
        señaladas = len(numeros)
        if señaladas:
            # Cada número es un enlace: en un guion largo, la marca puede quedar fuera de la vista.
            enlaces = ", ".join(f"<a href='{n}'>{n}</a>" for n in numeros)
            color = estilo.color("aviso", self).name()
            self.resumen.setText(
                f"<b>{total} diapositivas.</b> "
                f"<span style='color:{color}'>{señaladas} con cifras o siglas que no aparecen "
                f"en el PDF (⚠ {'diapositiva' if señaladas == 1 else 'diapositivas'} {enlaces}).</span> "
                "Corrige lo que haga falta y monta cuando lo veas bien."
            )
        else:
            self.resumen.setText(
                f"<b>{total} diapositivas.</b> Las cifras y siglas cuadran con el PDF. "
                "Repasa lo que quieras y monta cuando lo veas bien."
            )

    # ── Edición ─────────────────────────────────────────────────────────────

    def _al_cambiar_de_diapositiva(self, indice: int) -> None:
        if self._cargando:
            return
        self._guardar_actual()
        self._indice = indice
        self._mostrar(indice)

    def _mostrar(self, indice: int) -> None:
        if not 0 <= indice < len(self.guion.diapositivas):
            return
        d = self.guion.diapositivas[indice]
        self._cargando = True
        try:
            posicion = self.combo_tipo.findData(d.tipo)
            self.combo_tipo.setCurrentIndex(max(0, posicion))
            self.spin_pagina.setValue(d.pagina)
            self.campo_titulo.setText(d.titulo)
            self.campo_subtitulo.setText(d.subtitulo)
            self.campo_seccion.setText(d.seccion)
            self.campo_puntos.setPlainText(puntos_a_texto(d.puntos, 0))
            self.campo_puntos2.setPlainText(puntos_a_texto(d.puntos, 1))
            self.campo_codigo.setPlainText(d.codigo)
            self.campo_tabla.setPlainText(tabla_a_texto(d.tabla))
            self.campo_remate.setText(d.remate)
            self.campo_notas.setPlainText(d.notas)
            self.casilla_sin_figura.setChecked(d.sin_figura)
            self.boton_pagina.setEnabled(self.pdf is not None and bool(d.pagina))
            self.casilla_sin_figura.setVisible(self.con_figuras)
            self.boton_figura.setVisible(self.con_figuras)
            self.boton_figura.setEnabled(
                self.con_figuras and self.pdf is not None and bool(d.pagina) and not d.sin_figura
            )
            for boton in (self.boton_propia, self.boton_recorte, self.etiqueta_propia):
                boton.setVisible(self.con_figuras)
            self._actualizar_propia(d)
        finally:
            self._cargando = False
        self._ajustar_a_tipo(d.tipo)
        self._mostrar_avisos(d)
        self._mostrar_figura(d)

    def _guardar_actual(self) -> None:
        """Vuelca lo editado en la diapositiva que se estaba viendo."""
        if not 0 <= self._indice < len(self.guion.diapositivas):
            return
        d = self.guion.diapositivas[self._indice]
        d.tipo = str(self.combo_tipo.currentData() or "contenido")
        d.pagina = self.spin_pagina.value()
        d.titulo = self.campo_titulo.text().strip()
        d.subtitulo = self.campo_subtitulo.text().strip()
        d.seccion = self.campo_seccion.text().strip()
        puntos = texto_a_puntos(self.campo_puntos.toPlainText(), 0)
        if d.tipo == "dos_columnas":
            puntos += texto_a_puntos(self.campo_puntos2.toPlainText(), 1)
        d.puntos = puntos
        d.codigo = self.campo_codigo.toPlainText().rstrip()
        d.lenguaje = (d.lenguaje or nucleo.detectar_lenguaje(d.codigo) or "otro") if d.codigo else ""
        d.tabla = texto_a_tabla(self.campo_tabla.toPlainText())
        d.remate = self.campo_remate.text().strip()
        d.notas = self.campo_notas.toPlainText().strip()
        d.sin_figura = self.casilla_sin_figura.isChecked()

    def _al_cambiar_tipo(self) -> None:
        if self._cargando:
            return
        self._ajustar_a_tipo(str(self.combo_tipo.currentData() or "contenido"))

    def _ajustar_a_tipo(self, tipo: str) -> None:
        """Enseña solo lo que ese tipo de diapositiva usa."""
        dos_columnas = tipo == "dos_columnas"
        self.etiqueta_puntos.setText("Columna 1:" if dos_columnas else "Puntos:")
        self.etiqueta_puntos2.setVisible(dos_columnas)
        self.campo_puntos2.setVisible(dos_columnas)
        hay_puntos = tipo != "seccion"
        self.etiqueta_puntos.setVisible(hay_puntos)
        self.campo_puntos.setVisible(hay_puntos)
        self.campo_remate.setEnabled(tipo in {"contenido", "dos_columnas"})
        # Código y tabla solo se enseñan en las diapositivas que los traen.
        for etiqueta, campo in (
            (self.etiqueta_codigo, self.campo_codigo),
            (self.etiqueta_tabla, self.campo_tabla),
        ):
            visible = tipo == "contenido" and bool(campo.toPlainText().strip())
            etiqueta.setVisible(visible)
            campo.setVisible(visible)

    def _mostrar_avisos(self, diapositiva: Any) -> None:
        if not diapositiva.avisos:
            self.avisos.setText("")
            return
        color = estilo.color("aviso", self).name()
        lineas = "<br>".join(f"&nbsp;&nbsp;· {a}" for a in diapositiva.avisos)
        self.avisos.setText(
            f"<span style='color:{color}'><b>Comprueba estos datos:</b><br>{lineas}</span>"
        )

    def _mostrar_figura(self, diapositiva: Any) -> None:
        """
        Miniatura de la figura que llevaría, con su recorte aplicado.

        Lo que se ve aquí tiene que ser lo que acabe en el .pptx: si la
        miniatura enseñara la figura entera y el montaje la recortara, el
        recorte se haría a ciegas.
        """
        self.figura.setVisible(self.con_figuras)
        if not self.con_figuras:
            self.figura.setText("")
            return
        if diapositiva.codigo or diapositiva.tabla:
            self.figura.setText("Las diapositivas con código o tabla no llevan figura")
            estilo.atenuar(self.figura)
            return
        if diapositiva.tipo != "contenido":
            self.figura.setText("Solo las diapositivas de tipo «Contenido» llevan figura")
            estilo.atenuar(self.figura)
            return
        if diapositiva.sin_figura:
            self.figura.setText("Sin figura, por decisión tuya")
            estilo.atenuar(self.figura)
            return
        if not diapositiva.figura_propia and (self.pdf is None or not diapositiva.pagina):
            self.figura.setText("")
            return

        mapa = self._miniatura(diapositiva)
        if mapa is None:
            if diapositiva.figura_propia:
                self.figura.setText(f"No he podido leer {Path(diapositiva.figura_propia).name}")
            else:
                self.figura.setText(f"Sin figura aprovechable en la página {diapositiva.pagina}")
            estilo.atenuar(self.figura)
        else:
            self.figura.setPixmap(mapa)

    def _icono_de_lista(self, diapositiva: Any) -> QIcon | None:
        """
        Miniatura para la lista: la figura que llevará, o un recuadro vacío si
        no lleva ninguna, para ver de un vistazo qué diapositivas tienen imagen.
        """
        if not self.con_figuras or diapositiva.codigo or diapositiva.tabla:
            return None
        lado = QSize(64, 48)
        lienzo = QPixmap(lado)
        lienzo.fill(Qt.GlobalColor.transparent)
        pincel = QPainter(lienzo)
        try:
            # Solo las de contenido la llevan al montar: en las demás, recuadro vacío.
            lleva = diapositiva.tipo == "contenido" and not diapositiva.sin_figura
            mapa = self._miniatura(diapositiva) if lleva else None
            if mapa is not None:
                mapa = mapa.scaled(
                    lado, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                )
                pincel.drawPixmap((lado.width() - mapa.width()) // 2, (lado.height() - mapa.height()) // 2, mapa)
            else:
                pincel.setPen(estilo.borde(self))
                pincel.drawRect(2, 2, lado.width() - 5, lado.height() - 5)
        finally:
            pincel.end()
        return QIcon(lienzo)

    def _miniatura(self, diapositiva: Any) -> QPixmap | None:
        """La figura de esta diapositiva, recortada, en pequeño y en caché."""
        clave = (
            diapositiva.figura_propia,
            diapositiva.pagina,
            diapositiva.figura,
            tuple(diapositiva.recorte),
        )
        if clave in self._miniaturas:
            return self._miniaturas[clave]
        mapa: QPixmap | None = None
        try:
            datos = self._figura_sin_recortar(diapositiva)
            if datos is not None:
                if diapositiva.recorte:
                    datos = nucleo.recortar_imagen(datos, diapositiva.recorte)
                imagen = QImage.fromData(datos)
                if not imagen.isNull():
                    mapa = QPixmap.fromImage(imagen).scaled(
                        420,
                        190,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
        except Exception:  # noqa: BLE001 - la miniatura es un extra, nunca un fallo
            logging.getLogger(__name__).debug("Sin miniatura de la figura", exc_info=True)
            mapa = None
        self._miniaturas[clave] = mapa
        return mapa

    def _al_cambiar_figura(self, *_) -> None:
        """«Sin figura» apaga el selector y cambia lo que se ve debajo."""
        if self._cargando or not 0 <= self._indice < len(self.guion.diapositivas):
            return
        d = self.guion.diapositivas[self._indice]
        d.sin_figura = self.casilla_sin_figura.isChecked()
        self.boton_figura.setEnabled(
            self.con_figuras and self.pdf is not None and bool(d.pagina) and not d.sin_figura
        )
        self._mostrar_figura(d)

    def _actualizar_propia(self, diapositiva: Any) -> None:
        """Deja a la vista si esta diapositiva lleva imagen propia o recorte."""
        activos = self.con_figuras and not diapositiva.sin_figura
        self.boton_propia.setEnabled(activos)
        self.boton_recorte.setEnabled(
            activos and (bool(diapositiva.figura_propia) or bool(diapositiva.pagina))
        )
        trozos = []
        if diapositiva.figura_propia:
            trozos.append(f"imagen tuya: {Path(diapositiva.figura_propia).name}")
        if diapositiva.recorte:
            x0, y0, x1, y1 = diapositiva.recorte
            trozos.append(f"recortada al {round((x1 - x0) * 100)}×{round((y1 - y0) * 100)} %")
        self.etiqueta_propia.setText(" · ".join(trozos))
        self.etiqueta_propia.setToolTip(diapositiva.figura_propia or "")

    def usar_imagen_propia(self) -> None:
        """Sustituye la figura de esta diapositiva por una imagen del disco."""
        if not 0 <= self._indice < len(self.guion.diapositivas):
            return
        d = self.guion.diapositivas[self._indice]
        if d.figura_propia:
            respuesta = QMessageBox.question(
                self,
                "Ya hay una imagen tuya",
                f"Esta diapositiva usa «{Path(d.figura_propia).name}».\n\n"
                "¿Elijo otra? (Para volver a la figura del PDF, responde «No» "
                "y usa «Quitar la imagen».)",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if respuesta != QMessageBox.StandardButton.Yes:
                self._quitar_imagen_propia(d)
                return

        formatos = " ".join(f"*{x}" for x in nucleo.FORMATOS_PROPIOS)
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Elige la imagen", str(Path.home()), f"Imágenes ({formatos})"
        )
        if not ruta:
            return
        try:
            nucleo.cargar_figura_propia(ruta)  # si no vale, que se sepa ahora
        except nucleo.ErrorDeUso as exc:
            QMessageBox.warning(self, "Esa imagen no me vale", str(exc))
            return
        d.figura_propia = ruta
        d.recorte = []  # el recorte era de la figura anterior
        d.sin_figura = False
        self.casilla_sin_figura.setChecked(False)
        self._miniaturas.clear()
        self._actualizar_propia(d)
        self._mostrar_figura(d)

    def _quitar_imagen_propia(self, diapositiva: Any) -> None:
        """Vuelve a la figura que saca el motor del PDF."""
        diapositiva.figura_propia = ""
        diapositiva.recorte = []
        self._miniaturas.clear()
        self._actualizar_propia(diapositiva)
        self._mostrar_figura(diapositiva)

    def recortar(self) -> None:
        """Marca a mano con qué trozo de la figura quedarse."""
        if not 0 <= self._indice < len(self.guion.diapositivas):
            return
        d = self.guion.diapositivas[self._indice]
        datos = self._figura_sin_recortar(d)
        if datos is None:
            QMessageBox.information(
                self,
                "Nada que recortar",
                "Esta diapositiva no tiene todavía ninguna figura. Elige una del PDF "
                "o usa una imagen tuya.",
            )
            return

        from galeria import DialogoRecorte

        dialogo = DialogoRecorte(self, datos, d.recorte)
        if not dialogo.exec():
            return
        d.recorte = dialogo.recorte()
        self._miniaturas.clear()
        self._actualizar_propia(d)
        self._mostrar_figura(d)

    def _figura_sin_recortar(self, diapositiva: Any) -> bytes | None:
        """Los bytes de la figura de esta diapositiva, antes de recortarla."""
        try:
            if diapositiva.figura_propia:
                return nucleo.cargar_figura_propia(diapositiva.figura_propia)
            if self.pdf is None or not diapositiva.pagina:
                return None
            figuras = nucleo.figuras_de_pagina(self.pdf, diapositiva.pagina, self.contrasena)
            turno = 0
            if diapositiva.figura:
                figuras = sorted(
                    figuras, key=lambda f: not nucleo.misma_figura(f.huella, diapositiva.figura)
                )
            else:
                # La misma que le dará el montaje: por orden si la página se reparte.
                hermanas = [
                    d for d in self.guion.diapositivas
                    if d.pagina == diapositiva.pagina and nucleo.pide_figura(d)
                ]
                figuras = nucleo.ordenar_para_repartir(figuras, len(hermanas))
                turno = next((i for i, d in enumerate(hermanas) if d is diapositiva), 0)
            return figuras[min(turno, len(figuras) - 1)].datos if figuras else None
        except Exception:  # noqa: BLE001 - recortar es un extra, nunca un fallo
            logging.getLogger(__name__).debug("No he podido recortar la figura", exc_info=True)
            return None

    def elegir_figura(self) -> None:
        """Abre las figuras de esa página para escoger cuál lleva la diapositiva."""
        if not 0 <= self._indice < len(self.guion.diapositivas) or self.pdf is None:
            return
        d = self.guion.diapositivas[self._indice]
        if not d.pagina:
            return
        from galeria import DialogoElegirFigura

        dialogo = DialogoElegirFigura(self, self.pdf, d.pagina, self.contrasena, d.figura)
        if dialogo.exec():
            d.figura = dialogo.elegida
            self._mostrar_figura(d)

    # ── Orden y borrado ─────────────────────────────────────────────────────

    def _mover(self, salto: int) -> None:
        indice = self.lista.currentRow()
        destino = indice + salto
        if not (0 <= indice < len(self.guion.diapositivas) and 0 <= destino < len(self.guion.diapositivas)):
            return
        self._guardar_actual()
        self._instantanea()
        diapositivas = self.guion.diapositivas
        diapositivas[indice], diapositivas[destino] = diapositivas[destino], diapositivas[indice]
        self._indice = -1  # el contenido del formulario ya está guardado
        self._poblar_lista()
        self.lista.setCurrentRow(destino)

    def _duplicar(self) -> None:
        indice = self.lista.currentRow()
        if not 0 <= indice < len(self.guion.diapositivas):
            return
        self._guardar_actual()
        self._instantanea()
        copia = copy.deepcopy(self.guion.diapositivas[indice])
        copia.avisos = list(self.guion.diapositivas[indice].avisos)
        self.guion.diapositivas.insert(indice + 1, copia)
        self._indice = -1
        self._poblar_lista()
        self.lista.setCurrentRow(indice + 1)

    def _borrar(self) -> None:
        indice = self.lista.currentRow()
        if not 0 <= indice < len(self.guion.diapositivas) or len(self.guion.diapositivas) <= 1:
            return
        self._guardar_actual()
        self._instantanea()
        del self.guion.diapositivas[indice]
        self._indice = -1
        self._poblar_lista()
        self.lista.setCurrentRow(min(indice, self.lista.count() - 1))

    # ── Deshacer, partir y unir ─────────────────────────────────────────────

    def _instantanea(self) -> None:
        """Guarda el estado actual antes de un cambio de estructura."""
        self._pasado.append((copy.deepcopy(self.guion.diapositivas), self.lista.currentRow()))
        del self._pasado[:-50]
        self._futuro.clear()
        self._actualizar_deshacer()

    def _actualizar_deshacer(self) -> None:
        self.boton_deshacer.setEnabled(bool(self._pasado))
        self.boton_rehacer_cambio.setEnabled(bool(self._futuro))

    def _restaurar(self, origen: list, destino: list) -> None:
        if not origen:
            return
        self._guardar_actual()
        destino.append((copy.deepcopy(self.guion.diapositivas), self.lista.currentRow()))
        diapositivas, fila = origen.pop()
        self.guion.diapositivas = diapositivas
        self._indice = -1
        self._poblar_lista()
        if self.lista.count():
            self.lista.setCurrentRow(max(0, min(fila, self.lista.count() - 1)))
        self._actualizar_deshacer()

    def deshacer(self) -> None:
        self._restaurar(self._pasado, self._futuro)

    def repetir(self) -> None:
        self._restaurar(self._futuro, self._pasado)

    def _partir(self) -> None:
        """Parte la diapositiva actual en dos, repartiendo sus puntos por la mitad."""
        indice = self.lista.currentRow()
        if not 0 <= indice < len(self.guion.diapositivas):
            return
        self._guardar_actual()
        d = self.guion.diapositivas[indice]
        if d.codigo or d.tabla or len(d.puntos) < 2 or d.tipo in {"portada", "seccion", "cierre"}:
            QMessageBox.information(
                self, "No se puede partir",
                "Solo se parten diapositivas de puntos con al menos dos puntos.",
            )
            return
        self._instantanea()
        mitad = (len(d.puntos) + 1) // 2
        segunda = copy.deepcopy(d)
        segunda.avisos = []
        segunda.puntos = d.puntos[mitad:]
        d.puntos = d.puntos[:mitad]
        segunda.titulo = f"{d.titulo} (cont.)" if d.titulo else ""
        segunda.notas = ""
        segunda.remate = ""
        segunda.sin_figura = True  # la figura se queda con la primera
        d.remate = ""
        self.guion.diapositivas.insert(indice + 1, segunda)
        self._indice = -1
        self._poblar_lista()
        self.lista.setCurrentRow(indice + 1)

    def _unir(self) -> None:
        """Une la diapositiva actual con la siguiente (puntos y notas)."""
        indice = self.lista.currentRow()
        if not 0 <= indice < len(self.guion.diapositivas) - 1:
            return
        self._guardar_actual()
        a, b = self.guion.diapositivas[indice], self.guion.diapositivas[indice + 1]
        if any(x.codigo or x.tabla or x.tipo in {"portada", "seccion", "cierre"} for x in (a, b)):
            QMessageBox.information(
                self, "No se pueden unir",
                "Solo se unen diapositivas de puntos, sin código ni tabla.",
            )
            return
        self._instantanea()
        a.puntos = list(a.puntos) + list(b.puntos)
        a.notas = "\n".join(x for x in (a.notas, b.notas) if x)
        a.remate = a.remate or b.remate
        del self.guion.diapositivas[indice + 1]
        self._indice = -1
        self._poblar_lista()
        self.lista.setCurrentRow(indice)

    # ── Página del PDF de origen ────────────────────────────────────────────

    def ver_pagina(self) -> None:
        """Enseña la página del PDF de la que sale la diapositiva, para comparar."""
        if not 0 <= self._indice < len(self.guion.diapositivas):
            return
        d = self.guion.diapositivas[self._indice]
        if self.pdf is None or not d.pagina:
            return
        mapa = self._pagina_a_pixmap(d.pagina)
        dialogo = QDialog(self)
        dialogo.setWindowTitle(f"Página {d.pagina} del PDF")
        caja = QVBoxLayout(dialogo)
        etiqueta = QLabel()
        etiqueta.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if mapa is None:
            etiqueta.setText("No he podido dibujar esa página (hace falta PyMuPDF).")
        else:
            etiqueta.setPixmap(mapa)
        zona = QScrollArea()
        zona.setWidget(etiqueta)
        zona.setWidgetResizable(True)
        caja.addWidget(zona)
        dialogo.resize(min(900, (mapa.width() if mapa else 400) + 40), 760)
        dialogo.exec()

    def _pagina_a_pixmap(self, numero: int) -> QPixmap | None:
        try:
            modulo = nucleo._pymupdf()
            doc = modulo.open(str(self.pdf))
            try:
                if getattr(doc, "needs_pass", False) and self.contrasena:
                    doc.authenticate(self.contrasena)
                datos = doc[numero - 1].get_pixmap(dpi=110, alpha=False).tobytes("png")
            finally:
                doc.close()
            imagen = QImage.fromData(datos)
            return None if imagen.isNull() else QPixmap.fromImage(imagen)
        except Exception:  # noqa: BLE001 - es una ayuda visual, nunca un fallo
            logging.getLogger(__name__).debug("Sin vista de la página", exc_info=True)
            return None

    # ── Rehacer una diapositiva ─────────────────────────────────────────────

    def rehacer(self) -> None:
        """Pide otra versión de la diapositiva actual, diciendo qué cambiar."""
        if self._hilo_rehacer is not None:
            return
        if not 0 <= self._indice < len(self.guion.diapositivas):
            return
        if self.peticion is None:
            QMessageBox.information(
                self,
                "No puedo rehacerla desde aquí",
                "Para rehacer una diapositiva hace falta el PDF y los parámetros de la\n"
                "conversión. Abre el repaso desde una conversión, no desde un guion suelto.",
            )
            return

        self._guardar_actual()
        matiz = self._preguntar_matiz()
        if matiz is None:
            return

        posicion = self._indice
        diapositiva = self.guion.diapositivas[posicion]
        vecinas = [
            d.titulo
            for d in self.guion.diapositivas[max(0, posicion - 2) : posicion + 3]
            if d is not diapositiva and d.titulo
        ]
        self._lanzar_rehacer(posicion, diapositiva, matiz, vecinas)

    def _preguntar_matiz(self) -> str | None:
        """Qué cambiar: uno de los atajos de siempre, o lo que se escriba."""
        opciones = [ATAJOS[clave] for clave in ORDEN_MATICES] + ["Otra cosa (la escribo)"]
        elegido, vale = QInputDialog.getItem(
            self, "Rehacer la diapositiva", "¿Qué hay que cambiar?", opciones, 0, False
        )
        if not vale:
            return None
        if elegido != "Otra cosa (la escribo)":
            for clave in ORDEN_MATICES:
                if ATAJOS[clave] == elegido:
                    return clave
        texto, vale = QInputDialog.getText(
            self, "Rehacer la diapositiva", "Dilo con tus palabras:"
        )
        return texto.strip() if vale else None

    def _lanzar_rehacer(self, posicion: int, diapositiva: Any, matiz: str, vecinas: list[str]) -> None:
        from trabajador import Rehacedor

        self._posicion_rehecha = posicion
        self._bloquear_rehacer(True)
        self._hilo_rehacer = QThread(self)
        self._rehacedor = Rehacedor(self.peticion, diapositiva, matiz, vecinas)
        self._rehacedor.moveToThread(self._hilo_rehacer)
        self._hilo_rehacer.started.connect(self._rehacedor.ejecutar)
        self._rehacedor.terminado.connect(self._al_rehacer)
        self._rehacedor.fallo.connect(self._al_fallar_rehacer)
        self._rehacedor.terminado.connect(self._hilo_rehacer.quit)
        self._rehacedor.fallo.connect(self._hilo_rehacer.quit)
        self._hilo_rehacer.finished.connect(self._al_acabar_rehacer)
        self._hilo_rehacer.start()

    def _bloquear_rehacer(self, trabajando: bool) -> None:
        """Mientras se rehace, nada de tocar la diapositiva que está en vuelo."""
        self.boton_rehacer.setText("Rehaciendo…" if trabajando else "Rehacer esta…")
        self.boton_rehacer.setEnabled(not trabajando)
        self.lista.setEnabled(not trabajando)
        self.boton_montar.setEnabled(not trabajando)

    @Slot(object)
    def _al_rehacer(self, rehecha: Any) -> None:
        posicion = getattr(self, "_posicion_rehecha", -1)
        if not 0 <= posicion < len(self.guion.diapositivas):
            return
        # Lo que avisó la verificación era de la versión anterior: ya no vale.
        rehecha.avisos = []
        self._instantanea()
        self.guion.diapositivas[posicion] = rehecha
        self._indice = -1  # el formulario enseña la vieja: que no la vuelva a guardar
        self._poblar_lista()
        self.lista.setCurrentRow(posicion)

    @Slot(str)
    def _al_fallar_rehacer(self, mensaje: str) -> None:
        QMessageBox.warning(self, "No he podido rehacerla", mensaje)

    @Slot()
    def _al_acabar_rehacer(self) -> None:
        if self._hilo_rehacer is not None:
            self._hilo_rehacer.deleteLater()
        self._hilo_rehacer = None
        self._rehacedor = None
        self._bloquear_rehacer(False)

    # ── Salida ──────────────────────────────────────────────────────────────

    def _aceptar(self) -> None:
        self._guardar_actual()
        self.accept()

    def guion_repasado(self) -> Any:
        """El guion con las correcciones hechas."""
        return self.guion
