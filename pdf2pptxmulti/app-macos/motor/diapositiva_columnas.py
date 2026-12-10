"""
Módulo `diapositiva_columnas` del motor de PDF2PPTXMulti: diapositiva a dos columnas.
"""

from __future__ import annotations

import math

from .constructor_dibujo import Lienzo
from .datos import (
    Diapositiva,
)
from .terceros import (
    MSO_ANCHOR,
    PP_ALIGN,
)
from .utiles import (
    aclarar,
)


class ColumnasMixin(Lienzo):
    """Los puntos repartidos en dos columnas."""

    def dos_columnas(self, diapositiva: Diapositiva) -> None:
        """Comparación en dos columnas (encabezados en «subtitulo», separados por |)."""
        self.numero += 1
        slide = self._lienzo(titulo=True)
        y = self._titulo(slide, diapositiva.titulo, kicker=diapositiva.seccion)
        alto_banda = self._banda(slide, diapositiva.remate)
        alto_cuerpo = self.alto - y - 0.75 - alto_banda
        ancho = (self.ancho - 2 * self.margen - 0.5) / 2
        encabezados = [h.strip() for h in diapositiva.subtitulo.split("|")] if diapositiva.subtitulo else []
        solido = self.p.estilo("encabezado_columna") == "solido"

        izquierda = [p for p in diapositiva.puntos if p.columna == 0]
        derecha = [p for p in diapositiva.puntos if p.columna == 1]
        if not derecha:
            # El modelo no ha repartido los puntos: los dividimos por la mitad.
            mitad = math.ceil(len(izquierda) / 2)
            izquierda, derecha = izquierda[:mitad], izquierda[mitad:]

        for columna, puntos in enumerate((izquierda, derecha)):
            if not puntos:
                continue
            x = self.margen + columna * (ancho + 0.5)
            if self.p.estilo("tarjetas_columnas"):
                self._rectangulo(slide, x, y, ancho, alto_cuerpo, self.p.color("tarjeta"))
            relleno = 0.22 if self.p.estilo("tarjetas_columnas") else 0.0
            desplazamiento = relleno
            if columna < len(encabezados) and encabezados[columna]:
                self._rectangulo(
                    slide,
                    x + relleno,
                    y + relleno,
                    ancho - 2 * relleno,
                    0.46,
                    self.p.color("acento") if solido else aclarar(self.p.color("principal"), 0.88),
                )
                marco_h = self._caja(
                    slide, x + relleno + 0.16, y + relleno + 0.06, ancho - 2 * relleno - 0.32, 0.34,
                    anclaje=MSO_ANCHOR.MIDDLE,
                )
                self._escribir(
                    marco_h.paragraphs[0],
                    encabezados[columna],
                    tamano=14,
                    color="FFFFFF" if solido else self.p.color("principal"),
                    fuente=self.p.fuente("titulos"),
                    negrita=True,
                    alineacion=PP_ALIGN.CENTER if solido else PP_ALIGN.LEFT,
                )
                desplazamiento = relleno + 0.66
            marco = self._caja(
                slide,
                x + relleno,
                y + desplazamiento,
                ancho - 2 * relleno,
                alto_cuerpo - desplazamiento - relleno,
            )
            self._cuerpo(marco, puntos, ancho - 2 * relleno, alto_cuerpo - desplazamiento - relleno)
        self._pie(slide)
        self._notas(slide, diapositiva.notas)
