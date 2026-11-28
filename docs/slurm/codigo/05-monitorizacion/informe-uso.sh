#!/bin/bash
# informe-uso.sh [inicio] [fin] — consumo del grupo en un periodo (requiere slurmdbd).
INI=${1:-$(date -d 'first day of last month' +%F)}
FIN=${2:-$(date +%F)}

echo "== Horas de CPU por cuenta y usuario ($INI a $FIN) =="
sreport cluster AccountUtilizationByUser start="$INI" end="$FIN" -t hours

echo
echo "== Top de usuarios por tiempo de CPU =="
sreport user top start="$INI" end="$FIN" TopCount=10 -t hours

echo
echo "== Utilización del clúster (incluye tiempo ocioso y reservado) =="
sreport cluster utilization start="$INI" end="$FIN" -t percent

echo
echo "== Mis trabajos del periodo =="
sacct -S "$INI" -E "$FIN" -X \
      --format=JobID,JobName%18,Partition,AllocTRES%40,Elapsed,State,ExitCode
