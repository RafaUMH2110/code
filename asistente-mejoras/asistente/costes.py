"""
Precios y coste de las consultas.

La API devuelve, con cada respuesta, cuántos tokens se han gastado. Aquí se
traducen a dinero con una tabla de tarifas y se acumulan por modelo, de modo que
se pueda enseñar el coste de cada llamada, el de la sesión y el desglose final.

Cuatro clases de token, con precio distinto:
  · entrada          lo que se envía y NO estaba en la caché de prompts;
  · salida           lo que escribe el modelo (incluye el razonamiento);
  · caché escrita    lo que se guarda en la caché por primera vez (más caro);
  · caché leída      lo que se reutiliza de la caché (muy barato).

El asistente marca como «cacheable» las instrucciones y la conversación, así que
en una sesión larga casi todo el contexto se paga como «caché leída».
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Final

# Dólares por millón de tokens: (entrada, salida, caché escrita, caché leída).
# Misma tarifa que usa el conversor (claude.com/pricing, 3-12-2026). Los precios
# cambian: si cambian, corrige esta tabla y la fecha. El coste se presenta siempre
# como aproximado.
FECHA_TARIFA: Final[str] = "3-12-2026"
PRECIOS: Final[dict[str, tuple[float, float, float, float]]] = {
    "claude-opus-5-5": (4.0, 20.0, 5.0, 0.20),
    "claude-opus-5": (5.0, 25.0, 6.25, 0.50),
    "claude-sonnet-5-5": (2.0, 10.0, 2.50, 0.10),
    "claude-sonnet-5": (2.0, 10.0, 2.50, 0.20),
    "claude-haiku-5-5": (0.10, 0.50, 0.125, 0.01),
    "claude-fable-5-2": (8.0, 40.0, 10.0, 0.20),
}

# La API por lotes (Message Batches) cobra la mitad que la normal. En el contador, el gasto
# por lotes se anota bajo «<modelo> (lotes)»: así se ve aparte y se cobra con descuento.
SUFIJO_LOTES: Final[str] = " (lotes)"
DESCUENTO_LOTES: Final[float] = 0.5

_MILLON: Final[float] = 1_000_000.0


@dataclass
class Uso:
    """Tokens gastados en una o varias llamadas."""

    entrada: int = 0
    salida: int = 0
    cache_escrita: int = 0
    cache_leida: int = 0

    def __add__(self, otro: Uso) -> Uso:
        return Uso(
            self.entrada + otro.entrada,
            self.salida + otro.salida,
            self.cache_escrita + otro.cache_escrita,
            self.cache_leida + otro.cache_leida,
        )

    @property
    def contexto(self) -> int:
        """Tokens que ocupaba el contexto de la llamada (todo lo que se envió)."""
        return self.entrada + self.cache_escrita + self.cache_leida

    @classmethod
    def de_respuesta(cls, uso: object) -> Uso:
        """Lee el objeto `usage` de la API (tolerando campos ausentes o a None)."""

        def campo(nombre: str) -> int:
            return int(getattr(uso, nombre, 0) or 0)

        return cls(
            entrada=campo("input_tokens"),
            salida=campo("output_tokens"),
            cache_escrita=campo("cache_creation_input_tokens"),
            cache_leida=campo("cache_read_input_tokens"),
        )


def coste_de(modelo: str, uso: Uso) -> float | None:
    """Dólares que cuesta `uso` con `modelo`; None si no se conoce su tarifa."""
    base = modelo.removesuffix(SUFIJO_LOTES)
    factor = DESCUENTO_LOTES if modelo.endswith(SUFIJO_LOTES) else 1.0
    tarifa = PRECIOS.get(base)
    if tarifa is None:
        return None
    entrada, salida, escritura, lectura = tarifa
    return (
        factor
        * (uso.entrada * entrada + uso.salida * salida + uso.cache_escrita * escritura + uso.cache_leida * lectura)
        / _MILLON
    )


@dataclass
class Contador:
    """
    Acumula el gasto de la sesión, desglosado por modelo.

    Si durante la sesión se cambia de modelo (/modelo), cada llamada se cobra con
    la tarifa del modelo que la hizo.
    """

    cambio_eur: float = 0.0
    llamadas: int = 0
    por_modelo: dict[str, Uso] = field(default_factory=dict)
    sin_tarifa: set[str] = field(default_factory=set)

    def registrar(self, modelo: str, uso: Uso) -> float | None:
        """Suma una llamada y devuelve su coste en dólares (None si no hay tarifa)."""
        self.llamadas += 1
        self.por_modelo[modelo] = self.por_modelo.get(modelo, Uso()) + uso
        coste = coste_de(modelo, uso)
        if coste is None:
            self.sin_tarifa.add(modelo)
        return coste

    @property
    def total(self) -> Uso:
        suma = Uso()
        for uso in self.por_modelo.values():
            suma = suma + uso
        return suma

    def coste_total(self) -> float:
        """Dólares de toda la sesión (los modelos sin tarifa cuentan como 0)."""
        return sum(coste_de(m, u) or 0.0 for m, u in self.por_modelo.items())

    def formatear(self, dolares: float | None) -> str:
        """«$0.0123» y, si hay tipo de cambio, también «≈ 0.0113 €»."""
        if dolares is None:
            return "coste desconocido"
        texto = f"${dolares:.4f}"
        if self.cambio_eur:
            texto += f" (≈ {dolares * self.cambio_eur:.4f} €)"
        return texto

    def desglose(self) -> list[str]:
        """Una línea por modelo, para /coste y para el traspaso."""
        lineas = []
        for modelo, uso in self.por_modelo.items():
            lineas.append(
                f"{modelo}: {uso.entrada:,} entrada · {uso.salida:,} salida · "
                f"{uso.cache_escrita:,} caché escrita · {uso.cache_leida:,} caché leída → "
                f"{self.formatear(coste_de(modelo, uso))}"
            )
        return lineas

    # ── Persistencia (para reanudar una sesión) ──────────────────────────────
    def a_dict(self) -> dict[str, object]:
        return {
            "llamadas": self.llamadas,
            "por_modelo": {m: asdict(u) for m, u in self.por_modelo.items()},
        }

    def cargar(self, datos: dict[str, object]) -> None:
        self.llamadas = int(datos.get("llamadas", 0))  # type: ignore[call-overload]
        brutos = datos.get("por_modelo", {})
        if isinstance(brutos, dict):
            self.por_modelo = {str(m): Uso(**u) for m, u in brutos.items()}
