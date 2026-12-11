"""
Módulo `figuras_busqueda` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any
from collections.abc import Callable
from collections.abc import Sequence

from . import utiles as _utiles
from .configuracion import (
    log,
)
from .datos import (
    Cancelado,
)
from .figuras_imagen import (
    _dpi_para,
    _huella,
    _limpiar,
    _limpiar_con_marco,
    _misma_posicion,
    _normalizar,
    _original,
    _parecidas,
    _pillow,
    _rasterizar,
    _repetidas,
)
from .figuras_regiones import (
    Caja,
    Figura,
    _candidatas,
    _documento,
    _figuras_pagina,
    _puntuar,
)
from .pdf_origen import (
    abrir_pdf,
)

# ── Punto de entrada ────────────────────────────────────────────────────────


def _orden_de_figura(figura: Figura) -> tuple[bool, float]:
    """Primero lo que no es una ecuación, y dentro de cada grupo, lo que más promete."""
    return (figura.tipo == "ecuación", -figura.puntuacion)


def _figuras_pymupdf(ruta: Path, numero: int, contrasena: str | None) -> list[Figura]:
    """Figuras de una página buscando regiones gráficas (rásteres y vectorial)."""
    doc = _documento(ruta, contrasena)
    if doc is None or not 1 <= numero <= doc.page_count:
        return []
    try:
        pagina = doc.load_page(numero - 1)
    except Exception as exc:  # noqa: BLE001 - página ilegible
        log.debug("No he podido abrir la página %d: %s", numero, exc, exc_info=True)
        return []

    caja_pagina: Caja = tuple(float(v) for v in pagina.rect)  # type: ignore[assignment]
    membretes, marcos = _repetidas(ruta, contrasena)
    figuras: list[Figura] = []
    for region, tipo, rotulo in _candidatas(pagina):
        # El mobiliario se descarta por su sitio antes de molestarse en pintarlo.
        if any(_misma_posicion(_normalizar(region, caja_pagina), marco) for marco in marcos):
            continue
        original = _original(pagina, region) if tipo == "imagen" else None
        if original is not None:
            png, ancho, alto, caja_figura = original
        else:
            dpi = _dpi_para(region)
            margen = 0.0 if tipo == "ecuación" else 4.0
            datos = _rasterizar(pagina, region, dpi=dpi, margen=margen)
            limpia = _limpiar_con_marco(datos) if datos else None
            if limpia is None:
                continue
            png, ancho, alto, conservado = limpia
            # Lo conservado está en píxeles de la región a «dpi»: de vuelta a puntos.
            # La imagen empieza en la región menos su margen (sin salirse de la página): contar
            # desde la región desplazaba la caja esos puntos hacia abajo y a la derecha, y con ella
            # el SVG, que salía sin lo de arriba.
            punto = 72.0 / dpi
            origen_x, origen_y = max(caja_pagina[0], region[0] - margen), max(caja_pagina[1], region[1] - margen)
            caja_figura = (
                origen_x + conservado[0] * punto,
                origen_y + conservado[1] * punto,
                origen_x + conservado[2] * punto,
                origen_y + conservado[3] * punto,
            )
        huella = _huella(png)
        if any(_parecidas(huella, membrete, tolerancia=4) for membrete in membretes):
            continue  # el logotipo de la cabecera, otra vez
        figuras.append(
            Figura(
                pagina=numero,
                datos=png,
                ancho=ancho,
                alto=alto,
                tipo=tipo,
                puntuacion=_puntuar(region, tipo, rotulo, caja_pagina),
                huella=huella,
                rotulo=rotulo,
                caja=caja_figura,
                original=original is not None,
            )
        )
    figuras.sort(key=_orden_de_figura)
    return figuras


def _figuras_pypdf(ruta: Path, numero: int, contrasena: str | None) -> list[Figura]:
    """Repliegue sin PyMuPDF: solo las imágenes incrustadas, con pypdf."""
    Image = _pillow()
    if Image is None:
        return []
    try:
        lector = abrir_pdf(ruta, contrasena)
        if not 1 <= numero <= len(lector.pages):
            return []
        figuras: list[Figura] = []
        for imagen in lector.pages[numero - 1].images:
            try:
                with Image.open(io.BytesIO(imagen.data)) as img:
                    ancho, alto = img.size
            except Exception:  # noqa: BLE001 - formato que Pillow no abre
                log.debug("Se ignora un fallo (formato que Pillow no abre)", exc_info=True)
                continue
            if ancho < 200 or alto < 150 or not 0.12 < ancho / alto < 9:
                continue
            limpia = _limpiar(imagen.data)
            if limpia is None:
                continue
            png, ancho, alto = limpia
            figuras.append(
                Figura(
                    pagina=numero,
                    datos=png,
                    ancho=ancho,
                    alto=alto,
                    tipo="imagen",
                    puntuacion=float(ancho * alto),
                    huella=_huella(png),
                )
            )
        figuras.sort(key=lambda f: f.puntuacion, reverse=True)
        return figuras
    except Exception as exc:  # noqa: BLE001 - la extracción de imágenes es frágil
        log.debug("Sin figura utilizable en la página %d: %s", numero, exc, exc_info=True)
        return []


def _proporcion(datos: bytes) -> float:
    """Alto/ancho de una imagen (0,75 si no se puede medir)."""
    Image = _pillow()
    if Image is None:
        return 0.75
    try:
        with Image.open(io.BytesIO(datos)) as img:
            return img.height / img.width if img.width else 0.75
    except Exception:  # noqa: BLE001 - imagen que Pillow no abre
        log.debug("Se ignora un fallo (imagen que Pillow no abre)", exc_info=True)
        return 0.75


def figuras_de_pagina(ruta: Path, pagina: int, contrasena: str | None = None) -> list[Figura]:
    """Figuras utilizables de una página, de la que más promete a la que menos."""
    clave = (str(ruta.resolve() if ruta.exists() else ruta), contrasena, pagina)
    if clave not in _figuras_pagina:
        if _utiles._pymupdf() is not None:
            figuras = _figuras_pymupdf(ruta, pagina, contrasena)
        else:
            figuras = _figuras_pypdf(ruta, pagina, contrasena)
        _figuras_pagina[clave] = figuras
    return _figuras_pagina[clave]


def pide_figura(diapositiva: Any) -> bool:
    """¿Le tocará a esta diapositiva una figura elegida por el programa?"""
    d = diapositiva
    return bool(
        d.tipo == "contenido"
        and d.pagina
        and not (d.sin_figura or d.codigo or d.tabla or d.figura or d.figura_propia)
    )


def ordenar_para_repartir(figuras: Sequence[Figura], cuantas: int) -> list[Figura]:
    """
    Pone en orden de lectura las `cuantas` mejores figuras de una página.

    `figuras` llega de la que más promete a la que menos. Cuando varias
    diapositivas salen de la misma página («clase A», «clase B»), se llevan las
    mejores de arriba abajo, que es el orden en que las cuenta el texto, y no el
    de la puntuación, que las podía intercambiar.
    """
    if cuantas < 2:
        return list(figuras)
    primeras = sorted(
        figuras[:cuantas],
        key=lambda f: (f.tipo == "ecuación", f.caja[1] if f.caja else 0.0, f.caja[0] if f.caja else 0.0),
    )
    return primeras + list(figuras[cuantas:])


def misma_figura(una: int, otra: int) -> bool:
    """
    ¿Son la misma figura estas dos huellas?

    Las huellas son dHash: dos rasterizaciones de la misma región no dan
    exactamente el mismo número, así que se comparan con holgura. Esto es lo
    que usan la galería y el panel de repaso para reconocer una figura que se
    eligió o se descartó en una ejecución anterior.
    """
    return _parecidas(una, otra)


def catalogo_de_figuras(
    ruta: Path,
    contrasena: str | None = None,
    paginas: tuple[int, int] | None = None,
    progreso: Callable[[int, int], None] | None = None,
    cancelado: Callable[[], bool] | None = None,
) -> list[Figura]:
    """
    Todas las figuras aprovechables del PDF, en orden de página.

    Es lo mismo que mira la conversión cuando coloca una figura en cada
    diapositiva, pero de una vez y para enseñarlo: la galería de la app lo usa
    para que se pueda descartar lo que no sirva antes de gastar un token.

    Recorrer un PDF largo rasterizando cada región lleva su tiempo, así que
    `progreso(hecho, total)` se llama al acabar cada página y `cancelado()`
    permite abandonar a medias.
    """
    total_paginas = len(abrir_pdf(ruta, contrasena).pages)
    primera, ultima = paginas or (1, total_paginas)
    primera, ultima = max(1, primera), min(total_paginas, ultima)
    cuantas = max(0, ultima - primera + 1)

    encontradas: list[Figura] = []
    for hechas, pagina in enumerate(range(primera, ultima + 1), 1):
        if cancelado is not None and cancelado():
            raise Cancelado("Búsqueda de figuras cancelada.")
        encontradas.extend(figuras_de_pagina(ruta, pagina, contrasena))
        if progreso is not None:
            progreso(hechas, cuantas)
    log.info("%d figura(s) en %d página(s).", len(encontradas), cuantas)
    return encontradas
