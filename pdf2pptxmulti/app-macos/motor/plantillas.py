"""
Módulo `plantillas` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from dataclasses import field
from datetime import date
from pathlib import Path
from typing import Any

from .terceros import (  # noqa: F401
    Presentation,
)

from . import configuracion as _configuracion
from .configuracion import (
    PLANTILLA_BASE,
    carpeta_de_plantillas,
    log,
)
from .datos import (
    ErrorDeUso,
    Plantilla,
)
from .utiles import (
    fundir,
    luminancia,
    normalizar_texto,
    ruta_libre,
)

# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 3 quinquies. PLANTILLAS                                                  ║
# ╚═══════════════════════════════════════════════════════════════════════════╝


def carpetas_plantillas() -> list[Path]:
    """Carpetas donde se buscan plantillas, en orden de preferencia."""
    propia = carpeta_de_plantillas()
    carpetas = ([propia] if propia else []) + [_configuracion.DIR_PLANTILLAS_LOCAL]
    vistas, unicas = set(), []
    for carpeta in carpetas:
        if carpeta.is_dir() and carpeta not in vistas:
            vistas.add(carpeta)
            unicas.append(carpeta)
    return unicas


def plantillas_disponibles() -> dict[str, Path]:
    """Nombre → ruta de las plantillas encontradas (la primera carpeta manda)."""
    encontradas: dict[str, Path] = {}
    for carpeta in carpetas_plantillas():
        for ruta in sorted(carpeta.glob("*.json")):
            encontradas.setdefault(ruta.stem, ruta)
    return encontradas


def cargar_plantilla(nombre: str) -> Plantilla:
    """
    Carga una plantilla por nombre o por ruta.

    Se busca, en este orden: la ruta tal cual, `<carpeta>/<nombre>` y
    `<carpeta>/<nombre>.json` en cada carpeta de plantillas.
    """
    if not nombre:
        return Plantilla()

    candidatas: list[Path] = [Path(nombre).expanduser()]
    for carpeta in carpetas_plantillas():
        candidatas += [carpeta / nombre, carpeta / f"{nombre}.json"]

    ruta = next((c for c in candidatas if c.is_file()), None)
    if ruta is None:
        disponibles = ", ".join(plantillas_disponibles()) or "ninguna"
        raise ErrorDeUso(
            f"No encuentro la plantilla «{nombre}».\n"
            f"Disponibles: {disponibles}.\n"
            f"Se buscan en {_configuracion.DIR_PLANTILLAS} y en {_configuracion.DIR_PLANTILLAS_LOCAL}."
        )

    if ruta.suffix.lower() == ".pptx":
        raise ErrorDeUso(
            f"«{ruta.name}» es una presentación, no una plantilla. Conviértela con:\n"
            f"    python pdf_a_pptx.py --crear-plantilla {ruta}"
        )
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ErrorDeUso(f"La plantilla «{ruta.name}» no es un JSON válido: {exc}") from exc
    if not isinstance(datos, dict):
        raise ErrorDeUso(f"La plantilla «{ruta.name}» debería ser un objeto JSON.")

    plantilla = Plantilla(datos=fundir(PLANTILLA_BASE, datos), ruta=ruta)
    plantilla.datos.setdefault("nombre", ruta.stem)

    for clave, valor in plantilla.datos.get("colores", {}).items():
        if not re.fullmatch(r"#?[0-9A-Fa-f]{6}", str(valor)):
            raise ErrorDeUso(
                f"El color «{clave}» de la plantilla «{ruta.name}» no es un hexadecimal "
                f"de 6 dígitos: {valor!r}"
            )
    log.debug("Plantilla «%s» cargada de %s", plantilla.nombre, ruta)
    return plantilla


def listar_plantillas() -> int:
    """Muestra las plantillas disponibles y de dónde salen."""
    disponibles = plantillas_disponibles()
    print("\nCarpetas de plantillas:")
    for carpeta in carpetas_plantillas():
        print(f"  {carpeta}")
    if not carpetas_plantillas():
        print("  (ninguna; se usan las plantillas que trae el programa)")

    print("\nPlantillas (--plantilla <nombre>):\n")
    print(f"  {'(sin plantilla)':20} {PLANTILLA_BASE['descripcion']}")
    for nombre, ruta in disponibles.items():
        try:
            descripcion = json.loads(ruta.read_text(encoding="utf-8")).get("descripcion", "")
        except Exception:  # noqa: BLE001 - el JSON roto se avisa al usarla
            log.debug("Se ignora un fallo (el JSON roto se avisa al usarla)", exc_info=True)
            descripcion = "(no se ha podido leer)"
        print(f"  {nombre:20} {descripcion}")
    print(
        "\nPara crear una a partir de una presentación tuya:\n"
        "  python pdf_a_pptx.py --crear-plantilla presentacion.pptx\n"
    )
    return 0


def saturacion(hexadecimal: str) -> float:
    """Diferencia entre el canal mayor y el menor: 0 en los grises."""
    h = hexadecimal.lstrip("#")
    canales = [int(h[i : i + 2], 16) for i in (0, 2, 4)]
    return (max(canales) - min(canales)) / 255


@dataclass(slots=True)
class RasgosPptx:
    """Lo que se puede medir de una presentación para deducir su plantilla."""

    texto: Counter = field(default_factory=Counter)  # color de texto → veces
    relleno: Counter = field(default_factory=Counter)  # color de relleno → veces
    fondos: Counter = field(default_factory=Counter)  # fondo de diapositiva → veces
    tamanos: Counter = field(default_factory=Counter)  # cuerpo en puntos → veces
    fuentes: Counter = field(default_factory=Counter)
    repetidos: Counter = field(default_factory=Counter)  # textos que salen en casi todas
    color_mayor: str = ""  # color del texto más grande (suele ser el del título)
    tamano_mayor: int = 0


def _rasgos_de_presentacion(presentacion: Any) -> RasgosPptx:  # Any: `Presentation` de python-pptx es una función, no un tipo
    """Recorre el .pptx y recoge colores, tamaños, tipografías y textos fijos."""
    r = RasgosPptx()
    for slide in presentacion.slides:
        try:
            if slide.background.fill.type == 1:
                r.fondos[str(slide.background.fill.fore_color.rgb)] += 1
        except Exception:  # noqa: BLE001 - el fondo puede heredarse del patrón
            log.debug("Se ignora un fallo (el fondo puede heredarse del patrón)", exc_info=True)
        for forma in slide.shapes:
            try:
                if forma.fill.type == 1:
                    r.relleno[str(forma.fill.fore_color.rgb)] += 1
            except Exception:  # noqa: BLE001 - degradados, imágenes, herencia
                log.debug("Se ignora un fallo (degradados, imágenes, herencia)", exc_info=True)
            if not forma.has_text_frame:
                continue
            entero = normalizar_texto(forma.text_frame.text)
            if 10 < len(entero) < 120:
                r.repetidos[entero] += 1
            for parrafo in forma.text_frame.paragraphs:
                if not parrafo.text.strip():
                    continue
                fuente = parrafo.runs[0].font if parrafo.runs else parrafo.font
                if fuente.name:
                    r.fuentes[fuente.name] += 1
                puntos = round(fuente.size.pt) if fuente.size else 0
                if puntos:
                    r.tamanos[puntos] += 1
                try:
                    color = str(fuente.color.rgb)
                except Exception:  # noqa: BLE001 - colores de tema, sin RGB directo
                    log.debug("Se ignora un fallo (colores de tema, sin RGB directo)", exc_info=True)
                    continue
                r.texto[color] += 1
                if puntos > r.tamano_mayor:
                    r.tamano_mayor, r.color_mayor = puntos, color
    return r


def _abrir_presentacion(origen: Path) -> Any:
    """Abre la presentación de la que se deduce la plantilla, o explica por qué no se puede."""
    if not origen.is_file():
        raise ErrorDeUso(f"No encuentro la presentación: {origen}")
    if origen.suffix.lower() not in {".pptx", ".potx"}:
        raise ErrorDeUso(f"«{origen.name}» no es un .pptx.")
    try:
        presentacion = Presentation(str(origen))
    except Exception as exc:  # noqa: BLE001 - fichero corrupto o no soportado
        raise ErrorDeUso(f"No puedo abrir «{origen.name}»: {exc}") from exc
    if not presentacion.slides:
        raise ErrorDeUso(f"«{origen.name}» no tiene diapositivas que analizar.")
    return presentacion


def _elegir(candidatos: Sequence[str], condicion: Callable[[str], bool], defecto: str) -> str:
    """El primer candidato que cumple la condición, o el valor por defecto."""
    return next((c for c in candidatos if condicion(c)), defecto)


def _colores_deducidos(r: RasgosPptx) -> tuple[dict[str, str], list[str]]:
    """Reparte los colores más usados entre los papeles de la plantilla; y los fondos oscuros."""
    textos = [c for c, _ in r.texto.most_common()]
    rellenos = [c for c, _ in r.relleno.most_common()]
    fondos_oscuros = [c for c, _ in r.fondos.most_common() if luminancia(c) < 0.3]

    # El principal es el azul (o el color que sea) de los fondos oscuros; si no
    # hay ninguno, el del texto más grande, que casi siempre es el del título.
    principal = fondos_oscuros[0] if fondos_oscuros else (r.color_mayor or textos[0])

    # El acento aparece a la vez como texto y como relleno: etiquetas, iconos,
    # encabezados. Eso lo distingue del color del cuerpo de texto.
    acento = _elegir(
        textos, lambda c: c in r.relleno and c != principal and 0.08 < luminancia(c) < 0.6,
        _elegir(rellenos, lambda c: 0.08 < luminancia(c) < 0.6 and c != principal, principal),
    )
    texto = _elegir(textos, lambda c: luminancia(c) < 0.35 and c not in {principal, acento}, principal)
    suave = _elegir(textos, lambda c: 0.25 < luminancia(c) < 0.72 and saturacion(c) < 0.35 and c != acento, "595959")
    claros = [c for c in rellenos if luminancia(c) > 0.86 and c != "FFFFFF"]
    tarjeta = claros[0] if claros else "F4F6FA"
    banda = _elegir(claros, lambda c: c != tarjeta, tarjeta)
    oscura = _elegir(rellenos, lambda c: luminancia(c) < 0.25 and c != principal, principal)
    sobre_oscuro = _elegir(textos, lambda c: 0.55 < luminancia(c) < 0.95, "8DB8E8")
    texto_sobre_oscuro = _elegir(textos, lambda c: 0.7 < luminancia(c) < 0.99 and c != sobre_oscuro, sobre_oscuro)
    acento_claro = _elegir(rellenos, lambda c: 0.4 < luminancia(c) < 0.8 and saturacion(c) > 0.2, sobre_oscuro)
    colores = {
        "principal": principal,
        "acento": acento,
        "acento_claro": acento_claro,
        "sobre_oscuro": sobre_oscuro,
        "texto_sobre_oscuro": texto_sobre_oscuro,
        "tarjeta_oscura": oscura,
        "tarjeta": tarjeta,
        "banda": banda,
        "texto": texto,
        "texto_suave": suave,
        "fondo": "FFFFFF",
    }
    return colores, fondos_oscuros


def _tamanos_deducidos(r: RasgosPptx) -> dict[str, int]:
    """
    Tamaños de letra: el mayor es el de la portada; el del título es el mayor que se
    repite; el pie, el más pequeño; el cuerpo, el mayor de los intermedios.
    """
    umbral = max(3, round(0.04 * sum(r.tamanos.values())))
    habituales = sorted(t for t, n in r.tamanos.items() if n >= umbral)
    titulo_portada = r.tamano_mayor or 40
    titulo = max((t for t in habituales if t <= titulo_portada - 4), default=max(24, titulo_portada - 8))
    pie = min(habituales, default=9)
    kicker = next((t for t in habituales if t > pie), pie + 1)
    cuerpo = max((t for t in habituales if 14 <= t <= 22), default=18)
    return {
        "titulo_portada": titulo_portada,
        "subtitulo_portada": max(16, round(titulo_portada * 0.5)),
        "kicker": kicker,
        "titulo": titulo,
        "subtitulo": max(12, kicker + 3),
        "cuerpo": cuerpo,
        "cuerpo_minimo": max(11, cuerpo - 6),
        "cita": max(20, titulo - 4),
        "banda": max(13, cuerpo - 3),
        "pie": pie,
    }


def _pie_deducido(r: RasgosPptx, diapositivas: int) -> tuple[str, str]:
    """(pie, asignatura): un texto corto que se repite en casi todas las diapositivas es el pie."""
    pie = next((t for t, n in r.repetidos.most_common(3) if n >= max(3, diapositivas * 0.5)), "")
    asignatura = ""
    if "·" in pie:
        # «Título de la presentación · Asignatura» → se generaliza con marcadores
        # para que el pie siga valiendo en otras presentaciones.
        asignatura = pie.split("·")[-1].strip()
        pie = "{titulo} · {asignatura}"
    return pie, asignatura


def _portada_oscura(presentacion: Any, fondos_oscuros: Sequence[str]) -> bool:
    """¿La primera diapositiva tiene fondo oscuro?"""
    try:
        return luminancia(str(presentacion.slides[0].background.fill.fore_color.rgb)) < 0.35
    except Exception:  # noqa: BLE001 - fondo heredado del patrón
        log.debug("Se ignora un fallo (fondo heredado del patrón)", exc_info=True)
        return bool(fondos_oscuros)


def _datos_de_plantilla(
    origen: Path, nombre: str | None, presentacion: Any, r: RasgosPptx
) -> tuple[dict[str, Any], str, str]:
    """El JSON de la plantilla deducida, su nombre y el pie que se detectó (vacío si ninguno)."""
    colores, fondos_oscuros = _colores_deducidos(r)
    tamanos = _tamanos_deducidos(r)
    pie, asignatura = _pie_deducido(r, len(presentacion.slides))
    portada_oscura = _portada_oscura(presentacion, fondos_oscuros)
    tipografia = r.fuentes.most_common(1)[0][0] if r.fuentes else "Arial"
    nombre_final = nombre or re.sub(r"[^a-z0-9]+", "-", origen.stem.lower()).strip("-") or "plantilla"
    datos = {
        "nombre": nombre_final,
        "descripcion": f"Deducida de {origen.name} el {date.today():%d/%m/%Y}",
        "diapositiva": {
            "ancho_pulgadas": round((presentacion.slide_width or 0) / 914400, 3),
            "alto_pulgadas": round((presentacion.slide_height or 0) / 914400, 3),
            "margen": 0.6,
        },
        "colores": colores,
        "tipografia": {"titulos": tipografia, "cuerpo": tipografia},
        "tamanos": tamanos,
        "estilo": {
            "portada_oscura": portada_oscura,
            "cierre_oscuro": portada_oscura,
            "kicker": True,
            "filete": False,
            "banda_remate": bool(colores["banda"] and colores["banda"] != colores["tarjeta"]),
            "tarjetas_columnas": True,
            "encabezado_columna": "solido",
            "numero_diapositiva": True,
            "vinetas": ["▪", "–", "·"],
        },
        "pie": pie or "{titulo} · {asignatura}",
        "asignatura": asignatura,
        "base_pptx": None,
    }
    return datos, nombre_final, pie


def crear_plantilla_desde_pptx(origen: Path, nombre: str | None, destino: Path | None) -> int:
    """
    Deduce una plantilla JSON a partir de una presentación existente.

    Mira los colores, tipografías y tamaños más repetidos y los reparte entre
    los papeles que usa el script. Es un punto de partida: conviene abrir el
    JSON y ajustarlo.
    """
    presentacion = _abrir_presentacion(origen)
    r = _rasgos_de_presentacion(presentacion)
    if not r.texto:
        raise ErrorDeUso(
            f"«{origen.name}» no usa colores de texto explícitos (van por tema), "
            "así que no puedo deducir la plantilla. Créala a mano copiando una de ejemplo."
        )
    datos, nombre_final, pie_detectado = _datos_de_plantilla(origen, nombre, presentacion, r)
    colores = datos["colores"]
    tipografia = datos["tipografia"]["titulos"]
    principal, acento, texto, suave = colores["principal"], colores["acento"], colores["texto"], colores["texto_suave"]
    tarjeta, banda = colores["tarjeta"], colores["banda"]
    portada_oscura = datos["estilo"]["portada_oscura"]

    propia = _configuracion.DIR_PLANTILLAS.expanduser() if _configuracion.DIR_PLANTILLAS else None
    carpeta = destino or (propia if propia is not None and propia.is_dir() else _configuracion.DIR_PLANTILLAS_LOCAL)
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ErrorDeUso(f"No puedo crear la carpeta de plantillas «{carpeta}»: {exc}") from exc
    ruta = ruta_libre(carpeta / f"{nombre_final}.json")
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n✓ Plantilla «{ruta.stem}» creada en {ruta}\n")
    print(f"  Tipografía   {tipografia}")
    print(f"  Principal    #{principal}      Acento   #{acento}")
    print(f"  Texto        #{texto}      Suave    #{suave}")
    print(f"  Tarjeta      #{tarjeta}      Banda    #{banda}")
    print(f"  Portada      {'oscura' if portada_oscura else 'clara'}")
    if pie_detectado:
        print(f"  Pie          «{pie_detectado}»")
    print(
        "\n  Es una deducción: abre el JSON y ajusta lo que no encaje.\n"
        f"  Úsala con:  python pdf_a_pptx.py apunte.pdf --plantilla {ruta.stem}\n"
    )
    return 0
