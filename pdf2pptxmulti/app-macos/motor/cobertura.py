"""
Módulo `cobertura` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path
from typing import Any
from typing import Final
from collections.abc import Sequence

from .configuracion import (
    CODIGO_LINEAS_POR_DIAPOSITIVA,
    LENGUAJES,
    TABLA_FILAS_POR_DIAPOSITIVA,
    TIPOS_DIAPOSITIVA,
    log,
)
from .datos import (
    Cancelado,
    Config,
    Diapositiva,
    Punto,
    comprobar_cancelacion,
)
from .extractos import (
    extractos_de_pagina,
)
from .figuras_busqueda import (
    figuras_de_pagina,
)
from .figuras_imagen import (
    _identicas,
    _miniatura,
    _parecidas,
)
from .figuras_regiones import (
    Extracto,
    _solapan,
)
from .pdf_origen import (
    abrir_pdf,
    texto_de_pagina,
)

def _sin_espacios(linea: str) -> str:
    return "".join(linea.split())


def _lineas_utiles(codigo: str) -> list[str]:
    return [_sin_espacios(x) for x in codigo.splitlines() if x.strip()]


def _como_en_el_pdf(codigo: str, original: str) -> str | None:
    """El tramo del original que coincide con «codigo», con su sangría; None si no está."""
    busca = _lineas_utiles(codigo)
    lineas = original.splitlines()
    con_texto = [i for i, x in enumerate(lineas) if x.strip()]
    for a in range(len(con_texto) - len(busca) + 1):
        if busca and [_sin_espacios(lineas[i]) for i in con_texto[a : a + len(busca)]] == busca:
            return "\n".join(lineas[con_texto[a] : con_texto[a + len(busca) - 1] + 1])
    return None


def _parecido_de_tablas(una: Sequence[Sequence[str]], otra: Sequence[Sequence[str]]) -> float:
    celdas = {_sin_espacios(c).lower() for f in una for c in f if c.strip()}
    otras = {_sin_espacios(c).lower() for f in otra for c in f if c.strip()}
    return len(celdas & otras) / len(celdas) if celdas else 0.0


def es_un_indice(tabla: Sequence[Sequence[str]]) -> bool:
    """
    ¿Es el índice del documento y no una tabla de datos?

    Tres columnas o más: número de apartado, título con letras y, al final, la
    página, en números que no bajan. La presentación lleva su propia diapositiva
    de contenido, así que avisar de que «falta» esa tabla es un falso aviso.
    """
    filas = [list(f) for f in tabla if any(c.strip() for c in f)]
    if len(filas) < 3 or any(len(f) < 3 for f in filas):
        return False
    primeras = [f[0].strip() for f in filas]
    ultimas = [f[-1].strip() for f in filas]
    if not all(re.fullmatch(r"\d+(\.\d+)*\.?", c) for c in primeras + ultimas):
        return False
    paginas = [int(c.split(".")[0]) for c in ultimas]
    return paginas == sorted(paginas) and all(re.search(r"[^\W\d_]{3}", f[1]) for f in filas)


def _tabla_ya_puesta(
    tabla: Sequence[Sequence[str]], diapositivas: Sequence[Diapositiva]
) -> bool:
    """
    ¿Están ya en alguna diapositiva las filas de datos de esta tabla del PDF?

    Se compara fila con fila, no celdas sueltas: dos tablas distintas del mismo
    asunto (los rangos públicos y los privados) comparten muchas celdas, pero
    ninguna fila. Una fila está puesta si otra lleva más de la mitad de sus
    celdas, y la tabla, si lo están al menos la mitad de sus filas.
    """

    def celdas(fila: Sequence[str]) -> set[str]:
        return {_sin_espacios(c).lower() for c in fila if c.strip()}

    puestas = [celdas(f) for d in diapositivas for f in d.tabla]
    datos = [c for f in tabla[1:] or tabla if (c := celdas(f))]
    halladas = sum(any(len(f & otra) > len(f) / 2 for otra in puestas) for f in datos)
    return bool(datos) and halladas >= len(datos) / 2


def ajustar_a_origen(diapositivas: Sequence[Diapositiva], cfg: Config) -> None:
    """Sustituye el código y las tablas del modelo por los del PDF cuando coinciden."""
    if cfg.pdf is None:
        return
    for d in diapositivas:
        if not d.pagina or not (d.codigo or d.tabla):
            continue
        for e in extractos_de_pagina(cfg.pdf, d.pagina, cfg.contrasena):
            if d.codigo and e.tipo == "codigo":
                exacto = _como_en_el_pdf(d.codigo, e.codigo)
                if exacto is not None:
                    d.codigo, d.lenguaje = exacto, d.lenguaje or e.lenguaje
                    break
            elif d.tabla and e.tipo == "tabla":
                misma_forma = len(d.tabla) == len(e.filas) and len(d.tabla[0]) == len(e.filas[0])
                if misma_forma and _parecido_de_tablas(d.tabla, e.filas) >= 0.7:
                    d.tabla = [list(f) for f in e.filas]
                    break


def anadir_lo_que_falta(
    diapositivas: list[Diapositiva], cfg: Config, lotes: Sequence[tuple[int, int]]
) -> int:
    """
    Añade una diapositiva por cada listado o tabla detectados que no esté en ninguna.

    Solo hasta la última página que el guion ha llegado a tratar.
    """
    if cfg.pdf is None:
        return 0
    ultima = max((d.pagina for d in diapositivas), default=0)
    en_codigo = {x for d in diapositivas for x in _lineas_utiles(d.codigo)}
    anadidas = 0
    for desde, hasta in lotes:
        for numero in range(desde, min(hasta, ultima) + 1):
            for e in extractos_de_pagina(cfg.pdf, numero, cfg.contrasena):
                if e.tipo == "codigo":
                    lineas = _lineas_utiles(e.codigo)
                    if sum(x in en_codigo for x in lineas) >= len(lineas) / 2:
                        continue
                elif _tabla_ya_puesta(e.filas, diapositivas):
                    continue
                anteriores = [i for i, d in enumerate(diapositivas) if 0 < d.pagina <= numero]
                sitio = anteriores[-1] + 1 if anteriores else len(diapositivas)
                vecina = diapositivas[sitio - 1] if sitio else None
                que = "código" if e.tipo == "codigo" else "tabla"
                # Con varias en la misma página, la vecina es la recién añadida.
                base = re.sub(r"( \((código|tabla)\))+$", "", vecina.titulo) if vecina else ""
                titulo = (
                    f"{base} ({que})"
                    if vecina and vecina.pagina == numero and vecina.tipo != "seccion"
                    else f"{que.capitalize()} de la página {numero}"
                )
                diapositivas.insert(
                    sitio,
                    Diapositiva(
                        titulo=titulo,
                        pagina=numero,
                        codigo=e.codigo,
                        lenguaje=e.lenguaje,
                        tabla=[list(f) for f in e.filas],
                    ),
                )
                anadidas += 1
    return anadidas


def _rangos(numeros: Sequence[int]) -> str:
    """«3-5, 17» a partir de [3, 4, 5, 17]."""
    tramos: list[list[int]] = []
    for n in sorted(set(numeros)):
        if tramos and n == tramos[-1][1] + 1:
            tramos[-1][1] = n
        else:
            tramos.append([n, n])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in tramos)


# Caracteres a partir de los cuales una página sin diapositiva merece mencionarse.
TEXTO_QUE_CUENTA: Final[int] = 300


def _hay_listado_sin_poner(extracto: Extracto, en_codigo: set[str]) -> bool:
    """¿Es un listado del que menos de la mitad de las líneas está en alguna diapositiva?"""
    lineas = _lineas_utiles(extracto.codigo)
    return sum(x in en_codigo for x in lineas) < len(lineas) / 2


def _hay_tabla_sin_poner(extracto: Extracto, diapositivas: Sequence[Diapositiva]) -> bool:
    """¿Es una tabla (no un índice) que no está en ninguna diapositiva?"""
    return not es_un_indice(extracto.filas) and not _tabla_ya_puesta(extracto.filas, diapositivas)


def _figuras_sin_poner(
    cfg: Config, ruta: Path, numero: int, extractos: Sequence[Extracto], usadas: set[tuple[int, bytes]]
) -> int:
    """Cuántas figuras de la página no se han colocado ni están ya escritas o descartadas."""
    sin_poner = 0
    for f in figuras_de_pagina(ruta, numero, cfg.contrasena):
        # Las ecuaciones van escritas en el texto de la diapositiva (o como ecuación de
        # PowerPoint): no son figuras que se hayan quedado fuera, y contarlas daba
        # avisos como «Figuras: 18» en un PDF con cuatro.
        if f.tipo == "ecuación":
            continue
        if f.caja and any(_solapan(f.caja, e.caja) > 0.6 for e in extractos):
            continue
        if any(_parecidas(f.huella, fuera) for fuera in cfg.figuras_excluidas):
            continue
        miniatura = _miniatura(f.datos)
        if not any(_identicas(miniatura, previa) for previa in usadas):
            sin_poner += 1
    return sin_poner


def _informe_de_lo_que_falta(
    figuras: Sequence[int], tablas: Sequence[int], listados: Sequence[int], paginas: Sequence[int]
) -> list[str]:
    """Una línea por cada cosa que ha quedado fuera, con sus páginas."""
    lineas = []
    for nombre, hallados in (("Figuras", figuras), ("Tablas", tablas), ("Listados", listados)):
        if hallados:
            lineas.append(f"{nombre}: {len(hallados)} (pág. {_rangos(hallados)})")
    if paginas:
        lineas.append(f"Páginas con texto sin ninguna diapositiva: {_rangos(paginas)}")
    return lineas


def lo_que_queda_fuera(
    diapositivas: Sequence[Diapositiva], cfg: Config, usadas: set[tuple[int, bytes]]
) -> list[str]:
    """
    Qué trae el PDF que no está en ninguna diapositiva, línea a línea.

    `usadas` son las miniaturas de las figuras colocadas en el montaje. Las
    figuras solo se miran si se pidieron.
    """
    citadas = {d.pagina for d in diapositivas if d.pagina and d.tipo != "seccion"}
    if cfg.pdf is None or not citadas:
        return []
    lector = abrir_pdf(cfg.pdf, cfg.contrasena)
    total = len(lector.pages)
    primera, ultima = cfg.paginas or (1, total)
    en_codigo = {x for d in diapositivas for x in _lineas_utiles(d.codigo)}
    figuras: list[int] = []
    tablas: list[int] = []
    listados: list[int] = []
    paginas: list[int] = []
    for numero in range(max(1, primera), min(total, ultima) + 1):
        comprobar_cancelacion(cfg)
        extractos = extractos_de_pagina(cfg.pdf, numero, cfg.contrasena)
        for e in extractos:
            if e.tipo == "codigo":
                if _hay_listado_sin_poner(e, en_codigo):
                    listados.append(numero)
            elif _hay_tabla_sin_poner(e, diapositivas):
                tablas.append(numero)
        if cfg.figuras:
            figuras += [numero] * _figuras_sin_poner(cfg, cfg.pdf, numero, extractos, usadas)
        if numero not in citadas and len(texto_de_pagina(lector, numero - 1)) >= TEXTO_QUE_CUENTA:
            paginas.append(numero)
    return _informe_de_lo_que_falta(figuras, tablas, listados, paginas)


def informar_de_lo_que_falta(
    diapositivas: Sequence[Diapositiva], cfg: Config, usadas: set[tuple[int, bytes]]
) -> list[str]:
    """Deja el informe en el registro como aviso. Nunca estropea una conversión."""
    try:
        lineas = lo_que_queda_fuera(diapositivas, cfg, usadas)
    except Cancelado:
        raise
    except Exception:  # noqa: BLE001 - el informe es un extra
        log.debug("Se ignora un fallo (informe de lo que queda fuera)", exc_info=True)
        return []
    if lineas:
        log.warning("⚠ Hay contenido del PDF que no está en la presentación:")
        for linea in lineas:
            log.warning("   %s", linea)
    return lineas


def _cortes_de_codigo(codigo: str, maximo: int) -> list[str]:
    """Parte un listado largo, a ser posible por una línea en blanco."""
    lineas = codigo.splitlines()
    trozos: list[str] = []
    while len(lineas) > maximo:
        corte = next((i for i in range(maximo, maximo // 2, -1) if not lineas[i].strip()), maximo)
        trozos.append("\n".join(lineas[:corte]).rstrip())
        lineas = lineas[corte:]
        while lineas and not lineas[0].strip():
            lineas = lineas[1:]
    if lineas:
        trozos.append("\n".join(lineas))
    return trozos


def tamanos_de_las_partes(filas: int, primera: int, paso: int, minimo: int = 3) -> list[int]:
    """
    Cuántas filas de datos lleva cada diapositiva de una tabla partida.

    La primera admite `primera` (los puntos de encima le quitan sitio) y las
    demás `paso`. Si la última se quedaría con menos de `minimo` filas, se le
    pasan filas de la anterior: tres y dos se leen mejor que cuatro y una.
    """
    tamanos: list[int] = []
    resto = filas
    capacidad = primera
    while resto > 0:
        tamanos.append(min(capacidad, resto))
        resto -= tamanos[-1]
        capacidad = paso
    while len(tamanos) > 1 and tamanos[-1] < minimo and tamanos[-2] > minimo:
        tamanos[-1] += 1
        tamanos[-2] -= 1
    return tamanos


def partir_codigo_y_tablas(diapositivas: Sequence[Diapositiva]) -> list[Diapositiva]:
    """Reparte en varias diapositivas los listados y las tablas que no caben en una."""
    resultado: list[Diapositiva] = []
    for d in diapositivas:
        codigos = _cortes_de_codigo(d.codigo, CODIGO_LINEAS_POR_DIAPOSITIVA) if d.codigo else []
        tablas: list[list[list[str]]] = []
        if d.tabla:
            paso = TABLA_FILAS_POR_DIAPOSITIVA - 1
            # El subtítulo y los puntos van encima de la primera parte y le quitan sitio.
            primera = max(3, paso - 2 * len(d.puntos) - bool(d.subtitulo))
            cortes = [1]
            for tamano in tamanos_de_las_partes(len(d.tabla) - 1, primera, paso):
                cortes.append(cortes[-1] + tamano)
            tablas = [[d.tabla[0], *d.tabla[a:b]] for a, b in zip(cortes, cortes[1:], strict=False) if a < b]
        # Código y tabla juntos no caben: cada cosa en la suya.
        piezas: list[tuple[str, list[list[str]]]] = [(c, []) for c in codigos] + [("", x) for x in tablas]
        if len(piezas) <= 1:
            resultado.append(d)
            continue
        for i, (codigo, tabla) in enumerate(piezas):
            resultado.append(
                replace(
                    d,
                    titulo=d.titulo if i == 0 else f"{d.titulo} (cont.)",
                    subtitulo=d.subtitulo if i == 0 else "",
                    puntos=list(d.puntos) if i == 0 else [],
                    remate=d.remate if i == len(piezas) - 1 else "",
                    notas=d.notas if i == 0 else "",
                    codigo=codigo,
                    tabla=tabla,
                    avisos=[],
                )
            )
    return resultado


def fusionar_pobres(
    diapositivas: Sequence[Diapositiva], maximo: int, con_figuras: bool
) -> list[Diapositiva]:
    """
    Une una diapositiva casi vacía con la contigua del mismo bloque.

    «Casi vacía» es de contenido, sin código ni tabla y con dos puntos o menos.
    El título de la segunda pasa a ser un punto, con los suyos sangrados debajo.
    Con figuras, solo se unen las de la misma página, para no perder la de otra.
    """

    def sencilla(d: Diapositiva) -> bool:
        return (
            d.tipo == "contenido"
            and not (d.codigo or d.tabla or d.figura or d.figura_propia or d.subtitulo)
            and bool(d.puntos)
        )

    resultado: list[Diapositiva] = []
    for d in diapositivas:
        previa = resultado[-1] if resultado else None
        if (
            previa is not None
            and sencilla(previa)
            and sencilla(d)
            and min(len(previa.puntos), len(d.puntos)) <= 2
            and len(previa.puntos) + len(d.puntos) + 1 <= maximo
            and (not con_figuras or previa.pagina == d.pagina)
        ):
            resultado[-1] = replace(
                previa,
                puntos=[
                    *previa.puntos,
                    Punto(texto=d.titulo.removesuffix(" (cont.)")),
                    *(replace(p, nivel=min(2, p.nivel + 1)) for p in d.puntos),
                ],
                remate=d.remate or previa.remate,
                notas="\n\n".join(x for x in (previa.notas, d.notas) if x),
            )
            log.debug("Diapositiva «%s» unida a «%s».", d.titulo, previa.titulo)
            continue
        resultado.append(d)
    return resultado


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 5. DIÁLOGO CON EL MODELO                                                 ║
# ╚═══════════════════════════════════════════════════════════════════════════╝

# Esquema del guion de un lote. Reglas de la salida estructurada de la API:
# todas las propiedades van en `required` (así el orden es estable) y los objetos
# llevan `additionalProperties: false`. No se admiten minimum/maximum, de modo
# que los límites numéricos se explican en la descripción.
ESQUEMA_LOTE: Final[dict[str, Any]] = {
    "type": "object",
    "properties": {
        "diapositivas": {
            "type": "array",
            "description": "Diapositivas de este lote, en orden de exposición.",
            "items": {
                "type": "object",
                "properties": {
                    "tipo": {
                        "type": "string",
                        "enum": list(TIPOS_DIAPOSITIVA),
                        "description": (
                            "seccion: separador de bloque temático. "
                            "contenido: título + puntos. "
                            "dos_columnas: comparación o antes/después. "
                            "cita: una idea o definición destacada."
                        ),
                    },
                    "titulo": {
                        "type": "string",
                        "description": "Título concreto e informativo, máximo 70 caracteres.",
                    },
                    "subtitulo": {
                        "type": "string",
                        "description": (
                            "Apoyo breve del título, o cadena vacía. "
                            "En dos_columnas, los dos encabezados separados por ' | '. "
                            "En cita, la fuente o el autor."
                        ),
                    },
                    "puntos": {
                        "type": "array",
                        "description": (
                            "Cuerpo de la diapositiva: de 3 a 6 puntos en contenido y "
                            "dos_columnas (de 0 a 3 si lleva código o tabla), 1 en cita, "
                            "ninguno en seccion."
                        ),
                        "items": {
                            "type": "object",
                            "properties": {
                                "texto": {
                                    "type": "string",
                                    "description": "Idea completa y autónoma, máximo 140 caracteres.",
                                },
                                "nivel": {
                                    "type": "integer",
                                    "enum": [0, 1, 2],
                                    "description": "Sangría: 0 principal, 1 detalle, 2 matiz.",
                                },
                                "columna": {
                                    "type": "integer",
                                    "enum": [0, 1],
                                    "description": "Solo en dos_columnas: 0 izquierda, 1 derecha.",
                                },
                            },
                            "required": ["texto", "nivel", "columna"],
                            "additionalProperties": False,
                        },
                    },
                    "codigo": {
                        "type": "string",
                        "description": (
                            "Listado de código del documento, copiado literalmente con su "
                            "sangría y sus saltos de línea. Cadena vacía si no hay."
                        ),
                    },
                    "lenguaje": {
                        "type": "string",
                        "enum": list(LENGUAJES),
                        "description": "Lenguaje de «codigo»; cadena vacía si no hay código.",
                    },
                    "tabla": {
                        "type": "array",
                        "description": (
                            "Tabla del documento: una lista por fila, la primera es la "
                            "cabecera, todas con las mismas columnas. Lista vacía si no hay."
                        ),
                        "items": {"type": "array", "items": {"type": "string"}},
                    },
                    "remate": {
                        "type": "string",
                        "description": (
                            "Una sola frase que cierre la diapositiva: la conclusión o la "
                            "advertencia que debe quedar. Máximo 110 caracteres. Cadena "
                            "vacía en las de tipo seccion y cita."
                        ),
                    },
                    "notas": {
                        "type": "string",
                        "description": "Notas del ponente: qué contar al exponer. Cadena vacía si no procede.",
                    },
                    "pagina": {
                        "type": "integer",
                        "description": "Página del PDF de la que sale el contenido; 0 si no se puede precisar.",
                    },
                    "figura_id": {
                        "type": "string",
                        "description": (
                            "Identificador, de la lista de figuras, de la que ilustra esta "
                            "diapositiva de contenido (por ejemplo F9.1). Si dos o tres figuras "
                            "forman un conjunto que se explica junto (un antes y un después, las "
                            "partes de un mismo esquema), sepáralas con comas: «F9.1, F9.2». "
                            "Cadena vacía si ninguna."
                        ),
                    },
                },
                "required": [
                    "tipo", "titulo", "subtitulo", "puntos", "codigo", "lenguaje", "tabla",
                    "remate", "notas", "pagina", "figura_id",
                ],
                "additionalProperties": False,
            },
        }
    },
    "required": ["diapositivas"],
    "additionalProperties": False,
}


# Esquema del marco: portada, índice y cierre, que se piden al final, cuando ya
# se conoce todo el contenido.
ESQUEMA_MARCO: Final[dict[str, Any]] = {
    "type": "object",
    "properties": {
        "titulo": {"type": "string", "description": "Título de la presentación, máximo 70 caracteres."},
        "subtitulo": {"type": "string", "description": "Subtítulo de una línea que sitúe el tema."},
        "indice": {
            "type": "array",
            "description": "De 3 a 8 bloques temáticos, en el orden en que se exponen.",
            "items": {"type": "string"},
        },
        "cierre_titulo": {"type": "string", "description": "Título de la diapositiva final."},
        "cierre_puntos": {
            "type": "array",
            "description": "De 3 a 5 ideas para recordar.",
            "items": {"type": "string"},
        },
    },
    "required": ["titulo", "subtitulo", "indice", "cierre_titulo", "cierre_puntos"],
    "additionalProperties": False,
}


REGLA_BLOQUES_LIBRES: Final[str] = (
    "Abre con una diapositiva «seccion» cada bloque temático, no solo el\n"
    "   primero: como referencia, una cada cuatro o seis diapositivas, y siempre que\n"
    "   el tema cambie de verdad. Su título es el del bloque, y es el que aparecerá\n"
    "   como etiqueta sobre las diapositivas siguientes: si solo hay un bloque, esa\n"
    "   etiqueta se repite en todas y deja de informar. Si el documento trae su\n"
    "   propio índice o sumario, úsalo para decidir los bloques."
)
