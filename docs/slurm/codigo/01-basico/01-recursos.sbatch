#!/bin/bash
#SBATCH --job-name=recursos
#SBATCH --partition=batch
#SBATCH --nodes=1
#SBATCH --ntasks=2
#SBATCH --cpus-per-task=2
#SBATCH --mem-per-cpu=256M
#SBATCH --time=00:05:00
#SBATCH --output=%x_%j.out
# Muestra qué ha concedido realmente SLURM y dónde está colocado el trabajo.

echo "== Identidad =="
echo "JobID=$SLURM_JOB_ID  Nombre=$SLURM_JOB_NAME  Partición=$SLURM_JOB_PARTITION"
echo "Enviado desde: $SLURM_SUBMIT_HOST:$SLURM_SUBMIT_DIR"

echo "== Recursos =="
echo "Nodos=$SLURM_JOB_NUM_NODES ($SLURM_JOB_NODELIST)"
echo "Tareas=$SLURM_NTASKS  CPU/tarea=$SLURM_CPUS_PER_TASK  CPU en este nodo=$SLURM_CPUS_ON_NODE"
echo "Memoria por CPU=${SLURM_MEM_PER_CPU:-no definida}  por nodo=${SLURM_MEM_PER_NODE:-no definida}"

echo "== Afinidad real (una línea por tarea) =="
srun --cpus-per-task=$SLURM_CPUS_PER_TASK --cpu-bind=cores,verbose \
     bash -c 'echo "tarea $SLURM_PROCID en $(hostname) -> CPU $(taskset -cp $$ | cut -d: -f2)"'

echo "== Límites vistos desde dentro del trabajo =="
scontrol show job "$SLURM_JOB_ID" | grep -E "TimeLimit|TRES|NumCPUs"
