"""
Módulo `ecuaciones` del motor de PDF2PPTXGraph.
"""

from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
from typing import Any
from typing import Final
from typing import Sequence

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
