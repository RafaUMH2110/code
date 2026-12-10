"""
Módulo `cliente` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import json
import random
import time
from dataclasses import replace
from typing import Any
from typing import Final

from . import configuracion as _configuracion
from .catalogo import (
    DESCUENTO_FLEX,
    DETALLES_PDF,
    GOOGLE,
    OPENAI,
    admite_flex,
    ajustar_esfuerzo,
    proveedor_de,
)
from .configuracion import (
    MAX_TOKENS_TECHO,
    MODELO,
    REINTENTOS,
    TIEMPO_ESPERA_API,
    TIEMPO_ESPERA_LARGA,
    log,
)
from .datos import (
    Config,
    ErrorDeUso,
    comprobar_cancelacion,
)
from .proveedores import (
    Cliente,
    adaptador_de,
    proveedor_obligatorio,
    sdk_de,
)

def crear_cliente(clave: str = "", modelo: str = "") -> Cliente:
    """
    Cliente de la API, con la clave elegida y un mensaje claro si no hay ninguna.

    `clave` puede ser el nombre de una de las disponibles (`--clave UMH`), la
    clave entera, o quedar vacío para usar la preferida del proveedor de
    `modelo` (ver `elegir_clave`).
    """
    proveedor = proveedor_obligatorio(modelo or MODELO)
    cliente = Cliente(clave, proveedor)
    cliente.sdk(proveedor, TIEMPO_ESPERA_API)  # si falta la clave, que se sepa ya
    return cliente


def es_transitorio(exc: Exception, modelo: str = "") -> bool:
    """¿Merece la pena reintentar este error?"""
    return adaptador_de(modelo or MODELO).es_transitorio(exc)


def explicar_error(exc: Exception, cfg: Config) -> str:
    """Traduce un error de la API a algo que se pueda leer y arreglar."""
    return adaptador_de(cfg.modelo).explicar(exc, cfg)


def tiempo_de_espera(cfg: Config) -> float:
    """Lo que se espera una respuesta: «flex» y los Gemini grandes tardan más."""
    if cfg.servicio == "flex" or proveedor_de(cfg.modelo) == GOOGLE:
        return TIEMPO_ESPERA_LARGA
    return TIEMPO_ESPERA_API


def adaptar_parametros(cfg: Config) -> Config:
    """
    La Config con los parámetros que el modelo admite, avisando de lo que cambia.

    Se aplica a cada llamada, pero cada aviso sale una sola vez.
    """
    cambios: dict[str, Any] = {}
    proveedor = proveedor_de(cfg.modelo)
    if cfg.effort:
        esfuerzo = ajustar_esfuerzo(cfg.modelo, cfg.effort)
        if esfuerzo != cfg.effort:
            _avisar_una_vez(f"{cfg.modelo} no tiene el esfuerzo «{cfg.effort}»: uso «{esfuerzo}».")
            cambios["effort"] = esfuerzo
    if cfg.detalle_pdf != "auto" and cfg.detalle_pdf not in DETALLES_PDF.get(proveedor or "", ()):
        _avisar_una_vez(f"{cfg.modelo} no admite el detalle de PDF «{cfg.detalle_pdf}»: queda en automático.")
        cambios["detalle_pdf"] = "auto"
    if cfg.verbosidad != "auto" and proveedor != OPENAI:
        _avisar_una_vez("La extensión (verbosity) solo existe en OpenAI: se ignora.")
        cambios["verbosidad"] = "auto"
    if cfg.modo_pro and proveedor != OPENAI:
        _avisar_una_vez("El modo pro solo existe en OpenAI: se ignora.")
        cambios["modo_pro"] = False
    if cfg.servicio == "flex" and not admite_flex(cfg.modelo):
        _avisar_una_vez(f"{cfg.modelo} no admite el nivel flex: se pide en nivel estándar.")
        cambios["servicio"] = "estandar"
    return replace(cfg, **cambios) if cambios else cfg


_avisados: set[str] = set()


def _avisar_una_vez(texto: str) -> None:
    if texto not in _avisados:
        _avisados.add(texto)
        log.warning("⚠ %s", texto)


def llamar_modelo(
    cliente: Any,
    cfg: Config,
    *,
    sistema: str,
    contenido: list[dict[str, Any]],
    esquema: dict[str, Any],
    etiqueta: str,
) -> dict[str, Any]:
    """
    Una llamada a la API con salida estructurada, reintentos y control de truncado.

    Devuelve el JSON ya convertido a diccionario. Lanza ErrorDeUso con un mensaje
    comprensible si el fallo no tiene arreglo automático.
    """
    cfg = adaptar_parametros(cfg)
    adaptador = adaptador_de(cfg.modelo)
    sdk = sdk_de(cliente, cfg, tiempo_de_espera(cfg))
    max_tokens = cfg.max_tokens
    omitir: set[str] = set()  # opcionales que este modelo ha rechazado
    espera = _configuracion.ESPERA_BASE_SEGUNDOS

    for intento in range(1, REINTENTOS + 2):
        comprobar_cancelacion(cfg)
        peticion = adaptador.peticion(cfg, sistema, contenido, esquema, max_tokens, omitir)
        try:
            log.debug("[%s] intento %d, max_tokens=%d", etiqueta, intento, max_tokens)
            respuesta = adaptador.pedir(sdk, peticion)
        except ErrorDeUso:
            raise
        except Exception as exc:  # noqa: BLE001 - se clasifica justo debajo
            rechazado = adaptador.parametro_rechazado(exc, peticion)
            if rechazado is not None:
                nombre, como_se_llama = rechazado
                log.warning("⚠ %s no admite %s; continúo sin ese parámetro.", cfg.modelo, como_se_llama)
                omitir.add(nombre)
                continue
            if not adaptador.es_transitorio(exc) or intento > REINTENTOS:
                raise ErrorDeUso(adaptador.explicar(exc, cfg)) from exc
            pausa = max(espera * (1 + random.random() * 0.3), adaptador.espera_sugerida(exc) or 0.0)
            log.warning(
                "⚠ %s · reintento %d/%d en %.0f s (%s)",
                etiqueta,
                intento,
                REINTENTOS,
                pausa,
                type(exc).__name__,
            )
            # En trozos cortos para que «Cancelar» responda durante la espera.
            esperado = 0.0
            while esperado < pausa:
                comprobar_cancelacion(cfg)
                time.sleep(min(0.25, pausa - esperado))
                esperado += 0.25
            espera *= 2
            continue

        # Con «flex» se paga la mitad; si hubo que quitarlo, se cuenta la tarifa entera.
        cfg.contador.descuento = DESCUENTO_FLEX if adaptador.usa_flex(peticion) else 1.0
        cfg.contador.sumar(respuesta.uso)

        if respuesta.fin == "rechazada":
            raise ErrorDeUso(
                f"El modelo ha rechazado la petición en {etiqueta}. "
                "Revisa el contenido del PDF o prueba con otro modelo."
            )

        if respuesta.fin == "truncada":
            # La respuesta viene cortada: el JSON no sirve. Subimos el tope.
            if max_tokens < MAX_TOKENS_TECHO:
                max_tokens = min(max_tokens * 2, MAX_TOKENS_TECHO)
                log.warning("⚠ %s: respuesta truncada; repito con max_tokens=%d.", etiqueta, max_tokens)
                continue
            raise ErrorDeUso(
                f"La respuesta de {etiqueta} se corta incluso con max_tokens={max_tokens}. "
                "Reduce --paginas-por-lote o --max-diapositivas."
            )

        if respuesta.fin == "fallida":
            raise ErrorDeUso(f"La API no ha podido completar {etiqueta}: {respuesta.detalle}")

        if not respuesta.texto.strip():
            raise ErrorDeUso(f"El modelo no ha devuelto contenido en {etiqueta}.")
        try:
            return json.loads(respuesta.texto)
        except json.JSONDecodeError as exc:
            raise ErrorDeUso(
                f"La respuesta de {etiqueta} no es JSON válido pese al esquema: {exc}"
            ) from exc

    raise ErrorDeUso(f"No he podido completar {etiqueta} tras {REINTENTOS} reintentos.")


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 5 bis. CUÁNTO VA A COSTAR (ESTIMACIÓN, SIN LLAMAR A LA API)              ║
# ╚═══════════════════════════════════════════════════════════════════════════╝
#
# El coste real solo se sabe cuando ya se ha gastado. Esto da una cifra antes,
# a partir de lo que ya conocemos del PDF: páginas, texto extraíble, lotes y
# cupo de diapositivas. No se llama a la API ni se lee el PDF entero: es
# aritmética sobre `InfoPdf`, así que se puede recalcular en cada tecla.
#
# Es una estimación y se presenta como tal. Lo que más la desvía:
#   · cuánto texto cabe de verdad en cada página (se usa la media muestreada);
#   · lo que el modelo decide escribir, que puede quedarse corto o llenar el cupo;
#   · los reintentos, que no se cuentan.

# Caracteres por token en español corriente. El inglés anda por 4; el español,
# con más tildes y palabras largas, baja a algo menos.
CARACTERES_POR_TOKEN: Final[float] = 3.6


# Lo que ocupa el andamiaje de cada llamada: prompt de sistema, instrucciones
# del lote, esquema de salida y títulos ya generados.
TOKENS_ANDAMIAJE: Final[int] = 1_100


# En modo «documento» cada página viaja además como imagen. Una A4 a la
# resolución que acepta la API ronda esto; el texto de la página se suma aparte.
TOKENS_IMAGEN_PAGINA: Final[int] = 1_600


# Lo que ocupa una diapositiva en el JSON de respuesta: título, subtítulo,
# cuatro puntos, remate y notas, con sus comillas y sus llaves.
TOKENS_POR_DIAPOSITIVA: Final[int] = 260


# Lo que ocupa cada línea del plan, cuando se pide.
TOKENS_POR_LINEA_DE_PLAN: Final[int] = 80


# La estimación se enseña como horquilla: esto de menos y esto de más.
HORQUILLA: Final[tuple[float, float]] = (0.70, 1.40)
