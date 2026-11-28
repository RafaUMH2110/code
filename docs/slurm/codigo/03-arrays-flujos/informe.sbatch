#!/bin/bash
#SBATCH --job-name=informe
#SBATCH --partition=batch
#SBATCH --ntasks=1
#SBATCH --mem=500M
#SBATCH --time=00:05:00
#SBATCH --output=salidas/%x_%j.out
# Última etapa: informe del flujo, con el consumo real de cada etapa.
# Depende con afterany, así que también se ejecuta si algo ha fallado.

echo "== Resultado del barrido =="
[ -f resultados/resumen.json ] && head -c 400 resultados/resumen.json || echo "sin resumen"

echo
echo "== Consumo de las etapas de hoy =="
sacct -S today -X --format=JobID,JobName%12,State,Elapsed,TotalCPU,MaxRSS,AllocTRES%30
