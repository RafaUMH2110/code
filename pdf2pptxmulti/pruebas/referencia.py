#!/usr/bin/env python3
"""
Documentos de referencia: comprueba qué saca el motor de cada PDF. No llama a la API.

    python3 referencia.py                    el sintético y los de referencia_local/
    python3 referencia.py --anotar mi.pdf    copia el PDF a referencia_local/ y
                                             guarda lo que se saca ahora de él

Lo que se compara está en un JSON junto a cada PDF: en qué orden salen las
figuras de cada página, las tablas y los listados. Antes de darlo por bueno,
revísalo: anota lo que el programa hace, no lo que debería hacer.
`referencia_local/` no se versiona: son tus documentos.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ.parent / "cli"))

import pdf_a_pptx as app  # noqa: E402

LOCAL = RAIZ / "referencia_local"
SINTETICO = RAIZ / "entradas" / "referencia.pdf"

# Lo que tiene que salir del sintético: son los fallos que ya han ocurrido.
ESPERADO_SINTETICO: dict[str, Any] = {
    # Dos figuras en una página: de arriba abajo, aunque la segunda puntúe más.
    "1": {"figuras": 2},
    # Dos tablas con muchas celdas iguales: son dos.
    "2": {"tablas": [["Clase", "Máscara", "Inicio", "Final"], ["Clase", "Máscara", "Inicio", "Final"]]},
    # Un organigrama de cajas con sombra no es una tabla.
    "3": {"figuras": 1},
}


def resumen(ruta: Path) -> dict[str, Any]:
    """Lo que el motor saca de cada página, en la forma en que se compara."""
    salida: dict[str, Any] = {}
    for numero in range(1, len(app.abrir_pdf(ruta, None).pages) + 1):
        pagina: dict[str, Any] = {}
        extractos = app.extractos_de_pagina(ruta, numero)
        figuras = [
            f for f in app.figuras_de_pagina(ruta, numero)
            if not (f.caja and any(app._solapan(f.caja, e.caja) > 0.6 for e in extractos))
        ]
        if figuras:
            pagina["figuras"] = len(figuras)
        tablas = [e.filas[0] for e in extractos if e.tipo == "tabla"]
        if tablas:
            pagina["tablas"] = tablas
        listados = [e.codigo.splitlines()[0].strip() for e in extractos if e.tipo == "codigo"]
        if listados:
            pagina["listados"] = listados
        if pagina:
            salida[str(numero)] = pagina
    return salida


def diferencias(esperado: dict[str, Any], hallado: dict[str, Any]) -> list[str]:
    lineas = []
    for pagina in sorted(set(esperado) | set(hallado), key=int):
        antes, ahora = esperado.get(pagina, {}), hallado.get(pagina, {})
        for clave in sorted(set(antes) | set(ahora)):
            if antes.get(clave) != ahora.get(clave):
                lineas.append(f"pág. {pagina}, {clave}: se esperaba {antes.get(clave)} y sale {ahora.get(clave)}")
    return lineas


def anotar(ruta: Path) -> int:
    LOCAL.mkdir(exist_ok=True)
    copia = LOCAL / ruta.name
    if ruta.resolve() != copia.resolve():
        shutil.copy(ruta, copia)
    datos = json.dumps(resumen(copia), ensure_ascii=False, indent=1)
    copia.with_suffix(".json").write_text(datos + "\n", encoding="utf-8")
    print(datos)
    print(f"\nAnotado en {copia.with_suffix('.json')}. Revísalo.")
    return 0


def comprobar() -> int:
    if not SINTETICO.is_file():
        import subprocess

        subprocess.run([sys.executable, str(RAIZ / "crear_pdfs.py")], check=True)
    casos = [(SINTETICO, ESPERADO_SINTETICO)]
    for ruta in sorted(LOCAL.glob("*.pdf")):
        anotado = ruta.with_suffix(".json")
        if anotado.is_file():
            casos.append((ruta, json.loads(anotado.read_text(encoding="utf-8"))))
    fallos = 0
    for ruta, esperado in casos:
        lineas = diferencias(esperado, resumen(ruta))
        print(("  ✓ " if not lineas else "  ✖ ") + ruta.name)
        for linea in lineas:
            print(f"      {linea}")
        fallos += bool(lineas)
    return 1 if fallos else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--anotar", type=Path, metavar="PDF", help="añade un PDF propio como referencia")
    args = parser.parse_args()
    return anotar(args.anotar) if args.anotar else comprobar()


if __name__ == "__main__":
    raise SystemExit(main())
