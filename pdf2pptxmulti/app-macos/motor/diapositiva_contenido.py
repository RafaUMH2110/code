"""
Módulo `diapositiva_contenido` del motor de PDF2PPTXMulti: diapositiva de contenido
(texto, con o sin figuras; delega en código y tabla).
"""

from __future__ import annotations

from collections.abc import Sequence

from .constructor_figuras import FigurasMixin, disposicion_de_figuras
from .datos import (
    Diapositiva,
)
from .diapositiva_codigo_tabla import CodigoTablaMixin
from .figuras_busqueda import (
    _proporcion,
)


class ContenidoMixin(FigurasMixin, CodigoTablaMixin):
    """Diapositiva de contenido: título, puntos y, si las hay, figuras."""

    def contenido(
        self, diapositiva: Diapositiva, figura: bytes | None = None, mas_figuras: Sequence[bytes] = ()
    ) -> None:
        """Título y, según lo que lleve, puntos, figura, código o tabla."""
        self.numero += 1
        slide = self._lienzo(titulo=True, cuerpo=bool(diapositiva.puntos))
        y = self._titulo(slide, diapositiva.titulo, diapositiva.subtitulo, diapositiva.seccion)
        alto_banda = self._banda(slide, diapositiva.remate)
        alto = self.alto - y - 0.75 - alto_banda
        if diapositiva.codigo:
            self._con_codigo(slide, diapositiva, y, alto)
        elif diapositiva.tabla:
            self._con_tabla(slide, diapositiva, y, alto)
        elif figura:
            self._con_figura(slide, diapositiva, figura, y, alto, mas_figuras)
        elif diapositiva.puntos:
            ancho = self.ancho - 2 * self.margen
            marco = self._marco_cuerpo(slide, self.margen, y, ancho, alto)
            self._cuerpo(marco, diapositiva.puntos, ancho, alto)
        self._pie(slide)
        self._notas(slide, diapositiva.notas)

    def _con_figura(
        self,
        slide,
        diapositiva: Diapositiva,
        figura: bytes,
        y: float,
        alto: float,
        mas_figuras: Sequence[bytes] = (),
    ) -> None:
        """
        Texto y figura(s) repartidos de modo que las figuras salgan lo más grandes posible.

        Se prueban dos disposiciones —texto a la izquierda con varias anchuras, o
        texto arriba y figuras debajo— sin dejar que la letra baje de 16 puntos.
        Con varias figuras, se ponen en fila o en columna, la que dé más tamaño.
        """
        ancho = self.ancho - 2 * self.margen
        puntos = diapositiva.puntos
        figuras = [figura, *mas_figuras]
        proporciones = [_proporcion(f) or 1.0 for f in figuras]
        if not puntos:
            self._insertar_figuras(
                slide, figuras, proporciones, self.margen, y, ancho, alto, diapositiva.pagina, diapositiva.titulo
            )
            return
        legible = min(16, self.p.tam("cuerpo"))

        def area(w: float, h: float) -> float:
            return disposicion_de_figuras(proporciones, w, h)[0]

        opciones: list[tuple[float, float, float]] = []  # (área, ancho texto, alto texto)
        for parte in (0.36, 0.44, 0.52, 0.60):
            ancho_texto = ancho * parte
            if self._alto_texto(puntos, ancho_texto, legible) <= alto:
                opciones.append((area(ancho - ancho_texto - 0.35, alto), ancho_texto, alto))
        alto_texto = self._alto_texto(puntos, ancho, legible) + 0.15
        if alto_texto <= alto * 0.55:
            opciones.append((area(ancho, alto - alto_texto - 0.15), ancho, alto_texto))
        _, ancho_texto, alto_texto = max(opciones, default=(0.0, ancho * 0.6, alto))

        marco = self._marco_cuerpo(slide, self.margen, y, ancho_texto, alto_texto)
        self._cuerpo(marco, puntos, ancho_texto, alto_texto)
        if ancho_texto >= ancho:
            self._insertar_figuras(
                slide, figuras, proporciones, self.margen, y + alto_texto + 0.15, ancho,
                alto - alto_texto - 0.15, diapositiva.pagina, diapositiva.titulo,
            )
        else:
            self._insertar_figuras(
                slide, figuras, proporciones, self.margen + ancho_texto + 0.35, y,
                ancho - ancho_texto - 0.35, alto, diapositiva.pagina, diapositiva.titulo,
            )
