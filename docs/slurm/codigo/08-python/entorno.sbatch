#!/bin/bash
#SBATCH --job-name=entorno
#SBATCH --partition=batch
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=8G
#SBATCH --time=01:00:00
#SBATCH --output=%x_%j.out
# Plantilla de entorno Python reproducible en un clúster.

# 1) Módulos: cargar versiones concretas, nunca "la que haya por defecto".
module purge
module load python/3.11 cuda/12.4 2>/dev/null || true

# 2) Entorno virtual propio, creado una vez y reutilizado.
VENV="$HOME/entornos/proyecto"
[ -d "$VENV" ] || python3 -m venv "$VENV"
source "$VENV/bin/activate"

# 3) Las bibliotecas numéricas lanzan tantos hilos como CPU vean en el NODO,
#    no las concedidas: sin estas variables, 8 procesos x 64 hilos saturan todo.
export OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK
export MKL_NUM_THREADS=$SLURM_CPUS_PER_TASK
export OPENBLAS_NUM_THREADS=$SLURM_CPUS_PER_TASK
export NUMEXPR_NUM_THREADS=$SLURM_CPUS_PER_TASK

# 4) Cachés y temporales al disco local del nodo, no al NFS compartido.
export TMPDIR="/scratch/$USER/$SLURM_JOB_ID"
export HF_HOME="$TMPDIR/hf"            # modelos de Hugging Face
mkdir -p "$TMPDIR"
trap 'rm -rf "$TMPDIR"' EXIT

srun --cpus-per-task=$SLURM_CPUS_PER_TASK python3 -u analisis.py
