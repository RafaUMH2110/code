"""
Módulo `repesca` del motor de PDF2PPTXGraph.
"""

from __future__ import annotations

from typing import Sequence

from .terceros import (  # noqa: F401
    anthropic,
)

from . import cliente as _cliente
from . import redaccion as _redaccion
from .cobertura import (
    ESQUEMA_LOTE,
)
from .configuracion import (
    MAX_TRAMOS_REPESCA,
    log,
)
from .contenido import (
    construir_contenido,
)
from .datos import (
    Cancelado,
    Config,
    Diapositiva,
    ErrorDeUso,
    Guion,
    comprobar_cancelacion,
)
from .pdf_origen import (
    InfoPdf,
)
from .previsiones import (
    convertir_diapositivas,
    tope_de,
)
from .redaccion import (
    prompt_repesca,
)

def paginas_sin_cubrir(guion: Guion, lotes: Sequence[tuple[int, int]]) -> list[int]:
    """Páginas que se pidieron convertir y no han dado ninguna diapositiva."""
    pedidas = {p for desde, hasta in lotes for p in range(desde, hasta + 1)}
    cubiertas = {d.pagina for d in guion.diapositivas if d.pagina}
    return sorted(pedidas - cubiertas)


def agrupar_en_tramos(paginas: Sequence[int]) -> list[tuple[int, int]]:
    """Números consecutivos como tramos: [11,12,13,17] → [(11,13), (17,17)]."""
    tramos: list[tuple[int, int]] = []
    for pagina in sorted(set(paginas)):
        if tramos and pagina == tramos[-1][1] + 1:
            tramos[-1] = (tramos[-1][0], pagina)
        else:
            tramos.append((pagina, pagina))
    return tramos


def insertar_en_orden(diapositivas: list[Diapositiva], nuevas: Sequence[Diapositiva]) -> None:
    """
    Coloca cada diapositiva nueva junto a las de su página, no al final.

    Las de la primera pasada ya vienen en orden de página, así que basta con
    buscar la primera que venga de una página posterior.
    """
    for nueva in nuevas:
        destino = len(diapositivas)
        for posicion, existente in enumerate(diapositivas):
            if existente.pagina and nueva.pagina and existente.pagina > nueva.pagina:
                destino = posicion
                break
        diapositivas.insert(destino, nueva)


def repescar_paginas(
    cliente: anthropic.Anthropic,
    cfg: Config,
    info: InfoPdf,
    modo: str,
    guion: Guion,
    sueltas: Sequence[int],
) -> int:
    """
    Vuelve a pedir las páginas que se quedaron sin diapositiva.

    El fallo más caro de esta herramienta es el silencioso: que se salte cuatro
    páginas del tema y no lo diga. Avisar ya se avisa; esto lo intenta arreglar,
    con una llamada por tramo de páginas seguidas y un tope para que un PDF con
    muchas páginas sueltas (una bibliografía larga, por ejemplo) no dispare el
    gasto. Devuelve cuántas diapositivas se han recuperado.
    """
    tramos = agrupar_en_tramos(sueltas)[:MAX_TRAMOS_REPESCA]
    recuperadas = 0
    for desde, hasta in tramos:
        comprobar_cancelacion(cfg)
        if len(guion.diapositivas) >= tope_de(cfg):
            break
        etiqueta = f"repesca (págs. {desde}-{hasta})"
        cupo = max(1, min(4, hasta - desde + 1))
        instrucciones = prompt_repesca(
            cfg, desde, hasta, info.paginas, cupo, [d.titulo for d in guion.diapositivas]
        )
        contenido = construir_contenido(cfg, modo, desde, hasta, instrucciones)
        log.info("→ %s", etiqueta)
        try:
            datos = _cliente.llamar_modelo(
                cliente,
                cfg,
                sistema=_redaccion.prompt_sistema(cfg),
                contenido=contenido,
                esquema=ESQUEMA_LOTE,
                etiqueta=etiqueta,
            )
        except Cancelado:
            raise
        except ErrorDeUso as exc:
            # La repesca es un extra: si falla, el guion que ya hay sigue valiendo.
            log.warning("   No he podido repescar esas páginas: %s", exc)
            continue
        nuevas = convertir_diapositivas(datos.get("diapositivas"))
        if not nuevas:
            log.info("   (confirmado: no hay materia aprovechable)")
            continue
        insertar_en_orden(guion.diapositivas, nuevas)
        recuperadas += len(nuevas)
        log.info("   %d diapositiva(s) recuperada(s)", len(nuevas))
    return recuperadas


def prompt_marco(cfg: Config, guion: Guion, info: InfoPdf) -> str:
    """Pide portada, índice y cierre a partir de los títulos ya generados."""
    titulos = "\n".join(f"  {i}. {d.titulo}" for i, d in enumerate(guion.diapositivas, 1) if d.titulo)
    pista = f"Título que figura en los metadatos del PDF: «{info.titulo_metadatos}».\n" if info.titulo_metadatos else ""
    return f"""Esta es la presentación ya montada a partir del documento «{info.ruta.name}»:

{titulos}

{pista}Redacta ahora el marco: título y subtítulo de la portada, el índice de bloques
temáticos (agrupando las diapositivas anteriores, no copiando sus títulos uno a uno)
y la diapositiva de cierre con las ideas que deben recordarse."""
