#!/bin/bash
# cola.sh — vista de la cola más informativa que squeue por defecto.
# Muestra por qué espera cada trabajo y cuándo prevé SLURM que arranque.
FORMATO='%.10i %.9P %.14j %.8u %.2t %.10M %.10l %.5D %.4C %R'

echo "== Mis trabajos =="
squeue -u "$USER" --format="$FORMATO" --sort=-t,i

echo
echo "== Pendientes: hora de inicio estimada por el backfill =="
squeue -u "$USER" --start --format='%.10i %.14j %.20S %.20R'

echo
echo "== Ocupación por partición =="
sinfo --format='%.12P %.6a %.11l %.16F %.8z %.10m %.20G' --sort=P
# La columna A/I/O/T es nodos asignados / libres / otros / total.

echo
echo "== Reparto de la cola por usuario =="
squeue -h -o '%u %t' | sort | uniq -c | sort -rn | head
