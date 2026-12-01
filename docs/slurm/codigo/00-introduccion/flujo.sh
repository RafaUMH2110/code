#!/bin/bash
# Se ejecuta con "bash flujo.sh" en el nodo de acceso
id=$(sbatch --parsable pi_array.sh)
sbatch --dependency=afterok:$id resumen.sh $id
