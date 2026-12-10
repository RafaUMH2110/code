"""
Estado visible: tema, línea de estado con su reloj y datos del PDF.

Se mezcla en `Ventana` (ventana.py); todos los métodos usan `self` de la ventana.
"""

from __future__ import annotations

import html
import time

from PySide6.QtCore import QEvent, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QSystemTrayIcon,
)

import ajustes as aj
from motor import catalogo
import estilo


class EstadoMixin:
    """Estado visible: tema, línea de estado con su reloj y datos del PDF."""

    _ultimo_estado: tuple[str, str] = ("Listo", "atenuado")
    _ultima_info: tuple[str, str] = ("Ningún PDF elegido todavía.", "atenuado")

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

    def _notificar(self, titulo: str, mensaje: str) -> None:
        """
        Avisa de que ha terminado algo si no se está mirando la ventana.

        Una conversión tarda minutos y la ventana suele estar detrás de otra. Si
        la ventana está al frente no hace falta avisar de nada.
        """
        if not self.ajustes.obtener("avisar_al_terminar") or self.isActiveWindow():
            return
        self._mostrar_notificacion(titulo, mensaje)

    def _mostrar_notificacion(self, titulo: str, mensaje: str) -> None:
        """Rebote del icono en el Dock y notificación del sistema (si hay)."""
        QApplication.alert(self, 0)  # en macOS, hace botar el icono hasta que se vuelve a la app
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        # El icono de la barra de menús solo existe mientras dura el aviso.
        bandeja = QSystemTrayIcon(self.windowIcon(), self)
        bandeja.messageClicked.connect(self._traer_al_frente)
        bandeja.show()
        bandeja.showMessage(titulo, mensaje, QSystemTrayIcon.MessageIcon.Information, 8000)
        QTimer.singleShot(12_000, bandeja.deleteLater)
        self._bandeja = bandeja

    def _traer_al_frente(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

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

    def _actualizar_estado_clave(self) -> None:
        proveedor = self._proveedor_actual()
        clave, ficha = aj.clave_elegida(self.carpeta_app, self._clave_elegida(), proveedor)
        self.fila_sin_clave.setVisible(not clave)
        if not clave:
            self.aviso_sin_clave.setText(
                f"✖ Falta la clave de API de {catalogo.nombre_proveedor(proveedor)}."
            )
            estilo.pintar(self.aviso_sin_clave, estilo.color("error", self))
        if clave and ficha is not None:
            # Solo el nombre: es lo que identifica la clave de un vistazo. De
            # dónde sale, en el tooltip. Nunca se enseña el final de la clave.
            self.etiqueta_clave.setText(f"Clave API: {ficha.etiqueta}")
            self.etiqueta_clave.setToolTip(
                f"{aj.nombre_visible(ficha.nombre)}\nEstá en {ficha.origen}\n"
                "La cuenta que paga la conversión. Se elige en «Modelo → Clave»."
            )
            estilo.atenuar(self.etiqueta_clave)
        else:
            self.etiqueta_clave.setText(
                f"Sin clave de {catalogo.nombre_proveedor(proveedor)} · Archivo → Preferencias"
            )
            self.etiqueta_clave.setToolTip("")
            estilo.pintar(self.etiqueta_clave, estilo.color("aviso", self))
