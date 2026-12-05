#!/usr/bin/env python3
"""
Vuelca los XML de esta carpeta en `motor/plantillas_pptx_incrustadas.py`.

Se lanza a mano cuando se actualicen las plantillas de python-pptx (ver el
LEEME de esta carpeta). La prueba «6 novodecies» comprueba que el fichero
generado y estos XML dicen lo mismo, así que si se olvida, salta.

    python3 motor/plantillas_pptx/generar_incrustadas.py
"""

from __future__ import annotations

import pathlib

NOMBRES = ["notesMaster", "notes", "theme"]
CABECERA = '''"""
Las plantillas XML de python-pptx, incrustadas como código.

No es una copia más por gusto: es la última vuelta de un problema que costó una
tarde. Un empaquetador trata de forma distinta el **código** y los **datos** de
un programa. El código siempre viaja —si no, la app ni arrancaría—, pero los
datos pueden quedarse fuera, acabar en otra carpeta o perderse por el camino, y
entonces la app se construye «bien» y falla al usarla.

Estas tres plantillas las necesita python-pptx para crear la vista de notas del
ponente. Poniéndolas aquí, en un fichero `.py`, viajan con el código y no hay
empaquetado que pueda dejarlas atrás.

Procedencia: python-pptx 1.0.2, carpeta `pptx/templates/`. Licencia MIT, en
`plantillas_pptx/LICENCIA-python-pptx.txt`. Los originales están en esa carpeta,
que es de donde se genera este fichero; la prueba «6 novodecies» comprueba que
los dos dicen exactamente lo mismo, así que no pueden separarse sin que salte.

Para regenerarlo, desde la carpeta de la app:

    python3 motor/plantillas_pptx/generar_incrustadas.py
"""

from __future__ import annotations

from typing import Final

'''


def main() -> int:
    origen = pathlib.Path(__file__).resolve().parent
    destino = origen.parent / "plantillas_pptx_incrustadas.py"

    trozos = [CABECERA, "PLANTILLAS: Final[dict[str, bytes]] = {\n"]
    for nombre in NOMBRES:
        datos = (origen / f"{nombre}.xml").read_bytes()
        trozos.append(f"    {nombre!r}: (\n")
        # Troceado para que ninguna línea del fuente sea descomunal.
        for i in range(0, len(datos), 60):
            trozos.append(f"        {datos[i:i + 60]!r}\n")
        trozos.append("    ),\n")
    trozos.append("}\n")

    destino.write_text("".join(trozos), encoding="utf-8")
    print(f"Escrito {destino} ({destino.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
