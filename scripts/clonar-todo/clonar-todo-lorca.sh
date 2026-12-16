#!/usr/bin/env bash
# =============================================================================
# clonar-todo-lorca.sh  ·  Clona (o actualiza) los repos de RafaUMH2110 en lorca.umh.es
#
# Deja los repos completos en la carpeta del usuario rpuerto:
#
#     /home/rpuerto/RafaUMH2110/code
#     /home/rpuerto/RafaUMH2110/apps
#
# Sirve para el primer clonado (no necesita nada más que git y este fichero) y
# para ponerlos al día después. Hace solo dos cosas:
#   1. Si `code` aún no está, lo clona. Lo necesita porque trae clonar-todo.sh.
#   2. Ejecuta el clonar-todo.sh del propio repo con -o /home/rpuerto/RafaUMH2110,
#      que clona `apps` y actualiza los dos sin pisar cambios locales.
# Así la lógica de clonado y actualización está en un solo sitio.
#
# Si se ejecuta con sudo o como root, lo hace como rpuerto, para que los ficheros no
# queden a nombre de root.
#
# Uso (en lorca, como rpuerto):
#   chmod +x clonar-todo-lorca.sh && ./clonar-todo-lorca.sh
#   ./clonar-todo-lorca.sh -n                  # simulación: no cambia nada
#   ./clonar-todo-lorca.sh -p                  # además sube tus commits locales
#   ./clonar-todo-lorca.sh -r "code"           # solo ese repo
# Todas las opciones se pasan tal cual a clonar-todo.sh (ver su -h).
#
# Otro usuario o carpeta:  USUARIO_LORCA=otro DESTINO=/ruta ./clonar-todo-lorca.sh
# Después, para desplegar:  cd /home/rpuerto/RafaUMH2110/code/scripts/instalar-todo
#                           ./instalar-todo-lorca.sh -h
# =============================================================================
set -euo pipefail

USUARIO_GH="RafaUMH2110"
USUARIO_LORCA="${USUARIO_LORCA:-rpuerto}"
DESTINO="${DESTINO:-/home/$USUARIO_LORCA/$USUARIO_GH}"

# Con sudo o como root: se repite como el usuario de lorca
if [ "$(id -u)" -eq 0 ] && [ "$USUARIO_LORCA" != "root" ]; then
  if ! id "$USUARIO_LORCA" >/dev/null 2>&1; then
    echo "No existe el usuario $USUARIO_LORCA. Indica otro con USUARIO_LORCA=nombre." >&2
    exit 1
  fi
  echo "▶ Ejecutándose como root: se repite como $USUARIO_LORCA"
  exec sudo -u "$USUARIO_LORCA" -H env DESTINO="$DESTINO" USUARIO_LORCA="$USUARIO_LORCA" bash "$0" "$@"
fi

if ! command -v git >/dev/null 2>&1; then
  echo "Falta git. Instálalo con:  sudo apt install git" >&2
  exit 1
fi

CODE="$DESTINO/code"
if [ -d "$CODE/.git" ]; then
  echo "▶ $CODE ya existe: lo actualiza clonar-todo.sh"
elif [ -e "$CODE" ] && [ -n "$(ls -A "$CODE" 2>/dev/null)" ]; then
  echo "$CODE existe y no es un repositorio git. Muévelo y vuelve a ejecutar." >&2
  exit 1
else
  echo "▶ Clonando code en $CODE"
  mkdir -p "$DESTINO"
  git clone --quiet "https://github.com/$USUARIO_GH/code.git" "$CODE"
fi

SCRIPT="$CODE/scripts/clonar-todo/clonar-todo.sh"
if [ ! -f "$SCRIPT" ]; then
  echo "No encuentro $SCRIPT. Comprueba que el clon de code está completo y en la rama main." >&2
  exit 1
fi

exec bash "$SCRIPT" -o "$DESTINO" "$@"
