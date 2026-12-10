# pdf2pptxmulti

Convierte un **PDF** en una **presentación de PowerPoint** con la API de Anthropic, OpenAI o Google, desde
VS Code o desde la línea de órdenes. Guía completa de uso en el [manual](MANUAL.md).

El modelo lee el documento (incluidas las figuras, si se le pasa el PDF nativo), decide qué
merece una diapositiva y devuelve un guion estructurado; el script lo convierte en un
`.pptx` con portada, índice, separadores de bloque, diapositivas de contenido, comparaciones
a dos columnas, citas destacadas, notas del ponente y cierre.

El **aspecto** se elige con una plantilla (`--plantilla`), y una plantilla se puede sacar
automáticamente de una presentación que ya tengas (`--crear-plantilla`).

> **¿Prefieres una ventana?** En macOS, [`pdf2pptxmulti/app-macos/`](../app-macos/) es una app
> de escritorio (PySide6) con este mismo motor: menús, formulario con todos los parámetros,
> arrastrar y soltar, registro en vivo, botón de cancelar y la clave guardada en el Llavero.

```
PDF ──► lectura por lotes ──► modelo (salida JSON validada) ──► guion ──► .pptx
         (nativa o texto)         reintentos y control de truncado        python-pptx
```

---

## 1. Instalación

```bash
cd pdf2pptxmulti/cli
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # y pega tu clave dentro
```

> **Qué es esta carpeta.** `pdf_a_pptx.py` es solo el **lanzador** de la línea de órdenes: el
> motor es el paquete [`app-macos/motor/`](../app-macos/motor/), que es su única copia y
> también usa la app de escritorio. Por eso hay que tener `pdf2pptxmulti/app-macos/` junto a
> `cli/` (no se puede copiar el script suelto a otro sitio). Las plantillas y los perfiles
> viven en `app-macos/motor/plantillas/`.

Las claves se obtienen en la consola de cada proveedor; la API es **de pago por uso** y las
suscripciones de chat no la incluyen. El script lee `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` o
`GEMINI_API_KEY`, según el modelo, del entorno o del `.env`, que está excluido por `.gitignore`.
Detalles de cada API en [`PROVEEDORES.md`](../PROVEEDORES.md).

---

## 2. Uso

### Desde VS Code

Abre **esta carpeta** como carpeta raíz (*Archivo → Abrir carpeta…*) para que se apliquen
`.vscode/launch.json` y `.vscode/tasks.json`. Hay tres formas de lanzarlo:

| Forma | Cómo | Para qué |
|---|---|---|
| **F5** | Panel *Ejecutar y depurar* → configuración 1 | Pregunta todo por consola: ruta, modelo, esfuerzo, nº de diapositivas |
| **F5 con diálogos** | Configuración 3 | Cuadros nativos de VS Code: ruta, modelo, esfuerzo y nº de diapositivas |
| **Tarea** | *Terminal → Ejecutar tarea…* → `PDF → PPTX` | Convertir sin depurador, con los mismos desplegables |

La configuración 2 convierte **el PDF que tengas abierto** en el editor.

### Desde la línea de órdenes

```bash
python pdf_a_pptx.py                                   # modo interactivo
python pdf_a_pptx.py apunte.pdf                        # → apunte.pptx
python pdf_a_pptx.py apunte.pdf -o tema3.pptx --max-diapositivas 18
python pdf_a_pptx.py apunte.pdf --modelo claude-opus-5-5 --effort xhigh
python pdf_a_pptx.py apunte.pdf --paginas 10-25 --modo documento --figuras
python pdf_a_pptx.py --listar-modelos
```

### Revisar el guion antes de montar las diapositivas

Dos fases, útil cuando el PDF es importante o largo: el guion en JSON se edita a mano
(reordenar, reescribir títulos, borrar diapositivas) y el `.pptx` se reconstruye **sin
volver a llamar a la API**.

```bash
python pdf_a_pptx.py apunte.pdf --guion-salida guion.json    # 1) cuesta tokens
python pdf_a_pptx.py --desde-guion guion.json -o tema3.pptx  # 2) gratis, instantáneo
```

---

## 3. Parámetros

| Parámetro | Por defecto | Qué hace |
|---|---|---|
| `pdf` | — | PDF de entrada (si falta, modo interactivo) |
| `-o`, `--salida` | `<pdf>.pptx` | Fichero de salida; nunca sobrescribe (añade `-1`, `-2`…) |
| `--modelo` | `claude-sonnet-5-5` | Identificador del modelo (Claude, GPT o Gemini); admite cualquiera de tu cuenta |
| `--effort` | `auto` | `auto`, `none`, `minimal`, `low`, `medium`, `high`, `xhigh`, `max` o `modelo` (no se envía) |
| `--detalle-pdf` | `auto` | OpenAI y Google: `auto`, `low`, `medium` (solo Google), `high` |
| `--verbosidad` | `auto` | Solo OpenAI: `auto`, `low`, `medium`, `high` |
| `--servicio` | `estandar` | `flex`: mitad de precio y más lento (Google y algunos de OpenAI) |
| `--modo-pro` | no | Solo OpenAI: razona más y gasta más tokens |
| `--max-tokens` | `16000` Claude · `32000` GPT y Gemini | Tope de salida por llamada; se duplica solo si la respuesta se trunca |
| `--modo` | `auto` | `documento` (el modelo ve las figuras), `texto` (más barato) o `auto` |
| `--paginas` | todas | Rango a convertir, p. ej. `10-25` |
| `--paginas-por-lote` | `12` | Páginas que se envían en cada llamada |
| `--contrasena` | — | Si el PDF está protegido |
| `--max-diapositivas` | `30` | Sin contar portada, índice y cierre |
| `--idioma` | `español` | Idioma de la presentación. Además de redactarla en ese idioma, se etiqueta en el .pptx (diapositivas, notas del ponente y propiedades del documento) para que PowerPoint corrija con el diccionario correcto. Acepta el nombre («Francés», «Català», «English UK») o un código («fr-FR», «pt-BR») |
| `--publico` | `alumnado universitario` | A quién va dirigida (cambia el nivel de detalle) |
| `--tono` | `docente, claro y concreto` | Cómo se redacta |
| `--sin-notas` / `--sin-indice` / `--sin-cierre` | — | Quitan esas partes |
| `--figuras` | no | Lleva la figura de la página de origen a la diapositiva (ver §4 bis) |
| `--figuras-vectoriales` | no | Implica `--figuras`. Los esquemas vectoriales van además como SVG (con la imagen de alternativa); necesita PyMuPDF |
| `--figuras-hueco` | no | En vez de la imagen, deja un marco con su forma para pegarla a mano |
| `--perfil` | — | Perfil de redacción guardado (público, tono, instrucciones adicionales) |
| `--instrucciones` | — | Instrucciones adicionales libres, que se añaden al final del prompt |
| `--tope-coste` | `0` | Para la conversión entre dos llamadas si el gasto llega a estos dólares (0 = sin tope) |
| `--listar-perfiles` / `--guardar-perfil` | — | Gestionan los perfiles |
| `--plantilla` | la incorporada | Plantilla de diseño, por nombre o por ruta |
| `--listar-plantillas` | — | Muestra las plantillas disponibles y termina |
| `--clave` | la preferida | Qué clave de API usar cuando hay varias (nombre o sufijo) |
| `--listar-claves` | — | Muestra las claves disponibles y termina |
| `--comprobar-clave` | — | Pregunta a la API si la clave elegida sirve (sin gastar tokens) |
| `--crear-plantilla PPTX` | — | Deduce una plantilla de una presentación existente y termina |
| `--nombre-plantilla` | el del fichero | Nombre de la plantilla creada |
| `--color` | el de la plantilla | Color principal en hexadecimal; manda sobre la plantilla |
| `--guion-salida` / `--desde-guion` | — | Las dos fases descritas arriba |
| `--bloques "A \| B \| C"` | — | Fija los bloques temáticos; el modelo reparte el contenido entre ellos |
| `--listar-bloques` | — | Muestra los bloques que trae el índice del PDF y termina |
| `--rehacer N` | — | Rehace la diapositiva N de un guion (`--desde-guion`) y lo vuelve a guardar |
| `--matiz` | — | Qué cambiar al rehacer: un atajo o una frase |
| `--modo-lote` | — | Al convertir una carpeta, usa la API de lotes: la mitad de precio, sin respuesta inmediata |
| `--recursivo` | — | Al convertir una carpeta, baja también a sus subcarpetas |
| `--sin-cache` | — | No reutiliza ni guarda lo ya generado |
| `--limpiar-cache` | — | Vacía la caché de conversiones y termina |
| `--guion-de-clase` | — | Escribe además un guion de clase en Markdown, con las notas |
| `--resumen` | — | Escribe además un resumen en Markdown de lo expuesto |
| `--figura PAGINA=RUTA` | — | Sustituye la figura de esa página por una imagen tuya (repetible) |
| `--preguntas N` | `0` | Añade N preguntas de repaso por bloque al final |
| `--preguntas-destino` | `diapositivas` | `diapositivas`, `documento` (.md aparte) o `ambos` |
| `--historial` | — | Muestra las conversiones anotadas y el total del mes, y termina |
| `--borrar-historial` | — | Vacía el historial y termina |
| `--sin-historial` | — | No anota esta conversión |
| `--estimar` | — | Calcula lo que costaría la conversión, sin llamar a la API, y termina |
| `--listar-figuras` | — | Lista las figuras detectadas, con página y puntuación, y termina |
| `--exportar-figuras CARPETA` | — | Además de listarlas, las guarda como PNG ahí |
| `--sin-repesca` | — | No vuelve a pedir las páginas que se han quedado sin diapositiva |
| `--sin-verificar` | — | No contrasta las cifras y las siglas del guion con el PDF |
| `-v`, `--verbose` | — | Registro detallado |

Los valores por defecto están **al principio de `app-macos/motor/configuracion.py`**, en el bloque de configuración,
junto con la autoría del pie, la tipografía, los colores y los límites de reintentos.

### Sobre `temperature` y `top_p`

En los modelos de la generación 5.x (`claude-sonnet-5`, `claude-opus-5-5`…) la API
**eliminó** `temperature`, `top_p` y `top_k`; la recomendación oficial es omitirlos y
controlar el comportamiento con el prompt y con `output_config.effort`, que es a lo que
corresponde `--effort`. El script lo respeta:

- Con un modelo 5.x envía `effort` y **no** envía los parámetros de muestreo.
- Si rellenas `PARAMETROS_LEGADO` en la configuración y usas un modelo antiguo
  (`claude-3-5-sonnet-20241022`, `claude-opus-4-5`…), **sí** los envía.
- Si los rellenas y usas un modelo 5.x, los ignora y lo advierte por consola.

---

## 3 bis. Varias claves de API

Si tienes más de una cuenta —la del departamento y la personal, una por
proyecto, una de pruebas con poco saldo— puedes tenerlas todas en el entorno y
elegir cuál paga cada conversión:

```bash
export ANTHROPIC_API_KEY=sk-ant-…            # la de siempre
export ANTHROPIC_API_KEY_UMH=sk-ant-…        # la del departamento
export ANTHROPIC_PERSONAL_API_KEY=sk-ant-…   # la tuya

python pdf_a_pptx.py --listar-claves                   # cuáles hay
python pdf_a_pptx.py apunte.pdf --clave UMH            # con la del departamento
python pdf_a_pptx.py --clave UMH --comprobar-clave     # ¿sirve? (no gasta tokens)
```

Se reconocen como claves las variables de cada proveedor (`ANTHROPIC_API_KEY`,
`OPENAI_API_KEY`, `GEMINI_API_KEY`) y sus variantes (`ANTHROPIC_API_KEY_UMH`…),
y las de un fichero `.env` junto al script. `--clave` elige entre las del proveedor
del `--modelo`; sin ella se usa la variable principal, así que nada cambia si solo tienes una.

A `--clave` le vale el nombre completo, un sufijo cómodo (`UMH`) o cualquier
trozo del nombre (`personal`). Las claves **nunca se escriben enteras** en
pantalla ni en el registro: se muestran solo por su nombre.

## 3 ter. Perfiles de redacción, coste y límites

**Perfiles.** El público, el tono y las instrucciones adicionales se repiten clase tras
clase. Se guardan con un nombre y se reutilizan:

```bash
python pdf_a_pptx.py --guardar-perfil primero \
    --publico "alumnos de primero, sin base previa" \
    --tono "divulgativo, con ejemplos cotidianos" \
    --instrucciones "Define cada término técnico la primera vez que aparezca."

python pdf_a_pptx.py --listar-perfiles
python pdf_a_pptx.py apunte.pdf --perfil primero
```

Las **instrucciones adicionales** (`--instrucciones`) se añaden al final del prompt, donde más pesa,
y manda sobre las reglas anteriores si algo se contradice. Lo que se escriba en
la orden tiene preferencia sobre lo guardado en el perfil. Los perfiles son
ficheros JSON en `perfiles/`, junto a las plantillas.

**Antes de gastar: `--estimar`.** Calcula, sin llamar a la API, cuántos tokens
va a mover la conversión y lo que costaría con cada modelo:

```
$ python pdf_a_pptx.py TranspSCTR_Procesos.pdf --estimar

TranspSCTR_Procesos.pdf: 24 página(s) en 2 lote(s), modo «documento» ·
~48.200 tokens de entrada y ~7.800 de salida · entre 0,12 y 0,25 $

Con cada modelo:
    claude-haiku-5-5       ~0,01 $
  → claude-sonnet-5-5      ~0,17 $
    claude-opus-5-5        ~0,35 $
```

Es aritmética sobre lo que ya se sabe del PDF —páginas, texto extraíble, lotes
y cupo de diapositivas—, así que es una previsión y no un presupuesto: depende
de cuánto texto tenga de verdad cada página y de lo que el modelo decida
escribir, y no cuenta los reintentos. Por eso se presenta como horquilla. La
misma línea aparece al arrancar cualquier conversión, para que no haya sorpresas.

**Coste y límites.** `--listar-modelos` muestra, de cada modelo, el tope de
tokens de salida y lo que cuesta; al terminar una conversión se añade el coste
aproximado de esa conversión:

```
  2 llamada(s) · entrada 48.200 · salida 12.400 · caché escrita 6.000 · leída 36.000
  Coste aproximado 0,48 $ · tarifa de 3-12-2026
```

Las tarifas están en el bloque `PRECIOS` del script (dólares por millón de
tokens, de claude.com/pricing); si cambian, se corrigen ahí y se actualiza
`FECHA_TARIFA`. Rellenando `CAMBIO_EUR` se muestra también en euros. El tope de
salida de cada modelo lo dice la propia API (`/v1/models`), así que
`--max-tokens` se ajusta solo si se pide más de lo que el modelo admite.

## 4. Plantillas

Una plantilla es un **JSON con el aspecto**: colores, tipografías, tamaños, márgenes, si la
portada es oscura, si hay etiqueta de sección sobre el título, si cada diapositiva termina
con una banda de remate y qué pone el pie.

```bash
python pdf_a_pptx.py --listar-plantillas
python pdf_a_pptx.py apunte.pdf --plantilla umh-azul
python pdf_a_pptx.py --crear-plantilla presentacion.pptx --nombre-plantilla mi-estilo
```

Las que vienen en `app-macos/motor/plantillas/`:

| Plantilla | Aspecto |
|---|---|
| *(ninguna)* | Diseño incorporado: azul oscuro sobre blanco, filete de acento bajo el título |
| `clasica` | El mismo diseño incorporado, en fichero, para copiarlo y retocarlo |
| `umh-azul` | Azul marino `0B2545`, Calibri, portada y cierre oscuros, etiqueta de sección y banda de remate |
| `esmeralda-moderna` | Verde esmeralda `0B4D3C`, Corbel/Calibri, portada clara y cierre oscuro, tarjetas suaves en dos columnas |
| `terracota-editorial` | Terracota `6B3324`, títulos en Garamond (serif), portada y cierre oscuros, banda de remate |
| `grafito-tecnico` | Grafito `1B1F24` con acento turquesa, Segoe UI, portada y cierre oscuros — pensada para automatización/control |
| `azul-pizarra` | Diapositivas de contenido con fondo celeste `D7E3F0` (no blanco), Cambria/Calibri, portada y cierre azul marino oscuro |
| `musgo-calido` | Diapositivas de contenido con fondo verde oliva `E1E6C9` (no blanco), Candara/Calibri, portada y cierre oscuros |
| `lavanda-suave` | Diapositivas de contenido con fondo violeta `E4DEF3` (no blanco), títulos en Constantia (serif), portada y cierre oscuros |

**Dónde viven.** El script busca primero en `DIR_PLANTILLAS`
(`/Users/rafa/Programas/tmp/plantillas_pptx`) y después en la carpeta `plantillas/` del propio
motor (`app-macos/motor/plantillas/`), así que funciona igual en otro equipo. Las presentaciones generadas van a
`DIR_SALIDAS` (`/Users/rafa/Programas/tmp/salidas_pptx`) cuando `-o` es un nombre suelto;
si se indica una ruta con carpeta, se respeta, y si esa carpeta no se puede crear, el
`.pptx` se escribe junto al PDF. Las dos rutas están al principio de `app-macos/motor/configuracion.py`.

**Crear una a partir de una presentación tuya.** `--crear-plantilla` mira los colores,
tipografías y tamaños más repetidos y reparte los papeles: el color de los fondos oscuros
pasa a ser el principal, el que aparece a la vez como texto y como relleno es el acento, el
texto corto que se repite en todas las diapositivas se convierte en el pie… Es una
deducción: el JSON queda listo para abrirlo y ajustarlo.

**Heredar un patrón de PowerPoint.** Si en la plantilla pones `"base_pptx": "patron.pptx"`,
la presentación se construye sobre ese fichero: hereda su patrón, su tema y sus fondos (un
logotipo en el patrón, por ejemplo) y se borran sus diapositivas.

---

## 4 bis. Figuras del PDF (`--figuras`)

Con `--figuras`, cada diapositiva busca una figura en **su** página de origen (la que
anotó el modelo en el guion) y la lleva a la derecha del texto.

Lo que se busca no son «imágenes incrustadas», sino **regiones con contenido gráfico**:

1. se localizan los rásteres y los trazos vectoriales de la página y **se fusionan los
   que se tocan**, así que una figura partida en mosaico, o un esquema hecho de treinta
   líneas sueltas, vuelven a ser una sola figura;
2. se descartan cabeceras, pies, filetes, fondos de página y párrafos enmarcados;
3. se puntúa lo que queda (tamaño, si es dibujo, si lleva rótulo «Figura 3: …», dónde
   está) y se rasteriza la mejor **tal como se ve**, con su rótulo si lo lleva;
4. se recorta el blanco de alrededor y se tira lo que salga casi vacío;
5. cada figura lleva una huella visual **y su posición en la página**: así se
   reconoce el mobiliario (logotipos, membretes y el adorno de cabecera de una
   plantilla de transparencias, que lleva dentro el título de cada página y por
   eso nunca es idéntico), y la misma figura no se repite en dos diapositivas.

Los rótulos pegados a la figura («Nivel de Usuario», «Llamadas del Sistema») se
incluyen aunque sean texto suelto: una figura no debe cortar ninguna palabra por
la mitad. Un párrafo del cuerpo que esté al lado, en cambio, no se absorbe.

| | Sin PyMuPDF | Con PyMuPDF (`pip install pymupdf`) |
|---|---|---|
| Imagen incrustada | sí | sí |
| Esquema vectorial (GRAFCET, diagramas, gráficas de LaTeX) | **no** | **sí** |
| Figura en mosaico recompuesta | no | sí |
| Logotipo de cabecera descartado | no | sí |
| Rótulo «Figura N» incluido | no | sí |

Ajustes finos (resolución, tamaños mínimos, umbrales) en el bloque **1.4 bis** del
script. En modo `documento` el modelo además *entiende* las figuras y las explica en los
puntos, aunque no se extraigan.

### Ver y elegir las figuras

La puntuación acierta casi siempre, pero «casi» no basta cuando la que sobra es
la foto del pie y la que falta es el esquema de al lado. `--listar-figuras`
enseña todas las candidatas antes de convertir nada:

```
$ python pdf_a_pptx.py apuntes.pdf --listar-figuras

3 figura(s) en «apuntes.pdf»:

   Pág.  Tipo             Tamaño   Punt.  Rótulo
      1  vectorial       499×789   46.13  Figura 1: GRAFCET del ciclo de termofijado
      2  imagen          946×685   40.72  Figura 2: brazo de carga y prensa
      3  imagen          905×619   40.14  Figura 3: respuesta al escalón
```

Con `--exportar-figuras CARPETA` se guardan además como PNG, para mirarlas o
reutilizarlas. Descartar unas y elegir otras se hace en la **galería de la app
de escritorio**, que trabaja sobre el mismo catálogo; el motor lo recibe en
`Config.figuras_excluidas` y `Config.figuras_elegidas`, y una diapositiva
concreta puede llevar la suya en `Diapositiva.figura`. Las tres cosas se
identifican por la huella visual de la figura, no por su posición, así que
siguen valiendo si se vuelve a analizar el PDF.

## 4 ter. Qué revisa el script, y qué arregla solo

Un guion puede salir mal de formas que no dan error: el modelo se salta cuatro
páginas, o escribe una cifra que no está en el PDF. Antes de montar el .pptx se
hacen tres cosas.

**Repesca de las páginas perdidas.** Cuando una parte apreciable del PDF se ha
quedado sin ninguna diapositiva —más del 15 % de lo pedido, y al menos dos
páginas—, esas páginas se vuelven a pedir en tandas, solo ellas, y las
diapositivas que salen se insertan en su sitio por número de página:

```
2026-12-03 10:14:05 INFO  6 página(s) sin diapositiva (11-14, 19-20): las miro otra vez.
2026-12-03 10:14:28 INFO  Repesca 1/2 · páginas 11-14 · 3 diapositivas
```

Se desactiva con `--sin-repesca`. Saltarse una portada o un índice no cuenta
como página perdida.

**Contraste con el PDF.** Cada cifra y cada sigla del guion se busca en el texto
del PDF; solo se avisa de lo que no está en ninguna página:

```
⚠ Diapositiva 7 «Tiempos de transporte»: «42» no aparece en el PDF
⚠ Diapositiva 9 «Trazabilidad»: la sigla «SGA» no está en el documento
```

No quiere decir que esté mal —el modelo puede haber calculado un porcentaje
correcto—, pero son exactamente los sitios donde mirar. Se desactiva con
`--sin-verificar`. Las siglas se comparan contra el documento entero y sin
distinguir mayúsculas, para no llenar la pantalla de avisos inocuos.

**Avisos de forma.** Un solo bloque temático (la etiqueta de sección se repite
en todas las diapositivas y deja de informar) y notas del ponente vacías
habiéndolas pedido.

## 4 quater. Bloques temáticos decididos de antemano (`--bloques`)

El modelo decide lote a lote dónde empieza un tema, y en un documento largo eso
sale de dos maneras malas: diez bloques distintos, o uno solo repetido como
etiqueta en todas las diapositivas. Fijándolos antes, el problema desaparece de
raíz: el modelo reparte el contenido entre los que se le den y abre una sección
por cada uno, con el nombre tal cual.

La mejor fuente es el índice del propio PDF —los marcadores que enseña el lector—,
porque lo escribió quien hizo el documento:

```bash
$ python pdf_a_pptx.py apuntes.pdf --listar-bloques

3 bloque(s) en el índice de «apuntes.pdf»:

  pág.    1  Transporte neumático
  pág.    4  Transporte mecánico
  pág.    7  Trazabilidad y control

Para usarlos tal cual:
  --bloques "Transporte neumático | Transporte mecánico | Trazabilidad y control"
```

Solo se toman los marcadores de **primer nivel**: con los subapartados saldría
una sección cada dos diapositivas. Si el PDF no trae marcadores, se escriben a
mano separados por `|`.

Con las páginas de cada bloque, a cada lote se le dicen solo los que le tocan,
no la lista entera. Y al terminar, la revisión avisa de dos cosas que antes
pasaban desapercibidas: secciones con un título que no estaba en la lista, y
bloques que no han llegado a abrirse.

## 4 quinquies. Rehacer una diapositiva suelta (`--rehacer`)

Cuando una diapositiva no convence, repetir la conversión entera es caro y
cambia todo lo demás. `--rehacer` pide otra versión de esa sola, sobre un guion
ya generado:

```bash
python pdf_a_pptx.py apuntes.pdf --desde-guion apuntes.json --rehacer 7 --matiz concreta
```

Solo viaja la página de la que salió la diapositiva, no el documento entero, así
que cuesta una fracción de lo que costó generarla. El guion se reescribe en su
sitio, con esa diapositiva cambiada y el resto intacto.

`--matiz` admite una frase («que mencione la norma IEC») o uno de estos atajos:

| Atajo | Qué pide |
|---|---|
| `concreta` | Datos, cifras y casos del documento en vez de generalidades |
| `breve` | Menos puntos y más cortos; que se lea de un vistazo |
| `simple` | Más sencilla de entender, sin perder rigor |
| `profunda` | El porqué, las condiciones y los límites |
| `titular` | Otro titular, que afirme lo esencial |
| `dividir` | Lleva demasiado: quedarse con lo importante |

Al modelo se le dan la diapositiva actual entera y las de alrededor: sin eso, lo
que vuelve encaja mal con lo que tiene al lado o repite lo de la anterior. Lo
que se decidió a mano —su bloque, su página, si lleva figura y cuál— no lo
cambia el modelo.

## 4 sexies. Preguntas de repaso (`--preguntas`)

Tres o cuatro preguntas por bloque, generadas **del guion ya escrito**, no del
PDF. Es la diferencia que importa: así no sale una pregunta sobre algo que
estaba en el documento pero no se contó en clase.

```bash
python pdf_a_pptx.py apuntes.pdf --preguntas 3 --preguntas-destino ambos
```

Cada pregunta lleva cuatro opciones con una sola correcta, y las tres falsas han
de ser verosímiles —errores que de verdad se cometen—. Cuando algo se entiende
mejor razonándolo que eligiendo, el modelo deja la pregunta abierta, para
lanzarla en clase.

**La respuesta nunca va en la diapositiva**: va a las notas del ponente, que es
quien la lee. Proyectar la pregunta con la respuesta debajo no sirve de nada.

`--preguntas-destino` decide dónde acaban:

| Valor | Qué hace |
|---|---|
| `diapositivas` | Las añade al final del `.pptx`, tras un separador «Preguntas de repaso» |
| `documento` | Escribe un `.md` junto al `.pptx`, con los enunciados arriba y las respuestas al final |
| `ambos` | Las dos cosas |

El `.md` es Markdown corriente, listo para subir a isa.umh.es o a GitHub Pages
sin convertir nada.

Las preguntas se guardan también en el JSON del guion, así que sobreviven a
`--guion-salida` / `--desde-guion`.

## 4 septies. Historial de conversiones (`--historial`)

Una línea por conversión, en `historial.jsonl` junto a las plantillas. Al cabo
de un cuatrimestre lo que se quiere saber es sencillo:

```
$ python pdf_a_pptx.py --historial

4 conversión(es) anotadas en /Users/rafa/Programas/tmp/plantillas_pptx/historial.jsonl:

  Fecha            PDF                           Modelo               Diap.     Coste
  2026-12-04 09:58 TranspSCTR_Procesos.pdf       sonnet-5-5              18    0,17 $
  2026-12-03 18:22 GRAFCET_tema3.pdf             opus-5                  11    0,41 $
  2026-12-02 11:05 Moda_IA_sesion2.pdf           haiku-5-5               22   <0,01 $

Este mes (2026-12): 3 conversión(es), 0,59 $.
```

El fichero es *append-only* y de una línea por apunte a propósito: dos
conversiones a la vez no se pisan, y una línea a medio escribir se salta sin
perder el resto. Se guardan los 2.000 apuntes más recientes.

`--sin-historial` no anota esta conversión; `--borrar-historial` lo vacía. En la
app, **Archivo → Historial de conversiones…** (`Ctrl+Shift+H`).

## 4 octies. Poner tu propia figura, o recortarla (`--figura`)

La detección acierta casi siempre, pero hay dos casos que no puede resolver y
que son justamente los que más molestan: la figura que tienes en mejor calidad
por otro lado, y la que sale bien pero con medio pie de foto pegado.

**Tu propia imagen.** En el panel de repaso, «Usar una imagen mía…»; en consola,
por página:

```bash
python pdf_a_pptx.py apuntes.pdf --figura 7=diagramas/grafcet-rehecho.png
```

Se admiten PNG, JPEG, GIF, BMP y TIFF, hasta 25 MB. La imagen se normaliza a
PNG y se reduce si viene enorme, igual que las que salen del PDF: una foto de
6.000 píxeles de ancho engorda el `.pptx` varios megas sin verse mejor
proyectada. Lo que se guarda es la **ruta**, no la imagen: si cambias el fichero
y vuelves a montar, sale la versión nueva.

**Recortar a mano.** En el panel de repaso, «Recortar…», y se arrastra sobre la
figura. El recorte se guarda en proporciones de 0 a 1, no en píxeles, para que
siga valiendo si la figura se vuelve a extraer a otra resolución — que es
exactamente lo que pasa al reabrir un guion guardado.

Las dos cosas viajan en el JSON del guion (`figura_propia` y `recorte` de cada
diapositiva), así que se pueden escribir a mano y sobreviven a
`--guion-salida` / `--desde-guion`.

## 4 nonies. Un guion, varias salidas (`--guion-de-clase`, `--resumen`)

La conversión ya ha pagado lo caro —entender el PDF y redactar—; sacar de ahí
dos documentos más no cuesta ni una llamada. Son dos, con públicos distintos:

| Documento | Para quién | Qué lleva |
|---|---|---|
| `-guion-de-clase.md` | Quien expone | Las notas del ponente en primer plano, con la página del PDF de la que sale cada diapositiva |
| `-resumen.md` | Quien asistió | Lo expuesto, sin notas ni páginas, con el pie de autoría, listo para publicar |

```bash
python pdf_a_pptx.py apuntes.pdf --guion-de-clase --resumen
```

Los dos salen junto al `.pptx`. El resumen es Markdown corriente: se sube tal
cual a isa.umh.es o a GitHub Pages sin convertir nada. En la app, la fila
**Además** del apartado Contenido.

## 4 decies. Convertir una carpeta entera

Preparar una asignatura no es convertir un PDF, son diez. Si la entrada es una
carpeta, se convierten todos los que haya dentro, con los mismos parámetros:

```bash
python pdf_a_pptx.py ~/Asignaturas/ARP/apuntes --plantilla esmeralda-moderna
```

```
3 PDF por convertir en «apuntes»:

  · tema1.pdf
  · tema2.pdf
  · tema3.pdf

[1/3] tema1.pdf
   ✓ tema1.pptx · 18 diapositivas · 63 s
[2/3] tema2.pdf
   ⚠ tema2.pdf: No puedo leer «tema2.pdf»: Stream has ended unexpectedly
[3/3] tema3.pdf
   ✓ tema3.pptx · 14 diapositivas · 51 s

2 de 3 convertidos · 0,29 $ · 1 con problemas: tema2.pdf
```

**Un fichero que falla no para la cola**: se anota y se sigue. En una cola de
diez, pararse en el tercero sería lo peor que podría pasar. Al terminar se
listan los que quedaron fuera, y el código de salida es 1 si hubo alguno.

Solo se miran los PDF del primer nivel —una carpeta de asignatura suele tener
los apuntes arriba y los recursos debajo—; con `--recursivo` se baja también a
las subcarpetas. Se saltan los ocultos y los temporales (`~algo.pdf`).

Cada fichero lleva su propio contador, así que los costes no se mezclan, y cada
uno sale con su nombre. En la app, **Archivo → Convertir una carpeta…**
(`Ctrl+Shift+F`), que además enseña el estado de cada fichero y tiene un botón
para repetir solo los que fallaron.

## 4 undecies. Reanudar lo interrumpido, y no pagar dos veces lo mismo

Las llamadas son lo caro, y son deterministas respecto a lo que se les pide: el
mismo PDF con los mismos parámetros produce el mismo trabajo. Guardarlo arregla
dos cosas distintas con un solo mecanismo.

**Una conversión que se corta no tira lo ya pagado.** Cada lote se guarda en
cuanto el modelo lo devuelve. Si se cae la red en el lote 7 de 10, al repetir:

```
Caché: 6 de 10 lote(s) ya estaban hechos; esos no se vuelven a pedir.
→ lote 1/10 (págs. 1-4) · ya estaba hecho
```

**Repetir una conversión idéntica no cuesta nada.** Otra plantilla, otro nombre
de salida, otras figuras: nada de eso se le pide al modelo, así que la caché
sigue valiendo y la conversión sale a coste cero.

Lo que **sí** la invalida es cualquier cosa que cambie lo que se pide: el
modelo, el modo, el idioma, el público, el tono, las instrucciones adicionales, los bloques, las
páginas, el tamaño de lote, el tope de diapositivas, las preguntas… y el propio
PDF, que entra por su contenido y no por su nombre: renombrarlo no invalida
nada, editarlo sí.

La caché vive en `cache/` junto a las plantillas, guarda las 60 conversiones
más recientes y se vacía con `--limpiar-cache` o desde **Archivo → Vaciar la
caché…**. Para no usarla en una conversión concreta, `--sin-cache`.

## 4 duodecies. Modo lote: la mitad de precio (`--modo-lote`)

Convertir una asignatura entera no suele correr prisa. La Batch API cobra **la
mitad** a cambio de no responder al momento: se manda todo junto y se recoge
cuando esté, normalmente en menos de una hora (el tope son 24).

```bash
python pdf_a_pptx.py ~/Asignaturas/ARP/apuntes --modo-lote
```

### Por rondas, no todo de golpe

Los lotes de un mismo PDF **no son independientes**: a cada uno se le dicen los
títulos ya generados para que no repita. Mandarlos todos a la vez perdería ese
contexto y el guion saldría con ideas repetidas.

La solución es mandar **la ronda k = el lote k de cada PDF**:

```
Modo lote: 10 PDF · 4 ronda(s) de contenido más la de portadas · a mitad de precio.
→ ronda 1/4 · 10 petición(es) enviadas (msgbatch_01…)
   ronda 1/4: 7 listas, 3 en curso…
   10 de 10 respuesta(s) aprovechables
```

Con diez PDF de cuatro lotes son **cinco envíos** en vez de cincuenta llamadas,
y ninguno pierde el contexto de los suyos.

### Lo que cambia

- **No se repescan** las páginas que se queden sin diapositiva: haría falta otra
  ronda por PDF y la espera se dispararía. El aviso sigue saliendo.
- Una petición que falle no se lleva la ronda: se avisa y lo que dependiera de
  ella queda incompleto.
- La caché funciona igual: lo ya generado no se vuelve a enviar.
- Cancelar cancela el envío en la API, no solo en local.

En la app, la casilla **«Enviar por lotes»** de la ventana de convertir una
carpeta.

## 4 terdecies. Editor de plantillas

Cambiar el azul de una plantilla obligaba a abrir su JSON, acertar con el nombre
de la clave y volver a convertir para ver el resultado. **Plantillas → Editar la
plantilla elegida…** (`Ctrl+Shift+E`) lo hace con la miniatura actualizándose en
vivo: once colores con su selector, las dos tipografías, los diez tamaños de
letra, los interruptores de estilo, las viñetas y el pie.

**El contraste se mide mientras editas.** Cada pareja de colores que acaba junta
—el cuerpo sobre el fondo, el texto sobre los separadores, el remate dentro de su
banda— se compara con el mínimo de la WCAG (4,5:1) y lo que no llega se avisa con
su cifra:

```
3 combinación(es) por debajo de 4.5:1
  · el cuerpo sobre el fondo: 1.6:1
  · el cuerpo dentro de una tarjeta: 1.5:1
Se ve bien en la pantalla del portátil y mal proyectado en un aula con luz.
```

Las plantillas **incorporadas no se sobrescriben**: editarlas y guardarlas con
otro nombre crea una tuya. Las que has hecho tú sí se sustituyen, preguntando
antes.

## 5. Cómo funciona por dentro

1. **Análisis del PDF.** Páginas, tamaño y texto extraíble (muestreando 10 páginas, no el
   documento entero). Si hay menos de ~180 caracteres por página se considera escaneado.
2. **Elección del modo.** `auto` manda el PDF nativo si es corto y rico en figuras, y solo
   el texto si es largo; en un escaneado fuerza el modo nativo aunque se pida `texto`.
3. **Lotes.** Las páginas se procesan de `--paginas-por-lote` en `--paginas-por-lote`. Cada
   llamada recibe los títulos ya generados, para que la presentación no se repita ni pierda
   el hilo, y un cupo de diapositivas proporcional al total pedido.
4. **Salida estructurada.** Se usa `output_config.format` con un esquema JSON, de modo que
   la respuesta es JSON válido por construcción (no hay que «rescatarlo» de un bloque de
   texto). El prompt del sistema va marcado para caché, aunque es corto y la API solo
   cachea a partir de un mínimo de tokens: no cuentes con un ahorro apreciable.
5. **Marco.** Al final, una llamada más genera portada, índice y cierre viendo ya todos los
   títulos: el índice agrupa bloques en lugar de copiar la lista de diapositivas.
6. **Montaje.** Cada diapositiva se dibuja sobre el diseño en blanco, con posiciones y
   tamaños calculados: el resultado no depende de la plantilla de PowerPoint. El cuerpo
   ajusta el tamaño de letra al volumen de texto y las diapositivas con más de 6 puntos se
   parten en dos («(cont.)»).

### Casos límite que están contemplados

| Situación | Qué hace |
|---|---|
| PDF de cientos de páginas | Lotes + `--max-diapositivas`; avisa al recortar |
| PDF escaneado o sin texto | Fuerza el modo nativo (el modelo lo lee como imagen) |
| PDF protegido | Lo intenta sin contraseña y, si no, pide `--contrasena` |
| Página rota o ilegible | La salta y sigue, con aviso en `--verbose` |
| Lote demasiado pesado (>28 MB) | Reenvía ese lote como texto y avisa |
| 429, 500, 502, 503, 529, caída de red | Hasta 4 reintentos con espera creciente y *jitter*; respeta `retry-after` |
| Clave inválida, modelo inexistente, sin saldo | **No** reintenta: mensaje concreto y salida con código 1 |
| Respuesta truncada (`max_tokens`) | Repite duplicando el tope hasta 64.000 |
| Rechazo del modelo (`refusal`) | Lo dice y para |
| Modelo que no admite `effort` | Lo detecta, lo quita y repite |
| `.pptx` abierto en PowerPoint | Mensaje pidiendo que lo cierres, sin traza |
| El fichero de salida ya existe | Escribe `nombre-1.pptx` en vez de machacarlo |

---

## 6. Personalizar el resultado

Lo visual va en la plantilla (sección 4). En el bloque de configuración del script quedan:

- **Autoría del pie** (`AUTORIA`): nombre, departamento, correo y la leyenda
  «Generado con IA · Revisado por el autor», que aparece en la portada y en el cierre.
- **Carpetas** (`DIR_PLANTILLAS`, `DIR_SALIDAS`).
- **Plantilla incorporada** (`PLANTILLA_BASE`): el diseño que se usa cuando no se indica
  ninguna, y la base sobre la que se funden las demás: una plantilla solo necesita incluir
  las claves que cambia.
- **Instrucciones al modelo** (`prompt_sistema`): las diez reglas de redacción. Es la
  palanca más potente: cambiar ahí «máximo 6 puntos» o el criterio de los títulos afecta a
  todas las presentaciones.
- **Tipos de diapositiva**: `seccion`, `contenido`, `dos_columnas` y `cita`. Para añadir uno
  nuevo hay que tocar tres sitios: el `enum` del esquema, la regla 7 del prompt y un método
  en `ConstructorPptx`.

---

## 7. Limitaciones

- **Revisa siempre el resultado.** Lo redacta un modelo de lenguaje: acierta mucho, pero los
  errores molestos son los silenciosos (una cifra mal copiada, un matiz invertido). Por eso
  el pie dice «Revisado por el autor»: esa parte la pones tú.
- `--figuras` necesita **PyMuPDF** (`pip install pymupdf`) para reconocer las figuras
  **vectoriales** (esquemas, GRAFCET, gráficas de LaTeX). Sin él solo se recuperan
  imágenes de mapa de bits, que en un apunte técnico suelen ser las menos.
- Las **tablas** del PDF se resumen como texto; no se reconstruyen como tablas de PowerPoint.
- El coste depende del PDF y del modelo: el modo `documento` consume bastantes más tokens que
  el modo `texto`. Al terminar se muestran los tokens de la sesión; para pasarlos a euros,
  mira el precio por millón de tokens de tu modelo.

## 8. Estado de verificación

Probado de punta a punta con un cliente de API simulado (sin llamadas reales): conversión
completa por lotes, modo texto y modo documento, rango de páginas, PDF escaneado, reintentos
ante 429/529, respuesta truncada, rechazo del modelo, falta de clave, argumentos inválidos,
reconstrucción desde el guion JSON, comportamiento de los parámetros de muestreo según la
generación del modelo, carga y validación de plantillas, `--crear-plantilla` (incluida la
ida y vuelta: generar con una plantilla, deducirla del resultado y volver a generar) y la
resolución de la carpeta de salidas. Las diapositivas resultantes se revisaron
convirtiéndolas a PDF.
**Pruébalo con tu clave y un PDF tuyo antes de usarlo en clase.**

---

Rafael Puerto · Departamento de Ingeniería de Sistemas y Automática, UMH · r.puerto@umh.es
*Generado con IA · Revisado por el autor*
