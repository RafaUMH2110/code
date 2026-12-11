"""
Diálogos de la app: preferencias, «acerca de», creación de plantillas,
historial de conversiones y bloques temáticos.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QHeaderView,
    QDoubleSpinBox,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

import ajustes as aj
import estilo
import opciones_modelo as om
import vocabulario as voc
from motor import catalogo
from motor import pdf_a_pptx as nucleo



class CampoCarpeta(QWidget):
    """Campo de texto con un botón para elegir carpeta y otro para abrirla."""

    def __init__(self, valor: str = "") -> None:
        super().__init__()
        caja = QHBoxLayout(self)
        caja.setContentsMargins(0, 0, 0, 0)
        self.campo = QLineEdit(valor)
        self.campo.setMinimumWidth(240)
        boton = QPushButton("Elegir…")
        boton.clicked.connect(self._elegir)
        abrir = QPushButton("Abrir")
        abrir.setToolTip(f"Abrir la carpeta en {aj.EXPLORADOR}")
        abrir.clicked.connect(self._abrir)
        caja.addWidget(self.campo, 1)
        caja.addWidget(boton)
        caja.addWidget(abrir)

    def _elegir(self) -> None:
        elegida = QFileDialog.getExistingDirectory(self, "Elige una carpeta", self.campo.text())
        if elegida:
            self.campo.setText(elegida)

    def _abrir(self) -> None:
        carpeta = Path(self.campo.text()).expanduser()
        if not carpeta.is_dir():
            QMessageBox.information(self, "Carpeta", f"Todavía no existe:\n{carpeta}")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(carpeta)))

    def texto(self) -> str:
        return self.campo.text().strip()


class DialogoPreferencias(QDialog):
    """Preferencias de la app, en cinco pestañas."""

    def __init__(self, padre, ajustes: aj.Ajustes, carpeta_app: Path) -> None:
        super().__init__(padre)
        self.ajustes = ajustes
        self.carpeta_app = carpeta_app
        self.setWindowTitle("Preferencias")
        self.setMinimumWidth(700)

        pestanas = QTabWidget()
        pestanas.addTab(self._pestana_clave(), "Clave de API")
        pestanas.addTab(self._pestana_carpetas(), "Carpetas")
        pestanas.addTab(self._pestana_autoria(), "Autoría")
        pestanas.addTab(self._pestana_valores(), "Valores por defecto")
        pestanas.addTab(self._pestana_apariencia(), "Apariencia")

        botones = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.RestoreDefaults
        )
        botones.accepted.connect(self.guardar)
        botones.rejected.connect(self.reject)
        botones.button(QDialogButtonBox.StandardButton.RestoreDefaults).clicked.connect(
            self._restablecer
        )

        caja = QVBoxLayout(self)
        caja.addWidget(pestanas)
        caja.addWidget(botones)
        # La pestaña de claves tiene mucho texto con ajuste de línea, cuyo alto Qt
        # no calcula bien: sin esto, el formulario sale aplastado.
        self.resize(720, 680)
        estilo.sin_recortes(self)

    # ── Pestañas ────────────────────────────────────────────────────────────

    def _pestana_clave(self) -> QWidget:
        pagina = QWidget()
        caja = QVBoxLayout(pagina)

        # ── Lo que hay ahora mismo ──────────────────────────────────────────
        self.estado_clave = QLabel()
        self.estado_clave.setWordWrap(True)
        self.lista_claves = QLabel()
        self.lista_claves.setWordWrap(True)
        self.lista_claves.setTextFormat(Qt.TextFormat.RichText)

        disponibles = QGroupBox("Claves disponibles")
        caja_disponibles = QVBoxLayout(disponibles)
        caja_disponibles.addWidget(self.estado_clave)
        caja_disponibles.addWidget(self.lista_claves)

        # ── Añadir una al llavero, con nombre ───────────────────────────────
        self.campo_nombre_clave = QLineEdit()
        self.campo_nombre_clave.setPlaceholderText("UMH, personal, pruebas…")
        self.campo_nombre_clave.setMinimumWidth(240)
        self.campo_nombre_clave.setToolTip(
            "Con qué nombre quieres verla en el desplegable.\n"
            "Déjalo vacío para guardarla como la clave principal."
        )
        self.campo_clave = QLineEdit()
        self.campo_clave.setEchoMode(QLineEdit.EchoMode.Password)
        self.campo_clave.setMinimumWidth(360)
        self.combo_proveedor = QComboBox()
        om.llenar_proveedores(self.combo_proveedor)
        self.combo_proveedor.setMinimumWidth(200)
        self.combo_proveedor.currentIndexChanged.connect(self._al_elegir_proveedor)
        self.campo_clave.textChanged.connect(
            lambda texto: om.seguir_a_la_clave(self.combo_proveedor, texto)
        )
        self._al_elegir_proveedor()

        guardar = QPushButton("Guardar en el llavero")
        guardar.setDefault(False)
        guardar.setAutoDefault(False)
        guardar.clicked.connect(self._guardar_clave)

        self.combo_borrar = QComboBox()
        self.combo_borrar.setMinimumWidth(200)
        borrar = QPushButton("Borrar del llavero")
        borrar.setAutoDefault(False)
        borrar.clicked.connect(self._borrar_clave)

        grupo = QGroupBox("Añadir o quitar claves del llavero")
        formulario = estilo.formulario()
        grupo.setLayout(formulario)
        formulario.addRow("Proveedor:", self.combo_proveedor)
        formulario.addRow("Nombre:", self.campo_nombre_clave)
        formulario.addRow("Clave:", self.campo_clave)
        # Las filas de botones van dentro de un QWidget: como capas sueltas, en macOS
        # Qt les daba menos alto del que necesitan y los botones salían recortados.
        fila_guardar = QWidget()
        capa_guardar = QHBoxLayout(fila_guardar)
        capa_guardar.setContentsMargins(0, 4, 0, 4)
        capa_guardar.addWidget(guardar)
        capa_guardar.addStretch(1)
        formulario.addRow(fila_guardar)
        fila_borrar = QWidget()
        capa_borrar = QHBoxLayout(fila_borrar)
        capa_borrar.setContentsMargins(0, 4, 0, 4)
        capa_borrar.addWidget(self.combo_borrar)
        capa_borrar.addWidget(borrar)
        capa_borrar.addStretch(1)
        formulario.addRow("Guardadas:", fila_borrar)

        aviso = QLabel(
            f"Las claves del llavero se guardan en {aj.NOMBRE_LLAVERO}, nunca en las "
            "preferencias de la app. A la lista se suman solas las variables de entorno "
            "ANTHROPIC_API_KEY, OPENAI_API_KEY y GEMINI_API_KEY (o parecidas, como "
            "OPENAI_API_KEY_UMH) y las de un fichero .env "
            f"{'junto a la app' if aj.ES_MAC else 'en ~/.config/pdf2pptxmulti/'}.\n\n"
            "El modelo elegido decide de qué proveedor es la clave. Si hay más de una del "
            "mismo, el desplegable «Clave» de la ventana principal decide cuál paga, y el "
            "botón «Probar» comprueba que sirve sin gastar tokens.\n\n"
            "Se obtienen en console.anthropic.com, platform.openai.com y aistudio.google.com."
        )
        aviso.setWordWrap(True)
        estilo.atenuar(aviso)

        caja.addWidget(disponibles)
        caja.addWidget(grupo)
        caja.addWidget(aviso)
        caja.addStretch(1)
        self._refrescar_claves()
        return pagina

    def _pestana_carpetas(self) -> QWidget:
        pagina = QWidget()
        formulario = estilo.formulario()
        pagina.setLayout(formulario)
        plantillas = self.ajustes.carpeta("carpeta_plantillas")
        salidas = self.ajustes.carpeta("carpeta_salidas")
        self.carpeta_plantillas = CampoCarpeta(str(plantillas) if plantillas else "")
        self.carpeta_plantillas.campo.setPlaceholderText(
            "Opcional · sin ella se usan las plantillas que trae el programa"
        )
        self.carpeta_salidas = CampoCarpeta(str(salidas) if salidas else "")
        self.carpeta_salidas.campo.setPlaceholderText(
            "Opcional · sin ella, cada presentación se guarda junto a su PDF"
        )
        formulario.addRow("Plantillas:", self.carpeta_plantillas)
        formulario.addRow("Presentaciones generadas:", self.carpeta_salidas)
        nota = QLabel(
            "Si la carpeta de plantillas no existe, se usan las que vienen con la app. "
            "Si la de salidas no se puede crear, la presentación se guarda junto al PDF."
        )
        nota.setWordWrap(True)
        estilo.atenuar(nota)
        formulario.addRow(nota)
        return pagina

    def _pestana_autoria(self) -> QWidget:
        pagina = QWidget()
        formulario = estilo.formulario()
        pagina.setLayout(formulario)
        autoria = self.ajustes.autoria()
        self.autor_nombre = QLineEdit(autoria["nombre"])
        self.autor_departamento = QLineEdit(autoria["departamento"])
        self.autor_email = QLineEdit(autoria["email"])
        self.autor_leyenda = QLineEdit(autoria["leyenda"])
        formulario.addRow("Nombre:", self.autor_nombre)
        formulario.addRow("Departamento:", self.autor_departamento)
        formulario.addRow("Correo:", self.autor_email)
        formulario.addRow("Leyenda:", self.autor_leyenda)
        nota = QLabel("Aparecen en la portada y en la diapositiva de cierre.")
        estilo.atenuar(nota)
        formulario.addRow(nota)
        return pagina

    def _pestana_apariencia(self) -> QWidget:
        pagina = QWidget()
        formulario = estilo.formulario()
        pagina.setLayout(formulario)

        self.letra_formulario = QSpinBox()
        self.letra_formulario.setRange(0, 24)
        self.letra_formulario.setSuffix(" pt")
        self.letra_formulario.setSpecialValueText("La del sistema")
        self.letra_formulario.setValue(int(self.ajustes.obtener("letra_formulario")))
        self.letra_formulario.setToolTip("Tamaño de la letra del formulario de parámetros (0 = la del sistema)")

        self.letra_registro = QSpinBox()
        self.letra_registro.setRange(8, 24)
        self.letra_registro.setSuffix(" pt")
        self.letra_registro.setValue(int(self.ajustes.obtener("letra_registro")))
        self.letra_registro.setToolTip("Tamaño de la letra del registro de la conversión y de la lista de avisos")

        self.ajustar_letra = QCheckBox("Reducir la letra del formulario si hace falta para que quepa todo")
        self.ajustar_letra.setChecked(bool(self.ajustes.obtener("ajustar_letra")))
        self.ajustar_letra.setToolTip(
            "Si la ventana (por ejemplo a pantalla completa en un portátil) es más baja que el formulario,\n"
            "la letra baja un poco, hasta 8 pt, para no tener que desplazarse. Con espacio de sobra vuelve\n"
            "al tamaño de arriba. Desmárcala para dejar siempre ese tamaño."
        )

        estilo.acortar(self.letra_formulario, self.letra_registro)
        formulario.addRow("Letra del formulario:", self.letra_formulario)
        formulario.addRow("", self.ajustar_letra)
        formulario.addRow("Letra del registro:", self.letra_registro)
        nota = QLabel("Se aplica al guardar, sin cerrar la aplicación.")
        estilo.atenuar(nota)
        formulario.addRow(nota)
        return pagina

    def _pestana_valores(self) -> QWidget:
        pagina = QWidget()
        formulario = estilo.formulario()
        pagina.setLayout(formulario)

        self.modelo = QComboBox()
        self.modelo.setEditable(True)
        om.llenar_modelos(self.modelo)
        self.modelo.setMinimumWidth(280)
        self.modelo.setCurrentText(str(self.ajustes.obtener("modelo")))

        self.effort = QComboBox()
        self._esfuerzo_deseado = str(self.ajustes.obtener("effort"))
        om.llenar_esfuerzos(self.effort, self.modelo.currentText(), self._esfuerzo_deseado)
        # `activated` solo salta cuando lo elige la persona, no al rellenar.
        self.effort.activated.connect(
            lambda _: setattr(self, "_esfuerzo_deseado", voc.valor(self.effort))
        )
        self._modelo_anterior = ""

        self.max_tokens = QSpinBox()
        self.max_tokens.setSingleStep(1000)
        self.max_tokens.setGroupSeparatorShown(True)

        self.ayuda_modelo = QLabel()
        self.ayuda_modelo.setWordWrap(True)
        estilo.atenuar(self.ayuda_modelo)

        # El tope depende del modelo y hay que fijarlo ANTES de escribir el
        # valor guardado: con un máximo más bajo, Qt recorta el valor al
        # vuelo y la preferencia se perdería sin decir nada.
        self._actualizar_limite_modelo()
        self.max_tokens.setValue(int(self.ajustes.obtener("max_tokens")))
        self._modelo_anterior = self.modelo.currentText().strip()
        self.modelo.currentTextChanged.connect(self._al_cambiar_modelo)

        self.abrir_al_terminar = QCheckBox("Abrir la presentación al terminar")
        self.abrir_al_terminar.setChecked(bool(self.ajustes.obtener("abrir_al_terminar")))

        # Avisos de coste: cero = sin aviso. El valor se compara con el extremo
        # alto de la previsión, así que avisa antes de pasarse, no después.
        self.aviso_coste = self._campo_dolares("aviso_coste")
        self.aviso_coste_mes = self._campo_dolares("aviso_coste_mes")
        self.tope_coste = self._campo_dolares("tope_coste", vacio="Sin tope")
        self.tope_coste.setToolTip(
            "Tope duro: si durante una conversión el gasto llega a esta cantidad, se para\n"
            "entre dos llamadas. Lo ya generado queda en la caché y no se vuelve a pagar\n"
            "al repetir la orden con un tope mayor."
        )

        estilo.acortar(self.effort, self.max_tokens, self.aviso_coste, self.aviso_coste_mes, self.tope_coste)
        formulario.addRow("Modelo:", self.modelo)
        formulario.addRow("Esfuerzo:", self.effort)
        formulario.addRow("Máx. tokens por llamada:", self.max_tokens)
        self.lotes_paralelo = QSpinBox()
        self.lotes_paralelo.setRange(0, nucleo.MAX_LOTES_PARALELO)
        self.lotes_paralelo.setSpecialValueText("Automático")
        self.lotes_paralelo.setValue(int(self.ajustes.obtener("lotes_paralelo")))
        self.lotes_paralelo.setToolTip(
            "Cuántos lotes de páginas se redactan a la vez, para acabar antes.\n"
            "Automático: 3 a la vez si está marcado «Planificar antes de redactar» (el plan\n"
            "evita que se repitan), y uno a uno si no. 1 = siempre uno a uno.\n"
            "Más de 4 no se permite: la API limita las peticiones por minuto.\n"
            "El tope de coste puede pasarse por el de las llamadas que ya van en vuelo."
        )
        estilo.acortar(self.lotes_paralelo)
        formulario.addRow("Lotes a la vez:", self.lotes_paralelo)
        formulario.addRow(self.ayuda_modelo)
        self.avisar_al_terminar = QCheckBox("Avisar al terminar si la ventana está detrás")
        self.avisar_al_terminar.setToolTip(
            "Aviso del sistema en el icono de la app cuando acaba\n"
            "una conversión (o falla) y no estás mirando la ventana."
        )
        self.avisar_al_terminar.setChecked(bool(self.ajustes.obtener("avisar_al_terminar")))
        formulario.addRow(self.abrir_al_terminar)
        formulario.addRow(self.avisar_al_terminar)
        formulario.addRow("Avisar si una conversión pasa de:", self.aviso_coste)
        formulario.addRow("Avisar si el mes pasa de:", self.aviso_coste_mes)
        formulario.addRow("Parar la conversión si pasa de:", self.tope_coste)
        nota = QLabel(
            "El detalle del PDF, la verbosidad, el servicio Flex y el modo Pro se eligen en "
            "«Modelo → Avanzado», en la ventana principal."
        )
        nota.setWordWrap(True)
        estilo.atenuar(nota)
        formulario.addRow(nota)
        return pagina

    def _campo_dolares(self, clave: str, vacio: str = "Sin aviso") -> QDoubleSpinBox:
        """Un campo de dólares donde 0 se lee «Sin aviso» (o lo que se indique)."""
        campo = QDoubleSpinBox()
        campo.setDecimals(2)
        campo.setRange(0.0, 9999.0)
        campo.setSingleStep(0.5)
        campo.setSuffix(" $")
        campo.setSpecialValueText(vacio)
        campo.setValue(float(self.ajustes.obtener(clave)))
        return campo

    def _al_elegir_proveedor(self, *_) -> None:
        ficha = catalogo.PROVEEDORES[str(self.combo_proveedor.currentData())]
        self.campo_clave.setPlaceholderText(ficha.prefijo_ejemplo)

    def _al_cambiar_modelo(self, *_) -> None:
        modelo = self.modelo.currentText().strip()
        if catalogo.proveedor_de(modelo) is None:  # a medio escribir
            self._actualizar_limite_modelo()
            return
        om.llenar_esfuerzos(self.effort, modelo, self._esfuerzo_deseado)
        tokens = om.tokens_al_cambiar(self.max_tokens.value(), self._modelo_anterior, modelo)
        self._modelo_anterior = modelo
        self._actualizar_limite_modelo()
        self.max_tokens.setValue(tokens)

    def _actualizar_limite_modelo(self, *_) -> None:
        """Enseña el tope de salida del modelo elegido y ajusta el campo."""
        # Sin preguntar a la API: la tabla local basta para informar y no
        # bloquea el diálogo. El motor consulta el valor de verdad al convertir.
        modelo = self.modelo.currentText().strip()
        tope, frase = nucleo.describir_modelo(modelo, preguntar=False)
        self.max_tokens.setRange(1000, tope)
        self.ayuda_modelo.setText(frase)

    # ── Acciones ────────────────────────────────────────────────────────────

    def _refrescar_claves(self) -> None:
        """Vuelve a mirar entorno, .env y llavero, y repinta la pestaña."""
        disponibles = aj.claves_disponibles(self.carpeta_app)
        if disponibles:
            self.estado_clave.setText(
                f"{len(disponibles)} clave(s) disponible(s). "
                "La primera es la que se usa si no eliges otra."
            )
            filas = "<br>".join(
                f"&nbsp;&nbsp;<b>{aj.nombre_visible(c.nombre)}</b> — {c.origen}" for c in disponibles
            )
            self.lista_claves.setText(filas)
        else:
            self.estado_clave.setText(
                "No hay ninguna clave configurada. Sin ella no se puede convertir."
            )
            self.lista_claves.setText("")

        guardadas = [(p, "") for p in catalogo.PROVEEDORES if aj.leer_clave_llavero("", p)]
        guardadas += aj.nombres_en_llavero()
        self.combo_borrar.clear()
        for proveedor, nombre in guardadas:
            self.combo_borrar.addItem(
                f"{catalogo.nombre_proveedor(proveedor)} · {nombre or '(principal)'}", (proveedor, nombre)
            )
        if not guardadas:
            self.combo_borrar.addItem("(ninguna en el llavero)")
        self.combo_borrar.setEnabled(bool(guardadas))

    def _guardar_clave(self) -> None:
        nombre = self.campo_nombre_clave.text().strip()
        proveedor = str(self.combo_proveedor.currentData())
        bien, mensaje = aj.guardar_clave_llavero(self.campo_clave.text(), nombre, proveedor)
        if bien:
            if nombre:
                aj.anotar_nombre_llavero(nombre, proveedor)
            self.campo_clave.clear()
            self.campo_nombre_clave.clear()
            self._refrescar_claves()
            QMessageBox.information(self, "Llavero", mensaje)
        else:
            QMessageBox.warning(self, "Llavero", mensaje)

    def _borrar_clave(self) -> None:
        elegida = self.combo_borrar.currentText()
        if not self.combo_borrar.isEnabled():
            return
        proveedor, nombre = self.combo_borrar.currentData()
        if (
            QMessageBox.question(
                self,
                "Borrar la clave",
                f"¿Quito «{elegida}» del llavero?\n\n"
                "Si era la única, la app dejará de convertir hasta que pongas otra.",
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        _bien, mensaje = aj.borrar_clave_llavero(nombre, proveedor)
        if nombre:
            aj.anotar_nombre_llavero(nombre, proveedor, quitar=True)
        self._refrescar_claves()
        QMessageBox.information(self, "Llavero", mensaje)

    def _restablecer(self) -> None:
        if (
            QMessageBox.question(
                self,
                "Restablecer",
                "¿Devuelvo todas las preferencias a sus valores iniciales?\n"
                "La clave del llavero no se toca.",
            )
            == QMessageBox.StandardButton.Yes
        ):
            self.ajustes.restablecer()
            self.accept()

    def guardar(self) -> None:
        """Vuelca los campos a las preferencias y cierra."""
        self.ajustes.guardar_varios(
            {
                "carpeta_plantillas": self.carpeta_plantillas.texto(),
                "carpeta_salidas": self.carpeta_salidas.texto(),
                "autor_nombre": self.autor_nombre.text().strip(),
                "autor_departamento": self.autor_departamento.text().strip(),
                "autor_email": self.autor_email.text().strip(),
                "autor_leyenda": self.autor_leyenda.text().strip(),
                "modelo": self.modelo.currentText().strip(),
                "effort": voc.valor(self.effort),
                "max_tokens": self.max_tokens.value(),
                "lotes_paralelo": self.lotes_paralelo.value(),
                "abrir_al_terminar": self.abrir_al_terminar.isChecked(),
                "avisar_al_terminar": self.avisar_al_terminar.isChecked(),
                "aviso_coste": self.aviso_coste.value(),
                "aviso_coste_mes": self.aviso_coste_mes.value(),
                "tope_coste": self.tope_coste.value(),
                "letra_registro": self.letra_registro.value(),
                "letra_formulario": self.letra_formulario.value(),
                "ajustar_letra": self.ajustar_letra.isChecked(),
            }
        )
        self.accept()


class DialogoGuardarPerfil(QDialog):
    """Pide el nombre de un perfil y si debe llevar también las opciones de la presentación."""

    def __init__(self, padre, sugerido: str = "") -> None:
        super().__init__(padre)
        self.setWindowTitle("Guardar perfil")
        self.setMinimumWidth(480)
        self.campo_nombre = QLineEdit(sugerido)
        self.campo_nombre.setPlaceholderText("ARP, clase de primero, divulgación…")
        self.casilla_opciones = QCheckBox("Guardar también la plantilla, las figuras, el repaso y los extras")
        self.casilla_opciones.setChecked(True)
        self.casilla_opciones.setToolTip(
            "Con esto marcado, elegir el perfil devuelve el formulario entero a como estaba:\n"
            "plantilla, figuras (y SVG), repaso, notas, índice, cierre, guion de clase y resumen.\n"
            "Sin marcar, solo guarda público, tono, idioma e instrucciones adicionales."
        )
        botones = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        caja = QVBoxLayout(self)
        caja.addWidget(QLabel("Nombre del perfil:"))
        caja.addWidget(self.campo_nombre)
        caja.addWidget(self.casilla_opciones)
        caja.addWidget(botones)

    def nombre(self) -> str:
        return self.campo_nombre.text().strip()

    def con_opciones(self) -> bool:
        return self.casilla_opciones.isChecked()


class DialogoNuevaPlantilla(QDialog):
    """Pide la presentación de partida y el nombre de la plantilla nueva."""

    def __init__(self, padre, carpeta_destino: Path) -> None:
        super().__init__(padre)
        self.setWindowTitle("Crear plantilla desde una presentación")
        self.setMinimumWidth(560)

        self.origen = QLineEdit()
        self.origen.setPlaceholderText("Presentación .pptx de la que copiar el estilo")
        self.origen.setMinimumWidth(360)
        examinar = QPushButton("Elegir…")
        examinar.clicked.connect(self._elegir)
        fila = QHBoxLayout()
        fila.addWidget(self.origen, 1)
        fila.addWidget(examinar)

        self.nombre = QLineEdit()
        self.nombre.setPlaceholderText("mi-estilo  (en minúsculas y con guiones)")
        self.nombre.setMinimumWidth(240)
        self.nombre.setMaximumWidth(320)

        formulario = estilo.formulario()
        formulario.addRow("Presentación:", fila)
        formulario.addRow("Nombre:", self.nombre)
        formulario.addRow(QLabel(f"Se guardará en {carpeta_destino}"))

        nota = QLabel(
            "Se copian la paleta, la tipografía y los tamaños, no la maqueta: las "
            "composiciones de la presentación original (tarjetas, flechas, tablas) no se "
            "reproducen. Revisa el JSON cuando termine."
        )
        nota.setWordWrap(True)
        estilo.atenuar(nota)

        botones = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        botones.accepted.connect(self._aceptar)
        botones.rejected.connect(self.reject)

        caja = QVBoxLayout(self)
        caja.addLayout(formulario)
        caja.addWidget(nota)
        caja.addWidget(botones)

    def _elegir(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Elige una presentación", "", "Presentaciones (*.pptx *.potx)"
        )
        if ruta:
            self.origen.setText(ruta)
            if not self.nombre.text():
                self.nombre.setText(Path(ruta).stem.lower().replace(" ", "-"))

    def _aceptar(self) -> None:
        if not Path(self.origen.text().strip()).is_file():
            QMessageBox.warning(self, "Plantilla", "Elige una presentación que exista.")
            return
        self.accept()

    def datos(self) -> tuple[Path, str]:
        return Path(self.origen.text().strip()), self.nombre.text().strip()


class DialogoHistorial(QDialog):
    """
    Las conversiones hechas, con lo que llevas gastado este mes.

    Al cabo de un cuatrimestre lo que se quiere saber es sencillo: qué convertí,
    con qué modelo, cuánto costó, dónde quedó, y cuánto llevo este mes. El
    historial del motor es un fichero de una línea por conversión; esto solo lo
    enseña ordenado.
    """

    COLUMNAS = ("Fecha", "PDF", "Modelo", "Diap.", "Coste", "Dónde quedó")

    def __init__(self, padre) -> None:
        super().__init__(padre)
        self.setWindowTitle("Historial de conversiones")
        self.apuntes: list = []

        caja = QVBoxLayout(self)

        self.total = QLabel()
        self.total.setWordWrap(True)
        caja.addWidget(self.total)

        self.tabla = QTableWidget(0, len(self.COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(self.COLUMNAS)
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setAlternatingRowColors(True)
        self.tabla.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabla.setSortingEnabled(True)
        cabecera = self.tabla.horizontalHeader()
        cabecera.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        cabecera.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.tabla.doubleClicked.connect(self.abrir_carpeta)
        caja.addWidget(self.tabla, 1)

        fila = QHBoxLayout()
        self.boton_abrir = QPushButton("Abrir su carpeta")
        self.boton_abrir.setAutoDefault(False)
        self.boton_abrir.setToolTip("Abre la carpeta de la presentación elegida (o doble clic en su fila)")
        self.boton_abrir.clicked.connect(self.abrir_carpeta)
        fila.addWidget(self.boton_abrir)
        boton_vaciar = QPushButton("Vaciar el historial")
        boton_vaciar.setAutoDefault(False)
        boton_vaciar.clicked.connect(self.vaciar)
        fila.addWidget(boton_vaciar)
        fila.addStretch(1)
        caja.addLayout(fila)

        botones = QDialogButtonBox()
        botones.addButton("Cerrar", QDialogButtonBox.ButtonRole.RejectRole)
        botones.rejected.connect(self.reject)
        caja.addWidget(botones)

        self.recargar()
        self.resize(940, 540)

    def recargar(self) -> None:
        """Vuelve a leer el fichero y repinta la tabla."""
        self.apuntes = nucleo.leer_historial()
        self.tabla.setSortingEnabled(False)
        self.tabla.setRowCount(len(self.apuntes))
        for fila, apunte in enumerate(self.apuntes):
            salida = Path(apunte.salida)
            celdas = [
                apunte.fecha[:16].replace("T", " "),
                apunte.pdf,
                apunte.modelo.removeprefix("claude-"),
                str(apunte.diapositivas),
                apunte.coste_escrito(),
                salida.name or apunte.salida,
            ]
            for columna, texto in enumerate(celdas):
                celda = QTableWidgetItem(texto)
                if columna in (3, 4):
                    celda.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )
                if columna == 5:
                    # La ruta entera va al tooltip: en la celda solo cabe el
                    # nombre, y es la ruta la que hace falta para encontrarlo.
                    celda.setToolTip(apunte.salida)
                    if not salida.exists():
                        celda.setToolTip(f"{apunte.salida}\n(ya no está ahí)")
                self.tabla.setItem(fila, columna, celda)
        self.tabla.setSortingEnabled(True)
        # La fecha lleva día y hora: si no se ajusta, Qt la corta en «2026-12-04 …».
        self.tabla.resizeColumnsToContents()
        # Con una fila elegida de entrada, «Abrir su carpeta» hace algo desde el
        # primer momento; sin ella el botón está encendido y no responde.
        if self.apuntes:
            self.tabla.selectRow(0)
        self.boton_abrir.setEnabled(bool(self.apuntes))
        self._actualizar_total()

    def _actualizar_total(self) -> None:
        if not self.apuntes:
            self.total.setText(
                "Todavía no hay conversiones anotadas. Se anota una línea por conversión "
                "en cuanto se guarda el .pptx."
            )
            return
        cuantas, total, incompleto = nucleo.resumen_de_mes(self.apuntes)
        cifra = f"{total:.2f} $".replace(".", ",")
        coletilla = " (alguna sin tarifa conocida)" if incompleto else ""
        self.total.setText(
            f"<b>{len(self.apuntes)} conversión(es)</b> anotadas. "
            f"Este mes: <b>{cuantas}</b> por <b>{cifra}</b>{coletilla}. "
            "Los costes son aproximados, con la tarifa del día de cada conversión."
        )

    def _elegido(self):
        fila = self.tabla.currentRow()
        if 0 <= fila < len(self.apuntes):
            # Con la tabla ordenada por otra columna, la fila visible no es el
            # índice del apunte: se busca por lo que enseña la celda de salida.
            celda = self.tabla.item(fila, 5)
            if celda is not None and celda.toolTip():
                ruta = celda.toolTip().split("\n")[0]
                for apunte in self.apuntes:
                    if apunte.salida == ruta:
                        return apunte
            return self.apuntes[fila]
        return None

    def abrir_carpeta(self) -> None:
        """Abre en el Finder la carpeta de la presentación elegida."""
        apunte = self._elegido()
        if apunte is None:
            return
        carpeta = Path(apunte.salida).parent
        if not carpeta.is_dir():
            QMessageBox.information(
                self,
                "Ya no está ahí",
                f"La carpeta {carpeta} ya no existe. Puede que la hayas movido o borrado.",
            )
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(carpeta)))

    def vaciar(self) -> None:
        """Borra el historial, preguntando antes."""
        if not self.apuntes:
            return
        respuesta = QMessageBox.question(
            self,
            "Vaciar el historial",
            f"¿Borro los {len(self.apuntes)} apuntes del historial?\n\n"
            "No se borra ninguna presentación: solo la lista de lo convertido.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        nucleo.borrar_historial()
        self.recargar()


class DialogoBloques(QDialog):
    """
    Los bloques temáticos de la presentación, decididos antes de generar.

    Sin esto, cada lote decide por su cuenta dónde empieza un tema, y en un
    documento largo salen o diez bloques distintos o uno solo repetido en
    todas las diapositivas. Fijándolos aquí, el modelo reparte el contenido
    entre ellos y abre una sección por bloque, con el nombre tal cual.

    La mejor fuente es el índice del propio PDF —los marcadores que enseña el
    lector—, porque lo escribió quien hizo el documento. Si no los trae, se
    escriben a mano: un bloque por línea.
    """

    def __init__(
        self, padre, pdf: Path | None, contrasena: str | None, bloques: list[str] | None = None
    ) -> None:
        super().__init__(padre)
        self.setWindowTitle("Bloques temáticos")
        self.pdf = pdf
        self.contrasena = contrasena

        caja = QVBoxLayout(self)
        explicacion = QLabel(
            "Un bloque por línea, en el orden en que se exponen. El modelo abrirá una "
            "diapositiva de sección por cada uno y repartirá el contenido entre ellos.\n"
            "Déjalo vacío para que los decida él, como hasta ahora."
        )
        explicacion.setWordWrap(True)
        caja.addWidget(explicacion)

        self.campo = QPlainTextEdit("\n".join(bloques or ()))
        self.campo.setPlaceholderText(
            "Transporte neumático\nTransporte mecánico\nTrazabilidad y control"
        )
        caja.addWidget(self.campo, 1)

        self.aviso = QLabel()
        self.aviso.setWordWrap(True)
        estilo.atenuar(self.aviso)
        caja.addWidget(self.aviso)

        fila = QHBoxLayout()
        self.boton_indice = QPushButton("Tomarlos del índice del PDF")
        self.boton_indice.setAutoDefault(False)
        self.boton_indice.setEnabled(pdf is not None)
        self.boton_indice.clicked.connect(self.desde_el_indice)
        fila.addWidget(self.boton_indice)
        boton_vaciar = QPushButton("Vaciar")
        boton_vaciar.setAutoDefault(False)
        boton_vaciar.clicked.connect(self.campo.clear)
        fila.addWidget(boton_vaciar)
        fila.addStretch(1)
        caja.addLayout(fila)

        botones = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        caja.addWidget(botones)
        self.resize(560, 420)

    def desde_el_indice(self) -> None:
        """Rellena la lista con los marcadores de primer nivel del PDF."""
        if self.pdf is None:
            return
        try:
            encontrados = nucleo.bloques_del_pdf(self.pdf, self.contrasena)
        except Exception as exc:  # noqa: BLE001 - un índice roto no es un fallo de la app
            self.aviso.setText(f"No he podido leer el índice: {exc}")
            return
        if not encontrados:
            self.aviso.setText(
                "Este PDF no trae marcadores (el índice lateral del lector). "
                "Escribe los bloques a mano, uno por línea."
            )
            return
        self.campo.setPlainText("\n".join(titulo for titulo, _ in encontrados))
        paginas = ", ".join(f"{titulo} (pág. {pagina})" for titulo, pagina in encontrados[:3])
        self.aviso.setText(f"{len(encontrados)} del índice del PDF: {paginas}…")

    def bloques(self) -> list[str]:
        """Los bloques escritos, sin líneas vacías ni espacios de sobra."""
        return [linea.strip() for linea in self.campo.toPlainText().splitlines() if linea.strip()]


def mostrar_acerca_de(padre, version: str, motor: str = "") -> None:
    """«Acerca de»: los créditos de siempre y, debajo, de qué copia se trata."""
    construir_acerca_de(padre, version, motor).exec()


def _fecha_del_codigo() -> str:
    """La fecha sellada en main.py: dice qué versión del código lleva la app."""
    # Dentro de la app empaquetada no hay main.py que leer: está cargado como __main__.
    sello = getattr(sys.modules.get("__main__"), "_ULTIMA_MODIFICACION", "")
    if not sello:
        try:
            sello = Path(__file__).with_name("main.py").read_text(encoding="utf-8")
        except OSError:
            return "desconocida"
    hallado = re.search(r'última modificación (\d{4})-(\d\d)-(\d\d) (\d\d:\d\d)(?!\d| \()', sello)
    return f"{hallado[3]}/{hallado[2]}/{hallado[1]} {hallado[4]}" if hallado else "desconocida"


def _sistema_legible() -> str:
    """«macOS 27.2.1 · arm64»: corto, sin el sufijo interminable de platform.platform()."""
    import platform

    version = platform.mac_ver()[0]
    nombre = f"macOS {version}" if version else f"{platform.system()} {platform.release()}"
    if not version and platform.system() == "Linux":
        try:  # «Debian GNU/Linux 13 (trixie)» dice más que la versión del núcleo
            nombre = platform.freedesktop_os_release().get("PRETTY_NAME", nombre)
        except OSError:
            pass
    return f"{nombre} · {platform.machine()}"


def construir_acerca_de(padre, version: str, motor: str = "") -> QDialog:
    """El diálogo, sin abrirlo (así se puede probar)."""
    import platform

    import diagnostico

    dialogo = QDialog(padre)
    dialogo.setWindowTitle("Acerca de PDF2PPTXMulti")
    dialogo.setMinimumWidth(640)
    caja = QVBoxLayout(dialogo)
    caja.setContentsMargins(28, 24, 28, 20)
    caja.setSpacing(16)

    cabecera = QHBoxLayout()
    cabecera.setSpacing(20)
    icono = QLabel()
    pixmap = padre.windowIcon().pixmap(112, 112) if padre is not None else None
    if pixmap is not None and not pixmap.isNull():
        icono.setPixmap(pixmap)
    icono.setAlignment(Qt.AlignmentFlag.AlignTop)
    cabecera.addWidget(icono)

    texto = QLabel(
        f"""<div style="font-size:22px"><b>PDF2PPTXMulti {version}</b></div>
<p style="font-size:14px">Convierte un PDF en una presentación de PowerPoint con Claude, GPT o Gemini.</p>
<p style="font-size:14px">Rafael Puerto<br>
Departamento de Ingeniería de Sistemas y Automática<br>
Universidad Miguel Hernández de Elche<br>
<a href="mailto:r.puerto@umh.es">r.puerto@umh.es</a></p>
<p style="font-size:13px; color:gray"><i>Generado con IA · Revisado por el autor</i></p>"""
    )
    texto.setTextFormat(Qt.TextFormat.RichText)
    texto.setWordWrap(True)
    texto.setOpenExternalLinks(True)
    texto.setAlignment(Qt.AlignmentFlag.AlignTop)
    cabecera.addWidget(texto, 1)
    caja.addLayout(cabecera)

    filas = [
        ("Generada el", diagnostico.generada_el()),
        ("Código del", _fecha_del_codigo()),
        ("Versión de la app", f"{version}" + (f" · motor {motor}" if motor else "")),
        ("Python", platform.python_version()),
        ("Ejecución", diagnostico.donde_corre().capitalize()),
        ("python-pptx", diagnostico._version("pptx") or "no instalado"),
        ("PySide6", diagnostico._version("PySide6") or "no instalado"),
        ("Sistema", _sistema_legible()),
    ]
    detalle = QFormLayout()
    detalle.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
    detalle.setHorizontalSpacing(16)
    detalle.setVerticalSpacing(6)
    for etiqueta, valor in filas:
        titulo = QLabel(f"{etiqueta}:")
        estilo.atenuar(titulo)
        contenido = QLabel(valor)
        contenido.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        if etiqueta == "Generada el":
            contenido.setText(f"<b>{valor}</b>")
        detalle.addRow(titulo, contenido)
    caja.addLayout(detalle)

    botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
    botones.button(QDialogButtonBox.StandardButton.Ok).setText("Aceptar")
    botones.accepted.connect(dialogo.accept)
    caja.addWidget(botones)
    return dialogo
