"""
Módulo `copia_pptx` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import contextlib
import io
from pathlib import Path
from typing import Any
from collections.abc import Sequence

from .terceros import (  # noqa: F401
    MSO_ANCHOR,
    MSO_AUTO_SIZE,
    PP_ALIGN,
    Presentation,
    Pt,
    etree,
)

from . import cliente as _cliente
from . import utiles as _utiles
from .argumentos import (
    resolver_salida,
)
from .configuracion import (
    FUENTE_CODIGO,
    log,
)
from .datos import (
    Config,
    ErrorDeUso,
    comprobar_cancelacion,
)
from .ecuaciones import (
    _herramientas_de_ecuaciones,
    latex_a_omml,
    poner_ecuacion,
    transcribir_ecuaciones,
)
from .extractos import (
    _sin_anadidos,
    extractos_de_pagina,
)
from .figuras_regiones import (
    Caja,
    Extracto,
    _agrupar_ecuaciones,
    _con_signos_sueltos,
    _documento,
    _solapan,
    _union,
)
from .idioma import (
    colorear,
)
from .pdf_origen import (
    analizar_pdf,
)
from .texto_pptx import (
    ECUACIONES_ANCHO_MAXIMO,
    ECUACIONES_DPI,
    ResultadoCopia,
    _Fila,
    _cuadros,
    _dentro,
    _escribir_tramo,
    _familia,
    _parrafos_de,
    _renglones,
    _sin_control,
    _vineta_xml,
)
from .utiles import (
    luminancia,
    rgb,
    ruta_libre,
)

class _Copia:
    """Rehace las páginas de un PDF como diapositivas del mismo tamaño."""

    def __init__(self, cfg: Config, ancho: float, alto: float, cliente: Any = None) -> None:
        self.cfg = cfg
        self.cliente = cliente  # solo con ecuaciones editables
        self.ecuaciones = 0
        self.ecuaciones_fallidas = 0
        # El tamaño de la página, salvo que no sirva para una presentación.
        self.base = 1.0 if 360 <= ancho <= 1440 and 270 <= alto <= 1440 else 960.0 / ancho
        self.ancho, self.alto = ancho * self.base, alto * self.base
        self.presentacion = Presentation()
        self.presentacion.slide_width = Pt(self.ancho)
        self.presentacion.slide_height = Pt(self.alto)
        self.imagenes = 0
        self.con_texto = False
        # Letra original del código y las tablas, leída antes de borrar el texto.
        self._originales: dict[Caja, list[dict[str, Any]]] = {}
        self.escala, self.dx, self.dy = self.base, 0.0, 0.0

    def _caja(self, x0: float, y0: float, x1: float, y1: float) -> tuple[Any, Any, Any, Any]:
        e = self.escala
        return (
            Pt(self.dx + x0 * e), Pt(self.dy + y0 * e),
            Pt(max(1.0, (x1 - x0) * e)), Pt(max(1.0, (y1 - y0) * e)),
        )

    def pagina(self, modulo: Any, documento: Any, indice: int) -> None:
        copia = modulo.open()
        try:
            copia.insert_pdf(documento, from_page=indice, to_page=indice)
            self._montar(modulo, copia[0], indice + 1, bool(documento[indice].rotation))
        finally:
            copia.close()

    def _encajar_en_la_diapositiva(self, pagina: Any) -> tuple[float, float]:
        """Calcula la escala y el desplazamiento de la página; devuelve su (ancho, alto)."""
        ancho, alto = float(pagina.rect.width), float(pagina.rect.height)
        self.escala = min(self.ancho / ancho, self.alto / alto)
        self.dx = (self.ancho - ancho * self.escala) / 2
        self.dy = (self.alto - alto * self.escala) / 2
        return ancho, alto

    @staticmethod
    def _borrar_el_texto_escrito(modulo: Any, pagina: Any, filas: Sequence[_Fila], extractos: Sequence[Extracto]) -> None:
        """Borra de la copia de la página el texto que se va a escribir como texto."""
        escritos = [s["bbox"] for f in filas for s in f.trozos]
        for bloque in pagina.get_text("dict").get("blocks", []):
            for linea in bloque.get("lines", []):
                escritos += [
                    s["bbox"] for s in linea.get("spans", [])
                    if any(_dentro(s["bbox"], e.caja) for e in extractos)
                ]
        for x0, y0, x1, y1 in escritos:
            margen = (y1 - y0) * 0.35
            pagina.add_redact_annot(
                modulo.Rect(x0 + 0.5, y0 + margen, max(x0 + 1, x1 - 0.5), y1 - margen), fill=False
            )
        if escritos:
            pagina.apply_redactions(
                images=modulo.PDF_REDACT_IMAGE_NONE, graphics=modulo.PDF_REDACT_LINE_ART_NONE
            )

    def _poner_los_textos(
        self,
        slide: Any,
        filas: Sequence[_Fila],
        tiene_titulo: bool,
        ancho: float,
        alto: float,
        enlaces: Sequence[tuple[Any, str]],
    ) -> None:
        """Escribe el título (en su marcador) y el resto de cuadros de texto."""
        cuadros = _cuadros(filas)
        titulo = None
        if tiene_titulo:
            mayor = max(f.tamano for f in filas)
            titulo = next(
                (c for c in cuadros if c[0].y0 < alto * 0.35 and c[0].tamano >= mayor * 0.95), None
            )
        if tiene_titulo and titulo is not None:
            marcador = slide.shapes.title
            self._texto(marcador.text_frame, titulo, ancho, enlaces)
            self._colocar(marcador, titulo, ancho)
        elif tiene_titulo:
            hueco = slide.shapes.title._element
            hueco.getparent().remove(hueco)
        for cuadro in cuadros:
            if cuadro is titulo:
                continue
            forma = slide.shapes.add_textbox(0, 0, Pt(10), Pt(10))
            self._texto(forma.text_frame, cuadro, ancho, enlaces)
            self._colocar(forma, cuadro, ancho)

    def _poner_lo_grafico(
        self,
        modulo: Any,
        pagina: Any,
        slide: Any,
        formulas: Sequence[tuple[Caja, float]],
        como_imagen: Sequence[Caja],
        tablas: Sequence[Extracto],
        codigos: Sequence[Extracto],
        celdas: dict[Caja, Any],
        ancho: float,
    ) -> None:
        """Ecuaciones, imágenes y gráficos, tablas y código de la página."""
        regiones = self._regiones_de_ecuacion(modulo, pagina, formulas)
        hechas = self._ecuaciones_editables(modulo, pagina, slide, regiones, ancho)
        # Lo que no se pudo convertir se queda como imagen, como siempre.
        como_imagen = [*como_imagen, *(r[0] for r in regiones if r[0] not in hechas)]
        self._graficos(modulo, pagina, slide, como_imagen, [e.caja for e in tablas], hechas)
        for extracto in tablas:
            self._tabla(slide, extracto, celdas.get(extracto.caja), pagina)
        for extracto in codigos:
            self._codigo(slide, extracto, pagina)

    def _montar(self, modulo: Any, pagina: Any, numero: int, girada: bool) -> None:
        enlaces = [(tuple(x["from"]), str(x["uri"])) for x in pagina.get_links() if x.get("uri")]
        if girada:
            pagina.remove_rotation()
        ancho, alto = self._encajar_en_la_diapositiva(pagina)

        assert self.cfg.pdf is not None
        extractos = [] if girada else extractos_de_pagina(self.cfg.pdf, numero, self.cfg.contrasena)
        tablas = [e for e in extractos if e.tipo == "tabla"]
        codigos = [e for e in extractos if e.tipo == "codigo"]
        filas, como_imagen, formulas = _renglones(pagina, [e.caja for e in extractos])

        self.con_texto = self.con_texto or bool(filas or extractos)

        # Antes de borrar el texto de la copia se leen las celdas y la letra original.
        celdas = self._celdas(pagina, tablas)
        self._originales = {e.caja: self._trozos_en(pagina, e.caja) for e in extractos}
        self._borrar_el_texto_escrito(modulo, pagina, filas, extractos)

        tiene_titulo = self._elegir_titulo(filas, alto)
        diseno = self.presentacion.slide_layouts[5 if tiene_titulo else 6]
        slide = self.presentacion.slides.add_slide(diseno)
        self._poner_lo_grafico(modulo, pagina, slide, formulas, como_imagen, tablas, codigos, celdas, ancho)

        if tiene_titulo:  # encima de las imágenes, no debajo
            slide.shapes._spTree.append(slide.shapes.title._element)

        self._poner_los_textos(slide, filas, tiene_titulo, ancho, alto, enlaces)

    # ── Ecuaciones editables ────────────────────────────────────────────────

    @staticmethod
    def _regiones_de_ecuacion(modulo: Any, pagina: Any, formulas: Sequence[tuple[Caja, float]]) -> list[tuple[Caja, float]]:
        """
        Cada ecuación como región: las líneas que se tocan, con las barras de
        fracción y radicales que pasan por ellas. Devuelve (caja, tamaño de letra).
        """
        if not formulas:
            return []
        palabras = [
            ((w[0], w[1], w[2], w[3]), str(w[4])) for w in pagina.get_text("words")
        ]
        grupos = _agrupar_ecuaciones(formulas, palabras)
        area_pagina = float(pagina.rect.width * pagina.rect.height)
        trazos = [
            tuple(d["rect"]) for d in pagina.get_drawings()
            if d["rect"].width * d["rect"].height < area_pagina * 0.05
        ]
        regiones: list[tuple[Caja, float]] = []
        for caja, tamano in grupos:
            region = caja
            # Solo se absorben los trazos que casi caben dentro (barras de
            # fracción, radicales): una flecha o un marco que pasa al lado no.
            for trazo in trazos:
                if (
                    trazo[0] >= region[0] - 3 and trazo[2] <= region[2] + 3
                    and trazo[1] >= region[1] - 3 and trazo[3] <= region[3] + 3
                ):
                    region = _union(region, trazo)
            region = _con_signos_sueltos(region, tamano, palabras)
            regiones.append((region, tamano))
        return regiones

    def _recortar_ecuacion(self, pagina: Any, region: Caja) -> bytes | None:
        try:
            ancho = max(1.0, region[2] - region[0])
            dpi = max(110, min(ECUACIONES_DPI, int(ECUACIONES_ANCHO_MAXIMO * 72 / ancho)))
            margen = 2.0
            clip = (region[0] - margen, region[1] - margen, region[2] + margen, region[3] + margen)
            return bytes(pagina.get_pixmap(clip=clip, dpi=dpi, alpha=False).tobytes("png"))
        except Exception as exc:  # noqa: BLE001 - alguna región no se deja dibujar
            log.debug("No he podido recortar una ecuación: %s", exc, exc_info=True)
            return None

    def _ecuaciones_editables(
        self, modulo: Any, pagina: Any, slide: Any, regiones: Sequence[tuple[Caja, float]], ancho_pagina: float
    ) -> list[Caja]:
        """Coloca como ecuaciones las que se puedan leer; devuelve las regiones hechas."""
        if not regiones or not self.cfg.ecuaciones_editables or self.cliente is None:
            return []
        herramientas = _herramientas_de_ecuaciones()
        if herramientas is None:
            return []
        recortes = [self._recortar_ecuacion(pagina, r[0]) for r in regiones]
        validas = [i for i, png in enumerate(recortes) if png]
        imagenes = [png for png in recortes if png]
        latex = transcribir_ecuaciones(self.cliente, self.cfg, imagenes)
        por_region: dict[int, str | None] = dict(zip(validas, latex, strict=True))
        hechas: list[Caja] = []
        for i, (region, tamano) in enumerate(regiones):
            tex = por_region.get(i)
            ecuacion = latex_a_omml(tex, tamano * self.escala, herramientas) if tex else None
            if ecuacion is None:
                self.ecuaciones_fallidas += 1
                continue
            centrada = self._centrado([_Fila([], region[0], region[2], 0, 0, 0, 1)], ancho_pagina)
            self._poner_ecuacion(slide, region, ecuacion, recortes[i], centrada)
            hechas.append(region)
            self.ecuaciones += 1
        return hechas

    def _poner_ecuacion(self, slide: Any, region: Caja, ecuacion: Any, png: bytes | None, centrada: bool) -> None:
        """Un cuadro con la ecuación de PowerPoint y, de reserva, su imagen."""
        x0, y0, x1, y1 = region
        holgura = (x1 - x0) * 0.08 + 6
        izquierda, derecha = (x0 - holgura, x1 + holgura) if centrada else (x0, x1 + holgura)
        forma = slide.shapes.add_textbox(*self._caja(izquierda, y0, derecha, y1))
        reserva = slide.shapes.add_picture(io.BytesIO(png), *self._caja(x0, y0, x1, y1)) if png else None
        poner_ecuacion(forma, ecuacion, centrada, reserva)

    @staticmethod
    def _elegir_titulo(filas: Sequence[_Fila], alto: float) -> bool:
        if not filas:
            return False
        mayor = max(f.tamano for f in filas)
        return any(f.y0 < alto * 0.35 and f.tamano >= mayor * 0.95 for f in filas)

    @staticmethod
    def _centrado(cuadro: Sequence[_Fila], ancho: float) -> bool:
        if any(abs((f.x0 + f.x1) / 2 - ancho / 2) > ancho * 0.012 for f in cuadro):
            return False
        return min(f.x0 for f in cuadro) > ancho * 0.08

    def _colocar(self, forma: Any, cuadro: Sequence[_Fila], ancho: float) -> None:
        x0, x1 = min(f.x0 for f in cuadro), max(f.x1 for f in cuadro)
        # Algo de holgura: la letra del equipo puede ser un poco más ancha.
        holgura = (x1 - x0) * 0.05 + 4
        if self._centrado(cuadro, ancho):
            x0, x1 = max(0.0, x0 - holgura), min(ancho, x1 + holgura)
        else:
            x1 = max(x1, min(ancho, x1 + holgura))
        forma.left, forma.top, forma.width, forma.height = self._caja(
            x0, cuadro[0].y0, x1, cuadro[-1].y1
        )

    def _texto(
        self, marco: Any, cuadro: Sequence[_Fila], ancho: float, enlaces: Sequence[tuple[Any, str]]
    ) -> None:
        parrafos = _parrafos_de(cuadro)
        marco.word_wrap = any(len(p["filas"]) > 1 for p in parrafos)
        marco.auto_size = MSO_AUTO_SIZE.NONE
        marco.vertical_anchor = MSO_ANCHOR.TOP
        marco.margin_left = marco.margin_right = marco.margin_top = marco.margin_bottom = 0
        centrado = self._centrado(cuadro, ancho)
        izquierda = min(f.x0 for f in cuadro)
        previa: _Fila | None = None
        for i, datos in enumerate(parrafos):
            parrafo = marco.paragraphs[0] if i == 0 else marco.add_paragraph()
            parrafo.alignment = PP_ALIGN.CENTER if centrado else PP_ALIGN.LEFT
            filas: list[_Fila] = datos["filas"]
            sangria = 0.0 if centrado else (datos["x_texto"] - izquierda) * self.escala
            retroceso = (datos["x_texto"] - datos["x"]) * self.escala if datos["marca"] else 0.0
            _vineta_xml(parrafo, datos["marca"], sangria, retroceso, str(filas[0].trozos[0]["font"]))
            paso = filas[1].base - filas[0].base if len(filas) > 1 else filas[0].tamano * 1.2
            parrafo.line_spacing = Pt(paso * self.escala)
            parrafo.space_before = Pt(
                max(0.0, filas[0].base - previa.base - paso) * self.escala if previa else 0.0
            )
            parrafo.space_after = Pt(0)
            previa = filas[-1]
            for n, trozos in enumerate(datos["lineas"]):
                borde: float | None = None
                for j, trozo in enumerate(trozos):
                    texto = _sin_control(trozo["text"])
                    if borde is not None and trozo["bbox"][0] - borde > 0.15 * trozo["size"]:
                        texto = " " + texto.lstrip()
                    if j == len(trozos) - 1 and n < len(datos["lineas"]) - 1:
                        texto = texto.rstrip() + " "
                    borde = trozo["bbox"][2]
                    _escribir_tramo(parrafo, trozo, texto, self.escala, enlaces)

    # ── Código y tablas ─────────────────────────────────────────────────────

    @staticmethod
    def _celdas(pagina: Any, tablas: Sequence[Extracto]) -> dict[Caja, list[float]]:
        """Bordes verticales de las columnas de cada tabla."""
        if not tablas:
            return {}
        with contextlib.redirect_stdout(io.StringIO()):
            encontradas = [_sin_anadidos(pagina, t) for t in pagina.find_tables().tables]
        bordes: dict[Caja, list[float]] = {}
        for extracto in tablas:
            for tabla in encontradas:
                if _solapan(extracto.caja, tuple(tabla.bbox)) < 0.8:
                    continue
                for fila in tabla.rows:
                    if all(fila.cells) and len(fila.cells) == len(extracto.filas[0]):
                        bordes[extracto.caja] = [c[0] for c in fila.cells] + [fila.cells[-1][2]]
                        break
        return bordes

    @staticmethod
    def _trozos_en(pagina: Any, caja: Caja) -> list[dict[str, Any]]:
        return [
            s
            for b in pagina.get_text("dict", clip=caja).get("blocks", [])
            for linea in b.get("lines", [])
            for s in linea.get("spans", [])
            if s.get("text", "").strip()
        ]

    def _tabla(self, slide: Any, extracto: Extracto, bordes: list[float] | None, pagina: Any) -> None:
        filas = extracto.filas
        columnas = len(filas[0])
        x0, y0, x1, y1 = extracto.caja
        bordes = bordes or [x0 + (x1 - x0) * i / columnas for i in range(columnas + 1)]
        forma = slide.shapes.add_table(len(filas), columnas, *self._caja(x0, y0, x1, y1))
        tabla = forma.table
        for c in range(columnas):
            tabla.columns[c].width = Pt(max(1.0, (bordes[c + 1] - bordes[c]) * self.escala))
        alto = (y1 - y0) / len(filas)
        # El color de cada celda se toma de la página, ya sin texto.
        fondo = pagina.get_pixmap(clip=extracto.caja, dpi=72)
        trozos = self._originales.get(extracto.caja, [])
        tamano = sorted(s["size"] for s in trozos)[len(trozos) // 2] if trozos else alto * 0.55
        for f, fila in enumerate(filas):
            tabla.rows[f].height = Pt(max(1.0, alto * self.escala))
            for c, texto in enumerate(fila):
                px = min(fondo.width - 1, max(0, int(bordes[c] - x0 + 3)))
                py = min(fondo.height - 1, max(0, int(f * alto + 3)))
                color = "%02X%02X%02X" % tuple(fondo.pixel(px, py)[:3])
                celda = tabla.cell(f, c)
                celda.fill.solid()
                celda.fill.fore_color.rgb = rgb(color)
                celda.vertical_anchor = MSO_ANCHOR.MIDDLE
                celda.margin_left = celda.margin_right = Pt(4)
                celda.margin_top = celda.margin_bottom = Pt(0)
                parrafo = celda.text_frame.paragraphs[0]
                tramo = parrafo.add_run()
                tramo.text = texto
                tramo.font.size = Pt(max(6.0, round(tamano * self.escala)))
                tramo.font.bold = f == 0
                tramo.font.name = _familia(str(trozos[0]["font"])) if trozos else "Calibri"
                tramo.font.color.rgb = rgb("FFFFFF" if luminancia(color) < 0.5 else "1A1A1A")

    def _codigo(self, slide: Any, extracto: Extracto, pagina: Any) -> None:
        trozos = self._originales.get(extracto.caja, [])
        tamano = sorted(s["size"] for s in trozos)[len(trozos) // 2] if trozos else 10.0
        x0, y0, x1, y1 = extracto.caja
        forma = slide.shapes.add_textbox(*self._caja(x0, y0, x1 + (x1 - x0) * 0.05 + 4, y1))
        marco = forma.text_frame
        marco.word_wrap = False
        marco.auto_size = MSO_AUTO_SIZE.NONE
        marco.margin_left = marco.margin_right = marco.margin_top = marco.margin_bottom = 0
        lineas = extracto.codigo.split("\n")
        paso = (y1 - y0) / max(1, len(lineas))
        # Sobre un fondo oscuro, los colores de resaltado claros.
        muestra = pagina.get_pixmap(clip=(x0, y0, x0 + 2, y0 + 2), dpi=72).pixel(0, 0)
        claro = luminancia("%02X%02X%02X" % tuple(muestra[:3])) >= 0.5
        colores = {
            "": "1F2328" if claro else "E6E6E6",
            "clave": "0B5CAD" if claro else "7CC0FF",
            "cadena": "9A3412" if claro else "F4B183",
            "comentario": "2F7D32" if claro else "93C98E",
            "numero": "6D28D9" if claro else "C4A7FF",
        }
        for i, linea in enumerate(lineas):
            parrafo = marco.paragraphs[0] if i == 0 else marco.add_paragraph()
            parrafo.line_spacing = Pt(paso * self.escala)
            parrafo.font.size = Pt(max(1.0, round(tamano * self.escala * 2) / 2))
            for texto, clase in colorear(linea, extracto.lenguaje):
                tramo = parrafo.add_run()
                tramo.text = texto
                tramo.font.size = parrafo.font.size
                tramo.font.name = FUENTE_CODIGO
                tramo.font.color.rgb = rgb(colores[clase])
                tramo.font._rPr.set("noProof", "1")

    # ── Dibujos e imágenes ──────────────────────────────────────────────────

    def _imagen(self, slide: Any, pagina: Any, caja: Sequence[float], dpi: int) -> None:
        x0, y0, x1, y1 = caja
        dpi = int(min(dpi, 3000 * 72 / max(1.0, x1 - x0, y1 - y0)))
        datos = pagina.get_pixmap(clip=caja, dpi=max(36, dpi), alpha=True).tobytes("png")
        slide.shapes.add_picture(io.BytesIO(datos), *self._caja(x0, y0, x1, y1))
        self.imagenes += 1

    def _graficos(
        self,
        modulo: Any,
        pagina: Any,
        slide: Any,
        como_imagen: Sequence[Caja],
        tablas: Sequence[Caja],
        ecuaciones: Sequence[Caja] = (),
    ) -> None:
        """El fondo de la diapositiva y, agrupado por zonas, todo lo dibujado."""
        marco = pagina.rect
        entera = marco.width * marco.height
        fondo_complejo = False
        zonas: list[Any] = []

        def anadir(caja: Any) -> None:
            r = modulo.Rect(caja)
            r = modulo.Rect(r.x0 - 1, r.y0 - 1, r.x1 + 1, r.y1 + 1) & marco
            if r.is_empty or any(_dentro(tuple(r), t) for t in tablas):
                return
            # Lo que ya es parte de una ecuación editable (barras de fracción…) no se repite.
            if any(_dentro(tuple(r), e) for e in ecuaciones):
                return
            zonas.append(r)

        for dibujo in pagina.get_drawings():
            visible = dibujo["rect"] & marco
            if visible.width * visible.height >= 0.9 * entera:
                color = dibujo.get("fill")
                trazos = [x[0] for x in dibujo["items"]]
                if color and len(trazos) <= 5 and set(trazos) <= {"re", "qu", "l"}:
                    relleno = slide.background.fill
                    relleno.solid()
                    relleno.fore_color.rgb = rgb("%02X%02X%02X" % tuple(round(c * 255) for c in color[:3]))
                else:
                    fondo_complejo = True
                continue
            anadir(dibujo["rect"])
        for imagen in pagina.get_image_info():
            visible = modulo.Rect(imagen["bbox"]) & marco
            if visible.width * visible.height >= 0.9 * entera:
                fondo_complejo = True
                continue
            anadir(imagen["bbox"])
        for caja in como_imagen:
            anadir(caja)

        unidas: list[Any] = []
        for zona in zonas:
            while True:
                tocada = next((u for u in unidas if u.intersects(zona)), None)
                if tocada is None:
                    break
                unidas.remove(tocada)
                zona = zona | tocada
            unidas.append(zona)

        resoluciones = [
            i["width"] * 72 / max(1.0, i["bbox"][2] - i["bbox"][0]) for i in pagina.get_image_info()
        ]
        dpi = int(min(300.0, max([200.0, *resoluciones])))
        # Un fondo con dibujo, o cientos de piezas sueltas: una sola imagen.
        if fondo_complejo or len(unidas) > 60:
            self._imagen(slide, pagina, tuple(marco), dpi)
            return
        for zona in sorted(unidas, key=lambda r: (r.y0, r.x0)):
            if zona.width >= 2.5 or zona.height >= 2.5:
                self._imagen(slide, pagina, tuple(zona), dpi)


def convertir_desde_pptx(cfg: Config, por_defecto: Path | None = None) -> ResultadoCopia:
    """
    Pasa a .pptx un PDF que venía de un PowerPoint: una diapositiva por página.

    No usa la API ni la plantilla: conserva el contenido y su colocación.
    """
    if cfg.pdf is None:
        raise ErrorDeUso("No has elegido ningún PDF.")
    info = analizar_pdf(cfg.pdf, cfg.contrasena)
    modulo = _utiles._pymupdf()
    documento = _documento(cfg.pdf, cfg.contrasena)
    if modulo is None or documento is None:
        raise ErrorDeUso(
            "Para copiar las diapositivas hace falta PyMuPDF (python -m pip install pymupdf)."
        )
    desde, hasta = cfg.paginas or (1, info.paginas)
    hasta = min(hasta, documento.page_count)
    if desde > hasta:
        raise ErrorDeUso(f"El PDF solo tiene {documento.page_count} páginas.")

    primera = documento[desde - 1].rect
    cliente = None
    if cfg.ecuaciones_editables and _herramientas_de_ecuaciones() is not None:
        cliente = _cliente.crear_cliente(cfg.clave, cfg.modelo)
    copia = _Copia(cfg, float(primera.width), float(primera.height), cliente)
    total = hasta - desde + 1
    for numero in range(desde, hasta + 1):
        comprobar_cancelacion(cfg)
        log.info("→ página %d/%d", numero - desde + 1, total)
        copia.pagina(modulo, documento, numero - 1)
    if not copia.con_texto:
        log.warning("⚠ El PDF apenas tiene texto: las diapositivas serán imágenes, no texto editable.")

    destino = ruta_libre(resolver_salida(cfg.salida, por_defecto or cfg.pdf.with_suffix(".pptx")))
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        copia.presentacion.save(str(destino))
    except OSError as exc:
        raise ErrorDeUso(f"No he podido guardar {destino}: {exc}") from exc
    if cliente is not None:
        log.info(
            "∑ Ecuaciones: %d editables, %d como imagen · %s",
            copia.ecuaciones, copia.ecuaciones_fallidas, cfg.contador.resumen(),
        )
    return ResultadoCopia(destino, total, copia.imagenes, copia.ecuaciones)
