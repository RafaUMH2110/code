"""
Módulo `unir_traducir` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import json
import re
from dataclasses import replace
from pathlib import Path
from typing import Any
from collections.abc import Callable
from typing import Final
from collections.abc import Sequence

from .terceros import (  # noqa: F401
    PdfWriter,
)

from . import carpeta as _carpeta
from . import cliente as _cliente
from . import redaccion as _redaccion
from . import utiles as _utiles
from .catalogo import (
    proveedor_de,
)
from .claves import (
    elegir_clave,
)
from .proveedores import (
    proveedor_obligatorio,
)
from .carpeta import (
    ResultadoDeFichero,
)
from .configuracion import (
    log,
)
from .datos import (
    Config,
    Contador,
    ErrorDeUso,
    Guion,
    comprobar_cancelacion,
)
from .guion import (
    prompt_rehacer,
)
from .pdf_origen import (
    abrir_pdf,
)
from .previsiones import (
    convertir_diapositivas,
)
from .redaccion import (
    ESQUEMA_DIAPOSITIVA,
)
from .utiles import (
    ruta_libre,
)

# ── Unir, traducir y comparar ───────────────────────────────────────────────


def unir_pdfs(rutas: Sequence[Path], destino: Path) -> Path:
    """
    Junta varios PDF en uno, en el orden dado y con un marcador por fichero, que
    la conversión puede usar como bloques. No pisa nada: devuelve la ruta escrita.
    """
    if len(rutas) < 2:
        raise ErrorDeUso("Para unir hacen falta al menos dos PDF.")
    escritor = PdfWriter()
    for ruta in rutas:
        lector = abrir_pdf(ruta)  # avisa con claridad si falta o está protegido
        escritor.append(lector, outline_item=ruta.stem)
    destino = ruta_libre(destino)
    with destino.open("wb") as fichero:
        escritor.write(fichero)
    return destino


SUFIJOS_DE_TEXTO: Final[tuple[str, ...]] = (".md", ".markdown", ".txt")


def texto_a_pdf(ruta: Path, destino: Path | None = None) -> Path:
    """
    Convierte un .md o .txt en un PDF sencillo para poder usarlo como entrada.

    Respeta los títulos (#), las listas y los bloques de código; no pretende
    reproducir el formato. Con letra estándar de PDF: lo que no sea latino sale
    como «?», y las tablas de Markdown quedan como texto.
    """
    fitz = _utiles._pymupdf()
    if fitz is None:
        raise ErrorDeUso("Leer Markdown o texto necesita PyMuPDF (pip install pymupdf).")
    try:
        lineas = ruta.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        raise ErrorDeUso(f"No puedo leer «{ruta.name}» como texto UTF-8: {exc}") from exc
    if not any(linea.strip() for linea in lineas):
        raise ErrorDeUso(f"«{ruta.name}» está vacío.")

    ancho, alto, margen = 595.0, 842.0, 56.0
    utiles = ancho - 2 * margen
    documento = fitz.open()
    pagina = None
    y = alto

    def poner(texto: str, letra: str, tamano: float, sangria: float = 0.0, antes: float = 0.0) -> None:
        nonlocal pagina, y
        y += antes
        for trozo in _ajustar_linea(fitz, texto, letra, tamano, utiles - sangria):
            if pagina is None or y + tamano * 1.3 > alto - margen:
                pagina = documento.new_page(width=ancho, height=alto)
                y = margen
            y += tamano * 1.3
            pagina.insert_text((margen + sangria, y), trozo, fontname=letra, fontsize=tamano)

    en_codigo = False
    for linea in lineas:
        if linea.strip().startswith("```"):
            en_codigo = not en_codigo
            continue
        if en_codigo:
            poner(linea.replace("\t", "    "), "cour", 9.0, 12.0)
            continue
        limpia = linea.strip()
        if not limpia:
            y += 5
            continue
        titulo = re.match(r"(#{1,3})\s+(.*)", limpia)
        if titulo:
            nivel = len(titulo[1])
            poner(titulo[2], "hebo", (20.0, 16.0, 13.0)[nivel - 1], antes=8.0)
        elif re.match(r"[-*+]\s+", limpia):
            sangria = 12.0 + (len(linea) - len(linea.lstrip())) * 3.0
            poner("• " + re.sub(r"^[-*+]\s+", "", limpia), "helv", 11.0, sangria)
        else:
            poner(limpia, "helv", 11.0)
    destino = ruta_libre(destino or ruta.with_suffix(".pdf"))
    documento.save(str(destino))
    documento.close()
    return destino


def _ajustar_linea(fitz: Any, texto: str, letra: str, tamano: float, ancho: float) -> list[str]:
    """Parte un texto en renglones que quepan en `ancho`."""
    texto = texto.replace("**", "").replace("__", "").replace("`", "")
    renglones: list[str] = []
    actual = ""
    for palabra in texto.split(" "):
        prueba = f"{actual} {palabra}" if actual else palabra
        if actual and fitz.get_text_length(prueba, fontname=letra, fontsize=tamano) > ancho:
            renglones.append(actual)
            actual = palabra
        else:
            actual = prueba
    return [*renglones, actual]


def modificar_guion(
    cliente: Any, cfg: Config, guion: Guion, orden: str
) -> int:
    """
    Aplica una orden en lenguaje natural a todo el guion («pon los títulos como
    pregunta», «acorta los puntos»). Una consulta corta por diapositiva con texto;
    las de código y tabla no se tocan. Devuelve cuántas ha cambiado.
    """
    orden = orden.strip()
    if not orden:
        raise ErrorDeUso("Escribe qué quieres cambiar.")
    candidatas = [
        (i, d) for i, d in enumerate(guion.diapositivas)
        if d.tipo in ("contenido", "seccion") and not d.codigo and not d.tabla
    ]
    cambiadas = 0
    for n, (i, vieja) in enumerate(candidatas, 1):
        comprobar_cancelacion(cfg)
        vecinas = [d.titulo for d in guion.diapositivas[max(0, i - 2) : i + 3] if d is not vieja]
        instrucciones = prompt_rehacer(cfg, vieja, orden, vecinas) + (
            "\n\nEste cambio se aplica a TODA la presentación: haz solo lo pedido y deja "
            "igual lo que no tenga que cambiar. No tienes el documento original: no añadas datos."
        )
        datos = _cliente.llamar_modelo(
            cliente,
            cfg,
            sistema=_redaccion.prompt_sistema(cfg),
            contenido=[{"type": "text", "text": instrucciones}],
            esquema=ESQUEMA_DIAPOSITIVA,
            etiqueta=f"modificar {n}/{len(candidatas)}",
        )
        nuevas = convertir_diapositivas([datos.get("diapositiva")])
        if not nuevas:
            continue
        nueva = nuevas[0]
        nueva.pagina = vieja.pagina
        nueva.seccion = vieja.seccion
        nueva.sin_figura, nueva.figura = vieja.sin_figura, vieja.figura
        nueva.figuras_extra = list(vieja.figuras_extra)
        nueva.figura_propia, nueva.recorte = vieja.figura_propia, vieja.recorte
        if nueva.tipo != vieja.tipo:  # la orden no cambia la estructura
            nueva.tipo = vieja.tipo
        guion.diapositivas[i] = nueva
        cambiadas += 1
    return cambiadas


TEXTOS_POR_LLAMADA: Final[int] = 120


ESQUEMA_TRADUCCION: Final[dict[str, Any]] = {
    "type": "object",
    "properties": {"traducciones": {"type": "array", "items": {"type": "string"}}},
    "required": ["traducciones"],
    "additionalProperties": False,
}


def _huecos_de_texto(guion: Guion) -> list[tuple[str, Callable[[str], None]]]:
    """Cada texto traducible del guion y cómo volver a ponerlo. El código no se toca."""
    huecos: list[tuple[str, Callable[[str], None]]] = []

    def atributo(objeto: Any, nombre: str) -> None:
        if texto := getattr(objeto, nombre):
            huecos.append((texto, lambda nuevo: setattr(objeto, nombre, nuevo)))

    def en_posicion(textos: list[str], i: int) -> Callable[[str], None]:
        def poner(nuevo: str) -> None:
            textos[i] = nuevo

        return poner

    def lista(textos: list[str]) -> None:
        huecos.extend((texto, en_posicion(textos, i)) for i, texto in enumerate(textos) if texto)

    for nombre in ("titulo", "subtitulo", "cierre_titulo"):
        atributo(guion, nombre)
    lista(guion.indice)
    lista(guion.cierre_puntos)
    for d in guion.diapositivas:
        for nombre in ("titulo", "subtitulo", "remate", "notas", "seccion"):
            atributo(d, nombre)
        for punto in d.puntos:
            atributo(punto, "texto")
        for fila in d.tabla:
            lista(fila)
    for pregunta in guion.preguntas:
        atributo(pregunta, "enunciado")
        atributo(pregunta, "porque")
        lista(pregunta.opciones)
    return huecos


def traducir_guion(cliente: Any, cfg: Config, guion: Guion, idioma: str) -> Guion:
    """
    Traduce el guion en el sitio. Cada texto distinto se pide una sola vez, así
    un título que se repite en el índice y en una sección queda igual.
    """
    huecos = _huecos_de_texto(guion)
    unicos = list(dict.fromkeys(texto for texto, _ in huecos))
    sistema = (
        f"Traduces al {idioma} los textos de una presentación docente. Devuelve en «traducciones» "
        "exactamente un elemento por cada texto recibido y en el mismo orden. No traduzcas código, "
        "nombres de órdenes, siglas técnicas ni fórmulas, y no añadas ni quites información."
    )
    hechas: dict[str, str] = {}
    tandas = range(0, len(unicos), TEXTOS_POR_LLAMADA)
    for n, desde in enumerate(tandas, 1):
        tanda = unicos[desde : desde + TEXTOS_POR_LLAMADA]
        etiqueta = f"traducción {n}/{len(tandas)}"
        log.info("→ %s", etiqueta)
        datos = _cliente.llamar_modelo(
            cliente,
            cfg,
            sistema=sistema,
            contenido=[{"type": "text", "text": json.dumps(tanda, ensure_ascii=False)}],
            esquema=ESQUEMA_TRADUCCION,
            etiqueta=etiqueta,
        )
        nuevos = datos.get("traducciones") or []
        if len(nuevos) != len(tanda):
            raise ErrorDeUso(
                f"La {etiqueta} ha devuelto {len(nuevos)} textos en vez de {len(tanda)}: no la aplico."
            )
        hechas.update(zip(tanda, map(str, nuevos), strict=True))
    for texto, poner in huecos:
        poner(hechas[texto])
    cfg.idioma = idioma
    return guion


def comparar_conversion(cfg: Config, modelos: Sequence[str]) -> list[tuple[str, ResultadoDeFichero]]:
    """Convierte el mismo PDF con cada modelo, a ficheros distintos, y resume coste y tamaño."""
    assert cfg.pdf is not None
    if len(set(modelos)) < 2:
        raise ErrorDeUso("Para comparar hacen falta dos modelos distintos.")
    # Antes de pagar la primera: ¿hay clave para todos los proveedores que entran?
    propio = proveedor_de(cfg.modelo)
    for modelo in dict.fromkeys(modelos):
        proveedor = proveedor_obligatorio(modelo)
        elegir_clave(cfg.clave if proveedor == propio else "", proveedor)
    base = cfg.salida or cfg.pdf.with_suffix(".pptx")
    hechos: list[tuple[str, ResultadoDeFichero]] = []
    for modelo in dict.fromkeys(modelos):
        comprobar_cancelacion(cfg)
        log.info("\n── %s ──", modelo)
        suyo = replace(
            cfg,
            modelo=modelo,
            # La clave elegida es del proveedor del modelo principal.
            clave=cfg.clave if proveedor_de(modelo) == propio else "",
            salida=base.with_name(f"{base.stem}-{modelo}.pptx"),
            guion_salida=None,
            contador=Contador(),
        )
        hechos.append((modelo, _carpeta.convertir_uno(suyo)))
    log.info("\nComparación:")
    for modelo, r in hechos:
        coste = "sin tarifa" if r.coste is None else f"{r.coste:.2f} $".replace(".", ",")
        log.info(
            "  %s · %d diapositivas · %s · %.0f s · %s",
            modelo,
            r.diapositivas,
            coste,
            r.segundos,
            r.salida.name if r.salida else r.error,
        )
    return hechos


# Por PDF: (figuras descartadas, figuras elegidas por página), ambas por huella.
FigurasPorPdf = dict[Path, tuple[set[int], dict[int, int]]]


def _con_figuras_de(cfg: Config, ruta: Path, figuras_por_pdf: FigurasPorPdf | None, **cambios: Any) -> Config:
    """La Config de un PDF de la cola: sus cambios y, si las tiene, sus decisiones de figuras."""
    if figuras_por_pdf and ruta in figuras_por_pdf:
        excluidas, elegidas = figuras_por_pdf[ruta]
        cambios["figuras_excluidas"] = set(excluidas)
        cambios["figuras_elegidas"] = dict(elegidas)
    return replace(cfg, pdf=ruta, **cambios)
