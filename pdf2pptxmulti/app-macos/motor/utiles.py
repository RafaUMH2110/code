"""
Módulo `utiles` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import logging
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any
from typing import Final

from .terceros import (  # noqa: F401
    RGBColor,
)

from .configuracion import (
    VERSION,
    _ENV_CARGADOS,
    carpeta_de_datos,
    log,
)
from .datos import (
    ErrorDeUso,
    copiar_hondo,
)

# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 3. UTILIDADES GENERALES                                                  ║
# ╚═══════════════════════════════════════════════════════════════════════════╝


def configurar_registro(verboso: bool) -> None:
    """Deja el registro en un formato legible en la consola de VS Code."""
    logging.basicConfig(
        level=logging.DEBUG if verboso else logging.INFO,
        format="%(message)s",
        stream=sys.stdout,
    )
    for paquete in ("anthropic", "openai", "google_genai", "google.genai"):
        logging.getLogger(paquete).setLevel(logging.WARNING)
    # httpx registra cada petición en INFO. Según el entorno el registro se
    # llama «httpx», «httpx2» o «httpcore», así que se callan todos.
    for nombre in logging.root.manager.loggerDict:
        if nombre.startswith(("httpx", "httpcore")):
            logging.getLogger(nombre).setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)


# Registros de conversiones que se guardan; al pasarse se borran los más antiguos.
MAX_REGISTROS: Final[int] = 30


def carpeta_de_registros() -> Path:
    return carpeta_de_datos() / "registros"


class RegistroEnFichero:
    """
    Copia en un fichero lo que va contando una conversión, para poder diagnosticarla.

    Se usa con `with`. Si la carpeta no se puede escribir, la conversión sigue
    igual y `ruta` queda en None. Una excepción que atraviese el bloque se
    apunta con su traza.
    """

    def __init__(self, nombre: str) -> None:
        self.nombre = nombre
        self.ruta: Path | None = None
        self._manejador: logging.Handler | None = None

    def __enter__(self) -> RegistroEnFichero:
        try:
            carpeta = carpeta_de_registros()
            carpeta.mkdir(parents=True, exist_ok=True)
            limpio = re.sub(r"[^\w.-]+", "_", self.nombre)[:60] or "conversion"
            ruta = carpeta / f"{datetime.now():%Y%m%d-%H%M%S-%f}-{limpio}.log"
            self._manejador = logging.FileHandler(ruta, encoding="utf-8")
            self.ruta = ruta
            for vieja in sorted(carpeta.glob("*.log"))[:-MAX_REGISTROS]:
                vieja.unlink(missing_ok=True)
        except OSError:
            log.debug("Se ignora un fallo (no se puede escribir el registro)", exc_info=True)
        if self._manejador is not None:
            self._manejador.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            log.addHandler(self._manejador)
            fitz = _pymupdf()
            self.anotar(
                f"{self.nombre} · versión {VERSION} · Python {sys.version.split()[0]} · {sys.platform}"
                f" · PyMuPDF {getattr(fitz, '__version__', 'no') if fitz else 'no'}"
            )
        return self

    def anotar(self, mensaje: str, excepcion: BaseException | None = None) -> None:
        """Escribe solo en el fichero, no en la consola ni en la ventana."""
        if self._manejador is None:
            return
        info = (type(excepcion), excepcion, excepcion.__traceback__) if excepcion else None
        nivel = logging.ERROR if excepcion else logging.INFO
        self._manejador.handle(log.makeRecord(log.name, nivel, __file__, 0, mensaje, (), info))

    def __exit__(self, tipo: Any, excepcion: BaseException | None, traza: Any) -> None:
        if self._manejador is None:
            return
        if excepcion is not None:
            self.anotar("La conversión no ha terminado", excepcion)
        log.removeHandler(self._manejador)
        self._manejador.close()
        self._manejador = None


def nombres_de_env(directorio: Path) -> set[str]:
    """Nombres de variable declarados en el `.env` (para saber de dónde sale cada clave)."""
    ruta = directorio / ".env"
    if not ruta.is_file():
        return set()
    try:
        texto = ruta.read_text(encoding="utf-8")
    except OSError:
        return set()
    nombres = set()
    for linea in texto.splitlines():
        linea = linea.strip()
        if linea and not linea.startswith("#") and "=" in linea:
            nombres.add(linea.partition("=")[0].strip())
    return nombres


def cargar_env(directorio: Path) -> None:
    """Carga un fichero .env (con python-dotenv si está, y si no a mano)."""
    ruta = directorio / ".env"
    if not ruta.is_file():
        return
    _ENV_CARGADOS.update(nombres_de_env(directorio))
    try:
        from dotenv import load_dotenv

        load_dotenv(ruta)
        log.debug("Variables cargadas de %s (python-dotenv)", ruta)
        return
    except ModuleNotFoundError:
        pass
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        nombre, _, valor = linea.partition("=")
        os.environ.setdefault(nombre.strip(), valor.strip().strip("'\""))
    log.debug("Variables cargadas de %s", ruta)


def ruta_libre(ruta: Path) -> Path:
    """Devuelve `ruta` o, si ya existe, la misma con sufijo -1, -2…"""
    if not ruta.exists():
        return ruta
    for n in range(1, 1000):
        candidata = ruta.with_name(f"{ruta.stem}-{n}{ruta.suffix}")
        if not candidata.exists():
            return candidata
    raise ErrorDeUso(f"Demasiados ficheros llamados {ruta.stem}-N{ruta.suffix}.")


def rgb(hexadecimal: str) -> RGBColor:
    """'1F3864' o '#1F3864' → RGBColor."""
    return RGBColor.from_string(hexadecimal.lstrip("#").upper())


def aclarar(hexadecimal: str, factor: float) -> str:
    """Aclara un color hacia el blanco (factor 0 = igual, 1 = blanco)."""
    h = hexadecimal.lstrip("#")
    canales = (int(h[i : i + 2], 16) for i in (0, 2, 4))
    return "".join(f"{round(c + (255 - c) * factor):02X}" for c in canales)


def normalizar_texto(valor: Any) -> str:
    """Convierte a texto plano de una línea, sin espacios sobrantes."""
    texto = str(valor or "")
    # Un «\frac» sin escapar la barra en el JSON llega como salto de página + «rac».
    texto = texto.replace("\x0c", "\\f").replace("\x08", "\\b")
    texto = re.sub(r"\t(?=(?:imes|heta|ext|au)\b|ext\{)", r"\\t", texto)
    return re.sub(r"\s+", " ", texto).strip()


def fundir(base: dict[str, Any], encima: dict[str, Any]) -> dict[str, Any]:
    """Funde `encima` sobre `base` respetando los diccionarios anidados."""
    resultado = copiar_hondo(base)
    for clave, valor in encima.items():
        if isinstance(valor, dict) and isinstance(resultado.get(clave), dict):
            resultado[clave] = {**resultado[clave], **valor}
        else:
            resultado[clave] = valor
    return resultado


def luminancia(hexadecimal: str) -> float:
    """Luminancia percibida de un color (0 negro, 1 blanco)."""
    h = hexadecimal.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


_aviso_pymupdf = False


def _pymupdf() -> Any:
    """Módulo PyMuPDF, o None si no está instalado (avisando una sola vez)."""
    global _aviso_pymupdf
    for nombre in ("pymupdf", "fitz"):  # nombre nuevo y nombre histórico
        try:
            return __import__(nombre)
        except ModuleNotFoundError:
            continue
    if not _aviso_pymupdf:
        _aviso_pymupdf = True
        log.warning(
            "⚠ Sin PyMuPDF solo puedo sacar imágenes incrustadas: los esquemas "
            "vectoriales (GRAFCET, diagramas, gráficas) se quedarán fuera.\n"
            "  Instálalo con:  python -m pip install pymupdf"
        )
    return None


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 10. MODO INTERACTIVO (botón ▶ / F5 de VS Code)                           ║
# ╚═══════════════════════════════════════════════════════════════════════════╝


def preguntar(texto: str, por_defecto: str = "") -> str:
    """Pregunta en la consola, con valor por defecto entre corchetes."""
    sufijo = f" [{por_defecto}]" if por_defecto else ""
    try:
        respuesta = input(f"{texto}{sufijo}: ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise ErrorDeUso("Cancelado.") from None
    return respuesta or por_defecto
