#!/bin/bash
#SBATCH --job-name=agregar
#SBATCH --partition=batch
#SBATCH --ntasks=1
#SBATCH --mem=1G
#SBATCH --time=00:10:00
#SBATCH --output=salidas/%x_%j.out
# Reúne los JSON del barrido y ordena los casos por la métrica obtenida.

python3 - <<'PY'
import glob, json
casos = [json.load(open(f)) for f in sorted(glob.glob("resultados/caso_*.json"))]
casos.sort(key=lambda c: c["metrica"], reverse=True)
print(f"{len(casos)} casos completados\n")
print(f"{'idx':>4} {'tasa':>7} {'lotes':>6} {'capas':>6} {'metrica':>10}")
for c in casos[:5]:
    print(f"{c['indice']:>4} {c['tasa']:>7} {c['lotes']:>6} {c['capas']:>6} {c['metrica']:>10.6f}")
json.dump(casos, open("resultados/resumen.json", "w"), ensure_ascii=False, indent=1)
PY
