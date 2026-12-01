#!/bin/bash
# API REST de SLURM (slurmrestd). Útil para portales web y automatización.
# Requisitos: slurmrestd en marcha y AuthAltTypes=auth/jwt en slurm.conf.
set -euo pipefail

SRV=${SRV:-http://cabeza:6820}
V=${V:-v0.0.41}            # la versión del API depende de la versión de SLURM

# 1) Token JWT (caduca a los 1800 s por defecto).
unset SLURM_JWT
export $(scontrol token lifespan=3600)
CAB=(-H "X-SLURM-USER-TOKEN: $SLURM_JWT")

# 2) Consultas de solo lectura.
curl -s "${CAB[@]}" "$SRV/slurm/$V/diag"  | jq '.statistics.schedule_cycle_mean'
curl -s "${CAB[@]}" "$SRV/slurm/$V/nodes" | jq -r '.nodes[] | "\(.name) \(.state[]) \(.alloc_cpus)/\(.cpus)"'
curl -s "${CAB[@]}" "$SRV/slurm/$V/jobs"  | jq -r '.jobs[] | select(.job_state[]=="RUNNING") | "\(.job_id) \(.name) \(.user_name)"'

# 3) Envío de un trabajo.
curl -s "${CAB[@]}" -H 'Content-Type: application/json' \
     -X POST "$SRV/slurm/$V/job/submit" -d @- <<'JSON' | jq '.job_id'
{
  "job": {
    "name": "desde-api",
    "partition": "batch",
    "tasks": 1,
    "cpus_per_task": 2,
    "memory_per_cpu": {"number": 512, "set": true},
    "time_limit": {"number": 10, "set": true},
    "current_working_directory": "/home/alumno",
    "environment": ["PATH=/usr/bin:/bin"],
    "standard_output": "/home/alumno/api_%j.out"
  },
  "script": "#!/bin/bash\nsrun hostname\n"
}
JSON

# 4) Cancelación.
# curl -s "${CAB[@]}" -X DELETE "$SRV/slurm/$V/job/1234"

# 5) Contabilidad (ruta slurmdb).
curl -s "${CAB[@]}" "$SRV/slurmdb/$V/jobs?users=alumno" | jq '.jobs | length'
