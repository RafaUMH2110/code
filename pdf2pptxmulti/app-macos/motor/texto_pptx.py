"""
Módulo `texto_pptx` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from typing import Final
from typing import NamedTuple
from collections.abc import Sequence

from .terceros import (  # noqa: F401
    Pt,
    etree,
    qn,
)

from .figuras_regiones import (
    Caja,
)
from .utiles import (
    rgb,
)

# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 7 bis. PDF QUE VIENE DE UN POWERPOINT: COPIA DIAPOSITIVA A DIAPOSITIVA    ║
# ╚═══════════════════════════════════════════════════════════════════════════╝
#
# Si el PDF ya es una presentación exportada, no hay nada que resumir: cada
# página se rehace como una diapositiva, sin llamar a la API. El texto va en
# cuadros editables en su sitio; las tablas, como tablas; y todo lo dibujado
# (fotos, esquemas, fondos, fórmulas) como imágenes, renderizadas de una copia
# de la página a la que antes se le ha quitado el texto ya convertido.

_VINETAS: Final[str] = "•◦▪▫‣–—-●○■□◆◇➢➤➔→⚫✓✔·"


_FUENTE_FORMULA: Final[re.Pattern[str]] = re.compile(
    r"math|mtextra|cmmi|cmsy|cmex|msam|msbm|euclid", re.IGNORECASE
)


_FUENTES_CONOCIDAS: Final[dict[str, str]] = {
    "arial": "Arial", "arialnarrow": "Arial Narrow", "calibri": "Calibri",
    "calibrilight": "Calibri Light", "timesnewroman": "Times New Roman", "times": "Times New Roman",
    "couriernew": "Courier New", "courier": "Courier New", "segoeui": "Segoe UI",
    "centurygothic": "Century Gothic", "trebuchet": "Trebuchet MS", "trebuchetms": "Trebuchet MS",
    "gillsans": "Gill Sans MT", "helvetica": "Arial", "aptos": "Aptos",
}


@dataclass(slots=True)
class ResultadoCopia:
    """Lo que ha salido de copiar un PDF que venía de un PowerPoint."""

    salida: Path
    diapositivas: int
    imagenes: int
    ecuaciones: int = 0  # las que han salido como ecuación editable


@dataclass(slots=True)
class _Fila:
    """Un renglón: sus trozos de izquierda a derecha."""

    trozos: list[dict[str, Any]]
    x0: float
    x1: float
    y0: float
    y1: float
    base: float
    tamano: float
    suelta: bool = False  # renglón junto a una ecuación en línea: no se junta con otros


def _familia(fuente: str) -> str:
    """«ABCDEF+TimesNewRomanPS-BoldMT» → «Times New Roman»."""
    nombre = re.split(r"[-,]", fuente.split("+")[-1])[0]
    nombre = re.sub(r"(PSMT|MT|PS)$", "", nombre) or "Calibri"
    return _FUENTES_CONOCIDAS.get(nombre.lower(), re.sub(r"(?<=[a-z])(?=[A-Z])", " ", nombre))


def _es_vineta(trozo: dict[str, Any]) -> bool:
    texto = trozo["text"].strip()
    simbolo = bool(re.search(r"wingdings|symbol", str(trozo["font"]), re.IGNORECASE))
    return len(texto) == 1 and (texto in _VINETAS or simbolo)


def _sin_control(texto: str) -> str:
    return re.sub(r"[\x00-\x08\x0b-\x1f￾￿]", "", texto.replace("\t", " "))


def _dentro(caja: Sequence[float], zona: Sequence[float]) -> bool:
    x, y = (caja[0] + caja[2]) / 2, (caja[1] + caja[3]) / 2
    return zona[0] <= x <= zona[2] and zona[1] <= y <= zona[3]


_FUNCIONES_MATEMATICAS: Final[frozenset[str]] = frozenset(
    {"sen", "sin", "cos", "tan", "tg", "log", "ln", "exp", "min", "max", "lim", "det", "arg", "sup", "inf", "mod"}
)


def _es_prosa(texto: str) -> bool:
    """¿Hay alguna palabra de verdad (tres letras o más, que no sea «sen», «log»…)?"""
    return any(p.lower() not in _FUNCIONES_MATEMATICAS for p in re.findall(r"[^\W\d_]{3,}", texto))


def _ecuaciones_en_linea(trozos: Sequence[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """
    Tramos de una línea de texto que son fórmula: spans de fuente matemática
    seguidos (con, entre ellos, signos o letras sueltas como «(» o «=»).

    Devuelve la lista de tramos; cada uno es la lista de sus spans. Los signos
    sueltos de los extremos se quedan como texto.
    """
    tramos: list[list[dict[str, Any]]] = []
    actual: list[dict[str, Any]] = []
    for s in trozos:
        es_formula = bool(_FUENTE_FORMULA.search(str(s["font"])))
        suelto = not es_formula and len(s["text"].strip()) <= 3 and not _es_prosa(s["text"])
        if es_formula or (suelto and actual):
            actual.append(s)
        else:
            if actual:
                tramos.append(actual)
            actual = []
    if actual:
        tramos.append(actual)
    resultado = []
    for tramo in tramos:
        while tramo and not _FUENTE_FORMULA.search(str(tramo[-1]["font"])):
            tramo = tramo[:-1]
        if tramo:
            resultado.append(tramo)
    return resultado


class _Clasificadas(NamedTuple):
    """Lo que sale de repartir las líneas de una página según su contenido."""

    convertibles: list[dict[str, Any]]  # spans que pasan a texto editable
    como_imagen: list[Caja]  # lo escrito que se queda en imagen (girado, ilegible, fórmula)
    formulas: list[tuple[Caja, float]]  # cajas de fórmula con el tamaño de su letra
    cortes: list[Caja]  # fórmulas en línea: el texto no puede cruzarlas
    mixtas: set[int]  # spans de líneas con fórmula en línea


def _clasificar_lineas(pagina: Any, excluidas: Sequence[Caja]) -> _Clasificadas:
    """Reparte cada línea de la página: texto, fórmula en línea, fórmula entera o imagen."""
    clasificadas = _Clasificadas([], [], [], [], set())
    for bloque in pagina.get_text("dict").get("blocks", []):
        for linea in bloque.get("lines", []):
            trozos = [s for s in linea.get("spans", []) if s.get("text", "").strip()]
            if trozos:
                _clasificar_linea(linea, trozos, excluidas, clasificadas)
    return clasificadas


def _caja_de(trozos: Sequence[dict[str, Any]]) -> Caja:
    """La caja que contiene a todos esos trozos."""
    return (
        min(s["bbox"][0] for s in trozos), min(s["bbox"][1] for s in trozos),
        max(s["bbox"][2] for s in trozos), max(s["bbox"][3] for s in trozos),
    )


def _fuera_de(trozos: Sequence[dict[str, Any]], excluidas: Sequence[Caja]) -> list[dict[str, Any]]:
    """Los trozos que no caen dentro de una zona excluida (tabla, código…)."""
    return [s for s in trozos if not any(_dentro(s["bbox"], z) for z in excluidas)]


def _es_de_formula(trozo: dict[str, Any]) -> bool:
    return _FUENTE_FORMULA.search(str(trozo["font"])) is not None


def _clasificar_linea(
    linea: dict[str, Any], trozos: list[dict[str, Any]], excluidas: Sequence[Caja], salida: _Clasificadas
) -> None:
    """Añade a `salida` los trozos de una línea donde corresponda."""
    girada = abs(linea.get("dir", (1, 0))[1]) > 0.02
    formula = any(_es_de_formula(s) for s in trozos)
    ilegible = any("�" in s["text"] for s in trozos)
    if girada or ilegible or not formula:
        if girada or formula or ilegible:
            salida.como_imagen.append(tuple(linea["bbox"]))
        else:
            salida.convertibles.extend(_fuera_de(trozos, excluidas))
        return
    if not _es_prosa(" ".join(s["text"] for s in trozos if not _es_de_formula(s))):
        salida.formulas.append((tuple(linea["bbox"]), float(max(x["size"] for x in trozos))))
        return
    # Texto con fórmulas dentro: el texto pasa a editable y cada fórmula queda en su sitio.
    tramos = _ecuaciones_en_linea(trozos)
    en_formula = {id(s) for tramo in tramos for s in tramo}
    for tramo in tramos:
        caja = _caja_de(tramo)
        salida.formulas.append((caja, float(max(x["size"] for x in tramo))))
        salida.cortes.append(caja)
    texto = [s for s in trozos if id(s) not in en_formula]
    salida.mixtas.update(id(s) for s in texto)
    salida.convertibles.extend(_fuera_de(texto, excluidas))


def _grupos_por_renglon(convertibles: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Agrupa los trozos que están a la misma altura (la misma línea de texto)."""
    convertibles.sort(key=lambda s: (s["origin"][1], s["origin"][0]))
    grupos: list[list[dict[str, Any]]] = []
    for trozo in convertibles:
        if grupos and abs(trozo["origin"][1] - grupos[-1][0]["origin"][1]) <= 0.3 * trozo["size"]:
            grupos[-1].append(trozo)
        else:
            grupos.append([trozo])
    return grupos


def _filas_de(grupos: Sequence[list[dict[str, Any]]], cortes: Sequence[Caja], mixtas: set[int]) -> list[_Fila]:
    """Parte cada línea en renglones (un hueco grande o una fórmula en línea separa columnas)."""
    filas: list[_Fila] = []
    for grupo in grupos:
        grupo.sort(key=lambda s: s["bbox"][0])
        tramos = [[grupo[0]]]
        for trozo in grupo[1:]:
            previo = tramos[-1][-1]
            hueco = trozo["bbox"][0] - previo["bbox"][2]
            # Un hueco grande separa columnas; tras una viñeta es la sangría.
            cruza = any(
                c[0] >= previo["bbox"][2] - 1 and c[2] <= trozo["bbox"][0] + 1
                and min(c[3], trozo["bbox"][3]) - max(c[1], trozo["bbox"][1]) > 0
                for c in cortes
            )
            if (hueco > 2.5 * trozo["size"] or cruza) and not (len(tramos[-1]) == 1 and _es_vineta(previo)):
                tramos.append([trozo])
            else:
                tramos[-1].append(trozo)
        for tramo in tramos:
            principal = max(tramo, key=lambda s: len(s["text"]))
            filas.append(
                _Fila(
                    tramo,
                    min(s["bbox"][0] for s in tramo),
                    max(s["bbox"][2] for s in tramo),
                    min(s["bbox"][1] for s in tramo),
                    max(s["bbox"][3] for s in tramo),
                    float(principal["origin"][1]),
                    float(principal["size"]),
                    any(id(s) in mixtas for s in tramo),
                )
            )
    return filas


def _renglones(
    pagina: Any, excluidas: Sequence[Caja]
) -> tuple[list[_Fila], list[Caja], list[tuple[Caja, float]]]:
    """
    Renglones que pasan a texto, cajas de lo escrito que se queda en imagen y,
    aparte, las cajas de las fórmulas con el tamaño de su letra (candidatas a
    ecuación editable; si no se convierten, se quedan en imagen).

    Una línea que es toda fórmula se queda entera como imagen. Una línea con
    texto y fórmulas dentro («para que el orden de E(z⁻¹) sea mínimo…») pasa a
    texto editable, y solo cada fórmula se queda como imagen, en su sitio: en
    una diapositiva no se puede meter una imagen dentro de una frase, así que
    el texto se parte en trozos con la ecuación en el hueco.
    """
    clasificadas = _clasificar_lineas(pagina, excluidas)
    grupos = _grupos_por_renglon(clasificadas.convertibles)
    filas = _filas_de(grupos, clasificadas.cortes, clasificadas.mixtas)
    return filas, clasificadas.como_imagen, clasificadas.formulas


def _cuadros(filas: Sequence[_Fila]) -> list[list[_Fila]]:
    """Reúne en un mismo cuadro los renglones seguidos y alineados."""
    cuadros: list[list[_Fila]] = []
    for fila in sorted(filas, key=lambda f: (f.base, f.x0)):
        for cuadro in cuadros:
            ultima, izquierda = cuadro[-1], min(f.x0 for f in cuadro)
            if fila.suelta or ultima.suelta:
                continue
            salto = fila.base - ultima.base
            alineada = -2 <= fila.x0 - izquierda <= 5 * fila.tamano or abs(
                (fila.x0 + fila.x1) - (ultima.x0 + ultima.x1)
            ) < 4
            if (
                0 < salto <= 2.1 * max(fila.tamano, ultima.tamano)
                and 0.74 <= fila.tamano / ultima.tamano <= 1.35
                and alineada
                and fila.x0 < max(f.x1 for f in cuadro)
            ):
                cuadro.append(fila)
                break
        else:
            cuadros.append([fila])
    return cuadros


def _sangria_de(fila: _Fila) -> tuple[str, float, list[dict[str, Any]]]:
    """(viñeta o número, dónde empieza el texto, trozos sin la viñeta)."""
    primero = fila.trozos[0]
    texto = primero["text"].strip()
    if len(fila.trozos) > 1 and (_es_vineta(primero) or re.fullmatch(r"\d{1,2}[.)]", texto)):
        resto = fila.trozos[1:]
        return texto, float(resto[0]["bbox"][0]), resto
    unida = re.match(r"(\s*)([•◦▪▫‣–●■➢✓])\s+", primero["text"])
    if unida:
        corto = {**primero, "text": primero["text"][unida.end() :]}
        # Los espacios de delante son la sangría del nivel.
        marca_x = fila.x0 + len(unida.group(1)) * fila.tamano * 0.25
        fila.x0 = marca_x
        return unida.group(2), marca_x + fila.tamano * 0.8, [corto, *fila.trozos[1:]]
    return "", fila.x0, fila.trozos


def _parrafos_de(cuadro: Sequence[_Fila]) -> list[dict[str, Any]]:
    """Une los renglones cortados por el ancho; cada viñeta abre un párrafo."""
    derecha = max(f.x1 for f in cuadro)
    parrafos: list[dict[str, Any]] = []
    for fila in cuadro:
        marca, x_texto, trozos = _sangria_de(fila)
        previo = parrafos[-1] if parrafos else None
        if previo is not None and not marca:
            ultima: _Fila = previo["filas"][-1]
            palabra = trozos[0]["text"].split()[0] if trozos[0]["text"].split() else ""
            ancho_palabra = len(palabra) * fila.tamano * 0.5
            # La continuación empieza bajo el texto o, sin sangría francesa, bajo la viñeta.
            encaja = abs(x_texto - previo["x_texto"]) < 3 or (
                bool(previo["marca"]) and previo["x"] - 3 <= x_texto <= previo["x_texto"] + fila.tamano
            )
            seguida = (
                encaja
                and abs(fila.tamano - ultima.tamano) < 1
                and ultima.x1 + ancho_palabra >= derecha - fila.tamano
            )
            if seguida:
                previo["filas"].append(fila)
                previo["lineas"].append(trozos)
                continue
        parrafos.append(
            {"marca": marca, "x": fila.x0, "x_texto": x_texto, "filas": [fila], "lineas": [trozos]}
        )
    return parrafos


def _vineta_xml(parrafo: Any, marca: str, sangria: float, retroceso: float, fuente: str) -> None:
    """Viñeta o numeración de PowerPoint, con su sangría francesa."""
    ppr = parrafo._p.get_or_add_pPr()
    ppr.set("marL", str(int(Pt(sangria))))
    ppr.set("indent", str(int(-Pt(retroceso))))
    if not marca:
        return
    numero = re.fullmatch(r"(\d{1,2})([.)])", marca)
    if numero:
        auto = etree.SubElement(ppr, qn("a:buAutoNum"))
        auto.set("type", "arabicPeriod" if numero.group(2) == "." else "arabicParenR")
        auto.set("startAt", numero.group(1))
        return
    # Las viñetas de Wingdings llegan como códigos privados que otra letra no tiene.
    etree.SubElement(ppr, qn("a:buFont")).set("typeface", "Arial")
    etree.SubElement(ppr, qn("a:buChar")).set("char", "•" if marca >= "" or marca < "·" else marca)


def _escribir_tramo(
    parrafo: Any, trozo: dict[str, Any], texto: str, escala: float, enlaces: Sequence[tuple[Caja, str]]
) -> None:
    if not texto:
        return
    tramo = parrafo.add_run()
    tramo.text = texto
    letra = tramo.font
    letra.size = Pt(max(1.0, round(float(trozo["size"]) * escala * 2) / 2))
    fuente, marcas = str(trozo["font"]), int(trozo.get("flags", 0))
    letra.name = _familia(fuente)
    letra.bold = bool(marcas & 16) or "bold" in fuente.lower()
    letra.italic = bool(marcas & 2) or bool(re.search(r"italic|oblique", fuente, re.IGNORECASE))
    letra.color.rgb = rgb(f"{int(trozo.get('color', 0)) & 0xFFFFFF:06X}")
    if marcas & 1:
        letra._rPr.set("baseline", "30000")
    for caja, destino in enlaces:
        if _dentro(trozo["bbox"], caja):
            tramo.hyperlink.address = destino
            break


NS_A14: Final[str] = "http://schemas.microsoft.com/office/drawing/2010/main"


NS_MC: Final[str] = "http://schemas.openxmlformats.org/markup-compatibility/2006"


ECUACIONES_DPI: Final[int] = 250


ECUACIONES_ANCHO_MAXIMO: Final[int] = 1400  # píxeles de la imagen que viaja al modelo
