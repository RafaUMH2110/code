#!/bin/bash
#SBATCH --job-name=pasos
#SBATCH --partition=batch
#SBATCH --ntasks=4
#SBATCH --cpus-per-task=1
#SBATCH --mem=1G
#SBATCH --time=00:10:00
#SBATCH --output=%x_%j.out
# Varios pasos dentro de una misma reserva: en paralelo y en secuencia.

# En paralelo: cada srun toma 1 tarea de las 4 y se lanza al fondo.
# --exact evita que el primer paso se quede con todas las CPU del trabajo.
for i in 1 2 3 4; do
    srun --ntasks=1 --cpus-per-task=1 --exact \
         bash -c "echo paso $i en \$(hostname); sleep 10" &
done
wait      # espera a que terminen los cuatro pasos

# En secuencia: el paso siguiente reutiliza toda la reserva.
srun --ntasks=4 bash -c 'echo "fase final, tarea $SLURM_PROCID"'

# Cada srun aparece como un paso (1234.0, 1234.1, ...) en sacct.
sacct -j "$SLURM_JOB_ID" --format=JobID,JobName%12,AllocCPUS,State,Elapsed
