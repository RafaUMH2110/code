"""
OpenAI · Responses API.

Cómo se pide (`client.responses.create`):

  · `input`: un mensaje «developer» con el prompt de sistema y uno «user» con el
    contenido: `input_file` (el PDF como data-URL en base64, con `detail`),
    `input_image` e `input_text`.
  · `text.format`: esquema JSON en modo estricto; `text.verbosity`: low | medium | high.
  · `reasoning.effort`: none … max según el modelo; `reasoning.mode`: standard | pro.
  · `max_output_tokens`: tope de salida, razonamiento incluido.
  · `store=False`: si no se dice, OpenAI guarda cada respuesta en la cuenta.
  · Caché: por defecto escribiría en caché la petición entera (la escritura se
    cobra a 1,25 veces la entrada) aunque cada lote lleva páginas distintas. Con
    `mode: "explicit"` solo se guarda el prompt de sistema, que sí se repite.
  · `service_tier="flex"`: mitad de precio y sin prisa, solo en algunos modelos.
  · No admite `temperature` ni `top_p` en los modelos GPT-6.
  · Lotes: fichero JSONL subido con `purpose="batch"` y `batches.create`.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any
from typing import Final
from typing import cast

from .catalogo import (
    DETALLES_PDF,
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
    nombre_de_pdf,
)

# La Batch API admite ficheros de hasta 200 MB; se parte antes de llegar.
MAX_BYTES_ENVIO: int = 180 * 1_048_576
URL_RESPUESTAS: Final[str] = "/v1/responses"


def _sdk() -> Any:
    try:
        import openai
    except ModuleNotFoundError as exc:
        raise falta_paquete("OpenAI", "openai") from exc
    return openai


class AdaptadorOpenAI(Adaptador):
    id = "openai"

    def crear_sdk(self, clave: str, *, espera: float, reintentos: int) -> Any:
        return _sdk().OpenAI(api_key=clave, timeout=espera, max_retries=reintentos)

    # ── La petición ─────────────────────────────────────────────────────────

    def _bloque(self, cfg: Config, bloque: dict[str, Any], omitir: set[str]) -> dict[str, Any]:
        tipo = bloque.get("type")
        if tipo == "text":
            return {"type": "input_text", "text": bloque["text"]}
        fuente = bloque["source"]
        datos = f"data:{fuente['media_type']};base64,{fuente['data']}"
        if tipo == "image":
            return {"type": "input_image", "detail": "auto", "image_url": datos}
        pdf: dict[str, Any] = {
            "type": "input_file",
            "filename": nombre_de_pdf(bloque.get("title", "")),
            "file_data": datos,
        }
        if cfg.detalle_pdf != "auto" and cfg.detalle_pdf in DETALLES_PDF[self.id] and "detalle" not in omitir:
            pdf["detail"] = cfg.detalle_pdf
        return pdf

    def peticion(
        self, cfg: Config, sistema: str, contenido: list[dict[str, Any]], esquema: dict[str, Any],
        max_tokens: int, omitir: set[str],
    ) -> dict[str, Any]:
        sistema_texto: dict[str, Any] = {"type": "input_text", "text": sistema}
        peticion: dict[str, Any] = {
            "model": cfg.modelo,
            "input": [
                {"role": "developer", "content": [sistema_texto]},
                {"role": "user", "content": [self._bloque(cfg, b, omitir) for b in contenido]},
            ],
            "max_output_tokens": max_tokens,
            "text": {"format": {"type": "json_schema", "name": "respuesta", "strict": True, "schema": esquema}},
            "store": False,
        }
        if "cache" not in omitir:
            sistema_texto["prompt_cache_breakpoint"] = {"mode": "explicit"}
            peticion["prompt_cache_options"] = {"mode": "explicit", "ttl": "30m"}

        razonamiento: dict[str, Any] = {}
        if cfg.effort and "effort" not in omitir:
            razonamiento["effort"] = cfg.effort
        if cfg.modo_pro and "pro" not in omitir:
            razonamiento["mode"] = "pro"
        if razonamiento:
            peticion["reasoning"] = razonamiento

        if cfg.verbosidad != "auto" and "verbosidad" not in omitir:
            peticion["text"]["verbosity"] = cfg.verbosidad
        if cfg.servicio == "flex" and admite_flex(cfg.modelo) and "flex" not in omitir:
            peticion["service_tier"] = "flex"
        return peticion

    # ── La respuesta ────────────────────────────────────────────────────────

    def pedir(self, sdk: Any, peticion: dict[str, Any]) -> Respuesta:
        return self.leer_respuesta(sdk.responses.create(**cast(Any, peticion)))

    @staticmethod
    def leer_uso(uso: Any) -> Uso:
        """`input_tokens` incluye lo leído y lo escrito en caché: se separa."""
        detalle = dato(uso, "input_tokens_details")
        leida = dato(detalle, "cached_tokens", 0)
        escrita = dato(detalle, "cache_write_tokens", 0)
        return Uso(
            input_tokens=max(0, dato(uso, "input_tokens", 0) - leida - escrita),
            output_tokens=dato(uso, "output_tokens", 0),
            cache_creation_input_tokens=escrita,
            cache_read_input_tokens=leida,
        )

    def leer_respuesta(self, respuesta: Any) -> Respuesta:
        """Vale para el objeto del SDK y para el `body` de una línea de lote."""
        uso = self.leer_uso(dato(respuesta, "usage"))
        textos: list[str] = []
        negativa = ""
        for elemento in dato(respuesta, "output", []):
            if dato(elemento, "type") != "message":
                continue
            for parte in dato(elemento, "content", []):
                if dato(parte, "type") == "output_text":
                    textos.append(dato(parte, "text", ""))
                elif dato(parte, "type") == "refusal":
                    negativa = dato(parte, "refusal", "") or "negativa"
        texto = "".join(textos)

        estado = dato(respuesta, "status", "completed")
        if negativa:
            return Respuesta(fin="rechazada", uso=uso, detalle=negativa)
        if estado == "incomplete":
            motivo = dato(dato(respuesta, "incomplete_details"), "reason", "")
            fin = {"max_output_tokens": "truncada", "content_filter": "rechazada"}.get(motivo, "fallida")
            return Respuesta(texto=texto, fin=fin, uso=uso, detalle=motivo or estado)
        if estado in ("failed", "cancelled"):
            mensaje = dato(dato(respuesta, "error"), "message", estado)
            return Respuesta(fin="fallida", uso=uso, detalle=mensaje)
        return Respuesta(texto=texto, uso=uso)

    # ── Errores ─────────────────────────────────────────────────────────────

    def parametro_rechazado(self, exc: Exception, peticion: dict[str, Any]) -> tuple[str, str] | None:
        openai = _sdk()
        if not isinstance(exc, openai.BadRequestError):
            return None
        mensaje = f"{getattr(exc, 'param', '') or ''} {exc}".lower()
        razonamiento = peticion.get("reasoning", {})
        con_detalle = any(
            "detail" in b for m in peticion.get("input", []) for b in m["content"] if b.get("type") == "input_file"
        )
        candidatos = (
            ("pro", "el modo pro", "mode" in razonamiento, ("reasoning.mode", "pro mode")),
            ("effort", "el nivel de esfuerzo", "effort" in razonamiento, ("effort",)),
            ("verbosidad", "la extensión (verbosity)", "verbosity" in peticion.get("text", {}), ("verbosity",)),
            ("flex", "el nivel flex", "service_tier" in peticion, ("service_tier", "flex")),
            ("cache", "la caché explícita", "prompt_cache_options" in peticion, ("prompt_cache",)),
            ("detalle", "el detalle del PDF", con_detalle, (".detail", "'detail'")),
        )
        for nombre, como_se_llama, enviado, pistas in candidatos:
            if enviado and any(pista in mensaje for pista in pistas):
                return nombre, como_se_llama
        return None

    @staticmethod
    def _sin_saldo(exc: Exception) -> bool:
        return "insufficient_quota" in f"{getattr(exc, 'code', '')} {exc}"

    def es_transitorio(self, exc: Exception) -> bool:
        openai = _sdk()
        if self._sin_saldo(exc):
            return False  # es un 429, pero esperar no lo arregla
        if isinstance(exc, (openai.APIConnectionError, openai.APITimeoutError)):
            return True
        return isinstance(exc, openai.APIStatusError) and exc.status_code in CODIGOS_TRANSITORIOS

    def explicar(self, exc: Exception, cfg: Config) -> str:
        openai = _sdk()
        if self._sin_saldo(exc):
            return "Problema de saldo o cuota: carga crédito en la cuenta de OpenAI."
        if isinstance(exc, openai.AuthenticationError):
            # El mensaje de la API puede traer un trozo de la clave: no se enseña.
            return "La clave de API de OpenAI no es válida o ha sido revocada (revisa OPENAI_API_KEY)."
        if isinstance(exc, openai.PermissionDeniedError):
            return "La cuenta de OpenAI no tiene permiso para este modelo o esta operación."
        if isinstance(exc, openai.NotFoundError):
            return (
                f"El modelo «{cfg.modelo}» no existe o tu cuenta de OpenAI no tiene acceso.\n"
                "Consulta los modelos disponibles con: python pdf_a_pptx.py --listar-modelos"
            )
        if isinstance(exc, openai.APIStatusError) and exc.status_code == 413:
            return (
                "La petición es demasiado grande. Baja --paginas-por-lote "
                f"(ahora {cfg.paginas_por_lote}) o usa --modo texto."
            )
        if isinstance(exc, openai.RateLimitError):
            return "Límite de peticiones de la cuenta de OpenAI alcanzado; espera un minuto y repite."
        if isinstance(exc, openai.APIConnectionError):
            return "No hay conexión con la API de OpenAI (revisa la red, el proxy o el cortafuegos)."
        return f"Error de la API de OpenAI: {exc}"

    # ── Modelos ─────────────────────────────────────────────────────────────

    def listar_modelos(self, sdk: Any) -> list[tuple[str, str, int | None]]:
        # La API de OpenAI no dice el tope de salida de cada modelo.
        ids = sorted(str(m.id) for m in sdk.models.list().data)
        return [(i, "", None) for i in ids if i.startswith(("gpt-", "o1", "o3", "o4"))]

    # ── Lotes ───────────────────────────────────────────────────────────────

    def peticion_de_lote(
        self, cfg: Config, identificador: str, sistema: str, contenido: list[dict[str, Any]],
        esquema: dict[str, Any],
    ) -> dict[str, Any]:
        # En un lote no hay nivel «flex»: ya va a mitad de precio.
        cuerpo = self.peticion(cfg, sistema, contenido, esquema, cfg.max_tokens, {"flex"})
        return {"custom_id": identificador, "method": "POST", "url": URL_RESPUESTAS, "body": cuerpo}

    def enviar_lote(self, sdk: Any, cfg: Config, peticiones: list[dict[str, Any]]) -> list[str]:
        trozos: list[list[bytes]] = [[]]
        peso = 0
        for peticion in peticiones:
            linea = json.dumps(peticion, ensure_ascii=False).encode("utf-8") + b"\n"
            if trozos[-1] and peso + len(linea) > MAX_BYTES_ENVIO:
                trozos.append([])
                peso = 0
            trozos[-1].append(linea)
            peso += len(linea)

        envios = []
        for lineas in trozos:
            fichero = sdk.files.create(file=("pdf2pptxmulti.jsonl", b"".join(lineas)), purpose="batch")
            envio = sdk.batches.create(
                input_file_id=fichero.id, endpoint=URL_RESPUESTAS, completion_window="24h"
            )
            envios.append(str(envio.id))
        return envios

    def estado_lote(self, sdk: Any, envio: str) -> EstadoLote:
        estado = sdk.batches.retrieve(envio)
        cuentas = getattr(estado, "request_counts", None)
        hechas = en_curso = None
        if cuentas is not None:
            hechas = (cuentas.completed or 0) + (cuentas.failed or 0)
            en_curso = max(0, (cuentas.total or 0) - hechas)
        terminado = estado.status in ("completed", "failed", "expired", "cancelled")
        return EstadoLote(terminado, hechas, en_curso)

    def resultados_lote(self, sdk: Any, envio: str) -> Iterator[tuple[str, Respuesta]]:
        estado = sdk.batches.retrieve(envio)
        if estado.status == "failed":
            errores = dato(getattr(estado, "errors", None), "data", [])
            motivo = "; ".join(str(dato(e, "message", "")) for e in errores[:3]) or "sin explicación"
            raise ErrorDeUso(f"OpenAI ha rechazado el envío por lotes: {motivo}")
        for fichero in (estado.output_file_id, estado.error_file_id):
            if not fichero:
                continue
            for linea in sdk.files.content(fichero).text.splitlines():
                if not linea.strip():
                    continue
                fila = json.loads(linea)
                respuesta = fila.get("response") or {}
                cuerpo = respuesta.get("body") or {}
                if respuesta.get("status_code") == 200:
                    yield fila["custom_id"], self.leer_respuesta(cuerpo)
                else:
                    error = fila.get("error") or cuerpo.get("error") or {}
                    yield fila["custom_id"], Respuesta(fin="fallida", detalle=str(error.get("message") or "error"))

    def cancelar_lote(self, sdk: Any, envio: str) -> None:
        sdk.batches.cancel(envio)

    def limpiar_lote(self, sdk: Any, envio: str) -> None:
        try:
            estado = sdk.batches.retrieve(envio)
            for fichero in (estado.input_file_id, estado.output_file_id, estado.error_file_id):
                if fichero:
                    sdk.files.delete(fichero)
        except Exception as exc:  # noqa: BLE001 - borrar es cortesía, no puede tumbar el envío
            log.debug("No he podido borrar los ficheros del envío: %s", exc, exc_info=True)
