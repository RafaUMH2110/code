#!/bin/bash
# Prolog — lo ejecuta slurmd como root en cada nodo antes del trabajo.
# Debe ser rápido y no llamar a órdenes de SLURM (squeue, scontrol...):
# bloquearía al controlador. Si devuelve != 0, el nodo pasa a DRAIN.
set -u

DIR="/scratch/$SLURM_JOB_USER/$SLURM_JOB_ID"
mkdir -p "$DIR" && chown "$SLURM_JOB_USER" "$DIR" && chmod 700 "$DIR"

# Comprobación de salud mínima: si falta el disco rápido, mejor drenar el nodo
# que dejar que fallen cien trabajos seguidos.
if ! mountpoint -q /scratch; then
    logger -t prolog "scratch no montado en $(hostname): se drena el nodo"
    exit 1
fi

logger -t prolog "job=$SLURM_JOB_ID user=$SLURM_JOB_USER gpus=${CUDA_VISIBLE_DEVICES:-ninguna}"
exit 0
