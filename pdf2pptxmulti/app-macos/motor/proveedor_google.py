"""
Google · Gemini API (paquete `google-genai`).

Se usan dos formatos de petición, porque Google tiene dos API:

**Llamada suelta — Interactions API** (`client.interactions.create`), la que
Google recomienda:

  · `system_instruction`: el prompt de sistema, como texto.
  · `input`: bloques `document` (PDF en base64, con `resolution`), `image` y `text`.
  · `response_format`: {"type": "text", "mime_type": "application/json", "schema": …}.
  · `generation_config.thinking_level`: minimal … xhigh según el modelo.
  · `generation_config.max_output_tokens`: tope de salida (como mucho 65.536).
  · `store=False`: si no se dice, Google guarda cada interacción.
  · `service_tier="flex"`: mitad de precio y sin prisa.
  · Gemini 4 no admite `temperature`, `top_p` ni `top_k`. La caché es
    automática: no hay nada que marcar ni se cobra por escribirla.

**Envío por lotes — Batch API**, que solo admite el formato `generateContent`:
un JSONL con {"key": …, "request": {contents, system_instruction,
generation_config}}, subido con la Files API.
"""

from __future__ import annotations

import io
import json
from collections.abc import Iterator
from typing import Any
from typing import Final
from typing import cast

from .catalogo import (
    DETALLES_PDF,
    TOPE_SALIDA_GOOGLE,
    admite_flex,
)
from .configuracion import (
    log,
)
from .datos import (
    Config,
    ErrorDeUso,
)
from .proveedor_comun import (
    CODIGOS_TRANSITORIOS,
    Adaptador,
    EstadoLote,
    Respuesta,
    Uso,
    dato,
    falta_paquete,
)

_ESTADOS_FINALES: Final[tuple[str, ...]] = (
    "JOB_STATE_SUCCEEDED",
    "JOB_STATE_PARTIALLY_SUCCEEDED",
    "JOB_STATE_FAILED",
    "JOB_STATE_CANCELLED",
    "JOB_STATE_EXPIRED",
)
# Motivos de parada de generateContent que son una negativa, no un fallo técnico.
_NEGATIVAS: Final[tuple[str, ...]] = ("SAFETY", "RECITATION", "PROHIBITED", "BLOCKLIST", "SPII")


def _sdk() -> Any:
    try:
        from google import genai
    except ImportError as exc:
        raise falta_paquete("Google", "google-genai") from exc
    return genai


def _codigo(exc: Exception) -> int | None:
    """El código HTTP: cada una de las dos API del SDK lo llama de una manera."""
    for nombre in ("status_code", "code"):
        valor = getattr(exc, nombre, None)
        if isinstance(valor, int):
            return valor
    return None


def _sin_conexion(exc: Exception) -> bool:
    nombres = [clase.__name__ for clase in type(exc).__mro__]
    return any(
        trozo in nombre
        for nombre in nombres
        for trozo in ("APIConnectionError", "APITimeoutError", "ConnectError", "TimeoutException",
                      "TransportError", "NoResponseError", "ConnectionError")
    )


class AdaptadorGoogle(Adaptador):
    id = "google"

    def __init__(self) -> None:
        self._subidos: dict[str, str] = {}  # envío → fichero que se subió para él

    def crear_sdk(self, clave: str, *, espera: float, reintentos: int) -> Any:
        genai = _sdk()
        opciones = genai.types.HttpOptions(
            timeout=int(espera * 1000),  # este SDK cuenta en milisegundos
            retry_options=genai.types.HttpRetryOptions(attempts=reintentos + 1),
        )
        # `vertexai=False`: la clave es de la Gemini API, aunque el entorno diga otra cosa.
        return genai.Client(api_key=clave, vertexai=False, http_options=opciones)

    # ── Llamada suelta (Interactions) ───────────────────────────────────────

    def _bloque(self, cfg: Config, bloque: dict[str, Any], omitir: set[str]) -> dict[str, Any]:
        tipo = bloque.get("type")
        if tipo == "text":
            return {"type": "text", "text": bloque["text"]}
        fuente = bloque["source"]
        parte: dict[str, Any] = {"type": tipo, "data": fuente["data"], "mime_type": fuente["media_type"]}
        if (
            tipo == "document" and cfg.detalle_pdf != "auto"
            and cfg.detalle_pdf in DETALLES_PDF[self.id] and "detalle" not in omitir
        ):
            parte["resolution"] = cfg.detalle_pdf
        return parte

    def peticion(
        self, cfg: Config, sistema: str, contenido: list[dict[str, Any]], esquema: dict[str, Any],
        max_tokens: int, omitir: set[str],
    ) -> dict[str, Any]:
        generacion: dict[str, Any] = {"max_output_tokens": min(max_tokens, TOPE_SALIDA_GOOGLE)}
        if cfg.effort and "effort" not in omitir:
            generacion["thinking_level"] = cfg.effort
        peticion: dict[str, Any] = {
            "model": cfg.modelo,
            "system_instruction": sistema,
            "input": [self._bloque(cfg, b, omitir) for b in contenido],
            "generation_config": generacion,
            "response_format": {"type": "text", "mime_type": "application/json", "schema": esquema},
            "store": False,
        }
        if cfg.servicio == "flex" and admite_flex(cfg.modelo) and "flex" not in omitir:
            peticion["service_tier"] = "flex"
        return peticion

    def pedir(self, sdk: Any, peticion: dict[str, Any]) -> Respuesta:
        return self.leer_interaccion(sdk.interactions.create(**cast(Any, peticion)))

    @staticmethod
    def leer_interaccion(interaccion: Any) -> Respuesta:
        uso_api = dato(interaccion, "usage")
        leida = dato(uso_api, "total_cached_tokens", 0)
        uso = Uso(
            input_tokens=max(0, dato(uso_api, "total_input_tokens", 0) - leida),
            # El razonamiento se cuenta aparte, pero se cobra como salida.
            output_tokens=dato(uso_api, "total_output_tokens", 0) + dato(uso_api, "total_thought_tokens", 0),
            cache_read_input_tokens=leida,
        )
        textos = [
            dato(parte, "text", "")
            for paso in dato(interaccion, "steps", [])
            if dato(paso, "type") == "model_output"
            for parte in dato(paso, "content", [])
            if dato(parte, "type") == "text"
        ]
        texto = "".join(textos) or dato(interaccion, "output_text", "")

        estado = str(dato(interaccion, "status", "completed"))
        if estado == "completed":
            return Respuesta(texto=texto, uso=uso)
        motivo = "; ".join(str(dato(e, "message", "")) for e in dato(interaccion, "errors", [])) or estado
        if any(n in motivo.upper() for n in _NEGATIVAS):
            return Respuesta(fin="rechazada", uso=uso, detalle=motivo)
        fin = "truncada" if estado in ("incomplete", "budget_exceeded") else "fallida"
        return Respuesta(texto=texto, fin=fin, uso=uso, detalle=motivo)

    # ── Errores ─────────────────────────────────────────────────────────────

    def parametro_rechazado(self, exc: Exception, peticion: dict[str, Any]) -> tuple[str, str] | None:
        if _codigo(exc) != 400:
            return None
        mensaje = str(exc).lower()
        con_detalle = any("resolution" in b for b in peticion.get("input", []))
        candidatos = (
            ("effort", "el nivel de razonamiento", "thinking_level" in peticion.get("generation_config", {}),
             ("thinking_level", "thinking level", "thinkinglevel")),
            ("flex", "el nivel flex", "service_tier" in peticion, ("service_tier", "service tier", "flex")),
            ("detalle", "la resolución del PDF", con_detalle, ("resolution",)),
        )
        for nombre, como_se_llama, enviado, pistas in candidatos:
            if enviado and any(pista in mensaje for pista in pistas):
                return nombre, como_se_llama
        return None

    def es_transitorio(self, exc: Exception) -> bool:
        codigo = _codigo(exc)
        if codigo is not None:
            return codigo in CODIGOS_TRANSITORIOS
        return _sin_conexion(exc)

    def explicar(self, exc: Exception, cfg: Config) -> str:
        codigo = _codigo(exc)
        mensaje = str(exc)
        if codigo == 401 or "API_KEY_INVALID" in mensaje or "API key not valid" in mensaje:
            return "La clave de API de Google no es válida o ha sido revocada (revisa GEMINI_API_KEY)."
        if codigo == 403:
            return "La cuenta de Google no tiene permiso para este modelo o esta operación."
        if codigo == 404:
            return (
                f"El modelo «{cfg.modelo}» no existe o tu cuenta de Google no tiene acceso.\n"
                "Consulta los modelos disponibles con: python pdf_a_pptx.py --listar-modelos"
            )
        if codigo == 413:
            return (
                "La petición es demasiado grande. Baja --paginas-por-lote "
                f"(ahora {cfg.paginas_por_lote}) o usa --modo texto."
            )
        if codigo == 429:
            return (
                "Límite o cuota de la cuenta de Google alcanzado (la capa gratuita es pequeña): "
                "espera un rato o activa la facturación."
            )
        if codigo is None and _sin_conexion(exc):
            return "No hay conexión con la API de Google (revisa la red, el proxy o el cortafuegos)."
        return f"Error de la API de Google: {mensaje}"

    # ── Modelos ─────────────────────────────────────────────────────────────

    def listar_modelos(self, sdk: Any) -> list[tuple[str, str, int | None]]:
        modelos = []
        for ficha in sdk.models.list():
            nombre = str(ficha.name or "").removeprefix("models/")
            if nombre.startswith("gemini"):
                modelos.append((nombre, str(ficha.display_name or ""), ficha.output_token_limit))
        return modelos

    # ── Lotes (formato generateContent) ─────────────────────────────────────

    def _parte_de_lote(self, bloque: dict[str, Any]) -> dict[str, Any]:
        if bloque.get("type") == "text":
            return {"text": bloque["text"]}
        fuente = bloque["source"]
        return {"inline_data": {"mime_type": fuente["media_type"], "data": fuente["data"]}}

    def peticion_de_lote(
        self, cfg: Config, identificador: str, sistema: str, contenido: list[dict[str, Any]],
        esquema: dict[str, Any],
    ) -> dict[str, Any]:
        generacion: dict[str, Any] = {
            "max_output_tokens": cfg.max_tokens,
            "response_mime_type": "application/json",
            "response_json_schema": esquema,
        }
        if cfg.effort:
            generacion["thinking_config"] = {"thinking_level": cfg.effort.upper()}  # aquí, en mayúsculas
        if cfg.detalle_pdf != "auto" and cfg.detalle_pdf in DETALLES_PDF[self.id]:
            generacion["media_resolution"] = f"MEDIA_RESOLUTION_{cfg.detalle_pdf.upper()}"
        return {
            "key": identificador,
            "request": {
                "contents": [{"role": "user", "parts": [self._parte_de_lote(b) for b in contenido]}],
                "system_instruction": {"parts": [{"text": sistema}]},
                "generation_config": generacion,
            },
        }

    def enviar_lote(self, sdk: Any, cfg: Config, peticiones: list[dict[str, Any]]) -> list[str]:
        lineas = "".join(json.dumps(p, ensure_ascii=False) + "\n" for p in peticiones)
        fichero = sdk.files.upload(
            file=io.BytesIO(lineas.encode("utf-8")),
            config={"display_name": "pdf2pptxmulti", "mime_type": "jsonl"},
        )
        envio = sdk.batches.create(model=cfg.modelo, src=fichero.name, config={"display_name": "pdf2pptxmulti"})
        self._subidos[str(envio.name)] = str(fichero.name)
        return [str(envio.name)]

    @staticmethod
    def _estado(envio: Any) -> str:
        return str(getattr(envio.state, "name", envio.state) or "")

    def estado_lote(self, sdk: Any, envio: str) -> EstadoLote:
        return EstadoLote(self._estado(sdk.batches.get(name=envio)) in _ESTADOS_FINALES)

    def resultados_lote(self, sdk: Any, envio: str) -> Iterator[tuple[str, Respuesta]]:
        trabajo = sdk.batches.get(name=envio)
        estado = self._estado(trabajo)
        destino = getattr(trabajo, "dest", None)
        fichero = getattr(destino, "file_name", None)
        if not fichero:
            motivo = str(dato(getattr(trabajo, "error", None), "message", "") or estado)
            raise ErrorDeUso(f"El envío por lotes de Google no ha dado resultados: {motivo}")
        for linea in sdk.files.download(file=fichero).decode("utf-8").splitlines():
            if not linea.strip():
                continue
            fila = json.loads(linea)
            clave = str(fila.get("key") or dato(fila.get("metadata"), "key", ""))
            if fila.get("response"):
                yield clave, self.leer_generacion(fila["response"])
            else:
                detalle = str(dato(fila.get("error") or fila.get("status"), "message", "sin resultado"))
                yield clave, Respuesta(fin="fallida", detalle=detalle)

    @staticmethod
    def leer_generacion(respuesta: dict[str, Any]) -> Respuesta:
        """Una `GenerateContentResponse` en JSON (el servicio escribe en camelCase)."""

        def campo(objeto: Any, camello: str, por_defecto: Any = None) -> Any:
            serpiente = "".join(f"_{c.lower()}" if c.isupper() else c for c in camello)
            return dato(objeto, camello, dato(objeto, serpiente, por_defecto))

        uso_api = campo(respuesta, "usageMetadata")
        leida = campo(uso_api, "cachedContentTokenCount", 0)
        uso = Uso(
            input_tokens=max(0, campo(uso_api, "promptTokenCount", 0) - leida),
            output_tokens=campo(uso_api, "candidatesTokenCount", 0) + campo(uso_api, "thoughtsTokenCount", 0),
            cache_read_input_tokens=leida,
        )
        candidatos = campo(respuesta, "candidates", [])
        if not candidatos:
            motivo = str(campo(campo(respuesta, "promptFeedback"), "blockReason", "sin respuesta"))
            return Respuesta(fin="rechazada", uso=uso, detalle=motivo)
        partes = campo(campo(candidatos[0], "content"), "parts", [])
        texto = "".join(dato(p, "text", "") for p in partes if not dato(p, "thought", False))
        parada = str(campo(candidatos[0], "finishReason", "STOP"))
        if parada == "STOP":
            return Respuesta(texto=texto, uso=uso)
        if parada == "MAX_TOKENS":
            return Respuesta(texto=texto, fin="truncada", uso=uso, detalle=parada)
        fin = "rechazada" if any(n in parada for n in _NEGATIVAS) else "fallida"
        return Respuesta(fin=fin, uso=uso, detalle=parada)

    def cancelar_lote(self, sdk: Any, envio: str) -> None:
        sdk.batches.cancel(name=envio)

    def limpiar_lote(self, sdk: Any, envio: str) -> None:
        fichero = self._subidos.pop(envio, None)
        if not fichero:
            return
        try:
            sdk.files.delete(name=fichero)
        except Exception as exc:  # noqa: BLE001 - borrar es cortesía, no puede tumbar el envío
            log.debug("No he podido borrar el fichero del envío: %s", exc, exc_info=True)
