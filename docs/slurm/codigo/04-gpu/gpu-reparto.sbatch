#!/bin/bash
#SBATCH --job-name=gpu-reparto
#SBATCH --partition=gpu
#SBATCH --nodes=1
#SBATCH --ntasks=4               # 4 procesos
#SBATCH --gpus-per-task=1        # una GPU para cada uno
#SBATCH --cpus-per-task=8
#SBATCH --mem-per-gpu=32G
#SBATCH --time=08:00:00
#SBATCH --output=%x_%j.out
# Entrenamiento con 4 GPU. SLURM fija CUDA_VISIBLE_DEVICES en cada tarea,
# así que el programa siempre ve su GPU como el dispositivo 0.

echo "GPU asignadas al trabajo: $SLURM_JOB_GPUS"
srun bash -c 'echo "tarea $SLURM_PROCID -> CUDA_VISIBLE_DEVICES=$CUDA_VISIBLE_DEVICES"'

# nvidia-smi dentro del trabajo solo muestra las GPU concedidas si el
# administrador ha activado ConstrainDevices=yes en cgroup.conf.
srun nvidia-smi --query-gpu=index,name,memory.total --format=csv

srun --cpus-per-task=$SLURM_CPUS_PER_TASK python3 entrenar.py --gpus-por-proceso 1
