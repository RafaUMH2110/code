# Manual: programar, ejecutar y construir «PDF a PPTX» desde VS Code

App de escritorio para **macOS** (PySide6/Qt 6) que envuelve el motor de conversión PDF → PowerPoint en una ventana con menús y formulario. Esta carpeta (`macos/pdf-a-pptx/` en el repositorio) es **autocontenida**: lleva su propio `.vscode/`, su copia del motor, sus plantillas y su `.gitignore`. Se abre como proyecto independiente, sin depender de otras apps del repositorio.

> **Requisito para construir el `.app`:** un **Mac** con VS Code. Para programar y probar (modo sin pantalla) vale cualquier sistema con Python 3.11+; el Llavero y el doble clic en el `.app` solo funcionan en macOS.

---

## 1. Preparación (una sola vez)

### 1.1 Instalar Python y VS Code

Python 3.11 o superior (<https://www.python.org/downloads/macos/>) y VS Code (<https://code.visualstudio.com>).

### 1.2 Abrir la carpeta

1. *File → Open Folder…* y elige `macos/pdf-a-pptx`.
2. Acepta las extensiones recomendadas (`.vscode/extensions.json`): **Python** y **Python Debugger** (Microsoft).
3. Si lo pide, confía en el autor de la carpeta (*Trust*).

### 1.3 Crear el entorno y las dependencias

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

O con la tarea: `Cmd+Shift+P` → *Tasks: Run Task* → **Instalar dependencias**.

Luego selecciona el intérprete: `Cmd+Shift+P` → *Python: Select Interpreter* → `./.venv/bin/python` (ya es el valor por defecto en `settings.json`).

### 1.4 La clave de la API de Anthropic

La app la busca, en este orden: **Llavero de macOS** → variable de entorno `ANTHROPIC_API_KEY` → fichero `.env` junto a la app. Para programar sin usar el Llavero, lo más cómodo es:

```bash
cp .env.example .env
# edítalo y pon tu clave
```

Desde la propia app: *Archivo → Preferencias… → Clave de API → Guardar en el llavero*.

---

## 2. Programar

| Qué | Cómo |
|---|---|
| Abrir un fichero | `Cmd+P` |
| Buscar en todo el proyecto | `Cmd+Shift+F` |
| Ir a la definición | `F12` o `Cmd+clic` |
| Renombrar un símbolo en todo el proyecto | `F2` |
| Terminal integrado | `` Ctrl+` `` |

**Dónde está cada cosa** (ver también [`docs/GUIA_APP_MACOS.md`](docs/GUIA_APP_MACOS.md)):

- **Añadir un parámetro nuevo al formulario:** el widget va en `ventana.py` (método `_panel_parametros`), su valor por defecto en `ajustes.POR_DEFECTO`, su lectura/escritura en `_cargar_valores`/`_guardar_valores`, y su paso al motor en `Peticion` (`trabajador.py`) y en `Trabajador._configuracion`.
- **Cambiar el comportamiento de la conversión:** eso vive en el motor (`motor/pdf_a_pptx.py`), no en la interfaz. Cámbialo primero en [`pdf-a-pptx/pdf_a_pptx.py`](../../pdf-a-pptx/pdf_a_pptx.py) (la versión de línea de órdenes) y luego cópialo aquí — ver la tarea del §4.
- **Añadir un diálogo:** `dialogos.py`.
- **Plantillas incorporadas:** `motor/plantillas/*.json`. Se cargan también las de la carpeta configurada en Preferencias (por defecto, `/Users/rafa/Programas/tmp/plantillas_pptx`).

---

## 3. Ejecutar y depurar (sin construir el `.app`)

`Cmd+Shift+D` → elige una configuración → `F5`.

| Configuración | Qué hace |
|---|---|
| **PDF a PPTX (app)** | Lanza `main.py`, la app de verdad |
| **PDF a PPTX (sin pantalla, para probar)** | Igual, con `QT_QPA_PLATFORM=offscreen` (sin ventana visible; útil en CI o sin Mac) |
| **Motor: pdf_a_pptx.py (línea de órdenes)** | Lanza el motor directamente con `--help`, para probar la copia de `motor/` |

**Atajos de depuración:** `F5` iniciar/continuar · `Ctrl+F5` ejecutar sin depurar · `F9` punto de interrupción · `F10`/`F11` paso por encima/al interior · `Shift+F5` detener.

**Flujo típico:** pon un punto de interrupción en `Trabajador._convertir` o en el manejador de una señal en `ventana.py`, pulsa `F5`, arrastra un PDF a la ventana y usa la app con normalidad; VS Code se detiene al llegar a esa línea.

---

## 4. Tareas de VS Code (`Cmd+Shift+P` → *Tasks: Run Task*)

| Tarea | Qué hace |
|---|---|
| **Instalar dependencias** | `pip install -r requirements.txt` |
| **Probar sin pantalla** | Arranca la app con `QT_QPA_PLATFORM=offscreen` |
| **Ejecutar las pruebas (motor + app)** | Corre `pruebas/probar.py` con un cliente de API simulado (sin gastar tokens) |
| **Comprobar que el motor está al día** | Compara `motor/pdf_a_pptx.py` con `pdf-a-pptx/pdf_a_pptx.py` y avisa si han divergido |
| **Construir la app (.app con PyInstaller)** | `Cmd+Shift+B`. Ejecuta `construir_app.sh` |

---

## 5. Construir el `.app`

```bash
./construir_app.sh
```

Esto crea un `.venv` propio, instala `pyinstaller`, genera `recursos/icono.icns` a partir de `recursos/icono.png` (si existe), construye `dist/PDF a PPTX.app` con PyInstaller (identificador `es.umh.isa.pdf-a-pptx`, el mismo dominio que usa `ajustes.py` para `QSettings`) y lo firma con firma *ad-hoc* — suficiente para abrirlo en el Mac donde se construyó. Para repartirlo a otros Macs hace falta una cuenta de desarrollador de Apple y notarización (ver `docs/GUIA_APP_MACOS.md`).

Las plantillas incorporadas (`motor/plantillas/*.json`) se empaquetan dentro del `.app`; si no encuentra la carpeta configurada en Preferencias, la app sigue funcionando con ellas.

---

## 6. Probar el `.app` ya construido

Un `.app` no se depura con `F5`. Si no arranca o falla algo:

1. Ábrelo desde el terminal para ver el error: `open -W "dist/PDF a PPTX.app" --args` no muestra la consola; mejor ejecuta el binario directamente: `"dist/PDF a PPTX.app/Contents/MacOS/PDF a PPTX"`.
2. Mira *Consola.app* → busca «PDF a PPTX» en los informes de fallo.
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
| `FileNotFoundError: .../pptx/.../templates/notesMaster.xml` al escribir las notas | PyInstaller no copia los datos de un paquete si solo los abre en tiempo de ejecución | Ya está puesto `--collect-data pptx` en `construir_app.sh`; vuelve a construir la app |
| «Comprobar que el motor está al día» avisa de diferencias | Se editó un lado sin replicar en el otro | Copia los cambios entre `pdf-a-pptx/pdf_a_pptx.py` y `macos/pdf-a-pptx/motor/pdf_a_pptx.py` |
| La app se abre con la ventana en blanco en Linux/CI | Falta `QT_QPA_PLATFORM=offscreen` | Normal fuera de macOS: usa la configuración «sin pantalla» para probar |

---

## 8. Control de versiones

Trabaja en una rama (`feat/…`) y abre un *pull request*; no hagas *force-push* a `main` (ver el `CLAUDE.md` de la raíz del repositorio). `.gitignore` ya excluye `.venv/`, `build/`, `dist/` y `*.spec`.

---

## 9. Referencias

- VS Code, depuración de Python: <https://code.visualstudio.com/docs/python/debugging>
- VS Code, tareas: <https://code.visualstudio.com/docs/editor/tasks>
- PyInstaller: <https://pyinstaller.org>
- Motor y su manual de uso por línea de órdenes: [`pdf-a-pptx/MANUAL.md`](../../pdf-a-pptx/MANUAL.md)
- Arquitectura de esta app: [`docs/GUIA_APP_MACOS.md`](docs/GUIA_APP_MACOS.md)
