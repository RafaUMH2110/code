"""
Módulo `redaccion` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

from typing import Any
from typing import Final
from collections.abc import Sequence

from . import cliente as _cliente
from .cobertura import (
    ESQUEMA_LOTE,
    REGLA_BLOQUES_LIBRES,
)
from .configuracion import (
    CODIGO_LINEAS_POR_DIAPOSITIVA,
    log,
)
from .contenido import (
    construir_contenido,
)
from .datos import (
    Cancelado,
    Config,
    ErrorDeUso,
    comprobar_cancelacion,
)
from .pdf_origen import (
    InfoPdf,
)
from .previsiones import (
    tope_de,
)
from .utiles import (
    normalizar_texto,
)

# Solo con «Ecuaciones editables»: lo que vaya entre dólares sale como ecuación.
REGLA_FORMULAS = (
    "6 bis. Escribe TODA expresión matemática de «puntos», «subtitulo», «remate» y «tabla»\n"
    "    en LaTeX y entre signos de dólar, por ejemplo $G_p(z)=\\frac{z+1}{z(z-2)}$ o $T=0.5$.\n"
    "    La expresión entera en un solo par de dólares; las palabras y las unidades, fuera.\n"
    "    No uses dólares en «titulo», «seccion», «notas» ni «codigo».\n"
)


def prompt_sistema(cfg: Config) -> str:
    """Instrucciones fijas. Se marcan para caché: se repiten en cada lote."""
    # El encargo del perfil va al final, donde pesa más, y con una regla propia
    # para que quede claro que manda sobre las anteriores si se contradicen.
    bloques = REGLA_BLOQUES_LIBRES
    if cfg.bloques:
        lista = "\n".join(f"     · {b}" for b in cfg.bloques)
        bloques = (
            "Los bloques temáticos de esta presentación ya están decididos. Son "
            f"estos, en este orden:\n{lista}\n"
            "   Abre cada bloque con una diapositiva «seccion» cuyo título sea EXACTAMENTE\n"
            "   el del bloque, tal como está escrito arriba, y mete después las diapositivas\n"
            "   que le correspondan. No inventes bloques nuevos, no cambies su redacción y\n"
            "   no los reordenes. Si en las páginas de un lote no empieza ningún bloque,\n"
            "   no pongas ninguna diapositiva «seccion» en ese lote."
        )
    encargo = ""
    if cfg.instrucciones.strip():
        encargo = (
            "\n14. Encargo concreto para esta presentación, por encima de lo anterior "
            f"si algo se contradice:\n    {cfg.instrucciones.strip()}"
        )
    return f"""Eres un especialista en convertir documentación técnica y académica en
presentaciones que se entienden de un vistazo. Trabajas sobre un PDF y devuelves el
guion de las diapositivas.

REGLAS
1. Idioma de salida: {cfg.idioma}. Público: {cfg.publico}. Tono: {cfg.tono}.
2. Sintetiza, no transcribas. Una diapositiva es un titular con sus apoyos, no un
   párrafo troceado. Si una página del PDF no aporta nada (portadas, índices,
   bibliografía, créditos, cabeceras repetidas), omítela.
3. Los títulos afirman algo: «La realimentación reduce el error en régimen
   permanente», no «Realimentación». Máximo 70 caracteres.
4. Cada punto es una idea autónoma de como mucho 140 caracteres, sin punto final.
   Entre 3 y 6 puntos por diapositiva: si necesitas más, haz dos diapositivas.
   Aprovecha el espacio: no hagas una diapositiva para una o dos ideas sueltas;
   júntalas con las afines o desarróllalas con puntos de nivel 1 (ejemplos,
   condiciones, cifras) sacados del documento. No rellenes con generalidades.
5. Usa el nivel 1 solo para detallar el punto de nivel 0 inmediatamente anterior
   (ejemplos, cifras, condiciones). El nivel 2, con mucha moderación.
6. Conserva literales los datos que importan: fórmulas, unidades, valores
   numéricos, nombres propios y referencias normativas. No inventes cifras ni
   rellenes huecos: si el PDF no lo dice, no lo pongas.
{REGLA_FORMULAS if cfg.ecuaciones_editables else ""}7. Varía el tipo de diapositiva cuando el contenido lo pida: «dos_columnas»
   para comparaciones o antes/después, «cita» para una definición o una idea
   que deba quedar grabada.
7 bis. {bloques}
7 ter. «seccion» solo abre un bloque: lleva título y, si acaso, subtítulo, nunca
   puntos ni remate, y siempre va seguida de al menos una diapositiva del bloque.
   Todo lo que haya que contar (los objetivos, por ejemplo) va en una de contenido.
8. {"Rellena SIEMPRE «notas» en las diapositivas de contenido, dos_columnas y cita: 2-4 frases con lo que el ponente dice en voz alta y no está escrito en la diapositiva (el porqué, un ejemplo, el error típico, con qué enlaza). No repitas los puntos. Déjalo vacío solo en las de tipo «seccion»." if cfg.notas else "Deja «notas» como cadena vacía."}
9. Indica en «pagina» la página del PDF de la que procede cada diapositiva.
10. {"Las figuras del PDF se recortarán y se pondrán en la diapositiva, así que NO las describas («el esquema muestra tres capas», «en la figura se ve…»): escribe directamente lo que enseñan, como afirmaciones que se sostengan solas. De una figura cuenta solo lo que dice el texto del PDF (su pie, el párrafo que la explica): no interpretes detalles de la imagen que el texto no explique (colores, marcas, posiciones, objetos). Una foto con el pie «placa de prueba» es una placa de prueba, nada más." if cfg.figuras else "Si el PDF trae figuras o esquemas relevantes, cuenta lo que enseñan y lo que se concluye de ellos («el kernel es el único que accede al hardware»), no que existen («el esquema muestra tres capas»): quien lea la diapositiva no verá la imagen. Cuenta solo lo que el texto del PDF dice de cada figura; no interpretes detalles de la imagen (colores, marcas, posiciones) que el texto no explique."}
11. En «remate», una frase que cierre la diapositiva: la conclusión, el criterio
    o la advertencia que debe quedar. No repitas el título ni resumas los puntos;
    di lo que se sigue de ellos. Déjalo vacío en «seccion» y en «cita».
12. Código (Python, C, MATLAB u otro): si las páginas traen listados, llévalos a
    «codigo» COPIADOS LITERALMENTE, sin traducir, corregir ni abreviar con «…», e
    indica «lenguaje». La diapositiva es de tipo «contenido», con 0 a 3 puntos
    cortos que expliquen qué hace. Como mucho {CODIGO_LINEAS_POR_DIAPOSITIVA} líneas por diapositiva: un listado
    más largo se reparte en diapositivas consecutivas. Nunca pongas código en
    los puntos.
13. Tablas: léelas y llévalas a «tabla», fila a fila, con la cabecera primero y
    las celdas tal como están. No las conviertas en una lista de puntos; usa de
    0 a 3 puntos para decir qué hay que leer en ellas.
    No cites los números del documento («tabla 2.1», «figura 3», «listado 4»):
    en la presentación no existen. Di lo que enseñan.
{encargo}"""


# ── Planificar antes de redactar ─────────────────────────────────────────────
#
# Cada lote ve solo sus páginas y los últimos títulos. Con «planificar», una
# primera llamada lee el documento entero y decide qué diapositivas hay, en qué
# bloque van y qué no puede faltar; cada lote redacta después su parte del plan.

# Páginas que se planifican en una sola llamada.
MAX_PAGINAS_PLAN: Final[int] = 100


ESQUEMA_PLAN: Final[dict[str, Any]] = {
    "type": "object",
    "properties": {
        "plan": {
            "type": "array",
            "description": "Las diapositivas previstas, en orden de exposición.",
            "items": {
                "type": "object",
                "properties": {
                    "pagina": {"type": "integer", "description": "Página del PDF de la que sale."},
                    "bloque": {"type": "string", "description": "Bloque temático al que pertenece."},
                    "titulo": {"type": "string", "description": "Título provisional."},
                    "contenido": {
                        "type": "string",
                        "description": (
                            "En una o dos frases, qué cuenta y qué no puede faltar: figura, "
                            "tabla, listado, fórmula, ejemplo o cifra."
                        ),
                    },
                },
                "required": ["pagina", "bloque", "titulo", "contenido"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["plan"],
    "additionalProperties": False,
}


def prompt_plan(cfg: Config, desde: int, hasta: int, total_paginas: int, cupo: int) -> str:
    return f"""Páginas {desde}-{hasta} de {total_paginas} del documento.
TODAVÍA NO redactes las diapositivas: prepara solo el plan de la presentación.
- Como máximo {cupo} diapositivas, sin contar portada, índice ni cierre.
- Reparte el contenido de forma equilibrada: ninguna con una o dos ideas sueltas
  y ninguna idea repetida en dos.
- Si dos conceptos se explican comparándolos, planifica UNA diapositiva para los
  dos y di en «contenido» que va a dos columnas.
- Agrúpalas en pocos bloques temáticos y repite el nombre del bloque tal cual.
- No dejes fuera figuras, esquemas, tablas, listados ni ejemplos que enseñen
  algo, y di en «contenido» cuál es.
- En «pagina» pon la página donde ESTÁ la figura o la tabla, si la diapositiva
  depende de una: de esa página se tomará."""


def limpiar_plan(crudo: Any, desde: int, hasta: int) -> list[dict[str, Any]]:
    """Las entradas aprovechables del plan, con la página dentro del tramo."""
    entradas: list[dict[str, Any]] = []
    for fila in crudo if isinstance(crudo, list) else []:
        if not isinstance(fila, dict) or not str(fila.get("titulo") or "").strip():
            continue
        try:
            pagina = int(fila.get("pagina") or desde)
        except (TypeError, ValueError):
            pagina = desde
        entradas.append(
            {
                "pagina": min(max(pagina, desde), hasta),
                **{k: normalizar_texto(fila.get(k)) for k in ("bloque", "titulo", "contenido")},
            }
        )
    return entradas


def tramos_del_plan(lotes: Sequence[tuple[int, int]]) -> list[tuple[int, int]]:
    primera, ultima = lotes[0][0], lotes[-1][1]
    return [
        (a, min(a + MAX_PAGINAS_PLAN - 1, ultima)) for a in range(primera, ultima + 1, MAX_PAGINAS_PLAN)
    ]


def _cupo_del_tramo(cfg: Config, desde: int, hasta: int, lotes: Sequence[tuple[int, int]]) -> int:
    total = lotes[-1][1] - lotes[0][0] + 1
    return max(2, round(tope_de(cfg) * (hasta - desde + 1) / total))


def pedir_plan(
    cliente: Any,
    cfg: Config,
    info: InfoPdf,
    modo: str,
    lotes: Sequence[tuple[int, int]],
    sistema: str,
) -> list[dict[str, Any]]:
    """El plan del documento; lista vacía si no sale, y se redacta como siempre."""
    plan: list[dict[str, Any]] = []
    for desde, hasta in tramos_del_plan(lotes):
        comprobar_cancelacion(cfg)
        encargo = prompt_plan(cfg, desde, hasta, info.paginas, _cupo_del_tramo(cfg, desde, hasta, lotes))
        log.info("→ plan de la presentación (págs. %d-%d)", desde, hasta)
        try:
            datos = _cliente.llamar_modelo(
                cliente,
                cfg,
                sistema=sistema,
                contenido=construir_contenido(cfg, modo, desde, hasta, encargo),
                esquema=ESQUEMA_PLAN,
                etiqueta=f"plan (págs. {desde}-{hasta})",
            )
        except Cancelado:
            raise
        except ErrorDeUso as exc:
            log.warning("⚠ No he podido planificar (%s); redacto sin plan.", exc)
            return []
        plan += limpiar_plan(datos.get("plan"), desde, hasta)
    return plan


def anunciar_plan(plan: Sequence[dict[str, Any]]) -> None:
    if plan:
        bloques = list(dict.fromkeys(e["bloque"] for e in plan if e["bloque"]))
        log.info("   Plan: %d diapositiva(s) · bloques: %s", len(plan), " · ".join(bloques) or "—")


def plan_del_lote(plan: Sequence[dict[str, Any]], desde: int, hasta: int) -> str:
    """Lo que se le dice a un lote: su parte del plan y los títulos de las demás."""
    if not plan:
        return ""
    suyas = [e for e in plan if desde <= e["pagina"] <= hasta]
    otras = [e["titulo"] for e in plan if not desde <= e["pagina"] <= hasta]
    texto = "\n\nPLAN DE LA PRESENTACIÓN (decidido tras leer el documento entero)\n"
    if suyas:
        texto += "Redacta estas diapositivas, en este orden y sin dejarte lo que indican:\n"
        texto += "\n".join(
            f"  · [pág. {e['pagina']} · bloque «{e['bloque']}»] {e['titulo']}: {e['contenido']}" for e in suyas
        )
        texto += "\nUsa el nombre del bloque, tal cual, al abrir una diapositiva «seccion»."
    else:
        texto += "No hay ninguna prevista para estas páginas: devuelve una lista vacía salvo olvido claro."
    if otras:
        texto += "\nYa cubierto en otras partes (no lo repitas): " + " · ".join(otras)
    return texto


def prompt_lote(
    cfg: Config,
    desde: int,
    hasta: int,
    total_paginas: int,
    cupo: int,
    titulos_previos: Sequence[str],
    bloques: Sequence[str] = (),
    plan: Sequence[dict[str, Any]] = (),
) -> str:
    """Instrucciones del lote concreto, con el contexto de lo ya generado."""
    previstas = sum(desde <= e["pagina"] <= hasta for e in plan)
    cupo = previstas or cupo
    contexto = ""
    if titulos_previos:
        ultimos = "\n".join(f"  · {t}" for t in titulos_previos[-8:])
        contexto = (
            "\nDiapositivas ya generadas (no las repitas; continúa a partir de ellas):\n"
            f"{ultimos}\n"
        )
    aviso_bloques = ""
    if bloques:
        nombres = "\n".join(f"  · {b}" for b in bloques)
        aviso_bloques = (
            f"\nBloques que corresponden a estas páginas:\n{nombres}\n"
            "Usa estos nombres literalmente en las diapositivas «seccion» que abras.\n"
        )
    return f"""Páginas {desde}-{hasta} de {total_paginas} del documento.{contexto}{aviso_bloques}
Genera como máximo {cupo} diapositivas para esta parte. Si estas páginas no
contienen materia aprovechable, devuelve una lista vacía.{plan_del_lote(plan, desde, hasta)}"""


def prompt_repesca(
    cfg: Config, desde: int, hasta: int, total_paginas: int, cupo: int, titulos_previos: Sequence[str]
) -> str:
    """
    Segunda pasada sobre páginas que no dieron ninguna diapositiva.

    Se le dice al modelo explícitamente que ya las vio y que no sacó nada, que
    es la información que le falta para no repetir la misma decisión.
    """
    contexto = ""
    if titulos_previos:
        ultimos = "\n".join(f"  · {t}" for t in titulos_previos[-10:])
        contexto = f"\nDiapositivas ya generadas (no repitas ninguna):\n{ultimos}\n"
    return f"""Páginas {desde}-{hasta} de {total_paginas} del documento.{contexto}
Estas páginas no produjeron ninguna diapositiva en la primera pasada y han
quedado fuera de la presentación. Míralas otra vez: si llevan materia docente
—explicaciones, procedimientos, esquemas, ejemplos, conclusiones—, genera hasta
{cupo} diapositivas que la recojan, continuando el hilo de las anteriores.

Si de verdad no hay nada aprovechable (portada, índice, página en blanco, solo
bibliografía o créditos), devuelve una lista vacía: no inventes contenido ni
rellenes con generalidades."""


# Esquema de UNA diapositiva, para rehacerla sin tocar el resto del guion.
# Reutiliza literalmente el de los lotes: así una diapositiva rehecha tiene
# exactamente la misma forma que las demás y no hay dos definiciones que
# mantener en paralelo.
ESQUEMA_DIAPOSITIVA: Final[dict[str, Any]] = {
    "type": "object",
    "properties": {"diapositiva": ESQUEMA_LOTE["properties"]["diapositivas"]["items"]},
    "required": ["diapositiva"],
    "additionalProperties": False,
}


# Matices de uso corriente al rehacer, para no escribirlos cada vez. La app los
# ofrece como botones; en la línea de órdenes valen como atajo de --matiz.
MATICES: Final[dict[str, str]] = {
    "concreta": "Más concreta: datos, cifras y casos del documento en vez de generalidades.",
    "breve": "Con menos texto: menos puntos y más cortos; que se lea de un vistazo.",
    "simple": "Más sencilla de entender, sin perder rigor: menos jerga y una idea por punto.",
    "profunda": "Con más profundidad técnica: el porqué, las condiciones y los límites.",
    "titular": "Cambia el titular por uno que afirme lo esencial, y ajusta los puntos.",
    "dividir": "Esta diapositiva lleva demasiado: quédate con lo más importante.",
}
