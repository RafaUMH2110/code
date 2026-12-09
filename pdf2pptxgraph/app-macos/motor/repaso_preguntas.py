"""
Módulo `repaso_preguntas` del motor de PDF2PPTXGraph.
"""

from __future__ import annotations

import re
from typing import Any
from typing import Final
from typing import Sequence

from .terceros import (  # noqa: F401
    anthropic,
)

from . import cliente as _cliente
from . import redaccion as _redaccion
from .configuracion import (
    log,
)
from .datos import (
    Config,
    Diapositiva,
    Guion,
    Pregunta,
    Punto,
)
from .guion_json import (
    convertir_preguntas,
)

# ── Preguntas de repaso ──────────────────────────────────────────────────────
#
# Del mismo guion, sin volver a mirar el PDF: lo que se pregunta es lo que se
# ha contado, no todo lo que había en el documento. Así las preguntas no
# aparecen sobre algo que no se dio en clase, y la llamada es corta.

PREGUNTAS_POR_BLOQUE: Final[int] = 3


MAX_PREGUNTAS: Final[int] = 40


TITULO_PREGUNTAS: Final[str] = "Preguntas de repaso"


# La salida estructurada no admite minItems/maxItems ni minimum/maximum (da un
# 400): los límites —cuatro opciones, «correcta» entre 0 y 3— los pide el prompt
# y los impone `convertir_preguntas`.
ESQUEMA_PREGUNTAS: Final[dict[str, Any]] = {
    "type": "object",
    "properties": {
        "preguntas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "enunciado": {"type": "string"},
                    "opciones": {"type": "array", "items": {"type": "string"}},
                    "correcta": {"type": "integer"},
                    "porque": {"type": "string"},
                    "bloque": {"type": "string"},
                    "pagina": {"type": "integer"},
                },
                "required": ["enunciado", "opciones", "correcta", "porque", "bloque", "pagina"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["preguntas"],
    "additionalProperties": False,
}


def prompt_preguntas(cfg: Config, guion: Guion, por_bloque: int) -> str:
    """
    Pide preguntas de repaso sobre lo que dice el guion, bloque a bloque.

    Se le pasa el guion escrito, no el PDF: preguntar sobre lo que no se ha
    contado en clase es el fallo que hay que evitar, y de paso la llamada es
    mucho más corta que la conversión.
    """
    bloques = bloques_del_guion(guion)
    resumen: list[str] = []
    for bloque, diapositivas in bloques.items():
        resumen.append(f"\n### {bloque or 'Sin bloque'}")
        for d in diapositivas:
            linea = f"- ({d.pagina or '?'}) {d.titulo}"
            if d.puntos:
                linea += ": " + "; ".join(p.texto for p in d.puntos[:4])
            resumen.append(linea)

    cuantas = min(MAX_PREGUNTAS, max(1, por_bloque) * max(1, len(bloques)))
    return f"""A partir del guion de esta presentación, escribe preguntas de repaso
para los asistentes.

Reglas:
1. {por_bloque} preguntas por cada bloque, en el orden en que están. Como mucho
   {cuantas} en total.
2. Pregunta SOLO sobre lo que dice el guion. Si algo no está contado ahí, no se
   pregunta: estas preguntas se ponen al final de esa misma presentación.
3. Cada pregunta lleva cuatro opciones y una sola correcta. Las tres falsas han
   de ser verosímiles —errores que de verdad se cometen—, no absurdas ni más
   cortas que la buena. No uses «todas las anteriores» ni «ninguna».
4. Si algo se entiende mejor razonándolo que eligiendo, deja «opciones» vacía:
   será una pregunta abierta para lanzar en clase.
5. «porque» justifica la respuesta en una o dos frases, con lo que dice el
   guion. Va a las notas del ponente, no a la diapositiva.
6. «bloque» es el nombre del bloque tal como aparece arriba, y «pagina» la
   página del documento de la que sale lo preguntado.
7. Pregunta por lo que importa: relaciones, condiciones, consecuencias y
   criterios de decisión. Nada de preguntas sobre una cifra suelta que se
   contesten recordando un número.
8. Mismo idioma que el guion ({cfg.idioma}).

Guion:
{chr(10).join(resumen)}"""


def bloques_del_guion(guion: Guion) -> dict[str, list[Diapositiva]]:
    """Las diapositivas de contenido agrupadas por su bloque, en orden."""
    grupos: dict[str, list[Diapositiva]] = {}
    for d in guion.diapositivas:
        if d.tipo == "seccion" or not (d.titulo or d.puntos):
            continue
        grupos.setdefault(d.seccion, []).append(d)
    return grupos


def generar_preguntas(
    cliente: anthropic.Anthropic, cfg: Config, guion: Guion, por_bloque: int = 0
) -> list[Pregunta]:
    """Pide al modelo las preguntas de repaso del guion ya escrito."""
    cuantas = por_bloque or cfg.preguntas or PREGUNTAS_POR_BLOQUE
    instrucciones = prompt_preguntas(cfg, guion, cuantas)
    datos = _cliente.llamar_modelo(
        cliente,
        cfg,
        sistema=_redaccion.prompt_sistema(cfg),
        contenido=[{"type": "text", "text": instrucciones}],
        esquema=ESQUEMA_PREGUNTAS,
        etiqueta="preguntas de repaso",
    )
    preguntas = convertir_preguntas(datos.get("preguntas"))[:MAX_PREGUNTAS]
    log.info(
        "%d pregunta(s) de repaso sobre %d bloque(s).",
        len(preguntas),
        len({p.bloque for p in preguntas}),
    )
    return preguntas


def preguntas_a_diapositivas(preguntas: Sequence[Pregunta]) -> list[Diapositiva]:
    """
    Las preguntas, como diapositivas para el final de la presentación.

    La respuesta nunca va en la diapositiva: va a las notas del ponente, que es
    quien la lee. Proyectar la pregunta con la respuesta debajo no sirve de nada.
    """
    if not preguntas:
        return []
    hechas: list[Diapositiva] = [
        Diapositiva(tipo="seccion", titulo=TITULO_PREGUNTAS, subtitulo="Para comprobar lo visto")
    ]
    for numero, pregunta in enumerate(preguntas, 1):
        puntos = [
            Punto(texto=f"{chr(ord('a') + i)}) {opcion}", nivel=0)
            for i, opcion in enumerate(pregunta.opciones)
        ]
        notas = f"Respuesta: {pregunta.respuesta()}"
        if pregunta.porque and not pregunta.abierta:
            notas += f"\n{pregunta.porque}"
        if pregunta.bloque:
            notas += f"\n(Bloque: {pregunta.bloque})"
        hechas.append(
            Diapositiva(
                tipo="contenido",
                titulo=f"{numero}. {pregunta.enunciado}",
                subtitulo="",
                puntos=puntos,
                notas=notas,
                pagina=0,  # sin página: estas no llevan figura del documento
                seccion=TITULO_PREGUNTAS,
                sin_figura=True,
            )
        )
    return hechas


def _gift(texto: str) -> str:
    """Escapa lo que en formato GIFT tiene significado propio."""
    texto = " ".join(texto.split())
    return re.sub(r"([\\~=#{}:])", r"\\\1", texto)


def preguntas_a_gift(guion: Guion, preguntas: Sequence[Pregunta]) -> str:
    """
    Las preguntas en formato GIFT, para importarlas en el banco de Moodle.

    Las de opciones salen como elección múltiple y las abiertas como ensayo.
    Cada bloque va a su propia categoría.
    """
    raiz = " ".join((guion.titulo or TITULO_PREGUNTAS).replace("/", "-").split())
    lineas: list[str] = []
    categoria = ""
    for numero, pregunta in enumerate(preguntas, 1):
        bloque = " ".join(pregunta.bloque.replace("/", "-").split())
        nueva = f"$course$/{raiz}" + (f"/{bloque}" if bloque else "")
        if nueva != categoria:
            categoria = nueva
            lineas += [f"$CATEGORY: {categoria}", ""]
        cabecera = f"::P{numero:02d}::{_gift(pregunta.enunciado)}"
        porque = f"####{_gift(pregunta.porque)}" if pregunta.porque else ""
        if pregunta.abierta:
            lineas += [cabecera + " {}", ""]
            continue
        lineas.append(cabecera + " {")
        for i, opcion in enumerate(pregunta.opciones):
            lineas.append(f"  {'=' if i == pregunta.correcta else '~'}{_gift(opcion)}")
        if porque:
            lineas.append(f"  {porque}")
        lineas += ["}", ""]
    return "\n".join(lineas).rstrip() + "\n"


def preguntas_a_markdown(guion: Guion, preguntas: Sequence[Pregunta]) -> str:
    """
    Las preguntas como documento aparte, con las respuestas al final.

    En Markdown porque es lo que se sube a isa.umh.es o a GitHub Pages sin
    convertir nada, y se lee tal cual en el editor.
    """
    lineas = [f"# {TITULO_PREGUNTAS}: {guion.titulo}", ""]
    if guion.origen:
        lineas += [f"Sobre *{guion.origen}*.", ""]

    bloque_actual = object()
    for numero, pregunta in enumerate(preguntas, 1):
        if pregunta.bloque != bloque_actual:
            bloque_actual = pregunta.bloque
            if bloque_actual:
                lineas += [f"## {bloque_actual}", ""]
        lineas.append(f"**{numero}.** {pregunta.enunciado}")
        lineas.append("")
        for i, opcion in enumerate(pregunta.opciones):
            lineas.append(f"- {chr(ord('a') + i)}) {opcion}")
        if pregunta.opciones:
            lineas.append("")

    lineas += ["---", "", "## Respuestas", ""]
    for numero, pregunta in enumerate(preguntas, 1):
        lineas.append(f"**{numero}.** {pregunta.respuesta()}")
        if pregunta.porque and not pregunta.abierta:
            lineas.append(f"  {pregunta.porque}")
        lineas.append("")
    return "\n".join(lineas).rstrip() + "\n"
