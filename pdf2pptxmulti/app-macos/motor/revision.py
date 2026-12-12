"""
Módulo `revision` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import re
from typing import Final
from collections.abc import Mapping
from collections.abc import Sequence

from .cobertura import (
    _lineas_utiles,
)
from .configuracion import (
    MAX_AVISOS_MOSTRADOS,
    MAX_PAGINAS_VERIFICADAS,
    log,
)
from .datos import (
    Config,
    Diapositiva,
    ErrorDeUso,
    Guion,
    Plantilla,
)
from .erratas import buscar_erratas
from .extractos import (
    extractos_de_pagina,
)
from .figuras_regiones import (
    _documento,
)
from .pdf_origen import (
    InfoPdf,
    abrir_pdf,
    texto_de_pagina,
)
from .previsiones import (
    rangos,
)

# ── Verificación contra el documento de origen ──────────────────────────────
#
# Un modelo de lenguaje redacta bien y se equivoca con los datos: cambia un 19
# por un 20, convierte la norma IEC 60848 en la 60849, atribuye una cifra a
# otra magnitud. En material docente eso es lo caro, porque se propaga al
# alumnado con el prestigio de unos apuntes.
#
# Esto no comprueba el sentido —para eso hay que leerlo—, sino lo que sí se
# puede comprobar sin juicio: que cada cifra y cada sigla de la diapositiva
# aparezcan en el PDF. No sustituye a repasarlo; dice
# por dónde empezar a repasar.

# Números con decimales y separadores de millar a la española o a la inglesa,
# incluidos los que van pegados a un signo (-3, 5%).
PATRON_NUMERO: Final[re.Pattern[str]] = re.compile(r"\d[\d.,]*")


# Siglas y referencias de norma: GRAFCET, PID, PCB, IEC, UNE-EN, ISO.
PATRON_SIGLA: Final[re.Pattern[str]] = re.compile(r"\b[A-ZÁÉÍÓÚÑ]{2,}(?:-[A-ZÁÉÍÓÚÑ]{2,})*\b")


# Palabras que son siglas pero no dicen nada si no cuadran: se dejan pasar.
SIGLAS_CORRIENTES: Final[frozenset[str]] = frozenset(
    {"PDF", "PPTX", "UMH", "ISA", "OK", "TIC", "IA", "EE", "UU", "CC"}
)


# Cifras que no merece la pena perseguir: numeración de apartados, años sueltos
# y números de una cifra, que aparecen en cualquier parte por casualidad.
def _numeros_comprobables(texto: str) -> set[str]:
    encontrados = set()
    for bruto in PATRON_NUMERO.findall(texto):
        limpio = bruto.strip(".,")
        if len(limpio.replace(".", "").replace(",", "")) < 2:
            continue  # un solo dígito: demasiado común para decir nada
        encontrados.add(limpio)
    return encontrados


def _normalizar_numero(numero: str) -> str:
    """Deja el número comparable: sin separadores de millar ni coma decimal."""
    return numero.replace(".", "").replace(",", "").lstrip("0") or "0"


def _siglas_comprobables(texto: str) -> set[str]:
    return {
        sigla
        for sigla in PATRON_SIGLA.findall(texto)
        if sigla not in SIGLAS_CORRIENTES and len(sigla) >= 2
    }


def avisar_de_erratas(paginas: Mapping[int, str]) -> int:
    """Avisa de valores imposibles en el PDF original (sin corregirlos). Devuelve cuántos."""
    erratas = buscar_erratas(paginas)
    if not erratas:
        return 0
    log.warning("⚠ Posibles erratas en el PDF original (no se han corregido):")
    for e in erratas[:MAX_AVISOS_MOSTRADOS]:
        log.warning("   pág. %d: «%s» — %s", e.pagina, e.fragmento, e.motivo)
    if len(erratas) > MAX_AVISOS_MOSTRADOS:
        log.warning("   … y %d más.", len(erratas) - MAX_AVISOS_MOSTRADOS)
    log.warning("   Revisa cómo han quedado en las diapositivas: el modelo puede haberlas copiado o corregido.")
    return len(erratas)


def verificar_contra_origen(guion: Guion, cfg: Config) -> int:
    """
    Marca las cifras y siglas de cada diapositiva que no están en el PDF.

    Devuelve cuántas diapositivas han quedado señaladas. Si el PDF no tiene
    texto extraíble (un escaneo), no hay nada contra lo que comparar y se dice.
    """
    if cfg.pdf is None:
        return 0

    # Con PyMuPDF se lee también el texto de dentro de las figuras (los rótulos
    # de un esquema son texto, aunque pypdf no los saque): si no, un «ACTIVO»
    # que está escrito en el diagrama se señalaría como inventado.
    doc = _documento(cfg.pdf, cfg.contrasena)
    lector = None
    if doc is None:
        try:
            lector = abrir_pdf(cfg.pdf, cfg.contrasena)
        except ErrorDeUso:
            return 0

    total = doc.page_count if doc is not None else len(lector.pages)  # type: ignore[union-attr]

    def leer_pagina(numero: int) -> str:
        if doc is not None:
            try:
                return str(doc.load_page(numero - 1).get_text()).strip()
            except Exception:  # noqa: BLE001 - página ilegible: se da por vacía
                log.debug("Se ignora un fallo (página ilegible: se da por vacía)", exc_info=True)
                return ""
        return texto_de_pagina(lector, numero - 1)  # type: ignore[arg-type]

    # Se lee el documento entero: solo se avisa de lo que no está en ninguna página.
    paginas: dict[int, str] = {
        numero: leer_pagina(numero) for numero in range(1, min(total, MAX_PAGINAS_VERIFICADAS) + 1)
    }
    if not any(paginas.values()):
        log.info(
            "   Sin texto en el PDF (¿escaneado?): no puedo contrastar las cifras con el original."
        )
        return 0

    avisar_de_erratas(paginas)
    todo = "\n".join(paginas.values())
    numeros_documento = {_normalizar_numero(n) for n in _numeros_comprobables(todo)}
    siglas_documento = {s.lower() for s in _siglas_comprobables(todo)} | {
        palabra.lower() for palabra in re.findall(r"[^\W\d_]{2,}", todo)
    }

    señaladas = 0
    for diapositiva in guion.diapositivas:
        diapositiva.avisos = []
        if not paginas.get(diapositiva.pagina, ""):
            continue
        texto = diapositiva.texto_completo()

        # Una cifra que está en otra página no se señala: casi siempre es una
        # cita del contexto, y esos avisos tapaban los que importan.
        for numero in sorted(_numeros_comprobables(texto)):
            if _normalizar_numero(numero) not in numeros_documento:
                diapositiva.avisos.append(f"«{numero}» no aparece en el PDF")
        # Igual con las siglas: el modelo arrastra «CPU» o «SO» del contexto con toda la
        # razón, y perseguir eso es ruido. Y se compara sin distinguir
        # mayúsculas, porque el modelo escribe en versales lo que quiere
        # recalcar («entidad PASIVA») y eso no es una sigla inventada.
        for sigla in sorted(_siglas_comprobables(texto)):
            if sigla.lower() not in siglas_documento:
                diapositiva.avisos.append(f"«{sigla}» no aparece en el PDF")
        if diapositiva.codigo and cfg.pdf is not None:
            listados = [
                e.codigo
                for e in extractos_de_pagina(cfg.pdf, diapositiva.pagina, cfg.contrasena)
                if e.tipo == "codigo"
            ]
            en_pdf = {x for c in listados for x in _lineas_utiles(c)}
            if listados and any(x not in en_pdf for x in _lineas_utiles(diapositiva.codigo)):
                diapositiva.avisos.append("el código no coincide línea a línea con el del PDF")
        if diapositiva.avisos:
            señaladas += 1
    return señaladas


def avisos_del_guion(guion: Guion) -> list[tuple[int, str, list[str]]]:
    """Las diapositivas señaladas: (número, título, avisos)."""
    return [
        (posicion, d.titulo, list(d.avisos))
        for posicion, d in enumerate(guion.diapositivas, 1)
        if d.avisos
    ]


def diapositivas_repetidas(diapositivas: Sequence[Diapositiva]) -> list[tuple[int, int]]:
    """Parejas de diapositivas de contenido que dicen casi lo mismo (números desde 1)."""
    textos: list[tuple[int, set[str]]] = []
    for numero, d in enumerate(diapositivas, 1):
        if d.tipo != "contenido" or d.codigo or d.tabla:
            continue
        palabras = set(re.findall(r"\w{3,}", " ".join(p.texto for p in d.puntos).lower()))
        if len(palabras) >= 8:  # con cuatro palabras, parecerse no dice nada
            textos.append((numero, palabras))
    return [
        (a, b)
        for i, (a, unas) in enumerate(textos)
        for b, otras in textos[i + 1 :]
        if len(unas & otras) / len(unas | otras) >= 0.8
    ]


def contraste(uno: str, otro: str) -> float:
    """Relación de contraste WCAG entre dos colores en hexadecimal (de 1 a 21)."""

    def luz(color: str) -> float:
        canales = (int(color[i : i + 2], 16) / 255 for i in (0, 2, 4))
        r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canales)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    claro, oscuro = sorted((luz(uno), luz(otro)), reverse=True)
    return (claro + 0.05) / (oscuro + 0.05)


def revisar_accesibilidad(guion: Guion, plantilla: Plantilla) -> list[str]:
    """Lo que dificulta leer o recorrer la presentación: títulos y colores."""
    avisos = []
    contenido = [(n, d) for n, d in enumerate(guion.diapositivas, 1) if d.tipo != "seccion"]
    sin_titulo = [n for n, d in contenido if not d.titulo.strip()]
    if sin_titulo:
        avisos.append("sin título: " + ", ".join(map(str, sin_titulo)))
    titulos: dict[str, list[int]] = {}
    for n, d in contenido:
        if d.titulo.strip():
            titulos.setdefault(d.titulo.strip().lower(), []).append(n)
    iguales = [" y ".join(map(str, ns)) for ns in titulos.values() if len(ns) > 1]
    if iguales:
        avisos.append("con el mismo título (no se distinguen en el índice): " + "; ".join(iguales))
    # (texto, fondo, mínimo, qué es): 4,5 para letra normal y 3 para la grande.
    for texto, fondo, minimo, que in (
        ("texto", "fondo", 4.5, "el texto"),
        ("texto_suave", "fondo", 4.5, "el texto secundario"),
        ("principal", "fondo", 3.0, "los títulos"),
        ("texto_sobre_oscuro", "principal", 4.5, "el texto sobre fondo oscuro"),
    ):
        razon = contraste(plantilla.color(texto), plantilla.color(fondo))
        if razon < minimo:
            cifra = f"{razon:.1f}".replace(".", ",")
            avisos.append(f"poco contraste en {que} de la plantilla ({cifra}:1)")
    return avisos


def _avisar_de_paginas_sin_cubrir(guion: Guion, lotes: Sequence[tuple[int, int]]) -> None:
    """Avisa si una parte apreciable de las páginas pedidas no ha dado ninguna diapositiva."""
    pedidas = {p for desde, hasta in lotes for p in range(desde, hasta + 1)}
    cubiertas = {d.pagina for d in guion.diapositivas if d.pagina}
    sin_cubrir = sorted(pedidas - cubiertas)
    # Las páginas sueltas suelen ser portadas o índices, y está bien saltárselas:
    # se avisa cuando se queda fuera una parte apreciable del documento.
    if sin_cubrir and len(sin_cubrir) >= max(2, round(len(pedidas) * 0.15)):
        log.warning(
            "⚠ %d de %d páginas no han dado ninguna diapositiva: %s\n"
            "  Si llevan contenido, sube --max-diapositivas o baja --paginas-por-lote "
            "para que el modelo las mire con más detalle.",
            len(sin_cubrir),
            len(pedidas),
            rangos(sin_cubrir),
        )


def _avisar_de_bloques(guion: Guion, cfg: Config, cuerpo: Sequence[Diapositiva]) -> None:
    """Avisa de los bloques temáticos: si no se respetan los pedidos o si todo cae en uno."""
    secciones = {d.seccion for d in cuerpo if d.seccion}
    if cfg.bloques:
        # Con los bloques decididos de antemano, el aviso útil es otro: saber
        # si el modelo los ha respetado o se ha inventado los suyos.
        abiertos = [d.titulo for d in guion.diapositivas if d.tipo == "seccion"]
        sueltos = [t for t in abiertos if t not in cfg.bloques]
        if sueltos:
            log.warning(
                "⚠ %d sección(es) con un título que no estaba en los bloques pedidos: %s",
                len(sueltos),
                " · ".join(sueltos[:4]),
            )
        sin_abrir = [b for b in cfg.bloques if b not in abiertos]
        if sin_abrir:
            log.warning(
                "⚠ %d bloque(s) no han llegado a abrirse: %s",
                len(sin_abrir),
                " · ".join(sin_abrir[:4]),
            )
    elif len(cuerpo) >= 8 and len(secciones) <= 1:
        log.warning(
            "⚠ Todas las diapositivas han quedado en un solo bloque temático: "
            "la etiqueta de sección se repetirá en todas."
        )


def _avisar_de_lo_no_verificado(guion: Guion, cfg: Config) -> None:
    """Avisa de las cifras y siglas que no aparecen en el PDF de origen."""
    señaladas = verificar_contra_origen(guion, cfg)
    if not señaladas:
        return
    log.warning(
        "⚠ %d diapositiva(s) con cifras o siglas que no aparecen en el PDF:",
        señaladas,
    )
    for numero, titulo, avisos in avisos_del_guion(guion)[:MAX_AVISOS_MOSTRADOS]:
        log.warning("   %d. %s", numero, titulo or "(sin título)")
        for aviso in avisos[:4]:
            log.warning("      %s", aviso)
    restantes = len(avisos_del_guion(guion)) - MAX_AVISOS_MOSTRADOS
    if restantes > 0:
        log.warning("   … y %d más.", restantes)
    log.warning("   Puede ser un error del modelo o una cita de otra parte: compruébalo.")


def revisar_guion(guion: Guion, cfg: Config, info: InfoPdf, lotes: Sequence[tuple[int, int]]) -> None:
    """
    Avisa de lo que el guion se ha dejado por el camino.

    El peor fallo de una herramienta así es el silencioso: que se salte cuatro
    páginas del tema y no lo diga. Estos avisos no arreglan nada por su cuenta,
    pero convierten un problema invisible en una línea que se lee al terminar.
    """
    if not lotes:
        return
    repetidas = diapositivas_repetidas(guion.diapositivas)
    if repetidas:
        log.warning(
            "⚠ Diapositivas que parecen repetidas: %s",
            "; ".join(f"{a} y {b}" for a, b in repetidas[:6]),
        )
    accesibilidad = revisar_accesibilidad(guion, cfg.plantilla)
    if accesibilidad:
        log.warning("⚠ Accesibilidad:\n%s", "\n".join(f"   {a}" for a in accesibilidad))
    _avisar_de_paginas_sin_cubrir(guion, lotes)

    cuerpo = [d for d in guion.diapositivas if d.tipo != "seccion"]
    _avisar_de_bloques(guion, cfg, cuerpo)

    if cfg.notas:
        sin_notas = sum(1 for d in cuerpo if not d.notas.strip())
        if cuerpo and sin_notas > len(cuerpo) / 2:
            log.warning(
                "⚠ %d de %d diapositivas se han quedado sin notas del ponente.",
                sin_notas,
                len(cuerpo),
            )

    if cfg.verificar:
        _avisar_de_lo_no_verificado(guion, cfg)
