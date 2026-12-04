"""
Ventana principal: formulario de parámetros, registro y menús.

La ventana no sabe convertir nada: recoge los parámetros, se los pasa a un
`Trabajador` en otro hilo y va enseñando lo que este le cuenta por señales.

El formulario va en **dos columnas** (qué convertir, con qué aspecto y dónde dejarlo · con qué modelo y qué debe decir)
para que todo quepa en la ventana sin tener que desplazarse, que es el tamaño
en el que se abre. Los colores no se escriben aquí: salen de `estilo.py`, que
los adapta al tema claro u oscuro del sistema.
"""

from __future__ import annotations

import html
from datetime import datetime
import platform
import re
import subprocess
import time
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEvent, QThread, QTimer, QUrl, Qt, Slot
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QColor,
    QDesktopServices,
    QFont,
    QFontDatabase,
    QKeySequence,
)
from PySide6.QtWidgets import (
    QApplication,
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
    QInputDialog,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

import ajustes as aj
import diagnostico
import estilo
import vocabulario as voc
from dialogos import (
    DialogoBloques,
    DialogoHistorial,
    DialogoNuevaPlantilla,
    DialogoPreferencias,
    mostrar_acerca_de,
)
from galeria import DialogoGaleria
from repaso import DialogoRepaso
from motor import MODELOS, ErrorDeUso, analizar_pdf, cargar_plantilla, plantillas_disponibles
from motor import pdf_a_pptx as nucleo
from trabajador import ComprobadorClave, Peticion, Trabajador
from vista_plantilla import VistaPlantilla

VERSION = "1.1.0"
SIN_PLANTILLA = "(la incorporada)"
SIN_PERFIL = voc.SIN_PERFIL


def _fuente_monoespaciada(tamano: int) -> QFont:
    """
    La mejor fuente de ancho fijo que haya instalada.

    No se puede pedir «SF Mono» a secas: macOS la instala dentro de Terminal.app
    y no siempre está en el catálogo de fuentes, así que Qt avisa por consola de
    que la familia no existe. Se parte de la monoespaciada que declare el propio
    sistema (Menlo en macOS) y solo se cambia por otra si de verdad está.
    """
    fuente = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    instaladas = set(QFontDatabase.families())
    for preferida in ("SF Mono", "Menlo", "Monaco", "DejaVu Sans Mono"):
        if preferida in instaladas:
            fuente.setFamily(preferida)
            break
    fuente.setPointSize(tamano)
    return fuente


# Anchos mínimos de los campos, para que no se corte el texto que contienen.
ANCHO_RUTA = 300
ANCHO_TEXTO = 230
ANCHO_CORTO = 120


class Ventana(QMainWindow):
    """Ventana única de la app."""

    def __init__(self, ajustes: aj.Ajustes, carpeta_app: Path) -> None:
        super().__init__()
        self.ajustes = ajustes
        self.carpeta_app = carpeta_app
        self.hilo: QThread | None = None
        # Reloj de la conversión: cuándo empezó y un temporizador que repinta
        # el estado cada segundo para que se vea el tiempo transcurrido.
        self._t_inicio: float | None = None
        self._acumulado = 0.0  # segundos de tramos anteriores (antes del repaso)
        self._avance: tuple[int, int] | None = None  # (pasos hechos, pasos totales)
        self._cache_historial: tuple[float, list[Any]] = (-1.0, [])
        self._avisos_coste: list[str] = []
        self._reloj = QTimer(self)
        self._reloj.setInterval(1000)
        self._reloj.timeout.connect(lambda: self._poner_estado(*self._ultimo_estado))
        self.trabajador: Trabajador | None = None
        # Hilo aparte para comprobar una clave: es una llamada corta, pero con
        # la red de por medio no debe congelar la ventana.
        self._hilo_clave: QThread | None = None
        self._comprobador: ComprobadorClave | None = None
        self.ultima_salida: Path | None = None
        self.color_elegido = ""
        # Decisiones tomadas en la galería de figuras, por huella. Se olvidan
        # al cambiar de PDF: son de ese documento, no del formulario.
        self.figuras_excluidas: set[int] = set()
        self.figuras_elegidas: dict[int, int] = {}
        # Bloques temáticos fijados para este PDF; vacío = los decide el modelo.
        self.bloques: list[str] = []
        self._info_pdf: Any = None  # InfoPdf del PDF cargado, para la previsión

        # Mientras se rellena el formulario desde las preferencias, los cambios
        # no deben volver a guardarse (y «plantilla» se vaciaría al recargar).
        self._cargando = True
        self._guardado = QTimer(self)
        self._guardado.setSingleShot(True)
        self._guardado.setInterval(600)
        self._guardado.timeout.connect(self._guardar_valores)

        self.setWindowTitle("PDF a PPTX")
        self.setAcceptDrops(True)

        self._construir_interfaz()
        self._crear_menus()
        self._aplicar_estilo()
        self._cargar_valores()
        self.recargar_plantillas()
        self.recargar_perfiles()
        self.recargar_claves()
        self._actualizar_limite_modelo()
        self._restaurar_geometria()
        self._poner_estado("Listo", "atenuado")
        self._cargando = False
        self._conectar_autoguardado()

    # ╔═══════════════════════════════════════════════════════════════════════╗
    # ║ Construcción de la interfaz                                          ║
    # ╚═══════════════════════════════════════════════════════════════════════╝

    def _construir_interfaz(self) -> None:
        division = QSplitter(Qt.Orientation.Horizontal)
        division.addWidget(self._panel_parametros())
        division.addWidget(self._panel_trabajo())
        division.setStretchFactor(0, 5)
        division.setStretchFactor(1, 3)
        division.setChildrenCollapsible(False)
        division.setSizes([1000, 390])
        self.division = division
        self.setCentralWidget(division)

        # Estado permanente a la derecha de la barra inferior: de dónde sale la
        # clave de la API. Es lo primero que se pregunta uno cuando algo falla.
        self.etiqueta_clave = QLabel()
        estilo.atenuar(self.etiqueta_clave)
        self.statusBar().addPermanentWidget(self.etiqueta_clave)
        self._accesibilidad()

    def _accesibilidad(self) -> None:
        """
        Nombres para lector de pantalla (VoiceOver) en lo que Qt no puede deducir.

        Los campos con etiqueta («Modelo:») ya la toman como nombre a través
        del `buddy` del formulario. Aquí van los que no tienen etiqueta propia:
        campos que comparten fila con un botón, el registro y la barra de
        progreso. También se indica el atajo en los botones principales, para
        quien no mira el menú.
        """
        nombres = {
            self.campo_pdf: "PDF de entrada",
            self.campo_carpeta: "Carpeta donde se guardan las presentaciones",
            self.spin_preguntas: "Preguntas de repaso por bloque",
            self.registro: "Registro de la conversión",
            self.barra: "Progreso de la conversión",
        }
        for widget, nombre in nombres.items():
            widget.setAccessibleName(nombre)
        self.estado.setAccessibleName("Estado de la conversión")
        self.prevision.setAccessibleName("Previsión de coste y tiempo")

        def con_atajo(boton: QPushButton, texto: str, atajo: str) -> None:
            nativo = QKeySequence(atajo).toString(QKeySequence.SequenceFormat.NativeText)
            boton.setToolTip(f"{texto} ({nativo})")

        con_atajo(self.boton_convertir, "Convertir el PDF", "Ctrl+R")
        con_atajo(self.boton_cancelar, "Cancelar la conversión en marcha", "Ctrl+.")
        nativo = QKeySequence("Ctrl+Shift+R").toString(QKeySequence.SequenceFormat.NativeText)
        self.boton_guion.setToolTip(self.boton_guion.toolTip() + f" ({nativo})")

    def _formulario(self) -> QFormLayout:
        """Un QFormLayout con el mismo reparto de espacio en todos los grupos."""
        return estilo.formulario()

    @staticmethod
    def _ajustar_alto(etiqueta: QLabel) -> QLabel:
        """
        Deja que una etiqueta con ajuste de línea reserve el alto que necesita.

        Sin esto, su `sizeHint` se calcula como si fuera de una sola línea, el
        grupo que la contiene se queda corto y el texto aparece recortado o
        pisando la fila siguiente.
        """
        politica = etiqueta.sizePolicy()
        politica.setHeightForWidth(True)
        politica.setVerticalPolicy(QSizePolicy.Policy.MinimumExpanding)
        etiqueta.setSizePolicy(politica)
        return etiqueta

    @classmethod
    def _ayuda(cls, texto: str) -> QLabel:
        """Texto de apoyo bajo un campo: atenuado, pero legible en ambos temas."""
        etiqueta = QLabel(texto)
        etiqueta.setWordWrap(True)
        cls._ajustar_alto(etiqueta)
        estilo.atenuar(etiqueta)
        return etiqueta

    @staticmethod
    def _poner_ruta(campo: QLineEdit, texto: str) -> None:
        """
        Escribe una ruta en su campo y la deja leída desde el principio.

        Sin esto, el cursor se queda al final y el campo se desplaza con él: una
        ruta larga aparece cortada por la izquierda, con el primer carácter a
        medias, que es justo lo que confunde al mirarla.
        """
        campo.setText(texto)
        campo.setCursorPosition(0)

    @staticmethod
    def _con_boton(campo: QWidget, *botones: QWidget) -> QWidget:
        """Un campo con sus botones al lado, como una sola fila del formulario."""
        caja = QWidget()
        fila = QHBoxLayout(caja)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(6)
        fila.addWidget(campo, 1)
        for boton in botones:
            fila.addWidget(boton)
        return caja

    def _panel_parametros(self) -> QWidget:
        """
        Columna izquierda: todo lo configurable, en dos columnas de grupos.

        Izquierda, «qué convertir, con qué aspecto y dónde dejarlo»; derecha,
        «con qué modelo y qué debe decir». Va dentro de un área con barra de
        desplazamiento por si alguien encoge mucho la ventana, pero al tamaño
        en que se abre no hace falta usarla.
        """
        contenido = QWidget()
        columnas = QHBoxLayout(contenido)
        columnas.setContentsMargins(14, 14, 14, 14)
        columnas.setSpacing(14)

        # Dos columnas independientes: así cada grupo conserva su altura
        # natural y se apilan desde arriba, en vez de estirarse para igualar
        # filas. El reparto busca que las dos midan parecido (unos 780 px cada
        # una): «Contenido» creció con el encargo y los perfiles y es el grupo más alto.
        for grupos in (
            (self._grupo_entrada(), self._grupo_diseno(), self._grupo_salida()),
            (self._grupo_modelo(), self._grupo_contenido()),
        ):
            columna = QVBoxLayout()
            columna.setSpacing(14)
            for grupo in grupos:
                grupo.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
                columna.addWidget(grupo)
            columna.addStretch(1)
            columnas.addLayout(columna, 1)

        area = QScrollArea()
        self.area_parametros = area
        area.setWidget(contenido)
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.Shape.NoFrame)
        area.setMinimumWidth(600)
        return area

    # ── Grupos del formulario ───────────────────────────────────────────────

    def _grupo_entrada(self) -> QGroupBox:
        grupo = QGroupBox("PDF de entrada")
        formulario = self._formulario()

        self.campo_pdf = QLineEdit()
        self.campo_pdf.setMinimumWidth(ANCHO_RUTA)
        self.campo_pdf.setPlaceholderText("Arrastra un PDF aquí")
        self.campo_pdf.setClearButtonEnabled(True)
        self.campo_pdf.textChanged.connect(self.campo_pdf.setToolTip)
        self.campo_pdf.editingFinished.connect(self._al_cambiar_pdf)
        boton = QPushButton("Elegir…")
        boton.clicked.connect(self.abrir_pdf)
        formulario.addRow("Fichero:", self._con_boton(self.campo_pdf, boton))

        self.info_pdf = QLabel("Ningún PDF elegido todavía.")
        self.info_pdf.setWordWrap(True)
        self._ajustar_alto(self.info_pdf)
        estilo.atenuar(self.info_pdf)
        formulario.addRow(self.info_pdf)

        self.campo_paginas = QLineEdit()
        self.campo_paginas.setMinimumWidth(ANCHO_CORTO)
        self.campo_paginas.setPlaceholderText("Todas · por ejemplo 8-30")
        formulario.addRow("Páginas:", self.campo_paginas)

        self.campo_contrasena = QLineEdit()
        self.campo_contrasena.setMinimumWidth(ANCHO_CORTO)
        self.campo_contrasena.setEchoMode(QLineEdit.EchoMode.Password)
        self.campo_contrasena.setPlaceholderText("Solo si el PDF está protegido")
        formulario.addRow("Contraseña:", self.campo_contrasena)

        grupo.setLayout(formulario)
        return grupo

    def _grupo_salida(self) -> QGroupBox:
        grupo = QGroupBox("Dónde se guarda")
        formulario = self._formulario()

        self.campo_carpeta = QLineEdit()
        self.campo_carpeta.setMinimumWidth(ANCHO_RUTA)
        self.campo_carpeta.setPlaceholderText("La carpeta del PDF de entrada")
        self.campo_carpeta.setClearButtonEnabled(True)
        self.campo_carpeta.textChanged.connect(self.campo_carpeta.setToolTip)
        boton = QPushButton("Elegir…")
        boton.clicked.connect(self._elegir_carpeta_salida)
        abrir = QPushButton("Abrir")
        abrir.setToolTip("Abrir esta carpeta en el Finder")
        abrir.clicked.connect(self.abrir_carpeta_salidas)
        formulario.addRow("Carpeta:", self._con_boton(self.campo_carpeta, boton, abrir))

        self.campo_nombre = QLineEdit()
        self.campo_nombre.setMinimumWidth(ANCHO_RUTA)
        self.campo_nombre.setPlaceholderText("Se toma del nombre del PDF")
        self.campo_nombre.setClearButtonEnabled(True)
        formulario.addRow("Nombre:", self.campo_nombre)

        self.casilla_guion = QCheckBox("Guardar también el guion en JSON")
        self.casilla_guion.setToolTip(
            "El guion se puede revisar y retocar, y luego montar la presentación\n"
            "sin volver a llamar a la API (Archivo → Construir desde un guion…)"
        )
        formulario.addRow(self.casilla_guion)

        self.casilla_repaso = QCheckBox("Repasar el guion antes de montar")
        self.casilla_repaso.setToolTip(
            "Antes de montar el .pptx se abre el guion diapositiva a diapositiva: editar\n"
            "el texto, reordenar, borrar, cambiar el tipo o quitar una figura. Lo que\n"
            "sale de ahí se monta sin volver a llamar a la API, así que no cuesta nada."
        )
        formulario.addRow(self.casilla_repaso)
        formulario.addRow(self._ayuda("Nunca se sobrescribe: si el nombre ya existe, se añade «-1»."))

        grupo.setLayout(formulario)
        return grupo

    def _grupo_diseno(self) -> QGroupBox:
        grupo = QGroupBox("Diseño")
        formulario = self._formulario()

        self.combo_plantilla = QComboBox()
        self.combo_plantilla.setMinimumWidth(ANCHO_TEXTO)
        boton = QPushButton("Desde .pptx…")
        boton.clicked.connect(self.crear_plantilla)
        formulario.addRow("Plantilla:", self._con_boton(self.combo_plantilla, boton))

        self.casilla_color = QCheckBox("Cambiar el color principal")
        self.casilla_color.toggled.connect(self._al_cambiar_casilla_color)
        self.boton_color = QPushButton("Elegir…")
        self.boton_color.setEnabled(False)
        self.boton_color.clicked.connect(self._elegir_color)
        self.muestra_color = QLabel()
        self.muestra_color.setFixedSize(22, 22)
        self.muestra_color.setVisible(False)
        fila = QWidget()
        caja = QHBoxLayout(fila)
        caja.setContentsMargins(0, 0, 0, 0)
        caja.setSpacing(6)
        caja.addWidget(self.casilla_color)
        caja.addWidget(self.muestra_color)
        caja.addWidget(self.boton_color)
        caja.addStretch(1)
        formulario.addRow("Color:", fila)
        formulario.addRow(self._ayuda("Sin marcar, manda el color de la plantilla."))

        self.vista_plantilla = VistaPlantilla()
        formulario.addRow(self.vista_plantilla)
        self.descripcion_plantilla = self._ayuda("")
        formulario.addRow(self.descripcion_plantilla)
        self.combo_plantilla.currentTextChanged.connect(self._refrescar_vista_plantilla)

        grupo.setLayout(formulario)
        return grupo

    def _grupo_modelo(self) -> QGroupBox:
        grupo = QGroupBox("Modelo")
        formulario = self._formulario()

        # Con una sola clave esta fila sobra y solo estorba: se oculta sola.
        self.combo_clave = QComboBox()
        self.combo_clave.setMinimumWidth(ANCHO_TEXTO)
        self.combo_clave.setToolTip("Qué cuenta de Anthropic paga esta conversión")
        self.fila_clave = QWidget()
        fila = QHBoxLayout(self.fila_clave)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(6)
        fila.addWidget(self.combo_clave, 1)
        self.boton_probar_clave = QPushButton("Probar")
        self.boton_probar_clave.setToolTip("Pregunta a la API si la clave sirve (no gasta tokens)")
        self.boton_probar_clave.clicked.connect(self.probar_clave)
        fila.addWidget(self.boton_probar_clave)
        self.etiqueta_fila_clave = QLabel("Clave:")
        formulario.addRow(self.etiqueta_fila_clave, self.fila_clave)

        self.combo_modelo = QComboBox()
        self.combo_modelo.setEditable(True)
        self.combo_modelo.setMinimumWidth(ANCHO_TEXTO)
        for nombre, descripcion in MODELOS.items():
            self.combo_modelo.addItem(nombre)
            self.combo_modelo.setItemData(
                self.combo_modelo.count() - 1, descripcion, Qt.ItemDataRole.ToolTipRole
            )
        formulario.addRow("Modelo:", self.combo_modelo)

        self.combo_effort = QComboBox()
        voc.llenar(self.combo_effort, voc.ESFUERZOS)
        self.combo_effort.setMinimumWidth(ANCHO_CORTO)
        self.combo_effort.setToolTip(
            "Cuánto piensa el modelo antes de responder.\n"
            "En los modelos 5.x sustituye a «temperature», que la API eliminó."
        )
        formulario.addRow("Esfuerzo:", self.combo_effort)

        self.spin_tokens = QSpinBox()
        self.spin_tokens.setRange(1000, 128_000)
        self.spin_tokens.setSingleStep(1000)
        self.spin_tokens.setGroupSeparatorShown(True)
        self.spin_tokens.setMinimumWidth(ANCHO_CORTO)
        self.spin_tokens.setToolTip("Tope de salida en cada llamada")
        formulario.addRow("Máx. tokens:", self.spin_tokens)
        self.ayuda_tokens = self._ayuda("")
        formulario.addRow(self.ayuda_tokens)
        self.combo_modelo.currentTextChanged.connect(self._actualizar_limite_modelo)

        self.combo_modo = QComboBox()
        self.combo_modo.setMinimumWidth(ANCHO_TEXTO)
        voc.llenar(self.combo_modo, voc.MODOS)
        formulario.addRow("Lectura:", self.combo_modo)

        self.spin_lote = QSpinBox()
        self.spin_lote.setRange(1, 60)
        self.spin_lote.setMinimumWidth(ANCHO_CORTO)
        self.spin_lote.setToolTip("Páginas que se envían al modelo en cada llamada")
        formulario.addRow("Páginas por lote:", self.spin_lote)

        self.spin_diapositivas = QSpinBox()
        self.spin_diapositivas.setRange(1, 200)
        self.spin_diapositivas.setMinimumWidth(ANCHO_CORTO)
        self.spin_diapositivas.setToolTip("Sin contar portada, índice ni cierre")
        formulario.addRow("Máx. diapositivas:", self.spin_diapositivas)

        estilo.acortar(
            self.combo_effort, self.spin_tokens, self.spin_lote, self.spin_diapositivas
        )
        grupo.setLayout(formulario)
        return grupo

    def _grupo_contenido(self) -> QGroupBox:
        grupo = QGroupBox("Contenido")
        formulario = self._formulario()

        # Editable a propósito: casi siempre es uno de los dos, pero el idioma
        # viaja al prompt tal cual, así que cualquier otro tiene que caber.
        self.combo_idioma = QComboBox()
        self.combo_idioma.setEditable(True)
        self.combo_idioma.setMinimumWidth(ANCHO_TEXTO)
        self.combo_idioma.addItems(voc.IDIOMAS + [voc.OTRO_IDIOMA])
        self.combo_idioma.setToolTip(
            "En qué idioma se redacta la presentación.\n"
            "Con «Otro…» se puede escribir cualquier otro."
        )
        self.combo_idioma.activated.connect(self._al_elegir_idioma)
        formulario.addRow("Idioma:", self.combo_idioma)

        # La etiqueta que PowerPoint usará para corregir la ortografía: se ve
        # al momento, no solo en el registro después de convertir.
        self.etiqueta_idioma = QLabel()
        self.etiqueta_idioma.setWordWrap(True)
        self._ajustar_alto(self.etiqueta_idioma)
        estilo.atenuar(self.etiqueta_idioma)
        formulario.addRow(self.etiqueta_idioma)
        self.combo_idioma.editTextChanged.connect(self._actualizar_etiqueta_idioma)
        self.combo_idioma.currentIndexChanged.connect(self._actualizar_etiqueta_idioma)
        self._actualizar_etiqueta_idioma()

        self.campo_publico = QLineEdit()
        self.campo_publico.setMinimumWidth(ANCHO_TEXTO)
        self.campo_publico.setToolTip("Cambia el nivel de detalle y el vocabulario")
        formulario.addRow("Público:", self.campo_publico)

        self.campo_tono = QLineEdit()
        self.campo_tono.setMinimumWidth(ANCHO_TEXTO)
        formulario.addRow("Tono:", self.campo_tono)

        self.campo_instrucciones = QPlainTextEdit()
        self.campo_instrucciones.setMinimumWidth(ANCHO_TEXTO)
        self.campo_instrucciones.setFixedHeight(50)
        self.campo_instrucciones.setPlaceholderText(
            "Encargo para esta presentación: «define cada término la primera vez»…"
        )
        self.campo_instrucciones.setToolTip(
            "Se añade al final del prompt, donde más pesa, y manda sobre el resto\n"
            "si algo se contradice. Déjalo vacío si no hace falta."
        )
        formulario.addRow("Encargo:", self.campo_instrucciones)

        # Perfiles: público, tono y encargo guardados juntos para reutilizarlos.
        self.combo_perfil = QComboBox()
        self.combo_perfil.setMinimumWidth(ANCHO_CORTO)
        self.combo_perfil.setToolTip(
            "Público, tono y encargo guardados juntos, para no reescribirlos en cada clase"
        )
        self.combo_perfil.currentIndexChanged.connect(self._al_elegir_perfil)
        boton_guardar_perfil = QPushButton("Guardar…")
        boton_guardar_perfil.setToolTip("Guarda el público, el tono y el encargo actuales como perfil")
        boton_guardar_perfil.clicked.connect(self.guardar_perfil)
        boton_borrar_perfil = QPushButton("Borrar")
        boton_borrar_perfil.clicked.connect(self.borrar_perfil)
        formulario.addRow(
            "Perfil:", self._con_boton(self.combo_perfil, boton_guardar_perfil, boton_borrar_perfil)
        )

        self.boton_bloques = QPushButton("Bloques…")
        self.boton_bloques.setAutoDefault(False)
        self.boton_bloques.setToolTip(
            "Fija los bloques temáticos antes de generar, tomándolos del índice del\n"
            "PDF o escribiéndolos. El modelo abrirá una sección por bloque y repartirá\n"
            "el contenido entre ellos, en vez de decidirlo lote a lote."
        )
        self.boton_bloques.clicked.connect(self.elegir_bloques)
        # De una sola línea a propósito: el formulario ya va justo de alto y la
        # lista entera cabe en el tooltip, que es donde se consulta.
        self.resumen_bloques = QLabel("Los decide el modelo")
        self.resumen_bloques.setWordWrap(False)
        estilo.atenuar(self.resumen_bloques)
        formulario.addRow("Bloques:", self._con_boton(self.resumen_bloques, self.boton_bloques))

        self.spin_preguntas = QSpinBox()
        self.spin_preguntas.setRange(0, 5)
        self.spin_preguntas.setSpecialValueText("Ninguna")
        self.spin_preguntas.setSuffix(" por bloque")
        self.spin_preguntas.setToolTip(
            "Preguntas de repaso sobre lo que dice el guion, no sobre todo el PDF.\n"
            "La respuesta va a las notas del ponente, nunca a la diapositiva."
        )
        self.combo_preguntas = QComboBox()
        voc.llenar(self.combo_preguntas, voc.DESTINOS_REPASO)
        self.combo_preguntas.setEnabled(False)
        self.spin_preguntas.valueChanged.connect(
            lambda n: self.combo_preguntas.setEnabled(bool(n))
        )
        fila_preguntas = QHBoxLayout()
        fila_preguntas.setContentsMargins(0, 0, 0, 0)
        fila_preguntas.addWidget(self.spin_preguntas)
        fila_preguntas.addWidget(self.combo_preguntas, 1)
        caja_preguntas = QWidget()
        caja_preguntas.setLayout(fila_preguntas)
        formulario.addRow("Repaso:", caja_preguntas)

        self.casilla_guion_clase = QCheckBox("Guion de clase")
        self.casilla_guion_clase.setToolTip(
            "Un .md con las notas del ponente en primer plano y la página del PDF\n"
            "de la que sale cada diapositiva. Para quien expone."
        )
        self.casilla_resumen = QCheckBox("Resumen")
        self.casilla_resumen.setToolTip(
            "Un .md con lo expuesto, sin notas, para subirlo tal cual a isa.umh.es\n"
            "o a GitHub Pages. Para quien asistió."
        )
        fila_extras = QHBoxLayout()
        fila_extras.setContentsMargins(0, 0, 0, 0)
        fila_extras.addWidget(self.casilla_guion_clase)
        fila_extras.addWidget(self.casilla_resumen)
        fila_extras.addStretch(1)
        caja_extras = QWidget()
        caja_extras.setLayout(fila_extras)
        formulario.addRow("Además:", caja_extras)

        self.casilla_notas = QCheckBox("Notas del ponente")
        self.casilla_indice = QCheckBox("Diapositiva de índice")
        self.casilla_cierre = QCheckBox("Diapositiva de cierre")
        self.casilla_figuras = QCheckBox("Llevar las figuras del PDF a las diapositivas")
        self.casilla_figuras.setToolTip(
            "Busca esquemas, gráficas, tablas y fotos en la página de origen de cada\n"
            "diapositiva, y lleva la mejor. Descarta logotipos, cabeceras y párrafos\n"
            "enmarcados, y no repite la misma figura dos veces.\n\n"
            "Necesita Pillow. Con PyMuPDF (pip install pymupdf) reconoce además los\n"
            "esquemas vectoriales: GRAFCET, diagramas de bloques, gráficas…"
        )
        self.casilla_hueco = QCheckBox("Dejar un hueco en vez de la imagen")
        self.casilla_hueco.setToolTip(
            "Marca dónde iría cada figura con un recuadro de su misma forma y la página\n"
            "de la que sale, para pegarla tú a mano: en mejor calidad, rehecha, o\n"
            "sencillamente otra. La maqueta queda igual."
        )
        self.casilla_hueco.setEnabled(False)
        self.casilla_figuras.toggled.connect(self.casilla_hueco.setEnabled)

        for casilla in (self.casilla_notas, self.casilla_indice, self.casilla_cierre, self.casilla_figuras):
            formulario.addRow(casilla)
        self.boton_galeria = QPushButton("Ver las figuras…")
        self.boton_galeria.setAutoDefault(False)
        self.boton_galeria.setToolTip(
            "Enseña todas las figuras que se detectan en el PDF, con su página y su\n"
            "puntuación, para descartar las que no sirvan y elegir la buena cuando\n"
            "una página tiene varias. No gasta tokens."
        )
        self.boton_galeria.setEnabled(False)
        self.boton_galeria.clicked.connect(self.ver_figuras)
        self.casilla_figuras.toggled.connect(self._actualizar_boton_galeria)

        sangria = QHBoxLayout()
        sangria.addSpacing(22)
        sangria.addWidget(self.casilla_hueco)
        sangria.addStretch(1)
        sangria.addWidget(self.boton_galeria)
        formulario.addRow(sangria)

        grupo.setLayout(formulario)
        return grupo

    # ── Panel de trabajo ────────────────────────────────────────────────────

    def _panel_trabajo(self) -> QWidget:
        """Columna derecha: estado, botones, progreso y registro."""
        panel = QWidget()
        caja = QVBoxLayout(panel)
        caja.setContentsMargins(6, 14, 14, 14)
        caja.setSpacing(10)

        self.boton_convertir = QPushButton("Convertir")
        self.boton_convertir.setDefault(True)
        self.boton_convertir.setMinimumHeight(30)
        self.boton_convertir.clicked.connect(self.convertir)
        self.boton_guion = QPushButton("Solo el guion")
        self.boton_guion.setMinimumHeight(30)
        self.boton_guion.setToolTip(
            "Genera el guion en JSON para revisarlo; luego se monta sin gastar tokens"
        )
        self.boton_guion.clicked.connect(self.solo_guion)
        self.boton_cancelar = QPushButton("Cancelar")
        self.boton_cancelar.setMinimumHeight(30)
        self.boton_cancelar.setEnabled(False)
        self.boton_cancelar.clicked.connect(self.cancelar)
        fila = QHBoxLayout()
        fila.setSpacing(8)
        fila.addWidget(self.boton_convertir, 2)
        fila.addWidget(self.boton_guion, 1)
        fila.addWidget(self.boton_cancelar, 1)
        caja.addLayout(fila)

        self.prevision = QLabel()
        self.prevision.setWordWrap(True)
        self.prevision.setToolTip(
            "Cálculo local, sin llamar a la API: páginas, lotes y cupo de diapositivas.\n"
            "Es una previsión, no un presupuesto. El coste real sale al terminar."
        )
        self._ajustar_alto(self.prevision)
        estilo.atenuar(self.prevision)
        caja.addWidget(self.prevision)

        self.estado = QLabel()
        self.estado.setTextFormat(Qt.TextFormat.RichText)
        caja.addWidget(self.estado)

        self.barra = QProgressBar()
        self.barra.setRange(0, 1)
        self.barra.setValue(0)
        self.barra.setTextVisible(True)
        self.barra.setFormat("")
        self.barra.setVisible(False)  # solo aparece mientras se trabaja
        caja.addWidget(self.barra)

        self.registro = QPlainTextEdit()
        self.registro.setReadOnly(True)
        self.registro.setPlaceholderText(
            "Aquí se ve lo que va haciendo la conversión.\n\n"
            "Arrastra un PDF a la ventana para empezar."
        )
        self.registro.setFont(_fuente_monoespaciada(11))
        self.registro.setMinimumWidth(320)
        self.registro.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        caja.addWidget(self.registro, 1)

        self.boton_abrir = QPushButton("Abrir presentación")
        self.boton_abrir.setEnabled(False)
        self.boton_abrir.clicked.connect(self.abrir_resultado)
        self.boton_finder = QPushButton("Mostrar en el Finder")
        self.boton_finder.setEnabled(False)
        self.boton_finder.clicked.connect(self.mostrar_en_finder)
        fila = QHBoxLayout()
        fila.setSpacing(8)
        fila.addWidget(self.boton_abrir)
        fila.addWidget(self.boton_finder)
        fila.addStretch(1)
        caja.addLayout(fila)
        return panel

    # ── Estilo y tema ───────────────────────────────────────────────────────

    def _aplicar_estilo(self, arrastrando: bool = False) -> None:
        """Aplica los colores del tema actual a toda la ventana."""
        self.setStyleSheet(
            estilo.hoja_zona_de_soltar(self) if arrastrando else estilo.hoja_de_estilo(self)
        )

    def changeEvent(self, evento: QEvent) -> None:  # noqa: N802 - nombre de Qt
        """Si el sistema cambia de claro a oscuro, se repintan los colores."""
        super().changeEvent(evento)
        if evento.type() in (QEvent.Type.PaletteChange, QEvent.Type.ApplicationPaletteChange):
            self._aplicar_estilo()
            for etiqueta in self.findChildren(QLabel):
                if etiqueta.property("atenuada"):
                    estilo.atenuar(etiqueta)
            self._pintar_info_pdf(*self._ultima_info)
            self._poner_estado(*self._ultimo_estado)
            self._actualizar_etiqueta_idioma()

    def _poner_estado(self, texto: str, tono: str = "atenuado") -> None:
        """Línea de estado con un punto de color delante."""
        self._ultimo_estado = (texto, tono)
        color = estilo.atenuado(self) if tono == "atenuado" else estilo.color(tono, self)
        visible = texto
        if self._t_inicio is not None:
            activos = self._segundos_activos()
            visible += f" · {self._tiempo(activos)}"
            restante = self._restante(activos)
            if restante:
                visible += f" · quedan {restante}"
        self.estado.setText(
            f'<span style="color:{color.name()}">●</span> '
            f'<span style="color:{estilo.atenuado(self).name()}">{html.escape(visible)}</span>'
        )

    @staticmethod
    def _tiempo(segundos: float) -> str:
        """«42 s», «1 min 05 s», «1 h 02 min»."""
        total = int(segundos)
        horas, resto = divmod(total, 3600)
        minutos, seg = divmod(resto, 60)
        if horas:
            return f"{horas} h {minutos:02d} min"
        if minutos:
            return f"{minutos} min {seg:02d} s"
        return f"{seg} s"

    @staticmethod
    def _aproximado(segundos: float) -> str:
        """«~40 s», «~3 min», «~1 h 20 min»: un orden de magnitud, no un cronómetro."""
        if segundos < 45:
            return f"~{max(5, round(segundos / 5) * 5)} s"
        minutos = max(1, round(segundos / 60))
        if minutos < 90:
            return f"~{minutos} min"
        horas, resto = divmod(minutos, 60)
        return f"~{horas} h {resto:02d} min"

    def _restante(self, activos: float) -> str:
        """
        Lo que queda, según lo que se ha tardado en cada paso hasta ahora.

        Se calcula con el ritmo real de ESTA conversión, así que es más fiable
        que cualquier media; hasta que no hay un paso hecho no se dice nada.
        """
        if self._avance is None:
            return ""
        hechos, total = self._avance
        if hechos < 1 or total <= hechos:
            return ""
        return self._aproximado(activos / hechos * (total - hechos))

    def _segundos_activos(self) -> float:
        """Lo acumulado en tramos anteriores más el tramo en curso."""
        tramo = time.monotonic() - self._t_inicio if self._t_inicio is not None else 0.0
        return self._acumulado + tramo

    def _pausar_reloj(self) -> None:
        """
        Para el reloj sin perder lo contado.

        Al repasar el guion la conversión se parte en dos: las consultas y,
        después de revisar, el montaje. Lo que se tarda en revisar no cuenta,
        pero lo que costaron las consultas sí.
        """
        self._acumulado = self._segundos_activos()
        self._t_inicio = None
        self._avance = None
        self._reloj.stop()

    def _parar_reloj(self) -> str:
        """Detiene el reloj, lo pone a cero y devuelve el tiempo total."""
        total = self._segundos_activos()
        self._reloj.stop()
        self._t_inicio = None
        self._acumulado = 0.0
        self._avance = None
        return self._tiempo(total)

    def _pintar_info_pdf(self, texto: str, tono: str) -> None:
        """Datos del PDF elegido, con color según lo que haya que advertir."""
        self._ultima_info = (texto, tono)
        self.info_pdf.setText(texto)
        if tono == "atenuado":
            estilo.atenuar(self.info_pdf)
        else:
            estilo.pintar(self.info_pdf, estilo.color(tono, self))

    _ultimo_estado: tuple[str, str] = ("Listo", "atenuado")
    _ultima_info: tuple[str, str] = ("Ningún PDF elegido todavía.", "atenuado")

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
        archivo.addAction(self._accion("Convertir una carpeta…", self.convertir_carpeta, "Ctrl+Shift+F"))
        archivo.addAction(self._accion("Construir desde un guion…", self.desde_guion, "Ctrl+Shift+O"))
        archivo.addSeparator()
        archivo.addAction(self._accion("Abrir la carpeta de salidas", self.abrir_carpeta_salidas))
        archivo.addAction(
            self._accion("Mostrar el resultado en el Finder", self.mostrar_en_finder, "Ctrl+Shift+J")
        )
        archivo.addSeparator()
        archivo.addAction(
            self._accion("Historial de conversiones…", self.ver_historial, "Ctrl+Shift+H")
        )
        archivo.addAction(self._accion("Vaciar la caché…", self.vaciar_cache))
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
        ayuda.addAction(self._accion("Manual de la app", lambda: self._abrir_doc("MANUAL.md")))
        ayuda.addAction(
            self._accion("Manual para programarla", lambda: self._abrir_doc("MANUAL_VSCODE.md"))
        )
        ayuda.addAction(self._accion("Guía del código", lambda: self._abrir_doc("docs/GUIA_APP_MACOS.md")))
        ayuda.addSeparator()
        ayuda.addAction(self._accion("Copiar diagnóstico", self.copiar_diagnostico))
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
                      self.combo_clave, self.combo_perfil, self.combo_idioma):
            combo.currentTextChanged.connect(self._programar_guardado)
        self.combo_modo.currentIndexChanged.connect(self._programar_guardado)
        self.combo_clave.currentIndexChanged.connect(self._al_cambiar_clave)
        for spin in (self.spin_tokens, self.spin_lote, self.spin_diapositivas):
            spin.valueChanged.connect(self._programar_guardado)
        for casilla in (
            self.casilla_notas, self.casilla_indice, self.casilla_cierre,
            self.casilla_figuras, self.casilla_hueco, self.casilla_guion, self.casilla_color,
            self.casilla_repaso, self.casilla_guion_clase, self.casilla_resumen,
        ):
            casilla.toggled.connect(self._programar_guardado)

        # Lo que cambia la previsión de coste: modelo, modo, páginas y cupos.
        self.combo_modelo.currentTextChanged.connect(self._actualizar_prevision)
        self.combo_modo.currentIndexChanged.connect(self._actualizar_prevision)
        self.campo_paginas.textChanged.connect(self._actualizar_prevision)
        for spin in (self.spin_tokens, self.spin_lote, self.spin_diapositivas):
            spin.valueChanged.connect(self._actualizar_prevision)
        self.spin_preguntas.valueChanged.connect(self._programar_guardado)
        self.combo_preguntas.currentIndexChanged.connect(self._programar_guardado)

    def _al_cambiar_clave(self, *_) -> None:
        if not self._cargando:
            self._actualizar_estado_clave()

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
        self.combo_modelo.setCurrentText(str(a.obtener("modelo")))
        voc.elegir(self.combo_effort, str(a.obtener("effort")))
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
        self.campo_instrucciones.setPlainText(str(a.obtener("instrucciones")))
        self.casilla_guion.setChecked(bool(a.obtener("guardar_guion")))
        self.casilla_repaso.setChecked(bool(a.obtener("repasar_guion")))
        self.casilla_guion_clase.setChecked(bool(a.obtener("guion_de_clase")))
        self.casilla_resumen.setChecked(bool(a.obtener("resumen")))
        self.spin_preguntas.setValue(int(a.obtener("preguntas") or 0))
        destino = str(a.obtener("preguntas_destino") or "diapositivas")
        posicion = self.combo_preguntas.findData(destino)
        self.combo_preguntas.setCurrentIndex(max(0, posicion))
        self._cargar_color(str(a.obtener("color")), bool(a.obtener("usar_color")))
        self._cargando = False

    def _guardar_valores(self) -> None:
        """Recuerda los parámetros para la próxima vez."""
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
                "clave": self._clave_elegida(),
                "figuras_hueco": self.casilla_hueco.isChecked(),
                "instrucciones": self.campo_instrucciones.toPlainText().strip(),
                "perfil": self.combo_perfil.currentText(),
                "guardar_guion": self.casilla_guion.isChecked(),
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

    # ╔═══════════════════════════════════════════════════════════════════════╗
    # ║ Acciones                                                             ║
    # ╚═══════════════════════════════════════════════════════════════════════╝

    def abrir_pdf(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Elige un PDF", str(self.ajustes.obtener("ultima_carpeta_pdf")), "Documentos PDF (*.pdf)"
        )
        if ruta:
            self.cargar_pdf(Path(ruta))

    def cargar_pdf(self, ruta: Path) -> None:
        """Pone el PDF en el formulario y enseña sus datos."""
        self._poner_ruta(self.campo_pdf, str(ruta))
        self._al_cambiar_pdf()

    def _al_cambiar_pdf(self) -> None:
        texto = self.campo_pdf.text().strip()
        if texto != getattr(self, "_pdf_anterior", None):
            # Las figuras descartadas eran de aquel documento, no de este.
            self.figuras_excluidas.clear()
            self.figuras_elegidas.clear()
            self.bloques.clear()
            self._actualizar_resumen_bloques()
            self._pdf_anterior = texto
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
            self.setWindowTitle(f"PDF a PPTX — {ruta.name}")
            self.ajustes.fijar("ultima_carpeta_pdf", str(ruta.parent))
        if not self.campo_nombre.text().strip():
            self.campo_nombre.setText(ruta.with_suffix(".pptx").name)
        try:
            info = analizar_pdf(ruta, self.campo_contrasena.text() or None)
        except ErrorDeUso as exc:
            self._info_pdf = None
            self._pintar_info_pdf(f"⚠ {exc}", "error")
            self._actualizar_prevision()
            self._actualizar_boton_galeria()
            return
        self._info_pdf = info
        resumen = (
            f"{info.paginas} páginas · {info.megabytes:.1f} MB · "
            f"~{info.caracteres_por_pagina:.0f} caracteres por página"
        )
        if info.parece_escaneado:
            self._pintar_info_pdf(resumen + " · parece escaneado, se leerá como imagen", "aviso")
        else:
            self._pintar_info_pdf(resumen, "exito")
        self.ajustes.anotar_reciente(ruta)
        self._actualizar_prevision()
        self._actualizar_boton_galeria()

    # ── Galería de figuras y previsión de coste ─────────────────────────────

    def _actualizar_boton_galeria(self, *_) -> None:
        self.boton_galeria.setEnabled(
            self._info_pdf is not None and self.casilla_figuras.isChecked()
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
        self._contar_figuras_elegidas()

    def _extras_elegidos(self) -> list[str]:
        """Los documentos extra marcados, con los nombres que entiende el motor."""
        elegidos = []
        if self.casilla_guion_clase.isChecked():
            elegidos.append("guion-clase")
        if self.casilla_resumen.isChecked():
            elegidos.append("resumen")
        return elegidos

    def convertir_carpeta(self) -> None:
        """Convierte todos los PDF de una carpeta con los parámetros de ahora."""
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

        from cola import DialogoCola

        DialogoCola(self, Path(carpeta), peticion).exec()

    def vaciar_cache(self) -> None:
        """Borra lo guardado de conversiones anteriores."""
        cuantas, megas = nucleo.tamano_cache()
        if not cuantas:
            QMessageBox.information(
                self,
                "La caché está vacía",
                "No hay nada guardado todavía. Se guarda cada lote en cuanto el modelo "
                "lo devuelve, para no volver a pagarlo si repites la conversión o si "
                "esta se corta a la mitad.",
            )
            return
        respuesta = QMessageBox.question(
            self,
            "Vaciar la caché",
            f"Hay {cuantas} conversión(es) guardadas, {megas:.1f} MB.\n\n"
            "Si la vacías, repetir cualquiera de ellas volverá a costar lo que costó. "
            "No se borra ninguna presentación.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        borradas = nucleo.vaciar_cache()
        self._al_registrar(f"Caché vaciada: {borradas} conversión(es).")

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

    def _actualizar_prevision(self, *_) -> None:
        """Calcula, sin llamar a la API, lo que previsiblemente va a costar esto."""
        if self._info_pdf is None:
            self.prevision.setText("")
            return
        try:
            peticion = self._peticion_base()
        except ErrorDeUso:
            self.prevision.setText("")  # el rango de páginas no se entiende todavía
            return
        cfg = nucleo.Config(
            modelo=peticion.modelo,
            max_tokens=peticion.max_tokens,
            paginas=peticion.paginas,
            paginas_por_lote=peticion.paginas_por_lote,
            max_diapositivas=peticion.max_diapositivas,
        )
        try:
            modo = nucleo.decidir_modo(self._info_pdf, peticion.modo)
            estimacion = nucleo.estimar_tokens(cfg, self._info_pdf, modo)
        except ErrorDeUso:
            self.prevision.setText("")
            return

        coste = estimacion.escrito(cfg.modelo)
        texto = (
            f"Previsión: {estimacion.paginas} página(s) en {estimacion.lotes} lote(s) · "
            f"Modo «{estimacion.modo}»"
        )
        if coste:
            texto += f" · {coste}"
            barato = self._modelo_mas_barato(estimacion, cfg.modelo)
            if barato:
                texto += f" ({barato})"
        duracion = self._duracion_prevista(estimacion.paginas, cfg.modelo)
        if duracion:
            texto += f" · {duracion} según tu historial"
        dolares = estimacion.coste(cfg.modelo)
        self._avisos_coste = self._calcular_avisos(
            None if dolares is None else dolares * nucleo.HORQUILLA[1]
        )
        if self._avisos_coste:
            texto += " · ⚠ " + " · ".join(self._avisos_coste)
        self.prevision.setText(texto)

    def _historial(self) -> list[Any]:
        """El historial, releído solo si el fichero ha cambiado."""
        try:
            marca = nucleo.ruta_historial().stat().st_mtime
        except OSError:
            return []
        if marca != self._cache_historial[0]:
            self._cache_historial = (marca, nucleo.leer_historial())
        return self._cache_historial[1]

    def _duracion_prevista(self, paginas: int, modelo: str) -> str:
        """
        «~2 min»: el ritmo de tus últimas conversiones por el nº de páginas.

        Usa la mediana de segundos por página (resiste a una conversión
        anormalmente lenta), con el mismo modelo si lo hay. Sin historial no
        se inventa nada.
        """
        validos = [a for a in self._historial() if a.segundos > 0 and a.paginas > 0]
        mismos = [a for a in validos if a.modelo == modelo]
        muestra = (mismos or validos)[-10:]
        if not muestra or paginas <= 0:
            return ""
        ritmos = sorted(a.segundos / a.paginas for a in muestra)
        mediana = ritmos[len(ritmos) // 2]
        return self._aproximado(mediana * paginas)

    def _calcular_avisos(self, prevision_alta: float | None) -> list[str]:
        """
        Los avisos de coste que saltan con esta previsión.

        Se compara el extremo alto de la horquilla: mejor avisar de más que
        enterarse después. Con un modelo sin tarifa no se puede decir nada.
        """
        if prevision_alta is None:
            return []
        avisos = []
        por_conversion = float(self.ajustes.obtener("aviso_coste"))
        if por_conversion > 0 and prevision_alta > por_conversion:
            avisos.append(f"pasa de tu aviso de {self._dolares(por_conversion)} por conversión")
        tope_mes = float(self.ajustes.obtener("aviso_coste_mes"))
        if tope_mes > 0:
            _, gastado, _ = nucleo.resumen_de_mes(self._historial())
            if gastado + prevision_alta > tope_mes:
                avisos.append(
                    f"con lo de este mes ({self._dolares(gastado)}) pasaría de {self._dolares(tope_mes)}"
                )
        return avisos

    @staticmethod
    def _dolares(cifra: float) -> str:
        return f"{cifra:.2f} $".replace(".", ",")

    def _confirmar_coste(self) -> bool:
        """Si la previsión pasa de un aviso, pide confirmación antes de gastar."""
        if not self._avisos_coste:
            return True
        respuesta = QMessageBox.question(
            self,
            "Coste previsto",
            "Esta conversión " + " y ".join(self._avisos_coste) + ".\n\n"
            "Es una previsión, no un presupuesto. ¿Continúo?\n"
            "(Los avisos se cambian en Preferencias → Valores.)",
        )
        return respuesta == QMessageBox.StandardButton.Yes

    @staticmethod
    def _modelo_mas_barato(estimacion: Any, modelo: str) -> str:
        """«con haiku, ~0,03 $»: el mismo trabajo con el modelo más barato."""
        costes = nucleo.comparar_modelos(estimacion, modelo)
        if not costes or costes[0][0] == modelo:
            return ""
        nombre, dolares = costes[0]
        corto = nombre.removeprefix("claude-")
        if dolares < 0.01:
            return f"con {corto}, menos de 0,01 $"
        cifra = f"{dolares:.2f} $".replace(".", ",")
        return f"con {corto}, ~{cifra}"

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

    def _clave_elegida(self) -> str:
        """Nombre de la clave de API seleccionada ("" = la preferida)."""
        return str(self.combo_clave.currentData() or "")

    def recargar_claves(self) -> None:
        """
        Rehace el desplegable de claves de API.

        Si solo hay una, la fila entera se esconde: elegir entre una cosa no
        es elegir. Se vuelve a llamar al guardar o borrar una del llavero.
        """
        elegida = self._clave_elegida() or str(self.ajustes.obtener("clave"))
        disponibles = aj.claves_disponibles(self.carpeta_app)
        estaba_cargando, self._cargando = self._cargando, True
        try:
            self.combo_clave.clear()
            for clave in disponibles:
                self.combo_clave.addItem(f"{clave.nombre} · {clave.pista}", clave.nombre)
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
        clave, _ = aj.clave_elegida(self.carpeta_app, self._clave_elegida())
        if not clave:
            QMessageBox.information(self, "Clave de API", "No hay ninguna clave configurada.")
            return
        if self._hilo_clave is not None and self._hilo_clave.isRunning():
            return
        self.boton_probar_clave.setEnabled(False)
        self.boton_probar_clave.setText("Probando…")
        self._hilo_clave = QThread(self)
        self._comprobador = ComprobadorClave(clave)
        self._comprobador.moveToThread(self._hilo_clave)
        self._hilo_clave.started.connect(self._comprobador.ejecutar)
        self._comprobador.terminado.connect(self._al_probar_clave)
        self._comprobador.terminado.connect(self._hilo_clave.quit)
        self._hilo_clave.finished.connect(self._al_acabar_prueba_clave)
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

    def _actualizar_limite_modelo(self, *_) -> None:
        """Enseña el tope de salida del modelo elegido y ajusta el campo."""
        modelo = self.combo_modelo.currentText().strip()
        # Sin preguntar a la API: la tabla local basta para informar y no
        # bloquea la ventana. El motor consulta el valor real al convertir.
        tope, frase = nucleo.describir_modelo(modelo, preguntar=False)
        self.spin_tokens.setMaximum(tope)
        self.ayuda_tokens.setText(frase)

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
        """Vuelca el perfil elegido en público, tono, idioma y encargo."""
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
        self.statusBar().showMessage(f"Perfil «{nombre}» aplicado", 4000)

    def guardar_perfil(self) -> None:
        """Guarda público, tono, idioma y encargo con el nombre que se indique."""
        actual = self.combo_perfil.currentText()
        sugerido = "" if actual == SIN_PERFIL else actual
        dialogo = QInputDialog(self)
        dialogo.setWindowTitle("Guardar perfil")
        dialogo.setLabelText("Nombre del perfil:")
        dialogo.setTextValue(sugerido)
        dialogo.setMinimumWidth(460)
        dialogo.resize(460, dialogo.sizeHint().height())
        aceptado = dialogo.exec() == QInputDialog.DialogCode.Accepted
        nombre = dialogo.textValue()
        if not aceptado or not nombre.strip():
            return
        perfil = nucleo.Perfil(
            nombre=nombre.strip(),
            descripcion=self.campo_publico.text().strip()[:80],
            idioma=self._idioma(),
            publico=self.campo_publico.text().strip(),
            tono=self.campo_tono.text().strip(),
            instrucciones=self.campo_instrucciones.toPlainText().strip(),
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
        # Empaquetada, los manuales viajan dentro del .app; sin empaquetar
        # están junto al programa. Se miran los dos sitios: así la ayuda
        # funciona igual desde VS Code que desde ~/Applications.
        for carpeta in (aj.carpeta_de_recursos(), self.carpeta_app):
            ruta = carpeta / relativo
            if ruta.is_file():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(ruta)))
                return
        QMessageBox.information(
            self,
            "Ayuda",
            f"No encuentro {relativo}.\n\nSi has construido la app tú, "
            "vuelve a construirla con ./construir_app.sh: los manuales van dentro.",
        )

    def preferencias(self) -> None:
        dialogo = DialogoPreferencias(self, self.ajustes, self.carpeta_app)
        if dialogo.exec():
            elegida = self.ajustes.carpeta("carpeta_salidas")
            self._poner_ruta(self.campo_carpeta, str(elegida) if elegida else "")
            self.recargar_plantillas()
            self.recargar_claves()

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
        # Solo si hay entre qué elegir: si no, --clave sería ruido.
        if self.combo_clave.count() > 1 and self.combo_clave.currentIndex() > 0:
            partes.append(f"--clave {self._clave_elegida()}")
        partes += [
            f"--modelo {self.combo_modelo.currentText().strip()}",
            f"--effort {voc.valor(self.combo_effort)}",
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
            (self._idioma(), "--idioma"),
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
            partes.append("--figuras-hueco" if self.casilla_hueco.isChecked() else "--figuras")
        encargo = self.campo_instrucciones.toPlainText().strip()
        if encargo:
            partes.append(f'--instrucciones "{encargo}"')
        if self.casilla_guion.isChecked():
            partes.append("--guion-salida guion.json")
        return " \\\n  ".join(partes)

    # ╔═══════════════════════════════════════════════════════════════════════╗
    # ║ Lanzar el trabajo                                                    ║
    # ╚═══════════════════════════════════════════════════════════════════════╝

    def _peticion_base(self) -> Peticion:
        """Parte común de cualquier petición: parámetros y entorno."""
        clave, _ = aj.clave_elegida(self.carpeta_app, self._clave_elegida())
        nombre = self.campo_nombre.text().strip()
        carpeta = self.campo_carpeta.text().strip()
        salida = Path(carpeta) / nombre if (carpeta and nombre) else (Path(nombre) if nombre else None)
        return Peticion(
            salida=salida,
            guardar_guion=self.casilla_guion.isChecked(),
            modelo=self.combo_modelo.currentText().strip(),
            effort=voc.valor(self.combo_effort),
            max_tokens=self.spin_tokens.value(),
            modo=str(self.combo_modo.currentData()),
            paginas=self._rango_paginas(),
            paginas_por_lote=self.spin_lote.value(),
            max_diapositivas=self.spin_diapositivas.value(),
            idioma=self._idioma(),
            publico=self.campo_publico.text().strip(),
            tono=self.campo_tono.text().strip(),
            notas=self.casilla_notas.isChecked(),
            indice=self.casilla_indice.isChecked(),
            cierre=self.casilla_cierre.isChecked(),
            figuras=self.casilla_figuras.isChecked(),
            figuras_hueco=self.casilla_hueco.isChecked() and self.casilla_figuras.isChecked(),
            parar_en_guion=self.casilla_repaso.isChecked(),
            bloques=list(self.bloques),
            extras=self._extras_elegidos(),
            preguntas=self.spin_preguntas.value(),
            preguntas_destino=str(self.combo_preguntas.currentData() or "diapositivas"),
            figuras_excluidas=set(self.figuras_excluidas),
            figuras_elegidas=dict(self.figuras_elegidas),
            instrucciones=self.campo_instrucciones.toPlainText().strip(),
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
        self._actualizar_prevision()  # el historial puede haber cambiado
        if not self._confirmar_coste():
            return
        self._guardar_valores()
        self._arrancar(peticion, "Convirtiendo" if tarea == "convertir" else "Generando el guion")

    def desde_guion(self) -> None:
        """Monta una presentación a partir de un guion ya revisado."""
        if self._ocupado():
            return
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Elige un guion", self._carpeta_de_partida(), "Guiones (*.json)"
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
        if carpeta is None:
            QMessageBox.information(
                self,
                "Plantillas",
                "Para guardar plantillas tuyas hace falta una carpeta propia: "
                "las que vienen con el programa no se tocan.\n\nElígela en "
                "Preferencias → Carpetas.",
            )
            return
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

    def _arrancar(self, peticion: Peticion, titulo: str, continuar: bool = False) -> None:
        """
        Monta el hilo, conecta las señales y pone la interfaz en marcha.

        `continuar` es el montaje que viene después de repasar el guion: sigue
        en el mismo registro y suma al tiempo de las consultas.
        """
        if continuar:
            peticion.segundos_previos = self._acumulado
            self._al_registrar("")
        else:
            self.registro.clear()
            self._acumulado = 0.0
            peticion.segundos_previos = 0.0
        self.ultima_salida = None
        self._t_inicio = time.monotonic()
        self._reloj.start()
        self.boton_abrir.setEnabled(False)
        self.boton_finder.setEnabled(False)
        self._bloquear(True)
        self.barra.setVisible(True)
        self.barra.setRange(0, 0)  # indeterminada hasta el primer paso
        self.barra.setFormat("")
        self._poner_estado(f"{titulo}…", "acento")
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
        self._marcar("Reanudado" if continuar else "Inicio")
        self.hilo.start()

    def _marcar(self, etiqueta: str, total: str = "") -> None:
        """Una línea del registro con la fecha y la hora: inicio o fin."""
        ahora = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
        extra = f" · Tiempo total: {total}" if total else ""
        if etiqueta == "Reanudado":
            extra = " · El tiempo de repasar el guion no cuenta"
        self._al_registrar(f"{etiqueta}: {ahora}{extra}")

    def cancelar(self) -> None:
        if self.trabajador is not None and self.hilo is not None and self.hilo.isRunning():
            self.trabajador.cancelar()
            self.boton_cancelar.setEnabled(False)
            self._poner_estado("Cancelando… (termina la llamada en curso)", "aviso")
            self._al_registrar("■ Cancelando… (termina la llamada en curso)")

    def _bloquear(self, trabajando: bool) -> None:
        self.boton_convertir.setEnabled(not trabajando)
        self.boton_guion.setEnabled(not trabajando)
        self.boton_cancelar.setEnabled(trabajando)

    # ── Señales del trabajador ──────────────────────────────────────────────

    def _html_de_linea(self, linea: str) -> str:
        """Colorea la línea del registro según lo que anuncie."""
        desnudo = linea.strip()
        tono, negrita = None, False
        if desnudo.startswith("→"):
            tono, negrita = "acento", True
        elif desnudo.startswith("✓"):
            tono, negrita = "exito", True
        elif desnudo.startswith("✖"):
            tono, negrita = "error", True
        elif desnudo.startswith(("⚠", "■")):
            tono, negrita = "aviso", True

        sangria = len(linea) - len(linea.lstrip(" "))
        texto = "&nbsp;" * sangria + html.escape(linea.strip())
        if tono is None:
            return f'<span style="white-space:pre">{texto}</span>'
        peso = "600" if negrita else "400"
        color = estilo.color(tono, self).name()
        return f'<span style="color:{color};font-weight:{peso};white-space:pre">{texto}</span>'

    @Slot(str)
    def _al_registrar(self, linea: str) -> None:
        if not linea.strip():
            self.registro.appendPlainText("")
        else:
            self.registro.appendHtml(self._html_de_linea(linea))
        barra = self.registro.verticalScrollBar()
        barra.setValue(barra.maximum())

    @Slot(str, int, int)
    def _al_paso(self, descripcion: str, hechos: int, total: int) -> None:
        self.barra.setRange(0, max(total, hechos))
        self.barra.setValue(hechos)
        self._avance = (hechos, total)
        # Con mayúscula inicial en la columna de Convertir y en la barra
        # inferior («Lote 1/3 …»); en el registro va tal cual.
        visible = descripcion[:1].upper() + descripcion[1:]
        self.barra.setFormat(f"%p% · {visible}")
        self._poner_estado(visible, "acento")
        self.statusBar().showMessage(visible)

    @Slot(dict)
    def _al_terminar(self, resultado: dict[str, Any]) -> None:
        self.barra.setVisible(False)
        tarea = resultado.get("tarea")
        if tarea == "para_repasar":
            self._pausar_reloj()  # el repaso no cuenta; las consultas sí
            total = ""
        else:
            total = self._parar_reloj()

        if tarea == "crear_plantilla":
            self.recargar_plantillas()
            indice = self.combo_plantilla.findText(str(resultado.get("plantilla", "")))
            if indice >= 0:
                self.combo_plantilla.setCurrentIndex(indice)
            self._poner_estado("Plantilla creada", "exito")
            self.statusBar().showMessage("Plantilla creada", 6000)
            return

        if tarea == "para_repasar":
            self._anunciar_guion(resultado)
            # El hilo está acabando de recogerse: que termine antes de abrir el
            # panel, para que el siguiente arranque no se encuentre uno vivo.
            QTimer.singleShot(0, lambda: self._repasar_guion(resultado))
            return

        if tarea == "guion":
            guion = resultado.get("guion")
            self._poner_estado(
                f"Guion listo · {resultado.get('diapositivas', 0)} diapositivas", "exito"
            )
            self.statusBar().showMessage(f"Guion con {resultado.get('diapositivas', 0)} diapositivas", 8000)
            if guion:
                self._al_registrar("")
                self._al_registrar(f"✓ Guion listo: {guion}")
                self._al_registrar("  Revísalo y usa Archivo → Construir desde un guion…")
            return

        salida = resultado.get("salida")
        if isinstance(salida, Path):
            self.ultima_salida = salida
            self.boton_abrir.setEnabled(True)
            self.boton_finder.setEnabled(True)
            self._al_registrar("")
            self._marcar("Fin", total)
            self._al_registrar(
                f"✓ {salida.name} · {resultado.get('diapositivas', 0)} diapositivas · "
                f"plantilla «{resultado.get('plantilla', '')}» · {total}"
            )
            self._al_registrar(f"  {salida.parent}")
            self._al_registrar(f"  {resultado.get('uso', '')}")
            if resultado.get("coste"):
                self._al_registrar(f"  {resultado['coste']}")
            self._al_registrar("  Revisa el resultado: lo ha redactado un modelo de lenguaje.")
            self._poner_estado(
                f"Listo · {resultado.get('diapositivas', 0)} diapositivas · tiempo total {total}",
                "exito",
            )
            self.statusBar().showMessage(f"Listo: {salida.name}", 10_000)
            if self.ajustes.obtener("abrir_al_terminar"):
                self.abrir_resultado()

    # ── Repaso del guion ────────────────────────────────────────────────────

    def _anunciar_guion(self, resultado: dict[str, Any]) -> None:
        """Deja en el registro lo que ha costado el guion, antes de abrir el panel."""
        diapositivas = resultado.get("diapositivas", 0)
        senaladas = resultado.get("senaladas", 0)
        self._al_registrar("")
        self._al_registrar(f"✓ Guion con {diapositivas} diapositivas. Lo abro para repasarlo.")
        if senaladas:
            self._al_registrar(f"  ⚠ {senaladas} con cifras o siglas que no cuadran con el PDF.")
        if resultado.get("uso"):
            self._al_registrar(f"  {resultado['uso']}")
        if resultado.get("coste"):
            self._al_registrar(f"  {resultado['coste']}")
        self._poner_estado(
            f"Guion listo · {diapositivas} diapositivas · a repasar · "
            f"consultas: {self._tiempo(self._acumulado)}",
            "acento",
        )

    def _repasar_guion(self, resultado: dict[str, Any]) -> None:
        """Abre el panel de repaso y, si se acepta, monta el guion corregido."""
        guion = resultado.get("guion_objeto")
        if guion is None:
            return
        pdf_texto = self.campo_pdf.text().strip()
        try:
            base = self._peticion_base()
            base.pdf = Path(pdf_texto).expanduser() if pdf_texto else None
        except ErrorDeUso:
            base = None
        dialogo = DialogoRepaso(
            self,
            guion,
            Path(pdf_texto).expanduser() if pdf_texto else None,
            self.casilla_figuras.isChecked() and not self.casilla_hueco.isChecked(),
            self.campo_contrasena.text() or None,
            base,
        )
        if not dialogo.exec():
            self._al_registrar("■ Repaso cancelado. No se ha montado ninguna presentación.")
            if isinstance(resultado.get("guion"), Path):
                self._al_registrar(f"  El guion sigue en {resultado['guion']}")
            self._poner_estado(f"Repaso cancelado · tiempo total {self._parar_reloj()}", "aviso")
            return

        if self._ocupado():
            return
        try:
            peticion = self._peticion_base()
        except ErrorDeUso as exc:
            QMessageBox.warning(self, "Parámetros", str(exc))
            return
        peticion.tarea = "montar"
        peticion.parar_en_guion = False
        peticion.guion_objeto = dialogo.guion_repasado()
        peticion.pdf = Path(pdf_texto).expanduser() if pdf_texto else None
        self._arrancar(peticion, "Montando la presentación", continuar=True)

    @Slot(str)
    def _al_fallar(self, mensaje: str) -> None:
        self.barra.setVisible(False)
        total = self._parar_reloj()
        self._al_registrar("")
        self._marcar("Fin", total)
        self._al_registrar(f"✖ {mensaje}")
        self._poner_estado(f"Ha fallado · tiempo total {total}", "error")
        self.statusBar().showMessage("Ha fallado", 8000)
        QMessageBox.warning(self, "No he podido terminar", mensaje)

    @Slot()
    def _al_detener(self) -> None:
        self.barra.setVisible(False)
        total = self._parar_reloj()
        self._al_registrar("")
        self._marcar("Fin", total)
        self._al_registrar("■ Cancelado. No se ha escrito ninguna presentación.")
        self._poner_estado(f"Cancelado · tiempo total {total}", "aviso")
        self.statusBar().showMessage("Cancelado", 6000)

    @Slot()
    def _al_acabar_hilo(self) -> None:
        self._bloquear(False)
        if self.hilo is not None:
            self.hilo.deleteLater()
        self.hilo = None
        self.trabajador = None

    # ╔═══════════════════════════════════════════════════════════════════════╗
    # ║ Clave, geometría, arrastrar y soltar, cierre                         ║
    # ╚═══════════════════════════════════════════════════════════════════════╝

    def _actualizar_estado_clave(self) -> None:
        clave, ficha = aj.clave_elegida(self.carpeta_app, self._clave_elegida())
        if clave and ficha is not None:
            # Solo el nombre: es lo que identifica la clave de un vistazo. De
            # dónde sale y sus cuatro últimos caracteres, en el tooltip, que es
            # donde se miran cuando algo no cuadra.
            self.etiqueta_clave.setText(f"Clave API: {ficha.etiqueta}")
            self.etiqueta_clave.setToolTip(
                f"{ficha.nombre}\nEstá en {ficha.origen} · termina en {ficha.pista}\n"
                "La cuenta que paga la conversión. Se elige en «Modelo → Clave»."
            )
            estilo.atenuar(self.etiqueta_clave)
        else:
            self.etiqueta_clave.setText("Sin clave de API · Archivo → Preferencias")
            estilo.pintar(self.etiqueta_clave, estilo.color("aviso", self))

    def _restaurar_geometria(self) -> None:
        """
        Tamaño inicial: el que quepa todo, o el que el usuario dejó la última vez.

        El mínimo se calcula a partir de lo que de verdad ocupa el formulario,
        así que la ventana nunca se abre cortando contenido.
        """
        aconsejado = self.sizeHint()
        self.setMinimumSize(min(aconsejado.width(), 1040), min(aconsejado.height(), 700))
        guardada = self.ajustes.leer_geometria()
        if guardada and self.restoreGeometry(guardada):
            pantalla = self.screen() or QApplication.primaryScreen()
            if pantalla is not None and pantalla.availableGeometry().contains(self.frameGeometry()):
                return  # cabe en la pantalla actual: se respeta
        ancho, alto = self._tamano_preferido()
        pantalla = QApplication.primaryScreen()
        disponible = pantalla.availableGeometry() if pantalla is not None else None
        if disponible is not None:  # la pantalla manda sobre lo que pida el formulario
            ancho = min(ancho, disponible.width() - 60)
            alto = min(alto, disponible.height() - 60)
        self.resize(max(ancho, self.minimumWidth()), max(alto, self.minimumHeight()))

    def _tamano_preferido(self) -> tuple[int, int]:
        """
        Tamaño con el que debería abrirse para que quepa todo.

        Se parte de lo que pide el formulario, no de un número fijo: así, al
        añadir una fila, la ventana crece sola en vez de sacar una barra de
        desplazamiento. El recorte a la pantalla se hace aparte, para poder
        comprobar la maqueta sin depender del monitor.
        """
        # El sizeHint de la ventana no ve dentro del área de desplazamiento
        # (una QScrollArea pide muy poco a propósito), así que se le pregunta
        # al formulario de dentro y se le suma el resto de la ventana: el
        # panel de registro a la derecha y las barras de arriba y abajo.
        formulario = self.area_parametros.widget().sizeHint()
        # El margen extra no es decorativo: a la anchura real algunas etiquetas
        # envuelven en dos líneas y el formulario crece un poco respecto a lo
        # que pide en frío. Sin ese aire aparecería una barra por doce píxeles.
        panel = max(390, self.division.sizes()[1])
        ancho = formulario.width() + 40 + panel
        ancho = max(1390, min(ancho, 1600))
        # Con el ancho que de verdad va a tener, las etiquetas con ajuste de
        # línea envuelven y el formulario crece (hasta 60 px según la
        # tipografía); un margen fijo no vale, así que se le pregunta.
        contenido = self.area_parametros.widget()
        ancho_formulario = ancho - 40 - panel
        contenido.resize(ancho_formulario, formulario.height())
        contenido.layout().activate()
        pide = max(formulario.height(), contenido.minimumSizeHint().height(), contenido.height())
        alto = pide + 85
        return (ancho, max(820, min(alto, 1000)))

    def dragEnterEvent(self, evento) -> None:  # noqa: N802 - nombre de Qt
        if evento.mimeData().hasUrls() and any(
            u.toLocalFile().lower().endswith((".pdf", ".json", ".pptx"))
            for u in evento.mimeData().urls()
        ):
            evento.acceptProposedAction()
            self._aplicar_estilo(arrastrando=True)

    def dragLeaveEvent(self, evento) -> None:  # noqa: N802 - nombre de Qt
        self._aplicar_estilo()
        super().dragLeaveEvent(evento)

    def dropEvent(self, evento) -> None:  # noqa: N802 - nombre de Qt
        self._aplicar_estilo()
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
        self.ajustes.guardar_geometria(self.saveGeometry())
        evento.accept()
