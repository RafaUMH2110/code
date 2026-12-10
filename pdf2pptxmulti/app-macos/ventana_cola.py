"""
Convertir una carpeta: lanzar la cola desde la ventana principal y seguirla.

La ventana de la cola (`cola.DialogoCola`) solo prepara y se cierra. A partir de
ahí esto se comporta como una conversión suelta:

- la actividad y una barra de progreso van a la izquierda de la barra de estado;
- lo que cuenta el motor, y el resumen final, van al registro de la derecha;
- el hilo es `self.hilo`, así que «Cancelar», `_ocupado()` y el cierre de la
  ventana ya lo conocen sin saber nada de colas.

Se mezcla en `Ventana` (ventana.py); todos los métodos usan `self` de la ventana.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from PySide6.QtCore import QThread, Slot
from motor import catalogo
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMessageBox, QProgressBar, QSizePolicy, QWidget

from cola import TrabajadorCola
from motor import pdf_a_pptx as nucleo
from ventana_comun import en_hilo_principal


class ColaMixin:
    """Lanzar una cola de PDF, seguirla por señales y recoger cómo ha ido."""

    _cola_peticion: Any = None  # la petición de la última cola, para repetirla igual
    _cola_carpeta: Path | None = None
    _cola_decisiones: dict[Path, tuple[set[int], dict[int, int]]] = {}  # figuras por PDF
    _cola_rutas: tuple[Path, ...] = ()  # los PDF de la cola en curso (o la última)
    _cola_por_repetir: tuple[Path, ...] = ()  # los que no salieron de la última
    _cola_montando: bool = False  # en modo lote: ya se avanza fichero a fichero
    _cola_resultados: dict[Path, Any]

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

    # ── Arranque ────────────────────────────────────────────────────────────

    def _avisar_sin_clave(self) -> None:
        """Sin clave no se convierte: ofrece abrir las preferencias para ponerla."""
        if (
            QMessageBox.question(
                self,
                "Sin clave de API",
                f"No hay ninguna clave de {catalogo.nombre_proveedor(self._proveedor_actual())} "
                "configurada, así que no se puede convertir con el modelo elegido.\n\n"
                "¿Abro las preferencias para ponerla?",
            )
            == QMessageBox.StandardButton.Yes
        ):
            self.preferencias()

    def _arrancar_cola(
        self,
        peticion: Any,
        rutas: list[Path] | tuple[Path, ...],
        carpeta: Path,
        decisiones: dict[Path, tuple[set[int], dict[int, int]]] | None = None,
    ) -> None:
        """Monta el hilo de la cola, conecta las señales y pone la interfaz en marcha."""
        if self._ocupado():
            return
        pendientes = list(rutas)
        self._guardar_valores()
        self._cola_peticion = peticion
        self._cola_carpeta = carpeta
        self._cola_decisiones = decisiones or {}
        self._cola_rutas = tuple(pendientes)
        self._cola_resultados = {}
        self._cola_montando = False
        self.accion_repetir_carpeta.setEnabled(False)

        self.registro.clear()
        self.accion_ver_registro.setChecked(True)  # al empezar, el registro se ve
        self._acumulado = 0.0
        self._avance = None
        self._avisos_conversion = []
        self.tarjeta.setVisible(False)
        self.ultima_salida = None
        self.boton_abrir.setEnabled(False)
        self.boton_finder.setEnabled(False)
        self.boton_diapositivas.setEnabled(False)
        self.vista_resultado = None
        self._t_inicio = time.monotonic()
        self._reloj.start()
        self._bloquear(True)

        # Un mensaje temporal tapa los widgets de la izquierda de la barra de estado.
        self.statusBar().clearMessage()
        self.barra_cola.setRange(0, len(pendientes))
        self.barra_cola.setValue(0)
        self.barra_cola.setVisible(True)
        por_lotes = bool(peticion.modo_lote)
        self._poner_actividad_cola(
            f"Enviando por lotes «{carpeta.name}»…" if por_lotes else f"Preparando «{carpeta.name}»…"
        )
        self._poner_estado(f"Carpeta «{carpeta.name}»: {len(pendientes)} PDF", "acento")

        self._marcar("Inicio")
        self._al_registrar(f"PDF2PPTXMulti {nucleo.VERSION}")
        self._al_registrar(
            f"Carpeta «{carpeta.name}»: {len(pendientes)} PDF"
            + (" · por lotes (la mitad de precio)" if por_lotes else "")
        )

        self.hilo = QThread(self)
        trabajador = TrabajadorCola(peticion, pendientes, carpeta, self._cola_decisiones)
        self.trabajador = trabajador
        trabajador.moveToThread(self.hilo)
        self.hilo.started.connect(trabajador.ejecutar)
        # Las ranuras están en una mezcla, no en un QObject: se fuerza el hilo
        # principal (ver ventana_comun._Despachador).
        en_hilo_principal(trabajador.registro, self._al_registrar)
        en_hilo_principal(trabajador.progreso, self._al_avanzar_cola)
        en_hilo_principal(trabajador.actividad, self._al_actividad_cola)
        en_hilo_principal(trabajador.listo, self._al_acabar_pdf_cola)
        en_hilo_principal(trabajador.terminado, self._al_terminar_cola)
        en_hilo_principal(trabajador.detenido, self._al_detener_cola)
        en_hilo_principal(trabajador.parado_por_coste, self._al_parar_cola_por_coste)
        en_hilo_principal(trabajador.fallo, self._al_fallar_cola)
        for senal in (
            trabajador.terminado,
            trabajador.detenido,
            trabajador.parado_por_coste,
            trabajador.fallo,
        ):
            senal.connect(self.hilo.quit)
        en_hilo_principal(self.hilo.finished, self._al_acabar_hilo)
        self.hilo.start()

    def repetir_carpeta(self) -> None:
        """Vuelve a intentar los PDF de la última carpeta que no salieron, con los mismos parámetros."""
        if self._ocupado() or not self._cola_por_repetir or self._cola_carpeta is None:
            return
        self._arrancar_cola(
            self._cola_peticion, self._cola_por_repetir, self._cola_carpeta, self._cola_decisiones
        )

    # ── La barra de estado ──────────────────────────────────────────────────

    def _poner_actividad_cola(self, texto: str) -> None:
        self.actividad_cola.setText(texto)
        self.actividad_cola.setToolTip(texto)
        self.actividad_cola.setVisible(True)

    def _cerrar_cola(self) -> str:
        """Quita la barra de estado, para el reloj y devuelve el tiempo total."""
        total = self._parar_reloj()
        self.barra_cola.setVisible(False)
        self.actividad_cola.setVisible(False)
        self.actividad_cola.clear()
        return total

    def _preparar_repeticion(self) -> None:
        """Deja anotado qué PDF no salieron y activa (o no) «Repetir…» del menú."""
        buenos = {pdf for pdf, resultado in self._cola_resultados.items() if resultado.bien}
        self._cola_por_repetir = tuple(pdf for pdf in self._cola_rutas if pdf not in buenos)
        self.accion_repetir_carpeta.setEnabled(bool(self._cola_por_repetir))

    # ── Señales del trabajador ──────────────────────────────────────────────

    @Slot(int, int, str)
    def _al_avanzar_cola(self, numero: int, total: int, nombre: str) -> None:
        self._cola_montando = True
        self.barra_cola.setRange(0, total)
        self.barra_cola.setValue(numero - 1)
        self._avance = (numero - 1, total)
        verbo = "Montando" if self._cola_peticion.modo_lote else "Convirtiendo"
        self._poner_actividad_cola(f"{verbo} {numero} de {total} · {nombre}")
        self._poner_estado(f"{verbo} {numero} de {total} · {nombre}", "acento")

    @Slot(str)
    def _al_actividad_cola(self, texto: str) -> None:
        """En modo lote, lo que va contando el envío mientras no hay fichero en curso."""
        if self._cola_montando:
            return
        self._poner_actividad_cola(texto)
        self._poner_estado(texto, "acento")

    @Slot(object)
    def _al_acabar_pdf_cola(self, resultado: Any) -> None:
        self._cola_resultados[resultado.pdf] = resultado
        hechos = len(self._cola_resultados)
        self.barra_cola.setValue(hechos)
        self._avance = (hechos, len(self._cola_rutas))
        if resultado.bien and resultado.salida is not None:
            # Lo último que salió, a un clic: «Abrir» y «Mostrar en el Finder».
            self.ultima_salida = Path(resultado.salida)
            self.boton_abrir.setEnabled(True)
            self.boton_finder.setEnabled(True)

    @Slot(list)
    def _al_terminar_cola(self, resultados: list) -> None:
        total = self._cerrar_cola()
        self._preparar_repeticion()
        bien = sum(1 for r in resultados if r.bien)
        mal = len(resultados) - bien
        resumen = nucleo.resumen_de_carpeta(resultados)
        self._al_registrar("")
        self._marcar("Fin", total)
        self._al_registrar(("⚠ " if mal else "✓ ") + f"{resumen} · {total}")
        gasto = sum(r.coste or 0.0 for r in resultados if r.bien)
        self._sumar_gasto(gasto)
        if gasto:
            cifra = f"{gasto:.2f}".replace(".", ",") if gasto >= 0.01 else "menos de 0,01"
            self._al_registrar(f"Coste aproximado de la carpeta: {cifra} $")
        if mal:
            self._al_registrar(
                "  Para volver a intentar solo los que no salieron: "
                "Archivo → Repetir los de la carpeta que no salieron."
            )
        self._poner_estado(
            f"Carpeta convertida · {bien} de {len(resultados)} · tiempo total {total}",
            "aviso" if mal else "exito",
        )
        self._notificar("Carpeta convertida", resumen[:140])

    @Slot()
    def _al_detener_cola(self) -> None:
        total = self._cerrar_cola()
        self._preparar_repeticion()
        hechos = sum(1 for r in self._cola_resultados.values() if r.bien)
        self._al_registrar("")
        self._marcar("Fin", total)
        self._al_registrar(
            f"■ Cancelado. Se conservan los {hechos} de {len(self._cola_rutas)} que ya estaban convertidos."
        )
        self._poner_estado(f"Cancelado · tiempo total {total}", "aviso")

    @Slot(str)
    def _al_parar_cola_por_coste(self, motivo: str) -> None:
        """Parada por el tope de coste: se explica y se deja claro que lo hecho no se pierde."""
        total = self._cerrar_cola()
        self._preparar_repeticion()
        self._al_registrar("")
        self._marcar("Fin", total)
        self._al_registrar(f"■ {motivo}")
        self._poner_estado(f"Parada por el tope de coste · tiempo total {total}", "aviso")
        self._notificar("Carpeta parada por el tope de coste", motivo[:140])

    @Slot(str)
    def _al_fallar_cola(self, mensaje: str) -> None:
        total = self._cerrar_cola()
        self._preparar_repeticion()
        self._al_registrar("")
        self._marcar("Fin", total)
        self._al_registrar(f"✖ {mensaje}")
        self._poner_estado(f"Ha fallado · tiempo total {total}", "error")
        self._notificar("La conversión de la carpeta ha fallado", mensaje[:140])
        QMessageBox.warning(self, "No he podido terminar", mensaje)
