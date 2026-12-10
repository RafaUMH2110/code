"""
Módulo `cliente` del motor de PDF2PPTXGraph.
"""

from __future__ import annotations

import json
import random
import time
from typing import Any
from typing import Final
from typing import cast

from .terceros import (  # noqa: F401
    anthropic,
)

from . import configuracion as _configuracion
from .claves import (
    elegir_clave,
)
from .configuracion import (
    MAX_TOKENS_TECHO,
    PARAMETROS_LEGADO,
    REINTENTOS,
    TIEMPO_ESPERA_API,
    VARIABLE_CLAVE,
    log,
)
from .datos import (
    Config,
    ErrorDeUso,
    comprobar_cancelacion,
)

def crear_cliente(clave: str = "") -> anthropic.Anthropic:
    """
    Cliente de la API, con la clave elegida y un mensaje claro si no hay ninguna.

    `clave` puede ser el nombre de una de las disponibles (`--clave UMH`), la
    clave entera, o quedar vacío para usar la primera (ver `elegir_clave`).
    """
    elegida = elegir_clave(clave)
    log.debug("Clave de API: %s", elegida.descripcion)
    # El SDK reintenta por su cuenta; lo desactivamos para controlar nosotros la
    # espera y los mensajes (ver llamar_modelo).
    return anthropic.Anthropic(api_key=elegida.valor, timeout=TIEMPO_ESPERA_API, max_retries=0)


def es_transitorio(exc: Exception) -> bool:
    """¿Merece la pena reintentar este error?"""
    if isinstance(
        exc,
        (
            anthropic.RateLimitError,
            anthropic.APIConnectionError,
            anthropic.APITimeoutError,
            anthropic.InternalServerError,
        ),
    ):
        return True
    if isinstance(exc, anthropic.APIStatusError):
        return exc.status_code in {408, 409, 429, 500, 502, 503, 504, 529}
    return False


def explicar_error(exc: Exception, cfg: Config) -> str:
    """Traduce un error de la API a algo que se pueda leer y arreglar."""
    if isinstance(exc, anthropic.AuthenticationError):
        # Solo el nombre: `cfg.clave` puede traer la clave entera (la app).
        try:
            cual = elegir_clave(cfg.clave).nombre
        except ErrorDeUso:
            cual = VARIABLE_CLAVE
        return f"La clave de API no es válida o ha sido revocada (revisa «{cual}»)."
    if isinstance(exc, anthropic.PermissionDeniedError):
        return "La cuenta no tiene permiso para este modelo o esta operación."
    if isinstance(exc, anthropic.NotFoundError):
        return (
            f"El modelo «{cfg.modelo}» no existe o tu cuenta no tiene acceso.\n"
            "Consulta los modelos disponibles con: python pdf_a_pptx.py --listar-modelos"
        )
    if isinstance(exc, (anthropic.RequestTooLargeError, anthropic.ContentTooLargeError)):
        return (
            "La petición es demasiado grande. Baja --paginas-por-lote "
            f"(ahora {cfg.paginas_por_lote}) o usa --modo texto."
        )
    if isinstance(exc, anthropic.RateLimitError):
        return "Límite de peticiones de la cuenta alcanzado; espera un minuto y repite."
    if isinstance(exc, anthropic.APIStatusError) and exc.status_code == 402:
        return "Problema de saldo o cuota: carga crédito en la cuenta de Anthropic."
    if isinstance(exc, anthropic.APIConnectionError):
        return "No hay conexión con la API (revisa la red, el proxy o el cortafuegos)."
    return f"Error de la API: {exc}"


def _parametros_llamada(cfg: Config, max_tokens: int, esquema: dict[str, Any]) -> dict[str, Any]:
    """Construye los argumentos de messages.create, con sus avisos."""
    parametros: dict[str, Any] = {
        "model": cfg.modelo,
        "max_tokens": max_tokens,
        "output_config": {"format": {"type": "json_schema", "schema": esquema}},
    }
    if cfg.effort:
        parametros["output_config"]["effort"] = cfg.effort

    legado = {k: v for k, v in PARAMETROS_LEGADO.items() if v is not None}
    if legado:
        if cfg.es_modelo_legado:
            parametros.update(legado)
            if {"temperature", "top_p"} <= legado.keys():
                log.warning("⚠ No conviene fijar temperature y top_p a la vez.")
        else:
            log.warning(
                "⚠ %s no admite %s (se eliminaron en los modelos 5.x): los ignoro. "
                "Para ajustar el comportamiento usa --effort o el prompt.",
                cfg.modelo,
                ", ".join(sorted(legado)),
            )
    return parametros


def llamar_modelo(
    cliente: anthropic.Anthropic,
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
    max_tokens = cfg.max_tokens
    effort_activo = bool(cfg.effort)
    espera = _configuracion.ESPERA_BASE_SEGUNDOS

    for intento in range(1, REINTENTOS + 2):
        comprobar_cancelacion(cfg)
        parametros = _parametros_llamada(cfg, max_tokens, esquema)
        if not effort_activo:
            parametros["output_config"].pop("effort", None)
        try:
            log.debug("[%s] intento %d, max_tokens=%d", etiqueta, intento, max_tokens)
            respuesta = cliente.messages.create(
                system=[{"type": "text", "text": sistema, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": cast(Any, contenido)}],
                **parametros,
            )
        except anthropic.BadRequestError as exc:
            # Un modelo antiguo puede no admitir `effort`: lo quitamos y repetimos.
            if effort_activo and "effort" in str(exc).lower():
                log.warning("⚠ %s no admite --effort; continúo sin ese parámetro.", cfg.modelo)
                effort_activo = False
                continue
            raise ErrorDeUso(explicar_error(exc, cfg)) from exc
        except Exception as exc:  # noqa: BLE001 - se clasifica justo debajo
            if not es_transitorio(exc) or intento > REINTENTOS:
                raise ErrorDeUso(explicar_error(exc, cfg)) from exc
            pausa = espera * (1 + random.random() * 0.3)
            reintentar_en = getattr(getattr(exc, "response", None), "headers", {}) or {}
            with_header = reintentar_en.get("retry-after")
            if with_header and str(with_header).isdigit():
                pausa = max(pausa, float(with_header))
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

        cfg.contador.sumar(respuesta.usage)

        if respuesta.stop_reason == "refusal":
            raise ErrorDeUso(
                f"El modelo ha rechazado la petición en {etiqueta}. "
                "Revisa el contenido del PDF o prueba con otro modelo."
            )

        if respuesta.stop_reason == "max_tokens":
            # La respuesta viene cortada: el JSON no sirve. Subimos el tope.
            if max_tokens < MAX_TOKENS_TECHO:
                max_tokens = min(max_tokens * 2, MAX_TOKENS_TECHO)
                log.warning("⚠ %s: respuesta truncada; repito con max_tokens=%d.", etiqueta, max_tokens)
                continue
            raise ErrorDeUso(
                f"La respuesta de {etiqueta} se corta incluso con max_tokens={max_tokens}. "
                "Reduce --paginas-por-lote o --max-diapositivas."
            )

        texto = next((getattr(b, "text", "") for b in respuesta.content if getattr(b, "type", "") == "text"), "")
        if not texto.strip():
            raise ErrorDeUso(f"El modelo no ha devuelto contenido en {etiqueta}.")
        try:
            return json.loads(texto)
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
