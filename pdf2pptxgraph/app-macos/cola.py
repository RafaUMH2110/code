"""
Convertir una carpeta entera: elegir los PDF y la cola que los convierte.

Preparar una asignatura no es convertir un PDF, son diez. Esta cola coge todos
los PDF de una carpeta y los convierte seguidos con los mismos parámetros.

El reparto del trabajo:

- `DialogoCola` solo **prepara**: enseña qué PDF hay, deja decidir si se miran las
  subcarpetas y si se manda por lotes, y se cierra. No convierte nada.
- `TrabajadorCola` convierte, en su propio hilo como todo lo que llama a la API.
  Quien lo lanza y lo sigue es la ventana principal (`ventana_cola.py`): la
  actividad va a la barra de estado y lo que cuenta el motor, al registro.

Dos decisiones que la hacen útil de verdad:

- **Un fichero que falla no para la cola.** Se anota y se sigue. En una cola de
  diez, pararse en el tercero sería lo peor que podría pasar.
- **Repetir solo los que fallaron** no vuelve a pagar los que salieron bien,
  porque lo generado está en la caché del motor.

Parar deja terminar el fichero en curso en vez de cortarlo a la mitad.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Signal, Slot
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from galeria import DialogoGaleria
from motor import pdf_a_pptx as nucleo

COLUMNAS = ("PDF", "Carpeta", "Figuras")


class PuenteCola(logging.Handler):
    """Lleva a la ventana lo que el motor escribe en el registro mientras corre la cola."""

    def __init__(self, trabajador: TrabajadorCola) -> None:
        super().__init__(level=logging.INFO)
        self.trabajador = trabajador

    def emit(self, registro: logging.LogRecord) -> None:
        try:
            texto = self.format(registro)
        except Exception:  # noqa: BLE001 - un fallo al formatear no debe parar nada
            return
        for linea in texto.splitlines():
            self.trabajador.registro.emit(linea)
            if self.trabajador.peticion.modo_lote and linea.strip():
                self.trabajador.actividad.emit(linea.strip())


class TrabajadorCola(QObject):
    """Convierte una lista de PDF, uno detrás de otro, fuera del hilo de la interfaz."""

    progreso = Signal(int, int, str)  # número, total, nombre del fichero
    listo = Signal(object)  # un ResultadoDeFichero
    registro = Signal(str)  # una línea para el registro de la ventana
    # En modo lote, lo que va contando el envío (rondas, esperas) antes de que
    # `progreso` empiece a avanzar fichero a fichero.
    actividad = Signal(str)
    terminado = Signal(list)  # la cola ha llegado al final
    detenido = Signal()  # parada por quien la lanzó
    parado_por_coste = Signal(str)  # parada por el tope de coste, con el motivo
    fallo = Signal(str)

    def __init__(
        self,
        peticion: Any,
        rutas: list[Path],
        carpeta: Path | None = None,
        decisiones: dict[Path, tuple[set[int], dict[int, int]]] | None = None,
    ) -> None:
        super().__init__()
        self.peticion = peticion
        self.rutas = rutas
        self.carpeta = carpeta  # la elegida: los .pptx van a «carpeta/pptx»
        self.decisiones = decisiones or {}  # figuras descartadas y elegidas, por PDF
        self._parar = False

    def cancelar(self) -> None:
        """Pide terminar. El fichero en curso se acaba; los que falten, no se empiezan."""
        self._parar = True

    def parar(self) -> None:
        self.cancelar()

    @Slot()
    def ejecutar(self) -> None:
        from trabajador import configuracion_de, preparar_entorno

        puente = PuenteCola(self)
        puente.setFormatter(logging.Formatter("%(message)s"))
        registro_motor = logging.getLogger("pdf_a_pptx")
        nivel_previo = registro_motor.level
        registro_motor.addHandler(puente)
        registro_motor.setLevel(logging.INFO)
        try:
            preparar_entorno(self.peticion)
            cfg = configuracion_de(self.peticion)
            cfg.cancelado = lambda: self._parar
            resultados = nucleo.convertir_carpeta(
                cfg,
                self.rutas,
                progreso=lambda n, total, ruta: self.progreso.emit(n, total, ruta.name),
                al_acabar=lambda resultado: self.listo.emit(resultado),
                carpeta=self.carpeta,
                figuras_por_pdf=self.decisiones,
            )
        except nucleo.TopeDeCoste as exc:  # antes que Cancelado: lo es, pero no es lo mismo
            self.parado_por_coste.emit(str(exc))
        except nucleo.Cancelado:
            self.detenido.emit()
        except nucleo.ErrorDeUso as exc:
            self.fallo.emit(str(exc))
        except Exception as exc:  # noqa: BLE001 - la cola nunca debe tumbar la app
            self.fallo.emit(f"Fallo inesperado ({type(exc).__name__}): {exc}")
        else:
            self.terminado.emit(resultados)
        finally:
            registro_motor.removeHandler(puente)
            registro_motor.setLevel(nivel_previo)


class DialogoCola(QDialog):
    """
    Los PDF de una carpeta, a la vista, antes de convertirlos.

    Al aceptar se cierra y deja en `rutas` lo que hay que convertir y en la
    petición si va por lotes. Convertir, y seguir cómo va, es cosa de la ventana
    principal: este diálogo no lanza ningún hilo.
    """

    def __init__(self, padre: QWidget | None, carpeta: Path, peticion: Any) -> None:
        super().__init__(padre)
        self.setWindowTitle(f"Convertir «{carpeta.name}»")
        self.carpeta = carpeta
        self.peticion = peticion
        self.rutas: list[Path] = []
        # Decisiones de la galería, por PDF: (descartadas, elegidas), ambas por huella.
        self.decisiones: dict[Path, tuple[set[int], dict[int, int]]] = {}

        self._construir()
        self._buscar_pdfs()
        self.resize(680, 460)

    # ── Interfaz ────────────────────────────────────────────────────────────

    def _construir(self) -> None:
        caja = QVBoxLayout(self)

        self.estado = QLabel()
        self.estado.setWordWrap(True)
        caja.addWidget(self.estado)

        self.casilla_recursivo = QCheckBox("Incluir las subcarpetas")
        self.casilla_recursivo.setToolTip(
            "Por norma solo se miran los PDF del primer nivel: una carpeta de\n"
            "asignatura suele tener los apuntes arriba y los recursos debajo."
        )
        self.casilla_recursivo.toggled.connect(self._buscar_pdfs)

        self.casilla_lote = QCheckBox("Enviar por lotes (la mitad de precio)")
        self.casilla_lote.setToolTip(
            "Manda todo junto a la Batch API en vez de llamada a llamada. Cuesta la\n"
            "mitad, pero no responde al momento: casi siempre menos de una hora, y el\n"
            "tope son 24. En este modo no se repescan las páginas que se queden sin\n"
            "diapositiva; el aviso sigue saliendo."
        )
        self.casilla_lote.setChecked(bool(getattr(self.peticion, "modo_lote", False)))
        self.casilla_lote.toggled.connect(self._al_cambiar_lote)

        fila_opciones = QHBoxLayout()
        fila_opciones.setContentsMargins(0, 0, 0, 0)
        fila_opciones.addWidget(self.casilla_recursivo)
        fila_opciones.addWidget(self.casilla_lote)
        fila_opciones.addStretch(1)
        envoltorio = QWidget()
        envoltorio.setLayout(fila_opciones)
        caja.addWidget(envoltorio)

        self.tabla = QTableWidget(0, len(COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(COLUMNAS)
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setAlternatingRowColors(True)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabla.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabla.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tabla.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tabla.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        caja.addWidget(self.tabla, 1)

        botones = QDialogButtonBox()
        self.boton_convertir = botones.addButton(
            "Convertir", QDialogButtonBox.ButtonRole.AcceptRole
        )
        self.boton_convertir.setDefault(True)
        self.boton_cancelar = botones.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        caja.addWidget(botones)

    # ── Los ficheros ────────────────────────────────────────────────────────

    def _buscar_pdfs(self) -> None:
        """Lista los PDF de la carpeta, con la subcarpeta en la que están."""
        try:
            self.rutas = nucleo.pdfs_de_carpeta(
                self.carpeta, self.casilla_recursivo.isChecked()
            )
        except nucleo.ErrorDeUso as exc:
            self.rutas = []
            self.tabla.setRowCount(0)
            self.boton_convertir.setEnabled(False)
            self.estado.setText(str(exc))
            return
        self.tabla.setRowCount(len(self.rutas))
        for fila, ruta in enumerate(self.rutas):
            nombre = QTableWidgetItem(ruta.name)
            nombre.setToolTip(str(ruta))
            self.tabla.setItem(fila, 0, nombre)
            dentro = ruta.parent.relative_to(self.carpeta)
            self.tabla.setItem(fila, 1, QTableWidgetItem("" if str(dentro) == "." else str(dentro)))
            boton = QPushButton(self._texto_figuras(ruta))
            boton.setAutoDefault(False)
            boton.setToolTip(
                "Enseña las figuras de este PDF para descartar las que no quieras.\n"
                "Al aceptar se activa «Figuras» en la conversión."
            )
            boton.clicked.connect(lambda _=False, r=ruta: self._ver_figuras(r))
            self.tabla.setCellWidget(fila, 2, boton)
        self._actualizar_estado()

    def _texto_figuras(self, ruta: Path) -> str:
        """Lo que dice el botón: «Ver figuras…» o un resumen de lo decidido."""
        excluidas, elegidas = self.decisiones.get(ruta, (set(), {}))
        partes = []
        if excluidas:
            partes.append(f"{len(excluidas)} descartada(s)")
        if elegidas:
            partes.append(f"{len(elegidas)} elegida(s)")
        return ", ".join(partes) if partes else "Ver figuras…"

    def _ver_figuras(self, ruta: Path) -> None:
        """Abre la galería del PDF; lo aceptado se guarda para cuando se convierta."""
        previas = self.decisiones.get(ruta, (set(), {}))
        dialogo = DialogoGaleria(
            self,
            ruta,
            getattr(self.peticion, "contrasena", "") or None,
            getattr(self.peticion, "paginas", None),
            previas[0],
            previas[1],
        )
        if not dialogo.exec():
            return
        excluidas, elegidas = dialogo.excluidas(), dialogo.elegidas()
        if excluidas or elegidas:
            self.decisiones[ruta] = (excluidas, elegidas)
            # Como en la galería de un solo PDF: quien decide sobre figuras las quiere.
            self.peticion.figuras = True
        else:
            self.decisiones.pop(ruta, None)
        if ruta in self.rutas:
            boton = self.tabla.cellWidget(self.rutas.index(ruta), 2)
            if isinstance(boton, QPushButton):
                boton.setText(self._texto_figuras(ruta))

    def _actualizar_estado(self) -> None:
        if not self.rutas:
            donde = (
                "ni en sus subcarpetas"
                if self.casilla_recursivo.isChecked()
                else "(prueba a incluir las subcarpetas)"
            )
            self.estado.setText(f"No hay ningún PDF en «{self.carpeta.name}» {donde}.")
            self.boton_convertir.setEnabled(False)
            return
        self.boton_convertir.setEnabled(True)
        texto = (
            f"<b>{len(self.rutas)} PDF</b> en «{self.carpeta.name}». Se convierten con los "
            "parámetros que tengas puestos en la ventana: modelo, plantilla, idioma, "
            "figuras y todo lo demás. Al pulsar «Convertir» esta ventana se cierra y el "
            "avance se ve en la barra de estado y en el registro de la ventana principal."
        )
        if self.casilla_lote.isChecked():
            texto += (
                " <b>Por lotes:</b> se manda todo junto y se recoge cuando esté, "
                "normalmente en menos de una hora."
            )
        self.estado.setText(texto)

    def _al_cambiar_lote(self, puesto: bool) -> None:
        """La casilla viaja en la petición, que es lo que ve el motor."""
        self.peticion.modo_lote = puesto
        self._actualizar_estado()

    # El resto —lanzar la cola, la barra de estado, el registro, repetir los que
    # fallaron— vive en `ventana_cola.py`.
