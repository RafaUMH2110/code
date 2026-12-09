"""
Módulo `diapositiva_seccion` del motor de PDF2PPTXGraph: diapositiva de sección.
"""

from __future__ import annotations

from .constructor_dibujo import Lienzo
from .datos import (
    Diapositiva,
)


class SeccionMixin(Lienzo):
    """Separador de bloque."""

    def seccion(self, diapositiva: Diapositiva, orden: int) -> None:
        """Separador de bloque: fondo de color, número grande y título."""
        self.numero += 1
        slide = self._lienzo(self.p.color("principal"), titulo=True)
        self._rectangulo(slide, 0, self.alto - 0.12, self.ancho, 0.12, self.p.color("acento"))

        marco_num = self._caja(slide, self.margen + 0.35, 2.35, 2.0, 1.2)
        self._escribir(
            marco_num.paragraphs[0],
            f"{orden:02d}",
            tamano=56,
            color=self.p.color("sobre_oscuro"),
            fuente=self.p.fuente("titulos"),
            negrita=True,
        )
        marco = self._marco_titulo(slide, self.margen + 0.45, 3.55, self.ancho - 2 * self.margen - 0.9, 1.6)
        self._escribir(
            marco.paragraphs[0],
            diapositiva.titulo,
            tamano=34 if len(diapositiva.titulo) <= 55 else 28,
            color="FFFFFF",
            fuente=self.p.fuente("titulos"),
            negrita=True,
            interlineado=1.0,
        )
        if diapositiva.subtitulo:
            self._escribir(
                marco.add_paragraph(),
                diapositiva.subtitulo,
                tamano=15,
                color=self.p.color("texto_sobre_oscuro"),
                fuente=self.p.fuente("cuerpo"),
                espacio_antes=12,
            )
        self._notas(slide, diapositiva.notas)
