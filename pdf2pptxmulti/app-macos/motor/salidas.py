"""
Módulo `salidas` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Final
from collections.abc import Sequence

from .configuracion import (
    AUTORIA,
    log,
)
from .datos import (
    Config,
    Diapositiva,
    ErrorDeUso,
    Guion,
    Pregunta,
)
from .extractos import (
    tabla_a_markdown,
)
from .repaso_preguntas import (
    preguntas_a_gift,
    preguntas_a_markdown,
)
from .utiles import (
    ruta_libre,
)

# ── Un guion, varias salidas ─────────────────────────────────────────────────
#
# La conversión ya ha pagado lo caro —entender el PDF y redactar—; sacar de ahí
# dos documentos más no cuesta ni una llamada. Son dos, con públicos distintos:
#
#   · El guion de clase: para quien expone. Lleva las notas del ponente en
#     primer plano y la página del PDF de la que sale cada diapositiva, para
#     poder volver al original mientras se prepara.
#   · El resumen: para quien asistió. Lo que se dijo, sin las notas, en
#     Markdown corriente para subirlo tal cual a una web.

EXTRAS: Final[dict[str, str]] = {
    "guion-clase": "guion de clase, con las notas del ponente",
    "resumen": "resumen en Markdown de lo expuesto",
}


def guion_de_clase(guion: Guion) -> str:
    """
    El guion para quien expone: cada diapositiva con sus notas y su página.

    Pensado para imprimirlo o tenerlo al lado: lo primero de cada apartado es
    lo que hay que decir, no lo que se proyecta, que ya se está viendo.
    """
    lineas = [f"# {guion.titulo}"]
    if guion.subtitulo:
        lineas.append(f"*{guion.subtitulo}*")
    if guion.origen:
        lineas.append(f"\nGuion de clase · a partir de *{guion.origen}*")
    lineas.append("")

    numero = 0
    for d in guion.diapositivas:
        if d.tipo == "seccion":
            lineas += ["", f"## {d.titulo}", ""]
            continue
        numero += 1
        pagina = f" · pág. {d.pagina}" if d.pagina else ""
        lineas.append(f"### {numero}. {d.titulo}{pagina}")
        if d.subtitulo:
            lineas.append(f"*{d.subtitulo}*")
        lineas.append("")
        if d.notas:
            lineas += [f"> {linea}" for linea in d.notas.splitlines()]
            lineas.append("")
        else:
            lineas += ["> *(sin notas)*", ""]
        if d.puntos:
            lineas.append("En pantalla:")
            for punto in d.puntos:
                lineas.append(f"{'  ' * punto.nivel}- {punto.texto}")
            lineas.append("")
        lineas += _bloques_markdown(d)
        if d.remate:
            lineas += [f"**{d.remate}**", ""]

    if guion.cierre_puntos:
        lineas += ["", f"## {guion.cierre_titulo or 'Para recordar'}", ""]
        lineas += [f"- {p}" for p in guion.cierre_puntos]
        lineas.append("")
    return "\n".join(lineas).rstrip() + "\n"


def _bloques_markdown(d: Diapositiva) -> list[str]:
    """El código y la tabla de una diapositiva, en Markdown."""
    lineas: list[str] = []
    if d.codigo:
        lineas += [f"```{'' if d.lenguaje == 'otro' else d.lenguaje}", d.codigo, "```", ""]
    if d.tabla:
        lineas += [tabla_a_markdown(d.tabla), ""]
    return lineas


def guion_a_markdown(guion: Guion) -> str:
    """
    El resumen de lo expuesto, para quien asistió: sin notas ni páginas.

    Markdown corriente, para subirlo tal cual a isa.umh.es o a GitHub Pages.
    """
    lineas = [f"# {guion.titulo}"]
    if guion.subtitulo:
        lineas.append(f"*{guion.subtitulo}*")
    lineas.append("")

    if guion.indice:
        lineas.append("## Contenido")
        lineas += [f"{i}. {x}" for i, x in enumerate(guion.indice, 1)]
        lineas.append("")

    for d in guion.diapositivas:
        if d.tipo == "seccion":
            lineas += ["", f"## {d.titulo}", ""]
            continue
        lineas.append(f"### {d.titulo}")
        if d.subtitulo:
            lineas.append(f"*{d.subtitulo}*")
        lineas.append("")
        for punto in d.puntos:
            lineas.append(f"{'  ' * punto.nivel}- {punto.texto}")
        if d.puntos:
            lineas.append("")
        lineas += _bloques_markdown(d)
        if d.remate:
            lineas += [f"**{d.remate}**", ""]

    if guion.cierre_puntos:
        lineas += ["", f"## {guion.cierre_titulo or 'Para recordar'}", ""]
        lineas += [f"- {p}" for p in guion.cierre_puntos]
        lineas.append("")

    # Mismo pie que llevan las diapositivas: el resumen se publica, y conviene
    # que diga quién lo firma y que lo ha redactado un modelo revisado.
    firma = " · ".join(
        x for x in (AUTORIA.get("nombre"), AUTORIA.get("departamento"), AUTORIA.get("email")) if x
    )
    leyenda = AUTORIA.get("leyenda") or ""
    if firma or leyenda:
        lineas += ["", "---", ""]
        if firma:
            lineas.append(f"*{firma}*")
        if leyenda:
            lineas.append(f"\n*{leyenda}*")
        lineas.append("")
    return "\n".join(lineas).rstrip() + "\n"


def guardar_extras(cfg: Config, guion: Guion, salida: Path) -> list[Path]:
    """Escribe junto al .pptx los documentos extra que se hayan pedido."""
    escritos: list[Path] = []
    for extra in cfg.extras:
        if extra == "guion-clase":
            destino = ruta_libre(salida.with_name(salida.stem + "-guion-de-clase.md"))
            destino.write_text(guion_de_clase(guion), encoding="utf-8")
        elif extra == "resumen":
            destino = ruta_libre(salida.with_name(salida.stem + "-resumen.md"))
            destino.write_text(guion_a_markdown(guion), encoding="utf-8")
        elif extra == "pdf":
            try:
                destino = exportar_a_pdf(salida)
            except ErrorDeUso as exc:  # el .pptx ya está hecho: se avisa y se sigue
                log.warning("⚠ %s", exc)
                continue
        else:
            continue
        escritos.append(destino)
    return escritos


def buscar_libreoffice() -> str | None:
    """Ruta de LibreOffice (en el PATH o en /Applications), o None."""
    mac = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")
    return shutil.which("soffice") or shutil.which("libreoffice") or (str(mac) if mac.is_file() else None)


def exportar_a_pdf(pptx: Path) -> Path:
    """Convierte el .pptx en un PDF a su lado, con LibreOffice. No pisa ninguno."""
    soffice = buscar_libreoffice()
    if soffice is None:
        raise ErrorDeUso("Para exportar a PDF hace falta LibreOffice y no lo encuentro.")
    pptx = pptx.resolve()
    with tempfile.TemporaryDirectory(prefix="pdf2pptxmulti-pdf-") as temporal:
        carpeta = Path(temporal)
        # Perfil propio: con LibreOffice ya abierto, el del usuario está ocupado.
        orden = [
            soffice, f"-env:UserInstallation={(carpeta / 'perfil').as_uri()}", "--headless",
            "--norestore", "--convert-to", "pdf", "--outdir", str(carpeta), str(pptx),
        ]
        try:
            subprocess.run(orden, check=True, capture_output=True, timeout=180)
        except (OSError, subprocess.SubprocessError) as exc:
            raise ErrorDeUso(f"LibreOffice no ha podido exportar a PDF: {exc}") from exc
        hecho = carpeta / f"{pptx.stem}.pdf"
        if not hecho.is_file():
            raise ErrorDeUso("LibreOffice no ha generado el PDF.")
        destino = ruta_libre(pptx.with_suffix(".pdf"))
        shutil.move(hecho, destino)
    return destino


def guardar_preguntas(guion: Guion, preguntas: Sequence[Pregunta], salida: Path) -> Path:
    """Escribe junto al .pptx el documento de preguntas y su versión para Moodle."""
    destino = ruta_libre(salida.with_name(salida.stem + "-preguntas.md"))
    destino.write_text(preguntas_a_markdown(guion, preguntas), encoding="utf-8")
    moodle = ruta_libre(destino.with_suffix(".gift"))
    moodle.write_text(preguntas_a_gift(guion, preguntas), encoding="utf-8")
    log.info("  Para Moodle: %s", moodle.name)
    return destino
