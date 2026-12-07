"""
Convertir una carpeta entera: la cola y su ventana.

Preparar una asignatura no es convertir un PDF, son diez. Hasta ahora había que
arrastrarlos de uno en uno y quedarse mirando. Esta ventana coge todos los PDF
de una carpeta, los convierte seguidos con los mismos parámetros y va diciendo
cómo va cada uno.

Dos decisiones que la hacen útil de verdad:

- **Un fichero que falla no para la cola.** Se anota y se sigue. En una cola de
  diez, pararse en el tercero sería lo peor que podría pasar.
- **Repetir solo los que fallaron** no vuelve a pagar los que salieron bien,
  porque lo generado está en la caché del motor.

**Se puede excluir ficheros.** Cada PDF lleva una casilla: desmarcada, no se convierte.
Una carpeta de asignatura suele traer PDF que no interesan (el enunciado antiguo, un
formulario, un duplicado), y convertirlos cuesta dinero. Hay botones para marcar,
quitar e invertir todos, y la barra espaciadora marca o desmarca los seleccionados. Lo
excluido se recuerda al incluir o no las subcarpetas.

La conversión va en su propio hilo, como todo lo que llama a la API, y el botón
de parar deja terminar el fichero en curso en vez de cortarlo a la mitad.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Qt, QThread, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

import estilo
from motor import pdf_a_pptx as nucleo

COLUMNAS = ("PDF", "Estado", "Diap.", "Coste", "Tiempo")
ESPERANDO = "en cola"
EXCLUIDO = "excluido"


class TrabajadorCola(QObject):
    """Convierte una lista de PDF, uno detrás de otro, fuera del hilo de la interfaz."""

    progreso = Signal(int, int, str)  # número, total, nombre del fichero
    listo = Signal(object)  # un ResultadoDeFichero
    registro = Signal(str)
    terminado = Signal(list)
    fallo = Signal(str)

    def __init__(self, peticion: Any, rutas: list[Path]) -> None:
        super().__init__()
        self.peticion = peticion
        self.rutas = rutas
        self._parar = False

    def parar(self) -> None:
        """Pide terminar. El fichero en curso se acaba; los que falten, no se empiezan."""
        self._parar = True

    @Slot()
    def ejecutar(self) -> None:
        from trabajador import configuracion_de

        try:
            cfg = configuracion_de(self.peticion)
            cfg.cancelado = lambda: self._parar
            resultados = nucleo.convertir_carpeta(
                cfg,
                self.rutas,
                progreso=lambda n, total, ruta: self.progreso.emit(n, total, ruta.name),
                al_acabar=lambda resultado: self.listo.emit(resultado),
            )
        except nucleo.Cancelado:
            self.terminado.emit([])
        except nucleo.ErrorDeUso as exc:
            self.fallo.emit(str(exc))
        except Exception as exc:  # noqa: BLE001 - la cola nunca debe tumbar la app
            self.fallo.emit(f"Fallo inesperado ({type(exc).__name__}): {exc}")
        else:
            self.terminado.emit(resultados)


class DialogoCola(QDialog):
    """Los PDF de una carpeta, convertidos seguidos, con su estado a la vista."""

    def __init__(self, padre: QWidget | None, carpeta: Path, peticion: Any) -> None:
        super().__init__(padre)
        self.setWindowTitle(f"Convertir «{carpeta.name}»")
        self.carpeta = carpeta
        self.peticion = peticion
        self.rutas: list[Path] = []
        # PDF que el usuario ha desmarcado. Se guarda la ruta (no la fila) para que sobreviva
        # a volver a listar la carpeta, p. ej. al marcar o desmarcar «subcarpetas».
        self.excluidas: set[Path] = set()
        self._cargando = False  # True mientras se rellena la tabla: sus cambios no son del usuario
        self._en_cola: list[Path] = []  # los PDF de la conversión en curso o de la última
        self.resultados: dict[str, Any] = {}
        self.hilo: QThread | None = None
        self.trabajador: TrabajadorCola | None = None

        self._construir()
        self._buscar_pdfs()
        self.resize(820, 560)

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
        self.tabla.doubleClicked.connect(self.abrir_carpeta_salida)
        self.tabla.itemChanged.connect(self._al_marcar)
        caja.addWidget(self.tabla, 1)

        self.boton_marcar = QPushButton("Marcar todos")
        self.boton_quitar = QPushButton("Quitar todos")
        self.boton_invertir = QPushButton("Invertir")
        for boton in (self.boton_marcar, self.boton_quitar, self.boton_invertir):
            boton.setAutoDefault(False)
        self.boton_marcar.clicked.connect(lambda: self._marcar_todos(True))
        self.boton_quitar.clicked.connect(lambda: self._marcar_todos(False))
        self.boton_invertir.clicked.connect(self._invertir)
        self.boton_marcar.setToolTip("Incluye todos los PDF en la conversión.")
        self.boton_quitar.setToolTip("Excluye todos; luego marca solo los que quieras.")
        self.boton_invertir.setToolTip("Lo marcado pasa a excluido y lo excluido, a marcado.")
        fila_seleccion = QHBoxLayout()
        fila_seleccion.setContentsMargins(0, 0, 0, 0)
        etiqueta = QLabel(
            "Desmarca los PDF que no quieras convertir (Espacio marca o desmarca los seleccionados):"
        )
        estilo.atenuar(etiqueta)
        fila_seleccion.addWidget(etiqueta)
        fila_seleccion.addStretch(1)
        for boton in (self.boton_marcar, self.boton_quitar, self.boton_invertir):
            fila_seleccion.addWidget(boton)
        caja.addLayout(fila_seleccion)

        self.barra = QProgressBar()
        self.barra.setVisible(False)
        self.barra.setFormat("%v de %m")
        caja.addWidget(self.barra)

        fila = QHBoxLayout()
        self.boton_fallidos = QPushButton("Repetir los que fallaron")
        self.boton_fallidos.setAutoDefault(False)
        self.boton_fallidos.setEnabled(False)
        self.boton_fallidos.setToolTip(
            "Vuelve a intentar solo los que no salieron. Lo ya generado de los\n"
            "demás está en la caché, así que no se vuelve a pagar."
        )
        self.boton_fallidos.clicked.connect(self.repetir_fallidos)
        fila.addWidget(self.boton_fallidos)
        fila.addStretch(1)
        caja.addLayout(fila)

        botones = QDialogButtonBox()
        self.boton_convertir = botones.addButton(
            "Convertir", QDialogButtonBox.ButtonRole.AcceptRole
        )
        self.boton_convertir.clicked.connect(self._al_pulsar_convertir)
        self.boton_cerrar = botones.addButton("Cerrar", QDialogButtonBox.ButtonRole.RejectRole)
        botones.rejected.connect(self.reject)
        caja.addWidget(botones)

    # ── Los ficheros ────────────────────────────────────────────────────────

    def _buscar_pdfs(self) -> None:
        """Lista los PDF de la carpeta, con el estado en blanco."""
        if self.hilo is not None:
            return
        try:
            self.rutas = nucleo.pdfs_de_carpeta(
                self.carpeta, self.casilla_recursivo.isChecked()
            )
        except nucleo.ErrorDeUso as exc:
            self.rutas = []
            self.estado.setText(str(exc))
            return
        self.resultados.clear()
        self._cargando = True
        self.tabla.setRowCount(len(self.rutas))
        for fila, ruta in enumerate(self.rutas):
            nombre = QTableWidgetItem(ruta.name)
            nombre.setToolTip(str(ruta))
            nombre.setFlags(nombre.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            excluida = ruta in self.excluidas
            nombre.setCheckState(Qt.CheckState.Unchecked if excluida else Qt.CheckState.Checked)
            self.tabla.setItem(fila, 0, nombre)
            self.tabla.setItem(fila, 1, QTableWidgetItem(EXCLUIDO if excluida else ESPERANDO))
            for columna in (2, 3, 4):
                celda = QTableWidgetItem("")
                celda.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
                self.tabla.setItem(fila, columna, celda)
        self._cargando = False
        self._actualizar_estado()

    # ── Qué ficheros entran ─────────────────────────────────────────────────

    def incluidas(self) -> list[Path]:
        """Los PDF que se convertirán: todos los de la lista menos los desmarcados."""
        return [ruta for ruta in self.rutas if ruta not in self.excluidas]

    @Slot(QTableWidgetItem)
    def _al_marcar(self, celda: QTableWidgetItem) -> None:
        """El usuario marcó o desmarcó la casilla de un PDF."""
        if self._cargando or celda.column() != 0 or not 0 <= celda.row() < len(self.rutas):
            return
        ruta = self.rutas[celda.row()]
        if celda.checkState() == Qt.CheckState.Checked:
            self.excluidas.discard(ruta)
            etiqueta = ESPERANDO
        else:
            self.excluidas.add(ruta)
            etiqueta = EXCLUIDO
        # Solo se reescribe el estado de lo que aún no se ha convertido.
        estado = self.tabla.item(celda.row(), 1)
        if estado is not None and estado.text() in (ESPERANDO, EXCLUIDO):
            self._cargando = True
            estado.setText(etiqueta)
            self._cargando = False
        self._actualizar_estado()

    def _poner_casillas(self, valor_de: Any) -> None:
        """Pone cada casilla según `valor_de(ruta) -> bool` (True = incluir)."""
        if self.hilo is not None:
            return
        self._cargando = True
        for fila, ruta in enumerate(self.rutas):
            incluir = bool(valor_de(ruta))
            celda = self.tabla.item(fila, 0)
            if celda is not None:
                celda.setCheckState(Qt.CheckState.Checked if incluir else Qt.CheckState.Unchecked)
            (self.excluidas.discard if incluir else self.excluidas.add)(ruta)
            estado = self.tabla.item(fila, 1)
            if estado is not None and estado.text() in (ESPERANDO, EXCLUIDO):
                estado.setText(ESPERANDO if incluir else EXCLUIDO)
        self._cargando = False
        self._actualizar_estado()

    def _marcar_todos(self, valor: bool) -> None:
        self._poner_casillas(lambda _ruta: valor)

    def _invertir(self) -> None:
        self._poner_casillas(lambda ruta: ruta in self.excluidas)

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
        incluidas = len(self.incluidas())
        self.boton_convertir.setEnabled(self.hilo is None and incluidas > 0)
        if self.hilo is None:
            self.boton_convertir.setText(
                "Convertir" if incluidas == len(self.rutas) else f"Convertir ({incluidas})"
            )
        if not self.resultados:
            if incluidas == len(self.rutas):
                cuantos = f"<b>{len(self.rutas)} PDF</b>"
            else:
                cuantos = f"<b>{incluidas} de {len(self.rutas)} PDF</b> (el resto, excluidos)"
            texto = (
                f"{cuantos} en «{self.carpeta.name}». Se convierten con los "
                "parámetros que tengas puestos en la ventana: modelo, plantilla, idioma, "
                "figuras y todo lo demás."
            )
            if incluidas == 0:
                texto = (
                    f"Has excluido los {len(self.rutas)} PDF de «{self.carpeta.name}»: "
                    "marca al menos uno para convertir."
                )
            if self.casilla_lote.isChecked():
                texto += (
                    " <b>Por lotes:</b> se manda todo junto y se recoge cuando esté, "
                    "normalmente en menos de una hora."
                )
            self.estado.setText(texto)
            return
        bien = sum(1 for r in self.resultados.values() if r.bien)
        mal = len(self.resultados) - bien
        total = sum(r.coste or 0.0 for r in self.resultados.values() if r.bien)
        cifra = f"{total:.2f} $".replace(".", ",") if total >= 0.01 else "menos de 0,01 $"
        texto = f"<b>{bien} de {len(self._en_cola) or len(self.incluidas())}</b> convertidos · {cifra}"
        if mal:
            color = estilo.color("aviso", self).name()
            texto += f" · <span style='color:{color}'>{mal} con problemas</span>"
        self.estado.setText(texto)

    # ── La conversión ───────────────────────────────────────────────────────

    def _al_pulsar_convertir(self) -> None:
        """
        El botón no se conecta directamente a `convertir`: la señal `clicked` lleva un booleano
        (`checked`) y PySide lo pasaría como `rutas`; `False is not None`, y la cola saldría
        sin hacer nada ni avisar.
        """
        self.convertir()

    def convertir(self, rutas: list[Path] | None = None) -> None:
        """Arranca la cola. Con `rutas`, solo esas; si no, todos los PDF que no estén excluidos."""
        if self.hilo is not None:
            self._parar()
            return
        pendientes = rutas if rutas is not None else self.incluidas()
        if not pendientes:
            return
        self._en_cola = list(pendientes)

        for ruta in pendientes:
            self._poner_estado(ruta, ESPERANDO, limpiar=True)

        self.barra.setMaximum(len(pendientes))
        self.barra.setValue(0)
        self.barra.setVisible(True)
        self.boton_convertir.setText("Parar")
        self.boton_fallidos.setEnabled(False)
        self.boton_cerrar.setEnabled(False)
        self.casilla_recursivo.setEnabled(False)
        self.casilla_lote.setEnabled(False)
        self._bloquear_seleccion(True)

        self.hilo = QThread(self)
        self.trabajador = TrabajadorCola(self.peticion, pendientes)
        self.trabajador.moveToThread(self.hilo)
        self.hilo.started.connect(self.trabajador.ejecutar)
        self.trabajador.progreso.connect(self._al_avanzar)
        self.trabajador.listo.connect(self._al_terminar_uno)
        self.trabajador.terminado.connect(self._al_terminar_todo)
        self.trabajador.fallo.connect(self._al_fallar)
        self.trabajador.terminado.connect(self.hilo.quit)
        self.trabajador.fallo.connect(self.hilo.quit)
        self.hilo.finished.connect(self._al_acabar_hilo)
        self.hilo.start()

    def _bloquear_seleccion(self, bloqueada: bool) -> None:
        """Mientras se convierte no se cambia qué entra: los botones y las casillas se apagan."""
        for boton in (self.boton_marcar, self.boton_quitar, self.boton_invertir):
            boton.setEnabled(not bloqueada)
        self._cargando = True
        for fila in range(len(self.rutas)):
            celda = self.tabla.item(fila, 0)
            if celda is not None:
                banderas = celda.flags()
                celda.setFlags(
                    banderas & ~Qt.ItemFlag.ItemIsUserCheckable
                    if bloqueada
                    else banderas | Qt.ItemFlag.ItemIsUserCheckable
                )
        self._cargando = False

    def _al_cambiar_lote(self, puesto: bool) -> None:
        """La casilla viaja en la petición, que es lo que ve el motor."""
        self.peticion.modo_lote = puesto
        self._actualizar_estado()

    def _parar(self) -> None:
        if self.trabajador is not None:
            self.trabajador.parar()
            self.boton_convertir.setText("Parando…")
            self.boton_convertir.setEnabled(False)

    def repetir_fallidos(self) -> None:
        """Vuelve a intentar solo los que no salieron."""
        fallidos = [
            ruta
            for ruta in self.rutas
            if ruta.name in self.resultados and not self.resultados[ruta.name].bien
        ]
        if fallidos:
            self.convertir(fallidos)

    # ── Señales ─────────────────────────────────────────────────────────────

    @Slot(int, int, str)
    def _al_avanzar(self, numero: int, total: int, nombre: str) -> None:
        self.barra.setValue(numero - 1)
        for fila, ruta in enumerate(self.rutas):
            if ruta.name == nombre:
                self.tabla.setItem(fila, 1, QTableWidgetItem("convirtiendo…"))
                primero = self.tabla.item(fila, 0)
                if primero is not None:
                    self.tabla.scrollToItem(primero)
                break

    @Slot(object)
    def _al_terminar_uno(self, resultado: Any) -> None:
        self.resultados[resultado.pdf.name] = resultado
        if resultado.bien:
            coste = (
                f"{resultado.coste:.2f} $".replace(".", ",")
                if (resultado.coste or 0) >= 0.01
                else "<0,01 $"
            )
            self._poner_estado(
                resultado.pdf,
                "✓ " + (resultado.salida.name if resultado.salida else ""),
                diapositivas=str(resultado.diapositivas),
                coste=coste,
                tiempo=f"{resultado.segundos:.0f} s",
                salida=str(resultado.salida) if resultado.salida else "",
            )
        else:
            # El motivo entero al tooltip: en la celda se corta, y es justo lo
            # que hace falta leer para saber qué le pasa a ese fichero.
            self._poner_estado(
                resultado.pdf, f"⚠ {resultado.error}", salida=resultado.error, aviso=True
            )
        self.barra.setValue(self.barra.value() + 1)
        self._actualizar_estado()

    @Slot(list)
    def _al_terminar_todo(self, _resultados: list) -> None:
        for ruta in self.rutas:
            fila = self._fila(ruta)
            celda = self.tabla.item(fila, 1) if fila is not None else None
            if celda is not None and celda.text() in (ESPERANDO, "convirtiendo…"):
                celda.setText("sin convertir (parado)")

    @Slot(str)
    def _al_fallar(self, mensaje: str) -> None:
        self.estado.setText(f"No he podido convertir la carpeta: {mensaje}")
        estilo.pintar(self.estado, estilo.color("error", self))

    @Slot()
    def _al_acabar_hilo(self) -> None:
        if self.hilo is not None:
            self.hilo.deleteLater()
        self.hilo = None
        self.trabajador = None
        self.barra.setVisible(False)
        self.boton_convertir.setText("Convertir")
        self.boton_convertir.setEnabled(True)
        self.boton_cerrar.setEnabled(True)
        self.casilla_recursivo.setEnabled(True)
        self.casilla_lote.setEnabled(True)
        self._bloquear_seleccion(False)
        self.boton_fallidos.setEnabled(
            any(not r.bien for r in self.resultados.values())
        )
        self._actualizar_estado()

    # ── Tabla ───────────────────────────────────────────────────────────────

    def _fila(self, ruta: Path) -> int | None:
        for fila, suya in enumerate(self.rutas):
            if suya == ruta:
                return fila
        return None

    def _poner_estado(
        self,
        ruta: Path,
        estado: str,
        diapositivas: str = "",
        coste: str = "",
        tiempo: str = "",
        salida: str = "",
        aviso: bool = False,
        limpiar: bool = False,
    ) -> None:
        fila = self._fila(ruta)
        if fila is None:
            return
        celda = QTableWidgetItem(estado)
        if aviso:
            celda.setForeground(estilo.color("aviso", self))
        if salida:
            celda.setToolTip(salida)
        self.tabla.setItem(fila, 1, celda)
        for columna, texto in ((2, diapositivas), (3, coste), (4, tiempo)):
            valor = QTableWidgetItem("" if limpiar else texto)
            valor.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tabla.setItem(fila, columna, valor)

    def abrir_carpeta_salida(self) -> None:
        """Abre en el Finder la carpeta donde quedó la presentación elegida."""
        fila = self.tabla.currentRow()
        if not 0 <= fila < len(self.rutas):
            return
        resultado = self.resultados.get(self.rutas[fila].name)
        if resultado is None or not resultado.bien or resultado.salida is None:
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(resultado.salida).parent)))

    def closeEvent(self, evento) -> None:  # noqa: N802 - nombre de Qt
        if self.hilo is not None:
            self._parar()
            self.hilo.quit()
            self.hilo.wait(30000)
        super().closeEvent(evento)
