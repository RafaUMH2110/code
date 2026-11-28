#!/bin/bash
# prioridad.sh — por qué un trabajo arranca antes que otro.
echo "== Pesos configurados en el clúster =="
sprio -w

echo
echo "== Desglose de la prioridad de los trabajos pendientes =="
sprio -l | head -20

echo
echo "== Reparto equitativo (fairshare) de mi cuenta =="
# EffectvUsage por encima de NormShares significa que vas por delante
# de lo que te corresponde: tu factor de fairshare bajará.
sshare -U -o Account,User,RawShares,NormShares,RawUsage,EffectvUsage,FairShare

echo
echo "== Salud del planificador =="
sdiag | sed -n '1,25p'
# "Last queue length" alto y "Mean cycle" creciente indican un controlador saturado.
