"""
Módulo `diapositiva_codigo_tabla` del motor de PDF2PPTXMulti: contenido con listado de código
o con tabla.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from .configuracion import (
    FUENTE_CODIGO,
)
from .constructor_dibujo import Lienzo
from .datos import (
    Diapositiva,
    Punto,
)
from .idioma import (
    colorear,
)
from .terceros import (
    MSO_ANCHOR,
    Inches,
    Pt,
)
from .utiles import (
    luminancia,
    rgb,
)


class CodigoTablaMixin(Lienzo):
    """Cuerpo de una diapositiva de contenido cuando lleva código o una tabla."""

    def _texto_sobre(self, slide, puntos: Sequence[Punto], y: float, alto: float) -> tuple[float, float]:
        """Puntos breves encima de un bloque. Devuelve dónde empieza este y su alto."""
        if not puntos:
            return y, alto
        ancho = self.ancho - 2 * self.margen
        tamano = min(18, self.p.tam("cuerpo"))
        alto_texto = min(alto * 0.4, self._alto_texto(puntos, ancho, tamano) + 0.05)
        marco = self._marco_cuerpo(slide, self.margen, y, ancho, alto_texto)
        tamano = min(tamano, self._tamano_cuerpo(puntos, ancho, alto_texto / 0.94))
        self._cuerpo(marco, puntos, ancho, alto_texto, tamano=tamano)
        return y + alto_texto + 0.15, alto - alto_texto - 0.15

    def _con_codigo(self, slide, diapositiva: Diapositiva, y: float, alto: float) -> None:
        """Panel con el listado; los puntos, al lado si el código es estrecho."""
        ancho = self.ancho - 2 * self.margen
        lineas = diapositiva.codigo.split("\n")
        largo = max(map(len, lineas))
        x = self.margen
        if len(diapositiva.puntos) >= 2 and largo <= 52 and len(lineas) >= 7:
            ancho_texto = ancho * 0.36
            marco = self._caja(slide, x, y, ancho_texto, alto)
            self._cuerpo(
                marco, diapositiva.puntos, ancho_texto, alto,
                tamano=min(self.p.tam("cuerpo"), self._tamano_cuerpo(diapositiva.puntos, ancho_texto, alto)),
            )
            x, ancho = x + ancho_texto + 0.3, ancho - ancho_texto - 0.3
        else:
            y, alto = self._texto_sobre(slide, diapositiva.puntos, y, alto)

        # Una letra monoespaciada mide unos 0,6 de ancho y 1,2 de alto por punto.
        cabe_ancho = (ancho - 0.4) * 72 / (max(1, largo) * 0.6)
        cabe_alto = (alto - 0.3) * 72 / (len(lineas) * 1.2)
        tamano = int(max(9.0, min(22.0, cabe_ancho, cabe_alto)))
        alto = min(alto, len(lineas) * tamano * 1.2 / 72 + 0.4)

        fondo = self.p.color("tarjeta")
        self._rectangulo(slide, x, y, ancho, alto, fondo)
        self._rectangulo(slide, x, y, 0.06, alto, self.p.color("acento"))
        marco = self._caja(slide, x + 0.22, y + 0.15, ancho - 0.34, alto - 0.3)
        claro = luminancia(fondo) >= 0.5
        colores = {
            "": self.p.color("texto"),
            "clave": "0B5CAD" if claro else "7CC0FF",
            "cadena": "9A3412" if claro else "F4B183",
            "comentario": "2F7D32" if claro else "93C98E",
            "numero": "6D28D9" if claro else "C4A7FF",
        }
        fuente = str(self.p.datos.get("tipografia", {}).get("codigo") or FUENTE_CODIGO)
        for i, linea in enumerate(lineas):
            parrafo = marco.paragraphs[0] if i == 0 else marco.add_paragraph()
            parrafo.line_spacing = 1.0
            for texto, clase in colorear(linea, diapositiva.lenguaje):
                tramo = parrafo.add_run()
                tramo.text = texto
                tramo.font.size = Pt(tamano)
                tramo.font.name = fuente
                tramo.font.color.rgb = rgb(colores[clase])
                tramo.font._rPr.set("noProof", "1")  # sin subrayados del corrector
            if not linea:
                parrafo.font.size = Pt(tamano)

    def _con_tabla(self, slide, diapositiva: Diapositiva, y: float, alto: float) -> None:
        """Tabla de PowerPoint, editable, con la cabecera destacada."""
        y, alto = self._texto_sobre(slide, diapositiva.puntos, y, alto)
        filas = diapositiva.tabla
        columnas = len(filas[0])
        ancho = self.ancho - 2 * self.margen
        pesos = [min(40, max(5, max(len(f[c]) for f in filas))) for c in range(columnas)]
        anchos = [ancho * p / sum(pesos) for p in pesos]

        def altos(tamano: int) -> list[float]:
            return [
                max(
                    math.ceil(max(1, len(c)) / max(3, int((w - 0.16) * 72 / (tamano * 0.52))))
                    for c, w in zip(fila, anchos, strict=True)
                )
                * tamano * 1.2 / 72 + 0.14
                for fila in filas
            ]

        tamano = next((s for s in range(20, 10, -1) if sum(altos(s)) <= alto), 10)
        por_fila = altos(tamano)
        # Una tabla corta gana altura de fila para no quedar como una tira.
        sobra = max(0.0, min(0.22, (alto * 0.8 - sum(por_fila)) / len(filas)))
        por_fila = [h + sobra for h in por_fila]
        forma = slide.shapes.add_table(
            len(filas), columnas, Inches(self.margen), Inches(y), Inches(ancho),
            Inches(min(alto, sum(por_fila))),
        )
        tabla = forma.table
        for c, w in enumerate(anchos):
            tabla.columns[c].width = Inches(w)
        for f, fila in enumerate(filas):
            tabla.rows[f].height = Inches(por_fila[f])
            fondo = (
                self.p.color("principal") if f == 0
                else self.p.color("tarjeta") if f % 2 == 0 else self.p.color("fondo")
            )
            tinta = (
                ("FFFFFF" if luminancia(fondo) < 0.55 else "1A1A1A") if f == 0 else self.p.color("texto")
            )
            for c, texto in enumerate(fila):
                celda = tabla.cell(f, c)
                celda.fill.solid()
                celda.fill.fore_color.rgb = rgb(fondo)
                celda.vertical_anchor = MSO_ANCHOR.MIDDLE
                celda.margin_left = celda.margin_right = Inches(0.08)
                celda.margin_top = celda.margin_bottom = Inches(0.04)
                celda.text_frame.word_wrap = True
                self._escribir(
                    celda.text_frame.paragraphs[0], texto, tamano=tamano, color=tinta,
                    fuente=self.p.fuente("cuerpo"), negrita=f == 0,
                )
