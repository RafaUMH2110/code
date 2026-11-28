import os
import random
import sys
from multiprocessing import Pool


def dentro(args):
    semilla, n = args
    rng = random.Random(semilla)
    return sum(rng.random()**2 + rng.random()**2 <= 1 for _ in range(n))


if __name__ == "__main__":
    semilla = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    # Usa tantos procesos como CPU haya concedido SLURM
    procesos = int(os.environ.get("SLURM_CPUS_PER_TASK", 1))
    n = 2_000_000
    trozos = [(semilla * 1000 + i, n // procesos) for i in range(procesos)]
    with Pool(procesos) as p:
        aciertos = sum(p.map(dentro, trozos))
    total = (n // procesos) * procesos
    print(f"semilla={semilla} procesos={procesos} pi={4 * aciertos / total:.5f}")
