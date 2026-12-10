#!/usr/bin/env bash
# Arranca PDF2PPTXMulti con el entorno virtual del propio proyecto (.venv), el mismo
# que usa VS Code (ver .vscode/settings.json: python.defaultInterpreterPath).
#
#   ./ejecutar.sh              abre la app
#   ./ejecutar.sh --comprobar  solo comprueba el entorno y sale
#
# No crea ningún entorno ni instala nada: si algo falta, lo dice y cómo arreglarlo.
set -euo pipefail

AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="$AQUI/.venv/bin/python3"

if [[ ! -x "$PYTHON" ]]; then
    echo "No encuentro el entorno virtual del proyecto: $AQUI/.venv" >&2
    echo "Créalo una sola vez (VS Code usa este mismo):" >&2
    echo "    python3 -m venv .venv && .venv/bin/python3 -m pip install -r requirements.txt" >&2
    exit 1
fi

# Dependencias imprescindibles (el nombre del módulo, no el del paquete de pip).
FALTAN="$("$PYTHON" - <<'PY'
import importlib.util
modulos = {"PySide6": "PySide6-Essentials", "anthropic": "anthropic", "openai": "openai",
           "google.genai": "google-genai", "pypdf": "pypdf", "pptx": "python-pptx"}
def falta(modulo):
    try:
        return importlib.util.find_spec(modulo) is None
    except ModuleNotFoundError:  # no está ni el paquete «google»
        return True
print(" ".join(p for m, p in modulos.items() if falta(m)))
PY
)"
if [[ -n "$FALTAN" ]]; then
    echo "Al entorno .venv le faltan: $FALTAN" >&2
    echo "Instálalas con:  $PYTHON -m pip install -r $AQUI/requirements.txt" >&2
    exit 1
fi

if [[ "${1:-}" == "--comprobar" ]]; then
    "$PYTHON" - <<'PY'
import sys, pptx
print("Intérprete:", sys.executable)
print("Python:", sys.version.split()[0], "· python-pptx", pptx.__version__)
print("Entorno correcto: todas las dependencias están en .venv")
PY
    "$PYTHON" "$AQUI/dependencias.py" comprobar || true
    exit 0
fi

cd "$AQUI"
exec "$PYTHON" main.py "$@"
