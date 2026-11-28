#!/bin/bash
# eficiencia.sh <jobid> — resumen de uso de CPU y memoria de un trabajo terminado.
# Equivalente casero de "seff" usando solo sacct, por si seff no está instalado.
set -euo pipefail
JOB=${1:?Uso: eficiencia.sh <jobid>}

# -X da la fila de la asignación; sin -X se incluyen los pasos, que es donde
# viven los contadores de uso (TotalCPU y MaxRSS salen a cero con -X).
leer()  { sacct -j "$JOB" -X -n -P -o "$1" | head -1; }
leer2() { sacct -j "$JOB"    -n -P -o "$1" | head -1; }

estado=$(leer State);      tlim=$(leer Timelimit)
elapsed=$(leer ElapsedRaw); cpus=$(leer AllocCPUS)
tcpu=$(leer2 TotalCPU);    alloc=$(leer AllocTRES)
# MaxRSS vive en los pasos, no en la asignación: se toma el máximo de todos.
maxrss=$(sacct -j "$JOB" -n -P -o MaxRSS --units=M | tr -d 'M' | sort -gr | head -1)
reqmem=$(leer ReqMem)

# TotalCPU viene como [DD-]HH:MM:SS[.mmm]: se pasa a segundos.
a_seg() { awk -F'[-:]' '{n=NF; s=$n; if(n>1) s+=$(n-1)*60; if(n>2) s+=$(n-2)*3600;
                         if(n>3) s+=$(n-3)*86400; print s}' <<<"${1%%.*}"; }
cpu_s=$(a_seg "$tcpu")
mural=$(( elapsed * cpus ))

printf 'Trabajo %s · estado %s\n' "$JOB" "$estado"
printf '  Tiempo     : %s de %s solicitado\n' "$(leer Elapsed)" "$tlim"
printf '  CPU        : %s de %s:%02d:%02d reservadas' "$tcpu" \
       $((mural/3600)) $((mural%3600/60)) $((mural%60))
[ "$mural" -gt 0 ] && printf '  -> eficiencia %.1f%%' "$(bc -l <<<"100*$cpu_s/$mural")"
printf '\n  Memoria    : pico %s MiB de %s solicitados\n' "${maxrss:-?}" "$reqmem"
printf '  Reservado  : %s\n' "$alloc"
echo
echo "Si la eficiencia de CPU es baja, el programa no está usando las CPU pedidas."
echo "Si el pico de memoria es muy inferior al solicitado, baja --mem y entrarás antes."
