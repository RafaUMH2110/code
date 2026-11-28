#!/bin/bash
#SBATCH --job-name=barrido
#SBATCH --partition=batch
#SBATCH --array=1-18%6          # 18 casos, 6 a la vez como mucho
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=500M
#SBATCH --time=00:10:00
#SBATCH --output=salidas/%x_%A_%a.out
#SBATCH --error=salidas/%x_%A_%a.err
# Barrido de parámetros con un job array. Las carpetas deben existir ANTES
# de enviar el trabajo: si no, SLURM no puede crear los ficheros de salida.

mkdir -p resultados
srun python3 barrido.py "$SLURM_ARRAY_TASK_ID"
