"""
Módulo `figuras_regiones` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from dataclasses import field
from pathlib import Path
from typing import Any
from typing import Final
from collections.abc import Sequence
from typing import cast

from . import utiles as _utiles
from .configuracion import (
    DOCUMENTOS_EN_CACHE,
    FIGURA_AREA_MAXIMA,
    FIGURA_AREA_MINIMA,
    FIGURA_AREA_MINIMA_ROTULADA,
    FIGURA_LADO_MINIMO_PT,
    FIGURA_LADO_MINIMO_ROTULADA_PT,
    FIGURA_MARGEN_CABECERA,
    FIGURA_PROPORCION,
    FIGURA_ZONA_TITULO,
    log,
)
from .pdf_origen import (
    _lectores,
)

# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 4 bis. FIGURAS DEL PDF                                                   ║
# ╚═══════════════════════════════════════════════════════════════════════════╝
#
# La figura buena de una página casi nunca es «la imagen incrustada más
# grande». En unos apuntes técnicos los esquemas (GRAFCET, diagramas de
# bloques, gráficas, tablas) son **dibujo vectorial**, sin ninguna imagen
# dentro del PDF; y las imágenes que sí hay suelen venir troceadas en mosaico
# o ser el logotipo de la cabecera, que se repite en todas las páginas.
#
# Por eso aquí no se buscan imágenes, sino *regiones con contenido gráfico*:
#
#   1. se localizan los rásteres y los trazos vectoriales de la página y se
#      fusionan los que se tocan (así un mosaico o un esquema suelto en
#      veinte líneas vuelven a ser una sola figura);
#   2. se descartan cabeceras, pies, filetes, fondos de página y bloques que
#      en realidad son párrafos enmarcados;
#   3. se puntúan las que quedan y se rasteriza la región tal como se ve, con
#      su rótulo si lo lleva («Figura 3: …»);
#   4. se recorta el blanco de alrededor y se tira lo que salga casi vacío;
#   5. se le toma una huella visual, para no repetir la misma figura en varias
#      diapositivas y para reconocer el logotipo que sale en todas las páginas.
#
# Todo esto necesita PyMuPDF. Sin él se cae al método antiguo —solo imágenes
# incrustadas, con pypdf— avisando una vez de lo que se está perdiendo.


@dataclass(slots=True)
class Figura:
    """Una figura lista para ponerla en una diapositiva."""

    pagina: int
    datos: bytes  # PNG, o JPEG si es el original incrustado
    ancho: int  # píxeles
    alto: int
    tipo: str  # "vectorial" | "imagen" | "mixta" | "ecuación"
    puntuacion: float
    huella: int  # huella visual (dHash de 64 bits)
    rotulo: str = ""  # «Figura 3: …», si la lleva
    caja: Caja | None = None  # la región que ocupa en la página, ya sin el blanco de alrededor
    original: bool = False  # son los píxeles incrustados en el PDF, sin re-dibujar


Caja = tuple[float, float, float, float]  # (x0, y0, x1, y1) en puntos


PATRON_ROTULO: Final[re.Pattern[str]] = re.compile(
    r"^\s*(fig(?:\.|ura)?|tabla|cuadro|esquema|gr[áa]fic[ao]|imagen|diagrama)\b[\s.:nº]*\d*",
    re.IGNORECASE,
)


_documentos: dict[tuple[str, str | None], Any] = {}


_figuras_pagina: dict[tuple[str, str | None, int], list[Figura]] = {}


_huellas_repetidas: dict[tuple[str, str | None], tuple[list[int], list[Caja]]] = {}


def _documento(ruta: Path, contrasena: str | None) -> Any:
    """Documento de PyMuPDF, en caché; None si no se puede abrir."""
    modulo = _utiles._pymupdf()
    if modulo is None:
        return None
    clave = (str(ruta.resolve() if ruta.exists() else ruta), contrasena)
    if clave in _documentos:
        _documentos[clave] = _documentos.pop(clave)  # el último usado, al final
    else:
        try:
            doc = modulo.open(str(ruta))
            if doc.needs_pass and not doc.authenticate(contrasena or ""):
                log.debug("PyMuPDF no ha podido descifrar «%s».", ruta.name)
                return None
        except Exception as exc:  # noqa: BLE001 - PyMuPDF lanza excepciones variadas
            log.debug("PyMuPDF no ha podido abrir «%s»: %s", ruta.name, exc, exc_info=True)
            return None
        _documentos[clave] = doc
        while len(_documentos) > DOCUMENTOS_EN_CACHE:
            _cerrar_documento(next(iter(_documentos)))
    return _documentos[clave]


def _cerrar_documento(clave: tuple[str, str | None]) -> None:
    """Cierra un PDF y olvida lo calculado sobre él."""
    doc = _documentos.pop(clave, None)
    if doc is not None:
        try:
            doc.close()
        except Exception as exc:  # noqa: BLE001 - cerrar nunca debe tumbar nada
            log.debug("No he podido cerrar un PDF: %s", exc, exc_info=True)
    for pagina in [c for c in _figuras_pagina if c[:2] == clave]:
        del _figuras_pagina[pagina]
    _huellas_repetidas.pop(clave, None)
    _lectores.pop(clave, None)


def liberar_documentos() -> None:
    """Cierra todos los PDF abiertos y vacía las cachés de figuras."""
    for clave in list(_documentos):
        _cerrar_documento(clave)
    _figuras_pagina.clear()
    _huellas_repetidas.clear()
    _lectores.clear()
    _SVG_DE_PNG.clear()
    _ROTULO_DE_PNG.clear()
    _ECUACION_DE_PNG.clear()
    _EXTRACTOS.clear()


# ── Geometría de regiones ───────────────────────────────────────────────────


def _area(caja: Caja) -> float:
    return max(0.0, caja[2] - caja[0]) * max(0.0, caja[3] - caja[1])


def _union(una: Caja, otra: Caja) -> Caja:
    return (min(una[0], otra[0]), min(una[1], otra[1]), max(una[2], otra[2]), max(una[3], otra[3]))


def _solapan(una: Caja, otra: Caja) -> float:
    """Área común a las dos cajas."""
    ancho = min(una[2], otra[2]) - max(una[0], otra[0])
    alto = min(una[3], otra[3]) - max(una[1], otra[1])
    return ancho * alto if ancho > 0 and alto > 0 else 0.0


def _se_tocan(una: Caja, otra: Caja, holgura: float) -> bool:
    """¿Se tocan, o se quedan a menos de «holgura» puntos?"""
    return not (
        una[0] - holgura > otra[2]
        or otra[0] - holgura > una[2]
        or una[1] - holgura > otra[3]
        or otra[1] - holgura > una[3]
    )


def _con_signos_sueltos(region: Caja, tamano: float, palabras: Sequence[tuple[Caja, str]]) -> Caja:
    """
    Amplía una ecuación aislada con los paréntesis grandes y signos sueltos que
    la rodean y que no llegaron a contarse como fórmula. Si junto a la región
    hay palabras, es una fórmula en línea y no se toca.
    """
    banda = (region[1], region[3])

    def en_banda(c: Caja) -> bool:
        return min(c[3], banda[1]) - max(c[1], banda[0]) > 0.4 * (c[3] - c[1])

    alcance = 2.0 * tamano
    for lado in (0, 1):
        vecinas = [
            (c, t) for c, t in palabras
            if en_banda(c) and (
                (c[2] <= region[0] and region[0] - c[2] <= alcance) if lado == 0
                else (c[0] >= region[2] and c[0] - region[2] <= alcance)
            )
        ]
        if not vecinas or any(sum(ch.isalnum() for ch in t) >= 1 and not _es_signo(t) for _c, t in vecinas):
            continue
        for c, t in vecinas:
            if all(not ch.isalnum() for ch in t):
                region = _union(region, c)
    return region


def _es_signo(texto: str) -> bool:
    return all(not ch.isalnum() for ch in texto)


def _agrupar_ecuaciones(
    formulas: Sequence[tuple[Caja, float]], palabras: Sequence[tuple[Caja, str]] = ()
) -> list[tuple[Caja, float]]:
    """
    Junta los trozos de una misma ecuación.

    Una ecuación suele llegar partida en varias líneas de texto: el miembro
    izquierdo y la fracción, un sumatorio y sus límites, el exponente... Se unen
    los que están en la misma franja y a poca distancia (menos de ~0,7 veces el
    tamaño de letra), los que se apilan alineados (fracciones, límites) y los
    que se solapan. Si entre dos trozos de la misma franja hay un hueco algo
    mayor pero solo hay signos sueltos (un paréntesis grande, un punto de
    producto) también se unen. Las fórmulas en línea separadas por palabras
    quedan aparte. `palabras` son las (caja, texto) de la página.
    Devuelve (caja, tamaño medio de letra).
    """
    grupos: list[list[Any]] = [[c, t, 1] for c, t in formulas]  # caja, suma de tamaños, n

    def juntar(a: list[Any], b: list[Any]) -> bool:
        ca, cb = a[0], b[0]
        tam = min(a[1] / a[2], b[1] / b[2]) or 12.0
        alto_a, alto_b = ca[3] - ca[1], cb[3] - cb[1]
        ancho_a, ancho_b = ca[2] - ca[0], cb[2] - cb[0]
        sobre_v = min(ca[3], cb[3]) - max(ca[1], cb[1])
        sobre_h = min(ca[2], cb[2]) - max(ca[0], cb[0])
        if sobre_v > 0 and sobre_h > 0 and sobre_v * sobre_h >= 0.2 * min(alto_a * ancho_a, alto_b * ancho_b):
            return True
        hueco_h = -sobre_h
        hueco_v = -sobre_v
        if sobre_v >= 0.4 * max(0.1, min(alto_a, alto_b)):
            if hueco_h <= 0.7 * tam:
                return True
            if hueco_h <= 1.8 * tam:
                hueco = (min(ca[2], cb[2]), max(ca[1], cb[1]), max(ca[0], cb[0]), min(ca[3], cb[3]))
                if not any(
                    _solapan(hueco, caja_p) > 0 and sum(ch.isalpha() for ch in texto) >= 1
                    and (len(texto) >= 2 or texto.lower() in {"y", "o", "e", "u", "a"})
                    for caja_p, texto in palabras
                ):
                    return True
        if sobre_h < 0.6 * max(0.1, min(ancho_a, ancho_b)) or hueco_v > 0.5 * tam:
            return False
        # Apilados de verdad (fracción, límites de un sumatorio): el estrecho
        # queda centrado sobre el ancho. Dos renglones de un párrafo no.
        centro_a, centro_b = (ca[0] + ca[2]) / 2, (cb[0] + cb[2]) / 2
        return abs(centro_a - centro_b) <= 0.2 * max(ancho_a, ancho_b)

    cambio = True
    while cambio and len(grupos) > 1:
        cambio = False
        for i in range(len(grupos)):
            for j in range(i + 1, len(grupos)):
                if juntar(grupos[i], grupos[j]):
                    a, b = grupos[i], grupos[j]
                    grupos[i] = [_union(a[0], b[0]), a[1] + b[1], a[2] + b[2]]
                    del grupos[j]
                    cambio = True
                    break
            if cambio:
                break
    return [(g[0], float(g[1] / g[2]) or 12.0) for g in grupos]


def _fusionar(cajas: Sequence[Caja], holgura: float) -> list[Caja]:
    """
    Une en un solo rectángulo los trozos que se tocan.

    Es lo que vuelve a juntar una imagen partida en mosaico, o las decenas de
    trazos sueltos de un esquema vectorial, en una única figura.
    """
    grupos: list[Caja] = []
    for caja in cajas:
        fusionada, sueltos = caja, []
        for grupo in grupos:
            if _se_tocan(fusionada, grupo, holgura):
                fusionada = _union(fusionada, grupo)
            else:
                sueltos.append(grupo)
        grupos = [*sueltos, fusionada]
    # Una segunda pasada cierra las cadenas que la primera dejó a medias.
    if len(grupos) > 1:
        for _ in range(3):
            reducidos: list[Caja] = []
            for caja in grupos:
                fusionada, sueltos = caja, []
                for grupo in reducidos:
                    if _se_tocan(fusionada, grupo, holgura):
                        fusionada = _union(fusionada, grupo)
                    else:
                        sueltos.append(grupo)
                reducidos = [*sueltos, fusionada]
            if len(reducidos) == len(grupos):
                break
            grupos = reducidos
    return grupos


def _es_franja_de_pagina(caja: Caja, pagina: Caja) -> bool:
    """La banda de color de la cabecera o del pie de una plantilla: pegada al borde y a todo lo ancho."""
    ancho_pagina, alto_pagina = pagina[2] - pagina[0], pagina[3] - pagina[1]
    ancho, alto = caja[2] - caja[0], caja[3] - caja[1]
    al_borde = caja[1] <= pagina[1] + 2.0 or caja[3] >= pagina[3] - 2.0
    return al_borde and ancho >= ancho_pagina * 0.75 and alto <= alto_pagina * 0.12


def _es_marco_fantasma(dibujo: dict[str, Any], area_pagina: float) -> bool:
    """
    Un rectángulo grande, sin relleno y de trazo finísimo: no se ve.

    PowerPoint exporta así los contenedores de las ecuaciones y de los cuadros
    de texto. Uno de ellos, grande, une con sus trazos todo lo que tiene
    dentro —el esquema, las fórmulas, la cabecera— y la página entera sale como
    una sola región del 97 %, que se descarta por ser «el fondo».
    """
    caja = dibujo["rect"]
    sin_trazo = dibujo.get("color") is None or dibujo.get("stroke_opacity") == 0
    sin_relleno = dibujo.get("fill") is None or dibujo.get("fill_opacity") == 0
    if sin_trazo and sin_relleno:
        return True  # transparente del todo: no se dibuja nada
    if dibujo.get("fill") is None and dibujo.get("stroke_opacity") == 0:
        return True  # el contenedor invisible de una ecuación, del tamaño que sea
    if caja.width * caja.height < area_pagina * 0.12:
        return False
    if dibujo.get("fill") is not None:
        return False
    anchura = dibujo.get("width")
    if anchura is not None and float(anchura) > 0.5:
        return False  # un marco de verdad se ve: se queda
    return all(elemento[0] == "re" for elemento in dibujo.get("items", ()))


def _trozos_graficos(pagina: Any) -> list[tuple[Caja, str]]:
    """Rásteres y trazos vectoriales de la página, cada uno con su tipo."""
    area_pagina = _area(tuple(pagina.rect)) or 1.0
    trozos: list[tuple[Caja, str]] = []
    ancho_p, alto_p = float(pagina.rect.width), float(pagina.rect.height)
    # En una diapositiva el título a veces viene troceado en imágenes (cada
    # fórmula de un título lo es): no son figuras y, si se dejan, se pegan a lo
    # que haya justo debajo.
    limite_titulo = alto_p * FIGURA_ZONA_TITULO if ancho_p > alto_p else -1.0

    try:
        for imagen in pagina.get_image_info():
            caja = cast(Caja, tuple(float(v) for v in imagen["bbox"]))
            if 4.0 < _area(caja) < area_pagina * 1.02 and caja[3] > limite_titulo:
                trozos.append((caja, "imagen"))
    except Exception as exc:  # noqa: BLE001 - alguna página rara no lo admite
        log.debug("Sin información de imágenes en una página: %s", exc, exc_info=True)

    try:
        for dibujo in pagina.get_drawings():
            caja = cast(Caja, tuple(float(v) for v in dibujo["rect"]))
            ancho, alto = caja[2] - caja[0], caja[3] - caja[1]
            # Por el largo, no por el área: una línea recta mide cero de ancho
            # y es justo lo que une las etapas de un GRAFCET o las celdas de
            # una tabla. Si se descartan, el esquema se deshace en trozos.
            if max(ancho, alto) < 8.0:  # motas y puntos sueltos
                continue
            if ancho * alto > area_pagina * 0.85:  # el fondo de la página
                continue
            if _es_marco_fantasma(dibujo, area_pagina):
                continue
            if _es_franja_de_pagina(caja, tuple(pagina.rect)) or caja[3] <= limite_titulo:
                continue
            trozos.append((caja, "vectorial"))
    except Exception as exc:  # noqa: BLE001 - idem
        log.debug("Sin dibujos vectoriales en una página: %s", exc, exc_info=True)

    return trozos


def _bloques_de_texto(pagina: Any) -> list[tuple[Caja, str]]:
    """Bloques de texto de la página, para no confundir un párrafo con una figura."""
    try:
        return [
            ((float(b[0]), float(b[1]), float(b[2]), float(b[3])), str(b[4]))
            for b in pagina.get_text("blocks")
            if len(b) > 6 and b[6] == 0 and str(b[4]).strip()
        ]
    except Exception as exc:  # noqa: BLE001 - página sin texto extraíble
        log.debug("Sin bloques de texto en una página: %s", exc, exc_info=True)
        return []


FUENTES_MATEMATICAS: Final[tuple[str, ...]] = ("math", "cmmi", "cmsy", "cmex", "stix", "symbol")


ECUACION_HUECO_LINEAS: Final[float] = 16.0  # separación máxima entre líneas de una misma ecuación


# Word/MathType escribe cada símbolo suelto («(», «=», «x», «Bu»…), sin una sola
# línea que sea «casi toda matemática». Se reconoce por los fragmentos cortos
# alrededor de un símbolo de esas fuentes.
FUENTES_SIMBOLO: Final[tuple[str, ...]] = ("symbolmt", "mt-extra", "mtextra", "mt extra")


VINETAS_SYMBOL: Final[frozenset[str]] = frozenset("•·▪◦‣\uf0b7\uf0a7\uf0d8\uf0a8")


ECUACION_FRAGMENTO_MAXIMO: Final[int] = 6  # letras de un fragmento que es parte de una fórmula


ECUACION_FRAGMENTOS_MINIMO: Final[int] = 6  # fragmentos para que sea una ecuación y no un símbolo suelto


ECUACION_HUECO_MATRICES: Final[float] = 40.0  # separación máxima entre las partes de una misma fila de matrices


ECUACION_HUECO_FRAGMENTOS: Final[float] = 7.0  # separación máxima entre fragmentos de una misma fórmula


def _cajas_de_ecuacion(pagina: Any) -> list[Caja]:
    """
    Ecuaciones «de exposición» de la página: líneas escritas casi todas en una
    fuente matemática (Cambria Math, Computer Modern…), juntando las que están
    una bajo otra. Las fórmulas dentro de una frase no cuentan: en ellas la
    fuente matemática es una parte pequeña de la línea.
    """
    try:
        bloques = pagina.get_text("dict")["blocks"]
    except Exception as exc:  # noqa: BLE001 - página sin texto extraíble
        log.debug("Sin texto estructurado para buscar ecuaciones: %s", exc, exc_info=True)
        return []
    lineas: list[Caja] = []
    for bloque in bloques:
        for linea in bloque.get("lines", ()):
            spans = linea.get("spans", ())
            total = sum(len(s["text"].strip()) for s in spans)
            mates = sum(
                len(s["text"].strip()) for s in spans if any(f in s["font"].lower() for f in FUENTES_MATEMATICAS)
            )
            if total >= 5 and mates >= 3 and mates / total >= 0.4:
                x0, y0, x1, y1 = (float(v) for v in linea["bbox"])
                lineas.append((x0, y0, x1, y1))
    lineas.extend(_cajas_de_ecuacion_fragmentada(bloques))
    lineas.extend(_cajas_de_fraccion(pagina))
    return _fusionar(lineas, holgura=ECUACION_HUECO_LINEAS / 2)


def _cajas_de_fraccion(pagina: Any) -> list[Caja]:
    """
    Igualdades cortas con una fracción, como «G(s) = 1/(s(s−1))».

    Tienen tan pocos trozos, o tan pocas letras de fuente matemática, que no las
    reconoce ningún otro método. Se buscan por su forma: una raya corta con algo
    justo encima y justo debajo, y un «=» a su altura.
    """
    try:
        rayas = [d["rect"] for d in pagina.get_drawings()]
        palabras = [
            (cast(Caja, tuple(float(v) for v in p[:4])), str(p[4])) for p in pagina.get_text("words")
        ]
    except Exception as exc:  # noqa: BLE001 - página sin texto o sin dibujos
        log.debug("No he podido buscar fracciones: %s", exc, exc_info=True)
        return []

    def prosa(texto: str) -> bool:
        return re.search(r"[^\W\d_]{4,}", texto) is not None

    def pegada_a_prosa(caja: Caja) -> bool:
        """Una palabra suelta («a», «se») pegada a una palabra de la frase es de la frase."""
        for otra, texto in palabras:
            if otra != caja and prosa(texto):
                alto_comun = min(caja[3], otra[3]) - max(caja[1], otra[1])
                hueco = max(caja[0] - otra[2], otra[0] - caja[2])
                if alto_comun > (caja[3] - caja[1]) * 0.5 and 0 <= hueco <= 12:
                    return True
        return False

    resultado: list[Caja] = []
    for raya in rayas:
        if raya.height > 1.5 or not 8.0 <= raya.width <= 250.0:
            continue
        x0, x1, y = float(raya.x0), float(raya.x1), float(raya.y0 + raya.y1) / 2
        encima: list[Caja] = []
        debajo: list[Caja] = []
        for caja, texto in palabras:
            centro = (caja[1] + caja[3]) / 2
            if (
                caja[0] >= x0 - 4 and caja[2] <= x1 + 4 and 2 < abs(centro - y) <= 14
                and not prosa(texto) and not pegada_a_prosa(caja)
            ):
                (encima if centro < y else debajo).append(caja)
        iguales = [
            caja for caja, texto in palabras
            if "=" in texto and abs((caja[1] + caja[3]) / 2 - y) <= 6
            and (0 <= x0 - caja[2] <= 30 or 0 <= caja[0] - x1 <= 30)
        ]
        if not (encima and debajo and iguales):
            continue
        region: Caja = (x0, y - 1, x1, y + 1)
        for caja in (*encima, *debajo, *iguales):
            region = _union(region, caja)
        # El resto del miembro: lo que va seguido a su misma altura («G_p(z)»).
        crece = True
        while crece:
            crece = False
            for caja, texto in palabras:
                alto_comun = min(region[3], caja[3]) - max(region[1], caja[1])
                hueco = max(region[0] - caja[2], caja[0] - region[2])
                if (
                    not prosa(texto)
                    and alto_comun > (caja[3] - caja[1]) * 0.5
                    and 0 <= hueco <= 12
                    and not pegada_a_prosa(caja)
                ):
                    region = _union(region, caja)
                    crece = True
        resultado.append(region)
    return resultado


def _es_banda_de_rotulo(region: Caja, dentro: Sequence[tuple[Caja, str]], palabras: Sequence[Caja]) -> bool:
    """
    El fondo de color de un título: una franja de lado a lado con uno o dos renglones.

    Un logotipo pequeño pegado a la franja no la convierte en figura. Con
    columnas (una tabla, un esquema con rótulos) hay huecos grandes entre
    palabras de un mismo renglón, y eso lo distingue.
    """
    ancho, alto = region[2] - region[0], region[3] - region[1]
    franjas = [c for c, t in dentro if t == "vectorial" and c[2] - c[0] >= ancho * 0.7 and (c[3] - c[1] <= alto * 0.9 or c[3] - c[1] <= 80)]
    if not franjas:
        return False
    if any(t == "imagen" and _area(c) > _area(region) * 0.25 for c, t in dentro):
        return False  # una imagen grande dentro es una figura, no un fondo
    renglones: list[list[Caja]] = []
    for caja in sorted((c for c in palabras if _solapan(region, c) > 0), key=lambda c: c[1] + c[3]):
        if renglones and (caja[1] + caja[3]) / 2 < renglones[-1][-1][3]:
            renglones[-1].append(caja)
        else:
            renglones.append([caja])
    if not 1 <= len(renglones) <= 3:
        return False
    for renglon in renglones:
        seguidas = sorted(renglon)
        if any(b[0] - a[2] > 2.5 * (a[3] - a[1]) for a, b in zip(seguidas, seguidas[1:], strict=False)):
            return False
    return True


def _es_simbolo_de_formula(span: dict[str, Any]) -> bool:
    """
    ¿Es un signo de una fórmula escrita con MathType o el editor de ecuaciones?

    «Symbol» a secas la usa también Word para las viñetas, que no cuentan.
    """
    fuente = str(span["font"]).lower()
    if any(f in fuente for f in FUENTES_SIMBOLO):
        return True
    texto = str(span["text"]).strip()
    return "symbol" in fuente and bool(texto) and not set(texto) <= VINETAS_SYMBOL


def _cajas_de_ecuacion_fragmentada(bloques: Sequence[Any]) -> list[Caja]:
    """
    Ecuaciones escritas símbolo a símbolo (Word con MathType o con el editor
    de ecuaciones antiguo): decenas de líneas de una o dos letras repartidas
    en dos dimensiones. Se parte de los símbolos de las fuentes «Symbol» y
    «MT Extra» y se les suman los fragmentos cortos que tienen pegados.
    """
    fragmentos: list[tuple[Caja, bool]] = []  # (caja, es_simbolo)
    largas: list[Caja] = []
    for bloque in bloques:
        for linea in bloque.get("lines", ()):
            spans = linea.get("spans", ())
            texto = "".join(s["text"] for s in spans).strip()
            if not texto:
                continue
            caja: Caja = tuple(float(v) for v in linea["bbox"])  # type: ignore[assignment]
            # Una fila de números («0  −2  1  0») es parte de una matriz; una
            # frase, con palabras de cuatro letras o más, no.
            es_prosa = re.search(r"[^\W\d_]{4,}", texto) is not None
            if len(texto.replace(" ", "")) > ECUACION_FRAGMENTO_MAXIMO and (es_prosa or len(texto) > 40):
                largas.append(caja)
                continue
            simbolo = any(_es_simbolo_de_formula(s) for s in spans)
            fragmentos.append((caja, simbolo))
    if sum(1 for _c, simbolo in fragmentos if simbolo) < 2:
        return []
    # Se agrupan los fragmentos que se tocan (con una holgura corta).
    grupos: list[list[tuple[Caja, bool]]] = []
    for item in fragmentos:
        caja = item[0]
        ampliada = (
            caja[0] - ECUACION_HUECO_FRAGMENTOS, caja[1] - ECUACION_HUECO_FRAGMENTOS / 2,
            caja[2] + ECUACION_HUECO_FRAGMENTOS, caja[3] + ECUACION_HUECO_FRAGMENTOS / 2,
        )
        tocados = [g for g in grupos if any(_solapan(ampliada, c) > 0 for c, _s in g)]
        nuevo = [item]
        for g in tocados:
            nuevo.extend(g)
            grupos.remove(g)
        grupos.append(nuevo)
    # Cada grupo con su caja; los que comparten altura se unen (los números de
    # una matriz quedan entre el «=» y el vector, a más distancia que una letra).
    cajas_grupo: list[Caja] = []
    for grupo in grupos:
        union = grupo[0][0]
        for caja, _s in grupo[1:]:
            union = _union(union, caja)
        cajas_grupo.append(union)
    resultado: list[Caja] = []
    for union in _unir_a_la_misma_altura(cajas_grupo, ECUACION_HUECO_MATRICES):
        dentro = [(c, s_) for g in grupos for c, s_ in g if _solapan(union, c) > 0]
        if len(dentro) < ECUACION_FRAGMENTOS_MINIMO or not any(simbolo for _c, simbolo in dentro):
            continue
        # Un párrafo entero que pasa por debajo no es parte de la fórmula.
        if any(_solapan(union, larga) > _area(larga) * 0.3 for larga in largas):
            continue
        resultado.append(union)
    return resultado


def _unir_a_la_misma_altura(cajas: list[Caja], hueco: float) -> list[Caja]:
    """Une las cajas que comparten altura y están a poca distancia (matrices con su «=» y su vector)."""
    cajas = list(cajas)
    cambio = True
    while cambio:
        cambio = False
        for i, a in enumerate(cajas):
            for b in cajas[i + 1:]:
                alto_comun = min(a[3], b[3]) - max(a[1], b[1])
                menor = min(a[3] - a[1], b[3] - b[1])
                separacion = max(a[0] - b[2], b[0] - a[2])
                if menor > 0 and alto_comun >= menor * 0.5 and separacion <= hueco:
                    cajas.remove(a)
                    cajas.remove(b)
                    cajas.append(_union(a, b))
                    cambio = True
                    break
            if cambio:
                break
    return cajas


_PROSA = re.compile(r"[^\W\d_]{4,}")
_SOLO_LETRAS = re.compile(r"[^\W\d_]+[.,;:]?")


def _es_prosa(texto: str) -> bool:
    """¿Lleva una palabra de cuatro letras o más? Entonces es texto de una frase, no de una fórmula."""
    return _PROSA.search(texto) is not None


def _de_una_frase(caja: Caja, texto: str, con_prosa: Sequence[Caja]) -> bool:
    """¿Es una palabra suelta pegada a una frase, y no un símbolo de la fórmula?"""
    # «G(s)», «N−1» o «0.149(z+1)» llevan signos o cifras: son de la fórmula aunque haya texto al lado.
    if _SOLO_LETRAS.fullmatch(texto) is None:
        return False
    for otra in con_prosa:
        if otra == caja:
            continue
        alto_comun = min(caja[3], otra[3]) - max(caja[1], otra[1])
        hueco = max(caja[0] - otra[2], otra[0] - caja[2])
        if alto_comun > (caja[3] - caja[1]) * 0.5 and 0 <= hueco <= 12:
            return True
    return False


def _ajustar_a_palabras(region: Caja, base: Caja, palabras: Sequence[tuple[Caja, str]]) -> Caja:
    """
    Que el recorte de una ecuación no corte ninguna palabra por la mitad.

    Una palabra cortada se mete entera si es de la ecuación: está en su línea o
    es un símbolo corto (los límites «N−1» y «k=0» de un sumatorio, su propio
    signo). Si es de una frase (tiene al lado una palabra larga), se deja fuera
    moviendo el borde, sin pasar de la caja de la propia ecuación.
    """

    # Se miran una sola vez: antes cada palabra se comparaba con todas las demás en cada vuelta.
    con_prosa = [otra for otra, otro_texto in palabras if _es_prosa(otro_texto)]
    frases: dict[tuple[Caja, str], bool] = {}

    def de_una_frase(caja: Caja, texto: str) -> bool:
        clave = (caja, texto)
        if clave not in frases:
            frases[clave] = _de_una_frase(caja, texto, con_prosa)
        return frases[clave]

    for _ in range(4):
        cambio = False
        for caja, texto in palabras:
            area = _area(caja)
            visto = _solapan(region, caja)
            if area <= 0 or visto <= 0 or visto >= 0.98 * area:
                continue
            centro_y, centro_x = (caja[1] + caja[3]) / 2, (caja[0] + caja[2]) / 2
            if de_una_frase(caja, texto):
                if centro_y < base[1]:
                    nueva = (region[0], max(region[1], min(caja[3], base[1])), region[2], region[3])
                elif centro_y > base[3]:
                    nueva = (region[0], region[1], region[2], min(region[3], max(caja[1], base[3])))
                elif centro_x > base[2]:
                    nueva = (region[0], region[1], min(region[2], max(caja[0], base[2])), region[3])
                elif centro_x < base[0]:
                    nueva = (max(region[0], min(caja[2], base[0])), region[1], region[2], region[3])
                else:
                    continue
            elif base[1] <= centro_y <= base[3] or not _es_prosa(texto):
                nueva = _union(region, caja)
            else:
                continue
            cambio = cambio or nueva != region
            region = nueva
        # Los signos grandes (∫, Σ, Π) y sus límites son símbolos sueltos pegados al borde
        # que no llegan a tocarlo: se meten si no son de una frase.
        for caja, texto in palabras:
            if len(texto) > 2 or de_una_frase(caja, texto) or _solapan(region, caja) >= _area(caja) * 0.98:
                continue
            alto_comun = min(region[3], caja[3]) - max(region[1], caja[1])
            hueco = max(region[0] - caja[2], caja[0] - region[2])
            if alto_comun > (caja[3] - caja[1]) * 0.5 and 0 <= hueco <= 6 and base[1] - 14 <= caja[1] and caja[3] <= base[3] + 14:
                nueva = _union(region, caja)
                cambio = cambio or nueva != region
                region = nueva
        if not cambio:
            break
    return region


def _candidatas_de_ecuacion(
    pagina: Any, trozos: Sequence[tuple[Caja, str]], cabecera: Caja, pie: Caja
) -> list[tuple[Caja, str, str]]:
    """Cada ecuación de exposición como región recortable, con su marco y sus barras de fracción."""
    caja_pagina: Caja = tuple(float(v) for v in pagina.rect)  # type: ignore[assignment]
    area_pagina = _area(caja_pagina)
    resultado: list[tuple[Caja, str, str]] = []
    try:
        palabras = [(cast(Caja, tuple(float(v) for v in p[:4])), str(p[4])) for p in pagina.get_text("words")]
    except Exception as exc:  # noqa: BLE001 - página sin texto extraíble
        log.debug("Sin palabras para ajustar las ecuaciones: %s", exc, exc_info=True)
        palabras = []
    for base in _cajas_de_ecuacion(pagina):
        region = (base[0] - 6.0, base[1] - 4.0, base[2] + 6.0, base[3] + 4.0)
        # Barras de fracción, radicales, corchetes y el recuadro que la rodea.
        cambio = True
        while cambio:  # una pasada puede ampliar la región y tocar trozos que antes no tocaba
            cambio = False
            for caja, tipo in trozos:
                if tipo == "vectorial" and _area(caja) < area_pagina * 0.2 and _solapan(region, caja) > 0:
                    nueva = _union(region, caja)
                    cambio = cambio or nueva != region
                    region = nueva
        region = _ajustar_a_palabras(region, base, palabras)
        ancho, alto = region[2] - region[0], region[3] - region[1]
        if ancho < 40.0 or alto < 12.0 or _area(region) > area_pagina * 0.4:
            continue
        if (_solapan(region, cabecera) + _solapan(region, pie)) > _area(region) * 0.7:
            continue
        resultado.append((region, "ecuación", ""))
    # Una ecuación dentro de un recuadro que ya es otra ecuación: se queda la grande.
    unidas = _fusionar([r for r, _t, _x in resultado], holgura=-0.5)
    return [(region, "ecuación", "") for region in unidas]


def _con_sus_etiquetas(region: Caja, bloques: Sequence[tuple[Caja, str]], area_original: float) -> Caja:
    """
    Amplía la región para que no corte ningún texto por la mitad.

    Se absorben los bloques que la región ya toca (si no, saldrían recortados)
    y los que están pegados a un lado a la misma altura, que es donde van las
    etiquetas de un esquema. Un párrafo entero no se absorbe nunca: se
    reconoce porque es grande comparado con la figura.
    """
    for _ in range(2):  # dos pasadas: una etiqueta puede arrastrar a otra
        crecida = region
        for caja, texto in bloques:
            # Un rótulo es corto y pequeño. Un párrafo del cuerpo, aunque esté
            # pegado a la figura, no forma parte de ella: absorberlo convierte
            # la figura en un recorte de la página con el texto partido.
            if len(" ".join(texto.split())) > 80:
                continue
            grande = _area(caja) > area_original * 0.35
            if _solapan(region, caja) > 0:
                # Una fila de etiquetas («r(t)», «C(z)», «y(k)») es un solo bloque, ancho pero de una
                # línea de alto: es de la figura. Un párrafo, de varias líneas, no.
                if not grande or caja[3] - caja[1] <= 24:
                    crecida = _union(crecida, caja)
                continue
            if grande:
                continue
            # Pegada al lado y a la misma altura que la figura.
            alto_comun = min(region[3], caja[3]) - max(region[1], caja[1])
            if alto_comun <= 0 or alto_comun < (caja[3] - caja[1]) * 0.5:
                continue
            hueco = max(region[0] - caja[2], caja[0] - region[2])
            if 0 <= hueco <= 40:
                crecida = _union(crecida, caja)
        # Y un tope de crecimiento: los rótulos ensanchan un poco la figura, no
        # la convierten en media página. Si se pasa, se deja como estaba.
        if _area(crecida) > area_original * 1.6:
            break
        if crecida == region:
            break
        region = crecida
    return region


def _son_mitades_de_par(una: Caja, otra: Caja, rotulo: str, rotulo_otra: str) -> bool:
    """
    ¿Son las dos mitades de un par de figuras (la PNG y la vectorial de la misma gráfica)?

    Comparten pie, están a la misma altura y se pisan poco por los lados.
    """
    if not rotulo or rotulo != rotulo_otra:
        return False
    alto_comun = min(una[3], otra[3]) - max(una[1], otra[1])
    if alto_comun <= 0.5 * min(una[3] - una[1], otra[3] - otra[1]):
        return False
    pisada = min(una[2], otra[2]) - max(una[0], otra[0])
    return pisada <= 0.4 * min(una[2] - una[0], otra[2] - otra[0])


def _unir_solapadas(candidatas: list[tuple[Caja, str, str]]) -> list[tuple[Caja, str, str]]:
    """
    Une las regiones que se pisan: dos mitades de un mismo par de figuras son una sola.

    Si no se uniesen, cada recorte cortaría al otro. Se exige que la parte común
    sea una porción grande de la más pequeña, para no juntar figuras vecinas.
    """
    resultado: list[tuple[Caja, str, str]] = []
    for region, tipo, rotulo in candidatas:
        for i, (ya, tipo_ya, rotulo_ya) in enumerate(resultado):
            if _son_mitades_de_par(region, ya, rotulo, rotulo_ya) or _solapan(region, ya) > 0.25 * min(
                _area(region), _area(ya)
            ):
                tipo_union = tipo if tipo == tipo_ya else "mixta"
                resultado[i] = (_union(region, ya), tipo_union, rotulo_ya or rotulo)
                break
        else:
            resultado.append((region, tipo, rotulo))
    return resultado


def titulo_de_rotulo(rotulo: str) -> str:
    """
    El texto de un pie como título de diapositiva: sin «Figura 2.», y hasta la primera frase.

    «Figura 2. La misma gráfica en dos formatos, lado a lado.» → «La misma gráfica en dos formatos, lado a lado».
    """
    sin_prefijo = re.sub(r"^\s*(fig(?:\.|ura)?|tabla|cuadro|esquema|gr[áa]fic[ao]|imagen|diagrama)\s*\d*\s*[.:–-]?\s*", "", " ".join(rotulo.split()), flags=re.IGNORECASE)
    frase = re.split(r"(?<=[a-záéíóúñ)\]])\.(?=\s|$)", sin_prefijo, maxsplit=1)[0]
    return frase.strip(" .:")[:70]


def _rotulo_cercano(region: Caja, bloques: Sequence[tuple[Caja, str]]) -> str:
    """El rótulo («Figura 3: …») de una región: el que está justo debajo y, si no, encima."""
    for caja, texto in bloques:
        debajo = 0 <= caja[1] - region[3] <= 34
        encima = 0 <= region[1] - caja[3] <= 24
        horizontal = _solapan((region[0], caja[1], region[2], caja[3]), caja) > 0
        if (debajo or encima) and horizontal and PATRON_ROTULO.match(texto):
            return " ".join(texto.split())[:160]
    return ""


def _palabras_de(pagina: Any) -> list[Caja]:
    """Cajas de las palabras de la página (vacío si no tiene texto extraíble)."""
    try:
        return [cast(Caja, tuple(float(v) for v in p[:4])) for p in pagina.get_text("words")]
    except Exception as exc:  # noqa: BLE001 - página sin texto extraíble
        log.debug("Sin palabras en una página: %s", exc, exc_info=True)
        return []


def _tamano_admisible(region: Caja, area_pagina: float, rotulada: bool) -> bool:
    """¿Tienen la región un área, un lado y una proporción de figura?"""
    area = _area(region)
    ancho, alto = region[2] - region[0], region[3] - region[1]
    # Un esquema pequeño pero con su «Figura N» pegado es una figura de verdad (un lazo de
    # realimentación de una línea de alto): para eso se admite más pequeño.
    area_minima = FIGURA_AREA_MINIMA_ROTULADA if rotulada else FIGURA_AREA_MINIMA
    lado_minimo = FIGURA_LADO_MINIMO_ROTULADA_PT if rotulada else FIGURA_LADO_MINIMO_PT
    if area < area_pagina * area_minima or area > area_pagina * FIGURA_AREA_MAXIMA:
        return False
    if min(ancho, alto) < lado_minimo:
        return False
    proporcion = alto / ancho if ancho else 0.0
    return FIGURA_PROPORCION[0] <= proporcion <= FIGURA_PROPORCION[1]


def _tope_de_texto(vectoriales: int, rasteres: int, rotulada: bool) -> float:
    """
    Cuánto de la región puede ser texto. Depende de lo que haya dibujado: una tabla
    es casi todo texto y aun así es una figura, pero un párrafo dentro de un marco
    no lo es. Lo que los distingue es el número de trazos: una rejilla lleva unos
    cuantos; un recuadro, cuatro.
    """
    if vectoriales >= 5:
        tope = 1.30  # tabla o esquema rotulado: el texto vive dentro
    elif rasteres:
        tope = 0.60  # imagen con su pie o sus etiquetas
    else:
        tope = 0.30  # cuatro trazos y mucho texto: un párrafo enmarcado
    if rotulada:
        tope = max(tope, 0.60)  # un esquema con su «Figura N» tiene las etiquetas dentro
    return tope


def _candidata_de_region(
    region: Caja,
    trozos: list[tuple[Caja, str]],
    bloques: list[tuple[Caja, str]],
    palabras: list[Caja],
    area_pagina: float,
    cabecera: Caja,
    pie: Caja,
) -> tuple[Caja, str, str] | None:
    """La candidata (caja, tipo, rótulo) de una región de trazos, o None si no es una figura."""
    area = _area(region)
    rotulada = _rotulo_cercano(region, bloques) != ""
    if not _tamano_admisible(region, area_pagina, rotulada):
        return None
    # Lo que vive casi entero en la cabecera o en el pie es membrete.
    if (_solapan(region, cabecera) + _solapan(region, pie)) > area * 0.7:
        return None
    # Una raya no tiene área, así que se mira por su centro y no por el solape.
    dentro = [
        (caja, tipo) for caja, tipo in trozos
        if region[0] - 1 <= (caja[0] + caja[2]) / 2 <= region[2] + 1
        and region[1] - 1 <= (caja[1] + caja[3]) / 2 <= region[3] + 1
    ]
    if _es_banda_de_rotulo(region, dentro, palabras):
        return None
    dentro = [(caja, tipo) for caja, tipo in trozos if _solapan(region, caja) > 0]
    vectoriales = sum(1 for _, tipo in dentro if tipo == "vectorial")
    cubierto = sum(_solapan(region, caja) for caja, _ in bloques)
    if cubierto > area * _tope_de_texto(vectoriales, len(dentro) - vectoriales, rotulada):
        return None

    tipos = {tipo for _, tipo in dentro}
    tipo = "mixta" if len(tipos) > 1 else next(iter(tipos), "imagen")

    # Las etiquetas de un esquema («Nivel de Usuario», «Llamadas del
    # Sistema») son bloques de texto, no trazos, así que quedan fuera de la
    # región y el recorte las parte por la mitad. Se absorben: las que toca
    # la región y las que están pegadas a su lado, a la misma altura.
    region = _con_sus_etiquetas(region, bloques, area)
    # El rótulo («Figura 3: …») se busca justo debajo, y si no, encima.
    return region, tipo, _rotulo_cercano(region, bloques)


def _anadir_ecuaciones(
    candidatas: list[tuple[Caja, str, str]],
    pagina: Any,
    trozos: list[tuple[Caja, str]],
    cabecera: Caja,
    pie: Caja,
) -> None:
    """
    Añade las ecuaciones a las candidatas. Una ecuación no es mobiliario ni un
    esquema: va aparte, con menos puntuación, para que un diagrama de la misma
    página gane siempre.
    """
    for region, tipo, rotulo in _candidatas_de_ecuacion(pagina, trozos, cabecera, pie):
        for i, (ya, tipo_ya, rotulo_ya) in enumerate(candidatas):
            if _solapan(region, ya) > _area(region) * 0.3:
                # La fórmula es parte de ese esquema (sus resultados, sus
                # etiquetas): se incorpora, no se ofrece aparte.
                candidatas[i] = (_union(ya, region), tipo_ya, rotulo_ya)
                break
        else:
            candidatas.append((region, tipo, rotulo))


def _candidatas(pagina: Any, con_ecuaciones: bool = True) -> list[tuple[Caja, str, str]]:
    """
    Regiones de la página que pueden ser una figura: (caja, tipo, rótulo).

    Aquí solo se hace geometría —no se rasteriza nada—, porque esto también lo
    usa la pasada que detecta el logotipo repetido de la cabecera.
    """
    caja_pagina: Caja = tuple(float(v) for v in pagina.rect)  # type: ignore[assignment]
    area_pagina = _area(caja_pagina)
    if area_pagina <= 0:
        return []
    alto_pagina = caja_pagina[3] - caja_pagina[1]
    banda = alto_pagina * FIGURA_MARGEN_CABECERA
    cabecera = (caja_pagina[0], caja_pagina[1], caja_pagina[2], caja_pagina[1] + banda)
    pie = (caja_pagina[0], caja_pagina[3] - banda, caja_pagina[2], caja_pagina[3])

    trozos = _trozos_graficos(pagina)
    # Una página sin ningún trazo puede tener ecuaciones: son solo texto.
    if not trozos and not con_ecuaciones:
        return []
    bloques = _bloques_de_texto(pagina)
    palabras = _palabras_de(pagina)

    candidatas: list[tuple[Caja, str, str]] = []
    for region in _fusionar([caja for caja, _ in trozos], holgura=12.0):
        candidata = _candidata_de_region(region, trozos, bloques, palabras, area_pagina, cabecera, pie)
        if candidata is not None:
            candidatas.append(candidata)
    candidatas = _unir_solapadas(candidatas)
    if con_ecuaciones:
        _anadir_ecuaciones(candidatas, pagina, trozos, cabecera, pie)
    return candidatas


def _puntuar(region: Caja, tipo: str, rotulo: str, caja_pagina: Caja) -> float:
    """Cuánto promete una región como figura de diapositiva."""
    area_pagina = _area(caja_pagina) or 1.0
    ancho, alto = region[2] - region[0], region[3] - region[1]
    puntos = 100.0 * _area(region) / area_pagina
    if tipo in {"vectorial", "mixta"}:
        puntos += 12.0  # un esquema explica más que una foto de adorno
    elif tipo == "ecuación":
        puntos -= 4.0  # vale como figura solo si la página no trae nada mejor
    if rotulo:
        puntos += 18.0  # si el autor la ha rotulado, es que importa
    proporcion = alto / ancho if ancho else 1.0
    if tipo != "ecuación" and (proporcion < 0.25 or proporcion > 4.0):
        puntos -= 15.0  # tiras muy alargadas: casi siempre adorno (una ecuación es así)
    centro = (region[0] + region[2]) / 2
    if abs(centro - (caja_pagina[0] + caja_pagina[2]) / 2) < (caja_pagina[2] - caja_pagina[0]) * 0.12:
        puntos += 6.0  # centrada en la caja de texto
    return puntos


# El SVG de cada figura que se ha entregado como PNG, por la huella SHA-1 de ese PNG.
# `imagen_de_pagina` devuelve solo bytes (lo que consume el montaje); el SVG viaja
# aparte y el montaje lo recoge con `svg_de_figura` si la figura sigue siendo la
# misma. Si la figura se ha recortado o sustituido, los bytes cambian y el SVG ya
# no se encuentra: justo lo que se quiere, porque ya no sería la misma imagen.
_SVG_DE_PNG: dict[str, bytes] = {}


# El rótulo («Figura 3: …») de cada figura entregada, por la huella de sus bytes, para
# el texto alternativo. Igual que el SVG, viaja aparte porque `imagen_de_pagina` solo
# devuelve bytes. Aquí sí vale una figura recortada: sigue siendo la misma figura.
_ROTULO_DE_PNG: dict[str, str] = {}


# Las figuras entregadas que son una ecuación: (ancho de su región, cuerpo de letra),
# en puntos del PDF, para poder escribirla como ecuación del mismo tamaño.
_ECUACION_DE_PNG: dict[str, tuple[float, float]] = {}


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 4 ter. CÓDIGO Y TABLAS DEL PDF                                           ║
# ╚═══════════════════════════════════════════════════════════════════════════╝
#
# El modelo lee bien el código y las tablas, pero al copiarlos puede perder la
# sangría (en Python lo es todo) o bailar una celda; y en modo «texto» solo le
# llega el texto plano. Por eso se extraen aquí con PyMuPDF: el código, por la
# letra monoespaciada y la posición de cada trozo; las tablas, con su detector.
# Se le pasan al modelo y, al terminar, lo suyo se contrasta con esto.


@dataclass(slots=True)
class Extracto:
    """Un listado o una tabla tal como están en una página."""

    pagina: int
    tipo: str  # «codigo» o «tabla»
    caja: Caja
    codigo: str = ""
    lenguaje: str = ""
    filas: list[list[str]] = field(default_factory=list)


_EXTRACTOS: dict[tuple[str, str | None, float, int], list[Extracto]] = {}
