"""
Módulo `ecuaciones` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import re
from pathlib import Path
from typing import Any
from typing import Final
from collections.abc import Sequence

from .terceros import (  # noqa: F401
    MSO_ANCHOR,
    MSO_AUTO_SIZE,
    PP_ALIGN,
    etree,
)

from . import cliente as _cliente
from .configuracion import (
    carpeta_de_datos,
    log,
)
from .datos import (
    Cancelado,
    Config,
    ErrorDeUso,
)
from .texto_pptx import (
    NS_A14,
    NS_MC,
)

# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 7 ter. ECUACIONES EDITABLES                                               ║
# ╚═══════════════════════════════════════════════════════════════════════════╝
#
# Con `ecuaciones_editables`, cada fórmula que la copia habría dejado como
# imagen se manda al modelo (que la lee como imagen y la escribe en LaTeX), el
# LaTeX se pasa a MathML y de ahí a OMML, que es el formato de las ecuaciones de
# PowerPoint, y se coloca en su sitio como una ecuación de verdad.
#
# PowerPoint guarda las ecuaciones dentro de `mc:AlternateContent`: la rama
# `a14` lleva la ecuación y la rama de reserva, para los programas que no la
# entienden (Keynote, Google Slides, LibreOffice), lleva su imagen. Así ninguna
# versión pierde la fórmula. Si una ecuación no se puede leer o convertir, se
# queda como imagen, como antes.

NS_MATE: Final[str] = "http://schemas.openxmlformats.org/officeDocument/2006/math"


NS_DML: Final[str] = "http://schemas.openxmlformats.org/drawingml/2006/main"


ECUACIONES_POR_LLAMADA: Final[int] = 12


ESQUEMA_ECUACIONES: Final[dict[str, Any]] = {
    "type": "object",
    "properties": {
        "ecuaciones": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "latex": {"type": "string"},
                    "legible": {"type": "boolean"},
                },
                "required": ["id", "latex", "legible"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["ecuaciones"],
    "additionalProperties": False,
}


PROMPT_ECUACIONES: Final[str] = """\
Eres un transcriptor de ecuaciones. Recibes imágenes recortadas de fórmulas de
un documento técnico y devuelves cada una escrita en LaTeX.

Reglas:
1. Transcribe exactamente lo que se ve: ni simplifiques, ni resuelvas, ni completes.
2. Sin delimitadores (nada de $, \\[ ni \\( ) y sin \\displaystyle, \\label, \\tag, \\nonumber
   ni entornos align o equation. Una sola línea de LaTeX por ecuación; si la imagen tiene
   varias líneas, usa una matriz (\\begin{matrix}…\\end{matrix}) solo si de verdad lo es.
3. Usa órdenes básicas: \\frac, \\sqrt, ^, _, \\sum, \\int, \\prod, \\lim, letras
   griegas, \\left y \\right, \\cdot, \\times, \\pm, \\leq, \\geq, \\neq, \\approx,
   \\infty, \\partial, \\nabla, \\vec, \\hat, \\bar, \\dot, \\overline, \\mathbf,
   \\mathrm y las matrices pmatrix, bmatrix y matrix. El texto dentro de una fórmula, con \\text{}.
4. Respeta la tipografía: variables en cursiva (por defecto), funciones y unidades en
   recto (\\operatorname{sen}, \\mathrm{kg}), vectores y matrices en negrita (\\mathbf).
5. Los superíndices como z^{-1} van siempre con llaves.
6. Si la imagen no es una fórmula, está cortada o no se lee con seguridad, devuelve
   legible=false y latex vacío: es mejor no inventar nada.
Devuelve un elemento por imagen, con el mismo id que se te dio."""


_aviso_ecuaciones = False


def _herramientas_de_ecuaciones() -> tuple[Any, Any] | None:
    """(latex2mathml.converter, mathml2omml), o None —avisando una vez— si faltan."""
    global _aviso_ecuaciones
    try:
        import latex2mathml.converter as a_mathml
        import mathml2omml as a_omml
    except ImportError:
        if not _aviso_ecuaciones:
            _aviso_ecuaciones = True
            log.warning(
                "⚠ Faltan latex2mathml y mathml2omml: las ecuaciones se quedan como imagen.\n"
                "  Instálalos con:  python -m pip install latex2mathml mathml2omml"
            )
        return None
    return a_mathml, a_omml


def latex_a_omml(
    latex: str, tamano: float, herramientas: tuple[Any, Any] | None = None, color: str = ""
) -> Any | None:
    """
    Una ecuación de PowerPoint (elemento `m:oMath`) a partir de LaTeX, o None si no se puede.

    `tamano` es el cuerpo de letra en puntos. Cada tramo lleva su `a:rPr` con
    Cambria Math, que es lo que PowerPoint escribe él mismo. Sin `color`
    (hexadecimal) la ecuación toma el del tema.
    """
    herramientas = herramientas or _herramientas_de_ecuaciones()
    if herramientas is None or not latex.strip():
        return None
    a_mathml, a_omml = herramientas
    try:
        xml = a_omml.convert(a_mathml.convert(latex))
        raiz = etree.fromstring(f'<raiz xmlns:m="{NS_MATE}" xmlns:a="{NS_DML}">{xml}</raiz>')
    except Exception as exc:  # noqa: BLE001 - el LaTeX del modelo puede traer cualquier cosa
        log.debug("LaTeX que no se convierte (%s): %r", exc, latex, exc_info=True)
        return None
    ecuacion = raiz.find(f"{{{NS_MATE}}}oMath")
    tramos = list(raiz.iter(f"{{{NS_MATE}}}r"))
    if ecuacion is None or not tramos:
        return None
    for tramo in tramos:
        texto = tramo.find(f"{{{NS_MATE}}}t")
        if texto is None:
            continue
        rpr = etree.Element(f"{{{NS_DML}}}rPr")
        rpr.set("lang", "es-ES")
        rpr.set("sz", str(max(100, int(round(tamano * 100)))))
        if color:
            relleno = etree.SubElement(rpr, f"{{{NS_DML}}}solidFill")
            etree.SubElement(relleno, f"{{{NS_DML}}}srgbClr").set("val", color.lstrip("#").upper())
        letra = etree.SubElement(rpr, f"{{{NS_DML}}}latin")
        letra.set("typeface", "Cambria Math")
        letra.set("panose", "02040503050406030204")
        letra.set("pitchFamily", "18")
        letra.set("charset", "0")
        texto.addprevious(rpr)
    return ecuacion


def _ruta_cache_ecuaciones() -> Path:
    return carpeta_de_datos() / "ecuaciones.json"


def _leer_cache_ecuaciones() -> dict[str, str]:
    try:
        datos = json.loads(_ruta_cache_ecuaciones().read_text(encoding="utf-8"))
        return {str(k): str(v) for k, v in datos.items()} if isinstance(datos, dict) else {}
    except (OSError, ValueError):
        return {}


def _guardar_cache_ecuaciones(cache: dict[str, str]) -> None:
    try:
        ruta = _ruta_cache_ecuaciones()
        ruta.parent.mkdir(parents=True, exist_ok=True)
        recientes = dict(list(cache.items())[-5000:])
        ruta.write_text(json.dumps(recientes, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        log.debug("No he podido guardar la caché de ecuaciones: %s", exc)


def transcribir_ecuaciones(
    cliente: Any, cfg: Config, imagenes: Sequence[bytes], etiqueta: str = "ecuaciones"
) -> list[str | None]:
    """
    LaTeX de cada imagen (PNG), o None si el modelo no la lee con seguridad.

    Lo ya transcrito no se vuelve a pedir: la caché va por huella de la imagen
    y modelo. Las imágenes viajan en grupos de `ECUACIONES_POR_LLAMADA`.
    """
    cache = _leer_cache_ecuaciones() if cfg.cache else {}
    claves = [hashlib.sha256(img).hexdigest() + "|" + cfg.modelo for img in imagenes]
    resultado: list[str | None] = [cache.get(k) or None for k in claves]
    pendientes = [i for i, r in enumerate(resultado) if r is None and claves[i] not in cache]
    for trozo in range(0, len(pendientes), ECUACIONES_POR_LLAMADA):
        grupo = pendientes[trozo : trozo + ECUACIONES_POR_LLAMADA]
        contenido: list[dict[str, Any]] = []
        for orden, i in enumerate(grupo):
            contenido.append({"type": "text", "text": f"Imagen {orden}:"})
            contenido.append(
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": "image/png",
                        "data": base64.b64encode(imagenes[i]).decode("ascii"),
                    },
                }
            )
        contenido.append({"type": "text", "text": "Transcribe cada imagen a LaTeX, con el id de su número."})
        try:
            respuesta = _cliente.llamar_modelo(
                cliente, cfg, sistema=PROMPT_ECUACIONES, contenido=contenido,
                esquema=ESQUEMA_ECUACIONES, etiqueta=etiqueta,
            )
        except Cancelado:
            raise  # «Cancelar» y el tope de coste paran la conversión entera
        except ErrorDeUso as exc:
            log.warning("⚠ No he podido leer las ecuaciones (%s): se quedan como imagen.", exc)
            continue
        for elemento in respuesta.get("ecuaciones", []):
            orden = elemento.get("id")
            if not isinstance(orden, int) or not 0 <= orden < len(grupo):
                continue
            i = grupo[orden]
            latex = str(elemento.get("latex", "")).strip()
            valido = bool(elemento.get("legible")) and bool(latex)
            resultado[i] = latex if valido else None
            cache[claves[i]] = latex if valido else ""
    if cfg.cache and pendientes:
        _guardar_cache_ecuaciones(cache)
    return resultado


def poner_ecuacion(forma: Any, ecuacion: Any, centrada: bool, reserva: Any | None = None) -> None:
    """
    Convierte un cuadro de texto en una ecuación de PowerPoint.

    `ecuacion` es lo que devuelve `latex_a_omml`; `reserva`, la forma (la imagen
    de la fórmula) que verán los programas que no entienden las ecuaciones.
    """
    marco = forma.text_frame
    marco.word_wrap = False
    marco.auto_size = MSO_AUTO_SIZE.NONE
    marco.vertical_anchor = MSO_ANCHOR.MIDDLE
    marco.margin_left = marco.margin_right = marco.margin_top = marco.margin_bottom = 0
    parrafo = marco.paragraphs[0]
    parrafo.alignment = PP_ALIGN.CENTER if centrada else PP_ALIGN.LEFT
    caja_a14 = etree.SubElement(parrafo._p, f"{{{NS_A14}}}m", nsmap={"a14": NS_A14, "m": NS_MATE})
    para = etree.SubElement(caja_a14, f"{{{NS_MATE}}}oMathPara")
    propiedades = etree.SubElement(para, f"{{{NS_MATE}}}oMathParaPr")
    etree.SubElement(propiedades, f"{{{NS_MATE}}}jc").set(f"{{{NS_MATE}}}val", "center" if centrada else "left")
    para.append(ecuacion)

    elemento = forma._element
    alterno = etree.Element(f"{{{NS_MC}}}AlternateContent", nsmap={"mc": NS_MC})
    eleccion = etree.SubElement(alterno, f"{{{NS_MC}}}Choice", nsmap={"a14": NS_A14})
    eleccion.set("Requires", "a14")
    elemento.addprevious(alterno)
    eleccion.append(elemento)
    if reserva is not None:
        sustituta = reserva._element
        sustituta.getparent().remove(sustituta)
        etree.SubElement(alterno, f"{{{NS_MC}}}Fallback").append(sustituta)


# ── Fórmulas escritas dentro del texto ($…$) ───────────────────────────────

# Un «$…$» pegado por dentro a su contenido: «5 $ y 10 $» o «$HOME/$USER» no lo son.
PATRON_FORMULA: Final = re.compile(r"(?<![\\$\w])\$(?![\s$])([^$\n]{1,240}?)(?<![\s\\])\$(?![\w$])")


_NS_MATHML: Final[str] = "{http://www.w3.org/1998/Math/MathML}"


def _entre_parentesis(texto: str) -> bool:
    """Un único paréntesis lo abarca todo: «(a)(b)» no cuenta."""
    hondo = 0
    for i, letra in enumerate(texto):
        hondo += {"(": 1, ")": -1}.get(letra, 0)
        if hondo == 0:
            return i > 0 and i == len(texto) - 1
    return False


def _agrupado(texto: str) -> str:
    simple = len(texto) <= 1 or texto.replace(".", "").isalnum()
    return texto if simple or _entre_parentesis(texto) else f"({texto})"


def _en_linea(nodo: Any) -> str:
    """Un nodo de MathML escrito en una línea."""
    hijos = [_en_linea(h) for h in nodo]
    etiqueta = str(nodo.tag).replace(_NS_MATHML, "")
    if etiqueta == "mfrac" and len(hijos) == 2:
        return f"{_agrupado(hijos[0])}/{_agrupado(hijos[1])}"
    if etiqueta == "msup" and len(hijos) == 2:
        return f"{hijos[0]}^{_agrupado(hijos[1])}"
    if etiqueta == "msub" and len(hijos) == 2:
        return f"{hijos[0]}_{_agrupado(hijos[1])}"
    if etiqueta == "msubsup" and len(hijos) == 3:
        return f"{hijos[0]}_{_agrupado(hijos[1])}^{_agrupado(hijos[2])}"
    if etiqueta == "msqrt":
        return f"√({''.join(hijos)})"
    return (nodo.text or "").strip() + "".join(hijos)


def _mathml(latex: str) -> Any | None:
    herramientas = _herramientas_de_ecuaciones()
    if herramientas is None:
        return None
    try:
        return etree.fromstring(herramientas[0].convert(latex))
    except Exception as exc:  # noqa: BLE001 - LaTeX que no se entiende
        log.debug("LaTeX que no se pasa a texto (%s): %r", exc, latex, exc_info=True)
        return None


def latex_a_texto(latex: str) -> str:
    """La fórmula escrita en una línea, para los programas sin ecuaciones y como último recurso."""
    raiz = _mathml(latex)
    return latex if raiz is None else _en_linea(raiz)


def _letras_de_ancho(nodo: Any) -> float:
    """Lo que ocupa a lo ancho, en letras: una fracción, lo que su parte más larga."""
    etiqueta = str(nodo.tag).replace(_NS_MATHML, "")
    hijos = [_letras_de_ancho(h) for h in nodo]
    if etiqueta == "mfrac" and hijos:
        return max(hijos)
    if etiqueta in ("msup", "msub", "msubsup", "mover", "munder", "munderover") and hijos:
        resto = max(hijos[1:], default=0.0) * 0.7
        return max(hijos[0], resto) if etiqueta.startswith(("mover", "munder")) else hijos[0] + resto
    if etiqueta == "mspace":
        ancho = str(nodo.get("width") or "")
        return float(ancho[:-2] or 0) * 2 if ancho.endswith("em") else 0.0
    return len((nodo.text or "").strip()) + sum(hijos)


def cuerpo_que_cabe(latex: str, cuerpo: float, ancho_pt: float) -> float:
    """El cuerpo de letra, reducido si hace falta para que la fórmula no se salga."""
    raiz = _mathml(latex)
    letras = _letras_de_ancho(raiz) if raiz is not None else 0.0
    # Cambria Math ocupa de media algo más de medio cuadratín por signo.
    return min(cuerpo, max(8.0, ancho_pt / (letras * 0.58))) if letras else cuerpo


def _separa_formulas(nodo: Any) -> bool:
    """Una flecha (con o sin rótulo) o un espacio ancho entre dos igualdades."""
    etiqueta = str(nodo.tag).replace(_NS_MATHML, "")
    if etiqueta == "mspace":
        ancho = str(nodo.get("width") or "")
        return ancho.endswith("em") and float(ancho[:-2] or 0) >= 1
    if etiqueta in ("mover", "munder", "munderover") and len(nodo):
        nodo = nodo[0]
    return _en_linea(nodo) in ("→", "⟶", "⇒", "⟹", "↦", "⟼")


def partes_de_formula(latex: str) -> list[str]:
    """Las igualdades de una fórmula, normalizadas para poder compararlas."""
    raiz = _mathml(latex)
    if raiz is None:
        return []
    nodos = list(raiz)
    while len(nodos) == 1 and str(nodos[0].tag).replace(_NS_MATHML, "") == "mrow":
        nodos = list(nodos[0])
    partes = [""]
    for nodo in nodos:
        if _separa_formulas(nodo):
            partes.append("")
        else:
            partes[-1] += _en_linea(nodo)
    limpias = (re.sub(r"[\s\u2061-\u2064]", "", p).replace("-", "−").strip(".,;:").casefold() for p in partes)
    return [p for p in limpias if p]


def formula_ya_escrita(latex: str, textos: Sequence[str]) -> bool:
    """Si todas las igualdades de `latex` están ya en las fórmulas «$…$» de esos textos."""
    escritas = {p for t in textos for h in PATRON_FORMULA.finditer(t) for p in partes_de_formula(h[1])}
    partes = partes_de_formula(latex)
    return bool(partes) and all("=" in p and p in escritas for p in partes)


def _sin_dolares(texto: str) -> str:
    return PATRON_FORMULA.sub(lambda h: latex_a_texto(h[1]), texto)


def _partir_tramo(tramo: Any, herramientas: tuple[Any, Any]) -> int:
    """Cambia en un `a:r` cada «$…$» por una ecuación en línea. Devuelve cuántas."""
    texto = tramo.findtext(f"{{{NS_DML}}}t") or ""
    propiedades = tramo.find(f"{{{NS_DML}}}rPr")
    cuerpo, color = 18.0, ""
    if propiedades is not None:
        cuerpo = int(propiedades.get("sz") or 1800) / 100
        relleno = propiedades.find(f"{{{NS_DML}}}solidFill/{{{NS_DML}}}srgbClr")
        color = relleno.get("val", "") if relleno is not None else ""

    def poner_texto(trozo: str) -> None:
        if trozo:
            nuevo = copy.deepcopy(tramo)
            nuevo.find(f"{{{NS_DML}}}t").text = trozo
            tramo.addprevious(nuevo)

    hechas, desde = 0, 0
    for hallada in PATRON_FORMULA.finditer(texto):
        poner_texto(texto[desde : hallada.start()])
        ecuacion = latex_a_omml(hallada[1], cuerpo, herramientas, color)
        if ecuacion is None:
            poner_texto(latex_a_texto(hallada[1]))
        else:
            caja = etree.Element(f"{{{NS_A14}}}m", nsmap={"a14": NS_A14, "m": NS_MATE})
            caja.append(ecuacion)
            tramo.addprevious(caja)
            hechas += 1
        desde = hallada.end()
    poner_texto(texto[desde:])
    tramo.getparent().remove(tramo)
    return hechas


def ecuaciones_en_el_texto(presentacion: Any, fuente_codigo: str = "") -> int:
    """
    Convierte en ecuaciones las fórmulas «$…$» del texto de las diapositivas.

    Cada cuadro con fórmulas queda en dos versiones: la de PowerPoint, con las
    ecuaciones editables dentro de la frase, y otra de reserva con la fórmula en
    texto corriente. En las tablas van como texto. El código no se toca.
    Devuelve cuántas ecuaciones ha puesto.
    """
    herramientas = _herramientas_de_ecuaciones()
    if herramientas is None:
        return 0

    def con_formulas(elemento: Any) -> list[Any]:
        tramos = []
        for tramo in elemento.iter(f"{{{NS_DML}}}r"):
            letra = tramo.find(f"{{{NS_DML}}}rPr/{{{NS_DML}}}latin")
            if fuente_codigo and letra is not None and letra.get("typeface") == fuente_codigo:
                continue
            if PATRON_FORMULA.search(tramo.findtext(f"{{{NS_DML}}}t") or ""):
                tramos.append(tramo)
        return tramos

    hechas = 0
    for hoja in presentacion.slides:
        for forma in list(hoja.shapes._spTree):
            tramos = con_formulas(forma)
            if not tramos:
                continue
            if not str(forma.tag).endswith("}sp"):  # tablas y grupos: en texto
                for tramo in tramos:
                    nodo = tramo.find(f"{{{NS_DML}}}t")
                    nodo.text = _sin_dolares(nodo.text)
                continue
            reserva = copy.deepcopy(forma)
            for nodo in reserva.iter(f"{{{NS_DML}}}t"):
                nodo.text = _sin_dolares(nodo.text or "")
            hechas += sum(_partir_tramo(tramo, herramientas) for tramo in tramos)
            alterno = etree.Element(f"{{{NS_MC}}}AlternateContent", nsmap={"mc": NS_MC})
            eleccion = etree.SubElement(alterno, f"{{{NS_MC}}}Choice", nsmap={"a14": NS_A14})
            eleccion.set("Requires", "a14")
            forma.addprevious(alterno)
            eleccion.append(forma)
            etree.SubElement(alterno, f"{{{NS_MC}}}Fallback").append(reserva)
    return hechas
