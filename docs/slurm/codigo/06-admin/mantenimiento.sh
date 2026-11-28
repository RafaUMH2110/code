#!/bin/bash
# Operaciones habituales de administración. Cada bloque es independiente.

# --- Estado y diagnóstico ---------------------------------------------------
sinfo -R                                   # por qué está caído o drenado cada nodo
scontrol show node nodo01                  # detalle de un nodo
sdiag                                      # salud del planificador
scontrol show config | grep -i backfill    # configuración en vigor

# --- Nodos ------------------------------------------------------------------
scontrol update NodeName=nodo03 State=DRAIN Reason="cambio de disco $(date +%F)"
scontrol update NodeName=nodo03 State=RESUME             # al terminar
scontrol reboot ASAP nextstate=RESUME reason="núcleo" nodo[01-04]

# --- Trabajos ---------------------------------------------------------------
scontrol hold 1234                                       # retener
scontrol release 1234
scontrol update JobId=1234 TimeLimit=+02:00:00           # ampliar el tiempo
scontrol update JobId=1234 Partition=urgente Priority=100000
scontrol requeue 1234
scancel --state=PENDING --user=alu01                     # cancelar en bloque
scancel --nodelist=nodo03                                # vaciar un nodo

# --- Reservas ---------------------------------------------------------------
# Parada de mantenimiento del sábado: nadie entra y los trabajos no se solapan.
scontrol create reservation ReservationName=mant_sabado \
    starttime=2026-12-05T08:00:00 duration=480 nodes=ALL \
    flags=maint,ignore_jobs user=root
# Aula reservada para una práctica (los alumnos no tienen que indicar nada
# gracias a la marca magnetic).
scontrol create reservation ReservationName=practica_arp \
    starttime=2026-12-10T15:00:00 duration=180 nodecnt=4 \
    accounts=arp flags=magnetic
scontrol show reservation
scontrol delete ReservationName=practica_arp

# --- Cambios de configuración ----------------------------------------------
scontrol reconfigure        # relee slurm.conf sin matar los trabajos en curso
