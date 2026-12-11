"""
Módulo `previsiones` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

from dataclasses import replace
import math
import re
from dataclasses import dataclass
from typing import Any
from typing import Final
from collections.abc import Iterable
from collections.abc import Sequence

from .catalogo import (
    modelos_de,
    proveedor_de,
)
from .cliente import (
    CARACTERES_POR_TOKEN,
    HORQUILLA,
    TOKENS_ANDAMIAJE,
    TOKENS_IMAGEN_PAGINA,
    TOKENS_POR_DIAPOSITIVA,
    TOKENS_POR_LINEA_DE_PLAN,
)
from .configuracion import (
    DIAPOSITIVAS_POR_PAGINA_AUTO,
    FECHA_TARIFA,
    LENGUAJES,
    MINIMO_AUTOMATICO,
    PRECIOS,
    TIPOS_DIAPOSITIVA,
    log,
)
from .datos import (
    Config,
    Diapositiva,
    Punto,
)
from .extractos import (
    limpiar_tabla,
)
from .historial import (
    Apunte,
)
from .pdf_origen import (
    InfoPdf,
    abrir_pdf,
    partir_en_lotes,
)
from .utiles import (
    normalizar_texto,
)

@dataclass(frozen=True, slots=True)
class Estimacion:
    """Lo que previsiblemente va a costar una conversión, antes de lanzarla."""

    paginas: int  # páginas que se van a procesar
    lotes: int
    entrada: int  # tokens de entrada previstos
    salida: int  # tokens de salida previstos
    modo: str

    def coste(self, modelo: str) -> float | None:
        """Dólares previstos con ese modelo, o None si no se conoce su tarifa."""
        tarifa = PRECIOS.get(modelo)
        if tarifa is None:
            return None
        entrada, salida, _, _ = tarifa
        return (self.entrada * entrada + self.salida * salida) / 1_000_000

    def escrito(self, modelo: str) -> str:
        """La horquilla de coste, lista para enseñarla."""
        dolares = self.coste(modelo)
        if dolares is None:
            return ""
        bajo, alto = dolares * HORQUILLA[0], dolares * HORQUILLA[1]
        if alto < 0.01:
            return "menos de 0,01 $"
        if bajo < 0.01:
            return f"hasta {alto:.2f} $".replace(".", ",")
        return f"entre {bajo:.2f} y {alto:.2f} $".replace(".", ",")

    def resumen(self, modelo: str) -> str:
        """Una línea con lo que se va a procesar y lo que se prevé que cueste."""
        entrada = f"{self.entrada:,}".replace(",", ".")
        salida = f"{self.salida:,}".replace(",", ".")
        cabeza = (
            f"{self.paginas} página(s) en {self.lotes} lote(s), modo «{self.modo}» · "
            f"~{entrada} tokens de entrada y ~{salida} de salida"
        )
        coste = self.escrito(modelo)
        return f"{cabeza} · {coste} (tarifa de {FECHA_TARIFA})" if coste else cabeza


def estimar_tokens(cfg: Config, info: InfoPdf, modo: str) -> Estimacion:
    """
    Cuántos tokens va a mover la conversión, sin llamar a la API.

    No lee el PDF entero: usa la media de caracteres por página que ya calculó
    `analizar_pdf` muestreando. Por eso es una estimación y no una medida.
    """
    lotes = partir_en_lotes(info.paginas, cfg.paginas_por_lote, cfg.paginas)
    paginas = sum(hasta - desde + 1 for desde, hasta in lotes)
    tokens_texto = round(info.caracteres_por_pagina / CARACTERES_POR_TOKEN)

    por_pagina = tokens_texto + (TOKENS_IMAGEN_PAGINA if modo == "documento" else 0)
    entrada = paginas * por_pagina + len(lotes) * TOKENS_ANDAMIAJE

    # El cupo por lote es el mismo reparto que hace `generar_guion`, y el
    # modelo rara vez lo agota: se cuenta entero porque es el techo razonable.
    # En automático el tope es holgado: se cuentan dos por página.
    tope = cfg.max_diapositivas or max(MINIMO_AUTOMATICO, 2 * sum(h - d + 1 for d, h in lotes))
    cupo = max(2, math.ceil(tope / len(lotes)))
    diapositivas = min(tope, cupo * len(lotes))
    salida = min(diapositivas * TOKENS_POR_DIAPOSITIVA, cfg.max_tokens * len(lotes))

    if cfg.planificar:
        # Una lectura más del documento, y el plan viaja después en cada lote.
        plan = diapositivas * TOKENS_POR_LINEA_DE_PLAN
        entrada += paginas * por_pagina + TOKENS_ANDAMIAJE + len(lotes) * plan // 2
        salida += plan

    return Estimacion(
        paginas=paginas, lotes=len(lotes), entrada=entrada, salida=salida, modo=modo
    )


# ── Previsión del número de diapositivas ────────────────────────────────────
#
# Diapositivas de contenido por página del PDF. Un PDF que ya es una
# presentación (poco texto por página) suele dar casi una por página; un
# artículo o unos apuntes densos se condensan mucho más. Son cifras de partida,
# no una medida: en cuanto hay historial se usa el ritmo real del usuario.
CARACTERES_PAGINA_CLARA: Final[int] = 800  # hasta aquí, ~1 diapositiva por página


CARACTERES_PAGINA_DENSA: Final[int] = 3_500  # a partir de aquí, el ritmo mínimo


RITMO_PAGINA_CLARA: Final[float] = 1.0


RITMO_PAGINA_DENSA: Final[float] = 0.45


HORQUILLA_DIAPOSITIVAS: Final[tuple[float, float]] = (0.75, 1.30)


@dataclass(frozen=True, slots=True)
class PrevisionDiapositivas:
    """Cuántas diapositivas saldrán, antes de llamar a la API."""

    minimo: int
    probable: int
    maximo: int
    origen: str  # «historial» o «densidad del PDF»
    recortado: bool  # el máximo es bajo para este PDF: el modelo tendrá que condensar
    sugerido: int  # máximo de contenido con el que no condensaría (0 si no hace falta)
    extras: int  # portada, índice y cierre, ya sumadas arriba

    def escrito(self) -> str:
        if self.minimo >= self.maximo:
            return f"~{self.probable} diapositivas"
        return f"~{self.probable} diapositivas ({self.minimo}–{self.maximo})"


def tope_de(cfg: Config, paginas: int | None = None) -> int:
    """
    El máximo de diapositivas de contenido que rige: el fijado o, con 0
    («automático»), uno proporcional a las páginas que se convierten.
    """
    if cfg.max_diapositivas > 0:
        return cfg.max_diapositivas
    if paginas is None:
        if cfg.paginas:
            paginas = cfg.paginas[1] - cfg.paginas[0] + 1
        else:
            assert cfg.pdf is not None
            paginas = len(abrir_pdf(cfg.pdf, cfg.contrasena).pages)
    return max(MINIMO_AUTOMATICO, paginas * DIAPOSITIVAS_POR_PAGINA_AUTO)


def prever_diapositivas(
    cfg: Config, info: InfoPdf, apuntes: Sequence[Apunte] = ()
) -> PrevisionDiapositivas:
    """
    Cuántas diapositivas va a tener el .pptx, sin llamar a la API.

    Con historial, usa la mediana de diapositivas por página de las últimas
    conversiones (la cifra del historial cuenta portada, índice y cierre, así
    que se le restan los de la configuración actual). Sin él, parte de la
    densidad de texto de cada página. En los dos casos el contenido no pasa del
    máximo de `cfg`, y se suman portada, índice y cierre.
    """
    lotes = partir_en_lotes(info.paginas, cfg.paginas_por_lote, cfg.paginas)
    paginas = sum(hasta - desde + 1 for desde, hasta in lotes)
    extras = 1 + int(cfg.indice) + int(cfg.cierre)

    utiles = [a for a in apuntes if a.paginas > 0 and a.diapositivas > extras]
    if utiles:
        ritmos = sorted((a.diapositivas - extras) / a.paginas for a in utiles[:10])
        ritmo = ritmos[len(ritmos) // 2]
        origen = "historial"
    else:
        c = info.caracteres_por_pagina
        if c <= CARACTERES_PAGINA_CLARA:
            ritmo = RITMO_PAGINA_CLARA
        elif c >= CARACTERES_PAGINA_DENSA:
            ritmo = RITMO_PAGINA_DENSA
        else:
            t = (c - CARACTERES_PAGINA_CLARA) / (CARACTERES_PAGINA_DENSA - CARACTERES_PAGINA_CLARA)
            ritmo = RITMO_PAGINA_CLARA + t * (RITMO_PAGINA_DENSA - RITMO_PAGINA_CLARA)
        origen = "densidad del PDF"

    esperado = max(1, round(paginas * ritmo))
    alto = max(esperado, round(esperado * HORQUILLA_DIAPOSITIVAS[1]))
    bajo = max(1, round(esperado * HORQUILLA_DIAPOSITIVAS[0]))
    tope = tope_de(cfg, paginas)
    recortado = cfg.max_diapositivas > 0 and alto > tope
    if not cfg.max_diapositivas:
        tope = max(tope, alto)
    sugerido = alto if recortado else 0
    return PrevisionDiapositivas(
        minimo=min(bajo, tope) + extras,
        probable=min(esperado, tope) + extras,
        maximo=min(alto, tope) + extras,
        origen=origen,
        recortado=recortado,
        sugerido=sugerido,
        extras=extras,
    )


def comparar_modelos(estimacion: Estimacion, modelo: str) -> list[tuple[str, float]]:
    """
    El coste previsto con cada modelo del mismo proveedor, del más barato al más caro.

    Sirve para la frase «con este modelo ~0,40 $; con haiku, ~0,03 $»: a veces
    el trabajo no necesita el modelo caro y se ve de un vistazo.
    """
    costes = []
    # Solo los del mismo proveedor: proponer uno de otro obligaría a tener su clave.
    for nombre in modelos_de(proveedor_de(modelo)):
        dolares = estimacion.coste(nombre)
        if dolares is not None:
            costes.append((nombre, dolares))
    costes.sort(key=lambda par: par[1])
    return costes


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 6. CONSTRUCCIÓN DEL GUION                                                ║
# ╚═══════════════════════════════════════════════════════════════════════════╝


def convertir_diapositivas(bruto: Any) -> list[Diapositiva]:
    """Pasa la lista JSON del modelo a objetos Diapositiva, saneando lo que llegue."""
    diapositivas: list[Diapositiva] = []
    for item in bruto if isinstance(bruto, list) else []:
        if not isinstance(item, dict):
            continue
        titulo = normalizar_texto(item.get("titulo"))
        # El enum puede volver con otra capitalización: comparamos en minúsculas.
        tipo = normalizar_texto(item.get("tipo")).lower().replace(" ", "_")
        if tipo not in TIPOS_DIAPOSITIVA:
            tipo = "contenido"
        puntos: list[Punto] = []
        for p in item.get("puntos") or []:
            if isinstance(p, dict):
                texto = normalizar_texto(p.get("texto"))
                nivel, columna = p.get("nivel", 0), p.get("columna", 0)
            else:
                texto, nivel, columna = normalizar_texto(p), 0, 0
            if texto:
                puntos.append(
                    Punto(
                        texto=texto,
                        nivel=min(2, max(0, int(nivel or 0))),
                        columna=1 if int(columna or 0) else 0,
                    )
                )
        codigo = _codigo_limpio(item.get("codigo"))
        tabla = limpiar_tabla(item.get("tabla"))
        lenguaje = normalizar_texto(item.get("lenguaje")).lower()
        if codigo or tabla:
            tipo = "contenido"
        if not titulo and not puntos and not codigo and not tabla:
            continue
        diapositivas.append(
            Diapositiva(
                tipo=tipo,
                titulo=titulo or "(sin título)",
                subtitulo=normalizar_texto(item.get("subtitulo")),
                puntos=puntos,
                remate=normalizar_texto(item.get("remate")),
                notas=str(item.get("notas") or "").strip(),
                pagina=max(0, int(item.get("pagina") or 0)),
                seccion=normalizar_texto(item.get("seccion")),
                sin_figura=bool(item.get("sin_figura")),
                figura=int(item.get("figura") or 0),
                figura_id=str(item.get("figura_id") or "").strip().strip("[]").upper(),
                figuras_extra=_huellas_validas(item.get("figuras_extra")),
                figura_propia=str(item.get("figura_propia") or ""),
                recorte=_recorte_valido(item.get("recorte")),
                codigo=codigo,
                lenguaje=(lenguaje if lenguaje in LENGUAJES else "otro") if codigo else "",
                tabla=tabla,
            )
        )
    return diapositivas


def _codigo_limpio(crudo: Any) -> str:
    """El listado sin vallas de Markdown, tabuladores ni caracteres que rompan el XML."""
    texto = str(crudo or "").replace("\r\n", "\n").replace("\r", "\n").expandtabs(4)
    texto = re.sub(r"[\x00-\x08\x0b-\x1f]", "", texto)
    texto = re.sub(r"\A\s*```[\w+-]*\n|\n```\s*\Z", "", texto)
    return "\n".join(x.rstrip() for x in texto.split("\n")).strip("\n")


def abrir_secciones(diapositivas: Iterable[Diapositiva]) -> list[Diapositiva]:
    """
    Un separador solo dibuja título y subtítulo: lo demás que traiga se perdería.

    Sus puntos y su remate pasan a una diapositiva de contenido justo detrás.
    """
    resultado: list[Diapositiva] = []
    for d in diapositivas:
        if d.tipo != "seccion" or not (d.puntos or d.remate):
            resultado.append(d)
            continue
        resultado.append(replace(d, puntos=[], remate="", notas=""))
        resultado.append(replace(d, tipo="contenido", subtitulo=""))
    return resultado


def quitar_separadores_vacios(diapositivas: Sequence[Diapositiva]) -> tuple[list[Diapositiva], list[str]]:
    """
    Trata los separadores tras los que no viene nada del bloque.

    Con subtítulo, pasan a ser una diapositiva que lo dice; sin él, se quitan.
    Devuelve las diapositivas y los títulos quitados.
    """
    resultado: list[Diapositiva] = []
    quitados: list[str] = []
    for i, d in enumerate(diapositivas):
        vacio = d.tipo == "seccion" and (i + 1 == len(diapositivas) or diapositivas[i + 1].tipo == "seccion")
        if not vacio:
            resultado.append(d)
        elif d.subtitulo:
            resultado.append(replace(d, tipo="contenido", subtitulo="", puntos=[Punto(texto=d.subtitulo)]))
        else:
            quitados.append(d.titulo)
    return resultado, quitados


def marcar_secciones(diapositivas: Sequence[Diapositiva]) -> None:
    """
    Anota en cada diapositiva a qué bloque temático pertenece.

    La etiqueta es el título de la última diapositiva de tipo «seccion», y las
    plantillas que lo pidan la muestran sobre el título (el «kicker»).
    """
    actual = ""
    for d in diapositivas:
        if d.tipo == "seccion":
            actual = d.titulo
        elif not d.seccion:
            d.seccion = actual


def dividir_largas(diapositivas: Iterable[Diapositiva], maximo: int) -> list[Diapositiva]:
    """Parte en varias las diapositivas con demasiados puntos («(cont.)»)."""
    resultado: list[Diapositiva] = []
    for d in diapositivas:
        if d.tipo != "contenido" or len(d.puntos) <= maximo:
            resultado.append(d)
            continue
        # Cortamos por puntos de nivel 0 para no separar un detalle de su idea, y
        # en partes parecidas: mejor 4 y 3 que 6 y una continuación casi vacía.
        reparto = math.ceil(len(d.puntos) / math.ceil(len(d.puntos) / maximo))
        trozos: list[list[Punto]] = [[]]
        for punto in d.puntos:
            if len(trozos[-1]) >= reparto and punto.nivel == 0:
                trozos.append([])
            trozos[-1].append(punto)
        for i, trozo in enumerate(trozos):
            resultado.append(
                Diapositiva(
                    tipo=d.tipo,
                    titulo=d.titulo if i == 0 else f"{d.titulo} (cont.)",
                    subtitulo=d.subtitulo if i == 0 else "",
                    puntos=trozo,
                    remate=d.remate if i == len(trozos) - 1 else "",
                    notas=d.notas if i == 0 else "",
                    pagina=d.pagina,
                    seccion=d.seccion,
                    figura=d.figura if i == 0 else 0,
                    figuras_extra=d.figuras_extra if i == 0 else [],
                    codigo=d.codigo if i == 0 else "",
                    lenguaje=d.lenguaje if i == 0 else "",
                    tabla=d.tabla if i == 0 else [],
                )
            )
        log.debug("Diapositiva «%s» partida en %d.", d.titulo, len(trozos))
    return resultado


def rangos(numeros: Iterable[int]) -> str:
    """Lista de números como rangos legibles: [1,2,3,7] → «1-3, 7»."""
    quedan = sorted(set(numeros))
    if not quedan:
        return ""
    trozos, inicio, previo = [], quedan[0], quedan[0]
    for numero in quedan[1:]:
        if numero == previo + 1:
            previo = numero
            continue
        trozos.append(f"{inicio}-{previo}" if previo > inicio else str(inicio))
        inicio = previo = numero
    trozos.append(f"{inicio}-{previo}" if previo > inicio else str(inicio))
    return ", ".join(trozos)


def _huellas_validas(crudo: Any) -> list[int]:
    """Las huellas de las figuras extra del JSON: enteros distintos de cero, sin repetir."""
    huellas: list[int] = []
    for valor in crudo if isinstance(crudo, list) else []:
        try:
            huella = int(valor)
        except (TypeError, ValueError):
            continue
        if huella and huella not in huellas:
            huellas.append(huella)
    return huellas


def _recorte_valido(crudo: Any) -> list[float]:
    """Un recorte del JSON, solo si son cuatro números entre 0 y 1 en orden."""
    try:
        valores = [float(v) for v in crudo or []]
    except (TypeError, ValueError):
        return []
    if len(valores) != 4:
        return []
    x0, y0, x1, y1 = (max(0.0, min(1.0, v)) for v in valores)
    return [x0, y0, x1, y1] if x1 > x0 and y1 > y0 else []
