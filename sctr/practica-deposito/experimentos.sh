#!/bin/bash
# Experimentos de la parte 4. Guarda los CSV y las salidas en datos/ (los sobrescribe).
# Dura unos 2 minutos. Uso: ./experimentos.sh [programa]      (por defecto ./deposito_rt_alumno)
P=$(realpath "${1:-./deposito_rt_alumno}"); cd "$(dirname "$0")" && mkdir -p datos && cd datos || exit 1
# 1. Lazo: simulación 10 veces más rápida; se pueden lanzar a la vez
$P -x 10 -t 40 -o base.csv > base.txt &
for c in 0.2 0.5 1 2; do $P -x 10 -t 120 -c $c -p 99 -o tc_$c.csv > tc_$c.txt & done
wait
for b in 10 9 8 6 4 2; do $P -x 10 -t 120 -c 0.2 -b $b -p 99 -o hist_$b.csv > hist_$b.txt & done
wait
# 2. Temporización: a velocidad real
$P -t 30 -P 12,8,9 -o avenida.csv > avenida.txt &
$P -t 30 -P 12,8,9 -m 1 > avenida_sondeo.txt &
$P -t 30 > absoluto.txt &
$P -t 30 -r > relativo.txt &
wait
# 3. Latencia con todas las CPU ocupadas. En un servidor compartido, solo con permiso
if [ "$CARGA" = 1 ]; then
    H=(); for _ in $(seq $(($(nproc) + 2))); do sh -c 'while :; do :; done' & H+=($!); done
    $P -t 15 > carga_other.txt
    $P -t 15 -s > carga_fifo.txt 2>&1
    kill "${H[@]}"
fi
grep -H "" *.txt | grep -v ALARMA
