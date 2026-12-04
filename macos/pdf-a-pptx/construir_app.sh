#!/usr/bin/env bash
# Construye "PDF a PPTX.app" con PyInstaller, igual que las demás apps
# PySide6 de este repositorio (ver macos/notas-rapidas/app_pyside6).
#
# Uso:  chmod +x construir_app.sh && ./construir_app.sh
set -euo pipefail
cd "$(dirname "$0")"

[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt pyinstaller

# recursos/icono.icns ya incluido; si faltara, se genera desde icono.png
if [ ! -f recursos/icono.icns ] && [ -f recursos/icono.png ]; then
  rm -rf recursos/icono.iconset && mkdir recursos/icono.iconset
  for s in 16 32 128 256 512; do
    sips -z $s $s             recursos/icono.png --out "recursos/icono.iconset/icon_${s}x${s}.png"    >/dev/null
    sips -z $((s*2)) $((s*2)) recursos/icono.png --out "recursos/icono.iconset/icon_${s}x${s}@2x.png" >/dev/null
  done
  iconutil -c icns recursos/icono.iconset -o recursos/icono.icns && rm -rf recursos/icono.iconset
fi

rm -rf build dist ./*.spec
ARGS=(--noconfirm --clean --windowed
      --name "PDF a PPTX"
      --osx-bundle-identifier es.umh.isa.pdf-a-pptx
      --add-data "motor/plantillas:motor/plantillas"
      # python-pptx lleva sus propias plantillas XML (templates/notesMaster.xml
      # y compañía) como datos del paquete. PyInstaller no las ve al analizar
      # el código, así que sin esto la app empaquetada se construye bien pero
      # revienta al escribir las notas del ponente:
      #   FileNotFoundError: .../pptx/oxml/../templates/notesMaster.xml
      --collect-data pptx)

# PyMuPDF se importa a propósito de forma dinámica (es opcional), así que
# PyInstaller no lo ve al analizar el código: hay que nombrarlo a mano o la
# app empaquetada se quedaría sin figuras vectoriales.
if python -c "import pymupdf" 2>/dev/null; then
  ARGS+=(--hidden-import pymupdf --collect-binaries pymupdf)
elif python -c "import fitz" 2>/dev/null; then
  ARGS+=(--hidden-import fitz --collect-binaries fitz)
fi
[ -f recursos/icono.icns ] && ARGS+=(--icon recursos/icono.icns)

pyinstaller "${ARGS[@]}" main.py

# Firma ad-hoc: suficiente para ejecutarla en ESTE Mac. Para repartirla a otros
# Macs hace falta una cuenta de desarrollador de Apple y notarización aparte.
codesign --force --deep --sign - "dist/PDF a PPTX.app"

echo
echo "Listo: dist/PDF a PPTX.app"

# Si ya hay una copia instalada, hay que sustituirla: construir deja la nueva en
# dist/, y quien abre la app desde el Launchpad sigue ejecutando la vieja. Es
# fácil creer que un arreglo no ha funcionado cuando lo que pasa es esto.
INSTALADA="$HOME/Applications/PDF a PPTX.app"
if [ -d "$INSTALADA" ]; then
  echo
  echo "Ya tienes una copia en $INSTALADA."
  if [ -t 0 ]; then
    read -r -p "¿La sustituyo por la recién construida? [S/n] " RESPUESTA
  else
    RESPUESTA="n"
  fi
  case "${RESPUESTA:-S}" in
    [SsYy]*)
      rm -rf "$INSTALADA"
      cp -R "dist/PDF a PPTX.app" "$INSTALADA"
      echo "Sustituida: $INSTALADA"
      ;;
    *)
      echo "No la he tocado. Para hacerlo a mano:"
      echo "  rm -rf \"$INSTALADA\" && cp -R \"$PWD/dist/PDF a PPTX.app\" \"$INSTALADA\""
      ;;
  esac
fi

open dist
