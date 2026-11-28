#!/bin/bash
#SBATCH --job-name=checkpoint
#SBATCH --partition=batch
#SBATCH --ntasks=1
#SBATCH --time=00:02:00
#SBATCH --signal=B:USR1@30       # avisa 30 s antes del límite de tiempo
#SBATCH --requeue                # permite que SLURM lo reencole
#SBATCH --open-mode=append       # no machaca la salida al reencolar
#SBATCH --output=%x_%j.out
# Patrón de guardado de estado: atrapa la señal, guarda y se reencola a sí mismo.

ESTADO="estado_${SLURM_JOB_NAME}.txt"
PASO=$( [ -f "$ESTADO" ] && cat "$ESTADO" || echo 0 )
echo "Arranque nº ${SLURM_RESTART_COUNT:-0}, reanudando en el paso $PASO"

guardar_y_reencolar() {
    echo "$PASO" > "$ESTADO"
    echo "Señal recibida: estado guardado en el paso $PASO"
    scontrol requeue "$SLURM_JOB_ID"     # vuelve a la cola y continuará aquí
    exit 0
}
trap guardar_y_reencolar USR1

while [ "$PASO" -lt 1000 ]; do
    PASO=$((PASO + 1))
    sleep 1 &                 # en segundo plano: así bash atiende la señal al instante
    wait $!
done
echo "Cálculo terminado en el paso $PASO"
rm -f "$ESTADO"
