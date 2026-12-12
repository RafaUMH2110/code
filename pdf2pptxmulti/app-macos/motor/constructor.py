"""
Módulo `constructor` del motor de PDF2PPTXMulti.

`ConstructorPptx` monta y guarda la presentación. Cada tipo de diapositiva vive en su
módulo (`diapositiva_*`) y lo que comparten, en `constructor_dibujo` (primitivas) y
`constructor_figuras` (figuras).
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from .cobertura import (
    informar_de_lo_que_falta,
)
from .ecuaciones import (
    ecuaciones_en_el_texto,
)
from .configuracion import (
    FUENTE_CODIGO,
    MAX_FIGURAS_POR_DIAPOSITIVA,
    log,
)
from .constructor_dibujo import _TIPOS_CUERPO, _TIPOS_SIN_CLONAR, _TIPOS_TITULO, Lienzo  # noqa: F401
from .constructor_figuras import FigurasMixin, disposicion_de_figuras  # noqa: F401
from .datos import (
    Config,
    Diapositiva,
    ErrorDeUso,
    Guion,
)
from .diapositiva_cita import CitaMixin
from .diapositiva_columnas import ColumnasMixin
from .diapositiva_contenido import ContenidoMixin
from .diapositiva_portada import PortadaMixin
from .diapositiva_seccion import SeccionMixin
from .figuras_busqueda import (
    pide_figura,
)
from .figuras_propias import (
    imagen_de_pagina,
)
from .idioma import (
    etiqueta_de_idioma,
)
from .respaldo_pptx import (
    instalar_respaldo_pptx,
)
from .terceros import (
    RT,
    Inches,
    OxmlElement,
    Presentation,
    qn,
)
from .utiles import (
    ruta_libre,
)


class ConstructorPptx(PortadaMixin, SeccionMixin, ContenidoMixin, ColumnasMixin, CitaMixin):
    """
    Convierte un Guion en un fichero .pptx siguiendo una plantilla.

    Las diapositivas se dibujan sobre el diseño en blanco, con posiciones y
    tamaños calculados aquí: el resultado no depende de la plantilla por defecto
    de PowerPoint. Todo lo que es «aspecto» (colores, tipografías, tamaños, si la
    portada es oscura, si hay etiqueta de sección o banda de remate) sale del
    objeto `Plantilla`, de modo que cambiar de diseño no toca este código.

    Si la plantilla declara un `base_pptx`, se parte de ese fichero: se heredan su
    patrón, su tema y sus fondos, y se borran sus diapositivas.
    """

    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.p = cfg.plantilla
        if cfg.color:  # --color manda sobre la plantilla
            self.p.datos.setdefault("colores", {})["principal"] = cfg.color.lstrip("#").upper()

        base = self.p.base_pptx
        self.presentacion = Presentation(str(base)) if base else Presentation()
        if base:
            self._vaciar()
            log.info("Plantilla «%s» sobre el patrón de %s", self.p.nombre, base.name)
        self.hereda_patron = base is not None
        self._disenos: dict[bool, Any] = {}  # diseño con título (False) o con título y cuerpo (True)
        # Etiqueta de idioma (es-ES, fr-FR…) que se escribe en todos los textos.
        self.lang = etiqueta_de_idioma(cfg.idioma)
        if cfg.idioma and not self.lang:
            log.warning(
                "⚠ No reconozco el idioma «%s»: los textos irán sin etiqueta de idioma y "
                "PowerPoint les aplicará el suyo. Escribe el nombre habitual («Francés») "
                "o un código como fr-FR.",
                cfg.idioma,
            )
        # Se avisa una sola vez aunque fallen las cincuenta diapositivas.
        self.sin_notas = False
        if cfg.notas:
            instalar_respaldo_pptx()

        self.ancho: float = self.p.medida("ancho_pulgadas")
        self.alto: float = self.p.medida("alto_pulgadas")
        self.margen: float = self.p.medida("margen")
        self.presentacion.slide_width = Inches(self.ancho)
        self.presentacion.slide_height = Inches(self.alto)

        self.numero: int = 0  # número visible de diapositiva
        self.figuras_puestas: int = 0  # figuras que han acabado en una diapositiva
        self.figuras_svg: int = 0  # …y de ellas, las que llevan también su SVG
        self.ecuaciones: int = 0  # fórmulas que han salido como ecuación editable
        self.ecuaciones_pendientes = []
        self.formulas_leidas = {}
        self.titulo_presentacion: str = ""  # para el pie; se fija en construir()
        self.fuera: list[str] = []  # contenido del PDF que no ha entrado; ídem

    def construir(self, guion: Guion) -> None:
        """Monta la presentación completa a partir del guion."""
        self.titulo_presentacion = guion.titulo
        self.portada(guion)
        if self.cfg.indice:
            self.indice(guion.indice)

        # Miniaturas de las figuras ya colocadas: si dos diapositivas salen de la
        # misma página, la segunda recibe la siguiente figura, no la misma.
        usadas: set[tuple[int, bytes]] = set()
        planes = self._planificar_figuras(guion, usadas)
        self._sin_formulas_repetidas(planes)
        self._montar_diapositivas(planes)

        if self.cfg.cierre:
            self.cierre(guion.cierre_titulo, guion.cierre_puntos)

        self._convertir_ecuaciones()
        self._limpiar_marcadores(self.presentacion)
        self._ecuaciones_del_texto()
        self.fuera = informar_de_lo_que_falta(guion.diapositivas, self.cfg, usadas)
        self._informar_de_figuras(usadas)

    def _pide_figuras_del_pdf(self, diapositiva: Diapositiva) -> bool:
        """¿Debe buscarse una figura del PDF para esta diapositiva?"""
        return bool(
            self.cfg.figuras
            and self.cfg.pdf
            and diapositiva.pagina
            and not diapositiva.sin_figura
            and diapositiva.tipo == "contenido"
            and not (diapositiva.codigo or diapositiva.tabla)
        )

    def _planificar_figuras(
        self, guion: Guion, usadas: set[tuple[int, bytes]]
    ) -> list[tuple[Diapositiva, bytes | None, list[bytes]]]:
        """Elige la figura (y las extra) de cada diapositiva antes de montar ninguna."""
        repartos = Counter(d.pagina for d in guion.diapositivas if pide_figura(d))
        asignadas: dict[int, set[int]] = {}
        for d in guion.diapositivas:
            for huella in (d.figura, *d.figuras_extra):
                if huella:
                    asignadas.setdefault(d.pagina, set()).add(huella)
        planes: list[tuple[Diapositiva, bytes | None, list[bytes]]] = []
        pdf = self.cfg.pdf
        for diapositiva in guion.diapositivas:
            figura = None
            mas_figuras: list[bytes] = []
            if pdf is not None and self._pide_figuras_del_pdf(diapositiva):
                figura = self._figura_de(pdf, diapositiva, usadas, repartos, asignadas)
                mas_figuras = self._figuras_extra_de(pdf, diapositiva, figura, usadas)
            planes.append((diapositiva, figura, mas_figuras))
        return planes

    def _figura_de(
        self,
        pdf: Path,
        diapositiva: Diapositiva,
        usadas: set[tuple[int, bytes]],
        repartos: Counter[int],
        asignadas: dict[int, set[int]],
    ) -> bytes | None:
        """La figura principal de la diapositiva."""
        return imagen_de_pagina(
            pdf,
            diapositiva.pagina,
            self.cfg.contrasena,
            usadas,
            # La que otra diapositiva tiene asignada no se reparte.
            self.cfg.figuras_excluidas
            | (set() if diapositiva.figura else asignadas.get(diapositiva.pagina, set())),
            diapositiva.figura or self.cfg.figuras_elegidas.get(diapositiva.pagina),
            diapositiva.figura_propia or self.cfg.figuras_propias.get(diapositiva.pagina, ""),
            diapositiva.recorte,
            vectorial=self.cfg.figuras_vectoriales and not self.cfg.figuras_hueco,
            reparto=repartos[diapositiva.pagina],
        )

    def _figuras_extra_de(
        self, pdf: Path, diapositiva: Diapositiva, figura: bytes | None, usadas: set[tuple[int, bytes]]
    ) -> list[bytes]:
        """Las figuras adicionales de la diapositiva (solo si tiene la principal)."""
        if not figura:
            return []
        extras: list[bytes] = []
        for huella in diapositiva.figuras_extra[:MAX_FIGURAS_POR_DIAPOSITIVA - 1]:
            extra = imagen_de_pagina(
                pdf,
                diapositiva.pagina,
                self.cfg.contrasena,
                usadas,
                self.cfg.figuras_excluidas,
                huella,
                vectorial=False,
                reparto=1,
            )
            if extra:
                extras.append(extra)
        return extras

    def _montar_diapositivas(
        self, planes: list[tuple[Diapositiva, bytes | None, list[bytes]]]
    ) -> None:
        """Dibuja cada diapositiva según su tipo."""
        orden_seccion = 0
        for diapositiva, figura, mas_figuras in planes:
            if diapositiva.tipo == "seccion":
                orden_seccion += 1
                self.seccion(diapositiva, orden_seccion)
            elif diapositiva.tipo == "dos_columnas":
                self.dos_columnas(diapositiva)
            elif diapositiva.tipo == "cita":
                self.cita(diapositiva)
            else:
                self.contenido(diapositiva, figura, mas_figuras)

    def _ecuaciones_del_texto(self) -> None:
        """Convierte en ecuaciones editables las fórmulas que van dentro del texto."""
        if not self.cfg.ecuaciones_editables:
            return
        letra_codigo = str(self.p.datos.get("tipografia", {}).get("codigo") or FUENTE_CODIGO)
        en_texto = ecuaciones_en_el_texto(self.presentacion, letra_codigo)
        if en_texto:
            self.ecuaciones += en_texto
            log.info("∑ Ecuaciones editables dentro del texto: %d", en_texto)

    def _informar_de_figuras(self, usadas: set[tuple[int, bytes]]) -> None:
        """Deja en el registro cuántas figuras han entrado."""
        if not self.cfg.figuras:
            return
        que = "hueco(s) de figura" if self.cfg.figuras_hueco else "figura(s) del PDF"
        if self.figuras_puestas:
            vectoriales = f" ({self.figuras_svg} también como SVG)" if self.figuras_svg else ""
            log.info("   %d %s en las diapositivas%s", self.figuras_puestas, que, vectoriales)
        elif usadas:
            log.info(
                "   Se han encontrado %d figura(s), pero ninguna diapositiva de contenido "
                "venía de esas páginas",
                len(usadas),
            )
        else:
            log.info("   Sin figuras aprovechables en las páginas de origen")

    def _aplicar_idioma(self) -> int:
        """
        Escribe el idioma elegido en todos los textos de la presentación.

        Pone `lang` en cada tramo de las diapositivas y de sus notas, en el idioma
        del documento (`dc:language`) y en las etiquetas heredadas del patrón de
        notas. Sin esto PowerPoint toma el de la instalación, casi siempre inglés,
        y subraya en rojo un texto bien escrito. Devuelve cuántos tramos ha
        etiquetado.
        """
        if not self.lang:
            return 0
        pres = self.presentacion

        def etiquetar(raiz: Any) -> int:
            hechos = 0
            for tramo in raiz.iter(qn("a:r"), qn("a:br"), qn("a:fld")):
                rpr = tramo.find(qn("a:rPr"))
                if rpr is None:  # el rPr va siempre el primero
                    rpr = OxmlElement("a:rPr")
                    tramo.insert(0, rpr)
                rpr.set("lang", self.lang)
                hechos += 1
            for fin in raiz.iter(qn("a:endParaRPr")):
                fin.set("lang", self.lang)
            return hechos

        total = 0
        for diapositiva in pres.slides:
            total += etiquetar(diapositiva._element)
            if diapositiva.has_notes_slide:
                total += etiquetar(diapositiva.notes_slide._element)

        # El patrón de notas viene con «en-US» en sus párrafos vacíos y en la
        # fecha: se cambia solo si ya existe (acceder a él lo crearía).
        if any(r.reltype == RT.NOTES_MASTER for r in pres.part.rels.values()):
            for el in pres.notes_master._element.iter(
                qn("a:rPr"), qn("a:endParaRPr"), qn("a:defRPr")
            ):
                if el.get("lang"):
                    el.set("lang", self.lang)

        pres.core_properties.language = self.lang
        return total

    def guardar(self, ruta: Path) -> Path:
        """Guarda el .pptx, sin sobrescribir uno existente."""
        destino = ruta_libre(ruta)
        try:
            self._aplicar_idioma()
        except Exception as exc:  # noqa: BLE001 - mejor sin etiquetas que sin fichero
            log.warning("⚠ No he podido marcar el idioma de los textos (%s).", exc)
        try:
            destino.parent.mkdir(parents=True, exist_ok=True)
            self.presentacion.save(str(destino))
        except PermissionError as exc:
            raise ErrorDeUso(
                f"No puedo escribir «{destino.name}»: ciérralo si lo tienes abierto en PowerPoint."
            ) from exc
        except OSError as exc:
            raise ErrorDeUso(f"No puedo escribir «{destino}»: {exc}") from exc
        return destino
