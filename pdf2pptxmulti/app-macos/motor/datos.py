"""
Módulo `datos` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from dataclasses import field
from datetime import date
from pathlib import Path
from typing import Any
from collections.abc import Callable

from .configuracion import (
    AUTORIA,
    CAMBIO_EUR,
    DESCUENTO_LOTE,
    EFFORT,
    FECHA_TARIFA,
    IDIOMA,
    INCLUIR_CIERRE,
    INCLUIR_FIGURAS,
    INCLUIR_INDICE,
    INCLUIR_NOTAS,
    MAX_DIAPOSITIVAS,
    MAX_TOKENS,
    MODELO,
    MODO_LECTURA,
    PAGINAS_POR_LOTE,
    PLANTILLA_BASE,
    PRECIOS,
    PREFIJOS_MODELOS_LEGADO,
    PUBLICO,
    REPESCAR_PAGINAS,
    TONO,
    log,
)

# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 2. MODELO DE DATOS                                                       ║
# ╚═══════════════════════════════════════════════════════════════════════════╝


@dataclass(slots=True)
class Plantilla:
    """
    Aspecto de la presentación: colores, tipografías, tamaños y detalles de
    maqueta. Se parte de `PLANTILLA_BASE` y se funde encima el JSON elegido.
    """

    datos: dict[str, Any] = field(default_factory=lambda: copiar_hondo(PLANTILLA_BASE))
    ruta: Path | None = None

    @property
    def nombre(self) -> str:
        return str(self.datos.get("nombre") or "clasica")

    @property
    def descripcion(self) -> str:
        return str(self.datos.get("descripcion") or "")

    def color(self, clave: str) -> str:
        """Color en hexadecimal; cae en la plantilla incorporada si falta."""
        colores = self.datos.get("colores", {})
        valor = colores.get(clave) or PLANTILLA_BASE["colores"].get(clave, "000000")
        return str(valor).lstrip("#").upper()

    def tam(self, clave: str) -> int:
        """Tamaño de letra en puntos."""
        valor = self.datos.get("tamanos", {}).get(clave)
        return int(valor if valor is not None else PLANTILLA_BASE["tamanos"][clave])

    def fuente(self, clave: str = "cuerpo") -> str:
        tipos = self.datos.get("tipografia", {})
        return str(tipos.get(clave) or PLANTILLA_BASE["tipografia"][clave])

    def estilo(self, clave: str) -> Any:
        valor = self.datos.get("estilo", {}).get(clave)
        return PLANTILLA_BASE["estilo"][clave] if valor is None else valor

    def medida(self, clave: str) -> float:
        valor = self.datos.get("diapositiva", {}).get(clave)
        return float(valor if valor is not None else PLANTILLA_BASE["diapositiva"][clave])

    @property
    def base_pptx(self) -> Path | None:
        """`.pptx` del que heredar el patrón, resuelto junto a la plantilla."""
        valor = self.datos.get("base_pptx")
        if not valor:
            return None
        ruta = Path(str(valor)).expanduser()
        if not ruta.is_absolute() and self.ruta is not None:
            ruta = self.ruta.parent / ruta
        return ruta if ruta.is_file() else None

    def texto_pie(self, titulo: str) -> str:
        """Pie de página con los campos sustituidos."""
        plantilla_pie = str(self.datos.get("pie", PLANTILLA_BASE["pie"]) or "")
        try:
            texto = plantilla_pie.format(
                titulo=titulo,
                asignatura=self.datos.get("asignatura", "") or "",
                autor=AUTORIA["nombre"],
                departamento=AUTORIA["departamento"],
                email=AUTORIA["email"],
                fecha=f"{date.today():%d/%m/%Y}",
            )
        except (KeyError, IndexError, ValueError):
            log.warning("⚠ El campo «pie» de la plantilla tiene un marcador desconocido.")
            return ""
        # Si falta un dato, el pie puede quedar con separadores sueltos.
        return re.sub(r"(^[\s·|–-]+)|([\s·|–-]+$)", "", re.sub(r"·\s*·", "·", texto))


@dataclass(slots=True)
class Punto:
    """Una línea del cuerpo de una diapositiva."""

    texto: str
    nivel: int = 0  # 0, 1 o 2
    columna: int = 0  # solo en diapositivas de dos columnas: 0 izquierda, 1 derecha


@dataclass(slots=True)
class Diapositiva:
    """Una diapositiva del guion, independiente de PowerPoint."""

    tipo: str = "contenido"
    titulo: str = ""
    subtitulo: str = ""
    puntos: list[Punto] = field(default_factory=list)
    remate: str = ""  # idea de cierre; la plantilla puede mostrarla en una banda
    notas: str = ""
    pagina: int = 0  # página del PDF de la que proviene (0 = sin determinar)
    seccion: str = ""  # bloque al que pertenece; se usa como etiqueta (kicker)
    sin_figura: bool = False  # quien repasa el guion ha dicho que aquí no va figura
    figura: int = 0  # huella de la figura elegida (0 = la que mejor puntúe)
    figura_id: str = ""  # la que ha pedido el modelo («F9.1», o varias: «F9.1, F9.2»); no se guarda en el JSON
    figuras_extra: list[int] = field(default_factory=list)  # huellas de las demás, si la diapositiva lleva varias
    figura_propia: str = ""  # ruta de una imagen del disco que sustituye a la del PDF
    recorte: list[float] = field(default_factory=list)  # (x0, y0, x1, y1) de 0 a 1
    codigo: str = ""  # listado que se enseña tal cual, con su sangría
    lenguaje: str = ""  # «python», «c», «matlab», «otro» o vacío
    tabla: list[list[str]] = field(default_factory=list)  # filas; la primera, la cabecera
    # Resultado de la verificación contra el PDF. No se guarda en el JSON del
    # guion: se recalcula, porque depende del documento y no de la diapositiva.
    avisos: list[str] = field(default_factory=list)

    def texto_completo(self) -> str:
        """Todo lo que se va a leer en la diapositiva, para revisarlo de una vez."""
        partes = [self.titulo, self.subtitulo, *(p.texto for p in self.puntos), self.remate]
        partes += [" ".join(fila) for fila in self.tabla]
        return "\n".join(p for p in partes if p)


@dataclass(slots=True)
class Pregunta:
    """
    Una pregunta de repaso sobre el material.

    Con `opciones` es de elección múltiple y `correcta` dice cuál lo es (desde
    0); sin ellas es abierta, para lanzarla en clase y que la contesten. En los
    dos casos `porque` es la justificación, que va a las notas del ponente: en
    la diapositiva no se enseña la respuesta.
    """

    enunciado: str = ""
    opciones: list[str] = field(default_factory=list)
    correcta: int = 0
    porque: str = ""
    bloque: str = ""
    pagina: int = 0

    @property
    def abierta(self) -> bool:
        return not self.opciones

    def respuesta(self) -> str:
        """La respuesta, escrita para leerla."""
        if self.abierta:
            return self.porque
        if 0 <= self.correcta < len(self.opciones):
            letra = chr(ord("a") + self.correcta)
            return f"{letra}) {self.opciones[self.correcta]}"
        return self.opciones[0] if self.opciones else ""


@dataclass(slots=True)
class Guion:
    """Guion completo: portada, cuerpo y cierre."""

    titulo: str = ""
    subtitulo: str = ""
    indice: list[str] = field(default_factory=list)
    diapositivas: list[Diapositiva] = field(default_factory=list)
    cierre_titulo: str = ""
    cierre_puntos: list[str] = field(default_factory=list)
    origen: str = ""  # nombre del PDF de partida
    preguntas: list[Pregunta] = field(default_factory=list)


@dataclass(slots=True)
class Contador:
    """Acumulado de tokens de la sesión (el coste en euros se calcula aparte)."""

    entrada: int = 0
    salida: int = 0
    cache_escritura: int = 0
    cache_lectura: int = 0
    llamadas: int = 0
    descuento: float = 1.0  # 0,5 cuando las llamadas van en nivel «flex»

    # Los lotes en paralelo suman a la vez; sin el cerrojo, «+=» puede perder cuentas.
    _cerrojo: Any = field(default_factory=threading.Lock, repr=False, compare=False)

    def sumar(self, uso: Any) -> None:
        with self._cerrojo:
            self.llamadas += 1
            self.entrada += getattr(uso, "input_tokens", 0) or 0
            self.salida += getattr(uso, "output_tokens", 0) or 0
            self.cache_escritura += getattr(uso, "cache_creation_input_tokens", 0) or 0
            self.cache_lectura += getattr(uso, "cache_read_input_tokens", 0) or 0

    def resumen(self) -> str:
        return (
            f"{self.llamadas} llamada(s) · "
            f"entrada {self.entrada:,} · salida {self.salida:,} · "
            f"caché escrita {self.cache_escritura:,} · leída {self.cache_lectura:,}"
        ).replace(",", ".")

    def coste(self, modelo: str, por_lotes: bool = False) -> float | None:
        """
        Coste aproximado en dólares, o None si no se conoce la tarifa.

        La caché leída es mucho más barata que la entrada normal, y por eso se
        cuenta aparte: en una conversión de varios lotes es la mayor parte.

        `por_lotes` aplica el descuento de la Batch API, que cobra la mitad.
        """
        tarifa = PRECIOS.get(modelo)
        if tarifa is None:
            return None
        entrada, salida, escritura, lectura = tarifa
        bruto = (
            self.entrada * entrada
            + self.salida * salida
            + self.cache_escritura * escritura
            + self.cache_lectura * lectura
        ) / 1_000_000
        return bruto * (DESCUENTO_LOTE if por_lotes else self.descuento)

    def coste_escrito(self, modelo: str, por_lotes: bool = False) -> str:
        """El coste, listo para enseñarlo; cadena vacía si no se sabe."""
        dolares = self.coste(modelo, por_lotes)
        if dolares is None:
            return ""
        if dolares < 0.01:
            texto = "menos de 0,01 $"
        else:
            texto = f"{dolares:.2f} $".replace(".", ",")
            if CAMBIO_EUR:
                texto += f" (~{dolares * CAMBIO_EUR:.2f} €".replace(".", ",") + ")"
        return f"Coste aproximado {texto} · tarifa de {FECHA_TARIFA}"


# `Config` se declara en capas, de lo básico a lo accesorio, para poder leerla por
# temas. Es una cadena de herencia (y no varios padres) porque las clases con
# `slots` no admiten más de un padre con campos. Para el resto del código sigue
# siendo un solo objeto plano: `cfg.figuras`, `cfg.modelo`…


@dataclass(slots=True)
class _ConfigModelo:
    """Qué documento se convierte y con qué modelo."""

    pdf: Path | None = None
    salida: Path | None = None
    guion_salida: Path | None = None
    contrasena: str | None = None
    paginas: tuple[int, int] | None = None  # rango 1-based inclusivo
    modelo: str = MODELO
    effort: str | None = EFFORT
    max_tokens: int = MAX_TOKENS
    clave: str = ""  # nombre de la clave de API a usar; "" = la preferida
    # Parámetros que solo existen en algunos proveedores (ver `catalogo`).
    detalle_pdf: str = "auto"  # auto | low | medium | high · OpenAI y Google
    verbosidad: str = "auto"  # auto | low | medium | high · OpenAI
    servicio: str = "estandar"  # estandar | flex (mitad de precio) · OpenAI y Google
    modo_pro: bool = False  # reasoning.mode="pro" · OpenAI


@dataclass(slots=True)
class _ConfigRedaccion(_ConfigModelo):
    """Cómo se redacta el contenido: reparto en lotes, público, tono, extras."""

    modo: str = MODO_LECTURA
    paginas_por_lote: int = PAGINAS_POR_LOTE
    lotes_paralelo: int = 0  # lotes que se redactan a la vez; 0 = automático (ver guion.lotes_a_la_vez)
    max_diapositivas: int = MAX_DIAPOSITIVAS
    idioma: str = IDIOMA
    publico: str = PUBLICO
    tono: str = TONO
    notas: bool = INCLUIR_NOTAS
    indice: bool = INCLUIR_INDICE
    cierre: bool = INCLUIR_CIERRE
    repesca: bool = REPESCAR_PAGINAS  # reintentar las páginas sin diapositiva
    planificar: bool = False  # una llamada previa que reparte el contenido
    verificar: bool = True  # contrastar cifras y siglas con el PDF de origen
    instrucciones: str = ""  # instrucciones adicionales libres, que se añaden al prompt
    # Bloques temáticos decididos de antemano. Si están, el modelo reparte el
    # contenido entre ellos en vez de inventarse los suyos lote a lote.
    bloques: list[str] = field(default_factory=list)
    preguntas: int = 0  # preguntas de repaso por bloque (0 = ninguna)
    preguntas_destino: str = "diapositivas"  # diapositivas | documento | ambos
    extras: list[str] = field(default_factory=list)  # ver EXTRAS


@dataclass(slots=True)
class _ConfigFiguras(_ConfigRedaccion):
    """Figuras y ecuaciones: cuáles entran, cómo y qué se ha decidido a mano."""

    figuras: bool = INCLUIR_FIGURAS
    figuras_hueco: bool = False  # dejar un marco vacío en vez de la imagen
    figuras_vectoriales: bool = False  # las figuras vectoriales, además, como SVG editable
    # Figuras descartadas a mano en la galería, por su huella. No se usan nunca.
    figuras_excluidas: set[int] = field(default_factory=set)
    # Figura elegida a mano para una página: {página: huella}. Manda sobre la
    # puntuación automática, pero no sobre `Diapositiva.figura`.
    figuras_elegidas: dict[int, int] = field(default_factory=dict)
    # Imagen propia que sustituye a la de una página: {página: ruta}.
    figuras_propias: dict[int, str] = field(default_factory=dict)
    ecuaciones_editables: bool = False  # las fórmulas, como ecuaciones de PowerPoint (usa la API)


@dataclass(slots=True)
class _ConfigAspecto(_ConfigFiguras):
    """Aspecto de la presentación."""

    plantilla: Plantilla = field(default_factory=Plantilla)
    color: str = ""  # si se indica, sustituye al color principal de la plantilla


@dataclass(slots=True)
class Config(_ConfigAspecto):
    """
    Configuración efectiva de una ejecución (constantes + línea de órdenes).

    Los campos están repartidos por temas en las clases `_Config*` de arriba: modelo y
    documento, redacción, figuras y aspecto. Aquí quedan los de la ejecución: caché,
    historial, modo lote, contador, cancelación y tope de coste.
    """

    historial: bool = True  # anotar la conversión al terminar
    cache: bool = True  # reutilizar y guardar lo ya generado
    modo_lote: bool = False  # mandar por la Batch API: mitad de precio, sin prisa
    contador: Contador = field(default_factory=Contador)
    # Devuelve True para detener la conversión (lo usa la app de escritorio).
    cancelado: Callable[[], bool] | None = None
    # Tope duro de coste, en dólares, de esta conversión: al llegar a él se
    # para entre dos llamadas (0 = sin tope). Lo ya generado queda en la caché.
    tope_coste: float = 0.0
    # Dólares ya gastados en esta misma ejecución antes de esta Config: en una
    # cola de PDF, lo que costaron los anteriores. El tope vale para el total.
    coste_previo: float = 0.0

    @property
    def es_modelo_legado(self) -> bool:
        """¿El modelo acepta temperature/top_p/top_k (generación anterior a 5.x)?"""
        return self.modelo.startswith(PREFIJOS_MODELOS_LEGADO)


class ErrorDeUso(Exception):
    """Error previsible y explicable al usuario (no es un fallo del programa)."""


class Cancelado(ErrorDeUso):
    """La conversión se ha detenido a petición de quien la lanzó."""


class TopeDeCoste(Cancelado):
    """La conversión se ha parado sola porque el gasto ha llegado al tope fijado."""


def comprobar_cancelacion(cfg: Config) -> None:
    """
    Corta la conversión si quien la lanzó ha pedido pararla, o si el gasto ha
    llegado al tope de coste.

    `Config.cancelado` lo usa la app de escritorio para su botón «Cancelar»; en
    la línea de órdenes vale None y esa parte no hace nada. Se llama antes de
    cada llamada al modelo, así que el tope se respeta con un margen de, como
    mucho, una llamada.
    """
    if cfg.cancelado is not None and cfg.cancelado():
        raise Cancelado("Conversión cancelada.")
    if cfg.tope_coste > 0:
        propio = cfg.contador.coste(cfg.modelo, cfg.modo_lote)
        if propio is not None:  # sin tarifa conocida no se puede vigilar nada
            _comprobar_tope(cfg.tope_coste, propio + cfg.coste_previo)


def _comprobar_tope(tope: float, gastado: float) -> None:
    """Para la conversión si lo gastado ha llegado al tope."""
    if tope > 0 and gastado >= tope:
        llevas = f"{gastado:.2f}".replace(".", ",")
        limite = f"{tope:.2f}".replace(".", ",")
        raise TopeDeCoste(
            f"Parada por el tope de coste: llevas {llevas} $ y el tope es de {limite} $. "
            "Lo ya generado queda guardado: sube o quita el tope y repite la orden "
            "para seguir sin volver a pagarlo."
        )


def copiar_hondo(datos: dict[str, Any]) -> dict[str, Any]:
    """Copia un diccionario anidado de un solo nivel de profundidad."""
    return {k: (dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v) for k, v in datos.items()}
