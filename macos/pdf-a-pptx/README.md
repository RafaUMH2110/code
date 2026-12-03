# PDF a PPTX (app de escritorio para macOS)

Aplicación de escritorio en **PySide6/Qt 6** que envuelve el motor de [`pdf-a-pptx/`](../../pdf-a-pptx/) (conversión de PDF a PowerPoint con la API de Anthropic) en una ventana con menús, selección de parámetros y gestión de plantillas — sin tocar la línea de órdenes.

| | |
|---|---|
| Motor | copia propia en `motor/pdf_a_pptx.py` (ver [convenciones](#convención-app-autocontenida)) |
| Interfaz | `ventana.py` (ventana y menús) + `dialogos.py` (preferencias, nueva plantilla, acerca de) |
| Trabajo en segundo plano | `trabajador.py` (`QThread`, cancelable) |
| Preferencias y clave de API | `ajustes.py` (`QSettings` + Llavero de macOS) |
| Colores y tema | `estilo.py` (derivados de la paleta del sistema: claro y oscuro) |
| Empaquetado | PyInstaller, vía `construir_app.sh` |

## Arranque rápido (VS Code)

1. Abre esta carpeta (`macos/pdf-a-pptx/`) como raíz del proyecto en VS Code.
2. `Cmd+Shift+P` → *Tasks: Run Task* → **Instalar dependencias** (o `pip install -r requirements.txt`).
3. `F5` → **PDF a PPTX (app)**.

Manual completo, paso a paso: [`MANUAL_VSCODE.md`](MANUAL_VSCODE.md). Arquitectura y decisiones de diseño: [`docs/GUIA_APP_MACOS.md`](docs/GUIA_APP_MACOS.md).

## Qué hace

- Convierte un PDF en una presentación `.pptx` arrastrándolo a la ventana o eligiéndolo con *Archivo → Abrir PDF…*.
- Expone todos los parámetros del motor: modelo, esfuerzo, modo de lectura, páginas, idioma, público, tono, notas/índice/cierre/figuras, plantilla y color.
- Si tienes varias claves de API (la del departamento y la personal, por ejemplo), un desplegable «Clave» decide cuál paga cada conversión, con un botón para comprobar que sirve sin gastar tokens; en Preferencias se pueden guardar varias en el llavero, cada una con su nombre.
- El campo de tokens dice cuánto admite el modelo elegido y cuánto cuesta, y al terminar el registro añade el coste aproximado de esa conversión.
- Los perfiles de redacción guardan juntos público, tono y encargo, para no reescribirlos en cada clase.
- Con la casilla «llevar las figuras» busca en cada página de origen esquemas, gráficas, tablas y fotos —incluidos los **dibujos vectoriales**, si está instalado PyMuPDF— y descarta logotipos y cabeceras; o deja un hueco con su forma, si prefieres pegarlas tú.
- Permite generar solo el guion (JSON) para revisarlo antes de gastar tokens montando el `.pptx`, y luego construir desde ese guion sin volver a llamar a la API.
- Crea plantillas nuevas deduciéndolas de una presentación `.pptx` existente (*Plantillas → Crear desde una presentación…*).
- Guarda la clave de la API de Anthropic en el **Llavero de macOS** (nunca en las preferencias ni en disco en claro).
- Se adapta al **modo claro y oscuro** del sistema, incluso si se cambia con la app abierta, con colores de contraste comprobado (mínimo 4,5:1).
- Se puede cancelar una conversión en marcha en el siguiente punto de control del motor.

## Convención: app autocontenida

Esta carpeta lleva **su propia copia** del motor (`motor/pdf_a_pptx.py`), igual que el resto de apps del repositorio: no se comparten ficheros entre apps. Si cambias algo en [`pdf-a-pptx/pdf_a_pptx.py`](../../pdf-a-pptx/pdf_a_pptx.py) (la versión de línea de órdenes), replica el cambio aquí — la tarea de VS Code **«Comprobar que el motor está al día»** compara ambos ficheros.

## Estructura

```
pdf-a-pptx/
├── main.py                  ← punto de entrada (F5 en VS Code)
├── ventana.py                ← ventana principal, menús, formulario de parámetros
├── dialogos.py                ← preferencias · nueva plantilla · acerca de
├── trabajador.py               ← QThread que ejecuta el motor sin congelar la interfaz
├── ajustes.py                   ← QSettings + Llavero de macOS
├── estilo.py                     ← colores con contraste comprobado, claro y oscuro
├── motor/
│   ├── pdf_a_pptx.py             ← copia del motor (ver convención arriba)
│   ├── __init__.py                 ← reexporta lo que usa la app
│   └── plantillas/                  ← plantillas incorporadas (clasica, umh-azul, esmeralda-moderna, terracota-editorial, grafito-tecnico, azul-pizarra, musgo-calido, lavanda-suave)
├── docs/GUIA_APP_MACOS.md
├── requirements.txt
├── construir_app.sh             ← PyInstaller + firma ad-hoc
└── .vscode/                   ← launch.json, tasks.json, settings.json, extensions.json
```

*Autor: Rafael Puerto · Dpto. de Ingeniería de Sistemas y Automática · Universidad Miguel Hernández de Elche · r.puerto@umh.es — Generado con IA · Revisado por el autor.*
