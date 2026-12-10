"""
El cliente que usa el motor: uno solo para los tres proveedores.

`Cliente` crea el SDK de cada proveedor cuando hace falta, con su clave. Así el
resto del motor recibe «un cliente» como siempre y no tiene que saber de quién
es el modelo de cada llamada (al comparar dos modelos pueden ser distintos).
"""

from __future__ import annotations

import threading
from typing import Any

from . import claves as _claves
from .catalogo import (
    ANTHROPIC,
    nombre_proveedor,
    proveedor_de,
)
from .configuracion import (
    log,
)
from .datos import (
    Config,
    ErrorDeUso,
)
from .proveedor_anthropic import (
    AdaptadorAnthropic,
)
from .proveedor_comun import (
    Adaptador,
)
from .proveedor_google import (
    AdaptadorGoogle,
)
from .proveedor_openai import (
    AdaptadorOpenAI,
)

ADAPTADORES: dict[str, Adaptador] = {
    a.id: a for a in (AdaptadorAnthropic(), AdaptadorOpenAI(), AdaptadorGoogle())
}


def proveedor_obligatorio(modelo: str) -> str:
    """El proveedor del modelo, o un error que explica cómo se reconocen."""
    proveedor = proveedor_de(modelo)
    if proveedor is None:
        raise ErrorDeUso(
            f"No sé de qué proveedor es el modelo «{modelo}». Los identificadores empiezan por\n"
            "claude- (Anthropic), gpt- u o3… (OpenAI) o gemini- (Google)."
        )
    return proveedor


def adaptador_de(modelo: str) -> Adaptador:
    return ADAPTADORES[proveedor_obligatorio(modelo)]


class Cliente:
    """Los SDK de los proveedores, creados según se usan."""

    def __init__(self, clave: str = "", proveedor: str = ANTHROPIC) -> None:
        self.clave = clave  # el nombre (o valor) elegido, que es del proveedor principal
        self.proveedor = proveedor
        self._sdks: dict[tuple[str, float], Any] = {}
        self._cerrojo = threading.Lock()  # los lotes en paralelo piden a la vez

    def sdk(self, proveedor: str, espera: float) -> Any:
        with self._cerrojo:
            if (proveedor, espera) not in self._sdks:
                # La clave elegida solo vale para su proveedor; para otro, la preferida de ese.
                elegida = _claves.elegir_clave(self.clave if proveedor == self.proveedor else "", proveedor)
                log.debug("Clave de API de %s: %s", nombre_proveedor(proveedor), elegida.descripcion)
                # Los SDK reintentan por su cuenta; se desactiva para controlar
                # nosotros la espera y los mensajes (ver `llamar_modelo`).
                self._sdks[(proveedor, espera)] = ADAPTADORES[proveedor].crear_sdk(
                    elegida.valor, espera=espera, reintentos=0
                )
            return self._sdks[(proveedor, espera)]


def sdk_de(cliente: Any, cfg: Config, espera: float) -> Any:
    """El SDK con el que pedir `cfg.modelo`. Admite también un SDK suelto (las pruebas)."""
    if isinstance(cliente, Cliente):
        return cliente.sdk(proveedor_obligatorio(cfg.modelo), espera)
    return cliente
