"""
Módulo `figuras_imagen` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from . import utiles as _utiles
from .configuracion import (
    FIGURA_ANCHO_MAXIMO_PX,
    FIGURA_DPI,
    FIGURA_DPI_MAXIMO,
    FIGURA_HUECO_PULGADAS,
    FIGURA_MARGEN_CABECERA,
    FIGURA_ORIGINAL_MAXIMO_PX,
    FIGURA_PAGINAS_MUESTRA,
    FIGURA_PPP,
    FIGURA_REPETICIONES_LOGOTIPO,
    FIGURA_TINTA_MINIMA,
    log,
)
from .figuras_regiones import (
    Caja,
    PATRON_ROTULO,
    _area,
    _candidatas,
    _documento,
    _es_marco_fantasma,
    _huellas_repetidas,
    _se_tocan,
    _solapan,
)

# ── Rasterizado y limpieza ──────────────────────────────────────────────────


def _pillow() -> Any:
    """Módulo Image de Pillow, o None si no está instalado."""
    try:
        from PIL import Image

        return Image
    except ModuleNotFoundError:
        log.warning("⚠ Para extraer figuras hace falta Pillow: python -m pip install Pillow")
        return None


def _rasterizar(pagina: Any, region: Caja, dpi: int, margen: float = 4.0) -> bytes | None:
    """Dibuja la región tal como se ve (vectorial incluido) y la devuelve en PNG."""
    try:
        # Un margen: el recorte exacto corta los bordes de las flechas y las etiquetas pegadas.
        # Las ecuaciones ya llevan el suyo, medido para no tocar las líneas vecinas (margen = 0).
        pagina_caja = tuple(pagina.rect)
        recorte = (
            max(pagina_caja[0], region[0] - margen), max(pagina_caja[1], region[1] - margen),
            min(pagina_caja[2], region[2] + margen), min(pagina_caja[3], region[3] + margen),
        )
        mapa = pagina.get_pixmap(clip=recorte, dpi=dpi, alpha=False)
        return bytes(mapa.tobytes("png"))
    except Exception as exc:  # noqa: BLE001 - alguna página no se deja rasterizar
        log.debug("No he podido rasterizar una región: %s", exc, exc_info=True)
        return None


def _dpi_para(region: Caja) -> int:
    """Resolución a la que re-dibujar una región, según el tamaño al que se verá."""
    ancho, alto = (region[2] - region[0]) / 72.0, (region[3] - region[1]) / 72.0
    if ancho <= 0 or alto <= 0:
        return FIGURA_DPI
    hueco_ancho, hueco_alto = FIGURA_HUECO_PULGADAS
    visto = min(hueco_ancho, hueco_alto * ancho / alto)
    return max(FIGURA_DPI, min(FIGURA_DPI_MAXIMO, round(FIGURA_PPP * visto / ancho)))


def _tiene_alfa(img: Any) -> bool:
    return "A" in img.mode or "transparency" in img.info


def _sobre_blanco(img: Any) -> Any:
    """La imagen en RGB, con lo transparente en blanco (como se ve en el papel)."""
    if not _tiene_alfa(img):
        return img.convert("RGB")
    Image = _pillow()
    con_alfa = img.convert("RGBA")
    fondo = Image.new("RGBA", con_alfa.size, (255, 255, 255, 255))
    return Image.alpha_composite(fondo, con_alfa).convert("RGB")


def _aplanar(datos: bytes) -> bytes:
    """Quita la transparencia sobre blanco; si no la tiene, devuelve lo mismo."""
    Image = _pillow()
    if Image is None:
        return datos
    try:
        with Image.open(io.BytesIO(datos)) as img:
            if not _tiene_alfa(img):
                return datos
            memoria = io.BytesIO()
            _sobre_blanco(img).save(memoria, format="PNG", optimize=True)
            return memoria.getvalue()
    except Exception as exc:  # noqa: BLE001 - se queda como estaba
        log.debug("No he podido aplanar una figura: %s", exc, exc_info=True)
        return datos


def _imagen_sin_deformar(pagina: Any, region: Caja) -> tuple[dict[str, Any], Caja] | None:
    """
    La única imagen que toca la región, si está derecha, sin deformar y dentro de la página.

    Devuelve None si hay otra imagen, o si está girada, volteada, deformada o se sale.
    """
    tocan = []
    for info in pagina.get_image_info(xrefs=True):
        caja: Caja = tuple(float(v) for v in info["bbox"])  # type: ignore[assignment]
        if _solapan(region, caja) > 0:
            tocan.append((info, caja))
    if len(tocan) != 1 or pagina.rotation:
        return None
    info, caja = tocan[0]
    a, b, c, d, _e, _f = info["transform"]
    if not info.get("xref") or a <= 0 or d <= 0 or abs(b) > 1e-3 or abs(c) > 1e-3:
        return None
    limite = pagina.rect
    if caja[0] < limite.x0 - 1 or caja[1] < limite.y0 - 1 or caja[2] > limite.x1 + 1 or caja[3] > limite.y1 + 1:
        return None
    ancho, alto = caja[2] - caja[0], caja[3] - caja[1]
    if ancho <= 0 or alto <= 0 or abs((info["height"] / info["width"]) / (alto / ancho) - 1) > 0.01:
        return None
    return info, caja


def _hay_algo_mas_en_la_region(pagina: Any, region: Caja, caja: Caja) -> bool:
    """¿Hay un texto o un trazo junto a la imagen (salvo el rótulo «Figura N» y su fondo)?"""
    for bloque in pagina.get_text("blocks"):
        zona: Caja = tuple(float(v) for v in bloque[:4])  # type: ignore[assignment]
        texto = str(bloque[4]).strip()
        if bloque[6] != 0 or not texto or _solapan(region, zona) <= 0:
            continue
        if _solapan(caja, zona) > 0 or not PATRON_ROTULO.match(texto):
            return True
    limite = pagina.rect
    for dibujo in pagina.get_drawings():
        r = dibujo["rect"]
        zona = (float(r.x0), float(r.y0), float(r.x1), float(r.y1))
        fondo = zona[0] <= caja[0] and zona[1] <= caja[1] and zona[2] >= caja[2] and zona[3] >= caja[3]
        if not fondo and _se_tocan(region, zona, 0.0) and not _es_marco_fantasma(dibujo, _area(tuple(limite))):
            return True
    return False


def _unica_imagen(pagina: Any, region: Caja) -> tuple[dict[str, Any], Caja] | None:
    """
    La imagen incrustada que, ella sola, forma la figura de esa región.

    Devuelve None si hay otra imagen, un trazo o un texto encima o al lado
    (salvo el rótulo «Figura N»), o si está girada, volteada, deformada o se
    sale de la página: en todos esos casos lo fiel es re-dibujar la región.
    """
    hallada = _imagen_sin_deformar(pagina, region)
    if hallada is None or _hay_algo_mas_en_la_region(pagina, region, hallada[1]):
        return None
    return hallada


def _original(pagina: Any, region: Caja) -> tuple[bytes, int, int, Caja] | None:
    """
    Los píxeles tal como están en el PDF: (datos, ancho, alto, caja), o None.

    Antes de darlos por buenos se comparan con lo que se ve en la página; así
    se descartan recortes, máscaras y efectos que la imagen suelta no lleva.
    """
    Image, pymupdf = _pillow(), _utiles._pymupdf()
    if Image is None or pymupdf is None:
        return None
    try:
        hallada = _unica_imagen(pagina, region)
        if hallada is None:
            return None
        info, caja = hallada
        if info["width"] > FIGURA_ORIGINAL_MAXIMO_PX:
            return None
        doc, xref = pagina.parent, info["xref"]
        extraida = doc.extract_image(xref)
        mascara = extraida.get("smask")
        if not mascara and extraida.get("ext") in ("jpeg", "png") and extraida.get("colorspace") in (1, 3):
            datos = bytes(extraida["image"])
        else:
            mapa = pymupdf.Pixmap(doc, xref)
            if mapa.colorspace is None:  # una plantilla de recorte, no una imagen
                return None
            if mapa.colorspace.n not in (1, 3):
                mapa = pymupdf.Pixmap(pymupdf.csRGB, mapa)
            if mascara:
                mapa = pymupdf.Pixmap(mapa, pymupdf.Pixmap(doc, mascara))
            datos = bytes(mapa.tobytes("png"))

        with Image.open(io.BytesIO(datos)) as img:
            ancho, alto = img.size
            vista = _sobre_blanco(img)
        lado = min(200, ancho)
        medida = (lado, max(1, round(lado * alto / ancho)))
        dibujada = pagina.get_pixmap(clip=caja, dpi=max(72, round(lado * 144 / (caja[2] - caja[0]))), alpha=False)
        with Image.open(io.BytesIO(dibujada.tobytes("png"))) as img:
            referencia = img.convert("L").resize(medida, Image.Resampling.BOX)
        propia = vista.convert("L").resize(medida, Image.Resampling.BOX)
        diferencias = [abs(x - y) for x, y in zip(referencia.tobytes(), propia.tobytes(), strict=True)]
        if sum(diferencias) / len(diferencias) > 8 or sum(d > 64 for d in diferencias) > len(diferencias) * 0.02:
            log.debug("La imagen incrustada no se ve igual que en la página: la re-dibujo.")
            return None
        return datos, ancho, alto, caja
    except Exception as exc:  # noqa: BLE001 - se re-dibuja, como siempre
        log.debug("No he podido extraer la imagen original: %s", exc, exc_info=True)
        return None


def _miniatura(datos: bytes) -> tuple[int, bytes]:
    """Versión pequeña en grises, para saber si dos figuras son de verdad la misma."""
    Image = _pillow()
    if Image is None:
        return (0, datos)
    try:
        with Image.open(io.BytesIO(datos)) as img:
            alto = max(8, round(384 * img.height / img.width))
            return (alto, _sobre_blanco(img).convert("L").resize((384, alto), Image.Resampling.BOX).tobytes())
    except Exception:  # noqa: BLE001 - sin miniatura, solo es igual a sí misma
        log.debug("Sin miniatura de una figura", exc_info=True)
        return (0, datos)


def _identicas(una: tuple[int, bytes], otra: tuple[int, bytes]) -> bool:
    """
    ¿Es el mismo dibujo? Ningún punto puede pasar de negro a blanco.

    La huella de 64 bits confunde ecuaciones que solo cambian en una letra;
    aquí basta con que un trazo esté en una y no en la otra.
    """
    if una == otra:
        return True
    if not una[0] or not otra[0] or abs(una[0] - otra[0]) > max(2, una[0] // 50):
        return False
    comunes = min(len(una[1]), len(otra[1]))
    return all(abs(x - y) <= 160 for x, y in zip(una[1][:comunes], otra[1][:comunes], strict=True))


def _limpiar(datos: bytes, ancho_maximo: int = FIGURA_ANCHO_MAXIMO_PX) -> tuple[bytes, int, int] | None:
    """Como `_limpiar_con_marco`, sin decir qué trozo se ha conservado."""
    resultado = _limpiar_con_marco(datos, ancho_maximo)
    return None if resultado is None else resultado[:3]


def _limpiar_con_marco(
    datos: bytes, ancho_maximo: int = FIGURA_ANCHO_MAXIMO_PX
) -> tuple[bytes, int, int, tuple[int, int, int, int]] | None:
    """
    Recorta el blanco de alrededor, reduce si es enorme y descarta lo vacío.

    Devuelve (PNG, ancho, alto), o None si la región no tenía apenas tinta
    (un hueco en blanco, una trama de fondo…).
    """
    Image = _pillow()
    if Image is None:
        return None
    try:
        with Image.open(io.BytesIO(datos)) as original:
            img = original.convert("RGB")
            gris = img.convert("L")
            # Máscara de lo que no es papel: así medimos tinta y recortamos.
            tinta = gris.point(lambda p: 255 if p < 246 else 0)
            marco = tinta.getbbox()
            if marco is None:
                return None
            pintados = sum(tinta.histogram()[1:])
            if pintados / float(img.width * img.height or 1) < FIGURA_TINTA_MINIMA:
                return None

            margen = max(2, min(img.width, img.height) // 120)
            conservado = (
                max(0, marco[0] - margen),
                max(0, marco[1] - margen),
                min(img.width, marco[2] + margen),
                min(img.height, marco[3] + margen),
            )
            img = img.crop(conservado)
            if img.width > ancho_maximo:
                alto = max(1, round(img.height * ancho_maximo / img.width))
                img = img.resize((ancho_maximo, alto), Image.Resampling.LANCZOS)

            memoria = io.BytesIO()
            # Nivel 6 sin «optimize»: el mismo tamaño y tres veces más rápido.
            img.save(memoria, format="PNG", compress_level=6)
            return memoria.getvalue(), img.width, img.height, conservado
    except Exception as exc:  # noqa: BLE001 - imagen que Pillow no sabe tratar
        log.debug("No he podido limpiar una figura: %s", exc, exc_info=True)
        return None


def _huella(datos: bytes) -> int:
    """
    Huella visual de 64 bits (dHash): compara figuras aunque cambie el tamaño.

    Se usa para no poner dos veces la misma figura y para reconocer el
    logotipo que aparece en todas las páginas.
    """
    Image = _pillow()
    if Image is None:
        return 0
    try:
        with Image.open(io.BytesIO(datos)) as original:
            gris = _sobre_blanco(original).convert("L").resize((9, 8), Image.Resampling.LANCZOS)
        # `getdata()` desaparece en Pillow 14; en modo «L» los bytes ya son los
        # valores de los píxeles, fila a fila, que es justo lo que hace falta.
        pixeles = list(gris.tobytes())
    except Exception:  # noqa: BLE001 - sin huella, se tratará como única
        log.debug("Se ignora un fallo (sin huella, se tratará como única)", exc_info=True)
        return 0
    bits = 0
    for fila in range(8):
        for columna in range(8):
            izquierda = pixeles[fila * 9 + columna]
            derecha = pixeles[fila * 9 + columna + 1]
            bits = (bits << 1) | int(izquierda > derecha)
    return bits


def _parecidas(una: int, otra: int, tolerancia: int = 6) -> bool:
    """¿Son la misma figura? (distancia de Hamming entre las dos huellas)"""
    return bool(una) and bool(otra) and bin(una ^ otra).count("1") <= tolerancia


def _normalizar(caja: Caja, pagina: Caja) -> Caja:
    """Caja en proporciones de la página, para comparar entre páginas distintas."""
    ancho = (pagina[2] - pagina[0]) or 1.0
    alto = (pagina[3] - pagina[1]) or 1.0
    return (
        (caja[0] - pagina[0]) / ancho,
        (caja[1] - pagina[1]) / alto,
        (caja[2] - pagina[0]) / ancho,
        (caja[3] - pagina[1]) / alto,
    )


def _misma_posicion(una: Caja, otra: Caja, minimo: float = 0.75) -> bool:
    """¿Son la misma caja, en el mismo sitio? (índice de Jaccard)"""
    comun = _solapan(una, otra)
    union = _area(una) + _area(otra) - comun
    return union > 0 and comun / union >= minimo


def _repetidas(ruta: Path, contrasena: str | None) -> tuple[list[int], list[Caja]]:
    """
    El mobiliario de la página: logotipos, membretes, cabeceras decorativas.

    Se miran unas cuantas páginas repartidas por el documento, rasterizando a
    baja resolución (para comparar sobra, y cuesta poco), y se buscan dos
    clases de repetición:

    - **Por aspecto** (huella visual): el mismo logotipo en todas las páginas.
    - **Por posición** (caja en proporciones de página): el mismo rectángulo
      en el mismo sitio, aunque lo de dentro cambie. Esto es lo que caza el
      adorno de cabecera de una plantilla de transparencias, que lleva el
      título de cada página dentro y por eso nunca es idéntico.

    Repetirse no basta para ser mobiliario: un apunte puede llevar el mismo
    tipo de esquema en todas las páginas. Solo cuenta lo que además es
    **pequeño** o vive en la banda de cabecera o de pie.
    """
    clave = (str(ruta.resolve() if ruta.exists() else ruta), contrasena)
    if clave in _huellas_repetidas:
        return _huellas_repetidas[clave]

    doc = _documento(ruta, contrasena)
    repetidas: list[int] = []
    marcos: list[Caja] = []
    if doc is None:
        _huellas_repetidas[clave] = (repetidas, marcos)
        return repetidas, marcos

    total = doc.page_count
    if total >= 3:
        paso = max(1, total // FIGURA_PAGINAS_MUESTRA)
        muestra = list(range(0, total, paso))[:FIGURA_PAGINAS_MUESTRA]
        vistas: list[dict[str, Any]] = []
        for indice in muestra:
            try:
                pagina = doc.load_page(indice)
            except Exception:  # noqa: BLE001 - página ilegible
                log.debug("Se ignora un fallo (página ilegible)", exc_info=True)
                continue
            caja_pagina: Caja = tuple(float(v) for v in pagina.rect)  # type: ignore[assignment]
            area_pagina = _area(caja_pagina) or 1.0
            banda = (caja_pagina[3] - caja_pagina[1]) * FIGURA_MARGEN_CABECERA
            cabecera = (caja_pagina[0], caja_pagina[1], caja_pagina[2], caja_pagina[1] + banda * 1.8)
            pie = (caja_pagina[0], caja_pagina[3] - banda * 1.8, caja_pagina[2], caja_pagina[3])
            for region, _tipo, _rotulo in _candidatas(pagina, con_ecuaciones=False):
                # Con pie propio es una figura, aunque se repita en cada página (una plantilla con
                # su caja vacía): el mobiliario no lleva pie.
                if _rotulo:
                    continue
                datos = _rasterizar(pagina, region, dpi=50)
                limpia = _limpiar(datos, ancho_maximo=180) if datos else None
                if limpia is None:
                    continue
                huella = _huella(limpia[0])
                area = _area(region)
                rasgos: dict[str, Any] = {
                    "huella": huella,
                    "marco": _normalizar(region, caja_pagina),
                    "veces": 1,
                    "fraccion": area / area_pagina,
                    "en_banda": (_solapan(region, cabecera) + _solapan(region, pie)) > area * 0.5,
                }
                for conocida in vistas:
                    # Vale con parecerse en el dibujo o en el sitio que ocupa.
                    if _parecidas(huella, conocida["huella"], tolerancia=4) or _misma_posicion(
                        rasgos["marco"], conocida["marco"]
                    ):
                        conocida["veces"] += 1
                        conocida["fraccion"] = min(conocida["fraccion"], rasgos["fraccion"])
                        conocida["en_banda"] = conocida["en_banda"] or rasgos["en_banda"]
                        break
                else:
                    vistas.append(rasgos)
        minimo = min(FIGURA_REPETICIONES_LOGOTIPO, max(2, len(muestra) // 2))
        # Una cabecera decorativa es ancha y plana, aunque ocupe bastante área:
        # también cuenta como mobiliario si es una franja a lo ancho de la página.
        for v in vistas:
            if v["veces"] < minimo:
                continue
            marco = v["marco"]
            franja = (marco[2] - marco[0]) > 0.75 and (marco[3] - marco[1]) < 0.22
            if v["fraccion"] < 0.12 or v["en_banda"] or franja:
                repetidas.append(v["huella"])
                marcos.append(marco)
        if marcos:
            log.debug("%d elemento(s) de mobiliario de página: no los llevo a las diapositivas.", len(marcos))

    _huellas_repetidas[clave] = (repetidas, marcos)
    return repetidas, marcos
