#!/bin/bash
#SBATCH --job-name=montecarlo
#SBATCH --partition=batch
#SBATCH --array=1-8
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem-per-cpu=256M
#SBATCH --time=00:15:00
#SBATCH --output=salidas/%x_%A_%a.out
# 8 réplicas independientes, cada una con 4 procesos. Al terminar, la media
# de las 8 estimaciones reduce el error respecto a una sola ejecución.

mkdir -p salidas
module load python/3.11 2>/dev/null || true
srun --cpus-per-task=$SLURM_CPUS_PER_TASK python3 montecarlo.py 20000000
