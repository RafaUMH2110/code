# Manejar el clon local, las ramas y los PR

**Autor:** Rafa · Departamento de Ingeniería de Sistemas y Automática · Universidad Miguel Hernández de Elche · r.puerto@umh.es
*Generado con IA · Revisado por el autor*

Última revisión: 2026-12-09. Guía práctica para el día a día con tu clon local de `RafaUMH2110/code` cuando Claude trabaja en ramas y abre PR. Cada comando va con su explicación y sus parámetros. Complementa a [`trabajar-con-el-clon-y-vscode.md`](trabajar-con-el-clon-y-vscode.md) (VS Code y asistente) y a [`guia-parches-git.md`](guia-parches-git.md) (parches).

Convención de esta guía: las líneas que empiezan por `$` las escribes tú en la Terminal; lo que va debajo, sin `$`, es un ejemplo de lo que verás. Los textos entre `<…>` los sustituyes tú.

---

## 1. Conceptos mínimos

| Concepto | Qué es |
|---|---|
| **Repositorio (repo)** | La carpeta del proyecto con todo su historial. |
| **Clon** | Tu copia local del repo de GitHub: `~/RafaUMH2110/code`. |
| **`origin`** | El nombre que git da a la dirección del repo en GitHub (`https://github.com/RafaUMH2110/code`). |
| **Commit** | Una foto del proyecto en un momento, con mensaje y autor. |
| **Rama (branch)** | Una línea de commits con nombre. `main` es la rama estable; cada mejora vive en su rama (`feat/…`, `fix/…`, `docs/…`, `refactor/…`). |
| **Rama local / remota** | `feat/x` es la tuya, en tu disco. `origin/feat/x` es la copia que se vio por última vez en GitHub. Se actualizan con `git fetch`. |
| **HEAD** | La rama (o commit) en la que estás ahora mismo. |
| **PR (pull request)** | La petición en GitHub de fusionar una rama en otra, con revisión y comprobaciones (CI). |
| **Base de un PR** | La rama en la que se fusionará. Normalmente `main`; en PR **apilados** es otra rama de mejora. |
| **Fusionar (merge)** | Traer los commits de una rama a otra. |

Regla de oro de este repo (ver `CLAUDE.md`): **se trabaja en ramas y se abre un PR; nada de force-push a `main`.**

---

## 2. Dónde estás y qué hay

### 2.1 Ir a la carpeta del repo

```
$ cd ~/RafaUMH2110/code
```

- `cd` (change directory): cambia de carpeta.
- `~` es tu carpeta personal (`/Users/rafa`). Si el clon está en otro sitio, usa esa ruta.
- Todos los comandos `git …` se ejecutan **dentro** del repo (o de cualquier subcarpeta suya).

Comprobar que estás en el repo y en qué carpeta:

```
$ pwd
/Users/rafa/RafaUMH2110/code
```

- `pwd` (print working directory): muestra la carpeta actual.

### 2.2 `git status`: el comando que más usarás

```
$ git status
On branch main
Your branch is up to date with 'origin/main'.

nothing to commit, working tree clean
```

Qué te dice:

- **On branch …**: la rama actual.
- **up to date / ahead / behind**: si tu rama coincide con la remota, va por delante (tienes commits sin subir) o por detrás (hay commits en GitHub que no tienes).
- **Changes not staged / Untracked files**: tienes ficheros modificados o nuevos sin commitear.
- **working tree clean**: no hay nada pendiente. **Es el estado que quieres antes de cambiar de rama.**

Versión corta:

```
$ git status -sb
## main...origin/main
 M pdf2pptxgraph/app-macos/main.py
?? notas.txt
```

- `-s` (short): una línea por fichero. `M` modificado, `A` añadido, `??` sin seguimiento.
- `-b` (branch): añade la línea de rama (`##`).

### 2.3 Ver las ramas

```
$ git branch -vv
* main                      3f2a1c9 [origin/main] Merge pull request #110 …
  feat/pdf2pptxgraph-dmg    8d41b07 [origin/feat/pdf2pptxgraph-dmg] Ventana del .dmg …
```

- `git branch`: lista las ramas **locales**. El `*` marca la actual.
- `-v` (verbose): añade el último commit de cada rama.
- `-vv` (muy verbose): añade además la rama remota que sigue cada una y si va `ahead`/`behind`.
- `-a` (all): incluye también las remotas (`remotes/origin/…`).
- `-r` (remote): solo las remotas.

```
$ git branch -a --list '*pdf2pptxgraph*'
```

- `--list '<patrón>'`: filtra por nombre; las comillas evitan que la shell expanda el `*`.

### 2.4 Ver el historial

```
$ git log --oneline --graph --decorate -15
```

- `log`: historial de commits.
- `--oneline`: un commit por línea (hash corto + mensaje).
- `--graph`: dibuja las ramas y fusiones como un árbol de ASCII.
- `--decorate`: muestra a qué ramas/etiquetas apunta cada commit (`HEAD -> main, origin/main`).
- `-15` (o `-n 15`): solo los últimos 15.
- Ver todas las ramas a la vez: añade `--all`.
- Salir del visor: tecla `q`.

Qué ha hecho una rama respecto a `main`:

```
$ git log --oneline main..feat/pdf2pptxgraph-dmg
```

- `A..B` significa «commits que están en B y no en A». Aquí: lo que aporta la rama del .dmg.

### 2.5 Ver los cambios

```
$ git diff                 # lo que has tocado y aún no está preparado (staged)
$ git diff --staged        # lo ya preparado con git add
$ git diff main...feat/pdf2pptxgraph-dmg --stat
```

- `--staged` (sinónimo `--cached`): compara lo preparado con el último commit.
- `--stat`: resumen por fichero (líneas añadidas/quitadas) en lugar del detalle.
- `A...B` (tres puntos): cambios de B desde que se separó de A.
- `--name-only`: solo los nombres de fichero.

---

## 3. Traer novedades de GitHub

### 3.1 `git fetch`

```
$ git fetch origin
From https://github.com/RafaUMH2110/code
 * [new branch]      feat/pdf2pptxgraph-figuras-multiples -> origin/feat/pdf2pptxgraph-figuras-multiples
```

- `fetch`: descarga las novedades de GitHub (ramas nuevas, commits nuevos) **sin tocar tus ficheros ni tus ramas locales**. Es seguro, puedes ejecutarlo siempre.
- `origin`: de qué remoto. Si lo omites, usa `origin`.
- `--prune` (o `-p`): además olvida las ramas remotas que ya se borraron en GitHub. Recomendable: `git fetch --prune`.
- `--all`: hace fetch de todos los remotos (aquí solo hay uno).

### 3.2 `git pull`

```
$ git pull
```

- `pull` = `fetch` + fusionar en la rama actual lo que se descargó. **Cambia tus ficheros.**
- Solo actualiza **la rama en la que estás**. Por eso conviene tenerla limpia (`git status`).
- `--ff-only`: solo avanza si es un avance «limpio» (sin fusión). Si no puede, falla y no toca nada. **Es la opción más segura:**

```
$ git pull --ff-only
```

Si te dice `fatal: Not possible to fast-forward, aborting.`, tu rama local tiene commits propios que no están en GitHub (o al revés). No fuerces: mira `git log --oneline --graph --all -20` y consulta la sección 9.

---

## 4. Cambiar de rama y probar el trabajo de Claude

Este es el flujo que usarás cada vez que haya un PR para probar.

### 4.1 Receta completa

```
$ cd ~/RafaUMH2110/code
$ git status                       # debe decir: working tree clean
$ git fetch --prune origin         # ver las ramas nuevas
$ git switch feat/pdf2pptxgraph-figuras-multiples
$ git pull --ff-only               # asegurar que tienes el último commit
$ cd pdf2pptxgraph/app-macos
$ ./construir_app.sh               # construir la app con esa rama
```

### 4.2 `git switch`

```
$ git switch <rama>
Branch '<rama>' set up to track remote branch '<rama>' from 'origin'.
Switched to a new branch '<rama>'
```

- `switch`: cambia de rama (los ficheros de la carpeta cambian al contenido de esa rama).
- Si la rama **no existe en local pero sí en `origin`**, git la crea y la enlaza con la remota (por eso antes se hace `fetch`).
- `-c <nombre>` (create): crea una rama nueva y cambia a ella: `git switch -c fix/mi-arreglo`.
- `-c <nombre> <origen>`: crea desde otro punto: `git switch -c fix/x origin/main`.
- `-` (guion): vuelve a la rama anterior: `git switch -`.
- `git checkout <rama>` hace lo mismo (es el comando antiguo); `switch` es más claro.

Si git se queja de **«Your local changes would be overwritten»**, tienes cambios sin guardar que chocarían: o los commiteas (§6), o los apartas con `git stash` (§7). No uses `-f`.

### 4.3 Probar y volver

```
$ git switch main
$ git pull --ff-only
```

La carpeta vuelve a ser exactamente `main`. Nada se pierde: cada rama conserva lo suyo.

### 4.4 Probar sin construir la app (rápido)

Dentro de `pdf2pptxgraph/`:

```
$ cd ~/RafaUMH2110/code/pdf2pptxgraph
$ python3 pruebas/probar.py          # pruebas del motor (varios minutos)
$ python3 pruebas/probar_app.py      # pruebas de la app
```

- Si `PySide6` no está instalado fuera de la app, usa el entorno de VS Code (`trabajar-con-el-clon-y-vscode.md`).
- En un servidor sin pantalla, antepón `QT_QPA_PLATFORM=offscreen`.
- Al final debe decir **«Todas las comprobaciones … han pasado.»**

### 4.5 Qué hace `construir_app.sh`

- `./construir_app.sh`: el `./` significa «ejecuta el script de **esta** carpeta». Hay que estar en `pdf2pptxgraph/app-macos`.
- Si dice `Permission denied`: `chmod +x construir_app.sh` (da permiso de ejecución; es un cambio local, `git status` puede mostrarlo).
- Genera la app y el `.dmg`. Para **solo** el `.dmg`: `./crear_dmg.sh`.
- La fecha «Generada el» de la ventana *Acerca de* es la de esa construcción; la «Código del» la fija `./sellar_modificacion.sh` (§8).

---

## 5. Las ramas y PR de ahora

Estado a 2026-12-09. Los PR están **apilados** (uno depende del anterior):

| PR | Rama | Base | Qué trae |
|---|---|---|---|
| #111 | `fix/pdf2pptxgraph-maximo-automatico` | `main` | Máx. diapositivas «Automático» aparece y se guarda bien |
| #112 | `refactor/pdf2pptxgraph-motor-paquete` | #111 | El motor pasa a ser un paquete con una sola copia (llegó a `main` con el #116) |
| #113 | `feat/pdf2pptxgraph-dmg` | `main` | Ventana del `.dmg` rediseñada |
| #114 | `feat/pdf2pptxgraph-figuras-multiples` | #112 | Hasta tres figuras por diapositiva (llegó a `main` con el #116) |
| #116 | `feat/pdf2pptxgraph-figuras-multiples` | `main` | #112 y #114 juntos; ya fusionado |

### 5.1 Qué significa «apilado»

`#114` incluye todos los commits de `#112`, que incluye los de `#111`. Consecuencias:

- Si pruebas `#114` estás probando también `#111` y `#112`.
- **Orden de fusión: #111 → #112 → #114.** `#113` es independiente y puede ir en cualquier momento.
- **Antes de fusionar un PR apilado, cambia su base a `main`** (botón *Edit* junto al título del PR, campo *base*). Si no, se fusiona en la rama de debajo y su contenido **no llega a `main`**: pasó con #112 y #114 (hubo que abrir el #116). Con la base en `main`, además, el PR muestra solo sus commits propios una vez fusionado el anterior.
- Si ya has fusionado uno en la rama equivocada, no pasa nada: la rama sigue teniendo todo; se abre un PR nuevo de esa rama a `main`.
- Al fusionar #111 y **borrar su rama** (botón «Delete branch»), GitHub cambia solo la base de #112 a `main`. Haz lo mismo con #112 → #114. Si no lo hiciera, edita la base en el PR (botón *Edit* junto al título).

### 5.2 Cómo probar el apilado entero con una sola rama

Basta con cambiar a la **última** (#114), que ya lo contiene todo:

```
$ git switch feat/pdf2pptxgraph-figuras-multiples
```

Para probar solo el .dmg: `git switch feat/pdf2pptxgraph-dmg`.

---

## 6. Cuando tú también cambias cosas

### 6.1 Preparar y guardar (commit)

```
$ git status -sb
$ git add pdf2pptxgraph/app-macos/main.py
$ git commit -m "fix(pdf2pptxgraph): corrige el texto del botón"
```

- `git add <fichero>`: prepara (stage) ese fichero para el commit. Con una carpeta, prepara todo lo suyo. `git add -p` te deja elegir trozos.
- Evita `git add -A` / `git add .` a ciegas: puede colar `config.ini`, bases de datos o `__pycache__`, que **no se commitean** (`CLAUDE.md`). Revisa antes con `git status`.
- `git commit -m "<mensaje>"`: crea el commit. `-m` es el mensaje; **en español**.
- Mensajes con prefijo `feat:`, `fix:`, `docs:`, `refactor:` y el ámbito entre paréntesis.
- `git commit --amend`: reescribe el **último** commit (solo si aún **no** lo has subido).

### 6.2 Subir (push)

```
$ git push -u origin feat/mi-mejora
```

- `push`: sube commits a GitHub.
- `origin`: destino. `feat/mi-mejora`: la rama.
- `-u` (`--set-upstream`): enlaza la rama local con la remota; solo la primera vez. Después basta `git push`.
- **Nunca** `git push --force` a `main`. Si algún día necesitas reescribir una rama tuya ya subida, usa `--force-with-lease` (falla si alguien más ha subido algo mientras tanto).

### 6.3 Crear una rama nueva para un cambio tuyo

```
$ git switch main
$ git pull --ff-only
$ git switch -c fix/pdf2pptxgraph-lo-que-sea
```

Nombres: `feat/…` (novedad), `fix/…` (error), `docs/…` (documentación), `refactor/…` (reorganizar sin cambiar el comportamiento); en minúsculas y con guiones.

### 6.4 Antes de subir un cambio grande

```
$ python3 scripts/mantenimiento-repos/auditar-repos.py
$ cd pdf2pptxgraph/app-macos && bash sellar_modificacion.sh
```

- `auditar-repos.py`: comprueba la salud del repo (ver su README).
- `sellar_modificacion.sh`: pone en `main.py` la fecha y hora de «última modificación». **Si cambias el código de la app, ejecútalo antes de commitear**; la prueba de la app falla si la fecha no coincide o es del futuro.

---

## 7. Apartar cambios sin commitear: `git stash`

Cuando quieres cambiar de rama y tienes cosas a medias:

```
$ git stash push -m "prueba a medias"
Saved working directory and index state On main: prueba a medias
$ git switch feat/otra-rama
   … haces lo que sea …
$ git switch main
$ git stash pop
```

- `stash push`: guarda los cambios y deja la carpeta limpia. `-m` pone nombre.
- `-u` (`--include-untracked`): guarda también ficheros nuevos sin seguimiento.
- `git stash list`: lista lo guardado (`stash@{0}`, `stash@{1}`…).
- `git stash pop`: recupera el último y lo borra de la lista. `git stash apply` lo recupera y lo conserva.
- `git stash drop stash@{0}`: borra uno.

---

## 8. Después de fusionar un PR

### 8.1 Actualizar `main`

```
$ git switch main
$ git pull --ff-only
$ git log --oneline -5
```

Deberías ver el commit de fusión (`Merge pull request #111 …`) o, si usaste *squash*, un único commit con el título del PR.

### 8.2 Limpiar ramas

```
$ git fetch --prune origin
$ git branch --merged main
$ git branch -d fix/pdf2pptxgraph-maximo-automatico
```

- `git branch --merged main`: ramas locales ya incluidas en `main` (seguras de borrar).
- `-d` (delete): borra una rama **solo si está fusionada**; si no, se niega y te avisa.
- `-D`: borra aunque no esté fusionada. **Úsalo solo si estás seguro** de que no quieres ese trabajo.
- Si fusionaste con **squash**, git no reconoce la rama como fusionada y `-d` se queja aunque el contenido esté dentro. Comprueba en GitHub que el PR figura como *Merged* y entonces usa `-D`.
- Borrar la rama remota: `git push origin --delete <rama>` (o el botón *Delete branch* del PR).

### 8.3 Si una rama apilada se queda atrás

Tras fusionar #111 (squash) puede que #112 muestre conflictos porque sus commits «antiguos» ya no coinciden con `main`. Si te pasa, no lo arregles a mano: dímelo y reconstruyo la rama sobre `main`. (Técnicamente es un `git rebase --onto main <base-vieja> <rama>`.)

---

## 9. Cuando algo sale raro

| Síntoma | Qué significa | Qué hacer |
|---|---|---|
| `Your local changes would be overwritten by checkout` | Tienes cambios sin guardar que chocan con la rama destino | Commitea (§6.1) o `git stash push -u` (§7) y repite |
| `fatal: Not possible to fast-forward` | Tu rama y la de GitHub han divergido | `git log --oneline --graph --all -20`; si no tienes nada tuyo importante: `git reset --hard origin/<rama>` (ver abajo) |
| `error: pathspec '<rama>' did not match` | La rama no existe en local ni se ha descargado | `git fetch --prune origin` y comprueba el nombre con `git branch -a` |
| `CONFLICT (content): Merge conflict in …` | Dos cambios tocan las mismas líneas | Abre el fichero; verás `<<<<<<<`, `=======`, `>>>>>>>`. Deja la versión correcta, borra las marcas, `git add <fichero>` y `git commit` (o `git merge --abort` para deshacer) |
| `Permission denied (publickey)` / pide usuario | Falta autenticación con GitHub | `gh auth status` y `gh auth login` |
| `detected dubious ownership` | Carpeta de otro usuario | `git config --global --add safe.directory ~/RafaUMH2110/code` |
| El script dice `Permission denied` | Sin permiso de ejecución | `chmod +x <script>` |

### 9.1 Deshacer, de menos a más drástico

```
$ git restore <fichero>              # descarta tus cambios en un fichero (NO se pueden recuperar)
$ git restore --staged <fichero>     # saca un fichero de lo preparado, sin perder los cambios
$ git revert <commit>                # crea un commit nuevo que deshace otro (seguro, queda historial)
$ git reset --hard origin/<rama>     # deja tu rama idéntica a la de GitHub; PIERDE lo local
```

- `restore`: vuelve el fichero al último commit.
- `revert`: la forma segura de deshacer algo ya subido o fusionado.
- `reset --hard`: **destructivo.** Antes mira `git status` y `git log origin/<rama>..HEAD` (los commits que perderías). Si dudas, crea antes una copia de seguridad: `git branch copia-seguridad`.

### 9.2 Red de seguridad: `git reflog`

```
$ git reflog -10
```

Muestra los últimos movimientos de `HEAD`, incluso de commits «perdidos» tras un `reset`. Con el hash puedes volver: `git switch -c rescate <hash>`.

---

## 10. GitHub desde la Terminal: `gh`

`gh` es la herramienta oficial de GitHub; ya la tienes autenticada.

```
$ gh pr list                          # PR abiertos
$ gh pr view 114                      # detalle de un PR
$ gh pr checks 114                    # estado de las comprobaciones (CI)
$ gh pr checkout 114                  # trae la rama del PR y cambia a ella
$ gh pr merge 114 --merge --delete-branch
```

- `pr list`: `--state all` incluye cerrados/fusionados; `--base main` filtra por base.
- `pr view <n>`: `--web` lo abre en el navegador; `--comments` muestra comentarios.
- `pr checks <n>`: `--watch` se queda esperando hasta que acaben.
- `pr checkout <n>`: equivale a `fetch` + `switch` de la rama del PR (no hace falta saber su nombre).
- `pr merge <n>`: elige **una** de `--merge` (commit de fusión), `--squash` (un solo commit) o `--rebase`; `--delete-branch` borra la rama al terminar. **Hazlo en orden en los PR apilados (§5).**
- Comprobar sesión: `gh auth status`.

---

## 11. Plantillas de comandos para copiar

**A) Probar una rama de Claude**
```
cd ~/RafaUMH2110/code && git status -sb
git fetch --prune origin
git switch <rama> && git pull --ff-only
cd pdf2pptxgraph/app-macos && ./construir_app.sh
```
Si `git status -sb` muestra cambios tuyos, resuélvelos primero (§6/§7).

**B) Volver a una carpeta limpia y al día**
```
cd ~/RafaUMH2110/code
git switch main && git pull --ff-only
```

**C) Fusionar los PR apilados (en orden)**
```
gh pr merge 111 --merge --delete-branch
gh pr merge 112 --merge --delete-branch
gh pr merge 114 --merge --delete-branch
gh pr merge 113 --merge --delete-branch
git switch main && git pull --ff-only && git fetch --prune origin
```
Antes de cada uno, `gh pr checks <n>` debe estar en verde. Si tras fusionar uno el siguiente muestra conflictos, para y avísame (§8.3).

**D) Limpiar las ramas locales ya fusionadas**
```
git switch main && git pull --ff-only
git branch --merged main
git branch -d <rama>
```

**E) Ver en qué estado está todo**
```
git status -sb
git branch -vv
git log --oneline --graph --decorate --all -20
gh pr list
```

---

## 12. Reglas que no se rompen en este repo

- No renombres ni muevas `macos/`, `windows/`, `linux/` ni las carpetas de `scripts/`: los instaladores y los manuales enlazan a esas rutas.
- No commitees claves de API, `config.ini`, bases de datos ni `__pycache__`. Las claves van en variables de entorno o en `.env` local (ya excluido).
- El colector TeleMet **no** vive aquí: su única fuente es el repo `apps`.
- Las mejoras del conversor PDF a PowerPoint se hacen en `pdf2pptxgraph/`; `pdf-a-pptx/` y `macos/pdf-a-pptx/` se dejan como están.
- Mensajes de commit en español. Si cambias una app, actualiza su manual y la tabla de apps del README.

---

## 13. Glosario rápido de parámetros

| Parámetro | Significado |
|---|---|
| `-m "<texto>"` | Mensaje (commit, stash) |
| `-u` | En `push`: enlazar con la remota. En `stash`: incluir ficheros sin seguimiento |
| `-c` | En `switch`: crear la rama |
| `-d` / `-D` | Borrar rama (segura / forzada) |
| `-a` / `-r` | Todas las ramas / solo remotas |
| `-v` / `-vv` | Más detalle |
| `-s` / `-b` | Salida corta / mostrar rama |
| `--oneline` | Un commit por línea |
| `--graph` | Dibuja el árbol de ramas |
| `--decorate` | Muestra a qué rama apunta cada commit |
| `--all` | Todas las ramas (en `log`) |
| `--stat` | Resumen de cambios por fichero |
| `--staged` | Lo preparado con `git add` |
| `--prune` | Olvidar ramas remotas ya borradas |
| `--ff-only` | Solo avanzar sin crear fusiones; si no se puede, falla |
| `--merged <rama>` | Solo ramas ya incluidas en esa rama |
| `--force-with-lease` | Forzar con red de seguridad (solo en ramas tuyas) |
| `--hard` | En `reset`: descartar también los ficheros (destructivo) |
