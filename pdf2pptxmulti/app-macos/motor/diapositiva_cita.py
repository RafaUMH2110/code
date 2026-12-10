"""
Módulo `diapositiva_cita` del motor de PDF2PPTXMulti: diapositiva de cita.
"""

from __future__ import annotations

from .constructor_dibujo import Lienzo
from .datos import (
    Diapositiva,
)
from .terceros import (
    MSO_ANCHOR,
)


class CitaMixin(Lienzo):
    """Una cita destacada, con su autor."""

    def cita(self, diapositiva: Diapositiva) -> None:
        """Idea o definición destacada, centrada sobre un panel de color."""
        self.numero += 1
        slide = self._lienzo(self.p.color("tarjeta"))
        self._rectangulo(slide, self.margen, 2.1, 0.075, 3.0, self.p.color("acento"))

        texto = diapositiva.puntos[0].texto if diapositiva.puntos else diapositiva.titulo
        x = self.margen + 0.5
        marco = self._caja(slide, x, 2.1, self.ancho - x - self.margen, 3.0, anclaje=MSO_ANCHOR.MIDDLE)
        if diapositiva.titulo and diapositiva.puntos:
            self._escribir(
                marco.paragraphs[0],
                diapositiva.titulo.upper(),
                tamano=self.p.tam("kicker") + 2,
                color=self.p.color("acento"),
                fuente=self.p.fuente("titulos"),
                negrita=True,
                espacio_despues=10,
            )
            parrafo = marco.add_paragraph()
        else:
            parrafo = marco.paragraphs[0]
        base = self.p.tam("cita")
        self._escribir(
            parrafo,
            texto,
            tamano=base if len(texto) <= 120 else max(18, base - 6),
            color=self.p.color("principal"),
            fuente=self.p.fuente("titulos"),
            cursiva=True,
            interlineado=1.15,
        )
        if diapositiva.subtitulo:
            self._escribir(
                marco.add_paragraph(),
                f"— {diapositiva.subtitulo}",
                tamano=13,
                color=self.p.color("texto_suave"),
                fuente=self.p.fuente("cuerpo"),
                espacio_antes=14,
            )
        self._pie(slide)
        self._notas(slide, diapositiva.notas)
