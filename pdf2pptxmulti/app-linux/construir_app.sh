#!/usr/bin/env bash
# Construye PDF2PPTXMulti para Linux (pensado para Debian 13) con PyInstaller, la
# instala para tu usuario (sobrescribiendo la que haya) y deja un paquete .deb.
#
# Uso:  ./construir_app.sh
#
# El código es el mismo que el de macOS: está en ../app-macos y aquí solo van los
# scripts de Linux. Requisitos:
#   sudo apt install python3-venv binutils libxcb-cursor0 libsecret-tools
set -euo pipefail
cd "$(dirname "$0")"
AQUI="$PWD"
FUENTE="$(cd ../app-macos && pwd)"

faltan=()
python3 -c "import venv, ensurepip" 2>/dev/null || faltan+=(python3-venv)
command -v objdump >/dev/null 2>&1 || faltan+=(binutils)
command -v dpkg-deb >/dev/null 2>&1 || faltan+=(dpkg)
# Sin ella PyInstaller no la mete y la ventana no llega a abrirse.
/sbin/ldconfig -p 2>/dev/null | grep "libxcb-cursor.so.0" >/dev/null || faltan+=(libxcb-cursor0)
if [ "${#faltan[@]}" -gt 0 ]; then
  echo "Faltan paquetes del sistema: ${faltan[*]}" >&2
  echo "Instálalos con:  sudo apt install ${faltan[*]}" >&2
  exit 1
fi

# Entorno propio (Debian no deja usar pip fuera de uno). No se comparte con el
# de ../app-macos.
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
pip install --quiet --upgrade pip
pip install --quiet -r "$FUENTE/requirements.txt" pyinstaller

rm -rf build dist .empaquetado
PREPARADAS="$AQUI/.empaquetado/plantillas"
mkdir -p "$PREPARADAS"
cp -R "$FUENTE"/motor/plantillas/. "$PREPARADAS"/

# Tus plantillas viajan dentro de la app, igual que en macOS.
MIAS=$(cd "$FUENTE" && python -B -c "import ajustes; print(ajustes.Ajustes().carpeta('carpeta_plantillas'))" 2>/dev/null || true)
if [ -n "$MIAS" ] && [ -d "$MIAS" ]; then
  find "$MIAS" -maxdepth 1 -name "*.json" -exec cp {} "$PREPARADAS"/ \;
  if [ -d "$MIAS/perfiles" ]; then
    mkdir -p "$PREPARADAS/perfiles"
    find "$MIAS/perfiles" -maxdepth 1 -name "*.json" -exec cp {} "$PREPARADAS/perfiles"/ \;
  fi
fi
echo "Plantillas que irán dentro de la app: $(find "$PREPARADAS" -maxdepth 1 -name "*.json" | wc -l | tr -d " ")"

date "+%Y-%m-%d %H:%M" > .empaquetado/generada.txt

ARGS=(--noconfirm --clean --windowed
      --name PDF2PPTXMulti
      --paths "$FUENTE"
      --distpath "$AQUI/dist" --workpath "$AQUI/build" --specpath "$AQUI/build")

# «origen:destino». Con rutas absolutas: las relativas se tomarían desde build/.
DATOS=(
  "$AQUI/.empaquetado/generada.txt:."
  "$PREPARADAS:motor/plantillas"
  "$FUENTE/motor/plantillas_pptx:motor/plantillas_pptx"
  "$FUENTE/recursos/icono-linux.png:recursos"
  "$FUENTE/MANUAL.md:."
  "$FUENTE/MANUAL_VSCODE.md:."
  "$AQUI/MANUAL_LINUX.md:."
  "$FUENTE/docs:docs"
)
for PAR in "${DATOS[@]}"; do
  if [ ! -e "${PAR%%:*}" ]; then
    echo "No encuentro ${PAR%%:*}, que tiene que ir dentro de la app." >&2
    exit 1
  fi
  ARGS+=(--add-data "$PAR")
done

ARGS+=(--hidden-import motor.plantillas_pptx_incrustadas)
# Los SDK de OpenAI y Google se cargan solo al usarlos: se nombran para que vayan.
ARGS+=(--hidden-import openai --hidden-import google.genai)
ARGS+=(--add-data "$(python -c "import os.path, pptx; print(os.path.join(os.path.dirname(pptx.__file__), 'templates'))"):pptx/templates")
if python -c "import pymupdf" 2>/dev/null; then
  ARGS+=(--hidden-import pymupdf --collect-binaries pymupdf)
fi

# Las ecuaciones editables (latex2mathml y mathml2omml) también se importan a
# propósito dentro de una función, y latex2mathml lleva una tabla de símbolos
# como fichero de datos: sin esto, esa casilla fallaría solo en la app empaquetada.
if python -c "import latex2mathml, mathml2omml" 2>/dev/null; then
  ARGS+=(--hidden-import latex2mathml.converter --hidden-import mathml2omml --collect-data latex2mathml)
fi

pyinstaller "${ARGS[@]}" "$FUENTE/main.py"

APP="$AQUI/dist/PDF2PPTXMulti"
echo
echo "Comprobando el contenido del paquete…"
for RELATIVO in motor/plantillas_pptx/notesMaster.xml motor/plantillas/clasica.json \
                recursos/icono-linux.png MANUAL.md MANUAL_LINUX.md; do
  if [ ! -e "$APP/_internal/$RELATIVO" ]; then
    echo "  Falta $RELATIVO dentro de la app: no la doy por buena." >&2
    exit 1
  fi
  echo "  ✓ $RELATIVO"
done

echo
./instalar.sh
echo
./crear_deb.sh
