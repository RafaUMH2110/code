# Manual del asistente de mejoras

> Este es el manual de **referencia**. Para una guía paso a paso, consulta el [manual de uso](MANUAL_DE_USO.md).

## 1. Qué hace y cómo piensa

El asistente es un **agente**: le escribes lo que quieres y el modelo decide qué mirar y qué cambiar usando herramientas, hasta que tiene una respuesta. En cada *turno*:

1. Tu mensaje va al modelo junto con unas instrucciones (`instrucciones/sistema.md`) que incluyen la estructura del proyecto y las normas del repo (`CLAUDE.md`).
2. El modelo puede pedir herramientas: `listar`, `leer`, `buscar`, `editar`, `crear`, `ejecutar` y `anotar`. El programa las ejecuta y le devuelve el resultado.
3. Se repite hasta que el modelo contesta sin pedir más herramientas. Entonces el turno termina y se guarda todo.

El modelo **no ve el disco**: solo ve dos carpetas virtuales.

| Ruta | Qué es | Permisos |
|---|---|---|
| `codigo/…` | El proyecto a modificar (PDF2PPTXMulti) | Lectura y escritura, con confirmación |
| `docs/…` | La carpeta `documentos/` del asistente | Solo lectura |
| `capturas/…` | La carpeta de capturas (`documentos/capturas/` por defecto) | Solo lectura; es la única raíz donde se ven las imágenes |

## 2. Puesta en marcha

1. **Workspace.** Abre `asistente-mejoras.code-workspace`. Tiene dos carpetas: el asistente y `../pdf2pptxmulti`. Con `objetivo = "workspace"` (valor por defecto), el código a modificar es la primera carpeta del workspace que no sea el asistente (o la que se llame «Objetivo…»). Para trabajar con otro proyecto, cambia la ruta en el workspace o pon `objetivo = "/ruta"` en `asistente.toml`.
2. **Entorno.** Tarea *Crear entorno e instalar dependencias*; el intérprete es `.venv`. La única dependencia es `anthropic`; Python 3.11 o superior.
   Los avisos de Pylance sobre PySide6 en la carpeta «Objetivo» se evitan con el `.vscode/settings.json` de `pdf2pptxmulti/`, que apunta al `.venv` de `app-macos/` (créalo antes, ver su `MANUAL_VSCODE.md`).
3. **Clave.** `.env` con `ANTHROPIC_API_KEY=…` (se carga solo; el entorno manda sobre el fichero).
4. **Arranque.** F5 (*Asistente (interactivo)*), `python -m asistente` o el botón «Run» sobre `asistente/aplicacion.py` (las tres formas son equivalentes). Otras configuraciones de F5: analizar el documento, reanudar la última sesión, listar modelos y pruebas.

### Desde una terminal independiente de VS Code

Los lanzadores `asistente-mejoras` (macOS y Linux) y `asistente-mejoras.bat` (Windows) arrancan el programa desde cualquier terminal y cualquier carpeta. Usan su propio `.venv` (lo crean e instalan `anthropic` la primera vez), leen la clave de `.env` y reciben los mismos argumentos que `python -m asistente`.

```bash
cd ~/Programas/asistente-mejoras
./asistente-mejoras                          # sesión interactiva
./asistente-mejoras --analizar               # analiza el documento y sigue en interactivo
./asistente-mejoras --prompt "Resume el estado de la tarea 2"   # una consulta y sale

# Para usarlo desde cualquier carpeta, enlázalo una vez en el PATH:
ln -s ~/Programas/asistente-mejoras/asistente-mejoras ~/.local/bin/asistente-mejoras
asistente-mejoras --reanudar ultima
```

En Windows: `asistente-mejoras.bat --analizar`, o añade la carpeta al `PATH` para llamarlo desde cualquier sitio.

Fuera de VS Code no hay fichero `.code-workspace` abierto, pero no hace falta: el código a modificar se sigue sacando del `.code-workspace` que hay junto al asistente. Para trabajar con otra carpeta, usa `--objetivo RUTA` (relativa a la carpeta actual) o `proyecto.objetivo` en `asistente.toml`. Si el `.env` está en otro sitio, exporta `ANTHROPIC_API_KEY` en tu shell.

## 3. Configuración

Los ajustes se aplican en capas: **valores por defecto < `asistente.toml` < argumentos < órdenes de la sesión**. El fichero `asistente.toml` está comentado ajuste a ajuste. Los principales:

| Ajuste | Argumento | Orden en sesión | Qué hace |
|---|---|---|---|
| `modelo.nombre` | `--modelo` | `/modelo` | Modelo a usar. `/modelos` lista el catálogo de tu cuenta. |
| `modelo.max_tokens` | `--max-tokens` | `/tokens` | Tope de tokens de **salida** por llamada, incluido el razonamiento. |
| `modelo.esfuerzo` | `--esfuerzo` | `/esfuerzo` | `low`, `medium`, `high`, `xhigh`, `max` o `ninguno`. En los modelos 5.x sustituye a temperature, top_p y top_k, que ya no existen. |
| `costes.presupuesto_usd` | `--presupuesto` | `/presupuesto` | Tope de gasto de la sesión; al alcanzarlo se detiene y pregunta. |
| `seguridad.confirmar_ediciones` | `--auto` | `/auto on\|off` | Pedir o no confirmación antes de cada cambio. |
| `proyecto.objetivo` | `--objetivo` | — | Carpeta del código a modificar. |
| `agente.max_iteraciones` | — | — | Vueltas seguidas del modelo por cada mensaje tuyo. |
| `lote.incluir` · `lote.max_caracteres` · `lote.espera_segundos` · `lote.carpeta` | — | — | Qué código lleva un lote (patrones de nombre), tope de caracteres (≈ 3,5 por token), segundos entre consultas al esperar y carpeta donde se guardan los lotes. |
| `imagenes.carpeta` · `imagenes.max_mb` | `--carpeta-capturas` | `/capturas` | Carpeta de capturas de pantalla (por defecto `documentos/capturas`; para el modelo, `capturas/`, solo lectura) y tamaño máximo por imagen (5 MB, límite de la API). |
| `registro.carpeta_markdown` | `--carpeta-markdown` | `/markdown` | Carpeta donde se guarda en `.md` lo que escribe el modelo (por defecto `~/tmp/asistente-mejoras`; `no` desactiva el guardado). |
| `seguridad.python_objetivo` | — | `/python` | Intérprete con el que se lanzan las órdenes: `auto` (por defecto, busca un `.venv` en el código objetivo o junto a él), `ninguno` (el `python3` del PATH) o una ruta. Debe ser un entorno con las dependencias del proyecto (anthropic, pypdf, PyQt, ruff…). |
| `terminal.tema` | `--tema` | `/tema` | Paleta de colores: `claro` (por defecto, fondo claro o crema), `oscuro` o `auto` (según `COLORFGBG`, y claro si no existe). `NO_COLOR` o `--sin-color` quitan los colores. |
| `terminal.nombre_usuario` | `--nombre` | `/nombre` | Nombre del indicador donde escribes (por defecto `rafa`, se ve como `rafa> `). |

Si una respuesta se corta en el tope, el asistente lo avisa y descarta cualquier herramienta que haya quedado a medias: sube `/tokens` y escribe «sigue».

## 4. Flujo de trabajo recomendado

1. **`/analizar`.** El modelo lee los documentos, comprueba en el código qué está hecho y qué no, y devuelve una tabla de tareas pendientes con su orden lógico. Anota las pendientes y decisiones.
2. **Elige una tarea.** Escribe, por ejemplo: «Empieza por la tarea 2: propón el plan sin editar». Para cambios grandes, el modelo expone un plan antes de tocar nada.
3. **Aprueba los cambios.** Cada `editar` o `crear` enseña el diff y pregunta: `s` aplica, `n` rechaza (puedes decir por qué, y se lo cuenta al modelo) y `t` aplica todo lo que queda de la sesión.
4. **Comprobaciones.** El modelo lanza ruff, mypy y las pruebas con `ejecutar` (las órdenes permitidas están en `asistente.toml`). Las de `comandos_permitidos` piden confirmación.
5. **`/traspaso`.** Cierra el ciclo: reescribe `traspaso.md`. Con `/traspaso resumen`, el modelo añade además un resumen escrito (cuesta una llamada).

**Ficheros gemelos.** `espejos` en `asistente.toml` declara pares que deben ser idénticos. En PDF2PPTXMulti no hay ninguno desde que el motor es un paquete con una sola copia (`app-macos/motor/`); se deja vacío. Si declaras un par, el modelo edita el primero y el programa copia el resultado al segundo; editar el segundo directamente se rechaza.

**Contexto largo.** Cuando una llamada pasa de `aviso_contexto_tokens`, avisa. `/compactar` sustituye la conversación por un resumen: baja el coste y mantiene el hilo.

## 5. Órdenes

| Orden | Qué hace |
|---|---|
| `/ayuda` | Lista de órdenes |
| `/analizar` | Analiza `documentos/` frente al código y propone el orden de trabajo |
| `/config` | Ajustes actuales |
| `/markdown [ruta\|no]` | Muestra o cambia la carpeta donde se guarda el Markdown |
| `/python [ruta]` | Muestra o cambia el Python de las órdenes (`auto`, `-` = el del PATH, o una ruta) |
| `/nombre [texto]` | Muestra o cambia el nombre del indicador de entrada |
| `/modelo [id]` · `/modelos` | Muestra o cambia el modelo · lista el catálogo |
| `/tokens [N]` · `/esfuerzo [nivel]` · `/presupuesto [USD]` | Muestra o cambia el ajuste |
| `/auto [on\|off]` | Aplicar ediciones sin preguntar |
| `/coste` | Gasto de la sesión desglosado por modelo |
| `/documentos` | Documentos disponibles en `docs/` |
| `/lote [petición]` | API por lotes: envía un análisis de solo lectura (sin texto, el análisis de mejoras) |
| `/lotes` | Lotes enviados y su estado |
| `/recoger [ID]` | Descarga el resultado de un lote terminado (por defecto, el último) |
| `/esperar [ID]` | Espera a que termine y muestra el resultado (Ctrl+C deja de esperar) |
| `/cancelarlote ID` | Cancela un lote en curso |
| `/imagen RUTA [pregunta]` | Adjunta una captura de la carpeta de capturas a tu mensaje; sin pregunta, a tu próximo mensaje |
| `/capturas [ruta]` | Muestra o cambia la carpeta de capturas y lista las imágenes |
| `/compactar` | Sustituye la conversación por un resumen |
| `/traspaso [resumen]` | Reescribe `traspaso.md` |
| `/revertir <ruta>` | Devuelve un fichero a como estaba al empezar la sesión (y su gemelo) |
| `/log` | Dónde está el registro |
| `/limpiar` | Olvida la conversación (conserva gasto y registro) |
| `/salir` | Termina (también Ctrl+D) |

Mensajes de varias líneas: acaba la línea con `\` o abre y cierra con una línea que sea `"""`. Ctrl+C durante una respuesta la interrumpe sin cerrar el programa.

Argumentos de arranque: `--config`, `--modelo`, `--max-tokens`, `--esfuerzo`, `--objetivo`, `--presupuesto`, `--auto`, `--nombre`, `--sin-color`, `--reanudar ID|ultima`, `--desde-traspaso FICHERO`, `--analizar`, `--lote ["petición"]`, `--esperar`, `--lote-resultado [ID]`, `--lote-lista`, `--lote-cancelar ID`, `--prompt "texto"` (una sola consulta y sale) y `--listar-modelos`.

## 5 bis. API por lotes (la mitad de precio, resultado diferido)

Los lotes de Anthropic (*Message Batches*) cobran el **50 %** de una llamada normal, pero el resultado no es inmediato: casi siempre llega en menos de una hora y, como máximo, en 24. Se envía, se espera y se recoge.

**Qué cambia respecto a una sesión normal.** Un lote es **un único envío sin herramientas**: el modelo no puede abrir ficheros, editar ni ejecutar nada y seguir. Por eso el mensaje lleva dentro, en etiquetas `<fichero ruta="…">`, los documentos de `docs/` y el código de `codigo/` (los ficheros que encajen con `lote.incluir`, hasta `lote.max_caracteres`; los gemelos idénticos se envían una vez). La respuesta es de solo lectura: análisis, revisiones y propuestas, con los cambios escritos como fragmentos o diffs. Aplicarlos se hace después, en una sesión normal. Sirve, sobre todo, para `/analizar` y revisiones largas.

```bash
./asistente-mejoras --lote                      # análisis de mejoras (sin texto)
./asistente-mejoras --lote "Revisa la tarea 3 y propón el plan" --esperar
./asistente-mejoras --lote-lista                # lotes enviados y su estado
./asistente-mejoras --lote-resultado            # recoge el último (o un ID)
```

Dentro de una sesión: `/lote [petición]`, `/lotes`, `/recoger [ID]`, `/esperar [ID]` y `/cancelarlote ID`.

1. **Enviar.** Antes de mandarlo se enseña qué ficheros lleva y cuáles se han omitido (y por qué), los tokens estimados y el coste estimado con el descuento, incluido el máximo si la respuesta llena `max_tokens`. Pregunta si lo envías, salvo con `--auto` o `/auto on`.
2. **Esperar o volver luego.** Con `--esperar` (o `/esperar`) consulta cada `lote.espera_segundos` hasta que termina; Ctrl+C deja de esperar **sin cancelar** el lote. También puedes cerrar el programa y recogerlo después, incluso desde otra sesión: cada lote queda en `lotes/<id>/`.
3. **Recoger.** Enseña la respuesta, la guarda en `lotes/<id>/respuesta.md` y en la carpeta de Markdown, anota el gasto y, dentro de una sesión, la añade a la conversación para poder seguir hablando de ella. Recogerla otra vez usa la copia local y **no vuelve a contar el gasto**.

El gasto por lotes aparece en `/coste` como «modelo (lotes)», con el descuento ya aplicado. Un lote caducado o cancelado no se cobra. `max_tokens`, el modelo y el esfuerzo son los de la sesión; ajústalos antes de enviar. Los límites de tamaño de un lote los fija Anthropic y cambian: si la API rechaza el lote por tamaño, baja `lote.max_caracteres`.

## 5 ter. Capturas de pantalla

El modelo puede **ver imágenes** (PNG, JPG, GIF y WebP). Deja la captura en `documentos/capturas/` (la ruta se cambia en `asistente.toml`, sección `[imagenes]`, con `--carpeta-capturas` o con `/capturas RUTA`) y hazle la consulta:

```
rafa> /imagen "Captura de pantalla 2026-12-07 a las 12.38.29.png" ¿Por qué se solapan el texto y la miniatura?
rafa> /imagen diseno.png          ← la deja lista; escribe después tu pregunta
```

- Un nombre suelto se busca en la carpeta de capturas; los nombres con espacios funcionan con o sin comillas.
- También puede abrirla el propio modelo con la herramienta `ver_imagen` si le dices cómo se llama.
- Con `--imagen nombre.png` (repetible) se adjunta al primer mensaje del arranque, también con `--prompt`.
- Se rechaza lo que no sea imagen, lo que pese más de `imagenes.max_mb` (5 MB como máximo) y cualquier ruta fuera de las carpetas permitidas.
- **Coste:** una imagen cuenta ≈ ancho × alto / 750 tokens de entrada, con un tope de ≈ 1.600 (la API reduce las grandes). Al adjuntarla se muestra la estimación. No se pueden enviar por lotes.
- **Registro y traspaso:** no guardan la imagen (en base64 serían enormes), solo una nota. Al reanudar una sesión el modelo recuerda su análisis, pero no vuelve a ver la captura: adjúntala de nuevo si hace falta.

## 6. Coste

Tras cada llamada se imprime una línea como:

```
$ 1,204 entrada · 3,100 salida · 48,000 caché leída · $0.0412 · sesión $0.3187 · 21.4 s
```

El coste se calcula con la tabla `PRECIOS` de `asistente/costes.py` (dólares por millón de tokens: entrada, salida, caché escrita y caché leída; tarifa del 3-12-2026). Si un modelo no está en la tabla, el programa lo dice y cuenta sus tokens sin importe; añade su tarifa a la tabla. Con `costes.cambio_eur` se muestra también en euros. Es una estimación: el cargo real es el de tu cuenta.

**Caché de prompts.** Las instrucciones, las herramientas y el final de la conversación llevan marca de caché. En una sesión larga la mayor parte del contexto se cobra como «caché leída», mucho más barata. Los tokens de razonamiento cuentan como salida.

## 7. Registro y traspaso

Cada ejecución crea `sesiones/AAAA-MM-DD_HHMMSS/`:

| Fichero | Contenido | Para qué |
|---|---|---|
| `eventos.jsonl` | Una línea JSON por evento: mensajes, llamadas (parámetros, tokens, coste, tiempo), herramientas con entrada y resultado, ediciones con su diff, órdenes, notas, ajustes cambiados | Diagnóstico detallado |
| `estado.json` | Conversación completa, notas, ediciones, órdenes y gasto | `--reanudar` |
| `traspaso.md` | Contexto, gasto, qué se pidió, decisiones, hecho y pendiente, ficheros modificados con sus diffs, órdenes lanzadas y última respuesta | Retomar el trabajo en otra conversación |
| `cambios.patch` | Diff de todo lo modificado, con rutas relativas al código | `git apply` desde la carpeta del código |
| `originales/` | Copia de cada fichero antes de su primera modificación | `/revertir` y el diff |

**Markdown de las respuestas.** Aparte del registro, lo que el modelo escribe en pantalla se guarda en `~/tmp/asistente-mejoras/` (configurable), un fichero por turno: `AAAA-MM-DD_HHMMSS_tNN.md`, con el texto tal cual, incluidos sus comentarios entre herramientas. La carpeta se crea sola; una sesión reanudada sigue la numeración. Un fallo al escribir avisa una vez y no interrumpe. Cada guardado queda en `eventos.jsonl` como evento `markdown`.

`traspaso.md` se reescribe al final de cada turno y al salir. **Para seguir con Claude en otra conversación**, pega el `traspaso.md` (y, si hace falta, el `cambios.patch`) al empezar. Para seguir con el asistente: `--reanudar ID` conserva la conversación exacta (cuesta más contexto) y `--desde-traspaso FICHERO` empieza de cero con solo el resumen (más barato).

La carpeta `sesiones/` no se versiona.

## 8. Seguridad

- **Ámbito.** Las rutas se resuelven contra `codigo/` y `docs/`; salirse con `..` o con enlaces simbólicos se rechaza. No se listan ni leen `.git`, `.env`, binarios ni salidas de pruebas (ver `IGNORAR_SIEMPRE` en `config.py` y `proyecto.ignorar`).
- **Escritura.** Solo en `codigo/`, siempre con diff y confirmación (salvo `/auto on`), y de forma atómica. Se guarda copia del original.
- **Órdenes.** Sin shell, comparadas por prefijo con `comandos_autorizados` (sin preguntar) y `comandos_permitidos` (preguntan). Cualquier otra se rechaza. Límite de tiempo por orden.
- **Clave.** Solo del entorno o de `.env`; nunca se escribe en el registro.

## 9. Ampliar el asistente

- **Nueva herramienta:** una entrada en `DEFINICIONES` y un método `_nombre` en `Herramientas` (registrado en `_despacho`). Devuelve `Resultado(texto, error=bool)`; los errores esperados no son excepciones.
- **Nueva orden «/»:** un método `cmd_<nombre>` en `Comandos` y su línea en `AYUDA`.
- **Instrucciones del modelo:** `instrucciones/sistema.md` (admite `{{OBJETIVO}}`, `{{DOCUMENTOS}}`, `{{ARBOL}}`, `{{NORMAS}}`, `{{ESPEJOS}}`).
- **Otro proyecto:** cambia la carpeta del workspace, `contexto` (normas que se incluyen) y `espejos`.
- **Precios:** `PRECIOS` y `FECHA_TARIFA` en `costes.py`.

## 10. Problemas frecuentes

| Síntoma | Causa y solución |
|---|---|
| «Falta la clave de API» | Crea `.env` desde `.env.example` o exporta `ANTHROPIC_API_KEY`. |
| «No encuentro la carpeta del código a modificar» | Revisa la ruta de la segunda carpeta del workspace o `proyecto.objetivo`. |
| El modelo dice que no puede leer un fichero | Está en la lista de ignorados o es binario. Ajusta `proyecto.ignorar` o deja una versión en texto en `documentos/`. |
| «La respuesta se cortó en el tope» | `/tokens 32000` y escribe «sigue». |
| Las pruebas fallan con «No module named …» (anthropic, httpx, PyQt, pymupdf, ruff…) | El Python usado no es el del proyecto. El arranque y cada orden fallida muestran cuál es. Crea un entorno para el código objetivo (`python3 -m venv .venv && .venv/bin/pip install -r cli/requirements.txt ruff mypy`), colócalo en su carpeta (el modo `auto` lo encuentra) o indícalo con `/python RUTA` o `python_objetivo`. El modelo recibe el aviso de que es un problema del entorno y no toca el código. |
| «La orden … no está permitida» | Añade su prefijo a `comandos_permitidos` en `asistente.toml`. |
| `edit` rechazada por «antiguo» no único o no encontrado | El modelo vuelve a leer el tramo y reintenta solo; si insiste, pídele que lea el fichero entre las líneas concretas. |
| Quiero un análisis barato y no tengo prisa | `/lote` (la mitad de precio). Lo que no necesite herramientas puede ir por lotes. |
| El gasto sube rápido | Usa `/compactar`, un modelo más económico (`/modelo`) o un `esfuerzo` más bajo. |
