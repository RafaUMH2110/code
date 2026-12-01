#!/usr/bin/env python3
"""Un caso del barrido de parámetros, elegido por el índice del array.

Uso: barrido.py <indice>   (normalmente $SLURM_ARRAY_TASK_ID)
El índice se traduce a una combinación concreta de la rejilla, de modo que
el script no necesita ningún fichero de casos previo.
"""
import itertools
import json
import os
import sys
import time

REJILLA = {
    "tasa": [0.001, 0.01, 0.1],
    "lotes": [16, 32],
    "capas": [2, 4, 8],
}


def casos():
    nombres = list(REJILLA)
    return [dict(zip(nombres, v)) for v in itertools.product(*REJILLA.values())]


def main() -> int:
    todos = casos()
    if len(sys.argv) < 2:                      # sin argumentos: solo informa
        print(f"La rejilla tiene {len(todos)} casos: usa --array=1-{len(todos)}")
        return 0

    idx = int(sys.argv[1])
    if not 1 <= idx <= len(todos):
        print(f"Índice {idx} fuera de rango (1..{len(todos)})", file=sys.stderr)
        return 1

    caso = todos[idx - 1]
    t0 = time.perf_counter()
    # Aquí iría el cálculo real; se simula con una métrica reproducible.
    metrica = caso["tasa"] * caso["capas"] / caso["lotes"]
    time.sleep(2)

    salida = {
        "indice": idx,
        "job": os.environ.get("SLURM_JOB_ID", "-"),
        "nodo": os.uname().nodename,
        "segundos": round(time.perf_counter() - t0, 2),
        **caso,
        "metrica": round(metrica, 6),
    }
    print(json.dumps(salida, ensure_ascii=False))
    with open(f"resultados/caso_{idx:03d}.json", "w", encoding="utf-8") as f:
        json.dump(salida, f, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
