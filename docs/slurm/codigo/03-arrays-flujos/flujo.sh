#!/bin/bash
# Flujo de trabajo completo: preparación -> barrido -> agregación -> informe.
# Cada etapa espera a la anterior gracias a --dependency. Se lanza desde el
# nodo de acceso con "bash flujo.sh"; devuelve el control enseguida.
set -euo pipefail

mkdir -p salidas resultados

prep=$(sbatch --parsable preparar.sbatch)
echo "Preparación:  $prep"

# afterok: solo si la preparación termina con código 0.
barrido=$(sbatch --parsable --dependency=afterok:$prep barrido.sbatch)
echo "Barrido:      $barrido  (array)"

# Con un array, afterok espera a que terminen TODOS sus elementos.
agreg=$(sbatch --parsable --dependency=afterok:$barrido agregar.sbatch)
echo "Agregación:   $agreg"

# afterany: el informe se genera aunque la agregación falle, para dejar traza.
informe=$(sbatch --parsable --dependency=afterany:$agreg informe.sbatch)
echo "Informe:      $informe"

# Si una dependencia afterok ya no puede cumplirse, el trabajo queda pendiente
# con el motivo DependencyNeverSatisfied; conviene revisarlo:
echo
squeue -u "$USER" --format="%.10i %.12j %.8T %.20E"
