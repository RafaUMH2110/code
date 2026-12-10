"""
Previsión de coste y tiempo, y los avisos de coste.

Se mezcla en `Ventana` (ventana.py); todos los métodos usan `self` de la ventana.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import (
    QMessageBox,
)

from motor import ErrorDeUso
from motor import pdf_a_pptx as nucleo


class PrevisionMixin:
    """Previsión de coste y tiempo, y los avisos de coste."""

    def _actualizar_prevision(self, *_) -> None:
        """Calcula, sin llamar a la API, lo que previsiblemente va a costar esto."""
        if self.casilla_desde_pptx.isChecked():
            self._avisos_coste = []
            self.boton_ajustar_maximo.setVisible(False)
            paginas = f"{self._info_pdf.paginas} página(s) · " if self._info_pdf else ""
            if self.casilla_ecuaciones.isChecked():
                self.prevision.setText(
                    f"{paginas}una diapositiva por página · la API solo se usa para leer las ecuaciones"
                )
            else:
                self.prevision.setText(f"{paginas}una diapositiva por página · sin API, sin coste")
            return
        if self._info_pdf is None:
            self.prevision.setText("")
            self.boton_ajustar_maximo.setVisible(False)
            return
        try:
            peticion = self._peticion_base()
        except ErrorDeUso:
            self.prevision.setText("")  # el rango de páginas no se entiende todavía
            return
        cfg = nucleo.Config(
            modelo=peticion.modelo,
            max_tokens=peticion.max_tokens,
            paginas=peticion.paginas,
            paginas_por_lote=peticion.paginas_por_lote,
            max_diapositivas=peticion.max_diapositivas,
            planificar=peticion.planificar,
        )
        try:
            modo = nucleo.decidir_modo(self._info_pdf, peticion.modo)
            estimacion = nucleo.estimar_tokens(cfg, self._info_pdf, modo)
        except ErrorDeUso:
            self.prevision.setText("")
            return

        coste = estimacion.escrito(cfg.modelo)
        texto = (
            f"Previsión: {estimacion.paginas} página(s) en {estimacion.lotes} lote(s) · "
            f"Modo «{estimacion.modo}»"
        )
        if coste:
            texto += f" · {coste}"
            barato = self._modelo_mas_barato(estimacion, cfg.modelo)
            if barato:
                texto += f" ({barato})"
            if peticion.servicio == "flex":
                texto += " · con Flex, la mitad"
        diapositivas = nucleo.prever_diapositivas(cfg, self._info_pdf, self._historial())
        texto += f" · {diapositivas.escrito()}"
        self._prevision_diapositivas = diapositivas
        self.boton_ajustar_maximo.setVisible(diapositivas.recortado)
        if diapositivas.recortado:
            self.boton_ajustar_maximo.setText(f"Subir el máximo a {diapositivas.sugerido}")
            texto += f" · ⚠ el máximo de {cfg.max_diapositivas} es bajo: el modelo condensará más"
        if peticion.ecuaciones_editables:
            texto += " · aparte, la lectura de las ecuaciones"
        duracion = self._duracion_prevista(estimacion.paginas, cfg.modelo)
        if duracion:
            texto += f" · {duracion} según tu historial"
        dolares = estimacion.coste(cfg.modelo)
        self._avisos_coste = self._calcular_avisos(
            None if dolares is None else dolares * nucleo.HORQUILLA[1]
        )
        if self._avisos_coste:
            texto += " · ⚠ " + " · ".join(self._avisos_coste)
        self.prevision.setText(texto)

    def ajustar_maximo(self) -> None:
        """Sube el máximo de diapositivas al que evita el recorte previsto."""
        previsto = getattr(self, "_prevision_diapositivas", None)
        if previsto is not None and previsto.sugerido:
            self.spin_diapositivas.setValue(min(previsto.sugerido, self.spin_diapositivas.maximum()))

    def _historial(self) -> list[Any]:
        """El historial, releído solo si el fichero ha cambiado."""
        try:
            marca = nucleo.ruta_historial().stat().st_mtime
        except OSError:
            return []
        if marca != self._cache_historial[0]:
            self._cache_historial = (marca, nucleo.leer_historial())
        return self._cache_historial[1]

    def _duracion_prevista(self, paginas: int, modelo: str) -> str:
        """
        «~2 min»: el ritmo de tus últimas conversiones por el nº de páginas.

        Usa la mediana de segundos por página (resiste a una conversión
        anormalmente lenta), con el mismo modelo si lo hay. Sin historial no
        se inventa nada.
        """
        validos = [a for a in self._historial() if a.segundos > 0 and a.paginas > 0]
        mismos = [a for a in validos if a.modelo == modelo]
        muestra = (mismos or validos)[-10:]
        if not muestra or paginas <= 0:
            return ""
        ritmos = sorted(a.segundos / a.paginas for a in muestra)
        mediana = ritmos[len(ritmos) // 2]
        return self._aproximado(mediana * paginas)

    def _calcular_avisos(self, prevision_alta: float | None) -> list[str]:
        """
        Los avisos de coste que saltan con esta previsión.

        Se compara el extremo alto de la horquilla: mejor avisar de más que
        enterarse después. Con un modelo sin tarifa no se puede decir nada.
        """
        if prevision_alta is None:
            return []
        avisos = []
        por_conversion = float(self.ajustes.obtener("aviso_coste"))
        if por_conversion > 0 and prevision_alta > por_conversion:
            avisos.append(f"pasa de tu aviso de {self._dolares(por_conversion)} por conversión")
        tope_mes = float(self.ajustes.obtener("aviso_coste_mes"))
        if tope_mes > 0:
            _, gastado, _ = nucleo.resumen_de_mes(self._historial())
            if gastado + prevision_alta > tope_mes:
                avisos.append(
                    f"con lo de este mes ({self._dolares(gastado)}) pasaría de {self._dolares(tope_mes)}"
                )
        return avisos

    @staticmethod
    def _dolares(cifra: float) -> str:
        return f"{cifra:.2f} $".replace(".", ",")

    def _confirmar_coste(self) -> bool:
        """Si la previsión pasa de un aviso, pide confirmación antes de gastar."""
        if not self._avisos_coste:
            return True
        respuesta = QMessageBox.question(
            self,
            "Coste previsto",
            "Esta conversión " + " y ".join(self._avisos_coste) + ".\n\n"
            "Es una previsión, no un presupuesto. ¿Continúo?\n"
            "(Los avisos se cambian en Preferencias → Valores.)",
        )
        return respuesta == QMessageBox.StandardButton.Yes

    @staticmethod
    def _modelo_mas_barato(estimacion: Any, modelo: str) -> str:
        """«con haiku, ~0,03 $»: el mismo trabajo con el modelo más barato."""
        costes = nucleo.comparar_modelos(estimacion, modelo)
        if not costes or costes[0][0] == modelo:
            return ""
        nombre, dolares = costes[0]
        corto = nombre.removeprefix("claude-")
        if dolares < 0.01:
            return f"con {corto}, menos de 0,01 $"
        cifra = f"{dolares:.2f} $".replace(".", ",")
        return f"con {corto}, ~{cifra}"
