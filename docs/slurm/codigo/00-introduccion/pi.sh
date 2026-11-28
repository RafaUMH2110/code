#!/bin/bash
#SBATCH --job-name=pi
#SBATCH --partition=batch
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=1G
#SBATCH --time=00:10:00
#SBATCH --output=%x_%j.out

srun --cpus-per-task=$SLURM_CPUS_PER_TASK python3 pi.py
