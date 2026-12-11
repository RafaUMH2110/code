"""
Módulo `pdf_origen` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from .terceros import (  # noqa: F401
    PdfReader,
    PdfWriter,
)

from .configuracion import (
    LIMITE_MB_PETICION,
    LIMITE_PAGINAS_MODO_DOCUMENTO,
    UMBRAL_CARACTERES_POR_PAGINA,
    log,
)
from .datos import (
    ErrorDeUso,
)
from . import utiles as _utiles
from .utiles import (
    normalizar_texto,
)

# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 4. LECTURA DEL PDF                                                       ║
# ╚═══════════════════════════════════════════════════════════════════════════╝


@dataclass(slots=True)
class InfoPdf:
    """Lo que necesitamos saber del PDF antes de decidir cómo procesarlo."""

    ruta: Path
    paginas: int
    megabytes: float
    caracteres: int
    titulo_metadatos: str = ""
    encabezado: str = ""  # las primeras líneas de la primera página: el título propio del documento

    @property
    def caracteres_por_pagina(self) -> float:
        return self.caracteres / self.paginas if self.paginas else 0.0

    @property
    def parece_escaneado(self) -> bool:
        return self.caracteres_por_pagina < UMBRAL_CARACTERES_POR_PAGINA


_lectores: dict[tuple[str, str | None], PdfReader] = {}


def abrir_pdf(ruta: Path, contrasena: str | None = None) -> PdfReader:
    """
    Abre el PDF (descifrándolo si hace falta) y lo deja en caché.

    La caché evita releer el fichero en cada lote y en cada figura, que es lo
    que más veces se hace durante una conversión.
    """
    clave = (str(ruta.resolve() if ruta.exists() else ruta), contrasena)
    if clave in _lectores:
        return _lectores[clave]

    if not ruta.is_file():
        raise ErrorDeUso(f"No encuentro el fichero: {ruta}")
    if ruta.suffix.lower() != ".pdf":
        raise ErrorDeUso(f"«{ruta.name}» no parece un PDF (extensión {ruta.suffix!r}).")
    try:
        lector = PdfReader(str(ruta))
    except Exception as exc:  # pypdf lanza excepciones variadas
        raise ErrorDeUso(f"No puedo leer «{ruta.name}»: {exc}") from exc

    if lector.is_encrypted:
        candidatas = [c for c in (contrasena, "") if c is not None]
        for intento in candidatas:
            try:
                if lector.decrypt(intento):
                    break
            except Exception:  # noqa: BLE001 - da igual el motivo, probamos la siguiente
                log.debug("Se ignora un fallo (da igual el motivo, probamos la siguiente)", exc_info=True)
                continue
        else:
            raise ErrorDeUso(
                f"«{ruta.name}» está protegido con contraseña. "
                "Pásala con --contrasena o guarda una copia sin protección."
            )

    if not lector.pages:
        raise ErrorDeUso(f"«{ruta.name}» no tiene páginas.")
    _lectores[clave] = lector
    return lector


def texto_de_pagina(lector: PdfReader, indice: int) -> str:
    """Texto de una página; cadena vacía si no se puede extraer."""
    try:
        return (lector.pages[indice].extract_text() or "").strip()
    except Exception as exc:  # noqa: BLE001 - una página rota no debe abortar todo
        log.debug("Página %d sin texto extraíble: %s", indice + 1, exc, exc_info=True)
        return ""


def _clave_de_linea(linea: str) -> str:
    return " ".join(linea.split()).casefold()


def encabezado_de_pagina(texto: str, lineas: int = 6, caracteres: int = 300, repetidas: Sequence[str] = ()) -> str:
    """Las primeras líneas con texto de una página, para que el modelo vea el título del documento.

    `repetidas` son líneas que también salen en otras páginas (la cabecera corrida): no cuentan.
    """
    ignorar = {_clave_de_linea(r) for r in repetidas}
    utiles = [" ".join(linea.split()) for linea in texto.splitlines() if linea.strip()]
    utiles = [linea for linea in utiles if _clave_de_linea(linea) not in ignorar]
    return " / ".join(utiles[:lineas])[:caracteres]


def _lineas_con_tamano(pagina: object) -> list[tuple[str, float]]:
    """Líneas de una página de PyMuPDF con el tamaño de letra mayor de cada una."""
    lineas: list[tuple[str, float]] = []
    for bloque in pagina.get_text("dict").get("blocks", []):  # type: ignore[attr-defined]
        for linea in bloque.get("lines", []):
            tramos = linea.get("spans", [])
            texto = " ".join("".join(t["text"] for t in tramos).split())
            if texto and tramos:
                lineas.append((texto, max(float(t["size"]) for t in tramos)))
    return lineas


def encabezado_del_pdf(ruta: Path, lector: PdfReader, contrasena: str | None = None, lineas: int = 6, caracteres: int = 300) -> str:
    """El comienzo de la primera página sin la cabecera corrida y con el título señalado.

    El título del documento suele ser la línea de letra más grande de la portada. Lo que se
    repite en las páginas siguientes (cabecera o pie corridos) no es título: se descarta.
    Sin PyMuPDF solo se puede descartar lo repetido, sin saber qué línea es la mayor.
    """
    total = len(lector.pages)
    siguientes = range(1, min(total, 4))
    modulo = _utiles._pymupdf()
    if modulo is not None:
        doc = None
        try:
            doc = modulo.open(str(ruta))
            if doc.needs_pass and not doc.authenticate(contrasena or ""):
                raise ValueError("sin contraseña")
            primeras = _lineas_con_tamano(doc.load_page(0))
            vistas = {_clave_de_linea(t) for i in siguientes for t, _ in _lineas_con_tamano(doc.load_page(i))}
            propias = [(t, tam) for t, tam in primeras if _clave_de_linea(t) not in vistas][:lineas]
            if propias:
                mayor = max(tam for _, tam in propias)
                otros = [tam for _, tam in propias if tam < mayor - 0.5]
                textos = [t for t, _ in propias]
                if otros:  # si todas miden lo mismo, ninguna destaca
                    quien = next(i for i, (_, tam) in enumerate(propias) if tam >= mayor - 0.5)
                    textos[quien] += " (letra más grande: el título)"
                return " / ".join(textos)[:caracteres]
        except Exception as exc:  # noqa: BLE001 - PyMuPDF lanza excepciones variadas
            log.debug("Encabezado sin PyMuPDF: %s", exc, exc_info=True)
        finally:
            if doc is not None:
                doc.close()
    vistas_texto = [linea for i in siguientes for linea in texto_de_pagina(lector, i).splitlines()]
    return encabezado_de_pagina(texto_de_pagina(lector, 0), lineas, caracteres, repetidas=vistas_texto)


def analizar_pdf(ruta: Path, contrasena: str | None = None) -> InfoPdf:
    """Recoge número de páginas, tamaño y cantidad de texto extraíble."""
    lector = abrir_pdf(ruta, contrasena)
    # Muestreamos hasta 10 páginas repartidas: evita leer un PDF enorme entero.
    total = len(lector.pages)
    muestras = min(10, total)
    indices = sorted({round(i * (total - 1) / max(1, muestras - 1)) for i in range(muestras)})
    muestra = sum(len(texto_de_pagina(lector, i)) for i in indices)
    caracteres = round(muestra * total / max(len(indices), 1))
    titulo = ""
    try:
        titulo = normalizar_texto(str(getattr(lector.metadata, "title", None) or ""))
    except Exception:  # noqa: BLE001 - metadatos corruptos
        log.debug("Se ignora un fallo (metadatos corruptos)", exc_info=True)
        pass
    return InfoPdf(
        ruta=ruta,
        paginas=total,
        megabytes=ruta.stat().st_size / 1_048_576,
        caracteres=caracteres,
        titulo_metadatos=titulo,
        encabezado=encabezado_del_pdf(ruta, lector, contrasena),
    )


def decidir_modo(info: InfoPdf, pedido: str) -> str:
    """Resuelve el modo de lectura definitivo y explica la decisión."""
    if pedido not in {"auto", "documento", "texto"}:
        raise ErrorDeUso(f"Modo de lectura desconocido: {pedido!r}")

    if info.parece_escaneado:
        if pedido == "texto":
            log.warning(
                "⚠ El PDF apenas tiene texto extraíble (%.0f caracteres por página): "
                "uso el modo «documento» aunque hayas pedido «texto».",
                info.caracteres_por_pagina,
            )
        return "documento"

    if pedido != "auto":
        return pedido

    if info.paginas <= LIMITE_PAGINAS_MODO_DOCUMENTO and info.megabytes <= LIMITE_MB_PETICION:
        return "documento"
    log.info(
        "PDF largo (%d páginas): leo solo el texto para abaratar la conversión. "
        "Usa --modo documento si quieres que el modelo vea también las figuras.",
        info.paginas,
    )
    return "texto"


def partir_en_lotes(total: int, tamano: int, rango: tuple[int, int] | None) -> list[tuple[int, int]]:
    """Divide las páginas en lotes [inicio, fin] 1-based inclusivos."""
    primera, ultima = rango or (1, total)
    primera, ultima = max(1, primera), min(total, ultima)
    if primera > ultima:
        raise ErrorDeUso(f"Rango de páginas vacío: {primera}-{ultima} de {total}.")
    return [(i, min(i + tamano - 1, ultima)) for i in range(primera, ultima + 1, tamano)]


def bloques_del_pdf(ruta: Path, contrasena: str | None = None) -> list[tuple[str, int]]:
    """
    Bloques temáticos del PDF según su propio índice, con su página de inicio.

    Muchos apuntes y transparencias traen marcadores (el índice lateral que
    enseña el lector de PDF). Cuando están, son la mejor fuente posible de los
    bloques: los escribió quien hizo el documento. Se toman solo los de primer
    nivel; los subapartados harían una presentación con una sección cada dos
    diapositivas.

    Si el PDF no trae marcadores se devuelve una lista vacía, y entonces los
    bloques los escribe quien convierte (o no se usan y decide el modelo).
    """
    lector = abrir_pdf(ruta, contrasena)
    try:
        indice = lector.outline
    except Exception:  # noqa: BLE001 - marcadores corruptos o ausentes
        log.debug("Se ignora un fallo (marcadores corruptos o ausentes)", exc_info=True)
        return []

    bloques: list[tuple[str, int]] = []
    for entrada in indice or []:
        if isinstance(entrada, list):
            continue  # es un subnivel del marcador anterior: no nos interesa
        titulo = normalizar_texto(getattr(entrada, "title", "") or "")
        if not titulo:
            continue
        try:
            destino_pagina = lector.get_destination_page_number(entrada)
            if destino_pagina is None:
                continue
            pagina = destino_pagina + 1
        except Exception:  # noqa: BLE001 - destino roto
            log.debug("Se ignora un fallo (destino roto)", exc_info=True)
            pagina = 0
        bloques.append((titulo, pagina))
    return bloques


def bloques_en_paginas(
    bloques: Sequence[str], indice: Sequence[tuple[str, int]], desde: int, hasta: int
) -> list[str]:
    """
    Qué bloques caen dentro de [desde, hasta], para decírselo al lote.

    Sin páginas conocidas (bloques escritos a mano) se devuelven todos: el
    modelo tiene que poder elegir cualquiera.
    """
    paginas = {titulo: pagina for titulo, pagina in indice if pagina}
    if not paginas:
        return list(bloques)
    ordenados = sorted(((paginas.get(b, 0), b) for b in bloques), key=lambda par: par[0])
    dentro: list[str] = []
    for posicion, (pagina, titulo) in enumerate(ordenados):
        fin = ordenados[posicion + 1][0] - 1 if posicion + 1 < len(ordenados) else hasta
        if pagina <= hasta and fin >= desde:
            dentro.append(titulo)
    return dentro or list(bloques)


def recortar_pdf(ruta: Path, desde: int, hasta: int, contrasena: str | None) -> bytes:
    """Extrae las páginas [desde, hasta] (1-based) como un PDF nuevo en memoria."""
    lector = abrir_pdf(ruta, contrasena)
    escritor = PdfWriter()
    for i in range(desde - 1, hasta):
        escritor.add_page(lector.pages[i])
    buffer = io.BytesIO()
    escritor.write(buffer)
    return buffer.getvalue()


def texto_de_lote(ruta: Path, desde: int, hasta: int, contrasena: str | None) -> str:
    """Texto de las páginas [desde, hasta], con marcas de página para citar origen."""
    lector = abrir_pdf(ruta, contrasena)
    partes: list[str] = []
    for i in range(desde - 1, hasta):
        contenido = texto_de_pagina(lector, i)
        if contenido:
            partes.append(f"--- Página {i + 1} ---\n{contenido}")
    return "\n\n".join(partes)
