#!/usr/bin/env bash
# subir-cambios-locales.sh — compara una carpeta de trabajo SIN git (p. ej. ~/Programas/pdf2pptxgraph,
# obtenida descomprimiendo zips o modificada con el asistente de mejoras) con el repo y sube a GitHub,
# en una rama y un PR, solo lo que tú elijas. Sin --subir es de SOLO LECTURA.
#
# Uso:
#   subir-cambios-locales.sh                      # solo informa de las diferencias
#   subir-cambios-locales.sh --subir              # pregunta fichero a fichero y abre un PR
#   subir-cambios-locales.sh --subir --todo       # sube todas las diferencias sin preguntar
#   subir-cambios-locales.sh --base abc1234       # ignora lo que solo cambió en el repo desde ese commit
#
# Opciones:
#   -l, --local DIR     carpeta local        (def.: ~/Programas/pdf2pptxgraph)
#   -s, --subcarpeta S  carpeta dentro del repo (def.: nombre de la carpeta local en minúsculas)
#   -c, --clon DIR      clon del repo        (def.: el primero que exista de ~/Repos/code,
#                       /Users/rafa/Repos/code, ~/RafaUMH2110/code; si no, se clona en ~/Repos/code)
#   -r, --repo OWNER/R  repo de GitHub       (def.: RafaUMH2110/code)
#   -b, --base COMMIT   commit del que partía tu copia: los ficheros iguales a ese commit no son
#                       cambios tuyos (aunque el repo los haya cambiado después). Muy recomendable.
#       --sin-push      crea la rama y el commit en el clon, pero no sube nada
#   -h, --help
#
# Nunca borra ficheros del repo ni de tu carpeta, y nunca toca `main`: siempre trabaja en una rama.
set -euo pipefail

LOCAL="$HOME/Programas/pdf2pptxgraph"; SUB=""; CLON=""; REPO="RafaUMH2110/code"; BASE=""
SUBIR=0; TODO=0; PUSH=1

uso() { sed -n '2,/^set -euo/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; }
while [ $# -gt 0 ]; do
  case "$1" in
    -l|--local) LOCAL="$2"; shift 2 ;;
    -s|--subcarpeta) SUB="$2"; shift 2 ;;
    -c|--clon) CLON="$2"; shift 2 ;;
    -r|--repo) REPO="$2"; shift 2 ;;
    -b|--base) BASE="$2"; shift 2 ;;
    --subir) SUBIR=1; shift ;;
    --todo) TODO=1; shift ;;
    --sin-push) PUSH=0; shift ;;
    -h|--help) uso; exit 0 ;;
    *) echo "Opción desconocida: $1" >&2; uso; exit 2 ;;
  esac
done

LOCAL="${LOCAL/#\~/$HOME}"
[ -d "$LOCAL" ] || { echo "No existe la carpeta local: $LOCAL" >&2; exit 1; }
LOCAL="$(cd "$LOCAL" && pwd)"
[ -n "$SUB" ] || SUB="$(basename "$LOCAL" | tr '[:upper:]' '[:lower:]')"
command -v git >/dev/null || { echo "Falta git" >&2; exit 1; }
command -v cmp >/dev/null && command -v find >/dev/null || { echo "Faltan cmp o find" >&2; exit 1; }

# ── Clon del repo ────────────────────────────────────────────────────────────
if [ -z "$CLON" ]; then
  for c in "$HOME/Repos/code" "/Users/rafa/Repos/code" "$HOME/RafaUMH2110/code"; do
    [ -d "$c/.git" ] && { CLON="$c"; break; }
  done
fi
if [ -z "$CLON" ]; then
  CLON="$HOME/Repos/code"
  echo "No hay clon del repo: lo clono en $CLON"
  mkdir -p "$(dirname "$CLON")"
  if command -v gh >/dev/null && gh auth status >/dev/null 2>&1; then gh repo clone "$REPO" "$CLON"
  else git clone "https://github.com/$REPO.git" "$CLON"; fi
fi
CLON="${CLON/#\~/$HOME}"
[ -d "$CLON/.git" ] || { echo "$CLON no es un clon de git" >&2; exit 1; }
if [ -n "$(git -C "$CLON" status --porcelain)" ]; then
  echo "El clon $CLON tiene cambios sin guardar. Guárdalos o descártalos y vuelve a ejecutar." >&2
  exit 1
fi
RAMA_ORIGINAL="$(git -C "$CLON" rev-parse --abbrev-ref HEAD)"
echo "▸ Actualizo main en $CLON"
git -C "$CLON" fetch -q origin
git -C "$CLON" checkout -q main
git -C "$CLON" merge -q --ff-only origin/main
DESTINO="$CLON/$SUB"
[ -d "$DESTINO" ] || { echo "El repo no tiene la carpeta $SUB/" >&2; git -C "$CLON" checkout -q "$RAMA_ORIGINAL"; exit 1; }

# Lo que nunca se compara ni se sube (nombres de carpeta o de fichero, en cualquier nivel).
listar() {  # listar DIR → rutas relativas de los ficheros, ordenadas, sin lo excluido
  (cd "$1" && find . \( -name .venv -o -name '.venv*' -o -name __pycache__ -o -name .ruff_cache \
      -o -name .mypy_cache -o -name .pytest_cache -o -name salidas -o -name build -o -name dist \
      -o -name .git -o -name .empaquetado \) -prune -o -type f ! -name '*.pyc' ! -name .DS_Store ! -name .env \
      ! -name config.ini ! -name '*.db' ! -name '*.sqlite*' \
      ! -name historial.jsonl ! -name '*.icns' -print | sed 's|^\./||' | LC_ALL=C sort)
}

# ── Diferencias ──────────────────────────────────────────────────────────────
NUEVOS=(); CAMBIADOS=(); SOLO_REPO=(); IGNORADOS=()
EN_LOCAL="$(mktemp)"; EN_REPO="$(mktemp)"; trap 'rm -f "$EN_LOCAL" "$EN_REPO"' EXIT
listar "$LOCAL" > "$EN_LOCAL"; listar "$DESTINO" > "$EN_REPO"
# Lo que el .gitignore del repo ignora (build/, *.spec…) nunca se compara ni se sube.
no_ignorado() { ! git -C "$CLON" check-ignore -q -- "$SUB/$1"; }
while IFS= read -r f; do no_ignorado "$f" && NUEVOS+=("$f"); done < <(LC_ALL=C comm -23 "$EN_LOCAL" "$EN_REPO")
while IFS= read -r f; do SOLO_REPO+=("$f"); done < <(LC_ALL=C comm -13 "$EN_LOCAL" "$EN_REPO")
while IFS= read -r f; do
  cmp -s "$LOCAL/$f" "$DESTINO/$f" || { no_ignorado "$f" && CAMBIADOS+=("$f"); }
done < <(LC_ALL=C comm -12 "$EN_LOCAL" "$EN_REPO")

# Con --base, un fichero igual al del commit base no lo tocaste tú.
if [ -n "$BASE" ]; then
  git -C "$CLON" rev-parse --verify -q "$BASE^{commit}" >/dev/null || { echo "Commit base desconocido: $BASE" >&2; exit 1; }
  filtrados=()
  for f in "${CAMBIADOS[@]+"${CAMBIADOS[@]}"}"; do
    if git -C "$CLON" show "$BASE:$SUB/$f" 2>/dev/null | cmp -s - "$LOCAL/$f"; then IGNORADOS+=("$f"); else filtrados+=("$f"); fi
  done
  CAMBIADOS=("${filtrados[@]+"${filtrados[@]}"}")
fi

echo
echo "Carpeta local : $LOCAL"
echo "Repo (main)   : $DESTINO  ($(git -C "$CLON" rev-parse --short HEAD))"
echo
echo "Ficheros que existen solo en tu carpeta (nuevos): ${#NUEVOS[@]}"
for f in "${NUEVOS[@]+"${NUEVOS[@]}"}"; do echo "  + $f"; done
echo "Ficheros distintos de los del repo: ${#CAMBIADOS[@]}"
for f in "${CAMBIADOS[@]+"${CAMBIADOS[@]}"}"; do echo "  ~ $f"; done
if [ -n "$BASE" ]; then echo "Iguales a la base $BASE (solo cambió el repo; se ignoran): ${#IGNORADOS[@]}"; fi
echo "Ficheros que están en el repo y no en tu carpeta: ${#SOLO_REPO[@]}"
for f in "${SOLO_REPO[@]+"${SOLO_REPO[@]}"}"; do echo "  - $f"; done
if [ -z "$BASE" ] && [ ${#CAMBIADOS[@]} -gt 0 ]; then
  echo
  echo "Aviso: sin --base no se distingue lo que cambiaste tú de lo que el repo tiene más nuevo."
  echo "Mira cada diferencia antes de subirla."
fi

if [ "$SUBIR" -eq 0 ]; then
  echo; echo "Solo lectura: no se ha cambiado nada. Para subir, vuelve a ejecutar con --subir."
  git -C "$CLON" checkout -q "$RAMA_ORIGINAL"; exit 0
fi
if [ $(( ${#NUEVOS[@]} + ${#CAMBIADOS[@]} )) -eq 0 ]; then
  echo; echo "No hay nada que subir."; git -C "$CLON" checkout -q "$RAMA_ORIGINAL"; exit 0
fi

# ── Elegir qué se sube ───────────────────────────────────────────────────────
ELEGIDOS=()
for f in "${NUEVOS[@]+"${NUEVOS[@]}"}" "${CAMBIADOS[@]+"${CAMBIADOS[@]}"}"; do
  if [ "$TODO" -eq 1 ]; then ELEGIDOS+=("$f"); continue; fi
  while true; do
    printf '\n%s\n  [s] subir tu versión   [n] dejar la del repo   [v] ver diferencias   [q] salir: ' "$f"
    read -r resp </dev/tty
    case "$resp" in
      s|S) ELEGIDOS+=("$f"); break ;;
      n|N) break ;;
      v|V) if [ -f "$DESTINO/$f" ]; then diff -u "$DESTINO/$f" "$LOCAL/$f" | head -80 || true
           else echo "(fichero nuevo, $(wc -l < "$LOCAL/$f") líneas)"; fi ;;
      q|Q) echo "Salgo sin cambiar nada."; git -C "$CLON" checkout -q "$RAMA_ORIGINAL"; exit 0 ;;
    esac
  done
done
# Claves de API: nunca se suben. Se busca en lo elegido y, si aparece algo, se pide quitarlo (no se imprime).
PATRON_CLAVES='(sk-ant-[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9]{32,}|AIza[0-9A-Za-z_-]{30,}|gh[pousr]_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----)'
CON_CLAVE=()
for f in "${ELEGIDOS[@]+"${ELEGIDOS[@]}"}"; do
  grep -Eq "$PATRON_CLAVES" "$LOCAL/$f" 2>/dev/null && CON_CLAVE+=("$f")
done
if [ ${#CON_CLAVE[@]} -gt 0 ]; then
  echo
  echo "✗ Estos ficheros contienen algo que parece una clave de API o privada y NO se suben:" >&2
  for f in "${CON_CLAVE[@]}"; do echo "    $f" >&2; done
  echo "  Pasa la clave a .env (que el repo ignora), deja un valor de ejemplo en el fichero y vuelve a ejecutar." >&2
  git -C "$CLON" checkout -q "$RAMA_ORIGINAL"; exit 1
fi
[ ${#ELEGIDOS[@]} -gt 0 ] || { echo "No has elegido nada."; git -C "$CLON" checkout -q "$RAMA_ORIGINAL"; exit 0; }

# ── Rama, commit, push y PR ──────────────────────────────────────────────────
NOMBRE="local/$SUB-$(date +%Y%m%d-%H%M)"
git -C "$CLON" checkout -q -b "$NOMBRE"
COMMIT_HECHO=0
deshacer() {  # si algo falla antes del commit, el clon vuelve a main y la rama se borra
  if [ "$COMMIT_HECHO" -eq 0 ]; then
    echo "✗ Algo falló: dejo el clon como estaba (rama $NOMBRE descartada)." >&2
    git -C "$CLON" reset -q --hard HEAD 2>/dev/null || true
    git -C "$CLON" checkout -q main 2>/dev/null || true
    git -C "$CLON" branch -D "$NOMBRE" -q 2>/dev/null || true
  fi
}
trap 'rm -f "$EN_LOCAL" "$EN_REPO"; deshacer' EXIT
for f in "${ELEGIDOS[@]}"; do
  mkdir -p "$(dirname "$DESTINO/$f")"
  cp -p "$LOCAL/$f" "$DESTINO/$f"
  git -C "$CLON" add -- "$SUB/$f"
done
LISTA="$(printf -- '- %s\n' "${ELEGIDOS[@]}")"
git -C "$CLON" commit -q -m "$SUB: cambios hechos en local (${#ELEGIDOS[@]} ficheros)

$LISTA

Subido con scripts/subir-cambios-locales."
COMMIT_HECHO=1
echo; echo "✓ Commit creado en la rama $NOMBRE (${#ELEGIDOS[@]} ficheros)"
if [ "$PUSH" -eq 0 ]; then echo "Con --sin-push: no se sube nada. Clon: $CLON"; exit 0; fi
git -C "$CLON" push -q -u origin "$NOMBRE"
if command -v gh >/dev/null && gh auth status >/dev/null 2>&1; then
  gh pr create --repo "$REPO" --base main --head "$NOMBRE" \
    --title "$SUB: cambios hechos en local" \
    --body "Cambios de la copia local de \`$SUB\`, subidos con \`scripts/subir-cambios-locales\`:

$LISTA" 
else
  echo "Rama subida. Abre el PR en: https://github.com/$REPO/pull/new/$NOMBRE"
fi
git -C "$CLON" checkout -q main
