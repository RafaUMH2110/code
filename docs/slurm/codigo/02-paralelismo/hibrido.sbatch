#!/bin/bash
#SBATCH --job-name=hibrido
#SBATCH --partition=batch
#SBATCH --nodes=2
#SBATCH --ntasks-per-node=2      # 2 rangos MPI por nodo
#SBATCH --cpus-per-task=4        # 4 hilos OpenMP por rango
#SBATCH --mem-per-cpu=512M
#SBATCH --time=00:30:00
#SBATCH --output=%x_%j.out
# MPI + OpenMP: 4 rangos en total, 16 CPU. Un rango por socket es lo habitual.

export OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK
export OMP_PROC_BIND=close
export OMP_PLACES=cores

srun --cpus-per-task=$SLURM_CPUS_PER_TASK --cpu-bind=cores \
     --distribution=block:block ./mi_programa_hibrido
