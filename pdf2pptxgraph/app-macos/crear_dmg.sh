#!/usr/bin/env bash
# Crea "dist/PDF2PPTXGraph.dmg": el instalador de siempre, con la app y un acceso a
# «Aplicaciones» para arrastrarla.
#
#   ./crear_dmg.sh                  a partir de dist/PDF2PPTXGraph.app ya construida
#
# ./construir_app.sh lo lanza solo al terminar, así que normalmente no hace falta
# llamarlo a mano. Sirve para rehacer el .dmg sin reconstruir la app.
#
# El .dmg se crea con `diskutil image create from` (macOS reciente), que no da el
# aviso de obsolescencia de `hdiutil create`. Si esa orden no existe en este Mac
# se usa `hdiutil`, como siempre. Para forzar una u otra:
#   CREADOR_DMG=diskutil ./crear_dmg.sh      (falla si no está)
#   CREADOR_DMG=hdiutil  ./crear_dmg.sh      (la de siempre)
#
# Con los mismos datos que construir_app.sh, firma y notariza el .dmg:
#   IDENTIDAD_FIRMA="Developer ID Application: Nombre (EQUIPO)"
#   PERFIL_NOTARIZACION=mi-perfil     (perfil de `xcrun notarytool store-credentials`)
# Sin ellos, el .dmg sale sin firmar y la app dentro lleva la firma que tuviera.
set -euo pipefail
cd "$(dirname "$0")"

NOMBRE="PDF2PPTXGraph"
APP="dist/$NOMBRE.app"
DMG="dist/$NOMBRE.dmg"
PREPARADO="dist/.dmg-contenido"
IDENTIDAD_FIRMA="${IDENTIDAD_FIRMA:-}"
PERFIL_NOTARIZACION="${PERFIL_NOTARIZACION:-}"
CREADOR_DMG="${CREADOR_DMG:-auto}"

if [ "$(uname)" != "Darwin" ]; then
  echo "Un .dmg solo se puede crear en macOS (diskutil / hdiutil)." >&2
  exit 1
fi
if [ ! -d "$APP" ]; then
  echo "No encuentro $APP. Constrúyela antes con ./construir_app.sh" >&2
  exit 1
fi

# ── El contenido: la app y el acceso a /Applications ────────────────────────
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
# `diskutil image create from` existe desde macOS 15; basta pedirle su ayuda
# para saber si este Mac la tiene (no crea nada).
if [ "$CREADOR_DMG" = "auto" ]; then
  if diskutil image create from --help >/dev/null 2>&1; then
    CREADOR_DMG="diskutil"
  else
    CREADOR_DMG="hdiutil"
  fi
fi

echo "Creando ${DMG} (con ${CREADOR_DMG})…"
case "$CREADOR_DMG" in
  diskutil)
    # UDZO: comprimido (zlib) y de solo lectura, el mismo formato de siempre y el
    # que abre cualquier Mac. El nombre del volumen hay que darlo: si no, se
    # tomaría el de la carpeta de preparación (.dmg-contenido).
    diskutil image create from --format UDZO --volumeName "$NOMBRE" \
             "$PREPARADO" "$DMG" >/dev/null
    ;;
  hdiutil)
    hdiutil create -volname "$NOMBRE" -srcfolder "$PREPARADO" \
            -fs HFS+ -format UDZO -imagekey zlib-level=9 -ov "$DMG" >/dev/null
    ;;
  *)
    echo "CREADOR_DMG debe ser auto, diskutil o hdiutil (no \"${CREADOR_DMG}\")." >&2
    exit 1
    ;;
esac
rm -rf "$PREPARADO"

# ── Firma ───────────────────────────────────────────────────────────────────
if [ -n "$IDENTIDAD_FIRMA" ]; then
  echo "Firmando el .dmg con «${IDENTIDAD_FIRMA}»…"
  codesign --force --timestamp --sign "$IDENTIDAD_FIRMA" "$DMG"
  codesign --verify --verbose=2 "$DMG"
fi

# ── Comprobación: se monta y lleva lo que debe ──────────────────────────────
hdiutil verify "$DMG" >/dev/null
PUNTO="$(mktemp -d)"
desmontar() { hdiutil detach "$PUNTO" -quiet >/dev/null 2>&1 || true; rmdir "$PUNTO" 2>/dev/null || true; }
trap desmontar EXIT
hdiutil attach "$DMG" -readonly -nobrowse -noverify -mountpoint "$PUNTO" -quiet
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
  echo "  · clic derecho → Abrir, y confirmar; o bien"
  echo "  · xattr -dr com.apple.quarantine \"/Applications/$NOMBRE.app\""
fi

echo
echo "Listo: $DMG ($(du -h "$DMG" | cut -f1))"
