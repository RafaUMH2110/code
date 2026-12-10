"""
Anthropic · Messages API.

Cómo se pide (`client.messages.create`):

  · `system`: lista de bloques; el prompt de sistema lleva `cache_control`, así
    que desde el segundo lote se lee de la caché.
  · `messages`: un mensaje de usuario con los bloques `document`, `image` y `text`.
  · `output_config.format`: esquema JSON de la respuesta.
  · `output_config.effort`: cuánto razona (low … max). Sustituye a temperature.
  · `max_tokens`: tope de salida, razonamiento incluido.
  · Lotes: `messages.batches`, a mitad de precio.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any
from typing import cast

from .terceros import (  # noqa: F401
    anthropic,
)

from .configuracion import (
    PARAMETROS_LEGADO,
    log,
)
from .datos import (
    Config,
)
from .proveedor_comun import (
    CODIGOS_TRANSITORIOS,
    Adaptador,
    EstadoLote,
    Respuesta,
)


class AdaptadorAnthropic(Adaptador):
    id = "anthropic"

    def crear_sdk(self, clave: str, *, espera: float, reintentos: int) -> Any:
        return anthropic.Anthropic(api_key=clave, timeout=espera, max_retries=reintentos)

    def _parametros(self, cfg: Config, max_tokens: int, esquema: dict[str, Any], omitir: set[str]) -> dict[str, Any]:
        """Los argumentos de messages.create que no son el contenido."""
        parametros: dict[str, Any] = {
            "model": cfg.modelo,
            "max_tokens": max_tokens,
            "output_config": {"format": {"type": "json_schema", "schema": esquema}},
        }
        if cfg.effort and "effort" not in omitir:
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

    def peticion(
        self, cfg: Config, sistema: str, contenido: list[dict[str, Any]], esquema: dict[str, Any],
        max_tokens: int, omitir: set[str],
    ) -> dict[str, Any]:
        return {
            "system": [{"type": "text", "text": sistema, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": contenido}],
            **self._parametros(cfg, max_tokens, esquema, omitir),
        }

    def pedir(self, sdk: Any, peticion: dict[str, Any]) -> Respuesta:
        return self._respuesta(sdk.messages.create(**cast(Any, peticion)))

    @staticmethod
    def _respuesta(mensaje: Any) -> Respuesta:
        parada = getattr(mensaje, "stop_reason", "")
        fin = {"max_tokens": "truncada", "refusal": "rechazada"}.get(parada or "", "ok")
        texto = next((getattr(b, "text", "") for b in mensaje.content if getattr(b, "type", "") == "text"), "")
        return Respuesta(texto=texto, fin=fin, uso=mensaje.usage)

    def parametro_rechazado(self, exc: Exception, peticion: dict[str, Any]) -> tuple[str, str] | None:
        # Un modelo antiguo puede no admitir `effort`: lo quitamos y repetimos.
        if (
            isinstance(exc, anthropic.BadRequestError)
            and "effort" in peticion.get("output_config", {})
            and "effort" in str(exc).lower()
        ):
            return "effort", "--effort"
        return None

    def es_transitorio(self, exc: Exception) -> bool:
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
            return exc.status_code in CODIGOS_TRANSITORIOS
        return False

    def explicar(self, exc: Exception, cfg: Config) -> str:
        if isinstance(exc, anthropic.AuthenticationError):
            cual = cfg.clave or "ANTHROPIC_API_KEY"
            if cual.startswith("sk-"):
                cual = "ANTHROPIC_API_KEY"  # nunca se escribe una clave entera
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
        return f"Error de la API de Anthropic: {exc}"

    def listar_modelos(self, sdk: Any) -> list[tuple[str, str, int | None]]:
        return [
            (str(m.id), str(getattr(m, "display_name", "") or ""), getattr(m, "max_tokens", None))
            for m in sdk.models.list(limit=100).data
        ]

    def comprobar(self, sdk: Any) -> int:
        return len(getattr(sdk.models.list(limit=1), "data", []) or [])

    # ── Lotes ───────────────────────────────────────────────────────────────

    def peticion_de_lote(
        self, cfg: Config, identificador: str, sistema: str, contenido: list[dict[str, Any]],
        esquema: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "custom_id": identificador,
            "params": self.peticion(cfg, sistema, contenido, esquema, cfg.max_tokens, set()),
        }

    def enviar_lote(self, sdk: Any, cfg: Config, peticiones: list[dict[str, Any]]) -> list[str]:
        return [sdk.messages.batches.create(requests=cast(Any, peticiones)).id]

    def estado_lote(self, sdk: Any, envio: str) -> EstadoLote:
        estado = sdk.messages.batches.retrieve(envio)
        cuentas = getattr(estado, "request_counts", None)
        hechas = en_curso = None
        if cuentas is not None:
            hechas = (getattr(cuentas, "succeeded", 0) or 0) + (getattr(cuentas, "errored", 0) or 0)
            en_curso = getattr(cuentas, "processing", 0) or 0
        return EstadoLote(estado.processing_status == "ended", hechas, en_curso)

    def resultados_lote(self, sdk: Any, envio: str) -> Iterator[tuple[str, Respuesta]]:
        for fila in sdk.messages.batches.results(envio):
            salida = fila.result
            tipo = getattr(salida, "type", "")
            if tipo != "succeeded":
                yield fila.custom_id, Respuesta(fin="fallida", detalle=tipo or "sin resultado")
            else:
                yield fila.custom_id, self._respuesta(cast(Any, salida).message)

    def cancelar_lote(self, sdk: Any, envio: str) -> None:
        sdk.messages.batches.cancel(envio)
