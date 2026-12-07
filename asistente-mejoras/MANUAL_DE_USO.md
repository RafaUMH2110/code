# Manual de uso — asistente de mejoras

**Autor:** Rafa · Departamento de Ingeniería de Sistemas y Automática · Universidad Miguel Hernández de Elche · r.puerto@umh.es
*Generado con IA · Revisado por el autor*

Guía práctica, paso a paso, para trabajar con el asistente. Para el detalle de cada ajuste, la seguridad y cómo ampliarlo, consulta el [manual de referencia](MANUAL.md).

---

## 1. Qué es y para qué sirve

Es un programa de terminal en el que **conversas con Claude sobre el código de PDF2PPTXGraph**. Claude lee el código y el documento de mejoras, te propone qué hacer y en qué orden, y modifica los ficheros **solo si tú lo apruebas**, viendo antes cada cambio.

Sirve para tres cosas:

1. **Analizar**: qué falta por hacer según el documento de mejoras y por dónde empezar.
2. **Modificar**: aplicar una mejora concreta, con diff y confirmación.
3. **Retomar el trabajo**: cada sesión deja un registro y un fichero de traspaso para continuar después, aquí o en otra conversación con Claude.

Cuesta dinero por uso (API de Anthropic): el programa te enseña el coste de cada consulta y puede ponerte un tope.

## 2. Qué necesitas

- Python 3.11 o superior.
- Una clave de API de Anthropic (`ANTHROPIC_API_KEY`).
- La carpeta `pdf2pptxgraph/` junto a `asistente-mejoras/` (el workspace las agrupa).
- **Un entorno de Python con las dependencias de PDF2PPTXGraph** (anthropic, pypdf, PyQt…, ruff, mypy) si quieres que el asistente ejecute pruebas. Es distinto del entorno del asistente (ver §9).

## 3. Instalación (una sola vez)

1. Abre `asistente-mejoras.code-workspace` en VS Code (*Archivo → Abrir workspace desde archivo*).
2. Ejecuta la tarea **Crear entorno e instalar dependencias** (*Terminal → Ejecutar tarea*), o en una terminal:
   ```bash
   cd ~/Programas/asistente-mejoras
   python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
   ```
3. Copia `.env.example` como `.env` y escribe tu clave: `ANTHROPIC_API_KEY=sk-ant-…` (el `.env` no se sube a git).
4. Deja el documento de mejoras en `documentos/` (ya está `PDF2PPTXGraph_analisis_de_mejoras.md`).

## 4. Cómo se arranca

| Desde | Cómo |
|---|---|
| **VS Code** | **F5** con la configuración *Asistente (interactivo)* (o *Analizar*, *Reanudar*, *Listar modelos*) |
| **Cualquier terminal (macOS/Linux)** | `./asistente-mejoras` desde su carpeta, o desde cualquier sitio si lo enlazas: `ln -s ~/Programas/asistente-mejoras/asistente-mejoras ~/.local/bin/asistente-mejoras` |
| **Windows** | `asistente-mejoras.bat` |
| **Cualquier terminal** | `python -m asistente` (dentro del `.venv`) |

Al arrancar verás un resumen: carpeta del código, documentos, modelo, **esfuerzo**, Python que usará para las pruebas, carpeta donde guarda el Markdown, tope de gasto e id de la sesión. Revísalo: es la forma más rápida de detectar un ajuste equivocado.

El indicador donde escribes es `rafa> ` (se cambia con `/nombre`).

## 5. Tu primera sesión

1. Escribe **`/analizar`**. Claude lee el documento de mejoras, comprueba en el código qué está hecho y qué no, y te devuelve:
   - una tabla de tareas pendientes (esfuerzo y dependencias),
   - el orden lógico para hacerlas,
   - mejoras adicionales que proponga,
   - por cuál empezaría.
2. Elige una tarea y pídela con tus palabras. Por ejemplo:
   > Empieza por la tarea 2. Primero dime el plan, sin editar nada.
3. Revisa el plan, corrígelo si quieres y pídele que lo aplique:
   > Adelante con el plan. Añade o actualiza las pruebas y ejecútalas.
4. Cuando propone un cambio verás el **diff** (rojo = quita, verde = añade) y la pregunta de confirmación (§6).
5. Al terminar, escribe `/traspaso` y `/salir`.

**Consejo:** pide planes antes de cambios grandes y tareas pequeñas y concretas. Cada mensaje en el que el modelo trabaja mucho cuesta más; una tarea acotada cuesta menos y es más fácil de revisar.

## 6. Aprobar cambios y órdenes

**Ediciones.** Cada cambio de un fichero muestra su diff y pregunta `[S/n/t]`:

| Respuesta | Efecto |
|---|---|
| `s` (o Intro) | Aplica este cambio |
| `n` | Lo rechaza; te pregunta por qué (opcional, se lo dice a Claude; una sola letra se ignora) |
| `t` | Aplica este y **todos los siguientes** de la sesión sin preguntar |

Si cambia `cli/pdf_a_pptx.py`, el asistente copia el resultado a su gemelo `app-macos/motor/pdf_a_pptx.py`; el segundo no se puede editar directamente.

**Órdenes.** Claude puede pedir ejecutar pruebas, `ruff`, `mypy` o `git status/diff/log`. Las de comprobación (ruff, mypy, git de solo lectura) se lanzan solas; las pruebas (`python3 pruebas/…`) preguntan antes. Cualquier otra orden se rechaza. Si una orden falla, ves las últimas líneas de su salida.

**Deshacer.** `/revertir ruta/del/fichero.py` devuelve un fichero a como estaba al empezar la sesión (y su gemelo).

## 7. Qué se puede pedir (ejemplos)

| Quiero… | Escribe |
|---|---|
| Ver qué falta | `/analizar` |
| Un plan sin tocar nada | «Propón el plan para la tarea 3 sin editar» |
| Aplicar una mejora | «Implementa la tarea 3 siguiendo el plan y añade pruebas» |
| Revisar un fichero | «Revisa `app-macos/cola.py` buscando errores de conexión de señales» |
| Entender algo | «Explícame cómo se agrupan las ecuaciones en el motor» |
| Actualizar documentación | «Actualiza el manual de la app con lo que acabamos de cambiar» |
| Pasar pruebas | «Ejecuta las pruebas y dime qué falla» |
| Preguntar por una captura | `/imagen nombre.png ¿por qué se solapan estos dos elementos?` (ver §7 bis) |

Mensajes largos: acaba la línea con `\` para seguir en la siguiente, o abre y cierra con una línea que sea `"""`. **Ctrl+C** interrumpe una respuesta sin cerrar el programa. **Ctrl+D** o `/salir` termina.

## 7 bis. Consultas sobre capturas de pantalla

Claude puede **ver** capturas y contestar sobre lo que se ve (un solapamiento en una ventana, un error en pantalla, un diseño).

1. Guarda la captura en `documentos/capturas/` (o en la carpeta que hayas configurado en `asistente.toml`, `[imagenes] carpeta`). `/capturas` muestra la carpeta y las imágenes que hay.
2. Pregunta con `/imagen`:
   ```
   rafa> /imagen Captura de pantalla 2026-12-07 a las 12.38.29.png ¿Por qué se solapan el texto y la miniatura?
   ```
   Los nombres con espacios no necesitan comillas. Si escribes `/imagen nombre.png` sin pregunta, la imagen queda lista y viaja con tu **siguiente** mensaje.
3. Claude mira la imagen, busca la causa en el código y propone el cambio (que aprobarás como siempre).

Desde la terminal: `./asistente-mejoras --imagen nombre.png --prompt "¿Qué error se ve?"`.

Notas: formatos PNG, JPG, GIF y WebP, máximo 5 MB. Cada imagen cuesta como mucho unos 1.600 tokens de entrada; el asistente te enseña la estimación. Las imágenes no se guardan en el registro ni en el traspaso, y al reanudar una sesión hay que adjuntarlas otra vez.

## 8. Ajustes en caliente

No hace falta reiniciar: lo siguiente que envíes ya usa el valor nuevo.

| Quiero cambiar… | Orden |
|---|---|
| El **modelo** | `/modelo claude-opus-5-5` (`/modelos` lista los de tu cuenta) |
| El **esfuerzo** de razonamiento | `/esfuerzo low`, `medium`, `high`, `xhigh`, `max` o `ninguno` |
| `max_tokens` (tope de salida) | `/tokens 32000` |
| El **tope de gasto** | `/presupuesto 5` (en dólares; `0` = sin tope) |
| Aplicar sin preguntar | `/auto on` · `/auto off` |
| Python de las pruebas | `/python ~/Programas/PDF2PPTXGraph/.venv/bin/python` |
| Carpeta del Markdown | `/markdown ~/tmp/otra` · `/markdown no` |
| Carpeta de capturas | `/capturas ~/Capturas` |
| Nombre del indicador | `/nombre Ana` |
| **Colores** según el fondo de tu terminal | `/tema claro` · `/tema oscuro` · `/tema auto` |

Para que un ajuste sea permanente, cámbialo en `asistente.toml` (está comentado). Antes de decidirlo, `/config` muestra todos los ajustes actuales.

## 9. Pruebas y entorno de Python

El asistente lanza las pruebas con el Python del **proyecto**, no con el suyo. Por defecto busca un `.venv` dentro de `pdf2pptxgraph/` o junto a él. Si no lo encuentra, usa el `python3` del sistema, que probablemente no tendrá las dependencias y las pruebas fallarán con «No module named …».

Crea el entorno del proyecto una vez:

```bash
cd ~/Programas/PDF2PPTXGraph
python3 -m venv .venv
.venv/bin/pip install -r cli/requirements.txt -r app-macos/requirements.txt ruff mypy
```

Al arrancar, la línea `Python:` te dice cuál se usa. Si está en otra ruta, `/python RUTA`.

## 10. Coste

Tras cada llamada aparece una línea como:

```
$ 1,204 entrada · 3,100 salida · 48,000 caché leída · $0.0412 · sesión $0.3187 · 21.4 s
```

y al final de cada mensaje tuyo, `Turno: … · sesión: …`. `/coste` da el desglose por modelo.

Para gastar menos:

- Pide tareas acotadas y planes antes de cambios grandes.
- Baja el esfuerzo (`/esfuerzo medium`) o usa un modelo más económico (`/modelo`).
- Usa **`/compactar`** cuando la conversación sea muy larga: la sustituye por un resumen.
- Pon un tope con `/presupuesto`: al alcanzarlo, el asistente se detiene y pregunta.
- Para análisis sin prisa, usa la **API por lotes** (la mitad de precio, §11).

Las cifras son una estimación con tarifas de una fecha concreta; el cargo real es el de tu cuenta de Anthropic.

## 11. API por lotes (la mitad de precio)

Para análisis y revisiones de solo lectura que no necesitan el resultado al instante. El resultado llega normalmente en menos de una hora (máximo 24).

```bash
./asistente-mejoras --lote                     # análisis de mejoras
./asistente-mejoras --lote "Revisa la tarea 3 y propón el plan" --esperar
./asistente-mejoras --lote-lista               # lotes enviados y estado
./asistente-mejoras --lote-resultado           # recoge el último
```

Dentro de la sesión: `/lote`, `/lotes`, `/recoger`, `/esperar`, `/cancelarlote ID`.

Un lote **no usa herramientas**: lleva dentro los documentos y el código, y responde con texto. No edita ni ejecuta nada; los cambios se aplican después en una sesión normal. Antes de enviar te enseña qué ficheros lleva y el coste estimado. Con `--esperar` espera; Ctrl+C deja de esperar sin cancelar el lote, y puedes recogerlo más tarde.

## 12. Dónde queda todo lo que haces

| Qué | Dónde |
|---|---|
| Lo que escribe Claude, en Markdown (un fichero por respuesta) | `~/tmp/asistente-mejoras/` |
| Registro de cada sesión | `sesiones/AAAA-MM-DD_HHMMSS/` |
| Lotes enviados y sus resultados | `lotes/<id>/` |

En cada carpeta de sesión:

- `traspaso.md`: resumen para retomar el trabajo (qué se pidió, decisiones, qué está hecho y pendiente, ficheros cambiados con su diff, órdenes y última respuesta).
- `cambios.patch`: todos los cambios, aplicables con `git apply`.
- `eventos.jsonl`: registro detallado de todo (mensajes, costes, herramientas, ediciones).
- `estado.json` y `originales/`: para reanudar y para `/revertir`.

## 13. Retomar el trabajo otro día

| Opción | Cómo | Cuándo |
|---|---|---|
| Reanudar la conversación exacta | `./asistente-mejoras --reanudar ultima` (o un id) | Quieres seguir justo donde lo dejaste (mantiene todo el contexto, cuesta más) |
| Empezar de cero con un resumen | `./asistente-mejoras --desde-traspaso sesiones/…/traspaso.md` | Más barato: solo lleva el resumen |
| Seguir con Claude en otra conversación | Pega el `traspaso.md` (y el `cambios.patch` si hace falta) al empezar | Quieres continuar fuera del asistente |

Antes de salir, escribe `/traspaso` (o `/traspaso resumen`, que además pide un resumen escrito al modelo y cuesta una llamada).

## 14. Después de modificar el código

El asistente edita ficheros pero **no hace commit ni sube nada**. Cuando termines una tarea:

1. Revisa los cambios con `git diff` en la carpeta del repo (o pídeselo al asistente: «ejecuta git diff»).
2. Pasa las pruebas y `ruff`/`mypy` si no lo hizo ya.
3. Actualiza el manual de la app y la tabla del README (el asistente puede hacerlo si se lo pides).
4. Haz el commit en una rama y abre el PR siguiendo las normas del repo.

## 15. Problemas frecuentes

| Síntoma | Qué hacer |
|---|---|
| «Falta la clave de API» | Crea `.env` desde `.env.example` o exporta `ANTHROPIC_API_KEY` |
| Las pruebas fallan con «No module named …» | Entorno equivocado: §9 |
| «No existe el intérprete … ¿Quisiste decir …?» | La ruta de `/python` se pegó dos veces. Usa la sugerida, o `/python` sin argumentos para ver la actual. |
| «La respuesta se cortó en el tope» | `/tokens 32000` y escribe «sigue» |
| «La orden … no está permitida» | Añade su prefijo a `comandos_permitidos` en `asistente.toml` |
| El gasto sube rápido | `/compactar`, menos esfuerzo, otro modelo o la API por lotes |
| No se leen bien los colores (texto gris o amarillo pálido) | `/tema claro` si tu terminal tiene fondo claro; `/tema oscuro` si es oscuro. Fíjalo en `asistente.toml` (`[terminal] tema`). |
| «No existe la imagen …» o «no es una imagen» | La captura debe estar en la carpeta de capturas (`/capturas` la muestra), ser PNG, JPG, GIF o WebP y pesar menos de 5 MB |
| Ves avisos de caracteres Unicode en VS Code | Ya están desactivados en el workspace del asistente |
| No encuentra la carpeta del código | Revisa la segunda carpeta del `.code-workspace` o usa `--objetivo RUTA` |

## 16. Referencia rápida de órdenes

`/ayuda` · `/analizar` · `/lote` · `/lotes` · `/recoger` · `/esperar` · `/cancelarlote` · `/config` · `/markdown` · `/python` · `/nombre` · `/tema` · `/modelo` · `/modelos` · `/tokens` · `/esfuerzo` · `/presupuesto` · `/auto` · `/coste` · `/documentos` · `/compactar` · `/traspaso` · `/imagen` · `/capturas` · `/revertir` · `/log` · `/limpiar` · `/salir`

Argumentos de arranque: `--modelo`, `--max-tokens`, `--esfuerzo`, `--presupuesto`, `--objetivo`, `--auto`, `--nombre`, `--tema`, `--imagen`, `--carpeta-capturas`, `--carpeta-markdown`, `--sin-color`, `--reanudar`, `--desde-traspaso`, `--analizar`, `--prompt`, `--lote`, `--esperar`, `--lote-resultado`, `--lote-lista`, `--lote-cancelar`, `--listar-modelos`, `--version`.
