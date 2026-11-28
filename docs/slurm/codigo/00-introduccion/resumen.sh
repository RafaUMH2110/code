#!/bin/bash
#SBATCH --job-name=resumen
#SBATCH --partition=batch
#SBATCH --ntasks=1
#SBATCH --time=00:05:00
#SBATCH --output=%x_%j.out

awk -F'pi=' '{s += $2; n++} END {printf "Media de %d ejecuciones: %.5f\n", n, s/n}' pi_array_"$1"_*.out
