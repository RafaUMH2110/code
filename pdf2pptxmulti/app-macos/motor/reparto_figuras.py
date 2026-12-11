"""
Módulo `reparto_figuras` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from pathlib import Path
from collections.abc import Sequence

from .configuracion import (
    MAX_FIGURAS_POR_DIAPOSITIVA,
)
from .datos import (
    Config,
    Diapositiva,
)
from .extractos import (
    extractos_de_pagina,
)
from .figuras_busqueda import (
    figuras_de_pagina,
    pide_figura,
)
from .figuras_imagen import (
    _parecidas,
)
from .figuras_regiones import (
    titulo_de_rotulo,
    Figura,
    _documento,
    _solapan,
)

log = logging.getLogger(__name__)

_SIN_PESO = frozenset(
    ["para", "como", "entre", "donde", "sobre", "desde", "cuando", "tiene", "tienen", "esta", "este", "estos", "estas", "esto", "misma", "mismo", "figura", "tabla", "pero", "porque", "cada", "solo", "mas", "muy", "tambien", "puede", "pueden", "segun", "otra", "otro"]
)


def _claves(texto: str) -> set[str]:
    """Las palabras con contenido de un texto, sin tildes y recortadas a la raíz (5 letras)."""
    sin_tildes = unicodedata.normalize("NFD", texto.lower())
    sin_tildes = "".join(c for c in sin_tildes if unicodedata.category(c) != "Mn")
    return {p[:5] for p in re.findall(r"[a-zñ]{4,}", sin_tildes) if p not in _SIN_PESO}


def _texto_de_figura(figura: Figura, ruta: Path, contrasena: str | None) -> str:
    """El pie de la figura y el texto que lleva dentro (títulos de ejes, leyendas, etiquetas)."""
    dentro = ""
    if figura.caja:
        try:
            doc = _documento(ruta, contrasena)
            pagina = doc.load_page(figura.pagina - 1) if doc is not None else None
            if pagina is not None:
                dentro = str(pagina.get_text("text", clip=figura.caja))
        except Exception as exc:  # noqa: BLE001 - sin texto extraíble, solo cuenta el pie
            log.debug("Sin texto en la figura de la página %d: %s", figura.pagina, exc, exc_info=True)
    return f"{figura.rotulo} {dentro}"


def _afinidad(claves_figura: set[str], diapositiva: Diapositiva) -> int:
    """Cuántas palabras con contenido comparten la figura y el texto de la diapositiva."""
    return len(claves_figura & _claves(diapositiva.texto_completo()))

def figuras_numeradas(
    ruta: Path, desde: int, hasta: int, contrasena: str | None = None
) -> dict[str, Figura]:
    """
    Las figuras de esas páginas con un identificador estable: «F9.1» es la primera
    de la página 9 en orden de lectura. No entran las ecuaciones ni la foto de un
    listado o de una tabla, que ya van escritos.
    """
    salida: dict[str, Figura] = {}
    for numero in range(desde, hasta + 1):
        escritos = [e.caja for e in extractos_de_pagina(ruta, numero, contrasena)]
        suyas = [
            f for f in figuras_de_pagina(ruta, numero, contrasena)
            if f.tipo != "ecuación"
            and not (f.caja and any(_solapan(f.caja, caja) > 0.6 for caja in escritos))
        ]
        suyas.sort(key=lambda f: (f.caja[1], f.caja[0]) if f.caja else (0.0, 0.0))
        for orden, figura in enumerate(suyas, 1):
            salida[f"F{numero}.{orden}"] = figura
    return salida


def resumen_de_figuras(ruta: Path, desde: int, hasta: int, contrasena: str | None) -> str:
    """La lista de figuras, para que el modelo diga cuál usa cada diapositiva."""
    lineas = [
        f"[{clave}] página {f.pagina}: {' '.join(f.rotulo.split()) or 'sin pie'}"
        for clave, f in figuras_numeradas(ruta, desde, hasta, contrasena).items()
    ]
    if not lineas:
        return ""
    return (
        "\n\nFIGURAS DE ESTAS PÁGINAS, numeradas en orden de lectura. En «figura_id» pon la "
        "que ilustra cada diapositiva de contenido, y en «pagina» su página. Si dos o tres "
        "figuras de la misma página se explican juntas (un antes y un después, las partes de "
        "un mismo esquema), ponlas en la misma diapositiva separadas por comas («F9.1, F9.2»); "
        "si no, una por diapositiva. No repitas ninguna y procura que no quede sin usar la que "
        "enseñe algo:\n" + "\n".join(lineas)
    )


def asignar_figuras(diapositivas: Sequence[Diapositiva], cfg: Config) -> None:
    """
    Convierte la figura que ha pedido el modelo en la huella que usa el montaje.

    Manda lo decidido a mano en la galería, y cada figura va a una sola diapositiva.
    """
    if not (cfg.figuras and cfg.pdf):
        return
    catalogo: dict[int, dict[str, Figura]] = {}
    dadas: set[str] = set()
    for d in diapositivas:
        pedidas = re.findall(r"F\d+\.\d+", d.figura_id)
        if not pedidas or d.tipo != "contenido" or d.codigo or d.tabla or d.sin_figura:
            continue
        # Todas de la página de la primera, y como mucho tres por diapositiva.
        pagina = int(pedidas[0][1:].split(".")[0])
        pedidas = [p for p in dict.fromkeys(pedidas) if int(p[1:].split(".")[0]) == pagina][:MAX_FIGURAS_POR_DIAPOSITIVA]
        if pagina not in catalogo:
            catalogo[pagina] = figuras_numeradas(cfg.pdf, pagina, pagina, cfg.contrasena)
        if pagina in cfg.figuras_elegidas or pagina in cfg.figuras_propias:
            continue
        huellas = []
        for clave in pedidas:
            figura = catalogo[pagina].get(clave)
            if figura is not None and clave not in dadas:
                huellas.append(figura.huella)
                dadas.add(clave)
        if huellas:
            d.figura, d.figuras_extra, d.pagina = huellas[0], huellas[1:], pagina


def _sin_dueña_por_pagina(
    cfg: Config, ruta: Path, desde: int, hasta: int, puestas: Sequence[int]
) -> dict[int, list[Figura]]:
    """Las figuras de esas páginas que aún no están en ninguna diapositiva, por página."""
    por_pagina: dict[int, list[Figura]] = {}
    for figura in figuras_numeradas(ruta, desde, hasta, cfg.contrasena).values():
        if any(_parecidas(figura.huella, otra) for otra in [*puestas, *cfg.figuras_excluidas]):
            continue
        por_pagina.setdefault(figura.pagina, []).append(figura)
    return por_pagina


def _reclamadas_por_ajenas(
    pendientes: Sequence[Figura],
    claves: Sequence[set[str]],
    libres: Sequence[Diapositiva],
    ajenas: Sequence[Diapositiva],
) -> dict[int, Diapositiva]:
    """
    Figuras de las que trata una diapositiva que no puede llevarlas (columnas, tabla…).

    Ponerlas en una libre que habla de otra cosa las deja fuera de sitio: mejor una propia
    justo detrás de la que las comenta. Devuelve figura (por id) → esa diapositiva.
    """
    detras: dict[int, Diapositiva] = {}
    for i, fig in enumerate(pendientes):
        en_libres = max((_afinidad(claves[i], d) for d in libres), default=0)
        comentada = max(ajenas, key=lambda d: _afinidad(claves[i], d), default=None)
        if comentada is not None and (mas := _afinidad(claves[i], comentada)) >= 2 and mas >= en_libres + 2:
            detras[id(fig)] = comentada
    return detras


def _repartir_por_afinidad(
    pendientes: list[Figura], claves: Sequence[set[str]], libres: Sequence[Diapositiva], puestas: list[int]
) -> list[Figura]:
    """
    Cada figura a la diapositiva libre con la que más palabras comparte; a igualdad, por orden.
    Sin esto, la primera libre se quedaba la primera figura, fuese de lo que fuese.
    Devuelve las figuras que se han quedado sin diapositiva.
    """
    pares = sorted(
        ((_afinidad(claves[i], d), i, j) for i in range(len(pendientes)) for j, d in enumerate(libres)),
        key=lambda p: (-p[0], p[1], p[2]),
    )
    figuras_dadas: set[int] = set()
    diapositivas_dadas: set[int] = set()
    for _, i, j in pares:
        if i in figuras_dadas or j in diapositivas_dadas:
            continue
        libres[j].figura = pendientes[i].huella
        puestas.append(pendientes[i].huella)
        figuras_dadas.add(i)
        diapositivas_dadas.add(j)
    return [fig for i, fig in enumerate(pendientes) if i not in figuras_dadas]


def _anadir_diapositiva_propia(
    figura: Figura, pagina: int, diapositivas: list[Diapositiva], tras: Diapositiva | None
) -> None:
    """Una diapositiva solo para esa figura, detrás de `tras` o al final de su página."""
    suyas = [d.titulo for d in diapositivas if d.pagina == pagina and d.titulo]
    # La última de la página puede ser otra figura: sin esto, «(figura) (figura)».
    ultima = re.sub(r"(\s*\(figura\)(\s+\d+)?)+$", "", suyas[-1]) if suyas else ""
    titulo = titulo_de_rotulo(figura.rotulo) or (
        f"{ultima[:58]} (figura)" if ultima else f"Figura de la página {pagina}"
    )
    # Dos diapositivas con el mismo título se confunden en el índice y al navegar.
    usados = {" ".join(d.titulo.lower().split()) for d in diapositivas}
    base, numero = titulo[:67], 1
    while " ".join(titulo.lower().split()) in usados:
        numero += 1
        titulo = f"{base} {numero}"
    donde = (
        next(i for i, d in enumerate(diapositivas) if d is tras) + 1
        if tras is not None
        else next((i for i, d in enumerate(diapositivas) if d.pagina > pagina), len(diapositivas))
    )
    diapositivas.insert(donde, Diapositiva(titulo=titulo[:70], pagina=pagina, figura=figura.huella))


def _repartir_pagina(
    cfg: Config, ruta: Path, diapositivas: list[Diapositiva], pagina: int, pendientes: list[Figura], puestas: list[int]
) -> tuple[list[Figura], dict[int, Diapositiva]]:
    """Reparte las figuras de una página entre sus diapositivas libres; devuelve las que sobran."""
    libres = [d for d in diapositivas if d.pagina == pagina and pide_figura(d)]
    if pagina in cfg.figuras_elegidas or pagina in cfg.figuras_propias:
        # Allí decide quien las eligió: solo se añade si no hay dónde ponerlas.
        return ([] if libres else pendientes), {}
    claves = [_claves(_texto_de_figura(fig, ruta, cfg.contrasena)) for fig in pendientes]
    ajenas = [
        d for d in diapositivas
        if d.pagina == pagina and all(d is not libre for libre in libres) and not (d.figura or d.figura_propia)
    ]
    detras = _reclamadas_por_ajenas(pendientes, claves, libres, ajenas)
    reclamadas = [fig for fig in pendientes if id(fig) in detras]
    propias = [(fig, c) for fig, c in zip(pendientes, claves, strict=True) if id(fig) not in detras]
    sobran = _repartir_por_afinidad([f for f, _ in propias], [c for _, c in propias], libres, puestas)
    return sobran + reclamadas, detras


def colocar_huerfanas(
    diapositivas: list[Diapositiva], cfg: Config, lotes: Sequence[tuple[int, int]]
) -> int:
    """
    Que ninguna figura se quede fuera. Las que no tienen dueña van a las
    diapositivas libres de su página y, si no bastan (dos figuras y una sola
    diapositiva), a una propia. Devuelve cuántas diapositivas ha añadido.

    En una página con figura elegida a mano en la galería no se reparte nada:
    allí decide quien la eligió, y solo se añade si no hay dónde ponerla.
    """
    if not (cfg.figuras and cfg.pdf):
        return 0
    ruta = cfg.pdf
    puestas = [h for d in diapositivas for h in (d.figura, *d.figuras_extra) if h]
    anadidas = 0
    for desde, hasta in lotes:
        for pagina, pendientes in _sin_dueña_por_pagina(cfg, ruta, desde, hasta, puestas).items():
            sobran, detras = _repartir_pagina(cfg, ruta, diapositivas, pagina, pendientes, puestas)
            for figura in sobran:
                _anadir_diapositiva_propia(figura, pagina, diapositivas, detras.get(id(figura)))
                puestas.append(figura.huella)
                anadidas += 1
    return anadidas
