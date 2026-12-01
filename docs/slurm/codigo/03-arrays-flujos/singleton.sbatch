#!/bin/bash
#SBATCH --job-name=serie-larga
#SBATCH --partition=batch
#SBATCH --ntasks=1
#SBATCH --time=01:00:00
#SBATCH --dependency=singleton    # no se solapa con otro trabajo MÍO del mismo nombre
#SBATCH --output=%x_%j.out
# Con "singleton" se encadenan ejecuciones sucesivas sin calcular identificadores:
# basta con enviar el mismo script varias veces y se ejecutarán una tras otra.

echo "Tramo iniciado: $(date '+%F %T')"
srun ./simulacion --reanudar --estado estado.chk
