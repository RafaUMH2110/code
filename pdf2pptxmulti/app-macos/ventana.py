"""
Ventana principal: formulario de parámetros, registro y menús.

La ventana no sabe convertir nada: recoge los parámetros, se los pasa a un
`Trabajador` en otro hilo y va enseñando lo que este le cuenta por señales.

El formulario va en **dos columnas** (qué convertir, con qué aspecto y dónde
dejarlo · con qué modelo y qué debe decir) para que todo quepa en la ventana
sin tener que desplazarse, que es el tamaño en el que se abre. Los colores no se
escriben aquí: salen de `estilo.py`, que los adapta al tema claro u oscuro.

**Cómo está troceada.** `Ventana` es la que arranca, coloca y cierra; el resto
vive en mezclas (`ventana_*.py`), cada una con una responsabilidad:

- `ventana_formulario` · construye los paneles y la columna de trabajo
- `ventana_secciones`  · lo que va plegado y su resumen
- `ventana_menus`      · la barra de menús
- `ventana_valores`    · guardar y cargar el formulario, color, plantillas
- `ventana_perfiles`   · perfiles de redacción, claves de API, idioma
- `ventana_acciones`   · abrir, copiar, carpetas y diálogos
- `ventana_prevision`  · previsión de coste y tiempo, avisos de coste
- `ventana_conversion` · lanzar la conversión y seguirla por señales
- `ventana_cola`       · lo mismo para una carpeta entera (barra de estado y registro)
- `ventana_estado`     · tema, línea de estado y reloj
- `ventana_comun`      · versión, nombres fijos y anchos

Son mezclas y no paneles con estado propio a propósito: todos los widgets
siguen colgando de la ventana (`self.campo_pdf`…), así que ningún método ni
prueba tiene que saber en qué fichero vive lo que usa.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QThread, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QMessageBox,
)

import ajustes as aj
from motor import pdf_a_pptx as nucleo
from trabajador import ComprobadorClave, Trabajador


from ventana_acciones import AccionesMixin
from ventana_ajuste import AjusteMixin, geometria_inicial
from ventana_cola import ColaMixin
from ventana_comun import VERSION, SIN_PERFIL, SIN_PLANTILLA  # noqa: F401 - se reexportan
from ventana_conversion import ConversionMixin
from ventana_estado import EstadoMixin
from ventana_formulario import FormularioMixin
from ventana_menus import MenusMixin
from ventana_modelo import ModeloMixin
from ventana_perfiles import PerfilesMixin
from ventana_prevision import PrevisionMixin
from ventana_secciones import SeccionesMixin
from ventana_valores import ValoresMixin


class Ventana(
    FormularioMixin,
    ModeloMixin,
    MenusMixin,
    ValoresMixin,
    PerfilesMixin,
    AccionesMixin,
    AjusteMixin,
    SeccionesMixin,
    PrevisionMixin,
    ConversionMixin,
    ColaMixin,
    EstadoMixin,
    QMainWindow,
):
    """Ventana única de la app."""

    #: Alto con el que se abre aunque el formulario plegado pida menos.
    ALTO_MINIMO_INICIAL = 680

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
        self.dialogo_cola = None  # la ventana de «Seleccionar carpeta», si está abierta
        self.vista_resultado: tuple[Any, Any] | None = None  # (guion, plantilla) del último resultado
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

        self.setWindowTitle("PDF2PPTXMulti")
        self.setAcceptDrops(True)

        self._construir_interfaz()
        self._crear_menus()
        self._aplicar_estilo()
        self._cargar_valores()
        self.recargar_plantillas()
        self.recargar_perfiles()
        self.recargar_claves()
        self._actualizar_limite_modelo()
        self._conectar_resumenes()
        self._restaurar_geometria()
        self._poner_estado("Listo", "atenuado")
        self._cargando = False
        self._conectar_autoguardado()

    def _restaurar_geometria(self) -> None:
        """
        Tamaño inicial: el que quepa todo, centrado, o el que el usuario dejó la última vez.

        El mínimo se calcula a partir de lo que de verdad ocupa el formulario,
        así que la ventana nunca se abre cortando contenido.
        """
        aconsejado = self.sizeHint()
        self.setMinimumSize(min(aconsejado.width(), 1040), min(aconsejado.height(), 600))
        guardada = self.ajustes.leer_geometria()
        if guardada and self.restoreGeometry(guardada):
            pantalla = self.screen() or QApplication.primaryScreen()
            if pantalla is not None and pantalla.availableGeometry().contains(self.frameGeometry()):
                return  # cabe en la pantalla actual: se respeta
        ancho, alto = self._tamano_preferido()
        pantalla = QApplication.primaryScreen()
        if pantalla is not None:  # la pantalla manda sobre lo que pida el formulario
            zona = geometria_inicial(pantalla.availableGeometry(), ancho, alto)
            ancho, alto = zona.width(), zona.height()
            self.move(zona.topLeft())
        self.resize(max(ancho, self.minimumWidth()), max(alto, self.minimumHeight()))
        # El panel derecho, con lo justo: primero, sitio para las dos columnas del formulario.
        self.division.setSizes([self.ANCHO_DOS_COLUMNAS + 30, self._ancho_del_panel()])

    def _ancho_del_panel(self) -> int:
        """
        Ancho que necesita el panel de la derecha.

        Depende del sistema: en macOS los cuatro botones de arriba piden bastante
        más que en Linux, y dar por hechos 390 px dejaba el formulario sin sitio.
        """
        return max(390, self.division.widget(1).minimumSizeHint().width(),
                   self.division.widget(1).minimumWidth())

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
        panel = max(self._ancho_del_panel(), self.division.sizes()[1])
        ancho = formulario.width() + 40 + panel
        # Debe sobrar para las dos columnas del formulario: si el área queda
        # por debajo de ANCHO_DOS_COLUMNAS se apilan en una y todo se alarga.
        ancho = max(1390, min(ancho, 1600), self.ANCHO_DOS_COLUMNAS + 60 + panel)
        # Con el ancho que de verdad va a tener, las etiquetas con ajuste de
        # línea envuelven y el formulario crece (hasta 60 px según la
        # tipografía); un margen fijo no vale, así que se le pregunta.
        contenido = self.area_parametros.widget()
        ancho_formulario = ancho - 40 - panel
        contenido.resize(ancho_formulario, formulario.height())
        contenido.layout().activate()
        pide = max(formulario.height(), contenido.minimumSizeHint().height(), contenido.height())
        alto = pide + 85
        return (ancho, max(self.ALTO_MINIMO_INICIAL, min(alto, 1400)))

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
            if ruta.suffix.lower() == ".pdf" or ruta.suffix.lower() in nucleo.SUFIJOS_DE_TEXTO:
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
