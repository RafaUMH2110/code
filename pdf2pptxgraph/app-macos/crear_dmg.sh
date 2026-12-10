#!/usr/bin/env bash
# Crea "dist/PDF2PPTXGraph.dmg": el instalador de siempre, con la app y un acceso a
# «Aplicaciones» para arrastrarla, en una ventana con instrucción y flecha.
#
#   ./crear_dmg.sh                  a partir de dist/PDF2PPTXGraph.app ya construida
#   DMG_SENCILLO=1 ./crear_dmg.sh   sin decorar la ventana (solo la app y el acceso)
#
# La ventana la dibujan fondo_dmg.py (el fondo) y dmg_ajustes.py (tamaño y posición de
# los iconos) con `dmgbuild`, que se instala solo en el .venv la primera vez. Si algo de
# eso falla, el script lo dice y crea el .dmg sencillo de siempre: nunca se queda sin él.
#
# ./construir_app.sh lo lanza solo al terminar, así que normalmente no hace falta
# llamarlo a mano. Sirve para rehacer el .dmg sin reconstruir la app.
#
# El .dmg sencillo se crea con `diskutil image create from` (macOS 14 o posterior). No
# se usa `hdiutil create`, obsoleto: si este Mac no tiene la orden, el script lo dice
# y termina. (`dmgbuild` sí usa hdiutil por dentro: es la herramienta de siempre para
# esto, y lo que hace falta para colocar los iconos.)
#
# Con los mismos datos que construir_app.sh, firma y notariza el .dmg:
#   IDENTIDAD_FIRMA="Developer ID Application: Nombre (EQUIPO)"
#   PERFIL_NOTARIZACION=mi-perfil     (perfil de `xcrun notarytool store-credentials`)
# Sin ellos, el .dmg sale sin firmar y la app dentro lleva la firma que tuviera.
set -euo pipefail
cd "$(dirname "$0")"
# Con el entorno de la app (donde se instala dmgbuild), aunque se llame suelto.
if [ -f .venv/bin/activate ]; then source .venv/bin/activate; fi

NOMBRE="PDF2PPTXGraph"
APP="dist/$NOMBRE.app"
DMG="dist/$NOMBRE.dmg"
PREPARADO="dist/.dmg-contenido"
IDENTIDAD_FIRMA="${IDENTIDAD_FIRMA:-}"
PERFIL_NOTARIZACION="${PERFIL_NOTARIZACION:-}"

if [ "$(uname)" != "Darwin" ]; then
  echo "Un .dmg solo se puede crear en macOS (diskutil)." >&2
  exit 1
fi
if [ ! -d "$APP" ]; then
  echo "No encuentro $APP. Constrúyela antes con ./construir_app.sh" >&2
  exit 1
fi

# ── El .dmg con la ventana decorada (dmgbuild) ──────────────────────────────
crear_decorado() {
  command -v dmgbuild >/dev/null 2>&1 || python3 -m pip install -q dmgbuild >/dev/null 2>&1 || return 1
  command -v dmgbuild >/dev/null 2>&1 || return 1
  local fondo="dist/.dmg-fondo" imagen nota=""
  rm -rf "$fondo"
  # Sin firma de desarrollador, la ventana avisa de cómo abrirla la primera vez.
  nota="Requiere un Mac con Apple Silicon y macOS 14 o posterior."
  if [ -z "$IDENTIDAD_FIRMA" ]; then
    nota="$nota"$'\n'"¿Bloqueada? Ajustes del Sistema → Privacidad y seguridad → Abrir igualmente."
  fi
  python3 fondo_dmg.py "$fondo" "$NOMBRE" --nota "$nota" || return 1
  imagen="$fondo/fondo.png"
  # Un solo fichero con las dos resoluciones: nítido también en pantallas Retina.
  if command -v tiffutil >/dev/null 2>&1 \
     && tiffutil -cathidpicheck "$fondo/fondo.png" "$fondo/fondo@2x.png" -out "$fondo/fondo.tiff" >/dev/null 2>&1; then
    imagen="$fondo/fondo.tiff"
  fi
  local extra=()
  if [ -f recursos/icono.icns ]; then extra=(-D "icono=recursos/icono.icns"); fi
  rm -f "$DMG"
  echo "Creando ${DMG} con dmgbuild (ventana con instrucción y flecha)…"
  dmgbuild -s dmg_ajustes.py -D "app=$APP" -D "fondo=$imagen" ${extra[@]+"${extra[@]}"} "$NOMBRE" "$DMG" >/dev/null || return 1
  rm -rf "$fondo"
  [ -f "$DMG" ]
}

# ── El .dmg sencillo: la app y el acceso a /Applications, sin decorar ────────
crear_sencillo() {
  rm -rf "$PREPARADO" "$DMG"
  mkdir -p "$PREPARADO"
  # ditto, no cp: conserva enlaces simbólicos, atributos y la grapa de notarización.
  ditto "$APP" "$PREPARADO/$NOMBRE.app"
  ln -s /Applications "$PREPARADO/Applications"

  # Icono del volumen (opcional; hace falta SetFile, de las herramientas de Xcode).
  if [ -f recursos/icono.icns ] && command -v SetFile >/dev/null 2>&1; then
    cp recursos/icono.icns "$PREPARADO/.VolumeIcon.icns"
    SetFile -a C "$PREPARADO" || true
  fi

  # ── El .dmg, comprimido y de solo lectura ───────────────────────────────────
  # Pedir la ayuda no crea nada; sirve para saber si este Mac tiene la orden.
  if ! diskutil image create from --help >/dev/null 2>&1; then
    echo "Este Mac no tiene «diskutil image create from» (hace falta macOS 14 o posterior)." >&2
    rm -rf "$PREPARADO"
    exit 1
  fi

  echo "Creando ${DMG} con diskutil…"
  # UDZO: comprimido (zlib) y de solo lectura, el que abre cualquier Mac. El nombre
  # del volumen hay que darlo: si no, se tomaría el de la carpeta de preparación.
  diskutil image create from --format UDZO --volumeName "$NOMBRE" \
           "$PREPARADO" "$DMG" >/dev/null
  rm -rf "$PREPARADO"
}

if [ "${DMG_SENCILLO:-}" = 1 ]; then
  crear_sencillo
elif crear_decorado; then
  echo "Ventana del .dmg decorada."
else
  echo "No se ha podido decorar la ventana del .dmg (dmgbuild, Pillow o el fondo); se crea el sencillo." >&2
  rm -rf "$DMG" dist/.dmg-fondo
  crear_sencillo
fi

# ── Firma ───────────────────────────────────────────────────────────────────
if [ -n "$IDENTIDAD_FIRMA" ]; then
  echo "Firmando el .dmg con «${IDENTIDAD_FIRMA}»…"
  codesign --force --timestamp --sign "$IDENTIDAD_FIRMA" "$DMG"
  codesign --verify --verbose=2 "$DMG"
fi

# ── Comprobación: se monta y lleva lo que debe ──────────────────────────────
hdiutil verify "$DMG" >/dev/null
PUNTO="$(mktemp -d)"
desmontar() {
  diskutil eject "$PUNTO" >/dev/null 2>&1 || hdiutil detach "$PUNTO" -quiet >/dev/null 2>&1 || true
  rmdir "$PUNTO" 2>/dev/null || true
}
trap desmontar EXIT
# Para montar también se prefiere diskutil; hdiutil solo si este Mac no admite
# alguna de las opciones.
diskutil image attach --readOnly --nobrowse --mountPoint "$PUNTO" "$DMG" >/dev/null 2>&1 \
  || hdiutil attach "$DMG" -readonly -nobrowse -noverify -mountpoint "$PUNTO" -quiet
if [ -d "$PUNTO/$NOMBRE.app" ] && [ -L "$PUNTO/Applications" ]; then
  echo "Comprobado: el .dmg se monta y lleva la app y el acceso a Aplicaciones."
else
  echo "El .dmg no lleva lo esperado (la app y el acceso a Aplicaciones)." >&2
  exit 1
fi
desmontar
trap - EXIT

# ── Notarización ────────────────────────────────────────────────────────────
if [ -n "$PERFIL_NOTARIZACION" ] && [ -n "$IDENTIDAD_FIRMA" ]; then
  echo
  echo "Notarizando el .dmg (esto tarda unos minutos)…"
  if xcrun notarytool submit "$DMG" --keychain-profile "$PERFIL_NOTARIZACION" --wait; then
    xcrun stapler staple "$DMG"
    echo "Notarizado y grapado: se abre con doble clic en cualquier Mac."
  else
    echo "La notarización ha fallado; mira el informe que da notarytool." >&2
  fi
elif [ -n "$IDENTIDAD_FIRMA" ]; then
  echo "Firmado pero SIN notarizar: macOS seguirá avisando en otro Mac."
else
  echo
  echo "Sin firma de desarrollador: al abrir la app desde el .dmg en otro Mac, macOS"
  echo "la bloqueará la primera vez. Arrástrala a Aplicaciones y después:"
  echo "  · en macOS 15 o posterior: intentar abrirla y después, en Ajustes del Sistema →"
  echo "    Privacidad y seguridad, pulsar «Abrir igualmente» (en macOS 14: clic derecho → Abrir); o bien"
  echo "  · xattr -dr com.apple.quarantine \"/Applications/$NOMBRE.app\""
fi

echo
echo "Listo: $DMG ($(du -h "$DMG" | cut -f1))"
