# Manual: programar, ejecutar y construir «PDF2PPTXMulti» desde VS Code

App de escritorio para **macOS** (PySide6/Qt 6) que envuelve el motor de conversión PDF → PowerPoint en una ventana con menús y formulario. Esta carpeta (`pdf2pptxmulti/app-macos/` en el repositorio) es **autocontenida**: lleva su propio `.vscode/`, su copia del motor, sus plantillas y su `.gitignore`. Se abre como proyecto independiente, sin depender de otras apps del repositorio.

> **Requisito para construir el `.app`:** un **Mac** con VS Code. Para programar y probar (modo sin pantalla) vale cualquier sistema con Python 3.11+; el Llavero y el doble clic en el `.app` solo funcionan en macOS.

---

## 1. Preparación (una sola vez)

### 1.1 Instalar Python y VS Code

Python 3.11 o superior (<https://www.python.org/downloads/macos/>) y VS Code (<https://code.visualstudio.com>).

### 1.2 Abrir la carpeta

1. *File → Open Folder…* y elige `pdf2pptxmulti/app-macos`.
2. Acepta las extensiones recomendadas (`.vscode/extensions.json`): **Python** y **Python Debugger** (Microsoft).
3. Si lo pide, confía en el autor de la carpeta (*Trust*).

### 1.3 Crear el entorno y las dependencias

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

O con la tarea: `Cmd+Shift+P` → *Tasks: Run Task* → **Instalar dependencias**.

### 1.4 Fijar las versiones (cuando todo funciona)

`requirements.txt` solo dice «con tope de versión mayor» (`anthropic>=2.13,<3`, `openai>=3.66,<4`, `google-genai>=3.9,<4`). Para que la app salga siempre con las mismas versiones —importa con un Python tan nuevo como el 3.15 y con PyInstaller, que empaqueta lo que ve en el entorno— fíjalas una vez que lo tengas funcionando:

```bash
.venv/bin/python3 dependencias.py fijar       # escribe requirements.lock (súbelo al repositorio)
.venv/bin/python3 dependencias.py comprobar   # ¿el entorno coincide con el .lock?
```

`construir_app.sh` instala desde `requirements.lock` si existe (y, si no, lo avisa). `./ejecutar.sh --comprobar` y *Ayuda → Copiar diagnóstico* dicen si las versiones instaladas coinciden con el .lock. Para actualizar una dependencia: `pip install -U paquete`, probar, y volver a ejecutar `fijar`.

Luego selecciona el intérprete: `Cmd+Shift+P` → *Python: Select Interpreter* → `./.venv/bin/python` (ya es el valor por defecto en `settings.json`).

### 1.5 Las claves de API

La app busca las de cada proveedor, en este orden: **Llavero de macOS** → variable de entorno (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY` o `GEMINI_API_KEY`) → fichero `.env` junto a la app. Para programar sin usar el Llavero, lo más cómodo es:

```bash
cp .env.example .env
# edítalo y pon las claves que tengas
```

Desde la propia app: *Archivo → Preferencias… → Clave de API → Guardar en el llavero*.

---

### 1.6 Abrir el espacio de trabajo (recomendado)

En `pdf2pptxmulti/` hay un espacio de trabajo `pdf2pptxmulti.code-workspace` que abre a la vez
la app de macOS, la línea de órdenes, las pruebas y la app de Linux, cada una con su propio
`.vscode/`. **File → Open Workspace from File…** y elige ese fichero. El intérprete es el
`.venv` de `app-macos/`, así que crea ese entorno (paso anterior) antes de ejecutar nada.

## 2. Programar

| Qué | Cómo |
|---|---|
| Abrir un fichero | `Cmd+P` |
| Buscar en todo el proyecto | `Cmd+Shift+F` |
| Ir a la definición | `F12` o `Cmd+clic` |
| Renombrar un símbolo en todo el proyecto | `F2` |
| Terminal integrado | `` Ctrl+` `` |

**Dónde está cada cosa** (ver también [`docs/GUIA_APP_MACOS.md`](docs/GUIA_APP_MACOS.md)):

- **Añadir un parámetro nuevo al formulario:** el widget va en `ventana_formulario.py` (el método `_grupo_…` del panel que toque), su valor por defecto en `ajustes.POR_DEFECTO`, su lectura/escritura en `_cargar_valores`/`_guardar_valores` (`ventana_valores.py`), y su paso al motor en `Peticion` (`trabajador.py`) y en `Trabajador._configuracion`.
- **Cambiar el comportamiento de la conversión:** eso vive en el motor (el paquete `motor/`, un módulo por tema: `redaccion.py`, `figuras_*.py`, `constructor.py`…), no en la interfaz. Es la única copia: lo que cambies aquí vale también para la línea de órdenes.
- **Añadir un diálogo:** `dialogos.py`.
- **Plantillas incorporadas:** `motor/plantillas/*.json`. Se cargan también las de la carpeta configurada en Preferencias (por defecto, `/Users/rafa/Programas/tmp/plantillas_pptx`).

---

## 3. Ejecutar y depurar (sin construir el `.app`)

`Cmd+Shift+D` → elige una configuración → `F5`.

| Configuración | Qué hace |
|---|---|
| **PDF2PPTXMulti (app)** | Lanza `main.py`, la app de verdad |
| **PDF2PPTXMulti (sin pantalla, para probar)** | Igual, con `QT_QPA_PLATFORM=offscreen` (sin ventana visible; útil en CI o sin Mac) |
| **Motor: pdf_a_pptx.py (línea de órdenes)** | Lanza el lanzador `cli/pdf_a_pptx.py` con `--help`; usa el motor de `motor/` |

**Fuera de VS Code:** `./ejecutar.sh` abre la app con ese mismo `.venv` (no crea ni
instala nada; si falta una dependencia, dice cuál). `./ejecutar.sh --comprobar`
solo revisa el entorno. El registro de cada conversión dice con qué corre
(«Python 3.13.1 · entorno virtual .venv · python-pptx 1.0.2»), útil para comparar
VS Code con la app empaquetada.

**Atajos de depuración:** `F5` iniciar/continuar · `Ctrl+F5` ejecutar sin depurar · `F9` punto de interrupción · `F10`/`F11` paso por encima/al interior · `Shift+F5` detener.

**Flujo típico:** pon un punto de interrupción en `Trabajador._convertir` o en el manejador de una señal en `ventana_conversion.py`, pulsa `F5`, arrastra un PDF a la ventana y usa la app con normalidad; VS Code se detiene al llegar a esa línea.

---

## 4. Tareas de VS Code (`Cmd+Shift+P` → *Tasks: Run Task*)

| Tarea | Qué hace |
|---|---|
| **Instalar dependencias** | `pip install -r requirements.txt` |
| **Probar sin pantalla** | Arranca la app con `QT_QPA_PLATFORM=offscreen` |
| **Revisar el código (ruff + mypy)** | `ruff` busca errores y nombres sin usar; `mypy` revisa los tipos del motor y de la app (necesitan `pip install ruff mypy`; la configuración está en `ruff.toml` y `mypy.ini`). Las mezclas `ventana_*.py` quedan fuera de `mypy` a propósito (ver `mypy.ini`). También corren en GitHub en cada PR |
| **Ejecutar las pruebas (motor + app)** | Corre `../pruebas/probar.py` y `../pruebas/probar_app.py` con un cliente de API simulado (sin gastar tokens). Necesitan `reportlab` solo la primera vez, para crear los PDF de ejemplo (`pip install reportlab`). En GitHub las lanza solas el flujo `.github/workflows/pdf2pptxmulti.yml` |
| **Comprobar que el motor carga** | Importa el paquete `motor/` y enseña su versión; falla si falta un módulo o hay una importación rota |
| **Construir la app (.app con PyInstaller)** | `Cmd+Shift+B`. Ejecuta `construir_app.sh` |

---

## 5. Construir el `.app`

```bash
./construir_app.sh
```

Esto crea un `.venv` propio, instala las dependencias (las de `requirements.lock` si existe, §1.4) y `pyinstaller`, genera `recursos/icono.icns` a partir de `recursos/icono.png` (si existe), construye `dist/PDF2PPTXMulti.app` con PyInstaller (identificador `es.umh.isa.pdf2pptxmulti`, el mismo dominio que usa `ajustes.py` para `QSettings`) y lo firma con firma *ad-hoc* — suficiente para abrirlo en el Mac donde se construyó. Para repartirlo a otros Macs hace falta una cuenta de desarrollador de Apple y notarización (ver `docs/GUIA_APP_MACOS.md`).

Al terminar, copia la app a **`~/Applications`** (crea la carpeta si no existe) y **sobrescribe sin preguntar** la copia que hubiera. Es la que abre el Launchpad. Si la app estaba abierta, el script lo avisa: ciérrala y vuelve a abrirla.

Las plantillas incorporadas (`motor/plantillas/*.json`) se empaquetan dentro del `.app`; si no encuentra la carpeta configurada en Preferencias, la app sigue funcionando con ellas.

---

## 6. Probar el `.app` ya construido

Un `.app` no se depura con `F5`. Si no arranca o falla algo:

1. Ábrelo desde el terminal para ver el error: `open -W "dist/PDF2PPTXMulti.app" --args` no muestra la consola; mejor ejecuta el binario directamente: `"dist/PDF2PPTXMulti.app/Contents/MacOS/PDF2PPTXMulti"`.
2. Mira *Consola.app* → busca «PDF2PPTXMulti» en los informes de fallo.
3. Clic derecho sobre el `.app` → *Mostrar contenido del paquete* para revisar qué se empaquetó.

---

## 7. Problemas frecuentes

| Síntoma | Causa | Solución |
|---|---|---|
| `ModuleNotFoundError: No module named 'PySide6'` | Intérprete equivocado o dependencias no instaladas | `Python: Select Interpreter` → `.venv`; reinstala con la tarea **Instalar dependencias** |
| «Falta la clave de API» al convertir | No hay clave en el Llavero, el entorno ni `.env` | *Archivo → Preferencias → Clave de API* |
| El llavero no guarda la clave | `/usr/bin/security` no disponible (no es macOS) | En Linux/CI usa la variable de entorno o un `.env`; el Llavero solo existe en macOS |
| La conversión no se cancela al momento | El motor solo comprueba la cancelación en puntos de control (antes de cada llamada, no a mitad de una) | Es el comportamiento esperado: espera a que termine la llamada en curso |
| `Permission denied: ./construir_app.sh` | Falta permiso de ejecución | `chmod +x construir_app.sh` |
| El `.app` no encuentra las plantillas | Falta `--add-data` en PyInstaller o se movió `motor/plantillas/` | No muevas `motor/plantillas/`; si cambias su ruta, actualiza `construir_app.sh` |
| `FileNotFoundError: .../pptx/.../templates/notesMaster.xml` al escribir las notas | En un `.app`, los datos de un paquete y su código no acaban en la misma carpeta: python-pptx mira donde está su código y no los ve | Ya resuelto: la app lleva su propia copia en `motor/plantillas_pptx/`. Reconstruye con `./construir_app.sh` |
| El menú Ayuda no encuentra los manuales | Se construyó una app anterior al 4-12-2026, que no los llevaba dentro | Reconstruye con `./construir_app.sh` |
| Reconstruyo y la app sigue igual | El Launchpad abre la copia de `~/Applications`, no la de `dist/` | El script sustituye la de `~/Applications`: cierra la app (`Cmd+Q`) y ábrela de nuevo. Revisa que no estés abriendo otra copia en `/Applications` |

## 8. Llevar la app a otro Mac

Solo funciona en Mac con **Apple Silicon** y macOS 14 o posterior: `construir_app.sh` se niega a
construir con un Python que no sea arm64 o anterior a 3.11, y escribe en el paquete la versión
mínima de macOS. Los requisitos completos están en §1 de [`MANUAL.md`](MANUAL.md).

`construir_app.sh` deja siempre un **`dist/PDF2PPTXMulti.zip`** hecho con `ditto`, no con `zip`: un `.app` lleva enlaces simbólicos y atributos extendidos que `zip` se come, y la app descomprimida no arranca. Ese `.zip` es lo que se copia.

## 9. Saber que tienes la versión correcta

`main.py` lleva en su cabecera `Última modificación: AAAA-MM-DD HH:MM (hora de España)` y la
imprime en la terminal al arrancar. Esa hora sale del reloj del sistema con
`./sellar_modificacion.sh`, que se ejecuta justo antes de entregar cambios; no se escribe a
mano. La prueba 35 comprueba que cabecera y constante coinciden y que la fecha no es futura.

## 10. El instalador (.dmg)

Al terminar, `construir_app.sh` lanza `crear_dmg.sh` y deja **`dist/PDF2PPTXMulti.dmg`**: al abrirlo se ve una ventana limpia, con la instrucción «Arrastra PDF2PPTXMulti a la carpeta Aplicaciones», una flecha y los dos iconos grandes (la app y el acceso a *Aplicaciones*), y se instala arrastrando una sobre la otra. El fondo lo dibuja `fondo_dmg.py` y las medidas de la ventana están en `dmg_ajustes.py` (cámbialos juntos: la flecha tiene que caer entre los iconos). Sin firma de desarrollador, la ventana añade al pie cómo abrirla la primera vez. Va comprimido y, antes de darlo por bueno, el script lo monta y comprueba que lleva la app y el acceso.

La ventana decorada se hace con `dmgbuild`, que el script instala solo en el `.venv` la primera vez (necesita red). Si no se puede (sin red, sin Pillow…), avisa y crea el `.dmg` sencillo de siempre —solo la app y el acceso, sin decorar—, con `diskutil image create from` (macOS 14 o posterior); también se puede pedir a propósito con `DMG_SENCILLO=1 ./crear_dmg.sh`. Si el Mac no tiene esa orden, el script lo dice y termina (la app queda igualmente instalada y en `dist/`).

Para rehacer solo el `.dmg` sin reconstruir la app: `./crear_dmg.sh` (usa la `dist/PDF2PPTXMulti.app` que ya haya). Hereda la firma de la app y, con las mismas variables de abajo, **firma y notariza también el `.dmg`** (primero la app, luego el instalador). Sin cuenta de desarrollador sale sin firmar, y en otro Mac pasa lo mismo que con el `.zip`: tras arrastrar la app a Aplicaciones hay que intentar abrirla y, en Ajustes del Sistema → Privacidad y seguridad, pulsar Abrir igualmente (en macOS 14, clic derecho → Abrir) la primera vez.

Lo que pasa en el otro Mac depende de cómo esté firmada:

| Cómo se construyó | En el otro Mac |
|---|---|
| Por defecto (firma *ad-hoc*) | macOS la bloquea la primera vez. Hay que intentar abrirla y, en **Ajustes del Sistema → Privacidad y seguridad**, pulsar **Abrir igualmente** (en macOS 14, **clic derecho → Abrir**), o quitarle la cuarentena: `xattr -dr com.apple.quarantine "/ruta/PDF2PPTXMulti.app"` |
| `IDENTIDAD_FIRMA=…` (Developer ID) | Firmada pero sin notarizar: macOS sigue avisando |
| `IDENTIDAD_FIRMA=…` + `PERFIL_NOTARIZACION=…` | Se abre con doble clic, como cualquier app |

Para lo último hace falta una cuenta de desarrollador de Apple (99 $/año). El perfil de notarización se crea una sola vez:

```bash
xcrun notarytool store-credentials mi-perfil \
      --apple-id tu@correo --team-id EQUIPO \
      --password <contraseña de aplicación>
```

Y luego:

```bash
IDENTIDAD_FIRMA="Developer ID Application: Tu Nombre (EQUIPO)" \
PERFIL_NOTARIZACION=mi-perfil ./construir_app.sh
```

El script firma con *runtime endurecido* (obligatorio para notarizar), envía el `.zip`, espera, **grapa** el resultado en la app y vuelve a empaquetar, para que el otro Mac no necesite conexión al abrirla. Después hace lo mismo con el `.dmg`.

Sin cuenta de desarrollador, la vía honrada es la primera: avisa a quien la reciba de que tendrá que permitirla en Ajustes del Sistema → Privacidad y seguridad la primera vez (§1.3 de `MANUAL.md`).
| «Comprobar que el motor carga» da un `ImportError` | Un módulo nuevo del paquete no está importado donde se usa, o un nombre cambió de módulo | Mira el módulo que nombra el error; `ruff check motor` encuentra los nombres que faltan |
| La app se abre con la ventana en blanco en Linux/CI | Falta `QT_QPA_PLATFORM=offscreen` | Normal fuera de macOS: usa la configuración «sin pantalla» para probar |

---

## 11. Control de versiones

Trabaja en una rama (`feat/…`) y abre un *pull request*; no hagas *force-push* a `main` (ver el `CLAUDE.md` de la raíz del repositorio). `.gitignore` ya excluye `.venv/`, `build/`, `dist/` y `*.spec`.

---

## 12. Referencias

- VS Code, depuración de Python: <https://code.visualstudio.com/docs/python/debugging>
- VS Code, tareas: <https://code.visualstudio.com/docs/editor/tasks>
- PyInstaller: <https://pyinstaller.org>
- Motor y su manual de uso por línea de órdenes: [`pdf2pptxmulti/cli/MANUAL.md`](../cli/MANUAL.md)
- Arquitectura de esta app: [`docs/GUIA_APP_MACOS.md`](docs/GUIA_APP_MACOS.md)
