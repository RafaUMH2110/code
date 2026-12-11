"""
Módulo `reparto_figuras` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Sequence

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
    _solapan,
)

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
    puestas = [h for d in diapositivas for h in (d.figura, *d.figuras_extra) if h]
    anadidas = 0
    for desde, hasta in lotes:
        por_pagina: dict[int, list[Figura]] = {}
        for figura in figuras_numeradas(cfg.pdf, desde, hasta, cfg.contrasena).values():
            if any(_parecidas(figura.huella, otra) for otra in [*puestas, *cfg.figuras_excluidas]):
                continue
            por_pagina.setdefault(figura.pagina, []).append(figura)
        for pagina, pendientes in por_pagina.items():
            libres = [d for d in diapositivas if d.pagina == pagina and pide_figura(d)]
            if pagina in cfg.figuras_elegidas or pagina in cfg.figuras_propias:
                if libres:
                    continue
            else:
                for diapositiva, figura in zip(libres, pendientes, strict=False):
                    diapositiva.figura = figura.huella
                    puestas.append(figura.huella)
                pendientes = pendientes[len(libres):]
            for figura in pendientes:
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
                donde = next(
                    (i for i, d in enumerate(diapositivas) if d.pagina > pagina), len(diapositivas)
                )
                diapositivas.insert(
                    donde, Diapositiva(titulo=titulo[:70], pagina=pagina, figura=figura.huella)
                )
                puestas.append(figura.huella)
                anadidas += 1
    return anadidas
