"""
Asistente de primer uso: tres pasos para dejar la app lista.

1. Qué hace falta (PyMuPDF y Pillow, que no son obligatorios pero mejoran las figuras).
2. Una clave de API (Anthropic, OpenAI o Google): la que ya haya, o guardar una en el llavero.
3. Dónde guardar las presentaciones y cómo firmarlas.

Se abre solo la primera vez que arranca la app sin ninguna clave, y siempre se
puede volver desde Ayuda → «Asistente de configuración…». No es obligatorio
terminarlo: «Saltar» lo cierra y la app sigue funcionando.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

import ajustes as aj
import estilo
import opciones_modelo as om
from motor import catalogo

PASOS = ("Bienvenida", "Clave de API", "Carpeta y firma")


def _hay(modulo: str) -> bool:
    try:
        return importlib.util.find_spec(modulo) is not None
    except (ImportError, ValueError):
        return False


def dependencias_opcionales() -> list[tuple[str, bool, str]]:
    """(nombre, instalada, para qué sirve) de lo que mejora el resultado."""
    return [
        ("PyMuPDF", _hay("pymupdf") or _hay("fitz"),
         "reconoce esquemas vectoriales (GRAFCET, diagramas, gráficas) como figuras"),
        ("Pillow", _hay("PIL"), "recorta y escala las figuras que se llevan a las diapositivas"),
    ]


class DialogoAsistente(QDialog):
    """Guía de configuración en tres pasos."""

    def __init__(self, padre: QWidget | None, ajustes: aj.Ajustes, carpeta_app: Path) -> None:
        super().__init__(padre)
        self.setWindowTitle("Asistente de configuración")
        self.ajustes = ajustes
        self.carpeta_app = carpeta_app
        self.clave_lista = False

        caja = QVBoxLayout(self)
        self.titulo = QLabel()
        self.titulo.setStyleSheet("font-size: 16px; font-weight: 600;")
        caja.addWidget(self.titulo)
        self.paginas = QStackedWidget()
        for pagina in (self._pagina_bienvenida(), self._pagina_clave(), self._pagina_destino()):
            self.paginas.addWidget(pagina)
        caja.addWidget(self.paginas, 1)

        fila = QHBoxLayout()
        self.boton_saltar = QPushButton("Saltar")
        self.boton_saltar.setToolTip("Cerrar el asistente sin terminar; se puede volver desde Ayuda")
        self.boton_atras = QPushButton("Atrás")
        self.boton_siguiente = QPushButton("Siguiente")
        self.boton_siguiente.setDefault(True)
        for boton in (self.boton_saltar, self.boton_atras, self.boton_siguiente):
            boton.setAutoDefault(False)
        self.boton_siguiente.setAutoDefault(True)
        self.boton_saltar.clicked.connect(self._saltar)
        self.boton_atras.clicked.connect(lambda: self._ir(-1))
        self.boton_siguiente.clicked.connect(lambda: self._ir(1))
        fila.addWidget(self.boton_saltar)
        fila.addStretch(1)
        fila.addWidget(self.boton_atras)
        fila.addWidget(self.boton_siguiente)
        caja.addLayout(fila)

        self.resize(560, 440)
        self._mostrar(0)

    # ── Páginas ─────────────────────────────────────────────────────────────

    def _pagina_bienvenida(self) -> QWidget:
        pagina = QWidget()
        caja = QVBoxLayout(pagina)
        intro = QLabel(
            "PDF2PPTXMulti convierte un PDF en una presentación de PowerPoint "
            "redactada por un modelo de Anthropic, OpenAI o Google. Antes de la primera "
            "conversión hacen falta dos cosas: una clave de API y, si quieres, un par de "
            "bibliotecas que mejoran las figuras."
        )
        intro.setWordWrap(True)
        caja.addWidget(intro)
        for nombre, instalada, para in dependencias_opcionales():
            linea = QLabel(
                f"{'✓' if instalada else '✗'} <b>{nombre}</b> — {para}"
                + ("" if instalada else f"<br>&nbsp;&nbsp;&nbsp;Instálala con: <code>pip install {nombre.lower()}</code>")
            )
            linea.setTextFormat(Qt.TextFormat.RichText)
            linea.setWordWrap(True)
            caja.addWidget(linea)
        caja.addStretch(1)
        return pagina

    def _pagina_clave(self) -> QWidget:
        pagina = QWidget()
        caja = QVBoxLayout(pagina)
        self.estado_clave = QLabel()
        self.estado_clave.setWordWrap(True)
        caja.addWidget(self.estado_clave)

        formulario = estilo.formulario()
        self.campo_clave = QLineEdit()
        self.campo_clave.setEchoMode(QLineEdit.EchoMode.Password)
        self.combo_proveedor = QComboBox()
        om.llenar_proveedores(self.combo_proveedor)
        self.combo_proveedor.currentIndexChanged.connect(self._al_elegir_proveedor)
        self.campo_clave.textChanged.connect(
            lambda texto: om.seguir_a_la_clave(self.combo_proveedor, texto)
        )
        formulario.addRow("Proveedor:", self.combo_proveedor)
        formulario.addRow("Clave:", self.campo_clave)
        self._al_elegir_proveedor()
        self.campo_nombre = QLineEdit()
        self.campo_nombre.setPlaceholderText("Opcional: «departamento», «personal»…")
        formulario.addRow("Nombre:", self.campo_nombre)
        caja.addLayout(formulario)

        fila = QHBoxLayout()
        self.boton_guardar = QPushButton("Guardar en el llavero")
        self.boton_guardar.setAutoDefault(False)
        self.boton_guardar.setToolTip("La clave se guarda en el llavero del sistema, no en ningún fichero")
        self.boton_guardar.clicked.connect(self._guardar_clave)
        self.boton_probar = QPushButton("Comprobar")
        self.boton_probar.setAutoDefault(False)
        self.boton_probar.setToolTip("Pregunta a la API si la clave sirve (no gasta tokens)")
        self.boton_probar.clicked.connect(self._probar_clave)
        fila.addWidget(self.boton_guardar)
        fila.addWidget(self.boton_probar)
        fila.addStretch(1)
        caja.addLayout(fila)

        self.nota_llavero = QLabel()
        self.nota_llavero.setWordWrap(True)
        estilo.atenuar(self.nota_llavero)
        caja.addWidget(self.nota_llavero)
        caja.addStretch(1)
        self._refrescar_clave()
        return pagina

    def _pagina_destino(self) -> QWidget:
        pagina = QWidget()
        caja = QVBoxLayout(pagina)
        intro = QLabel(
            "Dónde se dejan las presentaciones y qué firma llevan. Todo se puede "
            "cambiar luego en Preferencias."
        )
        intro.setWordWrap(True)
        caja.addWidget(intro)
        formulario = estilo.formulario()
        self.campo_carpeta = QLineEdit(str(self.ajustes.obtener("carpeta_salidas")))
        self.campo_carpeta.setPlaceholderText("Vacío = junto a cada PDF")
        elegir = QPushButton("Elegir…")
        elegir.setAutoDefault(False)
        elegir.clicked.connect(self._elegir_carpeta)
        fila = QHBoxLayout()
        fila.addWidget(self.campo_carpeta, 1)
        fila.addWidget(elegir)
        formulario.addRow("Carpeta:", fila)
        self.campos_autor = {}
        for clave, etiqueta in (
            ("autor_nombre", "Autor:"),
            ("autor_departamento", "Departamento:"),
            ("autor_email", "Correo:"),
            ("autor_leyenda", "Leyenda:"),
        ):
            campo = QLineEdit(str(self.ajustes.obtener(clave)))
            self.campos_autor[clave] = campo
            formulario.addRow(etiqueta, campo)
        caja.addLayout(formulario)
        caja.addStretch(1)
        return pagina

    # ── Acciones ────────────────────────────────────────────────────────────

    def _al_elegir_proveedor(self, *_) -> None:
        ficha = catalogo.PROVEEDORES[str(self.combo_proveedor.currentData())]
        self.campo_clave.setPlaceholderText(f"{ficha.prefijo_ejemplo}  (se consigue en {ficha.url_claves})")

    def _refrescar_clave(self) -> None:
        disponibles = aj.claves_disponibles(self.carpeta_app)
        self.clave_lista = bool(disponibles)
        if disponibles:
            nombres = ", ".join(f"<b>{aj.nombre_visible(c.nombre)}</b> ({c.origen})" for c in disponibles)
            self.estado_clave.setText(f"✓ Ya hay clave: {nombres}. No hace falta añadir otra.")
        else:
            self.estado_clave.setText(
                "✗ No hay ninguna clave de API. Pégala aquí (de Anthropic, OpenAI o Google) o "
                "ponla en las variables <code>ANTHROPIC_API_KEY</code>, <code>OPENAI_API_KEY</code> "
                "o <code>GEMINI_API_KEY</code>, o en un fichero <code>.env</code>."
            )
        self.estado_clave.setTextFormat(Qt.TextFormat.RichText)
        llavero = aj.hay_llavero()
        self.boton_guardar.setEnabled(llavero)
        self.nota_llavero.setText(
            "" if llavero else "Este equipo no tiene llavero disponible: usa la variable de entorno o el .env."
        )

    def _guardar_clave(self) -> None:
        nombre = self.campo_nombre.text().strip()
        proveedor = str(self.combo_proveedor.currentData())
        bien, mensaje = aj.guardar_clave_llavero(self.campo_clave.text(), nombre, proveedor)
        if bien:
            if nombre:
                aj.anotar_nombre_llavero(nombre, proveedor)
            self.campo_clave.clear()
            self.campo_nombre.clear()
        self._refrescar_clave()
        self.nota_llavero.setText(mensaje)

    def _probar_clave(self) -> None:
        bien, mensaje = aj.comprobar_clave(
            self.carpeta_app, "", str(self.combo_proveedor.currentData())
        )
        self.nota_llavero.setText(("✓ " if bien else "✗ ") + mensaje)

    def _elegir_carpeta(self) -> None:
        carpeta = QFileDialog.getExistingDirectory(self, "Carpeta de las presentaciones", self.campo_carpeta.text())
        if carpeta:
            self.campo_carpeta.setText(carpeta)

    def _ir(self, salto: int) -> None:
        actual = self.paginas.currentIndex()
        if salto > 0 and actual == self.paginas.count() - 1:
            self._terminar()
            return
        self._mostrar(actual + salto)

    def _mostrar(self, indice: int) -> None:
        indice = max(0, min(indice, self.paginas.count() - 1))
        self.paginas.setCurrentIndex(indice)
        self.titulo.setText(f"Paso {indice + 1} de {len(PASOS)} · {PASOS[indice]}")
        self.boton_atras.setEnabled(indice > 0)
        ultimo = indice == self.paginas.count() - 1
        self.boton_siguiente.setText("Terminar" if ultimo else "Siguiente")

    def _terminar(self) -> None:
        valores = {"carpeta_salidas": self.campo_carpeta.text().strip(), "asistente_visto": True}
        valores.update({clave: campo.text().strip() for clave, campo in self.campos_autor.items()})
        self.ajustes.guardar_varios(valores)
        self.accept()

    def _saltar(self) -> None:
        self.ajustes.fijar("asistente_visto", True)
        self.reject()
