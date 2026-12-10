"""
Lo que comparten los tres proveedores: la forma de una respuesta y de un lote.

El resto del motor habla en un único formato (los bloques `text`, `document` e
`image` que ya usaba con Anthropic) y recibe siempre una `Respuesta`. Cada
adaptador traduce en los dos sentidos.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any
from typing import Final

from .datos import (
    Config,
    ErrorDeUso,
)

# Códigos HTTP con los que merece la pena volver a intentarlo.
CODIGOS_TRANSITORIOS: Final[frozenset[int]] = frozenset({408, 409, 429, 500, 502, 503, 504, 529})


@dataclass(slots=True)
class Uso:
    """Tokens de una llamada, con los nombres que entiende `Contador.sumar`."""

    input_tokens: int = 0  # entrada que se paga a precio normal (sin la de caché)
    output_tokens: int = 0  # salida, razonamiento incluido
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0


@dataclass(slots=True)
class Respuesta:
    """Lo que devuelve una llamada, venga de quien venga."""

    texto: str = ""
    fin: str = "ok"  # ok | truncada | rechazada | fallida
    uso: Any = None
    detalle: str = ""  # el porqué, cuando no ha ido bien


@dataclass(slots=True)
class EstadoLote:
    """Cómo va un envío por lotes."""

    terminado: bool
    hechas: int | None = None
    en_curso: int | None = None


class Adaptador:
    """La interfaz de un proveedor. Cada módulo `proveedor_*` la implementa."""

    id: str = ""

    # ── Llamada suelta ──────────────────────────────────────────────────────
    def crear_sdk(self, clave: str, *, espera: float, reintentos: int) -> Any:
        raise NotImplementedError

    def peticion(
        self, cfg: Config, sistema: str, contenido: list[dict[str, Any]], esquema: dict[str, Any],
        max_tokens: int, omitir: set[str],
    ) -> dict[str, Any]:
        """Los argumentos de la llamada. `omitir` son los opcionales que el modelo ha rechazado."""
        raise NotImplementedError

    def pedir(self, sdk: Any, peticion: dict[str, Any]) -> Respuesta:
        raise NotImplementedError

    def parametro_rechazado(self, exc: Exception, peticion: dict[str, Any]) -> tuple[str, str] | None:
        """
        Si el error es «este modelo no admite X», devuelve (X, cómo llamarlo).

        Solo cuenta un parámetro que de verdad se haya enviado, así que cada
        uno se quita como mucho una vez.
        """
        return None

    def usa_flex(self, peticion: dict[str, Any]) -> bool:
        return peticion.get("service_tier") == "flex"

    def es_transitorio(self, exc: Exception) -> bool:
        raise NotImplementedError

    def espera_sugerida(self, exc: Exception) -> float | None:
        """Los segundos que pide la cabecera «retry-after», si viene."""
        respuesta = getattr(exc, "response", None) or getattr(exc, "raw_response", None)
        cabeceras = getattr(respuesta, "headers", None) or {}
        valor = cabeceras.get("retry-after")
        return float(valor) if valor and str(valor).isdigit() else None

    def explicar(self, exc: Exception, cfg: Config) -> str:
        raise NotImplementedError

    # ── Consultas que no gastan tokens ──────────────────────────────────────
    def listar_modelos(self, sdk: Any) -> list[tuple[str, str, int | None]]:
        """(identificador, nombre, tope de salida o None) de los modelos de la cuenta."""
        raise NotImplementedError

    def comprobar(self, sdk: Any) -> int:
        """Cuántos modelos ve la clave. Lanza el error del SDK si no sirve."""
        return len(self.listar_modelos(sdk))

    # ── Envíos por lotes (mitad de precio) ──────────────────────────────────
    def peticion_de_lote(
        self, cfg: Config, identificador: str, sistema: str, contenido: list[dict[str, Any]],
        esquema: dict[str, Any],
    ) -> dict[str, Any]:
        raise NotImplementedError

    def enviar_lote(self, sdk: Any, cfg: Config, peticiones: list[dict[str, Any]]) -> list[str]:
        """Manda las peticiones; devuelve los identificadores de los envíos (casi siempre uno)."""
        raise NotImplementedError

    def estado_lote(self, sdk: Any, envio: str) -> EstadoLote:
        raise NotImplementedError

    def resultados_lote(self, sdk: Any, envio: str) -> Iterator[tuple[str, Respuesta]]:
        raise NotImplementedError

    def cancelar_lote(self, sdk: Any, envio: str) -> None:
        raise NotImplementedError

    def limpiar_lote(self, sdk: Any, envio: str) -> None:
        """Borra del proveedor los ficheros que se subieron para el envío."""


def falta_paquete(nombre: str, paquete: str) -> ErrorDeUso:
    return ErrorDeUso(
        f"Para usar los modelos de {nombre} falta el paquete «{paquete}».\n"
        f"Instálalo con:  python -m pip install {paquete}"
    )


def dato(objeto: Any, nombre: str, por_defecto: Any = None) -> Any:
    """Lee un campo de un diccionario (JSON de un lote) o de un objeto del SDK."""
    if objeto is None:
        return por_defecto
    if isinstance(objeto, dict):
        valor = objeto.get(nombre)
    else:
        valor = getattr(objeto, nombre, None)
    return por_defecto if valor is None else valor


def nombre_de_pdf(titulo: str) -> str:
    """Un nombre de fichero para el PDF adjunto; el título trae además las páginas."""
    limpio = "".join(c if c.isalnum() or c in " ._-()" else "_" for c in titulo or "documento").strip()
    return limpio if limpio.lower().endswith(".pdf") else f"{limpio[:120]}.pdf"
