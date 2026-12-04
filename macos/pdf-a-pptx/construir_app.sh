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

# ─────────────────────────────────────────────────────────────────────────────
# Las plantillas que viajan dentro de la app
# ─────────────────────────────────────────────────────────────────────────────
# Las incorporadas están en motor/plantillas/, pero las que hayas creado tú
# viven en tu carpeta de plantillas, fuera del programa. En otro Mac esa carpeta
# no existe, así que se juntan aquí las dos en una carpeta de preparación y es
# esa la que se empaqueta: la app se lleva TODAS las plantillas que ves ahora.
PREPARADAS="build/plantillas"
rm -rf "$PREPARADAS" && mkdir -p "$PREPARADAS"
cp -R motor/plantillas/. "$PREPARADAS"/

# La carpeta que usa la app de verdad está en sus preferencias; si no se puede
# leer (otro equipo, QSettings vacío), vale la que trae el motor por defecto.
MIAS=$(python -c "import ajustes; print(ajustes.Ajustes().carpeta('carpeta_plantillas'))" 2>/dev/null \
       || python -c "import motor; print(motor.DIR_PLANTILLAS)" 2>/dev/null || true)
if [ -n "$MIAS" ] && [ -d "$MIAS" ]; then
  # `find`, no `cp *.json`: si no hay ninguna, un glob sin expandir rompería.
  CUANTAS=$(find "$MIAS" -maxdepth 1 -name "*.json" | wc -l | tr -d " ")
  if [ "$CUANTAS" -gt 0 ]; then
    find "$MIAS" -maxdepth 1 -name "*.json" -exec cp {} "$PREPARADAS"/ \;
    echo "Se llevan $CUANTAS plantilla(s) tuya(s) de $MIAS"
  fi
  if [ -d "$MIAS/perfiles" ]; then
    mkdir -p "$PREPARADAS/perfiles"
    find "$MIAS/perfiles" -maxdepth 1 -name "*.json" -exec cp {} "$PREPARADAS/perfiles"/ \;
    echo "…y tus perfiles"
  fi
fi
echo "Plantillas que irán dentro de la app: $(find "$PREPARADAS" -maxdepth 1 -name "*.json" | wc -l | tr -d " ")"

ARGS=(--noconfirm --clean --windowed
      --name "PDF a PPTX"
      --osx-bundle-identifier es.umh.isa.pdf-a-pptx
      --add-data "$PREPARADAS:motor/plantillas"
      # La copia de respaldo de las plantillas XML de python-pptx. Va por el
      # mismo camino que las nuestras, que es el que sabemos que funciona
      # dentro del .app (ver motor/plantillas_pptx/LEEME.md).
      --add-data "motor/plantillas_pptx:motor/plantillas_pptx"
      # Los manuales viajan dentro de la app: el menú Ayuda los abre desde
      # ahí. Sin esto, una app copiada a ~/Applications se queda sin ayuda.
      --add-data "MANUAL.md:."
      --add-data "MANUAL_VSCODE.md:."
      --add-data "docs:docs")

# python-pptx guarda sus plantillas XML (templates/notesMaster.xml y compañía)
# como DATOS del paquete y las abre en tiempo de ejecución a partir de
# `__file__`. `--collect-data pptx` las mete en el paquete, pero en un .app de
# macOS pueden acabar en Contents/Resources mientras el código va a
# Contents/Frameworks, que es donde python-pptx mira: la app se construye bien
# y falla al escribir las notas del ponente. Con destino explícito van justo
# donde se las espera. (El motor sabe buscarlas en los dos sitios de todas
# formas; esto es para que no tenga que hacerlo.)
PLANTILLAS_PPTX=$(python -c "import os.path, pptx; print(os.path.join(os.path.dirname(pptx.__file__), 'templates'))")
if [ -d "$PLANTILLAS_PPTX" ]; then
  ARGS+=(--add-data "$PLANTILLAS_PPTX:pptx/templates")
else
  echo "Aviso: no encuentro las plantillas de python-pptx; las notas del ponente podrían no salir."
fi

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

# ─────────────────────────────────────────────────────────────────────────────
# Firma
# ─────────────────────────────────────────────────────────────────────────────
# Sin identidad de desarrollador, firma ad-hoc: vale para ESTE Mac. Con ella,
# firma de verdad y, si además hay perfil de notarización, se notariza, que es
# lo único que hace que la app se abra en otro Mac con un doble clic.
#
#   IDENTIDAD_FIRMA="Developer ID Application: Nombre (EQUIPO)" ./construir_app.sh
#   PERFIL_NOTARIZACION=mi-perfil IDENTIDAD_FIRMA="…" ./construir_app.sh
#
# El perfil se crea una vez con:
#   xcrun notarytool store-credentials mi-perfil --apple-id … --team-id … \
#         --password <contraseña de aplicación>
APP="dist/PDF a PPTX.app"
IDENTIDAD_FIRMA="${IDENTIDAD_FIRMA:-}"
PERFIL_NOTARIZACION="${PERFIL_NOTARIZACION:-}"

if [ -n "$IDENTIDAD_FIRMA" ]; then
  echo "Firmando con «$IDENTIDAD_FIRMA»…"
  # --options runtime (runtime endurecido) es obligatorio para notarizar.
  codesign --force --deep --timestamp --options runtime \
           --sign "$IDENTIDAD_FIRMA" "$APP"
  codesign --verify --strict --verbose=2 "$APP"
else
  codesign --force --deep --sign - "$APP"
fi

echo
echo "Listo: $APP"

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
      cp -R "$APP" "$INSTALADA"
      echo "Sustituida: $INSTALADA"
      ;;
    *)
      echo "No la he tocado. Para hacerlo a mano:"
      echo "  rm -rf \"$INSTALADA\" && cp -R \"$PWD/$APP\" \"$INSTALADA\""
      ;;
  esac
fi

# ─────────────────────────────────────────────────────────────────────────────
# Para llevarla a otro Mac
# ─────────────────────────────────────────────────────────────────────────────
# Se empaqueta con `ditto`, no con `zip`: un .app lleva enlaces simbólicos y
# atributos que `zip` se come, y al descomprimirlo en el otro Mac la app no
# arranca.
PAQUETE="dist/PDF a PPTX.zip"
ditto -c -k --sequesterRsrc --keepParent "$APP" "$PAQUETE"
echo "Para copiar a otro Mac: $PAQUETE"

if [ -n "$PERFIL_NOTARIZACION" ] && [ -n "$IDENTIDAD_FIRMA" ]; then
  echo
  echo "Notarizando (esto tarda unos minutos)…"
  if xcrun notarytool submit "$PAQUETE" --keychain-profile "$PERFIL_NOTARIZACION" --wait; then
    # La grapa va en la app, y luego se vuelve a empaquetar para que el .zip
    # la lleve: así el otro Mac no necesita conexión para comprobarla.
    xcrun stapler staple "$APP"
    rm -f "$PAQUETE"
    ditto -c -k --sequesterRsrc --keepParent "$APP" "$PAQUETE"
    echo "Notarizada y grapada. En otro Mac se abre con doble clic."
  else
    echo "La notarización ha fallado; mira el informe que da notarytool."
  fi
elif [ -n "$IDENTIDAD_FIRMA" ]; then
  echo
  echo "Firmada pero SIN notarizar: macOS seguirá avisando en otro Mac."
  echo "Para notarizarla, vuelve a lanzar esto con PERFIL_NOTARIZACION=…"
else
  echo
  echo "Firma ad-hoc. En otro Mac, macOS la bloqueará la primera vez; ahí hay que:"
  echo "  · abrirla con clic derecho → Abrir, y confirmar; o bien"
  echo "  · quitarle la cuarentena:  xattr -dr com.apple.quarantine \"/ruta/PDF a PPTX.app\""
  echo "Para que se abra con doble clic hace falta cuenta de desarrollador de"
  echo "Apple: IDENTIDAD_FIRMA=… PERFIL_NOTARIZACION=… ./construir_app.sh"
fi

open dist
