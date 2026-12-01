#!/bin/bash
#SBATCH --job-name=pi_array
#SBATCH --partition=batch
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=500M
#SBATCH --time=00:10:00
#SBATCH --array=1-10%4
#SBATCH --output=%x_%A_%a.out

srun --cpus-per-task=$SLURM_CPUS_PER_TASK python3 pi.py $SLURM_ARRAY_TASK_ID
