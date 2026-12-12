"""
Módulo `guion` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any
from collections.abc import Sequence

from . import cache as _cache
from . import cliente as _cliente
from . import redaccion as _redaccion
from .cache import (
    clave_de_conversion,
    escribir_cache,
    leer_cache,
)
from .claves import (
    claves_disponibles,
    elegir_clave,
)
from .cobertura import (
    ESQUEMA_LOTE,
    ESQUEMA_MARCO,
    ajustar_a_origen,
    anadir_lo_que_falta,
    fusionar_pobres,
    partir_codigo_y_tablas,
)
from .catalogo import (
    proveedor_de,
)
from .configuracion import (
    LOTES_PARALELO_AUTOMATICO,
    MAX_LOTES_PARALELO,
    MAX_PUNTOS_POR_DIAPOSITIVA,
    log,
)
from .contenido import (
    construir_contenido,
)
from .datos import (
    Config,
    Diapositiva,
    ErrorDeUso,
    Guion,
    comprobar_cancelacion,
)
from .extractos import (
    tabla_a_markdown,
)
from .formulas_guion import aprovechar_la_otra_forma
from .guion_json import (
    convertir_preguntas,
    guion_a_json,
)
from .notas import completar_notas
from .pdf_origen import (
    InfoPdf,
    bloques_del_pdf,
    bloques_en_paginas,
    partir_en_lotes,
)
from .previsiones import (
    convertir_diapositivas,
    dividir_largas,
    abrir_secciones,
    marcar_secciones,
    quitar_separadores_vacios,
    rangos,
    tope_de,
)
from .redaccion import (
    ESQUEMA_DIAPOSITIVA,
    MATICES,
    anunciar_plan,
    pedir_plan,
    prompt_lote,
)
from .reparto_figuras import (
    asignar_figuras,
    colocar_huerfanas,
)
from .repaso_preguntas import (
    generar_preguntas,
    preguntas_a_diapositivas,
)
from .repesca import (
    paginas_sin_cubrir,
    prompt_marco,
    repescar_paginas,
)
from .revision import (
    revisar_guion,
)
from .utiles import (
    normalizar_texto,
)

def prompt_rehacer(
    cfg: Config, diapositiva: Diapositiva, matiz: str, vecinas: Sequence[str]
) -> str:
    """
    Instrucciones para rehacer una sola diapositiva que no ha convencido.

    Se le da la diapositiva actual entera y las de alrededor: sin eso, lo que
    vuelve encaja mal con lo que tiene al lado, repite lo de la anterior o
    cambia de tono. El matiz va al final, que es donde más pesa.
    """
    actual = [f"tipo: {diapositiva.tipo}", f"título: {diapositiva.titulo}"]
    if diapositiva.subtitulo:
        actual.append(f"subtítulo: {diapositiva.subtitulo}")
    for punto in diapositiva.puntos:
        actual.append(f"{'  ' * punto.nivel}· {punto.texto}")
    if diapositiva.codigo:
        actual.append(f"código ({diapositiva.lenguaje or 'otro'}):\n{diapositiva.codigo}")
    if diapositiva.tabla:
        actual.append("tabla:\n" + tabla_a_markdown(diapositiva.tabla))
    if diapositiva.remate:
        actual.append(f"remate: {diapositiva.remate}")
    if diapositiva.notas:
        actual.append(f"notas: {diapositiva.notas}")

    alrededor = ""
    if vecinas:
        lista = "\n".join(f"  · {t}" for t in vecinas)
        alrededor = f"\nDiapositivas de alrededor (no las repitas ni las contradigas):\n{lista}\n"

    encargo = matiz.strip() or "Rehazla mejor: más clara y más útil para quien la escuche."
    pagina = f"la página {diapositiva.pagina}" if diapositiva.pagina else "el documento"

    return f"""Rehaz UNA diapositiva de una presentación ya generada a partir de {pagina}.
{alrededor}
Como está ahora:
{chr(10).join("  " + linea for linea in actual)}

Qué hay que cambiar:
  {encargo}

Devuelve la diapositiva rehecha, entera y con las mismas reglas que el resto de
la presentación. Mantén su página de origen ({diapositiva.pagina or 0}). Puedes
cambiar el tipo si el contenido lo pide. Si lo que se pide no se puede hacer con
lo que dice el documento, devuelve la mejor versión posible sin inventar datos."""


def rehacer_diapositiva(
    cliente: Any,
    cfg: Config,
    diapositiva: Diapositiva,
    matiz: str = "",
    vecinas: Sequence[str] = (),
    modo: str = "",
) -> Diapositiva:
    """
    Pide otra versión de una diapositiva concreta, sin tocar el resto.

    Es una llamada corta: solo viaja la página de la que salió, no el documento
    entero, así que rehacer cuesta una fracción de lo que costó generarla.
    """
    assert cfg.pdf is not None
    matiz = MATICES.get(matiz.strip().lower(), matiz)
    instrucciones = prompt_rehacer(cfg, diapositiva, matiz, vecinas)

    if diapositiva.pagina:
        contenido = construir_contenido(
            cfg, modo or cfg.modo, diapositiva.pagina, diapositiva.pagina, instrucciones
        )
    else:
        # Sin página de origen no hay nada que recortar: va solo el encargo.
        contenido = [{"type": "text", "text": instrucciones}]

    datos = _cliente.llamar_modelo(
        cliente,
        cfg,
        sistema=_redaccion.prompt_sistema(cfg),
        contenido=contenido,
        esquema=ESQUEMA_DIAPOSITIVA,
        etiqueta=f"rehacer «{diapositiva.titulo[:40]}»",
    )
    nuevas = convertir_diapositivas([datos.get("diapositiva")])
    if not nuevas:
        raise ErrorDeUso("El modelo no ha devuelto ninguna diapositiva aprovechable.")

    rehecha = nuevas[0]
    # Lo que se decidió a mano sobre la figura no lo decide el modelo.
    rehecha.pagina = rehecha.pagina or diapositiva.pagina
    rehecha.seccion = diapositiva.seccion
    rehecha.sin_figura = diapositiva.sin_figura
    rehecha.figura = diapositiva.figura
    rehecha.figuras_extra = list(diapositiva.figuras_extra)
    ajustar_a_origen([rehecha], cfg)
    return rehecha


def lotes_a_la_vez(cfg: Config, pendientes: int, hay_plan: bool) -> int:
    """
    Cuántos lotes se redactan a la vez.

    En serie, cada lote ve los títulos de los anteriores y evita repetirlos. A la vez eso
    no es posible, y lo que lo sustituye es el plan («Planificar antes de redactar»), que
    ya reparte el contenido entre los lotes. Por eso, en automático (0), solo se hacen en
    paralelo con plan. Quien fija un número a mano manda, con el riesgo de repetidas.
    """
    if pendientes < 2:
        return 1
    if cfg.lotes_paralelo <= 0:
        return min(LOTES_PARALELO_AUTOMATICO, pendientes) if hay_plan else 1
    return max(1, min(cfg.lotes_paralelo, MAX_LOTES_PARALELO, pendientes))


def _adelantar_lotes(
    cliente: Any,
    cfg: Config,
    info: InfoPdf,
    modo: str,
    lotes: Sequence[tuple[int, int]],
    hechos: dict[str, Any],
    *,
    simultaneos: int,
    cupo: int,
    sistema: str,
    indice_bloques: Sequence[Any],
    plan: Sequence[dict[str, Any]],
    guardar: Any,
) -> set[str]:
    """
    Pide a la vez los lotes que faltan y los deja en `hechos`; devuelve cuáles ha pedido.

    Los mensajes se preparan aquí, uno tras otro (leen el PDF, y eso no se comparte
    entre hilos); solo las llamadas a la API van en paralelo. Cada respuesta se guarda en
    la caché en cuanto llega, así que si algo falla, lo ya pagado no se pierde.
    """
    pendientes = [
        (n, desde, hasta)
        for n, (desde, hasta) in enumerate(lotes, 1)
        if f"{desde}-{hasta}" not in hechos
    ]
    preparados = []
    for n, desde, hasta in pendientes:
        comprobar_cancelacion(cfg)
        # Títulos ya conocidos de lotes anteriores (los de la caché); los demás aún no existen.
        previos = [
            d.titulo
            for (d0, h0) in lotes[: n - 1]
            if f"{d0}-{h0}" in hechos
            for d in convertir_diapositivas(hechos[f"{d0}-{h0}"].get("diapositivas"))
        ]
        instrucciones = prompt_lote(
            cfg, desde, hasta, info.paginas, cupo, previos,
            bloques_en_paginas(cfg.bloques, indice_bloques, desde, hasta) if cfg.bloques else (),
            plan,
        )
        etiqueta = f"lote {n}/{len(lotes)} (págs. {desde}-{hasta})"
        preparados.append((f"{desde}-{hasta}", etiqueta, construir_contenido(cfg, modo, desde, hasta, instrucciones)))

    log.info("Redacto %d lote(s) a la vez (de %d pendientes).", simultaneos, len(preparados))
    cerrojo = threading.Lock()

    def pedir(apartado: str, etiqueta: str, contenido: list[dict[str, Any]]) -> tuple[str, dict[str, Any]]:
        log.info("→ %s", etiqueta)
        datos = _cliente.llamar_modelo(
            cliente, cfg, sistema=sistema, contenido=contenido, esquema=ESQUEMA_LOTE, etiqueta=etiqueta
        )
        with cerrojo:
            hechos[apartado] = datos
            guardar()
        return apartado, datos

    with ThreadPoolExecutor(max_workers=simultaneos, thread_name_prefix="lote") as pool:
        trabajos = [pool.submit(pedir, *p) for p in preparados]
        try:
            for trabajo in as_completed(trabajos):
                trabajo.result()  # relanza el primer fallo
        except BaseException:
            # Lo que no ha empezado no se pide; lo que va en vuelo termina y queda en la caché.
            for trabajo in trabajos:
                trabajo.cancel()
            raise
    return {apartado for apartado, _, _ in preparados}


class _Cronometro:
    """Cuánto tarda cada fase de la conversión."""

    def __init__(self) -> None:
        self.tiempos: dict[str, float] = {}
        self._marca = time.monotonic()

    def __call__(self, fase: str) -> None:
        ahora = time.monotonic()
        self.tiempos[fase] = ahora - self._marca
        self._marca = ahora

    def resumen(self) -> str:
        return " · ".join(f"{fase} {s:.1f} s" for fase, s in self.tiempos.items())


def _lo_ya_generado(cliente: Any, cfg: Config, info: InfoPdf, modo: str, clave: str) -> dict[str, Any]:
    """
    Lo ya generado de esta misma conversión, si la hubo: una que se cortó a medias,
    o la misma repetida con otra plantilla.
    """
    guardado = leer_cache(clave) if clave else {}
    if clave and not guardado:
        guardado = aprovechar_la_otra_forma(cliente, cfg, info, modo)
        if guardado:
            escribir_cache(clave, guardado)
    return guardado


def _planificar(
    cliente: Any,
    cfg: Config,
    info: InfoPdf,
    modo: str,
    lotes: list[tuple[int, int]],
    sistema: str,
    clave: str,
    guardado: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """El plan de la presentación (pedido o de la caché) y la caché actualizada."""
    if not cfg.planificar:
        return [], guardado
    plan: list[dict[str, Any]] = guardado.get("plan") or pedir_plan(cliente, cfg, info, modo, lotes, sistema)
    anunciar_plan(plan)
    if clave and plan:
        guardado = {**guardado, "plan": plan, "pdf": info.ruta.name}
        escribir_cache(clave, guardado)
    return plan, guardado


def _datos_del_lote(
    cliente: Any,
    cfg: Config,
    info: InfoPdf,
    modo: str,
    guion: Guion,
    lote: tuple[int, int],
    etiqueta: str,
    *,
    cupo: int,
    sistema: str,
    indice_bloques: list[Any],
    plan: list[dict[str, Any]],
) -> dict[str, Any]:
    """Pide un lote al modelo."""
    desde, hasta = lote
    instrucciones = prompt_lote(
        cfg,
        desde,
        hasta,
        info.paginas,
        cupo,
        [d.titulo for d in guion.diapositivas],
        bloques_en_paginas(cfg.bloques, indice_bloques, desde, hasta) if cfg.bloques else (),
        plan,
    )
    contenido = construir_contenido(cfg, modo, desde, hasta, instrucciones)

    gastado = cfg.contador.coste(cfg.modelo) if cfg.contador.llamadas else None
    log.info("→ %s%s", etiqueta, f" · van {gastado:.2f} $".replace(".", ",") if gastado else "")
    return _cliente.llamar_modelo(
        cliente,
        cfg,
        sistema=sistema,
        contenido=contenido,
        esquema=ESQUEMA_LOTE,
        etiqueta=etiqueta,
    )


def _sumar_diapositivas(guion: Guion, datos: dict[str, Any]) -> None:
    """Añade al guion las diapositivas de un lote."""
    nuevas = convertir_diapositivas(datos.get("diapositivas"))
    if not nuevas:
        log.info("   (sin contenido aprovechable en estas páginas)")
    else:
        log.info("   %d diapositiva(s)", len(nuevas))
    guion.diapositivas.extend(nuevas)


def _rematar_guion(
    cliente: Any,
    cfg: Config,
    info: InfoPdf,
    modo: str,
    guion: Guion,
    lotes: list[tuple[int, int]],
    sistema: str,
    clave: str,
    guardado: dict[str, Any],
    hechos: dict[str, Any],
    cronometrar: _Cronometro,
) -> None:
    """Lo que viene tras los lotes: revisión, marco (portada, índice, cierre) y preguntas."""
    cronometrar("lotes")
    notas: dict[str, str] = dict(guardado.get("notas") or {})
    _pulir_guion(cliente, cfg, info, modo, guion, lotes, notas)
    if clave and notas != (guardado.get("notas") or {}):
        guardado = {**guardado, "lotes": hechos, "notas": notas, "pdf": info.ruta.name}
        escribir_cache(clave, guardado)
    cronometrar("revisión")

    # Marco (portada, índice, cierre) con todo el contenido ya a la vista.
    comprobar_cancelacion(cfg)
    guardado = _poner_marco(cliente, cfg, info, guion, sistema, clave, guardado, hechos)
    cronometrar("marco")

    # Las preguntas se piden al final, con el guion entero escrito: así solo
    # preguntan por lo que se ha contado, y no por todo lo que había en el PDF.
    if cfg.preguntas:
        guardado = _poner_preguntas(cliente, cfg, guion, clave, guardado)
        cronometrar("preguntas")


def _adelantar_si_toca(
    cliente: Any,
    cfg: Config,
    info: InfoPdf,
    modo: str,
    lotes: list[tuple[int, int]],
    hechos: dict[str, Any],
    plan: list[dict[str, Any]],
    *,
    cupo: int,
    sistema: str,
    indice_bloques: list[Any],
    clave: str,
    guardado: dict[str, Any],
) -> set[str]:
    """Pide a la vez los lotes que faltan, si procede; devuelve los que acaba de pedir."""
    a_la_vez = lotes_a_la_vez(cfg, sum(1 for d, h in lotes if f"{d}-{h}" not in hechos), bool(plan))
    if a_la_vez <= 1:
        return set()
    if not plan:
        log.warning("⚠ Sin plan, los lotes a la vez no saben qué cuentan los demás: puede haber repetidas.")

    def guardar() -> None:
        if clave:
            escribir_cache(clave, {**guardado, "lotes": hechos, "pdf": info.ruta.name})

    return _adelantar_lotes(
        cliente, cfg, info, modo, lotes, hechos,
        simultaneos=a_la_vez, cupo=cupo, sistema=sistema,
        indice_bloques=indice_bloques, plan=plan, guardar=guardar,
    )


def generar_guion(cliente: Any, cfg: Config, info: InfoPdf, modo: str) -> Guion:
    """Recorre el PDF por lotes y devuelve el guion completo."""
    assert cfg.pdf is not None
    lotes = partir_en_lotes(info.paginas, cfg.paginas_por_lote, cfg.paginas)
    cupo = max(2, math.ceil(tope_de(cfg) / len(lotes)))
    sistema = _redaccion.prompt_sistema(cfg)
    guion = Guion(origen=info.ruta.name)
    # Las páginas de cada bloque salen de los marcadores del PDF, si los trae:
    # con ellas se le dice a cada lote qué bloques le tocan y no todos.
    indice_bloques = bloques_del_pdf(cfg.pdf, cfg.contrasena) if cfg.bloques else []
    if cfg.bloques:
        log.info("Bloques temáticos fijados: %s", " · ".join(cfg.bloques))

    clave = clave_de_conversion(cfg, info, modo) if cfg.cache else ""
    guardado = _lo_ya_generado(cliente, cfg, info, modo, clave)
    hechos: dict[str, Any] = dict(guardado.get("lotes") or {})
    _anunciar_conversion(cfg, info, modo, lotes, hechos)

    cronometrar = _Cronometro()
    plan, guardado = _planificar(cliente, cfg, info, modo, lotes, sistema, clave, guardado)
    if cfg.planificar:
        cronometrar("plan")

    # En paralelo se piden de golpe los lotes que faltan y el bucle de abajo los recoge en orden.
    recien = _adelantar_si_toca(
        cliente, cfg, info, modo, lotes, hechos, plan,
        cupo=cupo, sistema=sistema, indice_bloques=indice_bloques, clave=clave, guardado=guardado,
    )
    if recien:
        cronometrar("lotes en paralelo")

    for n, lote in enumerate(lotes, 1):
        comprobar_cancelacion(cfg)
        etiqueta = f"lote {n}/{len(lotes)} (págs. {lote[0]}-{lote[1]})"
        apartado = f"{lote[0]}-{lote[1]}"
        if apartado in hechos:
            if apartado not in recien:
                log.info("→ %s · ⚡ de la caché, sin llamar a la API", etiqueta)
            datos = hechos[apartado]
        else:
            datos = _datos_del_lote(
                cliente, cfg, info, modo, guion, lote, etiqueta,
                cupo=cupo, sistema=sistema, indice_bloques=indice_bloques, plan=plan,
            )
            if clave:
                # Se guarda en cuanto llega: si esto se corta en el lote
                # siguiente, lo de este ya no se vuelve a pagar.
                hechos[apartado] = datos
                escribir_cache(clave, {**guardado, "lotes": hechos, "pdf": info.ruta.name})
        _sumar_diapositivas(guion, datos)

    if not guion.diapositivas:
        raise ErrorDeUso(
            "No se ha podido extraer contenido del PDF. Si es un PDF escaneado, "
            "prueba --modo documento con un modelo más capaz."
        )

    _rematar_guion(cliente, cfg, info, modo, guion, lotes, sistema, clave, guardado, hechos, cronometrar)
    log.info("Tiempos: %s", cronometrar.resumen())
    return guion


def _anunciar_conversion(
    cfg: Config, info: InfoPdf, modo: str, lotes: list[tuple[int, int]], hechos: dict[str, Any]
) -> None:
    """Lo que se dice al empezar: estado de la caché, qué se convierte y con qué clave."""
    if not cfg.cache:
        log.info("Caché desactivada: todos los lotes se piden a la API.")
    elif hechos:
        log.info(
            "⚡ Caché: %d de %d lote(s) ya estaban hechos y no se vuelven a pedir "
            "(en %s).",
            len(hechos),
            len(lotes),
            _cache.carpeta_cache(),
        )
    else:
        log.info(
            "Caché activada: cada lote se guarda al terminarlo, así que si esto "
            "se corta, al repetirlo solo se paga lo que falte."
        )

    log.info(
        "Convirtiendo «%s»: %d páginas en %d lote(s), modo «%s», modelo %s.",
        info.ruta.name,
        sum(h - d + 1 for d, h in lotes),
        len(lotes),
        modo,
        cfg.modelo,
    )
    # Con varias claves a mano conviene dejar por escrito cuál paga esto.
    if len(claves_disponibles(proveedor_de(cfg.modelo))) > 1:
        try:
            log.info("   Clave de API: %s", elegir_clave(cfg.clave, proveedor_de(cfg.modelo) or "anthropic").descripcion)
        except ErrorDeUso:
            pass


def _pulir_guion(
    cliente: Any,
    cfg: Config,
    info: InfoPdf,
    modo: str,
    guion: Guion,
    lotes: list[tuple[int, int]],
    notas: dict[str, str],
) -> None:
    """Repesca las páginas sueltas, parte lo largo, marca secciones, recorta y avisa."""
    # Antes de dar el guion por bueno: ¿se ha quedado alguna página fuera? Se
    # avisa igual más abajo, pero avisar no es arreglar.
    sueltas = paginas_sin_cubrir(guion, lotes)
    pedidas = sum(hasta - desde + 1 for desde, hasta in lotes)
    if cfg.repesca and len(sueltas) >= max(2, round(pedidas * 0.15)):
        log.info("%d página(s) sin diapositiva (%s): las miro otra vez.", len(sueltas), rangos(sueltas))
        repescar_paginas(cliente, cfg, info, modo, guion, sueltas)

    _repartir_contenido(cfg, guion, lotes)
    completar_notas(cliente, cfg, guion, notas)
    revisar_guion(guion, cfg, info, lotes)


def _repartir_contenido(cfg: Config, guion: Guion, lotes: Sequence[tuple[int, int]]) -> None:
    """Coteja código y tablas, une lo pobre, parte lo que no cabe y marca secciones."""
    guion.diapositivas = abrir_secciones(guion.diapositivas)
    ajustar_a_origen(guion.diapositivas, cfg)
    asignar_figuras(guion.diapositivas, cfg)
    guion.diapositivas = fusionar_pobres(guion.diapositivas, MAX_PUNTOS_POR_DIAPOSITIVA, cfg.figuras)
    guion.diapositivas = dividir_largas(guion.diapositivas, MAX_PUNTOS_POR_DIAPOSITIVA)
    # El máximo es orientativo: se le pide al modelo, pero no se recorta lo que
    # devuelva, porque lo que sobraba eran páginas enteras del final.
    anadidas = anadir_lo_que_falta(guion.diapositivas, cfg, lotes)
    if anadidas:
        log.info("Añado %d diapositiva(s) con código o tablas que no estaban en el guion.", anadidas)
    guion.diapositivas = partir_codigo_y_tablas(guion.diapositivas)
    sueltas = colocar_huerfanas(guion.diapositivas, cfg, lotes)
    if sueltas:
        log.info("Añado %d diapositiva(s) con figuras que no tenían sitio.", sueltas)
    guion.diapositivas, vacios = quitar_separadores_vacios(guion.diapositivas)
    if vacios:
        titulos = {t.casefold() for t in vacios}
        guion.indice = [x for x in guion.indice if x.casefold() not in titulos]
        log.warning(
            "⚠ El modelo abrió bloque(s) sin contenido y he quitado su separador: %s. "
            "Comprueba que no falte nada; «Regenerar» vuelve a pedir el guion.",
            ", ".join(f"«{t}»" for t in vacios),
        )
    marcar_secciones(guion.diapositivas)
    if 0 < cfg.max_diapositivas < len(guion.diapositivas):
        log.warning(
            "⚠ Salen %d diapositivas, %d más que el máximo de %d. Es orientativo: "
            "no se descarta nada. Si sobran, bórralas al repasar el guion antes de montarlo.",
            len(guion.diapositivas),
            len(guion.diapositivas) - cfg.max_diapositivas,
            cfg.max_diapositivas,
        )


def _poner_marco(
    cliente: Any,
    cfg: Config,
    info: InfoPdf,
    guion: Guion,
    sistema: str,
    clave: str,
    guardado: dict[str, Any],
    hechos: dict[str, Any],
) -> dict[str, Any]:
    """Portada, índice y cierre, de la caché o del modelo. Devuelve lo guardado, puesto al día."""
    marco = guardado.get("marco") if clave else None
    if marco:
        log.info("→ portada, índice y cierre · ya estaban hechos")
    else:
        log.info("→ portada, índice y cierre")
        marco = _cliente.llamar_modelo(
            cliente,
            cfg,
            sistema=sistema,
            contenido=[{"type": "text", "text": prompt_marco(cfg, guion, info)}],
            esquema=ESQUEMA_MARCO,
            etiqueta="marco",
        )
        if clave:
            guardado = {**guardado, "lotes": hechos, "marco": marco, "pdf": info.ruta.name}
            escribir_cache(clave, guardado)
    guion.titulo = normalizar_texto(marco.get("titulo")) or info.titulo_metadatos or info.ruta.stem
    guion.subtitulo = normalizar_texto(marco.get("subtitulo"))
    guion.indice = [normalizar_texto(x) for x in marco.get("indice") or [] if normalizar_texto(x)]
    guion.cierre_titulo = normalizar_texto(marco.get("cierre_titulo")) or "Para recordar"
    guion.cierre_puntos = [
        normalizar_texto(x) for x in marco.get("cierre_puntos") or [] if normalizar_texto(x)
    ]
    return guardado


def _poner_preguntas(
    cliente: Any,
    cfg: Config,
    guion: Guion,
    clave: str,
    guardado: dict[str, Any],
) -> dict[str, Any]:
    """Las preguntas de repaso, de la caché o del modelo. Devuelve lo guardado, puesto al día."""
    comprobar_cancelacion(cfg)
    crudas = guardado.get("preguntas") if clave else None
    if crudas:
        log.info("→ preguntas de repaso · ya estaban hechas")
        guion.preguntas = convertir_preguntas(crudas)
    else:
        log.info("→ preguntas de repaso")
        guion.preguntas = generar_preguntas(cliente, cfg, guion)
        if clave and guion.preguntas:
            guardado = {
                **guardado,
                "preguntas": guion_a_json(guion).get("preguntas", []),
            }
            escribir_cache(clave, guardado)
    if guion.preguntas and cfg.preguntas_destino in ("diapositivas", "ambos"):
        guion.diapositivas.extend(preguntas_a_diapositivas(guion.preguntas))
    return guardado
