"""
Módulo `lotes` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass
from dataclasses import field
from dataclasses import replace
from pathlib import Path
from typing import Any
from typing import Callable
from typing import Final
from typing import Sequence

from . import redaccion as _redaccion
from .cache import (
    clave_de_conversion,
    escribir_cache,
    leer_cache,
)
from .cliente import (
    adaptar_parametros,
    tiempo_de_espera,
)
from .cobertura import (
    ESQUEMA_LOTE,
    ESQUEMA_MARCO,
)
from .configuracion import (
    REINTENTOS,
    log,
)
from .contenido import (
    construir_contenido,
)
from .datos import (
    Cancelado,
    Config,
    ErrorDeUso,
    Guion,
    comprobar_cancelacion,
)
from .guion import (
    _repartir_contenido,
)
from .guion_json import (
    convertir_preguntas,
)
from .pdf_origen import (
    InfoPdf,
    analizar_pdf,
    bloques_del_pdf,
    bloques_en_paginas,
    decidir_modo,
    partir_en_lotes,
)
from .previsiones import (
    convertir_diapositivas,
    tope_de,
)
from .proveedor_comun import (
    Adaptador,
    EstadoLote,
)
from .proveedores import (
    adaptador_de,
    sdk_de,
)
from .redaccion import (
    ESQUEMA_PLAN,
    _cupo_del_tramo,
    limpiar_plan,
    prompt_lote,
    prompt_plan,
    tramos_del_plan,
)
from .repaso_preguntas import (
    ESQUEMA_PREGUNTAS,
    preguntas_a_diapositivas,
    prompt_preguntas,
)
from .repesca import (
    prompt_marco,
)
from .revision import (
    revisar_guion,
)
from .utiles import (
    normalizar_texto,
)

# ── Modo lote: la Batch API, a mitad de precio ───────────────────────────────
#
# Convertir una asignatura entera no suele correr prisa. La Batch API cobra la
# mitad a cambio de no responder al momento: se manda todo junto y se recoge
# cuando esté (casi siempre en menos de una hora; el tope son 24).
#
# El problema a resolver es que los lotes de un mismo PDF NO son independientes:
# a cada uno se le dicen los títulos ya generados para que no repita. Mandarlos
# todos a la vez perdería ese contexto. Se arregla por rondas: la ronda k manda
# el lote k de CADA PDF. Con diez PDF de cuatro lotes son cuatro envíos en vez
# de cuarenta llamadas, y ninguno pierde el contexto de los suyos.

ESPERA_LOTE: Final[float] = 20.0  # segundos entre consultas del estado


MAX_PETICIONES_ENVIO: Final[int] = 50_000  # el menor de los topes por envío (OpenAI)


def _peticion_de_lote(
    cfg: Config, identificador: str, sistema: str, contenido: list[dict[str, Any]], esquema: dict[str, Any]
) -> dict[str, Any]:
    """Una petición del envío, con los mismos parámetros que una llamada suelta."""
    cfg = adaptar_parametros(cfg)
    return adaptador_de(cfg.modelo).peticion_de_lote(cfg, identificador, sistema, contenido, esquema)


def enviar_ronda(
    cliente: Any,
    cfg: Config,
    peticiones: list[dict[str, Any]],
    etiqueta: str,
    progreso: Callable[[str], None] | None = None,
) -> dict[str, dict[str, Any]]:
    """
    Manda una ronda de peticiones y espera a que estén todas.

    Devuelve {custom_id: JSON de la respuesta}. Las que fallen no salen en el
    resultado: quien llama decide si eso es grave o no, que no es lo mismo un
    lote perdido en medio de un PDF que el de preguntas de repaso.
    """
    if not peticiones:
        return {}
    if len(peticiones) > MAX_PETICIONES_ENVIO:
        raise ErrorDeUso(
            f"Son {len(peticiones)} peticiones de golpe y el tope por envío es "
            f"{MAX_PETICIONES_ENVIO}. Convierte la carpeta por partes."
        )

    adaptador = adaptador_de(cfg.modelo)
    sdk = sdk_de(cliente, cfg, tiempo_de_espera(cfg))
    try:
        envios = adaptador.enviar_lote(sdk, cfg, peticiones)
    except ErrorDeUso:
        raise
    except Exception as exc:  # noqa: BLE001 - se explica con el proveedor que toca
        raise ErrorDeUso(adaptador.explicar(exc, cfg)) from exc
    log.info("→ %s · %d petición(es) enviadas (%s)", etiqueta, len(peticiones), ", ".join(envios))
    if progreso is not None:
        progreso(f"{etiqueta}: {len(peticiones)} enviadas, esperando…")

    resultados: dict[str, dict[str, Any]] = {}
    problemas = 0
    for posicion, envio in enumerate(envios):
        if not _esperar_envio(adaptador, sdk, cfg, envio, etiqueta, progreso):
            for pendiente in envios[posicion + 1:]:
                _cancelar(adaptador, sdk, pendiente)
            raise Cancelado("Envío por lotes cancelado.")
        for identificador, respuesta in adaptador.resultados_lote(sdk, envio):
            if respuesta.uso is not None:
                cfg.contador.sumar(respuesta.uso)
            if respuesta.fin != "ok":
                problemas += 1
                motivo = {
                    "truncada": "respuesta truncada (sube --max-tokens)",
                    "rechazada": "el modelo la ha rechazado",
                }.get(respuesta.fin, respuesta.detalle or "sin resultado")
                log.warning("   ⚠ %s: %s", identificador, motivo)
                continue
            try:
                resultados[identificador] = json.loads(respuesta.texto)
            except json.JSONDecodeError:
                problemas += 1
                log.warning("   ⚠ %s: la respuesta no es JSON válido", identificador)
        adaptador.limpiar_lote(sdk, envio)

    log.info("   %d de %d respuesta(s) aprovechables", len(resultados), len(peticiones))
    if problemas:
        log.warning(
            "   %d petición(es) de esta ronda no han salido; lo que dependiera de ellas "
            "quedará incompleto.",
            problemas,
        )
    return resultados


def _cancelar(adaptador: Adaptador, sdk: Any, envio: str) -> None:
    log.warning("Cancelando el envío %s…", envio)
    try:
        adaptador.cancelar_lote(sdk, envio)
    except Exception as exc:  # noqa: BLE001 - puede haber terminado ya
        log.debug("No he podido cancelar el envío: %s", exc, exc_info=True)


def _esperar_envio(
    adaptador: Adaptador,
    sdk: Any,
    cfg: Config,
    identificador: str,
    etiqueta: str,
    progreso: Callable[[str], None] | None,
) -> bool:
    """
    Espera a que el envío termine (True), o lo cancela si se pide parar (False).

    Se consulta cada ESPERA_LOTE segundos, pero la espera se trocea para que el
    botón de cancelar responda en el acto y no al cabo de veinte segundos.
    """
    fallos = 0
    while True:
        try:
            estado = adaptador.estado_lote(sdk, identificador)
            fallos = 0
        except Exception as exc:  # noqa: BLE001 - un corte de red no debe perder un envío ya pagado
            fallos += 1
            if not adaptador.es_transitorio(exc) or fallos > REINTENTOS:
                raise ErrorDeUso(
                    f"{adaptador.explicar(exc, cfg)}\nEl envío {identificador} sigue en el proveedor."
                ) from exc
            estado = EstadoLote(False)
        if estado.terminado:
            return True
        if estado.hechas is not None and progreso is not None:
            progreso(f"{etiqueta}: {estado.hechas} listas, {estado.en_curso} en curso…")

        esperado = 0.0
        while esperado < ESPERA_LOTE:
            if cfg.cancelado is not None and cfg.cancelado():
                _cancelar(adaptador, sdk, identificador)
                return False
            time.sleep(0.25)
            esperado += 0.25


@dataclass(slots=True)
class _EnCurso:
    """Lo que hay que ir arrastrando de cada PDF durante las rondas."""

    ruta: Path
    info: InfoPdf
    modo: str
    lotes: list[tuple[int, int]]
    cupo: int
    guion: Guion
    indice_bloques: list[tuple[str, int]]
    clave: str
    guardado: dict[str, Any]
    error: str = ""
    plan: list[dict[str, Any]] = field(default_factory=list)


def generar_guiones_por_lotes(
    cliente: Any,
    cfg: Config,
    rutas: Sequence[Path],
    progreso: Callable[[str], None] | None = None,
) -> dict[Path, Guion]:
    """
    Genera los guiones de varios PDF con la Batch API, por rondas.

    La ronda k manda el lote k de cada PDF, de modo que dentro de un PDF se
    conserva el contexto de los lotes anteriores —los títulos ya generados— y
    entre PDF se aprovecha el envío en grupo. Después van la ronda del marco y,
    si se piden, la de las preguntas.

    En modo lote NO se repescan las páginas que se queden sin diapositiva: haría
    falta otra ronda por PDF y la espera se dispararía. El aviso sigue saliendo.
    """
    enCurso = _preparar_trabajos(cfg, rutas)
    if not enCurso:
        return {}

    sistema = _redaccion.prompt_sistema(cfg)
    rondas = max(len(x.lotes) for x in enCurso)
    extras = ["portadas"] + (["preguntas"] if cfg.preguntas else [])
    log.info(
        "Modo lote: %d PDF · %d ronda(s) de contenido más la de %s · a mitad de precio.",
        len(enCurso),
        rondas,
        " y la de ".join(extras),
    )

    if cfg.planificar:
        _ronda_del_plan(cliente, cfg, enCurso, sistema, progreso)
    for k in range(rondas):
        _ronda_de_contenido(cliente, cfg, enCurso, sistema, k, rondas, progreso)
    _ronda_del_marco(cliente, cfg, enCurso, sistema, progreso)
    if cfg.preguntas:
        _ronda_de_preguntas(cliente, cfg, enCurso, sistema, progreso)
    return _cerrar_guiones(cfg, enCurso)


def _preparar_trabajos(cfg: Config, rutas: Sequence[Path]) -> list[_EnCurso]:
    """Analiza cada PDF y deja listo su trabajo; un PDF ilegible se salta con un aviso."""
    enCurso: list[_EnCurso] = []
    for ruta in rutas:
        suyo = replace(cfg, pdf=ruta)
        try:
            info = analizar_pdf(ruta, cfg.contrasena)
            modo = decidir_modo(info, cfg.modo)
            lotes = partir_en_lotes(info.paginas, cfg.paginas_por_lote, cfg.paginas)
            clave = clave_de_conversion(suyo, info, modo) if cfg.cache else ""
            enCurso.append(
                _EnCurso(
                    ruta=ruta,
                    info=info,
                    modo=modo,
                    lotes=lotes,
                    cupo=max(2, math.ceil(tope_de(suyo) / len(lotes))),
                    guion=Guion(origen=ruta.name),
                    indice_bloques=bloques_del_pdf(ruta, cfg.contrasena) if cfg.bloques else [],
                    clave=clave,
                    guardado=leer_cache(clave) if clave else {},
                )
            )
        except Exception as exc:  # noqa: BLE001 - un PDF ilegible no para el envío
            log.warning("⚠ %s: %s", ruta.name, exc)
    return enCurso


def _ronda_del_plan(
    cliente: Any,
    cfg: Config,
    enCurso: list[_EnCurso],
    sistema: str,
    progreso: Callable[[str], None] | None,
) -> None:
    """El plan de cada PDF, antes de la primera ronda de contenido."""
    comprobar_cancelacion(cfg)
    peticiones: list[dict[str, Any]] = []
    quienes: dict[str, tuple[_EnCurso, int, int]] = {}
    for numero, trabajo in enumerate(enCurso):
        if trabajo.guardado.get("plan"):
            trabajo.plan = trabajo.guardado["plan"]
            continue
        suyo = replace(cfg, pdf=trabajo.ruta)
        for t, (desde, hasta) in enumerate(tramos_del_plan(trabajo.lotes)):
            identificador = f"a{t}p{numero}"
            encargo = prompt_plan(
                cfg, desde, hasta, trabajo.info.paginas, _cupo_del_tramo(cfg, desde, hasta, trabajo.lotes)
            )
            contenido = construir_contenido(suyo, trabajo.modo, desde, hasta, encargo)
            peticiones.append(_peticion_de_lote(cfg, identificador, sistema, contenido, ESQUEMA_PLAN))
            quienes[identificador] = (trabajo, desde, hasta)
    respuestas = enviar_ronda(cliente, cfg, peticiones, "planes", progreso)
    for identificador, (trabajo, desde, hasta) in quienes.items():
        datos = respuestas.get(identificador)
        if datos is not None:
            trabajo.plan += limpiar_plan(datos.get("plan"), desde, hasta)
    for trabajo in enCurso:
        if trabajo.clave and trabajo.plan:
            trabajo.guardado = {**trabajo.guardado, "plan": trabajo.plan, "pdf": trabajo.ruta.name}
            escribir_cache(trabajo.clave, trabajo.guardado)


def _ronda_de_contenido(
    cliente: Any,
    cfg: Config,
    enCurso: list[_EnCurso],
    sistema: str,
    k: int,
    rondas: int,
    progreso: Callable[[str], None] | None,
) -> None:
    """La ronda k: el lote k de cada PDF que todavía lo necesite."""
    comprobar_cancelacion(cfg)
    peticiones: list[dict[str, Any]] = []
    quienes: dict[str, _EnCurso] = {}
    for numero, trabajo in enumerate(enCurso):
        if k >= len(trabajo.lotes) or trabajo.error:
            continue
        if len(trabajo.guion.diapositivas) >= tope_de(replace(cfg, pdf=trabajo.ruta)):
            continue
        desde, hasta = trabajo.lotes[k]
        apartado = f"{desde}-{hasta}"
        hechos = trabajo.guardado.get("lotes") or {}
        if apartado in hechos:
            _aplicar_lote(trabajo, hechos[apartado])
            continue
        identificador = f"l{k}p{numero}"
        instrucciones = prompt_lote(
            cfg,
            desde,
            hasta,
            trabajo.info.paginas,
            trabajo.cupo,
            [d.titulo for d in trabajo.guion.diapositivas],
            bloques_en_paginas(cfg.bloques, trabajo.indice_bloques, desde, hasta)
            if cfg.bloques
            else (),
            trabajo.plan,
        )
        suyo = replace(cfg, pdf=trabajo.ruta)
        contenido = construir_contenido(suyo, trabajo.modo, desde, hasta, instrucciones)
        peticiones.append(
            _peticion_de_lote(cfg, identificador, sistema, contenido, ESQUEMA_LOTE)
        )
        quienes[identificador] = trabajo

    respuestas = enviar_ronda(
        cliente, cfg, peticiones, f"ronda {k + 1}/{rondas}", progreso
    )
    for identificador, trabajo in quienes.items():
        datos = respuestas.get(identificador)
        if datos is None:
            continue
        _aplicar_lote(trabajo, datos)
        if trabajo.clave:
            desde, hasta = trabajo.lotes[k]
            hechos = dict(trabajo.guardado.get("lotes") or {})
            hechos[f"{desde}-{hasta}"] = datos
            trabajo.guardado = {**trabajo.guardado, "lotes": hechos, "pdf": trabajo.ruta.name}
            escribir_cache(trabajo.clave, trabajo.guardado)


def _ronda_del_marco(
    cliente: Any,
    cfg: Config,
    enCurso: list[_EnCurso],
    sistema: str,
    progreso: Callable[[str], None] | None,
) -> None:
    """Portadas, índices y cierres: se parte lo largo, se marcan las secciones y se pide el marco."""
    comprobar_cancelacion(cfg)
    for trabajo in enCurso:
        _repartir_contenido(replace(cfg, pdf=trabajo.ruta), trabajo.guion, trabajo.lotes)

    peticiones = []
    quienes = {}
    for numero, trabajo in enumerate(enCurso):
        guardado_marco = trabajo.guardado.get("marco") if trabajo.clave else None
        if guardado_marco:
            _aplicar_marco(trabajo, guardado_marco)
            continue
        identificador = f"m{numero}"
        suyo = replace(cfg, pdf=trabajo.ruta)
        peticiones.append(
            _peticion_de_lote(
                cfg,
                identificador,
                sistema,
                [{"type": "text", "text": prompt_marco(suyo, trabajo.guion, trabajo.info)}],
                ESQUEMA_MARCO,
            )
        )
        quienes[identificador] = trabajo
    respuestas = enviar_ronda(cliente, cfg, peticiones, "portadas e índices", progreso)
    for identificador, trabajo in quienes.items():
        datos = respuestas.get(identificador)
        if datos is None:
            continue
        _aplicar_marco(trabajo, datos)
        if trabajo.clave:
            trabajo.guardado = {**trabajo.guardado, "marco": datos}
            escribir_cache(trabajo.clave, trabajo.guardado)


def _ronda_de_preguntas(
    cliente: Any,
    cfg: Config,
    enCurso: list[_EnCurso],
    sistema: str,
    progreso: Callable[[str], None] | None,
) -> None:
    """Las preguntas de repaso de cada PDF, en una sola ronda."""
    comprobar_cancelacion(cfg)
    peticiones = []
    quienes = {}
    for numero, trabajo in enumerate(enCurso):
        crudas = trabajo.guardado.get("preguntas") if trabajo.clave else None
        if crudas:
            trabajo.guion.preguntas = convertir_preguntas(crudas)
            continue
        identificador = f"q{numero}"
        peticiones.append(
            _peticion_de_lote(
                cfg,
                identificador,
                sistema,
                [
                    {
                        "type": "text",
                        "text": prompt_preguntas(cfg, trabajo.guion, cfg.preguntas),
                    }
                ],
                ESQUEMA_PREGUNTAS,
            )
        )
        quienes[identificador] = trabajo
    respuestas = enviar_ronda(cliente, cfg, peticiones, "preguntas de repaso", progreso)
    for identificador, trabajo in quienes.items():
        datos = respuestas.get(identificador)
        if datos is None:
            continue
        trabajo.guion.preguntas = convertir_preguntas(datos.get("preguntas"))
        if trabajo.clave:
            trabajo.guardado = {**trabajo.guardado, "preguntas": datos.get("preguntas", [])}
            escribir_cache(trabajo.clave, trabajo.guardado)


def _cerrar_guiones(cfg: Config, enCurso: list[_EnCurso]) -> dict[Path, Guion]:
    """Las preguntas a diapositivas, si se piden, y los avisos de cada guion."""
    guiones: dict[Path, Guion] = {}
    for trabajo in enCurso:
        if trabajo.guion.preguntas and cfg.preguntas_destino in ("diapositivas", "ambos"):
            trabajo.guion.diapositivas.extend(preguntas_a_diapositivas(trabajo.guion.preguntas))
        suyo = replace(cfg, pdf=trabajo.ruta)
        revisar_guion(trabajo.guion, suyo, trabajo.info, trabajo.lotes)
        guiones[trabajo.ruta] = trabajo.guion
    return guiones


def _aplicar_lote(trabajo: _EnCurso, datos: dict[str, Any]) -> None:
    """Añade al guion las diapositivas que ha devuelto un lote."""
    trabajo.guion.diapositivas.extend(convertir_diapositivas(datos.get("diapositivas")))


def _aplicar_marco(trabajo: _EnCurso, marco: dict[str, Any]) -> None:
    """Pone portada, índice y cierre en el guion."""
    guion, info = trabajo.guion, trabajo.info
    guion.titulo = normalizar_texto(marco.get("titulo")) or info.titulo_metadatos or info.ruta.stem
    guion.subtitulo = normalizar_texto(marco.get("subtitulo"))
    guion.indice = [normalizar_texto(x) for x in marco.get("indice") or [] if normalizar_texto(x)]
    guion.cierre_titulo = normalizar_texto(marco.get("cierre_titulo")) or "Para recordar"
    guion.cierre_puntos = [
        normalizar_texto(x) for x in marco.get("cierre_puntos") or [] if normalizar_texto(x)
    ]
