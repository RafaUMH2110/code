"""
Requisitos para ejecutar la app y lo que se puede comprobar de ellos al arrancar.

Hay dos niveles: «error», que impide trabajar (se avisa en una ventana), y
«aviso», que deja una función sin servicio (se anota en el registro). Está todo
en **Ayuda → Comprobar requisitos…**. No se usa la red ni se gasta nada.

Aquí no se importa Qt ni el motor: así se puede preguntar antes de arrancar.
"""

from __future__ import annotations

import platform
import shutil
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import diagnostico

MACOS_MINIMO = 14  # el que piden las bibliotecas de Qt que se empaquetan
PYTHON_MINIMO = (3, 11)  # solo cuenta al ejecutarla desde el código
ESPACIO_MINIMO_MB = 500

OK, AVISO, ERROR = "ok", "aviso", "error"

# Qué se pierde sin cada biblioteca opcional.
SIN_ELLA = {
    "Pillow": "no se pueden llevar las figuras del PDF a las diapositivas",
    "pymupdf": "no se reconocen los esquemas vectoriales, solo las imágenes incrustadas",
    "latex2mathml": "las ecuaciones no pueden salir editables",
    "mathml2omml": "las ecuaciones no pueden salir editables",
}


@dataclass(frozen=True, slots=True)
class Requisito:
    nombre: str
    estado: str  # OK, AVISO o ERROR
    detalle: str
    remedio: str = ""


def _remedio_de_biblioteca() -> str:
    if getattr(sys, "frozen", False):
        return "La app está incompleta: vuelve a instalarla desde el .dmg o el paquete .deb."
    return "Instálala:  python -m pip install -r requirements.txt"


def bibliotecas() -> list[Requisito]:
    resultado = []
    for nombre, modulo, obligatoria in diagnostico.PAQUETES:
        version = diagnostico._version(modulo)
        if version is not None:
            resultado.append(Requisito(nombre, OK, f"versión {version}"))
        elif obligatoria:
            resultado.append(Requisito(nombre, ERROR, "no se puede cargar", _remedio_de_biblioteca()))
        else:
            resultado.append(
                Requisito(nombre, AVISO, f"no está: {SIN_ELLA.get(nombre, 'falta una función')}",
                          _remedio_de_biblioteca())
            )
    return resultado


def equipo(sistema: str = "", maquina: str = "", version_mac: str = "") -> list[Requisito]:
    """Procesador y versión del sistema. Los argumentos solo sirven para probarlo."""
    sistema = sistema or sys.platform
    maquina = maquina or platform.machine()
    if sistema != "darwin":
        return [Requisito("Sistema", OK, f"{platform.system()} {maquina}")]
    resultado = []
    if maquina == "arm64":
        resultado.append(Requisito("Procesador", OK, "Apple Silicon"))
    else:
        resultado.append(
            Requisito("Procesador", ERROR, f"se está ejecutando como {maquina}",
                      "Hace falta un Mac con Apple Silicon. Si lo es, usa un Python arm64, sin Rosetta.")
        )
    version = version_mac or platform.mac_ver()[0]
    try:
        mayor = int(version.split(".")[0])
    except ValueError:
        mayor = 0
    # «10.16» es lo que responde macOS a programas compilados hace tiempo: no dice nada.
    if mayor == 0 or version.startswith("10.16"):
        resultado.append(Requisito("macOS", AVISO, "no se ha podido averiguar la versión"))
    elif mayor < MACOS_MINIMO:
        resultado.append(
            Requisito("macOS", ERROR, f"versión {version}; hace falta la {MACOS_MINIMO} o posterior",
                      "Actualiza macOS en Ajustes del Sistema → General → Actualización de software.")
        )
    else:
        resultado.append(Requisito("macOS", OK, f"versión {version}"))
    return resultado


def interprete() -> list[Requisito]:
    if getattr(sys, "frozen", False):
        return [Requisito("Python", OK, "incluido en la app")]
    version = platform.python_version()
    if sys.version_info >= PYTHON_MINIMO:
        return [Requisito("Python", OK, version)]
    minimo = ".".join(map(str, PYTHON_MINIMO))
    return [Requisito("Python", ERROR, f"{version}; hace falta {minimo} o posterior",
                      f"Borra la carpeta .venv y créala con Python {minimo} o posterior.")]


def ubicacion(ejecutable: str = "") -> list[Requisito]:
    """Abierta desde el propio .dmg (o desde la copia temporal de macOS) no está instalada."""
    ruta = ejecutable or sys.executable
    if "/AppTranslocation/" in ruta or ruta.startswith("/Volumes/") and ".app/Contents/" in ruta:
        return [Requisito("Instalación", AVISO, "se está ejecutando sin haberla instalado",
                          "Arrástrala a Aplicaciones y ábrela desde allí.")]
    return []


def _se_puede_escribir(carpeta: Path) -> bool:
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=carpeta):
            return True
    except OSError:
        return False


def carpetas(datos: Path, salidas: Path | None) -> list[Requisito]:
    resultado = []
    if _se_puede_escribir(datos):
        resultado.append(Requisito("Carpeta de datos", OK, "se puede escribir"))
    else:
        resultado.append(
            Requisito("Carpeta de datos", AVISO, f"no se puede escribir en {datos}",
                      "Sin ella no hay caché, historial ni registros: revisa sus permisos.")
        )
    if salidas is not None:
        # Aquí no se crea: si es un disco que no está conectado, hay que saberlo.
        if salidas.is_dir() and _se_puede_escribir(salidas):
            resultado.append(Requisito("Carpeta de salidas", OK, "se puede escribir"))
        else:
            resultado.append(
                Requisito("Carpeta de salidas", AVISO, f"no está disponible: {salidas}",
                          "Elige otra en el formulario o en Preferencias → Carpetas.")
            )
    try:
        libres = shutil.disk_usage(salidas if salidas and salidas.is_dir() else Path.home()).free
    except OSError:
        return resultado
    if libres < ESPACIO_MINIMO_MB * 1_000_000:
        resultado.append(
            Requisito("Espacio en disco", AVISO, f"quedan {libres // 1_000_000} MB",
                      f"Libera espacio: conviene tener al menos {ESPACIO_MINIMO_MB} MB.")
        )
    else:
        resultado.append(Requisito("Espacio en disco", OK, "suficiente"))
    return resultado


def clave(hay_claves: bool) -> Requisito:
    if hay_claves:
        return Requisito("Clave de API", OK, "hay al menos una")
    return Requisito("Clave de API", AVISO, "no hay ninguna: no se puede redactar con el modelo",
                     "Ponla en Preferencias → Clave de API.")


def notas() -> Requisito:
    resultado = diagnostico.probar_notas()
    if resultado == "funcionan":
        return Requisito("Notas del orador", OK, resultado)
    return Requisito("Notas del orador", AVISO, resultado, _remedio_de_biblioteca())


def comprobar(datos: Path, salidas: Path | None, hay_claves: bool) -> list[Requisito]:
    """Todo lo comprobable. Una comprobación que falle no impide las demás."""
    resultado: list[Requisito] = []
    pasos = (
        equipo, interprete, ubicacion, bibliotecas, lambda: [notas()],
        lambda: carpetas(datos, salidas), lambda: [clave(hay_claves)],
    )
    for paso in pasos:
        try:
            resultado.extend(paso())
        except Exception as exc:  # noqa: BLE001 - comprobar nunca debe impedir arrancar
            resultado.append(Requisito("Comprobación", AVISO, f"no se pudo hacer ({exc})"))
    return resultado


def texto(requisitos: Sequence[Requisito]) -> str:
    """En texto plano, para el registro, la ventana y el portapapeles."""
    marcas = {OK: "✓", AVISO: "⚠", ERROR: "✖"}
    lineas = []
    for r in requisitos:
        lineas.append(f"{marcas[r.estado]} {r.nombre}: {r.detalle}")
        if r.remedio and r.estado != OK:
            lineas.append(f"    {r.remedio}")
    return "\n".join(lineas)
