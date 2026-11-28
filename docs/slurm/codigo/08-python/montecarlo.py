#!/usr/bin/env python3
"""Estimación de pi por Monte Carlo, ajustada a lo que concede SLURM.

Demuestra tres cosas que todo programa paralelo debería hacer en un clúster:
  1. tomar el número de procesos de SLURM_CPUS_PER_TASK, no de os.cpu_count();
  2. derivar la semilla del índice del array, para que cada caso sea distinto
     y a la vez reproducible;
  3. escribir el resultado en un fichero propio, sin pisar el de los demás.
"""
from __future__ import annotations

import json
import os
import random
import sys
import time
from multiprocessing import Pool


def cpus_concedidas() -> int:
    """CPU utilizables por este proceso, en orden de fiabilidad."""
    if (c := os.environ.get("SLURM_CPUS_PER_TASK")):
        return int(c)
    if hasattr(os, "sched_getaffinity"):        # respeta el cpuset del cgroup
        return len(os.sched_getaffinity(0))
    return os.cpu_count() or 1


def dentro(args: tuple[int, int]) -> int:
    semilla, n = args
    rng = random.Random(semilla)
    return sum(rng.random() ** 2 + rng.random() ** 2 <= 1.0 for _ in range(n))


def main() -> int:
    muestras = int(sys.argv[1]) if len(sys.argv) > 1 else 20_000_000
    tarea = int(os.environ.get("SLURM_ARRAY_TASK_ID", 0))
    procesos = cpus_concedidas()

    por_proceso = muestras // procesos
    trozos = [(tarea * 10_000 + i, por_proceso) for i in range(procesos)]

    t0 = time.perf_counter()
    with Pool(procesos) as pool:
        aciertos = sum(pool.map(dentro, trozos))
    total = por_proceso * procesos

    res = {
        "job": os.environ.get("SLURM_JOB_ID", "-"),
        "tarea_array": tarea,
        "nodo": os.uname().nodename,
        "procesos": procesos,
        "muestras": total,
        "pi": 4.0 * aciertos / total,
        "segundos": round(time.perf_counter() - t0, 2),
    }
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
