"""
Diálogos de la app: preferencias, «acerca de» y creación de plantillas.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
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
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

import ajustes as aj
import estilo
from motor import MODELOS

NIVELES_EFFORT = ["low", "medium", "high", "xhigh", "max"]


class CampoCarpeta(QWidget):
    """Campo de texto con un botón para elegir carpeta y otro para abrirla."""

    def __init__(self, valor: str = "") -> None:
        super().__init__()
        caja = QHBoxLayout(self)
        caja.setContentsMargins(0, 0, 0, 0)
        self.campo = QLineEdit(valor)
        self.campo.setMinimumWidth(360)
        boton = QPushButton("Elegir…")
        boton.clicked.connect(self._elegir)
        abrir = QPushButton("Abrir")
        abrir.setToolTip("Abrir la carpeta en el Finder")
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
    """Preferencias de la app, en cuatro pestañas."""

    def __init__(self, padre, ajustes: aj.Ajustes, carpeta_app: Path) -> None:
        super().__init__(padre)
        self.ajustes = ajustes
        self.carpeta_app = carpeta_app
        self.setWindowTitle("Preferencias")
        self.setMinimumWidth(620)

        pestanas = QTabWidget()
        pestanas.addTab(self._pestana_clave(), "Clave de API")
        pestanas.addTab(self._pestana_carpetas(), "Carpetas")
        pestanas.addTab(self._pestana_autoria(), "Autoría")
        pestanas.addTab(self._pestana_valores(), "Valores por defecto")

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

    # ── Pestañas ────────────────────────────────────────────────────────────

    def _pestana_clave(self) -> QWidget:
        pagina = QWidget()
        caja = QVBoxLayout(pagina)

        clave, origen = aj.origen_de_la_clave(self.carpeta_app)
        self.estado_clave = QLabel()
        self._refrescar_estado(clave, origen)
        self.estado_clave.setWordWrap(True)

        self.campo_clave = QLineEdit()
        self.campo_clave.setEchoMode(QLineEdit.EchoMode.Password)
        self.campo_clave.setPlaceholderText("sk-ant-…")
        self.campo_clave.setMinimumWidth(360)

        guardar = QPushButton("Guardar en el llavero")
        guardar.setDefault(False)
        guardar.setAutoDefault(False)
        guardar.clicked.connect(self._guardar_clave)
        borrar = QPushButton("Borrar del llavero")
        borrar.setAutoDefault(False)
        borrar.clicked.connect(self._borrar_clave)

        fila = QHBoxLayout()
        fila.addWidget(guardar)
        fila.addWidget(borrar)
        fila.addStretch(1)

        grupo = QGroupBox("Clave de la API de Anthropic")
        formulario = QFormLayout(grupo)
        formulario.addRow(self.estado_clave)
        formulario.addRow("Clave:", self.campo_clave)
        formulario.addRow(fila)

        aviso = QLabel(
            "La clave se guarda en el llavero de macOS, no en las preferencias de la app. "
            "Si no hay ninguna en el llavero, se usa la variable de entorno "
            "ANTHROPIC_API_KEY o un fichero .env junto a la app.\n\n"
            "Se obtiene en console.anthropic.com → API Keys. Es de pago por uso."
        )
        aviso.setWordWrap(True)
        estilo.atenuar(aviso)

        caja.addWidget(grupo)
        caja.addWidget(aviso)
        caja.addStretch(1)
        return pagina

    def _pestana_carpetas(self) -> QWidget:
        pagina = QWidget()
        formulario = QFormLayout(pagina)
        self.carpeta_plantillas = CampoCarpeta(str(self.ajustes.carpeta("carpeta_plantillas")))
        self.carpeta_salidas = CampoCarpeta(str(self.ajustes.carpeta("carpeta_salidas")))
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
        formulario = QFormLayout(pagina)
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

    def _pestana_valores(self) -> QWidget:
        pagina = QWidget()
        formulario = QFormLayout(pagina)

        self.modelo = QComboBox()
        self.modelo.setEditable(True)
        self.modelo.addItems(list(MODELOS))
        self.modelo.setMinimumWidth(280)
        self.modelo.setCurrentText(str(self.ajustes.obtener("modelo")))

        self.effort = QComboBox()
        self.effort.addItems(NIVELES_EFFORT)
        self.effort.setCurrentText(str(self.ajustes.obtener("effort")))

        self.max_tokens = QSpinBox()
        self.max_tokens.setRange(1000, 64_000)
        self.max_tokens.setSingleStep(1000)
        self.max_tokens.setValue(int(self.ajustes.obtener("max_tokens")))

        self.abrir_al_terminar = QCheckBox("Abrir la presentación al terminar")
        self.abrir_al_terminar.setChecked(bool(self.ajustes.obtener("abrir_al_terminar")))

        formulario.addRow("Modelo:", self.modelo)
        formulario.addRow("Esfuerzo:", self.effort)
        formulario.addRow("Máx. tokens por llamada:", self.max_tokens)
        formulario.addRow(self.abrir_al_terminar)
        nota = QLabel(
            "En los modelos 5.x el esfuerzo sustituye a «temperature», que la API eliminó."
        )
        nota.setWordWrap(True)
        estilo.atenuar(nota)
        formulario.addRow(nota)
        return pagina

    # ── Acciones ────────────────────────────────────────────────────────────

    def _refrescar_estado(self, clave: str, origen: str) -> None:
        if clave:
            self.estado_clave.setText(
                f"Hay una clave disponible: sale de {origen} (…{clave[-4:]})."
            )
        else:
            self.estado_clave.setText(
                "No hay ninguna clave configurada. Sin ella no se puede convertir."
            )

    def _guardar_clave(self) -> None:
        bien, mensaje = aj.guardar_clave_llavero(self.campo_clave.text())
        if bien:
            self.campo_clave.clear()
            clave, origen = aj.origen_de_la_clave(self.carpeta_app)
            self._refrescar_estado(clave, origen)
            QMessageBox.information(self, "Llavero", mensaje)
        else:
            QMessageBox.warning(self, "Llavero", mensaje)

    def _borrar_clave(self) -> None:
        if (
            QMessageBox.question(
                self,
                "Borrar la clave",
                "¿Quito la clave del llavero? La app dejará de convertir hasta que pongas otra.",
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        bien, mensaje = aj.borrar_clave_llavero()
        clave, origen = aj.origen_de_la_clave(self.carpeta_app)
        self._refrescar_estado(clave, origen)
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
                "effort": self.effort.currentText(),
                "max_tokens": self.max_tokens.value(),
                "abrir_al_terminar": self.abrir_al_terminar.isChecked(),
            }
        )
        self.accept()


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
        self.nombre.setPlaceholderText("mi-estilo")
        self.nombre.setMinimumWidth(240)

        formulario = QFormLayout()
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


def mostrar_acerca_de(padre, version: str) -> None:
    """Ventana «Acerca de», con los créditos de siempre."""
    QMessageBox.about(
        padre,
        "Acerca de PDF a PPTX",
        f"""<h3>PDF a PPTX {version}</h3>
<p>Convierte un PDF en una presentación de PowerPoint con la API de Anthropic.</p>
<p>Rafael Puerto<br>
Departamento de Ingeniería de Sistemas y Automática<br>
Universidad Miguel Hernández de Elche<br>
<a href="mailto:r.puerto@umh.es">r.puerto@umh.es</a></p>
<p style="color:gray"><i>Generado con IA · Revisado por el autor</i></p>""",
    )
