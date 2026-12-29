# clonar-todo.sh — clonar o actualizar todos los repos de RafaUMH2110

**Autor:** Rafa · Departamento de Ingeniería de Sistemas y Automática · Universidad Miguel Hernández de Elche · r.puerto@umh.es
*Generado con IA · Revisado por el autor*

Clona (o actualiza) los repos **completos** de `RafaUMH2110` (por defecto `code`, `apps` y `code_solutions`) en `~/RafaUMH2110/<repo>`. No necesita ningún otro fichero del repo, así que sirve para un Mac o Linux que aún no tiene nada clonado. Si ya tenías un clon parcial (sparse-checkout), lo completa. Es idempotente: puedes ejecutarlo cuantas veces quieras.

## Uso rápido

```bash
chmod +x clonar-todo.sh
./clonar-todo.sh                          # clona o actualiza code, apps y code_solutions
./clonar-todo.sh -n                       # simulación: no cambia nada
./clonar-todo.sh -p                       # además sube tus commits locales
./clonar-todo.sh -W                       # sin crear el espacio de trabajo de VS Code
./clonar-todo.sh -o ~/Proyectos           # otra carpeta de destino
./clonar-todo.sh -r "code apps telemetria"  # otra lista de repos
```

## Opciones

| Opción | Significado | Por defecto |
|---|---|---|
| `-u USUARIO` | Cuenta de GitHub | `RafaUMH2110` |
| `-r "LISTA"` | Repos, separados por espacios | `"code apps code_solutions"` |
| `-o CARPETA` | Carpeta que contendrá los clones | `~/RafaUMH2110` |
| `-p` | Sube (`git push`) los commits locales pendientes | — |
| `-n` | Simulación: solo hace `fetch` y cuenta qué haría | — |
| `-W` | No crea el espacio de trabajo de VS Code | crea uno |
| `-h`, `--help` | Ayuda | — |

## Qué hace con un repo que ya existe

| Situación | Qué hace |
|---|---|
| Al día | Lo indica, sin tocar nada |
| GitHub tiene commits nuevos | `pull --rebase --autostash`: trae lo nuevo y mantiene lo tuyo encima |
| Cambios sin commit | Los guarda (autostash), actualiza y los vuelve a aplicar |
| Commits locales sin subir | Los conserva y los anota en el resumen; con `-p` los sube |
| Tus cambios sin commit chocan con lo nuevo | Quedan a salvo en `git stash list`; el repo se marca con `!` y se dice qué resolver |
| Tus commits chocan con los de GitHub | Cancela el rebase y deja el repo como estaba; hay que resolverlo a mano |
| Operación a medias (rebase, merge) o conflictos sin resolver | No lo toca y explica cómo terminarla o cancelarla |
| HEAD suelto, rama sin remota o carpeta que no es un repo | No lo toca y lo avisa |
| Ficheros sin seguir | Los menciona y no los toca |
| Fichero sin seguir que estorba (GitHub trae uno con el mismo nombre, p. ej. `.DS_Store`) | Lo **aparta** (no lo borra) a `CARPETA/.apartados/REPO/FECHA/`, avisa y reintenta la actualización |

Cada repo aparece en el resumen final con su estado (`✓` correcto, `↻` simulación, `!` o `✗` requiere atención). Códigos de salida: `0` todo bien · `1` algún repo con aviso o error · `2` opción desconocida.

## Espacio de trabajo de VS Code

Al terminar crea `~/RafaUMH2110/rafaumh2110.code-workspace` (en la carpeta de destino), con una carpeta por repo clonado (`code`, `apps`…), rutas relativas y los ajustes habituales (ocultar `__pycache__` y `.venv`, formateo con Ruff). Ábrelo en VS Code con **File → Open Workspace from File…**. Si ya existe **no se toca**, así que puedes personalizarlo; `-W` no lo crea. Dentro de `code`, `code.code-workspace` y `pdf2pptxgraph/pdf2pptxgraph.code-workspace` abren las apps por separado.

## En lorca.umh.es: `clonar-todo-lorca.sh`

Para el servidor lorca, donde los repos viven en `/home/rpuerto/RafaUMH2110`. Es el primer paso antes de `instalar-todo-lorca.sh`, y también sirve para ponerlos al día.

```bash
# En lorca, como rpuerto (basta con copiar este fichero; no necesita nada más que git)
chmod +x clonar-todo-lorca.sh && ./clonar-todo-lorca.sh
cd /home/rpuerto/RafaUMH2110/code/scripts/instalar-todo && ./instalar-todo-lorca.sh -h
```

Hace dos cosas: clona `code` si aún no está (trae `clonar-todo.sh`) y ejecuta el `clonar-todo.sh` del propio repo con `-o /home/rpuerto/RafaUMH2110`, que clona `apps` y `code_solutions` y actualiza los tres sin pisar cambios locales. Así la lógica es la de este mismo script y no hay dos copias que mantener.

- Las opciones se pasan tal cual a `clonar-todo.sh`: `-n` (simulación), `-p` (subir commits locales), `-r "code"` (solo ese repo), `-W` (sin espacio de trabajo de VS Code).
- Si ya hay un clon de `code` hecho antes (p. ej. por `instalar-todo-lorca.sh`, que a veces es parcial: solo algunas carpetas) y no trae `clonar-todo.sh`, lo completa y lo actualiza antes de seguir.
- Si se ejecuta con `sudo` o como root, se repite como `rpuerto`, para que los ficheros no queden a nombre de root.
- Otro usuario o carpeta: `USUARIO_LORCA=otro DESTINO=/ruta ./clonar-todo-lorca.sh` (la carpeta también se puede dar con `-o /ruta`; `-o` sin carpeta da error).
- Hace falta que lorca llegue a `github.com` por HTTPS; la restricción de lorca a http solo afecta a cómo se sirve la web.

## Notas

- Si la rama local no existe en GitHub (p. ej. el clon local está en `master` y el repo usa `main`), no toca nada y muestra las ramas de `origin` y cómo cambiar: `git -C ~/RafaUMH2110/REPO switch main`.
- Reescribir con rebase afecta solo a tus commits locales **no subidos**. Si ya los habías subido, usa `git pull` normal.
- `code_solutions` es un repo **privado**: inicia sesión antes (`gh auth login`) o configura un token en las credenciales de git, también en lorca. Si no hay sesión, ese repo sale como «no se pudo clonar» en el resumen, los demás se clonan igual y el script termina con código 1. Para saltártelo: `-r "code apps"`.
- `clonar-code.sh` ([`../clonar-code/`](../clonar-code/instrucciones-clonar-code.md)) hace algo parecido para `code` con comprobación de directorios y `--cron`; este script es el equivalente genérico para varios repos.
- El commit automático del portal en `apps` (`Update artifacts portal (auto-sync)`) se integra sin problema con el rebase.
