"""
Versiones fijadas de las dependencias: `requirements.lock`.

`requirements.txt` dice qué hace falta («anthropic>=2.13»); `requirements.lock`
dice con qué versiones EXACTAS funciona la app, las directas y las que traen
consigo. Sin él, un `pip install` de dentro de seis meses se baja lo último y la
app puede cambiar de comportamiento sin que se haya tocado una línea (con un
Python tan nuevo como el 3.15 y con PyInstaller, que lee el entorno para
empaquetar, es un riesgo real).

Uso, con el `.venv` del proyecto, cuando todo funciona:

    .venv/bin/python3 dependencias.py fijar        escribe requirements.lock
    .venv/bin/python3 dependencias.py comprobar    compara el entorno con él

`construir_app.sh` instala desde el .lock si existe. Solo biblioteca estándar.
"""

from __future__ import annotations

import re
import sys
from importlib import metadata
from pathlib import Path

CARPETA = Path(__file__).resolve().parent
REQUISITOS = CARPETA / "requirements.txt"
BLOQUEO = CARPETA / "requirements.lock"

# Herramientas de construcción que conviene fijar si están instaladas: lo que
# empaqueta la app depende de ellas tanto como de las librerías.
CONSTRUCCION = ("pyinstaller", "pyinstaller-hooks-contrib")


def normalizar(nombre: str) -> str:
    """«PySide6_Essentials» → «pyside6-essentials» (así compara pip)."""
    return re.sub(r"[-_.]+", "-", nombre).strip().lower()


def nombres_pedidos(ruta: Path = REQUISITOS) -> list[str]:
    """Los paquetes que nombra requirements.txt, sin versiones ni comentarios."""
    nombres = []
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.split("#", 1)[0].strip()
        if not linea or linea.startswith("-"):
            continue
        coincide = re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", linea)
        if coincide:
            nombres.append(normalizar(coincide.group(0)))
    return nombres


def _version(nombre: str) -> str | None:
    try:
        return metadata.version(nombre)
    except metadata.PackageNotFoundError:
        return None


def _dependencias_de(nombre: str) -> list[str]:
    """Lo que declara el paquete, sin los extras opcionales."""
    try:
        requisitos = metadata.requires(nombre) or []
    except metadata.PackageNotFoundError:
        return []
    salida = []
    for texto in requisitos:
        if "extra ==" in texto or "extra==" in texto:
            continue
        coincide = re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", texto)
        if coincide:
            salida.append(normalizar(coincide.group(0)))
    return salida


def cierre(nombres: list[str]) -> dict[str, str]:
    """
    Cada paquete pedido y todo lo que arrastra, con la versión instalada.

    Lo que un paquete declara pero NO está instalado (una dependencia solo para
    otro sistema operativo, por ejemplo) se salta: fijar lo que no se usa solo
    haría fallar la instalación en otro equipo.
    """
    visto: dict[str, str] = {}
    pendientes = list(nombres)
    while pendientes:
        nombre = normalizar(pendientes.pop())
        if nombre in visto:
            continue
        version = _version(nombre)
        if version is None:
            continue
        visto[nombre] = version
        pendientes.extend(_dependencias_de(nombre))
    return dict(sorted(visto.items()))


def texto_del_bloqueo(pedidos: list[str] | None = None) -> str:
    """El contenido de requirements.lock para el entorno actual."""
    pedidos = pedidos if pedidos is not None else nombres_pedidos()
    fijadas = cierre(list(pedidos) + [n for n in CONSTRUCCION if _version(n)])
    cabecera = [
        "# Versiones exactas con las que funciona la app (generado, no se edita a mano).",
        f"# Python {sys.version.split()[0]} · se regenera con: .venv/bin/python3 dependencias.py fijar",
    ]
    return "\n".join(cabecera + [f"{n}=={v}" for n, v in fijadas.items()]) + "\n"


def leer_bloqueo(ruta: Path = BLOQUEO) -> dict[str, str]:
    """requirements.lock como {paquete: versión}."""
    fijadas: dict[str, str] = {}
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        coincide = re.fullmatch(r"\s*([A-Za-z0-9._-]+)==([^\s#]+)\s*(?:#.*)?", linea)
        if coincide:
            fijadas[normalizar(coincide.group(1))] = coincide.group(2)
    return fijadas


def diferencias(ruta: Path = BLOQUEO) -> list[str]:
    """Qué paquetes del entorno no coinciden con el .lock (vacía = coinciden)."""
    problemas = []
    for nombre, esperada in leer_bloqueo(ruta).items():
        instalada = _version(nombre)
        if instalada is None:
            problemas.append(f"{nombre}: falta (el .lock pide {esperada})")
        elif instalada != esperada:
            problemas.append(f"{nombre}: {instalada} instalada, el .lock pide {esperada}")
    return problemas


def resumen(ruta: Path = BLOQUEO) -> str:
    """Una línea para el diagnóstico y para `ejecutar.sh --comprobar`."""
    if not ruta.is_file():
        return "sin requirements.lock (se usan las últimas versiones compatibles)"
    problemas = diferencias(ruta)
    if not problemas:
        return f"coinciden con requirements.lock ({len(leer_bloqueo(ruta))} paquetes)"
    return "DIFIEREN de requirements.lock: " + "; ".join(problemas)


def principal(argumentos: list[str]) -> int:
    orden = argumentos[0] if argumentos else ""
    if orden == "fijar":
        BLOQUEO.write_text(texto_del_bloqueo(), encoding="utf-8")
        print(f"Escrito {BLOQUEO.name} con {len(leer_bloqueo())} paquetes.")
        print("Revísalo y súbelo al repositorio: construir_app.sh lo usará.")
        return 0
    if orden == "comprobar":
        print(resumen())
        return 0 if not BLOQUEO.is_file() or not diferencias() else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(principal(sys.argv[1:]))
