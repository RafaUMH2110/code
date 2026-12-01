#!/bin/bash
#SBATCH --job-name=lista
#SBATCH --partition=batch
#SBATCH --array=1-100%10
#SBATCH --ntasks=1
#SBATCH --mem=1G
#SBATCH --time=00:30:00
#SBATCH --output=salidas/%x_%A_%a.out
# Patrón clásico: cada elemento del array procesa una línea de un fichero.

FICHERO=$(sed -n "${SLURM_ARRAY_TASK_ID}p" lista.txt)
[ -z "$FICHERO" ] && { echo "No hay línea $SLURM_ARRAY_TASK_ID"; exit 0; }

echo "Procesando $FICHERO"
srun python3 procesar.py "$FICHERO" --salida "resultados/$(basename "$FICHERO" .dat).csv"
