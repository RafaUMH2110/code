"""
Catálogo de proveedores y modelos: lo que hay que revisar cuando cambian.

Aquí no se llama a ninguna API ni se importa ningún SDK. Son solo datos: qué
proveedores hay, qué modelos ofrece cada uno, qué parámetros admite cada modelo
y cuánto cuesta. Las peticiones las construyen `proveedor_anthropic`,
`proveedor_openai` y `proveedor_google`.

Datos consultados el 10 de diciembre de 2026 en la documentación oficial de
cada proveedor. Los modelos y las tarifas cambian a menudo.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final

# ── Proveedores ──────────────────────────────────────────────────────────────

ANTHROPIC: Final[str] = "anthropic"
OPENAI: Final[str] = "openai"
GOOGLE: Final[str] = "google"


@dataclass(frozen=True, slots=True)
class Proveedor:
    """Lo que distingue a un proveedor fuera de la petición en sí."""

    id: str
    nombre: str  # como se enseña en pantalla
    variable: str  # la variable de entorno preferida para su clave
    patron_variable: re.Pattern[str]  # variables de entorno que son claves suyas
    prefijo_ejemplo: str  # «sk-ant-…», para los huecos de texto
    url_claves: str
    paquete: str  # lo que hay que instalar con pip


PROVEEDORES: Final[dict[str, Proveedor]] = {
    ANTHROPIC: Proveedor(
        id=ANTHROPIC,
        nombre="Anthropic",
        variable="ANTHROPIC_API_KEY",
        patron_variable=re.compile(r"^ANTHROPIC_[A-Z0-9_]*KEY[A-Z0-9_]*$"),
        prefijo_ejemplo="sk-ant-…",
        url_claves="console.anthropic.com → API Keys",
        paquete="anthropic",
    ),
    OPENAI: Proveedor(
        id=OPENAI,
        nombre="OpenAI",
        variable="OPENAI_API_KEY",
        # Las claves de administración no sirven para generar: se dejan fuera.
        patron_variable=re.compile(r"^OPENAI_(?!ADMIN)[A-Z0-9_]*KEY[A-Z0-9_]*$"),
        prefijo_ejemplo="sk-proj-…",
        url_claves="platform.openai.com → API keys",
        paquete="openai",
    ),
    GOOGLE: Proveedor(
        id=GOOGLE,
        nombre="Google",
        variable="GEMINI_API_KEY",
        # GOOGLE_MAPS_API_KEY y compañía no son de Gemini: solo estos nombres.
        patron_variable=re.compile(r"^(GEMINI_[A-Z0-9_]*KEY[A-Z0-9_]*|GOOGLE_(GENAI_)?API_KEY[A-Z0-9_]*)$"),
        prefijo_ejemplo="AIza…",
        url_claves="aistudio.google.com → Get API key",
        paquete="google-genai",
    ),
}


# ── Esfuerzo (cuánto razona el modelo) ───────────────────────────────────────
# Cada proveedor lo llama de una forma (effort, reasoning.effort,
# thinking_level) pero la escala es la misma; no todos los modelos tienen todos
# los escalones.
ESCALA_ESFUERZO: Final[tuple[str, ...]] = ("none", "minimal", "low", "medium", "high", "xhigh", "max")

_E_CLAUDE = ("low", "medium", "high", "xhigh", "max")
_E_GPT = ("low", "medium", "high", "xhigh", "max")
_E_GPT_CON_NONE = ("none", "low", "medium", "high", "xhigh", "max")
_E_GEMINI = ("low", "medium", "high", "xhigh")

# Para un modelo escrito a mano, que no está en la tabla: todo lo que el
# proveedor conoce. Si el modelo no lo admite, se quita al recibir el error.
_ESFUERZOS_PROVEEDOR: Final[dict[str, tuple[str, ...]]] = {
    ANTHROPIC: _E_CLAUDE,
    OPENAI: _E_GPT_CON_NONE,
    GOOGLE: ("minimal", "low", "medium", "high", "xhigh"),
}
_ESFUERZO_DEFECTO_PROVEEDOR: Final[dict[str, str]] = {ANTHROPIC: "high", OPENAI: "medium", GOOGLE: "high"}


# ── Detalle con que se lee el PDF ────────────────────────────────────────────
# «auto» = no se envía y decide la API. Anthropic no tiene este parámetro.
DETALLES_PDF: Final[dict[str, tuple[str, ...]]] = {
    ANTHROPIC: ("auto",),
    OPENAI: ("auto", "low", "high"),  # input_file.detail
    GOOGLE: ("auto", "low", "medium", "high"),  # document.resolution
}

VERBOSIDADES: Final[tuple[str, ...]] = ("auto", "low", "medium", "high")  # text.verbosity, solo OpenAI
SERVICIOS: Final[tuple[str, ...]] = ("estandar", "flex")  # service_tier, OpenAI y Google
DESCUENTO_FLEX: Final[float] = 0.5

# Tope de salida de una llamada normal (no por lotes) a la API de Gemini.
TOPE_SALIDA_GOOGLE: Final[int] = 65_536


# ── Modelos ──────────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class Modelo:
    """Un modelo conocido."""

    id: str
    proveedor: str
    descripcion: str
    # Dólares por millón de tokens: (entrada, salida, caché escrita, caché leída)
    precio: tuple[float, float, float, float]
    max_salida: int
    esfuerzos: tuple[str, ...]
    esfuerzo_defecto: str
    max_tokens_defecto: int  # tope por llamada que propone la app
    flex: bool = False  # admite service_tier="flex" (mitad de precio, sin prisa)
    en_lista: bool = True  # se ofrece en los desplegables


def _claude(id_: str, descripcion: str, precio: tuple[float, float, float, float], **extra: object) -> Modelo:
    return Modelo(id_, ANTHROPIC, descripcion, precio, 128_000, _E_CLAUDE, "high", 16_000, **extra)  # type: ignore[arg-type]


def _gpt(
    id_: str, descripcion: str, precio: tuple[float, float, float, float],
    esfuerzos: tuple[str, ...], flex: bool,
) -> Modelo:
    return Modelo(id_, OPENAI, descripcion, precio, 128_000, esfuerzos, "medium", 32_000, flex=flex)


def _gemini(
    id_: str, descripcion: str, precio: tuple[float, float, float, float],
    esfuerzos: tuple[str, ...], defecto: str,
) -> Modelo:
    return Modelo(id_, GOOGLE, descripcion, precio, TOPE_SALIDA_GOOGLE, esfuerzos, defecto, 32_000, flex=True)


CATALOGO: Final[dict[str, Modelo]] = {
    m.id: m
    for m in (
        _claude("claude-opus-5-5", "El más capaz; PDF densos o con mucha figura", (4.0, 20.0, 5.0, 0.20)),
        _claude("claude-opus-5", "Muy capaz; buen criterio de síntesis", (5.0, 25.0, 6.25, 0.50)),
        _claude("claude-sonnet-5-5", "Por defecto: va bien para apuntes y artículos", (2.0, 10.0, 2.50, 0.10)),
        _claude("claude-sonnet-5", "El anterior por defecto", (2.0, 10.0, 2.50, 0.20)),
        # Tarifa de peticiones de hasta 100K tokens.
        _claude("claude-haiku-5-5", "El más rápido y económico; PDF sencillos", (0.10, 0.50, 0.125, 0.01)),
        _claude("claude-fable-5-2", "El tope de gama de Anthropic", (8.0, 40.0, 10.0, 0.20), en_lista=False),
        # OpenAI · tarifa de peticiones de hasta 272K tokens de entrada.
        _gpt("gpt-6.2-astra", "El más capaz de OpenAI", (8.0, 40.0, 10.0, 0.40), _E_GPT, flex=False),
        _gpt("gpt-6.2-sol", "OpenAI equilibrado; apuntes y artículos", (2.0, 10.0, 2.50, 0.10), _E_GPT, flex=False),
        _gpt("gpt-6.1-terra", "OpenAI intermedio, más económico", (1.0, 5.0, 1.25, 0.05), _E_GPT_CON_NONE, flex=True),
        _gpt("gpt-6-luna", "El más económico de OpenAI; PDF sencillos", (0.10, 0.50, 0.125, 0.01),
             _E_GPT_CON_NONE, flex=True),
        # Google · el precio de salida incluye el razonamiento; la caché es
        # automática y no cobra la escritura (por eso vale lo que la entrada).
        _gemini("gemini-4-carbon", "El más capaz de Google", (4.0, 20.0, 4.0, 0.20),
                ("low", "medium", "high"), "medium"),
        _gemini("gemini-4-neon", "Google avanzado", (3.0, 15.0, 3.0, 0.15), _E_GEMINI, "high"),
        _gemini("gemini-4-hydrogen", "Google equilibrado; tiene capa gratuita", (1.50, 7.50, 1.50, 0.075),
                _E_GEMINI, "high"),
        _gemini("gemini-3.5-flash-lite", "El más económico de Google; PDF sencillos", (0.30, 2.50, 0.30, 0.03),
                ("minimal", "low", "medium", "high"), "low"),
    )
}


def proveedor_de(modelo: str) -> str | None:
    """De qué proveedor es un modelo, esté o no en la tabla. None si no se sabe."""
    ficha = CATALOGO.get(modelo)
    if ficha is not None:
        return ficha.proveedor
    nombre = (modelo or "").strip().lower()
    if nombre.startswith("claude"):
        return ANTHROPIC
    if nombre.startswith(("gpt-", "chatgpt-")) or re.match(r"o\d", nombre):
        return OPENAI
    if nombre.startswith(("gemini", "gemma")):
        return GOOGLE
    return None


def proveedor_de_clave(valor: str) -> str | None:
    """De qué proveedor parece una clave por cómo empieza. None si no se distingue."""
    valor = (valor or "").strip()
    if valor.startswith("sk-ant-"):
        return ANTHROPIC
    if valor.startswith(("AIza", "AQ.")):
        return GOOGLE
    if valor.startswith("sk-"):
        return OPENAI
    return None


#: El que se propone al elegir un proveedor del que aún no has usado ningún modelo.
MODELO_PROPUESTO: Final[dict[str, str]] = {
    ANTHROPIC: "claude-sonnet-5-5",
    OPENAI: "gpt-6.2-sol",
    GOOGLE: "gemini-4-hydrogen",
}


def modelos_de(proveedor: str | None = None) -> list[str]:
    """Los modelos que se ofrecen, de un proveedor o de todos."""
    return [m.id for m in CATALOGO.values() if m.en_lista and proveedor in (None, m.proveedor)]


def esfuerzos_de(modelo: str) -> tuple[str, ...]:
    """Los niveles de esfuerzo que admite el modelo."""
    ficha = CATALOGO.get(modelo)
    if ficha is not None:
        return ficha.esfuerzos
    return _ESFUERZOS_PROVEEDOR.get(proveedor_de(modelo) or ANTHROPIC, _E_CLAUDE)


def esfuerzo_defecto(modelo: str) -> str:
    ficha = CATALOGO.get(modelo)
    if ficha is not None:
        return ficha.esfuerzo_defecto
    return _ESFUERZO_DEFECTO_PROVEEDOR.get(proveedor_de(modelo) or ANTHROPIC, "high")


def ajustar_esfuerzo(modelo: str, pedido: str) -> str:
    """
    El nivel admitido más cercano al pedido.

    «max» en Gemini 4 Carbon es «high»; «minimal» en un GPT es «low». Ante un
    empate se queda con el de abajo, que cuesta menos.
    """
    admitidos = esfuerzos_de(modelo)
    if pedido in admitidos or pedido not in ESCALA_ESFUERZO:
        return pedido
    sitio = ESCALA_ESFUERZO.index(pedido)
    return min(admitidos, key=lambda e: (abs(ESCALA_ESFUERZO.index(e) - sitio), ESCALA_ESFUERZO.index(e)))


def max_tokens_defecto(modelo: str) -> int:
    ficha = CATALOGO.get(modelo)
    if ficha is not None:
        return ficha.max_tokens_defecto
    return 16_000 if proveedor_de(modelo) == ANTHROPIC else 32_000


def admite_flex(modelo: str) -> bool:
    """¿Se puede pedir el nivel «flex»? Con un modelo desconocido se intenta y se ve."""
    proveedor = proveedor_de(modelo)
    if proveedor not in (OPENAI, GOOGLE):
        return False
    ficha = CATALOGO.get(modelo)
    return ficha.flex if ficha is not None else True


def nombre_proveedor(proveedor: str | None) -> str:
    ficha = PROVEEDORES.get(proveedor or "")
    return ficha.nombre if ficha is not None else "desconocido"
