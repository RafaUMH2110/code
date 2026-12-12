"""
Módulo `extractos` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import contextlib
import io
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from typing import Final
from collections.abc import Sequence

from . import utiles as _utiles
from .configuracion import (
    CODIGO_LINEAS_MINIMAS,
    TABLA_COLUMNAS_MAXIMAS,
    log,
)
from .figuras_regiones import (
    Caja,
    Extracto,
    _EXTRACTOS,
    _documento,
    _solapan,
)
from .utiles import (
    normalizar_texto,
)

_FUENTE_MONO: Final[re.Pattern[str]] = re.compile(
    r"courier|mono|consol|menlo|cmtt|lmtt|sftt|inconsolata|typewriter|sourcecode|nimbusmon|andale",
    re.IGNORECASE,
)


_SENALES: Final[dict[str, tuple[str, ...]]] = {
    "python": (
        r"^\s*(def|class)\s+\w+.*:\s*(#.*)?$",
        r"^\s*(from\s+[\w.]+\s+)?import\s+[\w.*]+",
        r"^\s*(if|elif|else|for|while|try|except|with)\b[^{;]*:\s*(#.*)?$",
        r"\bprint\(|\bself\.|\brange\(|\bNone\b|\bTrue\b",
        r"^\s*#(?!\s*(include|define|if|endif|pragma))",
    ),
    "c": (
        r"^\s*#\s*(include|define|ifdef|ifndef|endif|pragma)\b",
        r";\s*(//.*|/\*.*)?$",
        r"^\s*[{}]|[{]\s*$",
        r"\b(int|void|float|char|double|long|unsigned|static|struct|uint\d+_t)\b\s+\*?\w+",
        r"//|/\*|\bprintf\(|->",
    ),
    "matlab": (
        r"^\s*%",
        r"^\s*end\s*;?\s*(%.*)?$",
        r"^\s*function\b",
        r"\b(plot|zeros|ones|disp|linspace|figure|xlabel|ylabel|subplot|clc|clear|tf|step|size|length)\b\s*(\(|all|;|$)",
        r"\.\*|\.\^|\./|\[[^\]]*;[^\]]*\]",
    ),
}


def detectar_lenguaje(codigo: str) -> str:
    """«python», «c», «matlab» o cadena vacía, por las señales de cada uno."""
    lineas = codigo.splitlines()
    puntos = {
        lenguaje: sum(1 for patron in patrones for linea in lineas if re.search(patron, linea))
        for lenguaje, patrones in _SENALES.items()
    }
    mejor = max(puntos, key=lambda k: puntos[k])
    return mejor if puntos[mejor] >= 2 else ""


def _lineas_visuales(pagina: Any) -> list[tuple[float, list[dict[str, Any]]]]:
    """Los trozos de texto de la página, juntados por renglón (línea base)."""
    trozos: list[dict[str, Any]] = []
    for bloque in pagina.get_text("dict").get("blocks", []):
        for linea in bloque.get("lines", []):
            trozos.extend(s for s in linea.get("spans", []) if s.get("text", "").strip())
    trozos.sort(key=lambda s: (s["origin"][1], s["origin"][0]))
    renglones: list[tuple[float, list[dict[str, Any]]]] = []
    for trozo in trozos:
        base = float(trozo["origin"][1])
        if renglones and abs(base - renglones[-1][0]) <= 2.0:
            renglones[-1][1].append(trozo)
        else:
            renglones.append((base, [trozo]))
    return [(base, sorted(grupo, key=lambda s: s["origin"][0])) for base, grupo in renglones]


def _es_mono(trozo: dict[str, Any]) -> bool:
    return bool(int(trozo.get("flags", 0)) & 8) or bool(_FUENTE_MONO.search(str(trozo.get("font", ""))))


def _renglon_de_codigo(grupo: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
    """Los trozos monoespaciados del renglón, si el renglón es código."""
    # El número de línea de un listado suele ir en otra letra: se quita.
    if len(grupo) > 1 and not _es_mono(grupo[0]) and grupo[0]["text"].strip().isdigit():
        grupo = grupo[1:]
    total = sum(len(s["text"].replace(" ", "")) for s in grupo)
    mono = sum(len(s["text"].replace(" ", "")) for s in grupo if _es_mono(s))
    return grupo if total and mono / total >= 0.85 else None


_Renglones = list[tuple[float, list[dict[str, Any]]]]


def _ancho_de_letra(renglones: _Renglones) -> float:
    """El ancho típico (la mediana) de una letra del listado, en puntos."""
    anchos = sorted(
        (s["bbox"][2] - s["bbox"][0]) / len(s["text"]) for _, g in renglones for s in g if len(s["text"]) > 1
    )
    return anchos[len(anchos) // 2] if anchos else 6.0


def _inicio_de_trozo(trozo: dict[str, Any], ancho: float) -> float:
    """Dónde empieza el texto de un trozo, contando como letras los espacios de la izquierda."""
    texto = trozo["text"]
    return float(trozo["bbox"][0]) + (len(texto) - len(texto.lstrip())) * ancho


def _lineas_del_listado(renglones: _Renglones, ancho: float) -> list[str]:
    """Una línea de texto por renglón, con la sangría deducida y las líneas en blanco que lo separan."""
    izquierda = min(_inicio_de_trozo(g[0], ancho) for _, g in renglones)
    saltos = sorted(b2 - b1 for (b1, _), (b2, _) in zip(renglones, renglones[1:], strict=False))
    paso = saltos[len(saltos) // 4] if saltos else 12.0
    lineas: list[str] = []
    previa: float | None = None
    for base, grupo in renglones:
        if previa is not None and paso > 0:
            lineas += [""] * min(2, max(0, round((base - previa) / paso) - 1))
        previa = base
        linea = ""
        for trozo in grupo:
            columna = max(0, round((_inicio_de_trozo(trozo, ancho) - izquierda) / ancho))
            linea += " " * max(0, columna - len(linea)) + trozo["text"].strip()
            if trozo["text"].endswith(" "):
                linea += " "
        lineas.append(linea.rstrip())
    return lineas


def _sin_numeros_de_linea(lineas: list[str]) -> list[str]:
    """Quita los números de línea escritos en la misma letra monoespaciada, si los hay."""
    con_texto = [x for x in lineas if x.strip()]
    numeros = [re.match(r"\s*(\d{1,4})(\s|$)", x) for x in con_texto]
    if len(con_texto) <= 2 or not all(numeros):
        return lineas
    valores = [int(m.group(1)) for m in numeros if m]
    if valores != list(range(valores[0], valores[0] + len(valores))):
        return lineas
    lineas = [re.sub(r"^\s*\d{1,4} ?", "", x) for x in lineas]
    sobra = min(len(x) - len(x.lstrip()) for x in lineas if x.strip())
    return [x[sobra:] for x in lineas]


def _componer_listado(renglones: _Renglones) -> tuple[str, Caja]:
    """El texto de un listado, con la sangría deducida de la posición."""
    lineas = _sin_numeros_de_linea(_lineas_del_listado(renglones, _ancho_de_letra(renglones)))
    cajas = [s["bbox"] for _, g in renglones for s in g]
    caja = (
        min(c[0] for c in cajas), min(c[1] for c in cajas),
        max(c[2] for c in cajas), max(c[3] for c in cajas),
    )
    return "\n".join(lineas).strip("\n"), caja


def _bloques_de_codigo(pagina: Any, numero: int) -> list[Extracto]:
    grupos: list[list[tuple[float, list[dict[str, Any]]]]] = [[]]
    for base, grupo in _lineas_visuales(pagina):
        mono = _renglon_de_codigo(grupo)
        if mono is None:
            grupos.append([])
            continue
        actual = grupos[-1]
        if actual and base - actual[-1][0] > 3.5 * float(mono[0].get("size", 10)):
            grupos.append([])
        grupos[-1].append((base, mono))
    bloques: list[Extracto] = []
    for renglones in grupos:
        if len(renglones) < CODIGO_LINEAS_MINIMAS:
            continue
        codigo, caja = _componer_listado(renglones)
        lineas = [x for x in codigo.splitlines() if x.strip()]
        lenguaje = detectar_lenguaje(codigo)
        simbolos = sum(1 for x in lineas if re.search(r"[=(){};\[\]]", x))
        if len(lineas) >= CODIGO_LINEAS_MINIMAS and (lenguaje or simbolos >= len(lineas) / 2):
            bloques.append(Extracto(numero, "codigo", caja, codigo=codigo, lenguaje=lenguaje))
    return bloques


def limpiar_tabla(crudas: Any) -> list[list[str]]:
    """Filas rectangulares de texto, sin filas ni columnas vacías; [] si no es tabla."""
    if not isinstance(crudas, (list, tuple)):
        return []
    filas = [
        [normalizar_texto(str(c).replace("\n", " ")) if c is not None else "" for c in fila]
        for fila in crudas
        if isinstance(fila, (list, tuple))
    ]
    columnas = max((len(f) for f in filas), default=0)
    filas = [f + [""] * (columnas - len(f)) for f in filas if any(f)]
    utiles = [i for i in range(columnas) if any(f[i] for f in filas)]
    filas = [[f[i] for i in utiles[:TABLA_COLUMNAS_MAXIMAS]] for f in filas]
    return filas if len(filas) >= 2 and len(utiles) >= 2 else []


def _sin_anadidos(pagina: Any, tabla: Any) -> Any:
    """
    La tabla sin lo que el detector le haya pegado alrededor.

    Unas cajas o flechas junto a una tabla pueden contarse como parte de ella
    (filas vacías y columnas de más): se vuelve a buscar en una copia de la página
    sin los trazos que quedan fuera del primer tramo de filas con texto.
    """
    con_texto = [any(str(c or "").strip() for c in fila) for fila in tabla.extract()]
    modulo = _utiles._pymupdf()
    if True not in con_texto or modulo is None:
        return tabla
    inicio = con_texto.index(True)
    fin = next((i for i in range(inicio, len(con_texto)) if not con_texto[i]), len(con_texto))
    if True not in con_texto[fin:]:
        return tabla
    arriba, abajo = tabla.rows[inicio].bbox[1], tabla.rows[fin - 1].bbox[3]
    copia = modulo.open()
    try:
        copia.insert_pdf(pagina.parent, from_page=pagina.number, to_page=pagina.number)
        sola = copia[0]
        marco = sola.rect
        for fuera in ((0, 0, marco.width, arriba - 10), (0, abajo + 10, marco.width, marco.height)):
            if fuera[3] > fuera[1]:
                sola.add_redact_annot(modulo.Rect(fuera), fill=False)
        sola.apply_redactions(
            images=modulo.PDF_REDACT_IMAGE_NONE,
            graphics=modulo.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
        )
        otras = sola.find_tables().tables
        if not otras:
            return tabla
        mejor = max(otras, key=lambda x: x.row_count * x.col_count)
        celdas = mejor.extract()
        filas = [SimpleNamespace(bbox=tuple(f.bbox), cells=list(f.cells)) for f in mejor.rows]
        return SimpleNamespace(bbox=tuple(mejor.bbox), rows=filas, extract=lambda: celdas)
    finally:
        copia.close()


def _tablas(pagina: Any, numero: int, ocupado: Sequence[Caja]) -> list[Extracto]:
    buscar = getattr(pagina, "find_tables", None)
    if buscar is None:
        return []
    # PyMuPDF puede escribir recomendaciones por la salida estándar.
    with contextlib.redirect_stdout(io.StringIO()):
        encontradas = [_sin_anadidos(pagina, t) for t in buscar().tables]
    tablas: list[Extracto] = []
    for tabla in encontradas:
        caja: Caja = tuple(float(v) for v in tabla.bbox)  # type: ignore[assignment]
        filas = limpiar_tabla(tabla.extract())
        if not filas or any(_solapan(caja, otra) > 0.5 for otra in ocupado):
            continue
        celdas = [c for f in filas for c in f]
        llenas = [c for c in celdas if c]
        # Un diagrama con cajas parece una tabla medio vacía; un párrafo
        # enmarcado, una tabla de celdas larguísimas.
        if len(llenas) / len(celdas) < 0.7 or sum(map(len, llenas)) / len(llenas) > 90:
            continue
        # Una caja con sombra (un organigrama) parece una rejilla de 2×2 y, según
        # la versión de PyMuPDF, sale como tabla con el mismo texto repetido.
        if len(set(llenas)) < 2:
            continue
        tablas.append(Extracto(numero, "tabla", caja, filas=filas))
    return tablas


def extractos_de_pagina(ruta: Path, numero: int, contrasena: str | None = None) -> list[Extracto]:
    """Listados y tablas de una página; lista vacía sin PyMuPDF."""
    try:
        marca = ruta.stat().st_mtime
    except OSError:
        return []
    clave = (str(ruta), contrasena, marca, numero)
    if clave not in _EXTRACTOS:
        encontrados: list[Extracto] = []
        doc = _documento(ruta, contrasena)
        if doc is not None and 1 <= numero <= doc.page_count:
            try:
                pagina = doc.load_page(numero - 1)
                codigo = _bloques_de_codigo(pagina, numero)
                encontrados = codigo + _tablas(pagina, numero, [e.caja for e in codigo])
            except Exception as exc:  # noqa: BLE001 - la página se queda sin extractos
                log.debug("No he podido buscar código y tablas (pág. %d): %s", numero, exc, exc_info=True)
        _EXTRACTOS[clave] = encontrados
    return _EXTRACTOS[clave]


def tabla_a_markdown(filas: Sequence[Sequence[str]]) -> str:
    if not filas:
        return ""

    def linea(fila: Sequence[str]) -> str:
        return "| " + " | ".join(c.replace("|", "\\|") for c in fila) + " |"

    return "\n".join([linea(filas[0]), linea(["---"] * len(filas[0])), *map(linea, filas[1:])])


def resumen_de_extractos(ruta: Path, desde: int, hasta: int, contrasena: str | None) -> str:
    """Lo detectado en esas páginas, para añadirlo al encargo del lote."""
    trozos: list[str] = []
    largo = 0
    for numero in range(desde, hasta + 1):
        for e in extractos_de_pagina(ruta, numero, contrasena):
            if e.tipo == "codigo":
                trozo = f"[página {numero} · código {e.lenguaje}]\n```\n{e.codigo}\n```"
            else:
                trozo = f"[página {numero} · tabla]\n{tabla_a_markdown(e.filas)}"
            if largo + len(trozo) <= 24_000:
                trozos.append(trozo)
                largo += len(trozo)
    if not trozos:
        return ""
    return (
        "\n\nCÓDIGO Y TABLAS DETECTADOS EN ESTAS PÁGINAS (cópialos en «codigo» o «tabla» "
        "tal como están aquí; si alguno no es lo que parece, ignóralo):\n\n" + "\n\n".join(trozos)
    )
