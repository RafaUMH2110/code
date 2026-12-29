#!/usr/bin/env bash
# =============================================================================
# clonar-todo.sh  ·  Clona (o actualiza) los repos COMPLETOS de RafaUMH2110
#
# Pensado para un Mac (o Linux) que aún no tiene nada clonado: no necesita
# ningún otro fichero del repo. Por defecto deja
#
#     ~/RafaUMH2110/code      (scripts, instaladores, servicio TeleHome…)
#     ~/RafaUMH2110/apps      (apps web de un solo HTML, portal, TeleHome…)
#     ~/RafaUMH2110/code_solutions  (soluciones; repo PRIVADO: hace falta iniciar sesión en GitHub)
#
# - Si la carpeta no existe, hace un clon completo (sin sparse-checkout).
# - Si ya existe, trae los cambios con fetch + rebase y guarda tus cambios sin
#   commit mientras tanto (autostash); no pisa nada. Si era un clon parcial
#   (sparse-checkout), lo completa.
# - Si un fichero sin seguir estorba porque GitHub trae uno con el mismo nombre (p. ej. un
#   .DS_Store de macOS), lo aparta a CARPETA/.apartados/REPO/FECHA/ y reintenta; no lo borra.
# - Tus commits locales sin subir se conservan y se colocan encima de lo nuevo;
#   con -p además se suben a GitHub.
# - Si algo no puede resolverse solo (conflictos, HEAD suelto, rebase a medias…),
#   deja el repo como estaba, lo avisa y dice qué hacer.
# - Al terminar crea ORIGEN/rafaumh2110.code-workspace, un espacio de trabajo de VS Code
#   con una carpeta por repo, para editar el código desde ahí (File → Open Workspace
#   from File…). Si ya existe no lo toca, así que puedes personalizarlo; -W no lo crea.
# - Es idempotente: se puede ejecutar cuantas veces quieras.
#
# Uso:
#   chmod +x clonar-todo.sh && ./clonar-todo.sh
#   ./clonar-todo.sh -p                        # además sube tus commits locales
#   ./clonar-todo.sh -n                        # simulación: no cambia nada
#   ./clonar-todo.sh -W                        # sin crear el espacio de trabajo de VS Code
#   ./clonar-todo.sh -o ~/Proyectos            # otra carpeta de destino
#   ./clonar-todo.sh -r "code apps telemetria" # otra lista de repos
#   ./clonar-todo.sh -h
# =============================================================================
set -euo pipefail

USUARIO_GH="RafaUMH2110"
REPOS="code apps code_solutions"
ORIGEN="$HOME/RafaUMH2110"
SUBIR=0
SIMULAR=0
WORKSPACE=1

uso() {
  cat <<'EOF2'
Uso: ./clonar-todo.sh [opciones]

  -u USUARIO   Cuenta de GitHub                          (def.: RafaUMH2110)
  -r "LISTA"   Repos a clonar, separados por espacios    (def.: "code apps code_solutions")
  -o CARPETA   Carpeta que contendrá los clones          (def.: ~/RafaUMH2110)
  -p           Sube (git push) los commits locales pendientes
  -n           Simulación: muestra qué haría sin cambiar nada
               (solo consulta GitHub con fetch)
  -W           No crea el espacio de trabajo de VS Code
               (CARPETA/rafaumh2110.code-workspace; si ya existe, no se toca)
  -h           Esta ayuda

Cada repo queda en CARPETA/REPO, p. ej. ~/RafaUMH2110/code.
code_solutions es privado: antes inicia sesión en GitHub (por ejemplo con
«gh auth login») o usa un token en las credenciales de git. Sin sesión, ese repo
se avisa como error y los demás se clonan igual.

Cómo trata cada situación de un repo que ya existe:
  cambios sin commit       los guarda, actualiza y los vuelve a aplicar
  commits locales sin subir los coloca encima de lo nuevo (rebase); -p los sube
  sin seguir que estorba   lo aparta a CARPETA/.apartados/REPO/FECHA/ y reintenta
  conflictos               restaura el repo y te dice cómo resolverlo a mano
  HEAD suelto / sin rama remota / operación a medias   no lo toca y lo avisa
EOF2
}

while [ $# -gt 0 ]; do
  case "$1" in
    -u|-r|-o) [ $# -ge 2 ] || { echo "ERROR: la opción $1 necesita un valor (ver -h)." >&2; exit 2; }; case "$1" in
      -u) USUARIO_GH="$2" ;; -r) REPOS="$2" ;; -o) ORIGEN="$2" ;; esac; shift 2 ;;
    -p) SUBIR=1; shift ;;
    -n) SIMULAR=1; shift ;;
    -W) WORKSPACE=0; shift ;;
    -h|--help) uso; exit 0 ;;
    *) echo "Opción desconocida: $1" >&2; uso >&2; exit 2 ;;
  esac
done

# «~» escrito entre comillas no se expande solo
case "$ORIGEN" in "~"|"~/"*) ORIGEN="$HOME${ORIGEN#\~}" ;; esac

log() { printf '%s\n' "$*"; }
err() { printf 'ERROR: %s\n' "$*" >&2; }
plural() { [ "$1" -eq 1 ] && printf '%s' "$2" || printf '%s' "$3"; }

if ! command -v git >/dev/null 2>&1; then
  err "git no está instalado."
  err "En macOS: ejecuta «xcode-select --install» (o «brew install git») y vuelve a lanzar este script."
  exit 1
fi

[ "$SIMULAR" -eq 1 ] && log "** SIMULACIÓN: no se cambiará nada en los repos **"
[ "$SIMULAR" -eq 1 ] || mkdir -p "$ORIGEN"
resumen=""
fallos=0
BASE_URL="${CLONAR_BASE_URL:-https://github.com}"   # solo para pruebas

# Atajo: git sobre el repo actual (variable DEST)
g() { git -C "$DEST" "$@"; }

# ¿Hay una operación a medias (rebase, merge, cherry-pick)?
operacion_en_curso() {
  local gd; gd="$(g rev-parse --git-dir)"
  case "$gd" in /*) ;; *) gd="$DEST/$gd" ;; esac
  [ -d "$gd/rebase-merge" ] || [ -d "$gd/rebase-apply" ] || \
  [ -f "$gd/MERGE_HEAD" ] || [ -f "$gd/CHERRY_PICK_HEAD" ]
}

# Si git se negó a actualizar porque ficheros SIN SEGUIR serían sobrescritos, los mueve (sin borrarlos)
# fuera del repo, a CARPETA/.apartados/REPO/FECHA/. Lee el error de git en $1; devuelve 0 si apartó alguno.
apartar_sin_seguir() {
  local errf="$1" f n=0 dst
  dst="$ORIGEN/.apartados/$REPO/$(date +%Y%m%d-%H%M%S)"
  grep -q 'untracked working tree files would be overwritten' "$errf" || return 1
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    [ -e "$DEST/$f" ] || continue
    mkdir -p "$dst/$(dirname "$f")" && mv "$DEST/$f" "$dst/$f" && n=$((n+1))
  done < <(sed -n '/untracked working tree files would be overwritten/,/^Please move\|^Aborting/p' "$errf" \
           | sed -e '1d' -e '/^Please move/d' -e '/^Aborting/d' -e 's/^[[:space:]]*//')
  [ "$n" -gt 0 ] || return 1
  APARTADOS="$dst"; APARTADOS_N="$n"
  log "Aparté $n $(plural "$n" fichero ficheros) sin seguir que estorbaban → $dst"
  return 0
}

for REPO in $REPOS; do
  DEST="$ORIGEN/$REPO"
  URL="$BASE_URL/$USUARIO_GH/$REPO.git"
  log ""
  log "=== $USUARIO_GH/$REPO  →  $DEST ==="

  if [ ! -d "$DEST/.git" ]; then
    if [ -e "$DEST" ] && [ -n "$(ls -A "$DEST" 2>/dev/null)" ]; then
      err "$DEST existe y no es un repo git; no lo toco. Muévelo o bórralo y repite."
      resumen="$resumen\n  ✗ $REPO: carpeta ocupada"; fallos=$((fallos+1)); continue
    fi
    if [ "$SIMULAR" -eq 1 ]; then
      log "Simulación: se clonaría $URL"
      resumen="$resumen\n  ↻ $REPO: se clonaría"; continue
    fi
    if git clone --quiet "$URL" "$DEST"; then
      n="$(g ls-files | wc -l | tr -d ' ')"
      log "Clonado: $n ficheros ($(g rev-parse --short HEAD 2>/dev/null || echo 'repo vacío en GitHub'))"
      resumen="$resumen\n  ✓ $REPO: clonado ($n ficheros)"
    else
      err "no se pudo clonar $URL (¿sin red, o repo privado sin iniciar sesión?)"
      resumen="$resumen\n  ✗ $REPO: no se pudo clonar"; fallos=$((fallos+1))
    fi
    continue
  fi

  # --- Ya existe: comprobaciones previas -------------------------------------
  if operacion_en_curso || [ -n "$(g diff --name-only --diff-filter=U)" ]; then
    err "$REPO tiene una operación a medias o conflictos sin resolver."
    log "  Mira «git -C $DEST status»; termina con «git rebase --continue» / «git merge --continue»,"
    log "  o cancela con «git rebase --abort» / «git merge --abort». Si fue tras un autostash,"
    log "  tus cambios siguen a salvo en «git -C $DEST stash list»."
    resumen="$resumen\n  ✗ $REPO: operación a medias"; fallos=$((fallos+1)); continue
  fi

  if [ "$(g config --get core.sparseCheckout 2>/dev/null || true)" = "true" ]; then
    if [ "$SIMULAR" -eq 1 ]; then
      log "Simulación: se completaría el clon parcial (sparse-checkout)"
    else
      g sparse-checkout disable >/dev/null 2>&1 || true
      log "Clon parcial detectado: completado (sparse-checkout desactivado)"
    fi
  fi

  rama="$(g rev-parse --abbrev-ref HEAD)"
  if [ "$rama" = "HEAD" ]; then
    err "$REPO está en HEAD suelto; no lo actualizo. Haz «git switch main» y repite."
    resumen="$resumen\n  ✗ $REPO: HEAD suelto"; fallos=$((fallos+1)); continue
  fi

  if ! g fetch --quiet --prune origin; then
    err "no se pudo traer origin de $REPO."
    resumen="$resumen\n  ✗ $REPO: fetch fallido"; fallos=$((fallos+1)); continue
  fi
  if ! g rev-parse --verify --quiet "origin/$rama" >/dev/null; then
    err "$REPO: la rama «${rama}» no existe en origin; no se actualiza."
    ramas_remotas="$(g branch -r 2>/dev/null | grep -v ' -> ' | sed 's#^ *origin/##' | tr '\n' ' ')"
    [ -z "$ramas_remotas" ] || log "  Ramas en origin: $ramas_remotas  (para cambiar: git -C $DEST switch RAMA)"
    log "  Si quieres publicarla: git -C $DEST push -u origin $rama"
    resumen="$resumen\n  ! $REPO: rama «${rama}» sin remota"; fallos=$((fallos+1)); continue
  fi

  # Estado local: cambios sin commit (solo ficheros seguidos), sin seguir, y adelanto/retraso
  modif="$(g status --porcelain --untracked-files=no | wc -l | tr -d ' ')"
  sinseguir="$(g ls-files --others --exclude-standard | wc -l | tr -d ' ')"
  cuentas="$(g rev-list --left-right --count "HEAD...origin/$rama")"
  adelante="${cuentas%%[[:space:]]*}"; atras="${cuentas##*[[:space:]]}"
  [ "$modif" -eq 0 ] || log "Nota: $modif $(plural "$modif" fichero ficheros) con cambios sin commit (se conservan)"
  [ "$sinseguir" -eq 0 ] || log "Nota: $sinseguir $(plural "$sinseguir" fichero ficheros) sin seguir (no se tocan)"

  estado="al día"; extras=""; problema=""

  # --- Actualizar ----------------------------------------------------------
  if [ "$atras" -gt 0 ]; then
    if [ "$SIMULAR" -eq 1 ]; then
      log "Simulación: traería $atras $(plural "$atras" "commit nuevo" "commits nuevos")"
      [ "$adelante" -eq 0 ] || log "Simulación: rebasaría tus $adelante $(plural "$adelante" commit commits) locales"
      [ "$modif" -eq 0 ] || log "Simulación: guardaría y reaplicaría tus cambios sin commit"
      estado="se actualizaría ($atras $(plural "$atras" commit commits))"
    else
      antes="$(g rev-parse HEAD)"; errtmp="$(mktemp)"; APARTADOS=""; APARTADOS_N=0
      actualizar() { g pull --rebase --autostash --quiet origin "$rama" >/dev/null 2>"$errtmp"; }
      if actualizar || { ! operacion_en_curso && apartar_sin_seguir "$errtmp" && actualizar; }; then
        if [ -n "$(g diff --name-only --diff-filter=U)" ]; then
          err "$REPO: se actualizó, pero tus cambios sin commit chocan con lo nuevo."
          log "  Siguen a salvo en «git -C $DEST stash list». Resuelve los ficheros en conflicto"
          log "  («git -C $DEST status») y luego «git -C $DEST stash drop»."
          problema="conflictos al reaplicar tus cambios"
        else
          estado="actualizado ($atras $(plural "$atras" commit commits))"
          [ "$APARTADOS_N" -eq 0 ] || extras="$extras; $APARTADOS_N $(plural "$APARTADOS_N" "fichero apartado" "ficheros apartados") en $APARTADOS"
          log "Actualizado: $atras $(plural "$atras" "commit nuevo" "commits nuevos") ($(g rev-parse --short "$antes") → $(g rev-parse --short HEAD))"
        fi
      else
        if operacion_en_curso; then
          g rebase --abort >/dev/null 2>&1 || true
          err "$REPO: tus commits locales chocan con los de GitHub; he cancelado el rebase y el repo queda como estaba."
          log "  Resuélvelo a mano: git -C $DEST pull --rebase origin $rama"
          problema="conflicto al rebasar (repo restaurado)"
        else
          err "$REPO: no se pudo actualizar."
          sed 's/^/  /' "$errtmp" >&2
          problema="no se pudo actualizar"
        fi
      fi
      rm -f "$errtmp"
    fi
  else
    log "Sin cambios en GitHub: ya está en la última versión ($(g rev-parse --short HEAD))"
  fi

  if [ -n "$problema" ]; then
    resumen="$resumen\n  ! $REPO: $problema"; fallos=$((fallos+1)); continue
  fi

  # --- Commits locales sin subir -------------------------------------------
  [ "$SIMULAR" -eq 1 ] && pendientes="$adelante" || pendientes="$(g rev-list --count "origin/$rama..HEAD")"
  if [ "$pendientes" -gt 0 ]; then
    if [ "$SUBIR" -eq 1 ] && [ "$SIMULAR" -eq 0 ]; then
      if g push --quiet origin "$rama" 2>/dev/null; then
        log "Subidos: $pendientes $(plural "$pendientes" commit commits) a origin/$rama"
        extras="$extras; subidos $pendientes $(plural "$pendientes" commit commits)"
      else
        err "$REPO: no se pudo subir (¿sin permiso o GitHub cambió mientras tanto?). Repite el script."
        resumen="$resumen\n  ! $REPO: $estado, pero el push falló"; fallos=$((fallos+1)); continue
      fi
    elif [ "$SUBIR" -eq 1 ]; then
      log "Simulación: subiría $pendientes $(plural "$pendientes" commit commits)"
      extras="$extras; subiría $pendientes $(plural "$pendientes" commit commits)"
    else
      log "Pendiente: $pendientes $(plural "$pendientes" "commit local" "commits locales") sin subir (usa -p, o «git -C $DEST push»)"
      extras="$extras; $pendientes $(plural "$pendientes" commit commits) sin subir (usa -p)"
    fi
  fi
  [ "$modif" -eq 0 ] || extras="$extras; $modif $(plural "$modif" fichero ficheros) con cambios sin commit"
  resumen="$resumen\n  ✓ $REPO: $estado$extras"
done

# --- Espacio de trabajo de VS Code ---------------------------------------------
# Una carpeta por repo, con rutas relativas: sirve aunque muevas CARPETA entera.
crear_workspace() {
  local fichero="$ORIGEN/rafaumh2110.code-workspace" repo coma="" carpetas=""
  [ "$WORKSPACE" -eq 1 ] || return 0
  if [ -e "$fichero" ]; then
    log "Espacio de trabajo: ya existe, no lo toco → $fichero"
    return 0
  fi
  if [ "$SIMULAR" -eq 1 ]; then
    log "Simulación: se crearía el espacio de trabajo $fichero"
    return 0
  fi
  for repo in $REPOS; do
    [ -d "$ORIGEN/$repo" ] || continue   # solo los repos que se han podido clonar
    carpetas="$carpetas$coma
    { \"name\": \"$repo\", \"path\": \"$repo\" }"
    coma=","
  done
  if [ -z "$carpetas" ]; then
    log "Espacio de trabajo: no se crea (no hay ningún repo clonado)"
    return 0
  fi
  cat > "$fichero" <<EOF2
{
  // Espacio de trabajo de VS Code creado por clonar-todo.sh. Una carpeta por repo.
  //  · Ábrelo con: File → Open Workspace from File… → rafaumh2110.code-workspace
  //  · Cada app conserva su propio .vscode/ (intérprete, depuración, tareas).
  //  · Dentro del repo «code», code.code-workspace abre las apps por separado.
  //  · Puedes editarlo: clonar-todo.sh no lo vuelve a escribir.
  "folders": [$carpetas
  ],
  "settings": {
    "files.exclude": { "**/.DS_Store": true, "**/__pycache__": true, "**/.ruff_cache": true, "**/.mypy_cache": true },
    "search.exclude": { "**/.venv*": true, "**/build": true, "**/dist": true, "**/salidas": true },
    "files.watcherExclude": { "**/.venv*/**": true, "**/build/**": true, "**/dist/**": true },
    "[python]": { "editor.defaultFormatter": "charliermarsh.ruff" }
  },
  "extensions": {
    "recommendations": ["ms-python.python", "ms-python.debugpy", "charliermarsh.ruff"]
  }
}
EOF2
  log "Espacio de trabajo creado: $fichero"
}
crear_workspace

log ""
log "=== Resumen ==="
printf '%b\n' "$resumen" | sed '/^$/d'
log ""
log "Carpeta: $ORIGEN"
[ "$fallos" -eq 0 ] || { log "Hubo $fallos aviso(s)/error(es): revisa los mensajes de arriba."; exit 1; }
