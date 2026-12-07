# Trabajar con el clon del repo en VS Code y con el asistente de mejoras

**Autor:** Rafa · Departamento de Ingeniería de Sistemas y Automática · Universidad Miguel Hernández de Elche · r.puerto@umh.es
*Generado con IA · Revisado por el autor*
*Redactado el 2026-12-07.*

Esta guía describe el flujo de trabajo **recomendado**: editar código en un **clon del repo `RafaUMH2110/code`** (no en una copia descomprimida de un zip), con VS Code y con el asistente de mejoras. Así todo lo que cambies queda en git, se puede revisar en un PR y lo puede leer Claude en futuras sesiones.

> **Regla de oro:** lo que no está en un commit subido a GitHub no existe para nadie más, ni para Claude en otra sesión. Las copias sueltas (`~/Programas/…`, zips, carpetas de Time Machine) son solo para ejecutar, nunca la fuente.

---

## 1. Qué es cada cosa

| Cosa | Dónde está | Para qué |
|---|---|---|
| **Clon del repo** | `~/RafaUMH2110/code` | La copia de trabajo, con git. Aquí se edita y se hacen commits |
| **Repo en GitHub** | `github.com/RafaUMH2110/code` | La fuente compartida. Claude lo lee en sesiones nuevas |
| **Asistente de mejoras** | `~/RafaUMH2110/code/asistente-mejoras` | El programa de terminal que propone y aplica cambios en el código objetivo |
| **Código objetivo** | `~/RafaUMH2110/code/pdf2pptxgraph` | El código que el asistente modifica (PDF2PPTXGraph) |
| **App de macOS** | `pdf2pptxgraph/app-macos` | Donde está `main.py` y donde se ejecuta la app. Su `.venv` tiene PySide6 |
| **Espacio de trabajo** | `code.code-workspace` (raíz del repo) | Abre en VS Code todas las carpetas del repo a la vez |

---

## 2. Preparación inicial (una sola vez)

### 2.1. Tener el clon

Si no existe:

```bash
mkdir -p ~/RafaUMH2110
cd ~/RafaUMH2110
gh repo clone RafaUMH2110/code
cd code
git status        # debe decir «nothing to commit, working tree clean»
```

Si ya existe, actualízalo antes de empezar cualquier cosa:

```bash
cd ~/RafaUMH2110/code
git checkout main
git pull --ff-only origin main
```

### 2.2. Crear el entorno de la app (`.venv`)

El `.venv` **no** se versiona. Se crea dentro de `app-macos/`, como explica `pdf2pptxgraph/app-macos/MANUAL_VSCODE.md`:

```bash
cd ~/RafaUMH2110/code/pdf2pptxgraph/app-macos
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Comprueba que funciona:

```bash
.venv/bin/python -c "import PySide6, anthropic; print('ok')"
```

### 2.3. Crear el entorno del asistente

```bash
cd ~/RafaUMH2110/code/asistente-mejoras
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env     # y pon ahí tu ANTHROPIC_API_KEY (ver §6)
```

---

## 3. Abrir el espacio de trabajo en VS Code

### 3.1. Espacio del repo entero (recomendado)

`code.code-workspace` está en la raíz del repo y abre a la vez todas las apps (macOS, CLI, pruebas, asistente, scripts…), cada una con su `.vscode/`.

1. En VS Code: **File → Open Workspace from File…**
2. Elige `~/RafaUMH2110/code/code.code-workspace`.
3. Espera a que Pylance indexe. Si te pregunta por el intérprete, elige el de `app-macos/.venv` (ver §4).

> Este espacio define `python.defaultInterpreterPath` como `/opt/homebrew/bin/python3.14`. Para trabajar con PDF2PPTXGraph, **cambia el intérprete del fichero que estés editando** (§4); no hace falta tocar el workspace.

### 3.2. Espacio del asistente y del código objetivo

Si solo vas a usar el asistente con PDF2PPTXGraph, abre `asistente-mejoras/asistente-mejoras.code-workspace`: tiene dos carpetas, «Asistente de mejoras» y «Objetivo · PDF2PPTXGraph» (`../pdf2pptxgraph`).

### 3.3. Qué hace VS Code con cada carpeta

Cada carpeta del espacio aplica su propio `.vscode/settings.json` (intérprete, Pylance, formateador). Por eso el espacio multi-raíz funciona: no hay que tocar nada a mano. Si Pylance marca `PySide6` como no resuelto en `main.py`, mira §8.

---

## 4. Elegir el intérprete correcto

Cada fichero debe usar el Python del entorno de su app:

| Si editas… | Intérprete |
|---|---|
| `pdf2pptxgraph/app-macos/*.py` | `pdf2pptxgraph/app-macos/.venv/bin/python` |
| `asistente-mejoras/**/*.py` | `asistente-mejoras/.venv/bin/python` |

Para cambiarlo: abre un `.py` de esa carpeta, pulsa `Cmd+Shift+P` → **Python: Select Interpreter** → **Enter interpreter path…** → elige la ruta.

Con la carpeta `pdf2pptxgraph/` abierta sola, el `.vscode/settings.json` de esa carpeta ya apunta a `app-macos/.venv`.

---

## 5. Configurar el asistente para trabajar sobre el clon

El fichero es `asistente-mejoras/asistente.toml`. El repo ya trae:

```toml
objetivo = "../pdf2pptxgraph"
```

Eso significa «el código a modificar es la carpeta hermana». Como el asistente vive en el clon, la ruta relativa funciona siempre que no muevas las carpetas.

**Intérprete para ejecutar las pruebas.** El asistente usa un Python con PySide6 para lanzar `pruebas/probar_app.py`, `ruff` y `mypy`. Con `python_objetivo = "auto"` busca un `.venv` en el código objetivo o junto a él, pero el `.venv` de la app está en `app-macos/`. Hay dos opciones:

- **En la sesión**, sin tocar ficheros: `/python /Users/rafa/RafaUMH2110/code/pdf2pptxgraph/app-macos/.venv/bin/python`.
- **Fijo**, en tu copia local de `asistente.toml` (no lo subas con tu ruta personal):
  ```toml
  python_objetivo = "/Users/rafa/RafaUMH2110/code/pdf2pptxgraph/app-macos/.venv/bin/python"
  ```

El asistente muestra al arrancar qué intérprete está usando. Si dice «ninguno» o `python3` a secas, las pruebas fallarán por falta de PySide6.

**Lanzarlo:**

```bash
cd ~/RafaUMH2110/code/asistente-mejoras
./asistente-mejoras
```

Ver `asistente-mejoras/MANUAL_DE_USO.md` para los comandos de dentro de la sesión.

---

## 6. Claves de API

- La clave va en `asistente-mejoras/.env` (ignorado por git), **nunca** en `asistente.toml` ni en el código.
- El repo bloquea los push con claves reales (protección de GitHub). Si ocurre, **no** uses «allow the secret»: quita la clave del fichero, rota la clave en console.anthropic.com si ha salido del disco, y vuelve a intentar.
- Antes de subir, mira que no haya claves en lo que vas a commitear:
  ```bash
  git diff --cached | grep -E "sk-ant-|sk-|AIza|ghp_" || echo "limpio"
  ```

---

## 7. Flujo de trabajo: una mejora de principio a fin

### 7.1. Crear una rama

Nunca trabajes en `main`:

```bash
cd ~/RafaUMH2110/code
git checkout main && git pull --ff-only origin main
git checkout -b feat/pdf2pptxgraph-mejora-nombre
```

Prefijos: `feat/` (nueva función), `fix/` (arreglo), `docs/` (documentación).

### 7.2. Dejar que el asistente trabaje

Lanza el asistente, describe la mejora y deja que proponga cambios. Los ficheros se escriben **directamente en el clon**, así que `git status` te los enseña. Revisa siempre la diferencia:

```bash
git status
git diff
```

Si el asistente toca un fichero que no debía, deshazlo con `git restore <fichero>` antes de seguir.

### 7.3. Probar

Desde `app-macos/`, con su `.venv`:

```bash
cd ~/RafaUMH2110/code/pdf2pptxgraph/app-macos
.venv/bin/ruff check .
.venv/bin/mypy
cd ../pruebas
../app-macos/.venv/bin/python probar_app.py
../app-macos/.venv/bin/python probar.py
```

Si tocaste el motor (`app-macos/motor/pdf_a_pptx.py`), también hay que copiarlo a `cli/pdf_a_pptx.py`: **la CI comprueba que las dos copias son idénticas**. El asistente lo hace solo gracias a `espejos` en `asistente.toml`, pero compruébalo:

```bash
diff -u pdf2pptxgraph/cli/pdf_a_pptx.py pdf2pptxgraph/app-macos/motor/pdf_a_pptx.py && echo "iguales"
```

Y, antes de entregar, actualiza la fecha de `main.py` con su script (no la escribas a mano):

```bash
cd ~/RafaUMH2110/code/pdf2pptxgraph/app-macos
./sellar_modificacion.sh
```

Si cambiaste una app, actualiza su manual (`MANUAL.md`, `MANUAL_VSCODE.md`) y la tabla de apps del README raíz, según `CLAUDE.md`.

### 7.4. Commit

Mensajes en **español**, con las líneas de atribución de la sesión al final:

```bash
git add -A
git status          # revisa que no entra nada de __pycache__, .venv, .env, config.ini ni bases de datos
git commit -m "pdf2pptxgraph: descripción breve

Explicación de qué cambia y por qué.

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_…"
```

`.gitignore` ya excluye `.venv`, `__pycache__`, `.env`, `config.ini`, `build/`, `dist/` y `.empaquetado/`. Si `git status` muestra algo de eso, es que falta una regla: avísame en vez de forzarlo con `git add -f`.

### 7.5. Subir y abrir PR

```bash
git push -u origin HEAD
gh pr create --base main --title "pdf2pptxgraph: descripción breve" --body "Qué cambia y cómo se prueba.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

https://claude.ai/code/session_…"
```

Si `gh pr create` falla por GraphQL, usa la API REST: `gh api repos/RafaUMH2110/code/pulls -f title=… -f head=… -f base=main -f body=…`.

### 7.6. Revisar y mezclar

- Revisa el PR en GitHub (pestaña *Files changed*) y mira que el CI pase.
- Mezcla con **Merge** (no squash ni rebase) para conservar el historial de la rama, o dímelo y lo hago yo.
- Después, en el clon, vuelve a `main`:

```bash
git checkout main && git pull --ff-only origin main
git branch -d feat/pdf2pptxgraph-mejora-nombre
```

---

## 8. Problemas frecuentes

| Síntoma | Causa | Solución |
|---|---|---|
| Pylance: «Import "PySide6.QtCore" could not be resolved» en `main.py` | VS Code usa un intérprete sin PySide6 | §4: elige `app-macos/.venv/bin/python` |
| El asistente dice que las pruebas «no encuentran PySide6» | `python_objetivo` apunta a un Python sin Qt | §5: pon `/python` con la ruta del `.venv` de `app-macos` |
| `git status` muestra `.empaquetado/`, `*.spec` o `build/` | Son generados al empaquetar | No los subas: el `.gitignore` ya los excluye; si aparecen, comprueba que estás en el clon y no en otra copia |
| El push se rechaza por «secret» | Hay una clave en un fichero | §6: quítala, no uses «allow» |
| Una mejora desaparece al cambiar de rama | Estaba sin commit | `git stash` antes de cambiar de rama, o commit en una rama temporal |
| `ventana_formulario.py` supera las 900 líneas en las pruebas | Se ha añadido código a la ventana | Mueve el código a un `ventana_*.py` nuevo; la prueba de la app lo vigila |

---

## 9. Cómo lo ve Claude en futuras sesiones

Claude en un chat nuevo **no ve tu Mac**. Solo ve lo que está en GitHub o en el proyecto de Claude. Para que pueda ayudarte con la siguiente mejora:

1. **Sube lo que hayas hecho** (rama o PR) siguiendo §7.
2. **Mezcla en `main`** lo que quieras que sea la base de la próxima sesión.
3. **Dile el número del PR o el nombre de la rama** al empezar. Claude puede leer PR, diferencias y ficheros del repo.
4. Si cambias algo que no está en GitHub (por ejemplo, un `asistente.toml` con tus rutas), no hace falta subirlo: basta con que lo describas.

Los documentos generales de flujo de trabajo, como este, viven en `docs/` y se listan en `docs/README.md`.

---

## Referencias

- `CLAUDE.md` (raíz): normas del repo (ramas, PR, atribución, qué no commitear).
- `pdf2pptxgraph/app-macos/MANUAL_VSCODE.md`: entorno de la app y espacio de trabajo.
- `asistente-mejoras/MANUAL.md` y `MANUAL_DE_USO.md`: el asistente.
- `scripts/subir-cambios-locales/README.md`: para subir cambios hechos en una carpeta sin git.
