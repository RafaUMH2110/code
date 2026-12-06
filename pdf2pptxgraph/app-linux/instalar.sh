#!/usr/bin/env bash
# Instala la app ya construida para TU usuario (sin sudo) y sobrescribe la que haya.
#
#   ./instalar.sh                  instala dist/PDF2PPTXGraph
#   ./instalar.sh --lanzador       solo icono y entrada de menú, para ejecutar el código sin construir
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
ICONOS="$DATOS/icons/hicolor"
TAMANOS="16 24 32 48 64 128 256 512"

actualizar_menu() {
  command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$DATOS/applications" 2>/dev/null || true
  # Para que el escritorio vea el icono sin cerrar la sesión.
  [ -d "$ICONOS" ] && touch "$ICONOS"
  if [ -f "$ICONOS/icon-theme.cache" ] && command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -f -t "$ICONOS" >/dev/null 2>&1 || true
  fi
}

instalar_iconos() {
  for T in $TAMANOS; do
    install -D -m644 "iconos/$T.png" "$ICONOS/${T}x${T}/apps/$ID.png"
  done
  install -D -m644 "iconos/$ID.svg" "$ICONOS/scalable/apps/$ID.svg"
}

quitar_iconos() {
  for T in $TAMANOS; do rm -f "$ICONOS/${T}x${T}/apps/$ID.png"; done
  rm -f "$ICONOS/scalable/apps/$ID.svg"
}

case "${1:-}" in
  "") ;;
  --desinstalar)
    rm -rf "$DESTINO" "$ORDEN" "$LANZADOR"
    quitar_iconos
    actualizar_menu
    echo "Desinstalada."
    exit 0
    ;;
  --lanzador)
    FUENTE="$(cd ../app-macos && pwd)"
    PYTHON=""
    for CANDIDATO in "$PWD/.venv/bin/python3" "$FUENTE/.venv/bin/python3"; do
      if [ -x "$CANDIDATO" ]; then PYTHON="$CANDIDATO"; break; fi
    done
    if [ -z "$PYTHON" ]; then
      echo "No encuentro ningún .venv. Créalo antes (MANUAL_LINUX.md, apartado 5)." >&2
      exit 1
    fi
    mkdir -p "$(dirname "$LANZADOR")"
    instalar_iconos
    sed -e "s|^Exec=.*|Exec=\"$PYTHON\" \"$FUENTE/main.py\"|" "$ID.desktop" > "$LANZADOR"
    actualizar_menu
    echo "PDF2PPTXGraph está en el menú de aplicaciones, con su icono, y ejecuta el código de $FUENTE."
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

mkdir -p "$(dirname "$DESTINO")" "$(dirname "$ORDEN")" "$(dirname "$LANZADOR")"
# Primero a un nombre provisional: si la copia falla, la anterior sigue entera.
rm -rf "$DESTINO.nueva"
cp -a dist/PDF2PPTXGraph "$DESTINO.nueva"
rm -rf "$DESTINO"
mv "$DESTINO.nueva" "$DESTINO"
ln -sfn "$DESTINO/PDF2PPTXGraph" "$ORDEN"
instalar_iconos
# La ruta va entre comillas en Exec por si la carpeta personal tiene espacios.
sed -e "s|^Exec=.*|Exec=\"$DESTINO/PDF2PPTXGraph\"|" "$ID.desktop" > "$LANZADOR"
actualizar_menu

echo "Instalada en: $DESTINO"
echo "Está en el menú de aplicaciones como PDF2PPTXGraph (orden: pdf2pptxgraph-app)."
if [ "$ABIERTA" -eq 1 ]; then
  echo "La app estaba abierta: ciérrala y vuelve a abrirla para usar la nueva."
fi
