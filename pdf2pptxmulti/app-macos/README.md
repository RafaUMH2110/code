# PDF2PPTXMulti (app de escritorio para macOS)

Aplicación de escritorio en **PySide6/Qt 6** que envuelve el motor de [`pdf2pptxmulti/cli/`](../cli/) (conversión de PDF a PowerPoint con las API de Anthropic, OpenAI o Google; ver [`PROVEEDORES.md`](../PROVEEDORES.md)) en una ventana con menús, selección de parámetros y gestión de plantillas — sin tocar la línea de órdenes.

**Para usarla: [MANUAL.md](MANUAL.md)** — manual completo de la aplicación. Para programarla o construir el `.app`: [MANUAL_VSCODE.md](MANUAL_VSCODE.md). Para entenderla por dentro: [docs/GUIA_APP_MACOS.md](docs/GUIA_APP_MACOS.md).

| | |
|---|---|
| Motor | paquete `motor/` (la única copia; lo usa también `cli/`) (ver [convenciones](#convención-app-autocontenida)) |
| Interfaz | `ventana.py` (ventana) y sus mezclas `ventana_*.py` (formulario, menús, valores, perfiles, acciones, previsión, conversión, cola de carpetas, estado) + `dialogos.py` (preferencias, nueva plantilla, bloques, historial, acerca de) + `repaso.py` (repaso del guion) + `galeria.py` (figuras del PDF) + `asistente.py` (configuración de primer uso) + `cola.py` (convertir una carpeta) + `editor_plantilla.py` (editor de plantillas) |
| Trabajo en segundo plano | `trabajador.py` (`QThread`, cancelable; también el rehacer de una diapositiva) |
| Preferencias y clave de API | `ajustes.py` (`QSettings` + Llavero de macOS) |
| Colores y tema | `estilo.py` (derivados de la paleta del sistema: claro y oscuro) |
| Textos de la interfaz | `vocabulario.py` (lo que se lee en cada desplegable y el valor que viaja al motor) |
| Empaquetado | PyInstaller, vía `construir_app.sh` |

## Arranque rápido (VS Code)

1. Abre esta carpeta (`pdf2pptxmulti/app-macos/`) como raíz del proyecto en VS Code.
2. `Cmd+Shift+P` → *Tasks: Run Task* → **Instalar dependencias** (o `pip install -r requirements.txt`).
3. `F5` → **PDF2PPTXMulti (app)**.

Manual completo, paso a paso: [`MANUAL_VSCODE.md`](MANUAL_VSCODE.md). Arquitectura y decisiones de diseño: [`docs/GUIA_APP_MACOS.md`](docs/GUIA_APP_MACOS.md).

## Qué hace

- Convierte un PDF en una presentación `.pptx` arrastrándolo a la ventana o eligiéndolo con *Archivo → Abrir PDF…*.
- Expone todos los parámetros del motor: modelo, esfuerzo, modo de lectura, páginas, idioma, público, tono, notas/índice/cierre/figuras, plantilla y color.
- Si tienes varias claves de API (la del departamento y la personal, por ejemplo), un desplegable «Clave» decide cuál paga cada conversión, con un botón para comprobar que sirve sin gastar tokens; en Preferencias se pueden guardar varias en el llavero, cada una con su nombre.
- El campo de tokens dice cuánto admite el modelo elegido y cuánto cuesta, y al terminar el registro añade el coste aproximado de esa conversión.
- Antes de convertir, bajo los botones, una línea dice lo que va a costar: páginas, lotes, modo y una horquilla en dólares, con el apunte de lo que costaría con el modelo más barato. Se recalcula sola al cambiar de modelo, de modo, de rango de páginas o de cupos, y no llama a la API.
- Al terminar, una tarjeta resume lo que ha salido (diapositivas, figuras, SVG, coste y tiempo) y agrupa los avisos del motor, que se pueden desplegar y copiar; con la ventana detrás, avisa con el Dock y una notificación del sistema.
- Esfuerzo, máximo de tokens, páginas por lote y máximo de diapositivas van en una sección «Avanzado» plegable que recuerda su estado.
- «Ver las figuras…» abre la galería: todas las figuras detectadas con su miniatura, página y puntuación, para descartar las que no sirvan y elegir la buena cuando una página tiene varias. La búsqueda va en su propio hilo, con barra de progreso y botón de parar.
- Los perfiles de redacción guardan juntos público, tono, instrucciones adicionales y, si quieres, plantilla, figuras, repaso y extras, para pasar de «ARP» a «ARP con figuras» en un clic.
- Público, tono e instrucciones adicionales son cuadros de varias líneas con barra de desplazamiento; el formulario reparte *Contenido* y *Estructura y extras* en dos grupos.
- **Tope de coste** (Preferencias → *Valores por defecto*): una conversión se para entre dos llamadas si el gasto llega a X $; lo ya generado queda en la caché. **Tamaño de letra** del registro y del formulario en Preferencias → *Apariencia*.
- «Bloques…» fija los bloques temáticos antes de generar, tomándolos del índice del PDF o escribiéndolos: el modelo abre una sección por bloque y reparte el contenido entre ellos, en vez de decidirlo lote a lote.
- Con la casilla «llevar las figuras» busca en cada página de origen esquemas, gráficas, tablas y fotos —incluidos los **dibujos vectoriales**, si está instalado PyMuPDF— y descarta logotipos y cabeceras; o deja un hueco con su forma, si prefieres pegarlas tú. «Esquemas vectoriales también como SVG» añade el dibujo como SVG (nítido al ampliar y editable en PowerPoint) con la imagen de alternativa.
- Con «Repasar el guion antes de montar», en cuanto el modelo termina se abre el guion diapositiva a diapositiva: editar título, subtítulo, puntos (con su nivel), remate y notas, cambiar el tipo, reordenar, duplicar, borrar o decidir que una no lleve figura. Lo que salga de ahí se monta **sin volver a llamar a la API**.
- Las cifras y siglas que no aparecen en la página de origen salen marcadas con ⚠ en ese panel, junto a la diapositiva donde mirarlas, y las páginas que el modelo se haya saltado se vuelven a pedir solas.
- «Rehacer esta…» pide otra versión de una diapositiva suelta, diciendo qué cambiar (más concreta, con menos texto, otro titular… o con tus palabras). Es una llamada corta: solo viaja su página, no el documento entero.
- La fila «Repaso» añade preguntas de repaso al final del `.pptx`, en un `.md` aparte o las dos cosas. Salen del guion ya escrito, no del PDF, y la respuesta va a las notas del ponente, nunca a la diapositiva.
- La fila «Además» escribe, junto al `.pptx`, un guion de clase con las notas del ponente y la página de origen de cada diapositiva, y un resumen de lo expuesto listo para publicar. No cuestan ninguna llamada más.
- En el panel de repaso, «Usar una imagen mía…» sustituye la figura del PDF por un fichero tuyo (se guarda la ruta, así que si lo rehaces sale la versión nueva) y «Recortar…» deja marcar con el ratón el trozo que interesa; la miniatura enseña siempre lo que va a acabar en el `.pptx`.
- **Archivo → Historial de conversiones…** (`Ctrl+Shift+H`) enseña qué se convirtió, con qué modelo, cuánto costó y dónde quedó, con el total del mes; doble clic en una fila abre su carpeta.
- **Archivo → Convertir una carpeta…** (`Ctrl+Shift+F`) convierte todos los PDF de una carpeta seguidos. Una ventana previa lista los PDF y se cierra al pulsar «Convertir»; el avance se ve abajo a la izquierda, en la barra de estado (actividad y barra de progreso), y el detalle fichero a fichero en el registro de la ventana principal. Un fichero que falla no para la cola, y **Archivo → Repetir los de la carpeta que no salieron** reintenta solo esos. La casilla «Enviar por lotes» lo manda por la Batch API: la mitad de precio, sin respuesta inmediata.
- **Plantillas → Editar la plantilla elegida…** (`Ctrl+Shift+E`) abre el editor: colores con selector, tipografías, tamaños, estilo y viñetas, con la miniatura en vivo y el contraste de cada pareja de colores medido contra el mínimo de la WCAG.
- Lo generado se guarda en una caché local: una conversión que se corta a la mitad se reanuda sin volver a pagar los lotes ya hechos, y repetirla igual (otra plantilla, otro nombre) no cuesta nada. **Archivo → Vaciar la caché…** la limpia.
- Permite generar solo el guion (JSON) para revisarlo antes de gastar tokens montando el `.pptx`, y luego construir desde ese guion sin volver a llamar a la API.
- Crea plantillas nuevas deduciéndolas de una presentación `.pptx` existente (*Plantillas → Crear desde una presentación…*).
- Guarda las claves de API de los tres proveedores en el **Llavero de macOS** (nunca en las preferencias ni en disco en claro).
- Se adapta al **modo claro y oscuro** del sistema, incluso si se cambia con la app abierta, con colores de contraste comprobado (mínimo 4,5:1).
- Se puede cancelar una conversión en marcha en el siguiente punto de control del motor.
- La previsión añade el **tiempo estimado** con tu historial, durante la conversión dice cuánto **queda**, y dos **avisos de coste** (por conversión y por mes) piden confirmación antes de gastar si se superan.
- **Ayuda → Copiar diagnóstico** deja en el portapapeles versiones, sistema, estado de las notas del orador y registro (sin claves), para pedir ayuda sin teclear nada.
- Las funciones grandes del motor están troceadas en piezas pequeñas (media de complejidad A, ninguna de nivel E): mapa y método para tocarlas sin romperlas en [`docs/GUIA_APP_MACOS.md`](docs/GUIA_APP_MACOS.md), sección 34.
- Las pruebas están en [`pruebas/`](../pruebas/) y GitHub Actions las ejecuta en cada PR (`.github/workflows/pdf2pptxmulti.yml`), junto con `ruff` y `mypy` (configuración en `ruff.toml` y `mypy.ini`).

## Convención: app autocontenida

Esta carpeta lleva **su propio motor**, el paquete `motor/`, igual que el resto de apps del repositorio: no se comparten ficheros entre apps. Es la **única copia**: la línea de órdenes ([`cli/pdf_a_pptx.py`](../cli/pdf_a_pptx.py)) es solo un lanzador que lo importa desde aquí, así que no hay nada que replicar. Para probarlo sin abrir la app: `python -m motor --help` desde esta carpeta.

## Estructura

```
app-macos/
├── main.py                  ← punto de entrada (F5 en VS Code)
├── ventana.py                ← ventana principal: arranque, geometría, arrastrar y soltar (226 líneas)
├── ventana_formulario.py    ← construye los paneles del formulario y la columna de trabajo
├── ventana_ajuste.py        ← compacta letra y espacios del formulario si no cabe en la pantalla
├── ventana_menus.py          ← la barra de menús
├── ventana_valores.py       ← guardar y cargar el formulario, color, plantillas
├── campo_texto.py           ← cuadro de texto de varias líneas (público, tono, instrucciones)
├── ventana_perfiles.py       ← perfiles de redacción, claves de API, idioma
├── ventana_acciones.py       ← abrir, copiar, carpetas y diálogos
├── ventana_prevision.py     ← previsión de coste y tiempo, avisos de coste
├── ventana_conversion.py   ← lanzar la conversión y seguirla por señales
├── ventana_cola.py           ← lo mismo para una carpeta: barra de estado, registro y repetir
├── ventana_estado.py          ← tema, línea de estado y reloj
├── ventana_comun.py          ← versión, nombres fijos y anchos de campo
├── dialogos.py                ← preferencias · nueva plantilla · acerca de
├── repaso.py                   ← panel para corregir el guion antes de montarlo
├── galeria.py                   ← galería de figuras del PDF: descartar, elegir y recortar
├── asistente.py                 ← asistente de primer uso: dependencias, clave y carpeta
├── cola.py                      ← convertir una carpeta: ventana previa y trabajador de la cola
├── editor_plantilla.py          ← editor de plantillas con vista previa y contraste
├── vista_resultado.py           ← «Ver diapositivas…»: miniaturas del resultado con la plantilla
├── trabajador.py               ← QThread que ejecuta el motor sin congelar la interfaz
├── ajustes.py                   ← QSettings + Llavero de macOS
├── estilo.py                     ← colores con contraste comprobado, claro y oscuro
├── vocabulario.py                 ← los textos de los desplegables, y qué valor envía cada uno
├── dependencias.py                ← versiones fijadas: requirements.lock (fijar / comprobar)
├── diagnostico.py                 ← «Ayuda → Copiar diagnóstico»: versiones, sistema y registro, sin claves
├── motor/
│   ├── pdf_a_pptx.py             ← fachada: reúne los nombres de todos los módulos
│   ├── __main__.py                 ← `python -m motor`: la línea de órdenes
│   ├── configuracion.py, datos.py, claves.py, plantillas.py, perfiles.py, historial.py…
│   ├── pdf_origen.py, figuras_*.py, extractos.py ← leer el PDF y buscar figuras, tablas y código
│   ├── redaccion.py, guion.py, lotes.py, cache.py, cliente.py ← el modelo: prompts, lotes, caché
│   ├── constructor.py ← monta y guarda el .pptx; ConstructorPptx hereda de los módulos de abajo
│   ├── constructor_dibujo.py, constructor_figuras.py ← primitivas de dibujo y colocación de figuras
│   ├── diapositiva_portada.py, _seccion, _contenido, _codigo_tabla, _columnas, _cita ← un módulo por tipo de diapositiva
│   ├── texto_pptx.py, ecuaciones.py, copia_pptx.py ← texto con formato, ecuaciones, copia del .pptx
│   ├── terminal.py, argumentos.py, ejecucion.py ← la línea de órdenes
│   ├── __init__.py                 ← reexporta lo que usa la app
│   ├── plantillas_pptx/             ← respaldo de las plantillas XML de python-pptx (ver su LEEME)
│   └── plantillas/                  ← plantillas incorporadas (clasica, umh-azul, esmeralda-moderna, terracota-editorial, grafito-tecnico, azul-pizarra, musgo-calido, lavanda-suave)
├── docs/GUIA_APP_MACOS.md
├── requirements.txt
├── construir_app.sh             ← PyInstaller + firma ad-hoc
└── .vscode/                   ← launch.json, tasks.json, settings.json, extensions.json
```

*Autor: Rafael Puerto · Dpto. de Ingeniería de Sistemas y Automática · Universidad Miguel Hernández de Elche · r.puerto@umh.es — Generado con IA · Revisado por el autor.*
