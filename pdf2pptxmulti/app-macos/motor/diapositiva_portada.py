"""
Módulo `diapositiva_portada` del motor de PDF2PPTXMulti: portada, índice y cierre.
"""

from __future__ import annotations

import math
from datetime import date
from collections.abc import Sequence

from .configuracion import (
    AUTORIA,
)
from .constructor_dibujo import Lienzo
from .datos import (
    Guion,
    Punto,
)


class PortadaMixin(Lienzo):
    """Las diapositivas de apertura y de cierre de la presentación."""

    def portada(self, guion: Guion) -> None:
        """Portada: banda o fondo de color, título, subtítulo y autoría."""
        oscura = bool(self.p.estilo("portada_oscura"))
        slide = self._lienzo(self.p.color("principal") if oscura else None, titulo=True)

        if oscura:
            x = self.margen + 0.2
            color_titulo, color_sub = "FFFFFF", self.p.color("sobre_oscuro")
            color_autor, color_dato = "FFFFFF", self.p.color("sobre_oscuro")
            self._rectangulo(slide, 0, self.alto - 0.14, self.ancho, 0.14, self.p.color("acento"))
        else:
            self._rectangulo(slide, 0, 0, 0.42, self.alto, self.p.color("principal"))
            self._rectangulo(slide, 0.42, 0, 0.1, self.alto, self.p.color("acento"))
            x = 1.25
            color_titulo, color_sub = self.p.color("principal"), self.p.color("texto_suave")
            color_autor, color_dato = self.p.color("texto"), self.p.color("texto_suave")

        ancho = self.ancho - x - self.margen
        if self.p.datos.get("asignatura"):
            marco_kicker = self._caja(slide, x, 1.5, ancho, 0.35)
            self._escribir(
                marco_kicker.paragraphs[0],
                str(self.p.datos["asignatura"]).upper(),
                tamano=self.p.tam("kicker") + 2,
                color=self.p.color("sobre_oscuro") if oscura else self.p.color("acento"),
                fuente=self.p.fuente("titulos"),
                negrita=True,
            )

        marco = self._marco_titulo(slide, x, 2.1, ancho, 2.4)
        base = self.p.tam("titulo_portada")
        self._escribir(
            marco.paragraphs[0],
            guion.titulo,
            tamano=base if len(guion.titulo) <= 55 else max(24, base - 8),
            color=color_titulo,
            fuente=self.p.fuente("titulos"),
            negrita=True,
            interlineado=0.95,
        )
        if guion.subtitulo:
            self._escribir(
                marco.add_paragraph(),
                guion.subtitulo,
                tamano=self.p.tam("subtitulo_portada"),
                color=color_sub,
                fuente=self.p.fuente("cuerpo"),
                espacio_antes=16,
                interlineado=1.1,
            )

        marco_autor = self._caja(slide, x, self.alto - 2.0, ancho, 1.3)
        for i, linea in enumerate((AUTORIA["nombre"], AUTORIA["departamento"], AUTORIA["email"])):
            parrafo = marco_autor.paragraphs[0] if i == 0 else marco_autor.add_paragraph()
            self._escribir(
                parrafo,
                linea,
                tamano=12 if i else 13,
                color=color_autor if i == 0 else color_dato,
                fuente=self.p.fuente("cuerpo"),
                negrita=i == 0,
                espacio_antes=0 if i == 0 else 2,
            )

        marco_pie = self._caja(slide, x, self.alto - 0.62, ancho, 0.35)
        origen = f" · a partir de {guion.origen}" if guion.origen else ""
        self._escribir(
            marco_pie.paragraphs[0],
            f"{date.today():%d/%m/%Y} · {AUTORIA['leyenda']}{origen}",
            tamano=self.p.tam("pie"),
            color=color_dato,
            fuente=self.p.fuente("cuerpo"),
        )

    def indice(self, entradas: Sequence[str]) -> None:
        """Índice numerado, en una o dos columnas según cuántas entradas haya."""
        if not entradas:
            return
        self.numero += 1
        slide = self._lienzo(titulo=True)
        y = self._titulo(slide, "Contenido", kicker="índice")
        dos_columnas = len(entradas) > 5
        ancho = (self.ancho - 2 * self.margen - 0.6) / 2 if dos_columnas else self.ancho - 2 * self.margen
        mitad = math.ceil(len(entradas) / 2) if dos_columnas else len(entradas)

        for columna, trozo in enumerate((entradas[:mitad], entradas[mitad:])):
            if not trozo:
                continue
            x = self.margen + columna * (ancho + 0.6)
            marco = self._caja(slide, x, y, ancho, self.alto - y - 0.8)
            for i, entrada in enumerate(trozo):
                parrafo = marco.paragraphs[0] if i == 0 else marco.add_paragraph()
                self._escribir(
                    parrafo,
                    f"{columna * mitad + i + 1}.  {entrada}",
                    tamano=18 if len(entradas) <= 6 else 16,
                    color=self.p.color("texto"),
                    fuente=self.p.fuente("cuerpo"),
                    espacio_antes=0 if i == 0 else 12,
                    interlineado=1.05,
                )
                self._sangrar(parrafo, 0.0, colgante=0.34)
        self._pie(slide)

    def cierre(self, titulo: str, puntos: Sequence[str]) -> None:
        """Diapositiva final con las ideas para recordar y la leyenda de autoría."""
        if not puntos:
            return
        self.numero += 1
        oscuro = bool(self.p.estilo("cierre_oscuro"))
        slide = self._lienzo(self.p.color("principal") if oscuro else None, titulo=True)

        if oscuro:
            self._rectangulo(slide, 0, self.alto - 0.14, self.ancho, 0.14, self.p.color("acento"))
            y = 1.1
            marco_t = self._marco_titulo(slide, self.margen, y, self.ancho - 2 * self.margen, 1.0)
            self._escribir(
                marco_t.paragraphs[0],
                titulo,
                tamano=self.p.tam("titulo"),
                color="FFFFFF",
                fuente=self.p.fuente("titulos"),
                negrita=True,
            )
            y += 1.15
        else:
            y = self._titulo(slide, titulo)

        marco = self._caja(slide, self.margen, y, self.ancho - 2 * self.margen, self.alto - y - 1.3)
        self._cuerpo(
            marco, [Punto(texto=p) for p in puntos], self.ancho - 2 * self.margen,
            self.alto - y - 1.3, oscuro=oscuro,
        )

        marco_pie = self._caja(slide, self.margen, self.alto - 1.15, self.ancho - 2 * self.margen, 0.5)
        self._escribir(
            marco_pie.paragraphs[0],
            f"{AUTORIA['nombre']} · {AUTORIA['email']}",
            tamano=12,
            color="FFFFFF" if oscuro else self.p.color("texto"),
            fuente=self.p.fuente("cuerpo"),
            negrita=True,
        )
        self._escribir(
            marco_pie.add_paragraph(),
            AUTORIA["leyenda"],
            tamano=10,
            color=self.p.color("sobre_oscuro") if oscuro else self.p.color("texto_suave"),
            fuente=self.p.fuente("cuerpo"),
            cursiva=True,
            espacio_antes=3,
        )
        self._pie(slide, oscuro=oscuro)
