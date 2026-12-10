#!/usr/bin/env bash
# Construye "PDF2PPTXMulti.app" con PyInstaller, igual que las demás apps
# PySide6 de este repositorio (ver macos/notas-rapidas/app_pyside6).
#
# Uso:  chmod +x construir_app.sh && ./construir_app.sh
set -euo pipefail
cd "$(dirname "$0")"

# La app es solo para Apple Silicon y sale para el procesador del Python que la
# construye: se comprueba antes de instalar nada.
fallar() { echo "✖ $*" >&2; exit 1; }
[ "$(uname)" = "Darwin" ] || fallar "Este script construye la app de macOS. En Linux: ../app-linux/construir_app.sh"
command -v python3 >/dev/null 2>&1 || fallar "No encuentro python3. Instálalo desde python.org (3.11 o posterior)."
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
python -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null \
  || fallar "El .venv usa $(python --version 2>&1) y hace falta 3.11 o posterior. Bórralo (rm -rf .venv) y créalo con un Python nuevo."
[ "$(python -c 'import platform; print(platform.machine())')" = "arm64" ] \
  || fallar "El Python del .venv no es de Apple Silicon (¿Intel o Rosetta?). Borra .venv y créalo con un Python arm64."
pip install --quiet --upgrade pip
if [ -f requirements.lock ]; then
  # Versiones exactas: la app sale igual que la última vez que funcionó.
  pip install --quiet -r requirements.lock
  grep -qi '^pyinstaller==' requirements.lock || pip install --quiet pyinstaller
  echo "Dependencias: las de requirements.lock"
else
  pip install --quiet -r requirements.txt pyinstaller
  echo "Sin requirements.lock: se han instalado las últimas versiones compatibles."
  echo "Cuando la app funcione, fíjalas:  .venv/bin/python3 dependencias.py fijar"
fi

# icono.icns se genera desde icono.png si falta o si el png es más reciente (icono nuevo).
if [ -f recursos/icono.png ] && { [ ! -f recursos/icono.icns ] || [ recursos/icono.png -nt recursos/icono.icns ]; }; then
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
# Fuera de build/: ahí dentro manda PyInstaller y no conviene dejarle cosas.
PREPARADAS=".empaquetado/plantillas"
rm -rf .empaquetado && mkdir -p "$PREPARADAS"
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

# ─────────────────────────────────────────────────────────────────────────────
# Lo que tiene que viajar dentro de la app
# ─────────────────────────────────────────────────────────────────────────────
# Cada línea es «origen:destino dentro del paquete». Se comprueba ANTES de
# construir que el origen existe: si falta, es que la copia de trabajo está
# incompleta, y más vale enterarse aquí que con la app ya hecha.
#
# Sin comentarios dentro del array de argumentos: según la versión de bash,
# un «#» ahí dentro puede no tratarse como comentario, y entonces acaba como
# argumento de pyinstaller.
# La fecha y la hora de esta construcción: la ventana «Acerca de» la enseña para
# saber de un vistazo si se está ejecutando la copia nueva.
date "+%Y-%m-%d %H:%M" > .empaquetado/generada.txt

DATOS=(
  ".empaquetado/generada.txt:."
  "$PREPARADAS:motor/plantillas"
  "motor/plantillas_pptx:motor/plantillas_pptx"
  "MANUAL.md:."
  "MANUAL_VSCODE.md:."
  "docs:docs"
)

FALTAN=0
for PAR in "${DATOS[@]}"; do
  ORIGEN="${PAR%%:*}"
  if [ ! -e "$ORIGEN" ]; then
    echo "✖ No encuentro «${ORIGEN}», que tiene que ir dentro de la app."
    FALTAN=1
  fi
done
if [ "$FALTAN" -ne 0 ]; then
  echo
  echo "La copia de trabajo está incompleta: vuelve a descomprimir el zip"
  echo "entero sobre $(pwd) y repite."
  exit 1
fi

ARGS=(--noconfirm --clean --windowed
      --name "PDF2PPTXMulti"
      --osx-bundle-identifier es.umh.isa.pdf2pptxmulti)
for PAR in "${DATOS[@]}"; do
  ARGS+=(--add-data "$PAR")
done

# Las plantillas de python-pptx incrustadas se importan dentro de un try, para
# que el motor valga igual como script suelto. PyInstaller analiza los imports
# del código y no ve los que están dentro de un try: hay que nombrárselo o se
# quedaría fuera, que es justo lo que no queremos que vuelva a pasar.
ARGS+=(--hidden-import motor.plantillas_pptx_incrustadas)
# Los SDK de OpenAI y Google se cargan solo al usarlos: se nombran para que vayan.
ARGS+=(--hidden-import openai --hidden-import google.genai)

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
# Las ecuaciones editables (latex2mathml y mathml2omml) también se importan a
# propósito dentro de una función, y latex2mathml lleva una tabla de símbolos
# como fichero de datos: sin esto, esa casilla fallaría solo en la app empaquetada.
if python -c "import latex2mathml, mathml2omml" 2>/dev/null; then
  ARGS+=(--hidden-import latex2mathml.converter --hidden-import mathml2omml --collect-data latex2mathml)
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
APP="dist/PDF2PPTXMulti.app"

# ─────────────────────────────────────────────────────────────────────────────
# Comprobar lo que ha acabado DENTRO del .app
# ─────────────────────────────────────────────────────────────────────────────
# Esto existe por una tarde entera de arreglos que parecían no funcionar: la
# app se construía «correctamente» y le faltaban ficheros dentro, y no había
# forma de saberlo hasta usarla. Ahora, si falta algo, el script no termina.
echo
echo "Comprobando el contenido del paquete…"
ESENCIALES=(
  "motor/plantillas_pptx/notesMaster.xml"
  "motor/plantillas/clasica.json"
  "MANUAL.md"
  "MANUAL_VSCODE.md"
)
PERDIDOS=0
for RELATIVO in "${ESENCIALES[@]}"; do
  # Pueden estar en Resources o en Frameworks según la versión de PyInstaller,
  # y una de las dos suele ser un enlace a la otra: vale con encontrarlo.
  if [ -e "$APP/Contents/Resources/$RELATIVO" ] || [ -e "$APP/Contents/Frameworks/$RELATIVO" ]; then
    echo "  ✓ $RELATIVO"
  else
    echo "  ✖ $RELATIVO  — NO está dentro de la app"
    PERDIDOS=1
  fi
done
if [ "$PERDIDOS" -ne 0 ]; then
  echo
  echo "La app está incompleta, así que no la doy por buena. Lo que hay dentro:"
  find "$APP/Contents/Resources" -maxdepth 2 | head -40
  exit 1
fi

# La versión mínima de macOS, escrita en el paquete: en un Mac anterior es el
# propio sistema el que avisa. Es la 14 (la que pide Qt) o, si alguna biblioteca
# se compiló para una más nueva, esa. Va antes de firmar: cambia el Info.plist.
MACOS_MINIMO="14.0"
if xcode-select -p >/dev/null 2>&1; then
  PIDEN=$(find "$APP/Contents" -type f \( -name "*.so" -o -name "*.dylib" -o -perm -u+x \) -print0 \
          | { xargs -0 otool -l 2>/dev/null || true; } | awk '$1 == "minos" { print $2 }' | sort -t. -k1,1n -k2,2n | tail -1) || PIDEN=""
  [ -n "$PIDEN" ] && MACOS_MINIMO=$(printf '%s\n%s\n' "$MACOS_MINIMO" "$PIDEN" | sort -t. -k1,1n -k2,2n | tail -1)
fi
plutil -replace LSMinimumSystemVersion -string "$MACOS_MINIMO" "$APP/Contents/Info.plist"
echo "La app pide Apple Silicon y macOS $MACOS_MINIMO o posterior."

IDENTIDAD_FIRMA="${IDENTIDAD_FIRMA:-}"
PERFIL_NOTARIZACION="${PERFIL_NOTARIZACION:-}"

if [ -n "$IDENTIDAD_FIRMA" ]; then
  echo "Firmando con «${IDENTIDAD_FIRMA}»…"
  # --options runtime (runtime endurecido) es obligatorio para notarizar.
  codesign --force --deep --timestamp --options runtime \
           --sign "$IDENTIDAD_FIRMA" "$APP"
  codesign --verify --strict --verbose=2 "$APP"
else
  codesign --force --deep --sign - "$APP"
fi

echo
echo "Listo: $APP"

# ─────────────────────────────────────────────────────────────────────────────
# Para llevarla a otro Mac
# ─────────────────────────────────────────────────────────────────────────────
# Se empaqueta con `ditto`, no con `zip`: un .app lleva enlaces simbólicos y
# atributos que `zip` se come, y al descomprimirlo en el otro Mac la app no
# arranca.
PAQUETE="dist/PDF2PPTXMulti.zip"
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
  echo "  · en macOS 15 o posterior: intentar abrirla y después, en Ajustes del Sistema →"
  echo "    Privacidad y seguridad, pulsar «Abrir igualmente» (en macOS 14: clic derecho → Abrir); o bien"
  echo "  · quitarle la cuarentena:  xattr -dr com.apple.quarantine \"/ruta/PDF2PPTXMulti.app\""
  echo "Para que se abra con doble clic hace falta cuenta de desarrollador de"
  echo "Apple: IDENTIDAD_FIRMA=… PERFIL_NOTARIZACION=… ./construir_app.sh"
fi

# ─────────────────────────────────────────────────────────────────────────────
# La copia instalada, en ~/Applications
# ─────────────────────────────────────────────────────────────────────────────
# Construir deja la app en dist/, pero el Launchpad abre la de ~/Applications. Se
# copia ahí siempre, sin preguntar, y si ya hay una se sobrescribe. Va después de
# notarizar, para que la copia lleve la grapa, y antes del .dmg, para que quede
# instalada aunque el .dmg falle.
DESTINO="$HOME/Applications"
INSTALADA="$DESTINO/PDF2PPTXMulti.app"
PROVISIONAL="$DESTINO/.PDF2PPTXMulti.app.nueva"
ABIERTA=0
pgrep -f "$INSTALADA/Contents/MacOS/" >/dev/null 2>&1 && ABIERTA=1
mkdir -p "$DESTINO"
# Primero a un nombre provisional: si la copia falla, la anterior sigue entera.
rm -rf "$PROVISIONAL"
ditto "$APP" "$PROVISIONAL"
rm -rf "$INSTALADA"
mv "$PROVISIONAL" "$INSTALADA"
echo
echo "Instalada en: $INSTALADA"
if [ "$ABIERTA" -eq 1 ]; then
  echo "La app estaba abierta: ciérrala (Cmd+Q) y vuelve a abrirla para usar la nueva."
fi

# ─────────────────────────────────────────────────────────────────────────────
# El instalador (.dmg)
# ─────────────────────────────────────────────────────────────────────────────
# Con la app ya firmada (y notarizada y grapada, si se pidió), se mete en un .dmg
# con un acceso a Aplicaciones. Lleva la misma firma y el mismo perfil.
export IDENTIDAD_FIRMA PERFIL_NOTARIZACION
echo
./crear_dmg.sh

open dist
