"""
Construcción de la interfaz: el formulario de parámetros y el panel de trabajo.

Se mezcla en `Ventana` (ventana.py); todos los métodos usan `self` de la ventana.
"""

from __future__ import annotations


from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import (
    QKeySequence,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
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
import estilo
import vocabulario as voc
from motor import MODELOS
from campo_texto import CampoTexto
from vista_plantilla import VistaPlantilla


from ventana_comun import ANCHO_CORTO, ANCHO_RUTA, ANCHO_TEXTO, _fuente_monoespaciada


class EtiquetaAjustada(QLabel):
    """
    Etiqueta con ajuste de línea que siempre reserva el alto de su texto.

    Dentro de un grupo con política vertical `Maximum` y un `QFormLayout`, el
    alto por ancho no siempre se recalcula al cambiar el texto, y la etiqueta
    acaba pisada por la miniatura de encima. Aquí el alto mínimo se fija a mano
    cada vez que cambia el ancho o el texto.
    """

    def __init__(self, texto: str = "") -> None:
        super().__init__(texto)
        self.setWordWrap(True)

    def _reservar(self) -> None:
        ancho = self.width()
        if ancho > 0:
            self.setMinimumHeight(self.heightForWidth(ancho))

    def setText(self, texto: str) -> None:  # noqa: N802 - nombre de Qt
        super().setText(texto)
        self._reservar()

    def resizeEvent(self, evento) -> None:  # noqa: N802 - nombre de Qt
        super().resizeEvent(evento)
        self._reservar()


class FormularioMixin:
    """Construcción de la interfaz: el formulario de parámetros y el panel de trabajo."""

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

        self._crear_zona_de_cola()
        # Estado permanente a la derecha de la barra inferior: de dónde sale la
        # clave de la API. Es lo primero que se pregunta uno cuando algo falla.
        self.etiqueta_clave = QLabel()
        estilo.atenuar(self.etiqueta_clave)
        self.statusBar().addPermanentWidget(self.etiqueta_clave)
        self._accesibilidad()
        self.aplicar_letras()

    def _crear_zona_de_cola(self) -> None:
        """
        Actividad y progreso de convertir una carpeta, en la esquina izquierda de la barra de estado.

        El contenedor se queda siempre puesto y lo que se oculta o se enseña son sus
        hijos: `QStatusBar` vuelve a hacer `show()` de sus widgets normales cada vez
        que caduca un mensaje temporal, y un contenedor oculto reaparecería solo.
        La barra es siempre determinada (nunca rango 0-0): ver el comentario de
        `_arrancar` sobre la animación de la barra ocupada.
        """
        self.barra_cola = QProgressBar()
        self.barra_cola.setFixedWidth(180)
        self.barra_cola.setMaximumHeight(14)
        self.barra_cola.setTextVisible(True)
        self.barra_cola.setFormat("%v de %m")
        self.barra_cola.setAccessibleName("Progreso de la conversión de la carpeta")
        self.barra_cola.setVisible(False)
        self.actividad_cola = QLabel()
        self.actividad_cola.setAccessibleName("Actividad de la conversión de la carpeta")
        # Ignorada en horizontal: un nombre de PDF largo no debe ensanchar la ventana.
        self.actividad_cola.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.actividad_cola.setVisible(False)
        zona = QWidget()
        fila = QHBoxLayout(zona)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(8)
        fila.addWidget(self.barra_cola)
        fila.addWidget(self.actividad_cola, 1)
        self.statusBar().addWidget(zona, 1)

    def aplicar_letras(self) -> None:
        """
        Aplica el tamaño de letra de Preferencias → Apariencia.

        El del registro vale también para la lista de avisos. El del formulario,
        0, deja la letra del sistema; cualquier otro número la cambia en todo el
        panel de parámetros (los campos heredan de él).
        """
        monoespaciada = _fuente_monoespaciada(int(self.ajustes.obtener("letra_registro")))
        self.registro.setFont(monoespaciada)
        self.lista_avisos.setFont(monoespaciada)
        puntos = int(self.ajustes.obtener("letra_formulario"))
        fuente = QApplication.font()
        if puntos > 0:
            fuente.setPointSize(puntos)
        self.area_parametros.widget().setFont(fuente)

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
        # filas. El reparto busca que las dos midan parecido (unos 830 px cada
        # una): «Contenido» creció con los cuadros de texto y es el grupo más alto.
        contenido_g, estructura_g = self._grupos_contenido()
        diseno_g, modelo_g = self._grupo_diseno(), self._grupo_modelo()
        # Lo que solo cuenta cuando redacta el modelo: se apaga al copiar un PowerPoint.
        self.grupos_de_redaccion = (diseno_g, estructura_g, modelo_g, contenido_g)
        self._grupos_columna = [
            [self._grupo_entrada(), diseno_g, estructura_g],
            [modelo_g, contenido_g, self._grupo_salida()],
        ]
        self._columnas_layout = []
        for grupos in self._grupos_columna:
            columna = QVBoxLayout()
            columna.setSpacing(14)
            for grupo in grupos:
                grupo.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
                columna.addWidget(grupo)
            columna.addStretch(1)
            columnas.addLayout(columna, 1)
            self._columnas_layout.append(columna)
        self._una_columna = False

        area = QScrollArea()
        self.area_parametros = area
        area.setWidget(contenido)
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.Shape.NoFrame)
        area.setMinimumWidth(480)
        # Con poco ancho los dos grupos de columnas no caben: se apilan en una
        # sola columna para no obligar a desplazar en horizontal.
        area.viewport().installEventFilter(self)
        return area

    # Ancho del área a partir del cual caben las dos columnas sin barra horizontal.
    ANCHO_DOS_COLUMNAS = 970

    def _repartir_columnas(self, una_columna: bool) -> None:
        """Pasa los grupos de dos columnas a una sola (o al revés) sin recrearlos."""
        if una_columna == self._una_columna:
            return
        self._una_columna = una_columna
        primera, segunda = self._columnas_layout
        origen = self._grupos_columna
        for columna in (primera, segunda):
            while columna.count():
                columna.takeAt(0)
        if una_columna:
            for grupo in origen[0] + origen[1]:
                primera.addWidget(grupo)
            primera.addStretch(1)
            segunda.addStretch(1)
            self.area_parametros.widget().layout().setStretch(1, 0)
        else:
            for columna, grupos in ((primera, origen[0]), (segunda, origen[1])):
                for grupo in grupos:
                    columna.addWidget(grupo)
                columna.addStretch(1)
            self.area_parametros.widget().layout().setStretch(1, 1)

    def eventFilter(self, objeto, evento):  # noqa: N802 (nombre de Qt)
        area = getattr(self, "area_parametros", None)
        if area is not None and objeto is area.viewport() and evento.type() == QEvent.Type.Resize:
            self._repartir_columnas(evento.size().width() < self.ANCHO_DOS_COLUMNAS)
        return super().eventFilter(objeto, evento)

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

        self.casilla_desde_pptx = QCheckBox("El PDF viene de un PowerPoint")
        self.casilla_desde_pptx.setToolTip(
            "Cada página pasa a ser una diapositiva con su mismo contenido y colocación:\n"
            "texto editable, tablas, código e imágenes. No usa la API (no cuesta nada) ni\n"
            "la plantilla, y no resume ni reescribe."
        )
        self.casilla_desde_pptx.toggled.connect(self._al_cambiar_desde_pptx)
        formulario.addRow(self.casilla_desde_pptx)

        self.casilla_ecuaciones = QCheckBox("Ecuaciones editables (usa el modelo)")
        self.casilla_ecuaciones.setToolTip(
            "Las fórmulas pasan a ser ecuaciones de PowerPoint que se pueden editar, en vez\n"
            "de imágenes. El modelo lee cada una y la escribe en LaTeX; si alguna no se lee\n"
            "con seguridad, se queda como imagen. Usa la API (coste pequeño, por fórmula) y\n"
            "necesita latex2mathml y mathml2omml. Solo con «El PDF viene de un PowerPoint»."
        )
        self.casilla_ecuaciones.setEnabled(False)
        formulario.addRow(self.casilla_ecuaciones)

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
        abrir.setToolTip(f"Abrir esta carpeta en {aj.EXPLORADOR}")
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
        formulario.addRow(self._ayuda("Nunca se sobrescribe: si el nombre ya existe, se añade «-1»."))

        grupo.setLayout(formulario)
        return grupo

    def _grupo_diseno(self) -> QGroupBox:
        grupo = QGroupBox("Diseño")
        formulario = self._formulario()

        self.combo_plantilla = QComboBox()
        self.combo_plantilla.setMinimumWidth(ANCHO_TEXTO)
        self.combo_plantilla.setToolTip(
            "Colores, tipografía y maqueta de la presentación. Con «Desde un PowerPoint»\n"
            "se usa la plantilla del propio .pptx."
        )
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
        self.descripcion_plantilla = EtiquetaAjustada()
        estilo.atenuar(self.descripcion_plantilla)
        formulario.addRow(self.descripcion_plantilla)
        self.combo_plantilla.currentTextChanged.connect(self._refrescar_vista_plantilla)

        grupo.setLayout(formulario)
        return grupo

    def _tarjeta_de_resultado(self) -> QFrame:
        """Resumen de lo que ha salido y, si los hay, los avisos agrupados."""
        self._avisos_conversion: list[dict] = []
        self.tarjeta = QFrame()
        self.tarjeta.setFrameShape(QFrame.Shape.StyledPanel)
        self.tarjeta.setAccessibleName("Resultado de la conversión")
        self.tarjeta.setVisible(False)
        caja = QVBoxLayout(self.tarjeta)
        caja.setContentsMargins(10, 8, 10, 8)
        caja.setSpacing(6)

        self.tarjeta_resumen = QLabel()
        self.tarjeta_resumen.setTextFormat(Qt.TextFormat.RichText)
        self.tarjeta_resumen.setWordWrap(True)
        self._ajustar_alto(self.tarjeta_resumen)
        caja.addWidget(self.tarjeta_resumen)

        self.boton_avisos = QPushButton()
        self.boton_avisos.setCheckable(True)
        self.boton_avisos.setAutoDefault(False)
        self.boton_avisos.setToolTip("Muestra u oculta los avisos de la conversión")
        self.boton_avisos.toggled.connect(self._mostrar_avisos)
        self.boton_copiar_avisos = QPushButton("Copiar avisos")
        self.boton_copiar_avisos.setAutoDefault(False)
        self.boton_copiar_avisos.clicked.connect(self.copiar_avisos)
        fila = QHBoxLayout()
        fila.setSpacing(8)
        fila.addWidget(self.boton_avisos)
        fila.addWidget(self.boton_copiar_avisos)
        fila.addStretch(1)
        self.fila_avisos = QWidget()
        self.fila_avisos.setLayout(fila)
        fila.setContentsMargins(0, 0, 0, 0)
        caja.addWidget(self.fila_avisos)

        self.lista_avisos = QPlainTextEdit()
        self.lista_avisos.setReadOnly(True)
        self.lista_avisos.setAccessibleName("Avisos de la conversión")
        self.lista_avisos.setFont(_fuente_monoespaciada(int(self.ajustes.obtener("letra_registro"))))
        self.lista_avisos.setMaximumHeight(170)
        self.lista_avisos.setVisible(False)
        caja.addWidget(self.lista_avisos)
        return self.tarjeta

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
        self.combo_modelo.setToolTip(
            "Modelo de Anthropic que redacta las diapositivas. Los grandes escriben mejor\n"
            "y cuestan más; también se puede escribir el nombre de otro."
        )
        for nombre, descripcion in MODELOS.items():
            self.combo_modelo.addItem(nombre)
            self.combo_modelo.setItemData(
                self.combo_modelo.count() - 1, descripcion, Qt.ItemDataRole.ToolTipRole
            )
        formulario.addRow("Modelo:", self.combo_modelo)

        self.combo_modo = QComboBox()
        self.combo_modo.setMinimumWidth(ANCHO_TEXTO)
        voc.llenar(self.combo_modo, voc.MODOS)
        self.combo_modo.setToolTip(
            "Qué recibe el modelo: el documento entero (ve las figuras) o solo el texto,\n"
            "que es más barato. En «Auto» lo decide el programa."
        )
        formulario.addRow("Lectura:", self.combo_modo)

        self.casilla_planificar = QCheckBox("Planificar antes de redactar")
        self.casilla_planificar.setToolTip(
            "Una primera llamada lee el documento entero y decide qué diapositivas hay\n"
            "y qué no puede faltar; después se redacta siguiendo ese plan.\n"
            "Cuesta más: el documento se lee una vez más."
        )
        formulario.addRow(self.casilla_planificar)

        self.casilla_repaso = QCheckBox("Repasar el guion antes de montar")
        self.casilla_repaso.setToolTip(
            "Antes de montar el .pptx se abre el guion diapositiva a diapositiva: editar\n"
            "el texto, reordenar, borrar, cambiar el tipo o quitar una figura. Lo que\n"
            "sale de ahí se monta sin volver a llamar a la API, así que no cuesta nada."
        )
        formulario.addRow(self.casilla_repaso)

        # Lo que casi nunca se toca va plegado: el formulario cabe sin hueco y
        # lo importante (clave, modelo, lectura) se ve de un vistazo.
        self.boton_avanzado = QPushButton()
        self.boton_avanzado.setCheckable(True)
        self.boton_avanzado.setFlat(True)
        self.boton_avanzado.setAutoDefault(False)
        self.boton_avanzado.setCursor(Qt.CursorShape.PointingHandCursor)
        # Se ve como un título que se despliega, no como un botón a todo lo ancho.
        self.boton_avanzado.setStyleSheet(
            "QPushButton { border: none; background: transparent; padding: 2px 4px; }"
        )
        self.boton_avanzado.setAccessibleName("Opciones avanzadas del modelo")
        self.boton_avanzado.setToolTip(
            "Esfuerzo, máximo de tokens, páginas por lote y máximo de diapositivas"
        )
        self.boton_avanzado.toggled.connect(self._mostrar_avanzado)
        self.resumen_avanzado = QLabel()
        estilo.atenuar(self.resumen_avanzado)
        fila_avanzado = QHBoxLayout()
        fila_avanzado.setContentsMargins(0, 0, 0, 0)
        fila_avanzado.addWidget(self.boton_avanzado)
        fila_avanzado.addWidget(self.resumen_avanzado)
        fila_avanzado.addStretch(1)
        formulario.addRow(fila_avanzado)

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

        self._form_modelo = formulario
        self._filas_avanzadas = (
            self.combo_effort, self.spin_tokens, self.ayuda_tokens,
            self.spin_lote, self.spin_diapositivas,
        )
        for spin in (self.spin_tokens, self.spin_lote, self.spin_diapositivas):
            spin.valueChanged.connect(self._actualizar_resumen_avanzado)
        self.combo_effort.currentIndexChanged.connect(self._actualizar_resumen_avanzado)
        self._mostrar_avanzado(False)

        estilo.acortar(
            self.combo_effort, self.spin_tokens, self.spin_lote, self.spin_diapositivas
        )
        grupo.setLayout(formulario)
        return grupo

    def _grupos_contenido(self) -> tuple[QGroupBox, QGroupBox]:
        """«Contenido» (qué y cómo se dice) y «Estructura y extras» (cómo se organiza y qué más sale)."""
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

        # Lo que se escribe en frases va en cuadros de varias líneas, con el
        # texto ajustado al ancho y su propia barra cuando no cabe, y con la
        # etiqueta encima: así cada cuadro usa todo el ancho del grupo.
        textos = estilo.formulario()
        textos.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        textos.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)

        self.campo_publico = CampoTexto(lineas=3, una_linea_logica=True)
        self.campo_publico.setPlaceholderText("Para quién es: «alumnado de primero, sin base previa»")
        self.campo_publico.setToolTip("Cambia el nivel de detalle y el vocabulario")
        textos.addRow("Público:", self.campo_publico)

        self.campo_tono = CampoTexto(lineas=2, una_linea_logica=True)
        self.campo_tono.setPlaceholderText("Cómo se dice: «docente, claro y concreto»")
        self.campo_tono.setToolTip("El registro de los textos: formal, cercano, divulgativo…")
        textos.addRow("Tono:", self.campo_tono)

        self.campo_instrucciones = CampoTexto(lineas=6)
        self.campo_instrucciones.setPlaceholderText(
            "Lo que quieras añadir para esta presentación, por ejemplo:\n"
            "· Define cada término la primera vez que aparezca.\n"
            "· Termina cada bloque con un ejemplo numérico."
        )
        self.campo_instrucciones.setToolTip(
            "Se añade al final del prompt, donde más pesa, y manda sobre el resto\n"
            "si algo se contradice. Déjalo vacío si no hace falta."
        )
        textos.addRow("Instrucciones adicionales:", self.campo_instrucciones)
        formulario.addRow(textos)

        # Perfiles: público, tono e instrucciones guardados juntos para reutilizarlos.
        self.combo_perfil = QComboBox()
        self.combo_perfil.setMinimumWidth(ANCHO_CORTO)
        self.combo_perfil.setToolTip(
            "Público, tono, instrucciones adicionales y opciones de la presentación guardados juntos,\npara no reescribirlos en cada clase"
        )
        self.combo_perfil.currentIndexChanged.connect(self._al_elegir_perfil)
        boton_guardar_perfil = QPushButton("Guardar…")
        boton_guardar_perfil.setToolTip("Guarda como perfil el público, el tono, las instrucciones y las opciones actuales\n(plantilla, figuras, repaso y extras)")
        boton_guardar_perfil.clicked.connect(self.guardar_perfil)
        boton_borrar_perfil = QPushButton("Borrar")
        boton_borrar_perfil.clicked.connect(self.borrar_perfil)
        formulario.addRow(
            "Perfil:", self._con_boton(self.combo_perfil, boton_guardar_perfil, boton_borrar_perfil)
        )

        grupo.setLayout(formulario)
        grupo_estructura = QGroupBox("Estructura y extras")
        formulario = self._formulario()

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
        self.casilla_indice = QCheckBox("Índice")
        self.casilla_indice.setToolTip("Diapositiva de índice, tras la portada")
        self.casilla_cierre = QCheckBox("Cierre")
        self.casilla_cierre.setToolTip("Diapositiva de cierre, con las ideas para recordar")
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
        self.casilla_svg = QCheckBox("Esquemas vectoriales también como SVG")
        self.casilla_svg.setToolTip(
            "Los esquemas dibujados con trazos (GRAFCET, diagramas de bloques,\n"
            "gráficas…) se meten además como SVG: en PowerPoint se pueden ampliar sin\n"
            "perder nitidez y, con «Convertir en forma», editar. La imagen sigue ahí\n"
            "como alternativa para Keynote, Google Slides y versiones antiguas.\n\n"
            "Necesita PyMuPDF. Con «hueco» no se usa."
        )
        self.casilla_svg.setEnabled(False)
        self.casilla_figuras.toggled.connect(self._actualizar_casilla_svg)
        self.casilla_hueco.toggled.connect(self._actualizar_casilla_svg)

        fila_incluir = QHBoxLayout()
        fila_incluir.setContentsMargins(0, 0, 0, 0)
        for casilla in (self.casilla_notas, self.casilla_indice, self.casilla_cierre):
            fila_incluir.addWidget(casilla)
        fila_incluir.addStretch(1)
        caja_incluir = QWidget()
        caja_incluir.setLayout(fila_incluir)
        formulario.addRow("Incluir:", caja_incluir)
        self.boton_galeria = QPushButton("Ver las figuras…")
        self.boton_galeria.setAutoDefault(False)
        self.boton_galeria.setToolTip(
            "Enseña todas las figuras que se detectan en el PDF, con su página y su\n"
            "puntuación, para descartar las que no sirvan y elegir la buena cuando\n"
            "una página tiene varias. No gasta tokens. Al aceptar se marca «Llevar las\n"
            "figuras del PDF a las diapositivas»."
        )
        self.boton_galeria.setEnabled(False)
        self.boton_galeria.clicked.connect(self.ver_figuras)

        fila_figuras = QHBoxLayout()
        fila_figuras.addWidget(self.casilla_figuras)
        fila_figuras.addStretch(1)
        fila_figuras.addWidget(self.boton_galeria)
        formulario.addRow(fila_figuras)
        sangria = QVBoxLayout()
        sangria.setSpacing(4)
        sangria.addWidget(self.casilla_hueco)
        sangria.addWidget(self.casilla_svg)
        sangria_fila = QHBoxLayout()
        sangria_fila.addSpacing(22)
        sangria_fila.addLayout(sangria)
        formulario.addRow(sangria_fila)

        grupo_estructura.setLayout(formulario)
        return grupo, grupo_estructura

    def _panel_trabajo(self) -> QWidget:
        """Columna derecha: estado, botones, progreso y registro."""
        panel = QWidget()
        caja = QVBoxLayout(panel)
        caja.setContentsMargins(6, 14, 14, 14)
        caja.setSpacing(10)

        self.boton_convertir = QPushButton("Convertir")
        self.boton_convertir.setDefault(True)
        self.boton_convertir.setMinimumHeight(36)
        self.boton_convertir.setObjectName("botonConvertir")
        self.boton_convertir.clicked.connect(self.convertir)
        self.boton_guion = QPushButton("Solo el guion")
        self.boton_guion.setMinimumHeight(30)
        self.boton_guion.setFlat(False)
        self.boton_guion.setToolTip(
            "Genera el guion en JSON para revisarlo; luego se monta sin gastar tokens"
        )
        self.boton_guion.clicked.connect(self.solo_guion)
        self.boton_regenerar = QPushButton("Regenerar")
        self.boton_regenerar.setMinimumHeight(30)
        self.boton_regenerar.setToolTip(
            "Repite todo el proceso con el mismo PDF y las opciones actuales, sin reutilizar\n"
            "la caché ni ningún guion anterior. Vuelve a llamar a la API y cuesta lo mismo\n"
            "que una conversión nueva. Con «El PDF viene de un PowerPoint» repite la copia\n"
            "sin reutilizar lo que el modelo leyó de las ecuaciones."
        )
        self.boton_regenerar.clicked.connect(self.regenerar)
        self.boton_borrar_cache = QPushButton("Borrar caché")
        self.boton_borrar_cache.setMinimumHeight(30)
        self.boton_borrar_cache.setToolTip(
            "Borra lo guardado de conversiones anteriores y las ecuaciones que el modelo ya leyó.\n"
            "No toca ninguna presentación ni ningún guion; repetir una conversión volverá a costar."
        )
        self.boton_borrar_cache.clicked.connect(self.vaciar_cache)
        self.boton_cancelar = QPushButton("Cancelar")
        self.boton_cancelar.setMinimumHeight(30)
        self.boton_cancelar.setEnabled(False)
        self.boton_cancelar.clicked.connect(self.cancelar)
        fila = QHBoxLayout()
        fila.setSpacing(8)
        fila.addWidget(self.boton_convertir, 2)
        fila.addWidget(self.boton_guion, 1)
        fila.addWidget(self.boton_regenerar, 1)
        fila.addWidget(self.boton_cancelar, 1)
        caja.addLayout(fila)
        caja.addWidget(self.boton_borrar_cache)

        self.prevision = QLabel()
        self.prevision.setWordWrap(True)
        self.prevision.setToolTip(
            "Cálculo local, sin llamar a la API: páginas, lotes y cupo de diapositivas.\n"
            "Es una previsión, no un presupuesto. El coste real sale al terminar."
        )
        self._ajustar_alto(self.prevision)
        estilo.atenuar(self.prevision)
        caja.addWidget(self.prevision)
        self.boton_ajustar_maximo = QPushButton()
        self.boton_ajustar_maximo.setVisible(False)
        self.boton_ajustar_maximo.setToolTip(
            "Con el máximo actual se quedarían diapositivas sin hacer: lo sube a lo previsto"
        )
        self.boton_ajustar_maximo.clicked.connect(self.ajustar_maximo)
        caja.addWidget(self.boton_ajustar_maximo, 0, Qt.AlignmentFlag.AlignLeft)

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

        caja.addWidget(self._tarjeta_de_resultado())

        self.registro = QPlainTextEdit()
        self.registro.setReadOnly(True)
        self.registro.setPlaceholderText(
            "Aquí se ve lo que va haciendo la conversión.\n\n"
            "Arrastra un PDF a la ventana para empezar."
        )
        self.registro.setFont(_fuente_monoespaciada(int(self.ajustes.obtener("letra_registro"))))
        self.registro.setMinimumWidth(320)
        self.registro.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        caja.addWidget(self.registro, 1)

        self.boton_abrir = QPushButton("Abrir presentación")
        self.boton_abrir.setEnabled(False)
        self.boton_abrir.clicked.connect(self.abrir_resultado)
        self.boton_finder = QPushButton("Mostrar en el Finder" if aj.ES_MAC else "Abrir su carpeta")
        self.boton_finder.setEnabled(False)
        self.boton_finder.clicked.connect(self.mostrar_en_finder)
        self.boton_diapositivas = QPushButton("Ver diapositivas…")
        self.boton_diapositivas.setEnabled(False)
        self.boton_diapositivas.setToolTip("Miniaturas de las diapositivas generadas, sin salir de la app")
        self.boton_diapositivas.clicked.connect(self.ver_diapositivas)
        fila = QHBoxLayout()
        fila.setSpacing(8)
        fila.addWidget(self.boton_abrir)
        fila.addWidget(self.boton_finder)
        fila.addWidget(self.boton_diapositivas)
        fila.addStretch(1)
        self.boton_borrar_registro = QPushButton("Borrar texto")
        self.boton_borrar_registro.setToolTip("Vacía el registro de la conversión")
        self.boton_borrar_registro.clicked.connect(self.registro.clear)
        fila.addWidget(self.boton_borrar_registro)
        caja.addLayout(fila)
        return panel
