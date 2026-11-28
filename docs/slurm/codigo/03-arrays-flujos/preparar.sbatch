#!/bin/bash
#SBATCH --job-name=preparar
#SBATCH --partition=batch
#SBATCH --ntasks=1
#SBATCH --mem=500M
#SBATCH --time=00:05:00
#SBATCH --output=salidas/%x_%j.out
# Primera etapa: deja el terreno listo para el barrido.

mkdir -p resultados salidas
rm -f resultados/caso_*.json
python3 barrido.py          # sin argumentos: informa del tamaño de la rejilla
echo "Entorno preparado en $(date '+%F %T')"
