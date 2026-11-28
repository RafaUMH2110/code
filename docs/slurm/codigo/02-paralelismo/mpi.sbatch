#!/bin/bash
#SBATCH --job-name=mpi
#SBATCH --partition=batch
#SBATCH --nodes=2
#SBATCH --ntasks-per-node=4
#SBATCH --cpus-per-task=1
#SBATCH --mem-per-cpu=512M
#SBATCH --time=00:10:00
#SBATCH --output=%x_%j.out
# 8 rangos MPI repartidos en 2 nodos. srun actúa de lanzador (PMIx).

module load openmpi 2>/dev/null || true
mpicc -O2 -o mpi_anillo mpi_anillo.c
srun --mpi=pmix ./mpi_anillo
