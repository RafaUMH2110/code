#!/usr/bin/env bash
# Crea dist/pdf2pptxmulti_VERSIÓN_ARQUITECTURA.deb a partir de la app ya construida.
#
#   ./crear_deb.sh
#   sudo apt install ./dist/pdf2pptxmulti_*.deb      instalar (para todos los usuarios)
#   sudo apt remove pdf2pptxmulti                    quitar
#
# La app va entera dentro (Python y bibliotecas). Hay que construirla en la misma
# versión de Debian donde se vaya a usar, o en una anterior.
set -euo pipefail
cd "$(dirname "$0")"

ID="es.umh.isa.pdf2pptxmulti"
APP="dist/PDF2PPTXMulti"
if [ ! -x "$APP/PDF2PPTXMulti" ]; then
  echo "No encuentro $APP. Constrúyela antes con ./construir_app.sh" >&2
  exit 1
fi

# La fecha en la versión hace que apt vea cada reconstrucción como una actualización.
BASE=$(sed -n 's/^VERSION: Final\[str\] = "\(.*\)"/\1/p' ../app-macos/motor/configuracion.py)
VERSION="${VERSION:-${BASE:-1.0.0}+$(date +%Y%m%d.%H%M)}"
ARQUITECTURA=$(dpkg --print-architecture)
MANTENEDOR="${MANTENEDOR:-Rafael Puerto <r.puerto@umh.es>}"

RAIZ="build/deb"
rm -rf "$RAIZ"
install -d -m755 "$RAIZ/DEBIAN" "$RAIZ/opt" "$RAIZ/usr/bin" "$RAIZ/usr/share/applications"
cp -a "$APP" "$RAIZ/opt/PDF2PPTXMulti"
ln -s /opt/PDF2PPTXMulti/PDF2PPTXMulti "$RAIZ/usr/bin/pdf2pptxmulti-app"
install -m644 "$ID.desktop" "$RAIZ/usr/share/applications/$ID.desktop"
ICONOS="$RAIZ/usr/share/icons/hicolor"
for T in 16 24 32 48 64 128 256 512; do
  install -D -m644 "iconos/$T.png" "$ICONOS/${T}x${T}/apps/$ID.png"
done
install -D -m644 "iconos/$ID.svg" "$ICONOS/scalable/apps/$ID.svg"
chmod -R u+rwX,go+rX,go-w "$RAIZ/opt"

cat > "$RAIZ/DEBIAN/control" <<CONTROL
Package: pdf2pptxmulti
Version: $VERSION
Section: utils
Priority: optional
Architecture: $ARQUITECTURA
Installed-Size: $(du -sk "$RAIZ" | cut -f1)
Maintainer: $MANTENEDOR
Depends: libegl1, libgl1, libfontconfig1, libdbus-1-3, libglib2.0-0t64 | libglib2.0-0, libxkbcommon0, libxkbcommon-x11-0, libxcb-cursor0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-render-util0, libxcb-shape0, libxcb-xinerama0, xdg-utils
Recommends: libsecret-tools, gnome-keyring | kwalletmanager
Suggests: libreoffice-impress, fonts-crosextra-carlito, fonts-crosextra-caladea
Description: Convierte un PDF en una presentación de PowerPoint
 Aplicación de escritorio PDF2PPTXMulti. Usa las API de Anthropic, OpenAI o
 Google: hace falta una clave propia.
CONTROL

SALIDA="dist/pdf2pptxmulti_${VERSION}_${ARQUITECTURA}.deb"
dpkg-deb --root-owner-group --build "$RAIZ" "$SALIDA" >/dev/null
rm -rf "$RAIZ"
echo "Paquete creado: $SALIDA ($(du -h "$SALIDA" | cut -f1))"
echo "Instalar para todos:  sudo apt install ./$SALIDA"
