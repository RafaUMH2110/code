# Manual básico de Git y GitHub

Commits, ramas, Pull Requests y configuración en macOS

**Autor:** Rafael Puerto · Departamento de Ingeniería de Sistemas y Automática · Universidad Miguel Hernández de Elche · r.puerto@umh.es
*Generado con IA · Revisado por el autor* · Última revisión: 2026-12-03

## 1. Git y GitHub

- **Git** es un programa de **control de versiones**: guarda la historia de un proyecto y permite volver a cualquier punto anterior. Funciona en tu ordenador, sin necesidad de Internet.
- **GitHub** es un servicio web que **aloja repositorios Git** y añade herramientas para colaborar: Pull Requests, incidencias (*issues*), permisos, publicación de webs, etc.
- Un **repositorio** (*repo*) es la carpeta del proyecto junto con toda su historia.

Antes de guardar un cambio de forma definitiva, este pasa por varias zonas:

```mermaid
flowchart LR
    A["Tus archivos"] -->|git add| B["Staging"]
    B -->|git commit| C["Repo local"]
    C -->|git push| D["GitHub"]
    D -->|git pull| A
```

*Figura 1. Recorrido de un cambio: archivos de trabajo, área de preparación (staging), repositorio local y repositorio remoto en GitHub.*

## 2. ¿Qué es un commit?

Un **commit** es una **fotografía del proyecto** en un momento concreto, acompañada de un mensaje que explica qué ha cambiado. Es la unidad básica de la historia.

Cada commit contiene:

| Elemento | Para qué sirve |
|:--|:--------|
| Identificador (*hash*) | Código único, por ejemplo `a3f9c2e`, para referirse al commit |
| Autor y fecha | Saber quién hizo el cambio y cuándo |
| Mensaje | Explicar qué se ha hecho y por qué |
| Contenido | El estado de los archivos que se han incluido |
| Commit padre | El commit anterior; así se encadena la historia |

```mermaid
flowchart RL
    C3["c81d4b0<br/>Corrige el pie de página"] --> C2["a3f9c2e<br/>Añade el formulario"]
    C2 --> C1["1b7e0fa<br/>Versión inicial"]
```

*Figura 2. Cada commit apunta a su padre: la historia es una cadena.*

**Cómo se crea:**

```bash
git status                           # ¿qué ha cambiado?
git add index.html                   # preparo el archivo
git commit -m "Añade el formulario"  # guardo la fotografía
git log --oneline                    # consulto la historia
```

**Buenas prácticas:**

- Un commit para cada cambio lógico: pequeño y con sentido propio.
- Mensajes concretos. Mejor *"Corrige el cálculo del IVA"* que *"cambios"*.
- Hacer commits con frecuencia: cada uno es un punto al que poder regresar.

**Importante:** un commit se guarda solo en **tu ordenador**. No llega a GitHub hasta que haces `git push`.

## 3. ¿Qué es una rama (branch)?

Una **rama** es una **línea de trabajo independiente**. Técnicamente, es una etiqueta móvil que señala a un commit y avanza con cada commit nuevo. La rama principal suele llamarse `main`, y `HEAD` indica en qué rama estás trabajando.

```mermaid
%%{init: {"gitGraph": {"rotateCommitLabel": false}} }%%
gitGraph
    commit id: "A"
    commit id: "B"
    branch nueva-funcion
    checkout nueva-funcion
    commit id: "C"
    commit id: "D"
    checkout main
    commit id: "E"
    merge nueva-funcion id: "F"
```

*Figura 3. La rama `nueva-funcion` nace en B, avanza por separado y se fusiona en F.*

### ¿Para qué sirve?

- **Probar sin romper nada:** `main` se mantiene siempre en funcionamiento.
- **Trabajar en paralelo:** cada persona o tarea tiene su propia rama.
- **Revisar antes de integrar:** los cambios se comprueban antes de llegar a `main`.
- **Descartar sin coste:** si el experimento no funciona, se borra la rama.

Una analogía: es como hacer una copia de un documento para ensayar cambios, con la ventaja de que Git sabe después **combinar** la copia con el original.

### Órdenes habituales

```bash
git branch                    # lista las ramas
git switch -c nueva-funcion   # crea una rama y entra en ella
git switch main               # vuelve a main
git merge nueva-funcion       # integra la rama en la actual
git branch -d nueva-funcion   # borra la rama ya integrada
```

### Nombres recomendados

| Prefijo | Uso | Ejemplo |
|:---|:------|:--------|
| `feature/` | Funcionalidad nueva | `feature/buscador` |
| `fix/` | Corrección de un error | `fix/fecha-pie` |
| `docs/` | Documentación | `docs/manual-uso` |
| `test/` | Experimentos | `test/otro-diseno` |

## 4. Fusiones y conflictos

**Fusionar** (*merge*) es incorporar los cambios de una rama en otra. Puede ocurrir de dos formas:

- **Avance rápido** (*fast-forward*): `main` no ha cambiado desde que se creó la rama, así que basta con adelantar la etiqueta.
- **Commit de fusión:** las dos ramas han avanzado, por lo que Git crea un commit con dos padres (la F de la figura 3).

Hay un **conflicto** cuando las dos ramas han modificado **las mismas líneas** de forma distinta. Git no puede decidir y marca el archivo:

```text
<<<<<<< HEAD
<h1>Catálogo de primavera</h1>
=======
<h1>Colección primavera 2027</h1>
>>>>>>> nueva-funcion
```

Lo que está encima de `=======` es de la rama actual; lo que está debajo, de la rama que se incorpora.

```mermaid
flowchart LR
    A["git merge"] --> B{"¿Conflicto?"}
    B -->|No| C["Fusión terminada"]
    B -->|Sí| D["Editar y quitar<br/>las marcas"]
    D --> E["git add<br/>git commit"]
    E --> C
```

*Figura 4. Cómo resolver un conflicto.*

Si prefieres dejarlo todo como antes de la fusión: `git merge --abort`.

## 5. ¿Qué es un Pull Request (PR)?

Un **Pull Request** es una **propuesta para integrar los cambios de una rama en otra** (normalmente en `main`), abierta a revisión antes de aceptarla. No es una función de Git, sino de plataformas como GitHub (en GitLab se llama *Merge Request*).

Un PR permite:

- Ver las diferencias línea a línea.
- Comentar y pedir correcciones.
- Ejecutar comprobaciones automáticas (pruebas, estilo).
- Dejar constancia de qué se cambió, por qué y quién lo aprobó.

```mermaid
sequenceDiagram
    participant A as Autor
    participant G as GitHub
    participant R as Revisor
    A->>G: git push de la rama
    A->>G: Abre el Pull Request
    G->>R: Solicita revisión
    R->>G: Comenta y pide cambios
    A->>G: Sube nuevos commits al mismo PR
    R->>G: Aprueba
    G->>G: Merge en main
    A->>G: Borra la rama
```

*Figura 5. Ciclo de vida de un Pull Request.*

### Cómo se abre

1. Sube tu rama: `git push -u origin nueva-funcion`.
2. En GitHub, pulsa **Compare & pull request**.
3. Comprueba la rama de destino (*base*) y la de origen (*compare*).
4. Escribe un título claro y una descripción: qué cambia, por qué y cómo probarlo.
5. Pulsa **Create pull request**. Si aún no está terminado, créalo como borrador (*draft*).

### Formas de aceptar un PR en GitHub

| Opción | Resultado en `main` | Cuándo usarla |
|:----|:------|:------|
| **Create a merge commit** | Conserva los commits y añade uno de fusión | Interesa ver toda la historia |
| **Squash and merge** | Une todos los commits en uno | Hay muchos commits pequeños o de prueba |
| **Rebase and merge** | Copia los commits en línea, sin commit de fusión | Interesa una historia lineal |

Tras *squash* o *rebase*, `git branch -d` puede avisar de que la rama no está integrada. Si has comprobado que el PR se aceptó, bórrala con `git branch -D`.

## 6. Otros conceptos necesarios

### Repositorio local y remoto

| Orden | Qué hace |
|:----|:---------|
| `git clone URL` | Descarga un repositorio completo por primera vez |
| `git fetch` | Consulta las novedades del remoto sin tocar tus archivos |
| `git pull` | Descarga las novedades y las integra en tu rama |
| `git push` | Envía tus commits al remoto |

`origin` es el nombre que Git da por defecto al repositorio remoto del que has clonado.

### Clone y fork

- **Clone:** copia de un repositorio **en tu ordenador**.
- **Fork:** copia de un repositorio ajeno **en tu cuenta de GitHub**. Se usa para proponer cambios, mediante un PR, en proyectos donde no tienes permiso de escritura.

```mermaid
flowchart LR
    O["Repositorio original"] -->|fork| F["Tu fork en GitHub"]
    F -->|clone| L["Tu ordenador"]
    L -->|push| F
    F -.->|Pull Request| O
```

*Figura 6. Colaboración mediante fork.*

### El archivo `.gitignore`

Indica qué archivos **no** deben guardarse: temporales, entornos, resultados generados o claves.

```text
.env
__pycache__/
*.log
node_modules/
```

Solo afecta a archivos que Git todavía no está siguiendo.

### Claves y contraseñas

**Nunca** incluyas en un commit contraseñas, *tokens* ni claves de API, aunque el repositorio sea privado. Borrarlas en un commit posterior **no basta**, porque siguen en la historia. Si ocurre, **revoca la clave de inmediato** y genera otra.

### Cómo deshacer

| Situación | Orden | Precaución |
|:------|:-------|:------|
| Descartar cambios sin preparar | `git restore archivo` | Se pierden esos cambios |
| Sacar un archivo del *staging* | `git restore --staged archivo` | No borra los cambios |
| Corregir el último commit | `git commit --amend` | Solo si no está subido |
| Deshacer el último commit, conservando los cambios | `git reset --soft HEAD~1` | Solo si no está subido |
| Anular un commit ya subido | `git revert hash` | Segura: crea un commit nuevo |

### Otros elementos útiles

- **README.md:** portada del repositorio; explica qué es y cómo se usa.
- **Issue:** ficha para anotar errores, tareas o ideas. Un PR puede cerrarla escribiendo `Closes #12` en su descripción.
- **Tag y Release:** marcan una versión concreta, por ejemplo `v1.0`.

## 7. Configurar Git y GitHub desde el terminal en macOS

Abre la aplicación **Terminal** (Aplicaciones → Utilidades). La configuración se hace una sola vez en cada equipo; necesitas una cuenta en <https://github.com>.

```mermaid
flowchart LR
    A["Instalar<br/>Git y gh"] --> B["Identidad<br/>git config"]
    B --> C["Clave SSH"]
    C --> D["gh auth login"]
    D --> E["Comprobar"]
```

*Figura 7. Pasos de configuración en macOS.*

### Paso 1. Instalar Git y GitHub CLI

macOS puede obtener Git con las herramientas de línea de órdenes de Apple:

```bash
xcode-select --install
git --version
```

Para instalar **GitHub CLI** (`gh`) conviene usar el gestor de paquetes **Homebrew**. Si no lo tienes:

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

Al terminar, sigue las indicaciones que muestre el instalador para añadir `brew` al `PATH`. Después:

```bash
brew install git gh      # Git actualizado y GitHub CLI
git --version
gh --version
```

### Paso 2. Configurar tu identidad

```bash
git config --global user.name "Tu nombre"
git config --global user.email "tu.correo@ejemplo.com"
git config --global init.defaultBranch main   # rama inicial: main
git config --global pull.rebase false         # pull integra con merge
git config --global --list                    # revisar la configuración
```

Usa un correo asociado a tu cuenta de GitHub para que los commits se te atribuyan. El correo queda visible en la historia; si no quieres publicarlo, GitHub ofrece una dirección `noreply` en *Settings → Emails*.

### Paso 3. Crear una clave SSH

La clave SSH permite conectar con GitHub sin escribir credenciales en cada operación. Antes, comprueba con `ls ~/.ssh` que no existe ya `id_ed25519`, para no sobrescribirla.

```bash
ssh-keygen -t ed25519 -C "tu.correo@ejemplo.com"
```

Acepta la ruta propuesta y escribe una frase de paso (*passphrase*). Abre el archivo de configuración de SSH:

```bash
touch ~/.ssh/config
open -e ~/.ssh/config
```

Añade estas líneas y guarda:

```text
Host github.com
  AddKeysToAgent yes
  UseKeychain yes
  IdentityFile ~/.ssh/id_ed25519
```

Carga la clave y guarda la frase de paso en el Llavero de macOS:

```bash
eval "$(ssh-agent -s)"
ssh-add --apple-use-keychain ~/.ssh/id_ed25519
```

La clave tiene dos partes: la **privada** (`id_ed25519`) no se comparte nunca; la **pública** (`id_ed25519.pub`) es la que se registra en GitHub.

### Paso 4. Iniciar sesión en GitHub

```bash
gh auth login
```

Responde a las preguntas:

1. Cuenta: **GitHub.com**.
2. Protocolo para Git: **SSH**.
3. Subir la clave pública: elige `~/.ssh/id_ed25519.pub`.
4. Método de autenticación: **Login with a web browser**. Copia el código que aparece y pégalo en el navegador.

### Paso 5. Comprobar

```bash
gh auth status
ssh -T git@github.com
```

La primera conexión pide confirmar la identidad del servidor: compara la huella con las publicadas por GitHub en su documentación y responde `yes`. Si todo va bien, verás un saludo con tu nombre de usuario.

### Primer repositorio

**Subir una carpeta que ya tienes:**

```bash
cd ~/mi-proyecto
git init
echo ".DS_Store" >> .gitignore    # archivo interno de macOS
git status                        # revisa que no haya claves
git add .
git commit -m "Versión inicial"
gh repo create mi-proyecto --private --source=. --push
```

**Descargar uno que ya está en GitHub:**

```bash
gh repo clone usuario/repositorio
```

**Trabajar con Pull Requests sin salir del terminal:**

```bash
gh pr create        # abre un PR desde la rama actual
gh pr list          # lista los PR abiertos
gh pr view --web    # lo muestra en el navegador
gh pr merge         # lo acepta (pregunta el método)
```

## 8. Ejemplo de flujo completo

```mermaid
%%{init: {"flowchart": {"rankSpacing": 22}} }%%
flowchart TD
    A["1. Actualizar main"] --> B["2. Crear una rama"]
    B --> C["3. Editar y probar"]
    C --> D["4. add + commit"]
    D --> E["5. push"]
    E --> F["6. Abrir Pull Request"]
    F --> G{"7. ¿Revisión correcta?"}
    G -->|No| C
    G -->|Sí| H["8. Merge y borrar la rama"]
```

*Figura 8. Flujo de trabajo recomendado.*

```bash
git switch main
git pull
git switch -c feature/buscador
# ... editar y probar ...
git add index.html
git commit -m "Añade buscador al catálogo"
git push -u origin feature/buscador
# Abrir el PR en GitHub, revisarlo y aceptarlo
git switch main
git pull
git branch -d feature/buscador
```

## 9. Glosario rápido

| Término | Significado |
|:---|:----------|
| Repositorio | Proyecto con toda su historia |
| Commit | Fotografía del proyecto con un mensaje |
| Rama (*branch*) | Línea de trabajo independiente |
| `main` | Rama principal |
| `HEAD` | Posición en la que estás trabajando |
| *Staging* | Cambios preparados para el próximo commit |
| *Merge* | Fusión de ramas |
| Conflicto | Cambios incompatibles que hay que resolver a mano |
| *Push* / *Pull* | Subir / bajar cambios |
| Pull Request | Propuesta de integración sujeta a revisión |
| *Fork* | Copia de un repositorio en tu cuenta |
