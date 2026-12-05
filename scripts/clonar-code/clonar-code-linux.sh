#!/usr/bin/env bash
# clonar-code-linux.sh — Clona (o actualiza) RafaUMH2110/code en ~/RafaUMH2110/code
#
# Uso:
#   ./clonar-code-linux.sh                              # rama main
#   ./clonar-code-linux.sh feat/pdf2pptxgraph-debian    # otra rama
#
# Otra carpeta de destino:  DESTINO=~/otra/code ./clonar-code-linux.sh
# No borra nada: si hay cambios locales que impiden actualizar, se detiene.
set -euo pipefail

URL="https://github.com/RafaUMH2110/code.git"
DESTINO="${DESTINO:-$HOME/RafaUMH2110/code}"
RAMA="${1:-main}"

if ! command -v git >/dev/null 2>&1; then
  echo "Falta git. Instálalo con:  sudo apt install git" >&2
  exit 1
fi

if [ -d "$DESTINO/.git" ]; then
  echo "▶ $DESTINO ya existe: se actualiza (rama $RAMA)"
  # Si el clon era parcial (solo algunas carpetas), se completa.
  if [ "$(git -C "$DESTINO" config --get core.sparseCheckout || true)" = "true" ]; then
    git -C "$DESTINO" sparse-checkout disable
  fi
  # Un clon de una sola rama no ve las demás hasta añadirlas.
  if ! git -C "$DESTINO" config --get-all remote.origin.fetch |
       grep -qxF -e '+refs/heads/*:refs/remotes/origin/*' -e "+refs/heads/$RAMA:refs/remotes/origin/$RAMA"; then
    git -C "$DESTINO" remote set-branches --add origin "$RAMA"
  fi
  git -C "$DESTINO" fetch --prune origin "$RAMA"
  if git -C "$DESTINO" show-ref --verify --quiet "refs/heads/$RAMA"; then
    git -C "$DESTINO" switch "$RAMA"
    git -C "$DESTINO" merge --ff-only "origin/$RAMA"
  else
    git -C "$DESTINO" switch -c "$RAMA" --track "origin/$RAMA"
  fi
elif [ -e "$DESTINO" ] && [ -n "$(ls -A "$DESTINO")" ]; then
  echo "$DESTINO existe y no es un repositorio git. Muévelo y vuelve a ejecutar." >&2
  exit 1
else
  echo "▶ Clonando en $DESTINO (rama $RAMA)"
  mkdir -p "$(dirname "$DESTINO")"
  git clone --branch "$RAMA" "$URL" "$DESTINO"
fi

echo
echo "✔ Listo: $DESTINO"
git -C "$DESTINO" log -1 --format='  %h  %ad  %s' --date=short
