#!/usr/bin/env python3
"""Cliente mínimo de SLURM desde Python, sin dependencias externas.

Dos vías posibles:
  * envolver las órdenes (sbatch, squeue, sacct) con subprocess — lo que se usa
    aquí, porque funciona en cualquier clúster;
  * la API REST de slurmrestd, cuando el centro la ofrece (ver rest-ejemplos.sh).

Uso:
    python3 cliente.py enviar script.sbatch
    python3 cliente.py estado 1234
    python3 cliente.py esperar 1234
"""
from __future__ import annotations

import json
import subprocess
import sys
import time

FINALES = {"COMPLETED", "FAILED", "CANCELLED", "TIMEOUT", "OUT_OF_MEMORY",
           "NODE_FAIL", "PREEMPTED", "BOOT_FAIL", "DEADLINE"}


def _correr(orden: list[str]) -> str:
    res = subprocess.run(orden, capture_output=True, text=True)
    if res.returncode:
        raise RuntimeError(f"{orden[0]} falló: {res.stderr.strip()}")
    return res.stdout.strip()


def enviar(script: str, **opciones) -> int:
    """Envía un script y devuelve el JobID. Las opciones se pasan como --clave=valor."""
    orden = ["sbatch", "--parsable"]
    orden += [f"--{k.replace('_', '-')}={v}" for k, v in opciones.items()]
    orden.append(script)
    # Con federación, sbatch --parsable devuelve "id;clúster".
    return int(_correr(orden).split(";")[0])


def estado(job_id: int) -> dict:
    """Estado del trabajo: primero la cola y, si ya no está, la contabilidad."""
    cola = _correr(["squeue", "-j", str(job_id), "-h", "-o", "%T|%R|%M|%N"])
    if cola:
        est, razon, tiempo, nodos = cola.split("|")
        return {"job_id": job_id, "estado": est, "motivo": razon,
                "tiempo": tiempo, "nodos": nodos, "fuente": "squeue"}
    linea = _correr(["sacct", "-j", str(job_id), "-X", "-n", "-P",
                     "-o", "State,ExitCode,Elapsed,MaxRSS,AllocTRES"])
    if not linea:
        return {"job_id": job_id, "estado": "DESCONOCIDO", "fuente": "sacct"}
    est, salida, tiempo, maxrss, tres = linea.splitlines()[0].split("|")
    return {"job_id": job_id, "estado": est.split()[0], "codigo": salida,
            "tiempo": tiempo, "max_rss": maxrss, "tres": tres, "fuente": "sacct"}


def esperar(job_id: int, intervalo: int = 20, limite: int | None = None) -> dict:
    """Espera a que el trabajo acabe. El intervalo no debe bajar de ~10 s:
    sondear en bucle apretado sobrecarga al controlador."""
    t0 = time.monotonic()
    while True:
        info = estado(job_id)
        if info["estado"] in FINALES:
            return info
        if limite and time.monotonic() - t0 > limite:
            raise TimeoutError(f"El trabajo {job_id} sigue en {info['estado']}")
        time.sleep(intervalo)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    accion, arg = sys.argv[1], sys.argv[2]
    if accion == "enviar":
        print(enviar(arg))
    elif accion == "estado":
        print(json.dumps(estado(int(arg)), ensure_ascii=False, indent=2))
    elif accion == "esperar":
        print(json.dumps(esperar(int(arg)), ensure_ascii=False, indent=2))
    else:
        print(__doc__)
