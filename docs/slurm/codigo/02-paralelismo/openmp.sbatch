#!/bin/bash
#SBATCH --job-name=openmp
#SBATCH --partition=batch
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=1G
#SBATCH --time=00:10:00
#SBATCH --output=%x_%j.out
# Un solo proceso con varios hilos: las CPU deben estar en el mismo nodo.

# Regla de oro: los hilos de OpenMP los fija SLURM, no un número escrito a mano.
export OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK
export OMP_PROC_BIND=close      # mantiene cada hilo en su CPU
export OMP_PLACES=cores

gcc -fopenmp -O2 -o openmp openmp.c
srun --cpus-per-task=$SLURM_CPUS_PER_TASK ./openmp
