"""
La caja «Modelo» de la ventana: clave, modelo y sus parámetros.

Cada proveedor admite unos parámetros y cada modelo unos niveles de esfuerzo;
al cambiar de modelo se ajusta lo que se ve (ver opciones_modelo.py).
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QWidget,
)

import estilo
import opciones_modelo as om
import vocabulario as voc
from motor import catalogo
from motor import pdf_a_pptx as nucleo
from ventana_comun import ANCHO_CORTO, ANCHO_TEXTO


class ModeloMixin:
    """Construye la caja «Modelo» y la mantiene al día."""

    def _grupo_modelo(self) -> QGroupBox:
        grupo = QGroupBox("Modelo")
        formulario = self._formulario()

        # Primero de quién es el modelo; la lista de abajo solo enseña los suyos.
        self._proveedor_de_la_lista = catalogo.proveedor_de(nucleo.MODELO) or catalogo.ANTHROPIC
        self.combo_proveedor = QComboBox()
        om.llenar_proveedores(self.combo_proveedor, self._proveedor_de_la_lista)
        self.combo_proveedor.setMinimumWidth(ANCHO_CORTO)
        self.combo_proveedor.setToolTip("Anthropic (Claude), OpenAI (GPT) o Google (Gemini)")
        # `activated` solo salta cuando elige la persona: cargar un perfil no avisa de nada.
        self.combo_proveedor.activated.connect(self._al_elegir_proveedor)
        formulario.addRow("Proveedor:", self.combo_proveedor)

        # El error se queda a la vista mientras falte la clave de ese proveedor.
        self.fila_sin_clave = QWidget()
        aviso = QHBoxLayout(self.fila_sin_clave)
        aviso.setContentsMargins(0, 0, 0, 0)
        aviso.setSpacing(8)
        self.aviso_sin_clave = QLabel()
        self.aviso_sin_clave.setWordWrap(True)
        self._ajustar_alto(self.aviso_sin_clave)
        aviso.addWidget(self.aviso_sin_clave, 1)
        self.boton_anadir_clave = QPushButton("Añadir clave…")
        self.boton_anadir_clave.setAutoDefault(False)
        self.boton_anadir_clave.clicked.connect(self.preferencias)
        aviso.addWidget(self.boton_anadir_clave)
        self.fila_sin_clave.setVisible(False)
        formulario.addRow(self.fila_sin_clave)

        # Con una sola clave esta fila sobra y solo estorba: se oculta sola.
        self.combo_clave = QComboBox()
        self.combo_clave.setMinimumWidth(ANCHO_TEXTO)
        self.combo_clave.setToolTip("Qué cuenta paga esta conversión (las del proveedor del modelo elegido)")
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
            "Modelo que redacta las diapositivas, del proveedor elegido arriba. Los grandes\n"
            "escriben mejor y cuestan más; también se puede escribir el nombre de otro."
        )
        om.llenar_modelos(self.combo_modelo, self._proveedor_de_la_lista)
        self.combo_modelo.setCurrentText(nucleo.MODELO)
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
        self.casilla_verificar = QCheckBox("Contrastar con el PDF y avisar de erratas")
        self.casilla_verificar.setToolTip(
            "Busca las cifras y siglas del guion en el PDF y avisa de las que no están, y de valores\n"
            "imposibles en el propio PDF (una IP con un octeto de 2555…) sin corregirlos. No cuesta nada.")
        formulario.addRow(self.casilla_verificar)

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
            "Esfuerzo, parámetros del proveedor, máximo de tokens, páginas por lote\n"
            "y máximo de diapositivas"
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
        # Lo que eligió la persona y el modelo del que son los niveles a la vista.
        self._esfuerzo_deseado = "high"
        self._modelo_anterior = ""
        self._llenando_esfuerzos = False
        om.llenar_esfuerzos(self.combo_effort, self.combo_modelo.currentText(), self._esfuerzo_deseado)
        self.combo_effort.setMinimumWidth(ANCHO_CORTO)
        self.combo_effort.setToolTip(om.ayuda_esfuerzo(self.combo_modelo.currentText()))
        self.combo_effort.currentIndexChanged.connect(self._al_elegir_esfuerzo)
        formulario.addRow("Esfuerzo:", self.combo_effort)

        # Parámetros que solo existen en algunos proveedores: cada fila aparece
        # cuando el modelo elegido la admite.
        self.combo_detalle = QComboBox()
        voc.llenar(self.combo_detalle, voc.DETALLES_PDF)
        self.combo_detalle.setMinimumWidth(ANCHO_CORTO)
        self.combo_detalle.setToolTip(
            "Con cuánta resolución mira el modelo las páginas del PDF (OpenAI: «detail»;\n"
            "Google: «resolution»). Más detalle lee mejor la letra pequeña y gasta más."
        )
        formulario.addRow("Detalle del PDF:", self.combo_detalle)
        self.combo_verbosidad = QComboBox()
        voc.llenar(self.combo_verbosidad, voc.VERBOSIDADES)
        self.combo_verbosidad.setMinimumWidth(ANCHO_CORTO)
        self.combo_verbosidad.setToolTip("Cuánto se extiende al redactar (OpenAI: «text.verbosity»)")
        formulario.addRow("Verbosidad:", self.combo_verbosidad)
        self.combo_servicio = QComboBox()
        voc.llenar(self.combo_servicio, voc.SERVICIOS)
        self.combo_servicio.setMinimumWidth(ANCHO_CORTO)
        self.combo_servicio.setToolTip(
            "Flex (OpenAI y Google, «service_tier») cuesta la mitad, pero cada llamada tarda más\n"
            "y puede ser rechazada si el servicio va cargado: entonces se reintenta."
        )
        formulario.addRow("Servicio:", self.combo_servicio)
        self.casilla_pro = QCheckBox("Modo Pro (razona más y gasta más tokens)")
        self.casilla_pro.setToolTip(
            "OpenAI, «reasoning.mode: pro»: más fiable en documentos difíciles. Mismo precio\n"
            "por token, pero usa bastantes más y tarda más."
        )
        formulario.addRow(self.casilla_pro)

        self.spin_tokens = QSpinBox()
        self.spin_tokens.setRange(1000, 128_000)
        self.spin_tokens.setSingleStep(1000)
        self.spin_tokens.setGroupSeparatorShown(True)
        self.spin_tokens.setMinimumWidth(ANCHO_CORTO)
        self.spin_tokens.setToolTip("Tope de salida en cada llamada")
        formulario.addRow("Máx. tokens:", self.spin_tokens)
        self.ayuda_tokens = self._ayuda("")
        formulario.addRow(self.ayuda_tokens)
        self.combo_modelo.currentTextChanged.connect(self._al_cambiar_modelo)

        self.spin_lote = QSpinBox()
        self.spin_lote.setRange(1, 60)
        self.spin_lote.setMinimumWidth(ANCHO_CORTO)
        self.spin_lote.setToolTip("Páginas que se envían al modelo en cada llamada")
        formulario.addRow("Páginas por lote:", self.spin_lote)

        self.spin_diapositivas = QSpinBox()
        self.spin_diapositivas.setRange(0, 200)
        self.spin_diapositivas.setSpecialValueText("Automático")  # el 0
        self.spin_diapositivas.setMinimumWidth(ANCHO_CORTO)
        self.spin_diapositivas.setToolTip(
            "Sin contar portada, índice ni cierre.\n"
            "«Automático» (bájalo hasta el final) lo ajusta a cada PDF y no recorta."
        )
        formulario.addRow("Máx. diapositivas:", self.spin_diapositivas)

        self._form_modelo = formulario
        self._filas_avanzadas = (
            self.combo_effort, self.combo_detalle, self.combo_verbosidad, self.combo_servicio,
            self.casilla_pro, self.spin_tokens, self.ayuda_tokens,
            self.spin_lote, self.spin_diapositivas,
        )
        for combo in (self.combo_detalle, self.combo_verbosidad, self.combo_servicio):
            combo.currentIndexChanged.connect(self._actualizar_resumen_avanzado)
        self.casilla_pro.toggled.connect(self._actualizar_resumen_avanzado)
        for spin in (self.spin_tokens, self.spin_lote, self.spin_diapositivas):
            spin.valueChanged.connect(self._actualizar_resumen_avanzado)
        self.combo_effort.currentIndexChanged.connect(self._actualizar_resumen_avanzado)
        self._mostrar_avanzado(False)

        estilo.acortar(
            self.combo_effort, self.spin_tokens, self.spin_lote, self.spin_diapositivas
        )
        grupo.setLayout(formulario)
        return grupo

    def _al_elegir_esfuerzo(self, *_) -> None:
        if not self._llenando_esfuerzos:
            self._esfuerzo_deseado = voc.valor(self.combo_effort)

    def _al_cambiar_modelo(self, *_) -> None:
        """Ajusta esfuerzos, parámetros, tope de salida y claves al modelo elegido."""
        modelo = self.combo_modelo.currentText().strip()
        proveedor = catalogo.proveedor_de(modelo)
        if proveedor is None:  # a medio escribir: se espera al nombre completo
            self._actualizar_limite_modelo()
            return
        if proveedor != self._proveedor_de_la_lista:  # modelo escrito o cargado de otro
            self._mostrar_proveedor(proveedor, modelo)
        anterior, self._modelo_anterior = self._modelo_anterior, modelo
        self._llenando_esfuerzos = True
        try:
            om.llenar_esfuerzos(self.combo_effort, modelo, self._esfuerzo_deseado)
        finally:
            self._llenando_esfuerzos = False
        self.combo_effort.setToolTip(om.ayuda_esfuerzo(modelo))
        detalle = voc.valor(self.combo_detalle)
        voc.llenar(self.combo_detalle, om.detalles_de(modelo))
        voc.elegir(self.combo_detalle, detalle)
        tokens = om.tokens_al_cambiar(self.spin_tokens.value(), anterior, modelo)
        self._actualizar_limite_modelo()
        self.spin_tokens.setValue(tokens)
        self._mostrar_avanzado(self.boton_avanzado.isChecked())
        if proveedor != self._proveedor_de_las_claves:
            self.recargar_claves()

    def _mostrar_proveedor(self, proveedor: str, modelo: str) -> None:
        """Pone ese proveedor y su lista de modelos, sin cambiar el modelo elegido."""
        self._proveedor_de_la_lista = proveedor
        voc.elegir(self.combo_proveedor, proveedor)
        with QSignalBlocker(self.combo_modelo):
            om.llenar_modelos(self.combo_modelo, proveedor)
            self.combo_modelo.setCurrentText(modelo)

    def _al_elegir_proveedor(self, *_) -> None:
        """Pasa a un modelo de ese proveedor y avisa si no hay clave para usarlo."""
        proveedor = voc.valor(self.combo_proveedor)
        actual = self.combo_modelo.currentText().strip()
        anterior = catalogo.proveedor_de(actual)
        if proveedor != anterior:
            if anterior:
                self.ajustes.fijar(f"modelo_{anterior}", actual)
            modelo = str(self.ajustes.obtener(f"modelo_{proveedor}"))
            if catalogo.proveedor_de(modelo) != proveedor:
                modelo = catalogo.MODELO_PROPUESTO[proveedor]
            self.combo_modelo.setCurrentText(modelo)  # ajusta la lista y todo lo demás
        if not self.fila_sin_clave.isHidden():
            self._error_proveedor_sin_clave(proveedor)

    def _error_proveedor_sin_clave(self, proveedor: str) -> None:
        nombre = catalogo.nombre_proveedor(proveedor)
        caja = QMessageBox(self)
        caja.setIcon(QMessageBox.Icon.Critical)
        caja.setWindowTitle("Falta la clave de API")
        caja.setText(f"No has introducido ninguna clave de API de {nombre}.")
        caja.setInformativeText(
            f"Sin ella no se puede convertir con los modelos de {nombre}. "
            "Añádela en Preferencias → Clave de API o elige otro proveedor."
        )
        anadir = caja.addButton("Añadir clave…", QMessageBox.ButtonRole.AcceptRole)
        caja.addButton("Cerrar", QMessageBox.ButtonRole.RejectRole)
        caja.exec()
        if caja.clickedButton() is anadir:
            self.preferencias()

    def _parametros_del_proveedor(self) -> dict[str, Any]:
        """Los parámetros propios del proveedor; los que no aplican, en su valor neutro."""
        admite = om.parametros_que_admite(self.combo_modelo.currentText().strip())
        return {
            "detalle_pdf": voc.valor(self.combo_detalle) if admite["detalle_pdf"] else "auto",
            "verbosidad": voc.valor(self.combo_verbosidad) if admite["verbosidad"] else "auto",
            "servicio": voc.valor(self.combo_servicio) if admite["servicio"] else "estandar",
            "modo_pro": self.casilla_pro.isChecked() and admite["modo_pro"],
        }

    def _actualizar_limite_modelo(self, *_) -> None:
        """Enseña el tope de salida del modelo elegido y ajusta el campo."""
        modelo = self.combo_modelo.currentText().strip()
        # Sin preguntar a la API: la tabla local basta para informar y no
        # bloquea la ventana. El motor consulta el valor real al convertir.
        tope, frase = nucleo.describir_modelo(modelo, preguntar=False)
        self.spin_tokens.setMaximum(tope)
        self.ayuda_tokens.setText(frase)
