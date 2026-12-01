#!/bin/bash
# Epilog — slurmd lo ejecuta como root al terminar el trabajo, en cada nodo.
# Es la red de seguridad del clúster: limpia lo que el trabajo haya dejado.
set -u

rm -rf "/scratch/$SLURM_JOB_USER/$SLURM_JOB_ID"

# Mata procesos huérfanos del usuario si ya no le queda ningún trabajo aquí.
if ! pgrep -u "$SLURM_JOB_USER" slurmstepd >/dev/null 2>&1; then
    pkill -KILL -u "$SLURM_JOB_USER" 2>/dev/null || true
fi

logger -t epilog "job=$SLURM_JOB_ID salida=${SLURM_JOB_EXIT_CODE:-?}"
exit 0
