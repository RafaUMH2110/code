# PDF2PPTXMulti · Cómo se consulta cada proveedor

Rafael Puerto · Departamento de Ingeniería de Sistemas y Automática · Universidad Miguel Hernández de Elche · <r.puerto@umh.es>
*Generado con IA · Revisado por el autor*

Datos recogidos de la documentación de cada proveedor el **10-12-2026**. Los modelos, los precios y
los parámetros cambian a menudo: ante una duda manda la página del proveedor (enlaces al final).

> **Estado de la verificación.** Las peticiones se han comprobado con los SDK oficiales
> (`openai` 3.66, `google-genai` 3.9) contra un **servidor local que imita las API**
> (`pruebas/probar_proveedores.py`). Eso confirma qué se envía y cómo se interpretan respuestas,
> errores y lotes, pero **no se ha hecho ninguna llamada real** a OpenAI ni a Google.

## 1. Las tres formas de preguntar

El motor construye el mismo contenido para todos (el PDF o su texto, las imágenes, las
instrucciones y un esquema JSON) y un *adaptador* por proveedor lo traduce
(`app-macos/motor/proveedor_*.py`).

| | Anthropic | OpenAI | Google |
|---|---|---|---|
| API de una llamada | Messages (`messages.create`) | Responses (`responses.create`) | Interactions (`interactions.create`) |
| Prompt de sistema | `system` | mensaje `developer` en `input` | `system_instruction` |
| PDF | bloque `document` en base64 | `input_file` con una *data-URL* en base64 | bloque `document` en base64 |
| Respuesta JSON con esquema | `output_config.format` | `text.format` (`json_schema`, `strict`) | `response_format` (`application/json` + `schema`) |
| Esfuerzo / razonamiento | `output_config.effort` | `reasoning.effort` | `generation_config.thinking_level` |
| Tope de salida | `max_tokens` | `max_output_tokens` | `generation_config.max_output_tokens` (máx. 65 536) |
| Caché del prompt | marcada en el prompt de sistema | explícita, solo el prompt de sistema | automática |
| Guardado en el proveedor | — | `store: false` | `store: false` |
| Lotes (mitad de precio) | Message Batches | fichero JSONL + `batches.create` | fichero JSONL en formato `generateContent` |

Detalles que condicionan el diseño:

- **OpenAI** guardaría cada respuesta en la cuenta si no se le dice `store: false`. Y escribiría en
  caché la petición entera (la escritura se cobra más cara que la entrada) aunque cada lote lleva
  páginas distintas; por eso la caché va en modo explícito.
- **Google** tiene dos API. La recomendada, Interactions, no admite lotes, así que el modo lote usa
  el formato antiguo `generateContent`, con los nombres de parámetro y los valores distintos
  (`thinking_config.thinking_level` en mayúsculas, `media_resolution`).
- En lote, OpenAI y Google necesitan **subir un fichero** con las peticiones (el PDF va dentro).
  La app borra lo que ha subido al recoger los resultados; **si cancelas o cierras antes, esos
  ficheros pueden quedarse en tu cuenta** y conviene borrarlos desde la consola del proveedor.
- Ninguno de los modelos GPT-6 ni Gemini 4 de la lista admite `temperature` o `top_p`: no se envían.

## 2. Parámetros que puedes configurar

| En la ventana (Modelo) | Línea de órdenes | Anthropic | OpenAI | Google |
|---|---|:---:|:---:|:---:|
| Proveedor | (lo deduce de `--modelo`) | ✓ | ✓ | ✓ |
| Modelo | `--modelo` | ✓ | ✓ | ✓ |
| Esfuerzo | `--effort` | ✓ | ✓ | ✓ |
| Máx. tokens | `--max-tokens` | ✓ | ✓ | ✓ |
| Detalle del PDF | `--detalle-pdf auto\|low\|medium\|high` | — | `auto`, `low`, `high` | `auto`, `low`, `medium`, `high` |
| Verbosidad | `--verbosidad auto\|low\|medium\|high` | — | ✓ | — |
| Servicio | `--servicio estandar\|flex` | — | solo algunos modelos | ✓ |
| Modo Pro | `--modo-pro` | — | ✓ | — |
| Modo lote (al convertir carpetas) | `--modo-lote` | ✓ | ✓ | ✓ |

En la ventana, las filas que no sirven para el modelo elegido no aparecen. Los cuatro parámetros
propios están en **Modelo → Avanzado**.

- **Detalle del PDF.** Cuánta resolución usa el modelo para mirar las páginas. `auto` no envía nada;
  en OpenAI, con GPT-5.6 y posteriores, `auto` equivale a `high`, así que `low` es la forma de
  gastar menos en PDF de solo texto.
- **Verbosidad.** Cuánto se extiende al redactar.
- **Flex.** La mitad de precio a cambio de latencia y de posibles rechazos por saturación (la app
  reintenta). Se espera hasta 15 minutos por llamada (lo mismo con cualquier modelo de Google).
- **Modo Pro** (OpenAI). Razona más; se cobra al precio normal por token, pero gasta bastantes más.
- Si un modelo rechaza un parámetro opcional, la app lo avisa en el registro, lo quita y repite.

### Niveles de esfuerzo

| Modelo | Niveles | Si no eliges otro |
|---|---|---|
| Claude (todos) | low, medium, high, xhigh, max | high |
| gpt-6.2-astra, gpt-6.2-sol | low, medium, high, xhigh, max | medium |
| gpt-6.1-terra, gpt-6-luna | none, low, medium, high, xhigh, max | medium |
| gemini-4-carbon | low, medium, high | medium |
| gemini-4-neon, gemini-4-hydrogen | low, medium, high, xhigh | high |
| gemini-3.5-flash-lite | minimal, low, medium, high | low |

Si pides un nivel que el modelo no tiene, se usa el más cercano y se avisa. En la línea de órdenes,
`--effort auto` (lo normal) elige uno según el modelo y `--effort modelo` no envía nada.

## 3. Modelos de OpenAI y Google en la lista

Precios en dólares por millón de tokens (entrada / salida / entrada leída de caché).

| Modelo | Entrada | Salida | Caché | Flex |
|---|---:|---:|---:|:---:|
| gpt-6.2-astra | 8,00 | 40,00 | 0,40 | — |
| gpt-6.2-sol | 2,00 | 10,00 | 0,10 | — |
| gpt-6.1-terra | 1,00 | 5,00 | 0,05 | ✓ |
| gpt-6-luna | 0,10 | 0,50 | 0,01 | ✓ |
| gemini-4-carbon | 4,00 | 20,00 | 0,20 | ✓ |
| gemini-4-neon | 3,00 | 15,00 | 0,15 | ✓ |
| gemini-4-hydrogen | 1,50 | 7,50 | 0,075 | ✓ |
| gemini-3.5-flash-lite | 0,30 | 2,50 | 0,03 | ✓ |

Puedes escribir a mano cualquier otro identificador (`gpt-…`, `o3…`, `gemini-…`); se usará sin
previsión de coste. `python pdf_a_pptx.py --listar-modelos` muestra la tabla.

**La previsión de coste es más orientativa con OpenAI y Google:** usa la misma estimación de tokens
por página que con Claude y no puede saber cuánto razonará el modelo (el razonamiento se cobra como
salida). El coste que se muestra **al terminar** sí sale de los tokens que devuelve cada API.

## 4. Claves y privacidad

| Proveedor | Variable | Se consigue en |
|---|---|---|
| Anthropic | `ANTHROPIC_API_KEY` | console.anthropic.com |
| OpenAI | `OPENAI_API_KEY` | platform.openai.com/api-keys |
| Google | `GEMINI_API_KEY` (o `GOOGLE_API_KEY`) | aistudio.google.com |

- Se guardan en el Llavero del sistema, en el entorno o en un `.env`; nunca en las preferencias.
- Al elegir un proveedor, **el contenido del PDF se envía a ese proveedor**. Con material que no
  deba salir (datos de alumnado, trabajos sin publicar), revisa antes sus condiciones.
- Google distingue entre cuota gratuita y de pago. Según sus condiciones (consultadas en su archivo,
  versiones de 2025), en el Espacio Económico Europeo el tratamiento de datos «de pago» se aplica a
  todo, pero **si ofreces una aplicación a terceros en el EEE solo puedes usar servicios de pago**.
  Confírmalo en la versión vigente antes de repartir la app al alumnado.

## 5. Fuentes

- OpenAI: [entradas de fichero y PDF](https://developers.openai.com/api/docs/guides/file-inputs),
  [referencia de Responses](https://developers.openai.com/api/docs/api-reference/responses)
- Google: [Interactions API](https://ai.google.dev/gemini-api/docs/interactions/interactions-overview),
  [razonamiento](https://ai.google.dev/gemini-api/docs/interactions/thinking.md.txt),
  [documentos](https://ai.google.dev/gemini-api/docs/document-processing.md.txt),
  [Batch API](https://ai.google.dev/gemini-api/docs/batch-api.md.txt),
  [condiciones](https://ai.google.dev/gemini-api/terms)
