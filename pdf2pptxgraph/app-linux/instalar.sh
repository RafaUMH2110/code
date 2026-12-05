#!/usr/bin/env bash
# Instala la app ya construida para TU usuario (sin sudo) y sobrescribe la que haya.
#
#   ./instalar.sh                  instala dist/PDF2PPTXGraph
#   ./instalar.sh --desinstalar    la quita (no toca preferencias, historial ni claves)
#
# ./construir_app.sh la lanza sola al terminar.
set -euo pipefail
cd "$(dirname "$0")"

ID="es.umh.isa.pdf2pptxgraph"
DATOS="${XDG_DATA_HOME:-$HOME/.local/share}"
DESTINO="$HOME/.local/opt/PDF2PPTXGraph"
ORDEN="$HOME/.local/bin/pdf2pptxgraph-app"
LANZADOR="$DATOS/applications/$ID.desktop"
ICONO="$DATOS/icons/hicolor/256x256/apps/$ID.png"

actualizar_menu() {
  command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$DATOS/applications" 2>/dev/null || true
}

case "${1:-}" in
  "") ;;
  --desinstalar)
    rm -rf "$DESTINO" "$ORDEN" "$LANZADOR" "$ICONO"
    actualizar_menu
    echo "Desinstalada."
    exit 0
    ;;
  *) echo "Opción desconocida: $1" >&2; exit 2 ;;
esac

if [ ! -x dist/PDF2PPTXGraph/PDF2PPTXGraph ]; then
  echo "No encuentro dist/PDF2PPTXGraph. Constrúyela antes con ./construir_app.sh" >&2
  exit 1
fi

ABIERTA=0
pgrep -f "$DESTINO/PDF2PPTXGraph" >/dev/null 2>&1 && ABIERTA=1

mkdir -p "$(dirname "$DESTINO")" "$(dirname "$ORDEN")" "$(dirname "$LANZADOR")" "$(dirname "$ICONO")"
# Primero a un nombre provisional: si la copia falla, la anterior sigue entera.
rm -rf "$DESTINO.nueva"
cp -a dist/PDF2PPTXGraph "$DESTINO.nueva"
rm -rf "$DESTINO"
mv "$DESTINO.nueva" "$DESTINO"
ln -sfn "$DESTINO/PDF2PPTXGraph" "$ORDEN"
[ -f dist/icono_256.png ] && cp dist/icono_256.png "$ICONO"
# La ruta va entre comillas en Exec por si la carpeta personal tiene espacios.
sed -e "s|^Exec=.*|Exec=\"$DESTINO/PDF2PPTXGraph\"|" "$ID.desktop" > "$LANZADOR"
actualizar_menu

echo "Instalada en: $DESTINO"
echo "Está en el menú de aplicaciones como PDF2PPTXGraph (orden: pdf2pptxgraph-app)."
if [ "$ABIERTA" -eq 1 ]; then
  echo "La app estaba abierta: ciérrala y vuelve a abrirla para usar la nueva."
fi
