"""
Llamadas a la API de Anthropic.

Este módulo hace UNA cosa: enviar la conversación al modelo y devolver su
respuesta ya digerida (`Respuesta`). Se ocupa de:

  · el streaming: el texto se escribe en la consola según llega;
  · la caché de prompts: marca como cacheables las instrucciones, las
    herramientas y el final de la conversación, para que cada vuelta del bucle
    solo pague «de verdad» lo nuevo (el resto se cobra como caché leída);
  · los reintentos ante límites de velocidad o caídas puntuales;
  · el coste: cada llamada se anota en el contador y en el registro.

El cliente de la API se recibe ya creado (inyección): las pruebas le pasan uno
falso que imita `messages.stream(...)`.
"""

from __future__ import annotations

import copy
import os
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import anthropic

from .config import Config
from .costes import Contador, Uso, coste_de
from .registro import Registro
from .terminal import Terminal

# Esperas entre reintentos, en segundos. Se pueden sustituir en las pruebas.
ESPERAS_REINTENTO = (2.0, 5.0, 15.0, 40.0)

_CACHE = {"type": "ephemeral"}


class ErrorDeApi(Exception):
    """Un fallo de la API que no se arregla reintentando; el mensaje es para el usuario."""


@dataclass
class Respuesta:
    """Lo que devuelve una llamada al modelo."""

    bloques: list[dict[str, Any]]  # el contenido tal cual, listo para volver a enviarlo
    stop_reason: str
    uso: Uso
    coste: float | None
    segundos: float
    herramientas: list[dict[str, Any]] = field(default_factory=list)  # los bloques tool_use

    @property
    def texto(self) -> str:
        return "".join(b.get("text", "") for b in self.bloques if b.get("type") == "text")


def crear_cliente_api() -> anthropic.Anthropic:
    """Crea el cliente real. La clave se lee de ANTHROPIC_API_KEY (entorno o .env)."""
    # Se comprueba antes de crear el cliente: así el mensaje es siempre el mismo y claro,
    # sea cual sea la excepción que lance cada versión de la SDK al faltar la clave.
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        raise ErrorDeApi(
            "Falta la clave de API. Define ANTHROPIC_API_KEY en el entorno o en el fichero .env (copia .env.example)."
        )
    return anthropic.Anthropic()


def _a_dict(bloque: Any) -> dict[str, Any]:
    """Un bloque de contenido de la SDK → diccionario JSON (así se guarda y se reenvía)."""
    if isinstance(bloque, dict):
        return bloque
    return bloque.model_dump(mode="json", exclude_none=True)


def con_marca_de_cache(mensajes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Copia de la conversación con una marca de caché en el último bloque.

    La caché de prompts reutiliza todo lo que hay ANTES de la marca. Moviéndola al
    final en cada llamada, lo ya enviado en las vueltas anteriores sale barato.
    Solo se copia el último mensaje: el resto se comparte sin duplicar memoria.
    """
    if not mensajes:
        return mensajes
    *anteriores, ultimo = mensajes
    contenido = ultimo["content"]
    if isinstance(contenido, str):
        bloques: list[dict[str, Any]] = [{"type": "text", "text": contenido}]
    else:
        bloques = copy.deepcopy(contenido)
    if bloques:
        bloques[-1]["cache_control"] = _CACHE
    return [*anteriores, {**ultimo, "content": bloques}]


class ClienteModelo:
    """Envuelve al cliente de la API: streaming, caché, reintentos y coste."""

    def __init__(
        self,
        api: Any,
        cfg: Config,
        contador: Contador,
        registro: Registro,
        terminal: Terminal,
        dormir: Callable[[float], None] = time.sleep,
    ) -> None:
        self.api = api
        self.cfg = cfg
        self.contador = contador
        self.registro = registro
        self.terminal = terminal
        self._dormir = dormir

    # ── Parámetros de la petición ────────────────────────────────────────────
    def _parametros(
        self, sistema: str, mensajes: list[dict[str, Any]], herramientas: list[dict[str, Any]], con_esfuerzo: bool
    ) -> dict[str, Any]:
        # Las instrucciones y la última herramienta llevan marca de caché: son lo más
        # grande y lo que no cambia entre vueltas.
        tools = copy.deepcopy(herramientas)
        if tools:
            tools[-1]["cache_control"] = _CACHE
        parametros: dict[str, Any] = {
            "model": self.cfg.modelo,
            "max_tokens": self.cfg.max_tokens,
            "system": [{"type": "text", "text": sistema, "cache_control": _CACHE}],
            "messages": con_marca_de_cache(mensajes),
        }
        if tools:  # la API no admite una lista de herramientas vacía
            parametros["tools"] = tools
        # En los modelos 5.x «esfuerzo» sustituye a temperature/top_p/top_k, que ya no existen.
        if con_esfuerzo and self.cfg.esfuerzo:
            parametros["output_config"] = {"effort": self.cfg.esfuerzo}
        return parametros

    # ── Llamada ──────────────────────────────────────────────────────────────
    def llamar(self, sistema: str, mensajes: list[dict[str, Any]], herramientas: list[dict[str, Any]]) -> Respuesta:
        """Envía la conversación y devuelve la respuesta, con reintentos si hace falta."""
        con_esfuerzo = True
        intento = 0
        while True:
            parametros = self._parametros(sistema, mensajes, herramientas, con_esfuerzo)
            inicio = time.monotonic()
            try:
                respuesta = self._transmitir(parametros)
            except anthropic.AuthenticationError as exc:
                raise ErrorDeApi("La clave de API no es válida (ANTHROPIC_API_KEY).") from exc
            except anthropic.BadRequestError as exc:
                # Un modelo antiguo puede no admitir «effort»: se quita y se repite una vez.
                if con_esfuerzo and self.cfg.esfuerzo and "effort" in str(exc).lower():
                    self.terminal.aviso(f"{self.cfg.modelo} no admite «esfuerzo»; sigo sin ese parámetro.")
                    con_esfuerzo = False
                    continue
                raise ErrorDeApi(f"La API ha rechazado la petición: {exc}") from exc
            except (anthropic.RateLimitError, anthropic.APIConnectionError, anthropic.InternalServerError) as exc:
                if intento >= len(ESPERAS_REINTENTO):
                    raise ErrorDeApi(f"La API sigue fallando tras {intento} reintentos: {exc}") from exc
                espera = ESPERAS_REINTENTO[intento]
                intento += 1
                self.terminal.aviso(f"{type(exc).__name__}: reintento {intento} en {espera:.0f} s…")
                self.registro.evento("reintento", intento=intento, espera=espera, error=type(exc).__name__)
                self._dormir(espera)
                continue
            except anthropic.APIStatusError as exc:
                raise ErrorDeApi(f"Error de la API ({exc.status_code}): {exc}") from exc

            segundos = time.monotonic() - inicio
            return self._digerir(parametros, respuesta, segundos)

    def _transmitir(self, parametros: dict[str, Any]) -> Any:
        """Abre el stream, escribe el texto según llega y devuelve el mensaje final."""
        escribio = False
        with self.api.messages.stream(**parametros) as flujo:
            for trozo in flujo.text_stream:
                self.terminal.texto_modelo(trozo)
                escribio = True
            final = flujo.get_final_message()
        if escribio:
            self.terminal.fin_modelo()
        return final

    def _digerir(self, parametros: dict[str, Any], final: Any, segundos: float) -> Respuesta:
        """Convierte el mensaje final en `Respuesta`, anota el coste y deja constancia en el registro."""
        bloques = [_a_dict(b) for b in final.content]
        uso = Uso.de_respuesta(final.usage)
        coste = self.contador.registrar(self.cfg.modelo, uso)
        respuesta = Respuesta(
            bloques=bloques,
            stop_reason=str(final.stop_reason),
            uso=uso,
            coste=coste,
            segundos=segundos,
            herramientas=[b for b in bloques if b.get("type") == "tool_use"],
        )
        self.registro.evento(
            "llamada",
            modelo=self.cfg.modelo,
            max_tokens=self.cfg.max_tokens,
            esfuerzo=self.cfg.esfuerzo,
            mensajes=len(parametros["messages"]),
            stop_reason=respuesta.stop_reason,
            uso=uso.__dict__,
            coste_usd=coste,
            segundos=round(segundos, 2),
            texto=self.registro.recortado(respuesta.texto),
            herramientas=[h.get("name") for h in respuesta.herramientas],
        )
        self.terminal.coste(
            f"{uso.entrada:,} entrada · {uso.salida:,} salida · {uso.cache_leida:,} caché leída · "
            f"{self.contador.formatear(coste)} · sesión {self.contador.formatear(self.contador.coste_total())} · "
            f"{segundos:.1f} s"
        )
        return respuesta

    # ── Catálogo de modelos ──────────────────────────────────────────────────
    def listar_modelos(self) -> list[tuple[str, str, str]]:
        """(identificador, nombre, precio) de los modelos de la cuenta, o lanza ErrorDeApi."""
        try:
            pagina = self.api.models.list(limit=100)
        except anthropic.APIError as exc:
            raise ErrorDeApi(f"No he podido consultar el catálogo de modelos: {exc}") from exc
        filas = []
        for modelo in pagina.data:
            tarifa = coste_de(modelo.id, Uso(entrada=1_000_000))
            precio = f"${tarifa:g} entrada/M" if tarifa is not None else "sin tarifa en costes.py"
            filas.append((modelo.id, getattr(modelo, "display_name", ""), precio))
        return filas
