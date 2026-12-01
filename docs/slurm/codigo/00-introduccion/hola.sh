#!/bin/bash
#SBATCH --job-name=hola
#SBATCH --partition=debug
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=100M
#SBATCH --time=00:02:00
#SBATCH --output=%x_%j.out

echo "Trabajo $SLURM_JOB_ID en el nodo $(hostname)"
sleep 30
echo "Fin"
