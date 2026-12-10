#!/usr/bin/env bash
# Pone en main.py la fecha y hora REALES (hora de España) de la última modificación:
# en la cabecera y en la constante que se imprime al arrancar.
#
#   ./sellar_modificacion.sh
#
# Se ejecuta justo antes de entregar cambios. La hora sale del reloj del sistema,
# nunca se escribe a mano: así no se adelanta ni se queda atrás.
set -euo pipefail
cd "$(dirname "$0")"
AHORA="$(TZ=Europe/Madrid date '+%Y-%m-%d %H:%M')"
python3 - "$AHORA" <<'PY'
import re
import sys
from pathlib import Path

ahora = sys.argv[1]
ruta = Path("main.py")
texto = ruta.read_text(encoding="utf-8")
texto, n1 = re.subn(r"Última modificación: [0-9-]+ [0-9:]+ \(hora de España\)",
                    f"Última modificación: {ahora} (hora de España)", texto)
texto, n2 = re.subn(r'"última modificación [0-9-]+ [0-9:]+"',
                    f'"última modificación {ahora}"', texto)
if (n1, n2) != (1, 1):
    sys.exit("main.py no tiene las dos marcas de «última modificación» esperadas")
ruta.write_text(texto, encoding="utf-8")
print(f"main.py: última modificación {ahora}")
PY
