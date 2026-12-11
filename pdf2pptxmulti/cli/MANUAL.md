# Manual de uso · pdf2pptxmulti

Manual del script `pdf_a_pptx.py`, que convierte un PDF en una presentación de PowerPoint
usando la API de Anthropic, OpenAI o Google. Pensado para trabajar desde VS Code en macOS, Windows o Linux.

El [README](README.md) es la referencia breve; este manual explica el día a día.

## Índice

1. Qué hace y qué obtienes
2. Requisitos
3. Instalación paso a paso
4. La primera conversión
5. Las tres formas de lanzarlo desde VS Code
6. El flujo recomendado: guion primero, diapositivas después
7. Cómo lee el PDF: documento, texto o auto
8. Qué modelo y qué esfuerzo elegir
8 bis. Varias claves de API
9. Ajustar el contenido de la presentación
9 bis. Llevar las figuras del PDF, verlas y elegirlas
9 ter. Decidir los bloques temáticos antes de generar
9 quater. Código, tablas y reparto del contenido
9 quinquies. PDF que viene de un PowerPoint (`--desde-pptx`)
10. Los cinco tipos de diapositiva
11. Editar el guion a mano
11 bis. Rehacer una diapositiva que no convence
11 ter. Preguntas de repaso
11 quater. Tu propia figura, y recortarla
11 quinquies. Un guion, varias salidas
11 sexies. Convertir una asignatura entera
11 septies. Modo lote: la mitad de precio
12. Plantillas de diseño
13. Crear una plantilla a partir de una presentación tuya
13 bis. Editar una plantilla con la vista previa
14. Personalizar lo que no está en la plantilla
15. Coste y consumo de tokens
15 bis. Lo que el script repasa solo: páginas perdidas y cifras
15 ter. El historial: qué convertí y cuánto llevo este mes
15 quater. La caché: reanudar lo cortado y no pagar dos veces
16. Qué revisar siempre antes de usar la presentación
17. Problemas frecuentes
18. Limitaciones conocidas
19. Referencia rápida

---

## 1. Qué hace y qué obtienes

Le das un PDF —unos apuntes, un artículo, una memoria, un manual— y obtienes un fichero
`.pptx` terminado: portada, índice, separadores de bloque, diapositivas de contenido,
comparaciones a dos columnas, citas destacadas, notas del ponente y diapositiva de cierre.

No es un conversor página a página. El modelo **lee el documento y decide qué merece una
diapositiva**: descarta portadas, índices, bibliografía y cabeceras repetidas, agrupa lo que
va junto y redacta titulares que afirman algo en lugar de poner una palabra suelta.

Lo que el script hace además de llamar al modelo:

| | |
|---|---|
| **Divide el trabajo** | Procesa el PDF por lotes de páginas y mantiene el hilo entre ellos |
| **Garantiza el formato** | La respuesta del modelo va validada contra un esquema JSON, así que nunca llega «rota» |
| **Reintenta cuando toca** | Errores pasajeros de la API y respuestas cortadas; no reintenta una clave inválida |
| **Cuida la maqueta** | Ajusta el tamaño de letra al texto, parte las diapositivas con demasiados puntos y alinea las líneas largas |
| **Pone tu autoría** | Nombre, departamento, correo y la leyenda «Generado con IA · Revisado por el autor» |
| **No machaca nada** | Si el `.pptx` ya existe, escribe `nombre-1.pptx` |

---

## 2. Requisitos

**Una clave de API** del proveedor del modelo que vayas a usar: Anthropic
([console.anthropic.com](https://console.anthropic.com)), OpenAI
([platform.openai.com/api-keys](https://platform.openai.com/api-keys)) o Google
([aistudio.google.com](https://aistudio.google.com)). La API se paga aparte: las suscripciones
de chat (Claude, ChatGPT, Gemini) no la incluyen. Cómo se consulta cada una y qué parámetros
admite: [`PROVEEDORES.md`](../PROVEEDORES.md).

**Python 3.11 o posterior** y VS Code con las extensiones *Python* y *Python Debugger*.

Orden de magnitud del coste: convertir unos apuntes de 20 páginas cuesta céntimos; ver la
sección 28 para calcularlo con precisión.

---

## 3. Instalación paso a paso

Abre **la carpeta `pdf2pptxmulti/cli/`** como carpeta raíz en VS Code (*Archivo → Abrir carpeta…*).
Es importante abrir esa carpeta y no el repositorio entero: así se aplican su `.vscode/` y
su entorno virtual.

En la terminal integrada (*Terminal → Nueva terminal*):

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Después copia `.env.example` a `.env` y pega dentro las claves que tengas:

```
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-proj-...
GEMINI_API_KEY=AIza...
```

El `.env` está excluido por `.gitignore`: nunca se sube al repositorio. Si prefieres no usar
`.env`, define esas variables de entorno en tu sistema; el script busca en
los dos sitios.

Comprueba que todo está en su sitio:

```bash
python pdf_a_pptx.py --listar-modelos
```

Para saber si una clave funciona: `python pdf_a_pptx.py --modelo <modelo> --comprobar-clave`.

---

## 4. La primera conversión

```bash
python pdf_a_pptx.py apunte.pdf
```

Verás algo así (cifras de ejemplo):

```
PDF: 18 páginas, 2.4 MB, ~1850 caracteres por página
Convirtiendo «apunte.pdf»: 18 páginas en 2 lote(s), modo «documento», modelo claude-sonnet-5-5.
→ lote 1/2 (págs. 1-12)
   9 diapositiva(s)
→ lote 2/2 (págs. 13-18)
   6 diapositiva(s)
→ portada, índice y cierre

✓ apunte.pptx · 19 diapositivas · 74 s
  3 llamada(s) · entrada 48.200 · salida 9.400 · caché escrita 1.100 · leída 2.200
  Revisa el resultado antes de usarlo: lo ha redactado un modelo de lenguaje.
```

La primera línea dice cómo ha interpretado el PDF; la segunda, cómo lo va a procesar. Si
algo no cuadra (por ejemplo, dice «parece escaneado» y no lo es), ahí lo ves antes de gastar
nada más.

---

## 5. Las tres formas de lanzarlo desde VS Code

| Forma | Cómo | Cuándo |
|---|---|---|
| **F5, preguntando** | *Ejecutar y depurar* → **1 · PDF → PPTX (preguntar por consola)** | La más cómoda: pregunta ruta, modelo, esfuerzo, modo y nº de diapositivas |
| **F5 con diálogos** | Configuración **3** | Cuadros nativos de VS Code: ruta, modelo, esfuerzo y nº de diapositivas |
| **Tarea** | *Terminal → Ejecutar tarea…* → `PDF → PPTX` | Convertir sin arrancar el depurador; mismos diálogos más el modo de lectura |

La configuración **2** convierte el PDF que tengas abierto en el editor, sin preguntar nada.
Las configuraciones **4** y **5** son las dos fases de la sección siguiente (la 4 solo pide la
ruta), y la **6** lista los modelos. Hay además una tarea **PDF → PPTX (con figuras del PDF)**
y otra para instalar las dependencias.

En el modo que pregunta por consola puedes **arrastrar el PDF desde el Finder o el
Explorador a la terminal** para pegar su ruta sin escribirla.

---

## 6. El flujo recomendado: guion primero, diapositivas después

Para un PDF que importa, conviene separar las dos cosas que hace el script:

```bash
python pdf_a_pptx.py apunte.pdf --guion-salida guion.json   # 1) cuesta tokens
# ... abres guion.json, lo revisas y lo corriges ...
python pdf_a_pptx.py --desde-guion guion.json -o tema3.pptx # 2) gratis e instantáneo
```

La segunda orden **no llama a la API**: monta el `.pptx` con lo que diga el JSON. Puedes
repetirla tantas veces como quieras mientras ajustas títulos, reordenas diapositivas o
cambias el color con `--color`.

Es la forma barata de iterar: corregir una cifra en el JSON cuesta cero; volver a generar
la presentación entera, no.

---

## 7. Cómo lee el PDF: documento, texto o auto

| Modo | Qué hace | Cuándo usarlo |
|---|---|---|
| `documento` | Envía el PDF al modelo, que **ve también las figuras, esquemas y tablas** | PDF con gráficas o diagramas, escaneados, documentos cortos |
| `texto` | Extrae el texto en local y envía solo eso | PDF largos y puramente textuales; cuesta bastante menos |
| `auto` | Documento si el PDF es corto o tiene poco texto extraíble; texto si es largo | Por defecto |

Con `--modo auto` el script decide y lo dice en pantalla. Dos reglas que conviene conocer:

- Si detecta **menos de 180 caracteres por página** da el PDF por escaneado y usa el modo
  `documento` **aunque hayas pedido `texto`**, porque de un escaneado no se extrae nada.
- Si un lote pesa más de 28 MB al enviarlo, reenvía ese lote como texto y avisa. Para que el
  modelo vea las figuras en un PDF pesado, baja `--paginas-por-lote`.

> En modo `texto` el modelo no ve las figuras, pero tampoco las ignora del todo: si el pie
> de figura está en el texto, lo aprovecha. Aun así, para apuntes con gráficas el modo
> `documento` da un resultado claramente mejor.

---

## 8. Qué modelo y qué esfuerzo elegir

```bash
python pdf_a_pptx.py --listar-modelos
```

Muestra el catálogo del script y, debajo, **los modelos reales de tu cuenta** consultados a
la API: los identificadores cambian cada pocos meses, así que esa segunda lista es la que
manda.

| Modelo | Para qué |
|---|---|
| `claude-opus-5-5` | PDF densos, con mucha figura o lógica delicada |
| `claude-opus-5` | Muy capaz; buen criterio al sintetizar |
| `claude-sonnet-5-5` | **Por defecto**; suficiente para apuntes y artículos |
| `claude-sonnet-5` | El anterior por defecto |
| `claude-haiku-5-5` | El más rápido y económico; documentos sencillos |
| `gpt-6.2-astra`, `gpt-6.2-sol`, `gpt-6.1-terra`, `gpt-6-luna` | OpenAI, de más capaz a más económico |
| `gemini-4-carbon`, `gemini-4-neon`, `gemini-4-hydrogen`, `gemini-3.5-flash-lite` | Google, de más capaz a más económico |

**El esfuerzo (`--effort`)** es el control de cuánto piensa el modelo antes de responder:
de `none` o `minimal` a `max`, según el modelo (por defecto `auto`, que elige el recomendado).
Con OpenAI y Google hay además `--detalle-pdf`, `--servicio flex`, `--verbosidad` y `--modo-pro`
(ver [`PROVEEDORES.md`](../PROVEEDORES.md)). Más esfuerzo significa mejor síntesis
y mejores titulares, a cambio de más tiempo y más tokens.

En la práctica: empieza con el modelo por defecto y `auto`. Si la presentación sale plana o
mal agrupada, sube de modelo antes que de esfuerzo.

> **Nota sobre `temperature`.** En los modelos de la generación 5.x la API eliminó
> `temperature`, `top_p` y `top_k`; `--effort` es lo que los sustituye. Si usas un modelo
> antiguo (`claude-3-5-sonnet-20241022`, `claude-opus-4-5`…) y rellenas `PARAMETROS_LEGADO`
> en la cabecera del script, sí se envían. Con un modelo 5.x se ignoran y el script lo avisa.

---

## 9. Varias claves de API

Se puede tener más de una cuenta a mano y decidir cuál paga cada conversión,
sin cambiar variables de entorno ni editar ficheros. En el `.zshrc`:

```bash
export ANTHROPIC_API_KEY=sk-ant-…            # la de siempre
export ANTHROPIC_API_KEY_UMH=sk-ant-…        # la del departamento
export ANTHROPIC_PERSONAL_API_KEY=sk-ant-…   # la tuya
```

| Orden | Qué hace |
|---|---|
| `--listar-claves` | Enumera las que hay, con su nombre y su origen |
| `--clave UMH` | Usa esa para esta conversión |
| `--clave UMH --comprobar-clave` | Pregunta a la API si sirve. No gasta tokens |

Se reconocen las variables que se llamen `ANTHROPIC_API_KEY` o alguna variante
(`ANTHROPIC_API_KEY_UMH`, `ANTHROPIC_PERSONAL_API_KEY`…) y las de un `.env`
junto al script. Con OpenAI y Google es igual (`OPENAI_API_KEY…`, `GEMINI_API_KEY…`):
`--clave` elige entre las del proveedor del `--modelo`. El nombre que se pasa a `--clave` puede ser el completo, un
sufijo (`UMH`) o un trozo (`personal`); si no coincide con ninguna, el error
enumera las que hay.

Sin `--clave` se usa la variable principal del proveedor, de modo que si solo tienes una no
notarás ninguna diferencia. Cuando hay varias, el informe de la conversión
anota cuál se ha usado, para que luego cuadren las facturas.

> Las claves no se escriben enteras en ningún sitio: ni en pantalla, ni en el
> registro, ni en la orden que copia la app. Se identifican solo por su nombre.

En la app de escritorio esto mismo es un desplegable «Clave» en el grupo
*Modelo* —que solo aparece si hay más de una— con un botón **Probar** al lado,
y en *Preferencias → Clave de API* se pueden guardar varias en el llavero de
macOS, cada una con su nombre.

---

## 10. Ajustar el contenido de la presentación

```bash
python pdf_a_pptx.py apunte.pdf \
  --max-diapositivas 15 \
  --publico "alumnos de primero, sin base previa" \
  --tono "divulgativo, con ejemplos cotidianos" \
  --paginas 8-30
```

| Opción | Efecto |
|---|---|
| `--max-diapositivas` | Orientativo: reparte un cupo entre los lotes. No se recorta nada |
| `--publico` | Cambia el nivel de detalle y el vocabulario |
| `--tono` | Cambia cómo se redacta |
| `--idioma` | Idioma de la presentación (el script sigue hablándote en español) |
| `--paginas 8-30` | Convierte solo ese tramo: útil para saltarse portada y bibliografía |
| `--sin-notas` | No genera notas del ponente |
| `--sin-indice` / `--sin-cierre` | Quitan esas diapositivas |
| `--figuras` | Lleva a cada diapositiva la mejor figura de su página de origen |
| `--figuras-vectoriales` | Como `--figuras`, y además mete los esquemas vectoriales como SVG (ver §11) |

`--publico` es más efectivo de lo que parece: «alumnado de máster» y «alumnos de primero, sin
base previa» producen presentaciones distintas del mismo PDF.

Dos avisos sobre `--max-diapositivas`: es **orientativo**, y se reparte entre los lotes. Si el
modelo se pasa de su cupo no se descarta nada, y las continuaciones de código y tablas y las
figuras sin sitio se añaden aparte; al terminar se avisa de cuántas salen de más.

---

## 11. Llevar las figuras del PDF (`--figuras`)

Con `--figuras`, cada diapositiva busca una figura en **su** página de origen y la coloca
al lado del texto o debajo, según como salga más grande. Lo difícil no es extraerla, sino acertar con cuál: en unos
apuntes técnicos los esquemas (GRAFCET, diagramas de bloques, gráficas) son **dibujo
vectorial**, sin ninguna imagen dentro del PDF, y las imágenes que sí hay suelen ser el
logotipo de la cabecera o un trozo de una figura partida en mosaico.

Por eso no se buscan imágenes, sino regiones con contenido gráfico:

1. **Se localizan** los rásteres y los trazos vectoriales de la página, y se fusionan los
   que se tocan. Así un mosaico de cuatro trozos vuelve a ser una gráfica, y un GRAFCET
   de treinta líneas sueltas, un esquema.
2. **Se descarta el ruido**: cabeceras y pies, filetes, fondos de página y, sobre todo,
   los párrafos enmarcados (mucho texto y cuatro trazos: eso es un cuadro de aviso, no
   una figura).
3. **Se puntúa** lo que queda —tamaño, si es dibujo o foto, si lleva rótulo «Figura 3: …»,
   dónde está en la página— y se elige la mejor.
   Si **varias diapositivas salen de la misma página**, se reparten las mejores de arriba abajo,
   en el orden en que las cuenta el texto (clase A antes que clase B).
4. **Se obtiene la imagen.** Si la figura es una sola imagen incrustada, sin nada dibujado ni
   escrito encima o al lado, se llevan **sus píxeles originales** (el JPEG tal cual, o PNG con su
   transparencia); en ese caso el rótulo «Figura N» no va dentro de la imagen. En los demás casos
   (esquemas, mosaicos, etiquetas, imágenes giradas o recortadas) se re-dibuja la región con la
   resolución que pide su tamaño en la diapositiva (unos 300 ppp; entre 200 y 600 ppp sobre la
   página, y como mucho 1.800 px de ancho), se recorta el blanco y se descarta lo casi vacío.
5. **Se firma** cada figura con una huella visual. Con ella se reconoce el logotipo que
   aparece en todas las páginas (y no se lleva). Para no repetir la misma figura en dos
   diapositivas se compara además punto a punto, de modo que dos ecuaciones que solo cambian
   en una letra cuentan como distintas: la segunda diapositiva recibe la siguiente mejor, o ninguna.

Sobre una plantilla de fondo oscuro, las figuras transparentes se ponen sobre blanco.

La figura se coloca en una columna cuyo ancho depende de su forma: a una figura vertical
la limita el alto, así que una columna ancha solo le dejaría aire a los lados y ese ancho
se lo queda el texto; con una apaisada es al revés.

> **PyMuPDF es la diferencia.** Sin él (`pip install pymupdf`) solo se recuperan imágenes
> de mapa de bits, que en un apunte técnico suelen ser las menos: los esquemas vectoriales,
> el mosaico y el filtro de logotipos necesitan PyMuPDF. El script avisa una vez si falta.

Los umbrales (resolución, tamaño mínimo, cuánta tinta hace falta…) están en el bloque
**1.4 bis** del script, por si algún PDF tuyo necesita mano.

### Esquemas vectoriales como SVG (`--figuras-vectoriales`)

Una figura dibujada con trazos (GRAFCET, diagramas de bloques, gráficas) se coloca como
imagen de mapa de bits: se ve bien, pero se pixela al ampliarla y no se edita. Con
`--figuras-vectoriales` el script mete además un **SVG** de esa misma región (texto
convertido en trazos, solo lo que cae dentro del recuadro, unos 20 KB por figura; también
para las ecuaciones) y deja el
PNG como alternativa para Keynote, Google Slides y versiones antiguas de PowerPoint. En
PowerPoint 2016 o posterior el SVG se amplía sin perder nitidez y, con *Convertir en forma*,
se edita. Necesita PyMuPDF; sin él todo va como PNG y no hay error. Las figuras recortadas
o sustituidas a mano van solo como PNG, y con `--figuras-hueco` no se usa.

**Qué significa la puntuación.** Es una nota que calcula el programa para decidir qué figura
usar cuando una página tiene varias. No mide la calidad de la imagen ni la juzga el modelo.

| Criterio | Puntos |
|---|---|
| Tamaño: porcentaje de la página que ocupa | de 0 a 100 |
| Tiene rótulo («Figura 5.2…») | +18 |
| Es un esquema vectorial, o mixto | +12 |
| Está centrada en la página | +6 |
| Es una ecuación | −4 |
| Es una tira muy alargada, casi siempre un adorno (no se aplica a ecuaciones) | −15 |

Un esquema vectorial centrado y con rótulo que ocupa el 20 % de la página suma
20 + 12 + 18 + 6 = 56.

- Solo sirve para comparar: no hay un mínimo que signifique «mala», y una puntuación baja no
  descarta la figura.
- Las ecuaciones van siempre detrás de las demás figuras de su página.
- Lo que elijas o descartes a mano manda sobre la puntuación.
- Si varias diapositivas salen de la misma página, se reparten las mejores en orden de lectura.
- Sin PyMuPDF la puntuación es el número de píxeles de la imagen, y las cifras son mucho mayores.

**Ecuaciones.** Las fórmulas de exposición escritas en una fuente matemática (Cambria Math,
Computer Modern, STIX…) —y las de Word con MathType o el editor antiguo, que se escriben
símbolo a símbolo con las fuentes Symbol y MT Extra, matrices incluidas— se ofrecen también como figuras, con el tipo «ecuación»: se recorta cada
una con sus fracciones, sus radicales y su recuadro. Valen como figura de una página solo si no hay
nada mejor: un esquema o una imagen de esa página siempre pasan por delante. Van como imagen
(PNG), salvo con `--ecuaciones-editables`: las expresiones del texto salen como ecuaciones de
PowerPoint dentro de la frase y, con `--figuras`, el modelo lee además cada fórmula
que entra como figura y la escribe como ecuación de PowerPoint, con su imagen de reserva. Las que no
lea con seguridad y las que formen parte de un esquema siguen como imagen. Si una página tiene varias, la galería las
enseña todas y se elige cuál usar. Los rectángulos invisibles que PowerPoint añade al exportar a
PDF alrededor de los cuadros de texto no cuentan como dibujo: antes unían todo el contenido de la
diapositiva en una sola región del 97 % de la página, que se descartaba, y por eso casi no se
encontraba ninguna figura en las diapositivas con ecuaciones.

---

### Ver qué figuras hay, y decidir cuáles

Antes de convertir se pueden mirar todas:

```
$ python pdf_a_pptx.py apuntes.pdf --listar-figuras

   Pág.  Tipo             Tamaño   Punt.  Rótulo
      1  vectorial       499×789   46.13  Figura 1: GRAFCET del ciclo de termofijado
      2  imagen          946×685   40.72  Figura 2: brazo de carga y prensa
```

Con `--exportar-figuras CARPETA` se guardan además como PNG. En la app de escritorio esto
es la **galería**: el botón «Ver las figuras…» enseña cada candidata con su miniatura y
deja marcar dos cosas — *descartar* (no se usará en ninguna diapositiva) y, cuando una
página tiene varias, *cuál es la buena*. Y en el panel de repaso, «Elegir otra figura…»
cambia la de una diapositiva concreta.

Las decisiones se guardan por la **huella visual** de la figura, no por su posición, así
que no se pierden si vuelves a analizar el PDF; eso sí, son de ese documento y se olvidan
al cargar otro.

---

## 12. Decidir los bloques temáticos antes de generar

Si no se dice nada, el modelo decide lote a lote dónde empieza un tema. En un documento
largo eso sale mal de dos maneras: o aparecen diez bloques distintos, o todo queda en uno
solo y la etiqueta de sección se repite en las veinte diapositivas sin informar de nada.

Se arregla decidiéndolos antes. En la app, el botón **«Bloques…»** del apartado Contenido;
en la línea de órdenes, `--bloques "Uno | Dos | Tres"`.

La mejor fuente es el índice del propio PDF —los marcadores que enseña el lector por el
lateral—, porque los escribió quien hizo el documento. El botón «Tomarlos del índice del
PDF» los trae de ahí; `--listar-bloques` hace lo mismo en consola. Solo se cogen los de
**primer nivel**: con los subapartados saldría una sección cada dos diapositivas.

Si el PDF no trae marcadores —es lo normal en unas transparencias exportadas de
PowerPoint—, se escriben a mano, uno por línea.

Con los bloques fijados cambian tres cosas:

1. El prompt los lista y prohíbe inventarse otros o cambiarles la redacción.
2. A cada lote se le dicen solo los bloques que caen en sus páginas, no la lista entera.
3. Al terminar, se avisa de las secciones con un título que no estaba en la lista y de los
   bloques que no han llegado a abrirse.

Los bloques son de ese documento: al cargar otro PDF, la app los olvida.

---

## 13. Planificar antes de redactar (`--planificar`)

Cada lote ve solo sus páginas y los últimos títulos. Con `--planificar`, una primera
llamada lee el documento entero y devuelve un plan: qué diapositivas hay, en qué bloque
van y qué no puede faltar. Cada lote redacta después su parte.

- Cuesta más (el documento se lee una vez más). La previsión de coste lo incluye.
- El plan se guarda en la caché; si falla, se redacta sin él.
- En modo lote añade una ronda de espera.
- No garantiza un resultado mejor: compara el mismo PDF con y sin la opción. Las figuras
  las sigue eligiendo el programa según la página de cada diapositiva.

### Lotes a la vez (`--lotes-a-la-vez N`)

En serie, cada lote ve los títulos de los anteriores para no repetirlos. Con el plan eso ya no
hace falta, y los lotes pueden redactarse a la vez: la conversión acaba en una fracción del
tiempo (con tres a la vez, algo más de un tercio) y cuesta lo mismo.

- `0` (por defecto): automático. Con `--planificar` y varios lotes pendientes, tres a la vez;
  sin plan, uno a uno.
- `1`: siempre uno a uno. `2`–`4`: ese número, con plan o sin él (sin plan puede haber diapositivas
  repetidas, y el programa lo avisa). Más de 4 no se admite: la API limita las peticiones por minuto.
- Cada respuesta se guarda en la caché al llegar, así que un fallo o una cancelación no pierde
  lo ya pagado. El tope de coste puede pasarse por lo de las llamadas que ya van en vuelo.
- El orden de las diapositivas es el del PDF, no el de llegada.

## 14. Código, tablas y reparto del contenido

No hay que pedir nada: se hace en todas las conversiones.

**Código (Python, C, MATLAB u otro).** El script localiza los listados del PDF por su
letra monoespaciada (Courier, Consolas, la de `listings` en LaTeX…) y reconstruye la
sangría a partir de la posición de cada línea. La diapositiva lleva el código tal cual, en
Consolas, coloreado, con unas pocas líneas de explicación. Un listado de más de 20 líneas
se reparte en varias diapositivas («(cont.)»).

**Tablas.** Se leen del PDF y salen como tablas de PowerPoint, editables, con la cabecera
destacada. Las de más de 11 filas se reparten repitiendo la cabecera.

Lo que el modelo copie se contrasta con lo leído del PDF, y si se deja un listado o una
tabla, se añade una diapositiva con ello, **aunque se pase del máximo pedido**.

**Reparto.** Dos diapositivas casi vacías seguidas se unen; las demasiado largas se parten
en mitades parecidas; con poco texto la letra crece y los puntos se separan; y la figura
va al lado o debajo del texto, según como salga más grande.

Límites:

- Hace falta PyMuPDF.
- Un código que en el PDF es una **imagen** (captura de pantalla), o escrito con una letra
  que no es monoespaciada, no se detecta en el PDF: depende de que el modelo lo vea (modo
  `documento`), y conviene repasar su sangría.
- Las tablas **sin líneas verticales** (estilo `booktabs`) pueden no detectarse en el PDF;
  en ese caso también depende del modelo.
- Una diapositiva con código o tabla no lleva figura.

---

## 15. PDF que viene de un PowerPoint (`--desde-pptx`)

```bash
python3 pdf_a_pptx.py clase.pdf --desde-pptx
```

Copia cada página como una diapositiva: texto editable en su sitio, tablas, código, y el
resto (fotos, esquemas, fondos, fórmulas) como imágenes. No usa la API ni la plantilla.
Admite `-o`, `--paginas` y `--contrasena`. No recupera animaciones, notas, vídeos ni
gráficos o SmartArt editables. Hace falta PyMuPDF.

**Ecuaciones editables (`--ecuaciones-editables`).** Con esta opción las fórmulas no salen como
imagen sino como ecuaciones de PowerPoint que se editan con su editor de ecuaciones:

```bash
python3 pdf_a_pptx.py clase.pdf --desde-pptx --ecuaciones-editables
```

Cada fórmula se recorta, el modelo la lee y la escribe en LaTeX, y el LaTeX se convierte a
OMML (el formato de las ecuaciones de PowerPoint) con `latex2mathml` y `mathml2omml`
(`pip install latex2mathml mathml2omml`). Usa la API, con un coste pequeño por fórmula. Lo ya leído
queda en una caché (`ecuaciones.json`, junto al historial), así que repetir la conversión no vuelve
a pagarlo; `cache=False` en la configuración la salta.

- Cada ecuación lleva de reserva su imagen: PowerPoint enseña la ecuación; Keynote, Google
  Slides y LibreOffice, la imagen.
- Si el modelo no la lee con seguridad o el LaTeX no se convierte, esa fórmula se queda como
  imagen, como sin la opción.
- Las ecuaciones que el PDF trae partidas en trozos (el miembro izquierdo y una fracción, un
  sumatorio con sus límites, un paréntesis grande) se juntan en **una sola** ecuación. Las
  fórmulas en línea separadas por palabras siguen siendo ecuaciones distintas.
- La ecuación va en su propio cuadro, en su sitio. Dentro de una frase, el texto sigue partido en
  cuadros con la ecuación en el hueco.

Para comprobar cómo lee el modelo un PDF concreto, con LaTeX de verdad:

```bash
cd pruebas
python3 revisar_ecuaciones.py ../ruta/documento.pdf --paginas 3-6
```

Saca un informe HTML (`revision-ecuaciones/informe.html`) con, para cada ecuación, el recorte
del PDF junto al LaTeX compilado con `pdflatex` (MacTeX, TeX Live…), el texto del LaTeX y si pasa
a ecuación de PowerPoint. Sin `pdflatex` el informe sale igual, solo sin la imagen compilada.

**Ecuaciones.** Una línea que es toda fórmula va como imagen. Una frase con ecuaciones dentro
(«para que el orden de E(z⁻¹) sea mínimo…») queda como texto editable y solo cada ecuación es
una imagen, en su sitio: PowerPoint no admite imágenes dentro de una frase, así que el texto se
parte en cuadros y la ecuación ocupa el hueco. Si cambias mucho la longitud de un trozo de texto,
habrá que recolocar la imagen a mano.

---

## 16. Los cinco tipos de diapositiva

El modelo elige el tipo según el contenido; no hay que pedirlo.

| Tipo | Aspecto | Cuándo lo usa |
|---|---|---|
| **portada** | Banda de color, título, subtítulo y tu autoría | Siempre, la primera |
| **sección** | Fondo de color con número grande | Al empezar un bloque temático |
| **contenido** | Título, subtítulo y puntos con tres niveles de sangría | El caso normal |
| **remate** | Banda al pie con la idea de cierre, si la plantilla lo pide | En las de contenido y dos columnas |
| **dos columnas** | Dos bloques con encabezado | Comparaciones, antes/después, ventajas/inconvenientes |
| **cita** | Texto grande en cursiva sobre fondo suave | Definiciones e ideas que deben quedar grabadas |
| **cierre** | Ideas para recordar y la leyenda de autoría | Siempre, la última |

Si una diapositiva de contenido se pasa de seis puntos, el script la parte en dos y añade
«(cont.)» al título de la segunda.

---

## 17. Editar el guion a mano

El JSON de `--guion-salida` tiene esta forma:

```json
{
  "titulo": "Control y automatización de una célula textil",
  "subtitulo": "Del lazo de control al indicador de producción",
  "indice": ["Sistemas realimentados", "Acciones de control PID"],
  "cierre_titulo": "Para recordar",
  "cierre_puntos": ["La realimentación reduce el error"],
  "diapositivas": [
    {
      "tipo": "contenido",
      "titulo": "La realimentación reduce el error en régimen permanente",
      "subtitulo": "Lazo cerrado frente a lazo abierto",
      "puntos": [
        { "texto": "El error es la diferencia entre referencia y salida", "nivel": 0, "columna": 0 },
        { "texto": "Con ganancia Kp vale 1/(1+Kp)", "nivel": 1, "columna": 0 }
      ],
      "notas": "Recordar que el sensor introduce dinámica propia.",
      "pagina": 4
    }
  ]
}
```

| Campo | Qué significa |
|---|---|
| `tipo` | `seccion`, `contenido`, `dos_columnas` o `cita` |
| `subtitulo` | Apoyo del título. En `dos_columnas`, los dos encabezados separados por ` \| `. En `cita`, la fuente |
| `nivel` | Sangría del punto: 0 principal, 1 detalle, 2 matiz |
| `columna` | Solo en `dos_columnas`: 0 izquierda, 1 derecha |
| `remate` | Frase de cierre; las plantillas que lo pidan la dibujan en una banda al pie |
| `codigo`, `lenguaje` | Listado que se enseña tal cual (`\n` entre líneas) y `python`, `c`, `matlab` u `otro` |
| `tabla` | Lista de filas, cada una una lista de celdas; la primera es la cabecera |
| `notas` | Notas del ponente (no se ven en la proyección) |
| `pagina` | Página del PDF de origen; la usa `--figuras` para buscar la imagen |
| `seccion` | Bloque temático al que pertenece; se usa como etiqueta sobre el título |

Puedes borrar diapositivas, reordenarlas, cambiar textos o añadir una a mano. Guarda y
reconstruye con `--desde-guion`. Si el JSON tiene un error de sintaxis, el script dice en
qué línea está.

El campo `seccion` se rellena solo: cada diapositiva hereda el título de la última de tipo
`seccion` que haya por encima. Si lo escribes a mano, se respeta.

---

## 18. Rehacer una diapositiva que no convence

Una diapositiva floja no obliga a repetir la conversión entera: en el panel de repaso,
**«Rehacer esta…»** pide otra versión solo de esa.

Primero se elige qué cambiar, de una lista de atajos:

| Atajo | Qué pide |
|---|---|
| Más concreta | Datos, cifras y casos del documento en vez de generalidades |
| Con menos texto | Menos puntos y más cortos; que se lea de un vistazo |
| Más sencilla | Más fácil de entender, sin perder rigor |
| Con más profundidad | El porqué, las condiciones y los límites |
| Otro titular | Que afirme lo esencial, y los puntos ajustados |
| Lleva demasiado | Quedarse con lo importante |

o se escribe con tus palabras («que mencione la norma IEC 61131-3»).

Es **una llamada corta**: solo viaja la página de la que salió la diapositiva, no el
documento entero, así que cuesta una fracción de lo que costó generarla. Al modelo se le
dan además las diapositivas de alrededor, porque sin ellas lo que vuelve repite lo de la
anterior o cambia de tono.

Lo que decidiste a mano no lo toca el modelo: su bloque, su página, si lleva figura y
cuál. Los avisos de la verificación sí se borran, porque eran de la versión anterior.

En la línea de órdenes, sobre un guion ya guardado:

```bash
python pdf_a_pptx.py apuntes.pdf --desde-guion apuntes.json --rehacer 7 --matiz concreta
```

El guion se reescribe en su sitio, con esa diapositiva cambiada y el resto intacto.

---

## 19. Preguntas de repaso

Tres o cuatro por bloque, al final de la presentación o en un documento aparte. En la app,
la fila **Repaso** del apartado Contenido; en consola, `--preguntas 3`.

Lo importante es de dónde salen: **del guion ya escrito, no del PDF**. Si algo estaba en
el documento pero no se contó en clase, no se pregunta. Es el fallo que arruina un repaso.

Cada pregunta lleva cuatro opciones y una sola correcta, con las tres falsas verosímiles
—errores que de verdad se cometen, no absurdos—. Cuando algo se entiende mejor razonándolo
que eligiendo, la pregunta sale abierta, para lanzarla en clase.

**La respuesta no se proyecta.** Va a las notas del ponente, con su justificación. Una
diapositiva que enseña la pregunta y la respuesta a la vez no sirve para preguntar nada.

Dónde acaban, según el desplegable de al lado:

| Destino | Qué hace |
|---|---|
| al final del `.pptx` | Un separador «Preguntas de repaso» y una diapositiva por pregunta |
| en un `.md` aparte | Enunciados arriba, respuestas al final, junto al `.pptx` |
| las dos cosas | Lo uno y lo otro |

El `.md` es Markdown corriente: se sube tal cual a isa.umh.es o a GitHub Pages.

Las preguntas se guardan también en el JSON del guion, así que si generas solo el guion y
montas después, siguen ahí.

---

## 20. Tu propia figura, y recortarla

Dos cosas que la detección automática no puede resolver, y que son las que más molestan:
la figura que tienes en mejor calidad por otro lado, y la que sale bien pero arrastrando
medio pie de foto.

### Usar una imagen tuya

En el panel de repaso, **«Usar una imagen mía…»**. Se admiten PNG, JPEG, GIF, BMP y TIFF,
hasta 25 MB. La imagen se normaliza y se reduce si viene enorme: una foto de 6.000 píxeles
de ancho engorda el `.pptx` varios megas y no se ve mejor proyectada.

Lo que se guarda es **la ruta**, no una copia. Si rehaces el diagrama y vuelves a montar,
sale la versión nueva sin tocar nada. A cambio, si mueves el fichero, esa diapositiva se
queda sin figura; el panel lo dice en cuanto lo abres.

Para volver a la figura del PDF, el mismo botón y responder que no a «¿elijo otra?».

En consola, por página: `--figura 7=diagramas/grafcet-rehecho.png`, repetible.

### Recortar

**«Recortar…»** abre la figura y se arrastra el ratón sobre el trozo que interesa. Lo de
fuera se vela, así que se ve de un vistazo qué se queda y qué se va, y debajo dice con qué
porcentaje te quedas. «Sin recorte» devuelve la figura entera.

El recorte vale tanto para una figura del PDF como para una imagen tuya, y se guarda en
proporciones, no en píxeles: así sigue valiendo si la figura se vuelve a extraer a otra
resolución, que es lo que pasa al reabrir un guion guardado.

La miniatura del panel enseña siempre **lo que va a acabar en el `.pptx`**, ya recortado.
Si enseñara la figura entera, estarías recortando a ciegas.

---

## 21. Un guion, varias salidas

La conversión ya ha pagado lo caro. Sacar de ahí dos documentos más no cuesta ni una
llamada: la fila **Además** del apartado Contenido, o `--guion-de-clase` y `--resumen`.

**El guion de clase** (`-guion-de-clase.md`) es para ti mientras expones. Cada diapositiva
con sus notas del ponente citadas en primer plano —antes de lo que se proyecta, que ya se
está viendo— y la página del PDF de la que sale, para volver al original al preparar. Las
que se quedaron sin notas lo dicen.

**El resumen** (`-resumen.md`) es para quien asistió: lo expuesto, sin notas ni páginas,
con el índice arriba y tu pie de autoría al final. Markdown corriente, para subirlo tal
cual a isa.umh.es o a GitHub Pages.

Los dos salen junto al `.pptx`, y se pueden pedir los dos a la vez.

---

## 22. Convertir una asignatura entera

Preparar una asignatura no es convertir un PDF, son diez. **Archivo → Convertir una
carpeta…** (`Ctrl+Shift+F`) coge todos los PDF de una carpeta y los convierte seguidos con
los parámetros que tengas puestos en la ventana: modelo, plantilla, idioma, figuras y todo
lo demás.

La ventana enseña una fila por fichero, con su estado, sus diapositivas, lo que costó y lo
que tardó. Doble clic en una fila abre la carpeta donde quedó.

Dos cosas que la hacen útil de verdad:

- **Un fichero que falla no para la cola.** Se anota y se sigue. En una cola de diez,
  pararse en el tercero sería lo peor que podría pasar.
- **«Repetir los que fallaron»** vuelve a intentar solo esos. Los que salieron bien están
  en la caché, así que no se vuelven a pagar.

Por norma solo se miran los PDF del primer nivel; la casilla «Incluir las subcarpetas»
baja también a ellas. Se saltan los ocultos y los temporales que dejan otros programas.

El botón «Parar» deja terminar el fichero en curso en vez de cortarlo a la mitad: así no
queda un `.pptx` escrito a medias.

En consola, basta con dar una carpeta como entrada: `python pdf_a_pptx.py ~/ARP/apuntes`.

---

## 23. Modo lote: la mitad de precio

Convertir una asignatura entera no suele correr prisa. La casilla **«Enviar por lotes»** de
la ventana de convertir una carpeta manda todo junto a la API de lotes del proveedor, que cobra **la mitad**
a cambio de no responder al momento: casi siempre menos de una hora, y el tope son 24.

Lo que pasa por dentro importa, porque explica lo que verás. Los lotes de un mismo PDF no
son independientes —a cada uno se le dicen los títulos ya generados para que no repita—,
así que no se puede mandar todo de golpe sin perder calidad. Se manda **la ronda k = el
lote k de cada PDF**: con diez PDF de cuatro lotes son cinco envíos en vez de cincuenta
llamadas, y ninguno pierde su contexto.

Dos diferencias con la conversión normal:

- **No se repescan** las páginas que se queden sin diapositiva (haría falta otra ronda por
  PDF y la espera se dispararía). El aviso sigue saliendo, así que sabrás cuáles mirar.
- Si una petición falla, el resto de la ronda sigue; lo que dependiera de ella quedará
  incompleto y se avisa.

Cancelar cancela el envío **en la API**, no solo aquí, así que no sigues pagando por un
trabajo que ya no quieres.

En consola: `--modo-lote`, **solo al convertir una carpeta** (con un único PDF no tiene efecto).
Con OpenAI y Google se sube un fichero con las peticiones, que se borra al recoger los
resultados; si cancelas antes, puede quedarse en tu cuenta.

---

## 24. Plantillas de diseño

Una plantilla es un **fichero JSON con el aspecto** de la presentación. Decide los colores,
la tipografía, los tamaños de letra, los márgenes y unos cuantos detalles de maqueta: si la
portada es oscura, si hay una etiqueta con el bloque temático sobre el título, si cada
diapositiva termina con una banda de remate y qué pone el pie.

```bash
python pdf_a_pptx.py --listar-plantillas
python pdf_a_pptx.py apunte.pdf --plantilla umh-azul
```

### Las que vienen de serie

| Plantilla | Aspecto |
|---|---|
| *(ninguna)* | Diseño incorporado: azul oscuro sobre blanco, filete de acento bajo el título, sin etiquetas ni bandas |
| `clasica` | El mismo diseño, pero en fichero: cópialo para hacer el tuyo |
| `umh-azul` | Azul marino `0B2545` y Calibri, portada y cierre oscuros, etiqueta de sección, banda de remate y pie con asignatura |
| `esmeralda-moderna` | Verde esmeralda `0B4D3C`, Corbel/Calibri, portada clara y cierre oscuro, tarjetas suaves |
| `terracota-editorial` | Terracota `6B3324`, títulos en Garamond (serif), portada y cierre oscuros, banda de remate |
| `grafito-tecnico` | Grafito `1B1F24` con acento turquesa, Segoe UI, portada y cierre oscuros — para automatización/control |
| `azul-pizarra` | Contenido con fondo celeste `D7E3F0` (no blanco), Cambria/Calibri, portada y cierre azul marino oscuro |
| `musgo-calido` | Contenido con fondo verde oliva `E1E6C9` (no blanco), Candara/Calibri, portada y cierre oscuros |
| `lavanda-suave` | Contenido con fondo violeta `E4DEF3` (no blanco), títulos en Constantia (serif), portada y cierre oscuros |

### Dónde se guardan

El script busca las plantillas, por este orden, en:

1. `/Users/rafa/Programas/tmp/plantillas_pptx` (la constante `DIR_PLANTILLAS`)
2. la carpeta `plantillas/` del motor (`app-macos/motor/plantillas/`)

Así puedes tener las tuyas fuera del repositorio y, aun así, llevarte el proyecto a otro
equipo sin que deje de funcionar. `--plantilla` también acepta una ruta completa.

Las presentaciones generadas se escriben en `/Users/rafa/Programas/tmp/salidas_pptx`
(la constante `DIR_SALIDAS`) cuando `-o` es un nombre suelto:

```bash
python pdf_a_pptx.py apunte.pdf                      # → salidas_pptx/apunte.pptx
python pdf_a_pptx.py apunte.pdf -o tema3.pptx        # → salidas_pptx/tema3.pptx
python pdf_a_pptx.py apunte.pdf -o ~/Escritorio/x.pptx   # → donde tú digas
```

Si esa carpeta no se puede crear (otro equipo, sin permisos), el `.pptx` se escribe junto al
PDF y la ruta completa se muestra al terminar. Las dos constantes están al principio del
script.

### Qué lleva dentro una plantilla

Solo hacen falta las claves que cambies: el resto se heredan de la plantilla incorporada.

| Bloque | Claves | Para qué |
|---|---|---|
| `diapositiva` | `ancho_pulgadas`, `alto_pulgadas`, `margen` | Formato y márgenes |
| `colores` | `principal`, `acento`, `acento_claro`, `sobre_oscuro`, `texto_sobre_oscuro`, `tarjeta_oscura`, `tarjeta`, `banda`, `texto`, `texto_suave`, `fondo` | Paleta, en hexadecimal sin `#` |
| `tipografia` | `titulos`, `cuerpo` | Tipos de letra |
| `tamanos` | `titulo_portada`, `subtitulo_portada`, `kicker`, `titulo`, `subtitulo`, `cuerpo`, `cuerpo_minimo`, `cita`, `banda`, `pie` | Cuerpos en puntos. `cuerpo` es el máximo del texto de los puntos y `cuerpo_minimo` el mínimo al que puede bajar si hay mucho texto |
| `estilo` | `portada_oscura`, `cierre_oscuro`, `kicker`, `filete`, `banda_remate`, `tarjetas_columnas`, `encabezado_columna` (`suave` o `solido`), `numero_diapositiva`, `vinetas` | Detalles de maqueta |
| `pie` | — | Texto del pie. Admite `{titulo}`, `{asignatura}`, `{autor}`, `{departamento}`, `{email}` y `{fecha}` |
| `asignatura` | — | Lo que rellena `{asignatura}`; también sale sobre el título de la portada |
| `base_pptx` | — | `.pptx` del que heredar patrón y tema (ver más abajo) |

Para hacer una variante, copia `plantillas/umh-azul.json`, cámbiale el nombre del fichero y
toca lo que quieras. Un ejemplo mínimo, que solo cambia el color y la tipografía:

```json
{
  "nombre": "granate",
  "descripcion": "Como umh-azul pero en granate y con Georgia en los títulos",
  "colores": { "principal": "7A1F3D", "acento": "A33B5C" },
  "tipografia": { "titulos": "Georgia" },
  "estilo": { "portada_oscura": true, "kicker": true, "banda_remate": true }
}
```

Para una prueba rápida de color no hace falta tocar nada: `--color 7A1F3D` sustituye al
color principal de la plantilla que estés usando.

### Heredar el patrón de un PowerPoint

Si pones `"base_pptx": "patron.pptx"` (una ruta relativa se busca junto al JSON), la
presentación se construye **sobre ese fichero**: hereda su patrón, su tema y sus fondos —un
logotipo en el patrón, por ejemplo— y se borran sus diapositivas. El resto del diseño lo
siguen poniendo las claves de la plantilla.

---

## 25. Crear una plantilla a partir de una presentación tuya

```bash
python pdf_a_pptx.py --crear-plantilla Ingenieria_de_prompts.pptx --nombre-plantilla mi-estilo
```

El script recorre la presentación y reparte los papeles:

- el color de los **fondos oscuros** pasa a ser el principal (y si no hay ninguno, el del
  texto más grande);
- el color que aparece **a la vez como texto y como relleno** es el acento, porque así se
  usan las etiquetas, los iconos y los encabezados;
- el color de texto oscuro más repetido es el del cuerpo, y el gris azulado, el suave;
- los rellenos muy claros son las tarjetas y la banda;
- el **texto corto que se repite en casi todas las diapositivas** es el pie; si lleva un «·»,
  la última parte se guarda como `asignatura` y el pie queda como `{titulo} · {asignatura}`,
  para que siga valiendo en otras presentaciones;
- los tamaños de letra habituales se reparten entre portada, título, cuerpo y pie.

Termina escribiendo el JSON en la carpeta de plantillas y resumiendo lo que ha deducido:

```
✓ Plantilla «mi-estilo» creada en /Users/rafa/Programas/tmp/plantillas_pptx/mi-estilo.json

  Tipografía   Calibri
  Principal    #0B2545      Acento   #1F5FA8
  Texto        #1B2A3A      Suave    #5B6B7C
  Tarjeta      #F5F8FC      Banda    #EAF2FB
  Portada      oscura
  Pie          «{titulo} · {asignatura}»
```

**Es una deducción, no una copia.** Reproduce la paleta y la tipografía, no la maqueta: las
tarjetas con iconos, las flechas entre bloques o las tablas de la presentación original no
se replican, porque el script dibuja sus propios tipos de diapositiva. Abre el JSON y ajusta
lo que no encaje, sobre todo los tamaños de letra.

---

## 26. Editar una plantilla con la vista previa

**Plantillas → Editar la plantilla elegida…** (`Ctrl+Shift+E`) abre la que tengas puesta y
deja cambiarla con la miniatura actualizándose al instante: los once colores con su
selector, las dos tipografías, los diez tamaños de letra, los interruptores de estilo
(portada oscura, filete, tarjetas…), las viñetas y el pie.

### El contraste, mientras editas

Una combinación que se ve bien en la pantalla del portátil puede ser ilegible proyectada
en un aula con luz. Cada pareja de colores que acaba junta —el cuerpo sobre el fondo, el
texto sobre los separadores, el remate dentro de su banda— se compara con el mínimo de la
WCAG (4,5:1) y lo que no llega sale avisado con su cifra:

```
3 combinación(es) por debajo de 4.5:1
  · el cuerpo sobre el fondo: 1.6:1
  · el cuerpo dentro de una tarjeta: 1.5:1
```

No impide guardar —a veces sabes lo que haces—, pero te enteras antes de proyectar.

### Guardar

El nombre va en minúsculas, con guiones y sin acentos: así se escribe luego en
`--plantilla`. Las plantillas **incorporadas no se sobrescriben**: si editas una de ellas,
ponle otro nombre y se guarda como tuya. Las que has hecho tú sí se sustituyen,
preguntando antes.

Al guardar, la plantilla aparece en la lista y queda elegida.

---

## 27. Personalizar lo que no está en la plantilla

Lo visual va en la plantilla. En el **bloque de configuración del principio de `app-macos/motor/configuracion.py`**
quedan las cosas que no cambian de una presentación a otra:

- **`AUTORIA`** — nombre, departamento, correo y la leyenda del pie. Cámbialo una vez y vale
  para todas las presentaciones.
- **`DIR_PLANTILLAS` y `DIR_SALIDAS`** — las dos carpetas de trabajo.
- **`PLANTILLA`** — la plantilla que se usa cuando no pasas `--plantilla`. Déjala en `""`
  para la incorporada, o pon `"umh-azul"` si quieres que sea la de siempre.
- **`PLANTILLA_BASE`** — el diseño incorporado y, a la vez, la base sobre la que se funden
  las plantillas: por eso un JSON solo necesita las claves que cambia.
- **`prompt_sistema`** — las once reglas que recibe el modelo: longitud de los títulos,
  número de puntos, cuándo usar cada tipo de diapositiva, qué datos conservar literales. Es
  la palanca más potente: un cambio ahí afecta a todo lo que generes.
- **`MAX_PUNTOS_POR_DIAPOSITIVA`**, **`PAGINAS_POR_LOTE`**, **`REINTENTOS`** y los topes de
  tokens, por si quieres otro comportamiento por defecto.

La tipografía por defecto es Arial porque existe en los tres sistemas. Calibri (la de
`umh-azul`) está en Windows y en macOS con Office; si abres la presentación en un equipo sin
ella, PowerPoint la sustituye por otra parecida.

---

## 28. Coste y consumo de tokens

### Saberlo antes: `--estimar`

```
$ python pdf_a_pptx.py TranspSCTR_Procesos.pdf --estimar

TranspSCTR_Procesos.pdf: 24 página(s) en 2 lote(s), modo «documento» ·
~48.200 tokens de entrada y ~7.800 de salida · entre 0,12 y 0,25 $

Con cada modelo:
    claude-haiku-5-5       ~0,01 $
  → claude-sonnet-5-5      ~0,17 $
    claude-opus-5-5        ~0,35 $
```

Debajo de esa línea sale también `Diapositivas: ~21 diapositivas (16–27) · según historial`
(o «según densidad del PDF» si no tienes historial), con un aviso si el máximo se queda corto.

No llama a la API y no gasta nada: es aritmética sobre lo que ya sabemos del PDF. Sirve
para dos decisiones que se toman antes de pulsar nada: **si merece la pena el modelo caro**
para este documento, y **si conviene recortar** con `--paginas` o `--modo texto`. La misma
línea sale al arrancar cualquier conversión.

Es una previsión, no un presupuesto. Se desvía por tres motivos: la media de caracteres por
página se calcula muestreando, el modelo puede quedarse corto o llenar el cupo, y los
reintentos no se cuentan. Por eso se enseña como horquilla.

### Lo que se ha gastado de verdad

Al terminar, el script informa de los tokens de la sesión y de su coste aproximado con la
tarifa que lleva escrita (y su fecha, para que se vea cuándo se consultó).

```
coste ≈ (tokens_entrada / 1.000.000) × precio_entrada
      + (tokens_salida  / 1.000.000) × precio_salida
```

Órdenes de magnitud:

- El modo `documento` consume **bastantes más tokens de entrada** que el modo `texto`: cada
  página viaja como texto y también como imagen. El modo `texto` envía solo el texto.
- Se hace **una llamada por lote de páginas más una final** para portada, índice y cierre.
  Un PDF de 60 páginas con 12 por lote son 6 llamadas.
- El prompt del sistema se marca para caché, pero es corto y la API solo cachea a partir de
  un mínimo de tokens que depende del modelo: no cuentes con un ahorro apreciable. Si se
  activa, en el informe aparece como «caché leída».

Para abaratar: `--modo texto`, un modelo más pequeño, `--effort medium` y `--paginas` para
convertir solo lo que te interesa. Antes de lanzar un documento entero, mira `--estimar` y,
si quieres la cifra real, haz una prueba con `--paginas 1-10`.

---

## 29. Lo que el script repasa solo: páginas perdidas y cifras

Dos de los fallos silenciosos los busca ya el propio script, antes de montar nada.

### Páginas que se han quedado sin diapositiva

El modelo decide qué merece una diapositiva y qué no, y a veces se salta un tramo entero
—las últimas páginas de un lote largo, sobre todo—. Si lo que se ha quedado fuera pasa del
15 % de lo que pediste, y son al menos dos páginas, esas páginas **se vuelven a pedir**, solo
ellas, y lo que salga se coloca en su sitio por número de página:

```
6 página(s) sin diapositiva (11-14, 19-20): las miro otra vez.
Repesca 1/2 · páginas 11-14 · 3 diapositivas
```

Cuesta una llamada más por tramo (como mucho tres tramos). Si prefieres que no lo haga,
`--sin-repesca`.

### Cifras y siglas que no están en el PDF

Después, cada número y cada sigla del guion se busca en el texto del PDF. Solo sale como
aviso lo que no está en **ninguna** página:

```
⚠ Diapositiva 7 «Tiempos de transporte»: «42» no aparece en el PDF
⚠ Diapositiva 9 «Trazabilidad»: la sigla «SGA» no está en el documento
```

Un aviso no significa que esté mal: un porcentaje bien calculado a partir de dos cifras del
PDF se avisa igual, porque el número como tal no está escrito. Lo que significa es *mira
aquí*. Se desactiva con `--sin-verificar`.

Las siglas corrientes (PDF, IA, UE…) no se comprueban, y las demás se buscan en todo el
documento sin distinguir mayúsculas: el objetivo es que cuando salga un aviso, merezca la
pena leerlo.

### Erratas del propio PDF

El mismo paso busca valores **imposibles en el original**, que el modelo puede copiar tal cual
o corregir sin decirlo:

```
⚠ Posibles erratas en el PDF original (no se han corregido):
   pág. 17: «10.255.255.2555» — un octeto pasa de 255
```

Se detectan, por reglas (no por el modelo, así que no cuesta nada ni inventa): direcciones
IPv4 con un octeto mayor que 255, prefijos mayores que /32, máscaras de subred que no pueden
existir, fechas que no existen ni como día/mes ni como mes/día (31/04, 13/13) y puertos de más
de 65535. Una serie como `1.2.3.4567` sin contexto de red se toma por una versión y se deja
pasar. Solo se avisa: el programa no decide qué quiso decir el autor. Se desactiva con
`--sin-verificar` (en la app, con la casilla «Contrastar con el PDF y avisar de erratas»).

---

## 30. El historial: qué convertí y cuánto llevo este mes

Cada conversión deja una línea anotada. En la app, **Archivo → Historial de
conversiones…** (`Ctrl+Shift+H`); en consola, `--historial`:

```
  Fecha            PDF                           Modelo               Diap.     Coste
  2026-12-04 09:58 TranspSCTR_Procesos.pdf       sonnet-5-5              18    0,17 $
  2026-12-03 18:22 GRAFCET_tema3.pdf             opus-5                  11    0,41 $

Este mes (2026-12): 3 conversión(es), 0,59 $.
```

Doble clic en una fila abre la carpeta donde quedó esa presentación, que al cabo de un
cuatrimestre es lo que uno busca de verdad.

El fichero es `historial.jsonl`, junto a las plantillas. Una línea JSON por conversión, y
solo crece por el final: dos conversiones a la vez no se pisan, y una línea a medio
escribir se salta sin perder las anteriores. Se guardan los 2.000 apuntes más recientes.

Los costes son los de la tarifa del día de cada conversión: si Anthropic cambia precios,
los apuntes viejos siguen diciendo lo que costaron entonces, que es lo correcto.

Para no anotar una conversión concreta, `--sin-historial`. Para vaciarlo, el botón del
diálogo o `--borrar-historial`; no se borra ninguna presentación, solo la lista.

---

## 31. La caché: reanudar lo cortado y no pagar dos veces

Lo caro de una conversión son las llamadas, y son predecibles: el mismo PDF con los mismos
parámetros da el mismo trabajo. Guardarlo arregla dos problemas distintos de una vez.

### Si se corta a la mitad

Cada lote se guarda en cuanto el modelo lo devuelve. Si se cae la red en el lote 7 de 10,
los seis anteriores están pagados y guardados. Al repetir la conversión:

```
Caché: 6 de 10 lote(s) ya estaban hechos; esos no se vuelven a pedir.
→ lote 1/10 (págs. 1-4) · ya estaba hecho
```

Vale igual si cancelaste tú, si cerraste el portátil o si se fue la luz.

### Si la repites igual

Otra plantilla, otro nombre de salida, poner o quitar figuras: nada de eso se le pide al
modelo, solo cambia el montaje. Así que la caché sigue valiendo y esa segunda conversión
sale a **coste cero**. Es lo normal cuando pruebas tres plantillas para ver cuál queda
mejor.

Lo que **sí** la invalida es cualquier cosa que cambie lo que se pide: modelo, modo,
idioma, público, tono, instrucciones adicionales, bloques, páginas, tamaño de lote, tope de diapositivas,
preguntas… y el PDF, que entra por su **contenido**: renombrarlo no invalida nada,
editarlo sí. También la invalida una versión del programa que le pida las cosas al modelo
de otra manera: lo generado con las instrucciones anteriores no se reutiliza.

### Mantenimiento

La caché vive en `cache/`, junto a las plantillas, y guarda las 60 conversiones más
recientes; las más viejas se van borrando solas. Para vaciarla, **Archivo → Vaciar la
caché…** (dice cuánto ocupa antes de borrar) o `--limpiar-cache`. No se borra ninguna
presentación: solo lo guardado para no repetir llamadas.

Para no usarla en una conversión concreta, `--sin-cache`.

## 32. Lo que queda fuera, y el registro

Al montar, el programa avisa de lo que trae el PDF y no ha llegado a ninguna diapositiva:

```
⚠ Hay contenido del PDF que no está en la presentación:
   Figuras: 1 (pág. 17)
   Páginas con texto sin ninguna diapositiva: 17
```

Mira figuras (solo si las pides), tablas, listados y páginas con texto. Es una pista para
revisar, no un error: una página de bibliografía puede quedarse fuera con razón.

Cada conversión deja además su registro, con la traza si falla, en
`~/.pdf2pptxmulti/registros/` (en macOS, `~/Library/Application Support/pdf2pptxmulti/registros/`).
Se conservan los 30 últimos. Contiene nombres de fichero y títulos del documento, no la
clave de API. El modo lote de una carpeta (`--modo-lote`) no lo escribe.

---

## 33. Qué revisar siempre antes de usar la presentación

Las diapositivas las ha redactado un modelo de lenguaje. Acierta mucho, pero los fallos que
más molestan son los silenciosos. Lo de §29 lo hace el script; lo que queda, antes de
proyectar:

1. **Las cifras, fórmulas y unidades**, contrastadas con el PDF original. Empieza por las que
   el script haya marcado con ⚠. Es lo único que no se puede corregir «a ojo» después.
2. **Los titulares**: que afirmen lo que de verdad dice el documento y no una versión
   simplificada que cambie el sentido.
3. **Lo que falta.** El modelo descarta por su cuenta; comprueba que no ha dejado fuera algo
   que para ti era el núcleo del tema.
4. **Las notas del ponente**, si las vas a usar: se generan con el mismo criterio que el resto.

El pie dice «Generado con IA · Revisado por el autor»: la primera mitad la garantiza el
script, la segunda la pones tú.

---

## 34. Problemas frecuentes

| Síntoma | Causa y solución |
|---|---|
| `Falta la clave de API` | No hay `.env` o falta la variable del proveedor del modelo. Copia `.env.example` |
| `La clave de API no es válida` | Mal copiada (un espacio de más) o revocada. Vuelve a pegarla |
| `El modelo «…» no existe` | Identificador cambiado o sin acceso. Mira `--listar-modelos` |
| `No encuentro el fichero` | Ruta mal escrita. Arrastra el PDF a la terminal para pegarla |
| `«x.pdf» está protegido con contraseña` | Pásala con `--contrasena` o guarda una copia sin protección |
| `La petición es demasiado grande` | Baja `--paginas-por-lote` o usa `--modo texto` |
| `Límite de peticiones` | El script ya reintenta solo; si insiste, espera un minuto |
| `Problema de saldo o cuota` | Hay que cargar saldo en la cuenta del proveedor |
| `La respuesta se corta` | Baja `--paginas-por-lote` o `--max-diapositivas` |
| `No puedo escribir «x.pptx»` | Lo tienes abierto en PowerPoint; ciérralo |
| Sale muy poca cosa del PDF | Puede ser escaneado: mira la primera línea del informe y prueba `--modo documento` con un modelo más capaz |
| `⚠ N páginas no han dado ninguna diapositiva` | El modelo se ha saltado esa parte: sube `--max-diapositivas` o baja `--paginas-por-lote` y repite |
| `⚠ Todas las diapositivas han quedado en un solo bloque` | La etiqueta de sección se repetirá; suele arreglarse bajando `--paginas-por-lote` |
| `⚠ … se han quedado sin notas del ponente` | Repite la conversión; si insiste, prueba con un modelo más capaz o más esfuerzo |
| Las figuras no aparecen con `--figuras` | Instala PyMuPDF (`pip install pymupdf`): sin él solo se extraen imágenes de mapa de bits, no los esquemas vectoriales |
| Demasiado texto en una diapositiva | Baja `MAX_PUNTOS_POR_DIAPOSITIVA` en la configuración, o `tamanos.cuerpo` en la plantilla |
| `No encuentro la plantilla «x»` | Mira `--listar-plantillas`; el nombre es el del fichero sin `.json` |
| La plantilla no cambia nada | ¿Has escrito bien el nombre? El informe final dice qué plantilla se ha usado |
| El .pptx no aparece donde esperaba | Con un nombre suelto va a `DIR_SALIDAS`; la ruta completa sale al terminar |
| La letra se ve distinta al abrirlo | El equipo no tiene la tipografía de la plantilla; cámbiala por Arial |
| Se repiten ideas entre bloques | Sube `--paginas-por-lote` para que el modelo vea más contexto de una vez |

Con `-v` se ve el detalle de cada llamada, útil para saber dónde falla.

---

## 35. Limitaciones conocidas

- **Figuras vectoriales sin PyMuPDF**: si no está instalado, `--figuras` solo recupera
  imágenes de mapa de bits. Con PyMuPDF (`pip install pymupdf`) también se llevan los
  esquemas dibujados con líneas.
- **Tablas y código**: ver los límites en el apartado 14. Las celdas combinadas no se
  reconstruyen como tales.
- **Sin plantilla corporativa**: las diapositivas se dibujan desde cero sobre el diseño en
  blanco. Eso garantiza que se vean igual en cualquier equipo, pero no aplica una plantilla
  `.potx` existente.
- **Un PDF por ejecución**: para juntar varios documentos, únelos antes en un solo PDF.
- **Las plantillas copian el estilo, no la maqueta**: `--crear-plantilla` recupera la paleta,
  la tipografía y los tamaños, pero no las composiciones de la presentación original (tarjetas
  con iconos, flechas entre bloques, tablas). El script dibuja siempre sus propios tipos de
  diapositiva.

---

## 36. Referencia rápida

```bash
# Básico
python pdf_a_pptx.py apunte.pdf
python pdf_a_pptx.py apunte.pdf -o tema3.pptx

# Modelo y esfuerzo
python pdf_a_pptx.py apunte.pdf --modelo claude-opus-5-5 --effort xhigh
python pdf_a_pptx.py --listar-modelos

# Lectura del PDF
python pdf_a_pptx.py apunte.pdf --modo documento --figuras
python pdf_a_pptx.py apunte.pdf --modo texto --paginas-por-lote 20
python pdf_a_pptx.py apunte.pdf --paginas 8-30

# Contenido
python pdf_a_pptx.py apunte.pdf --max-diapositivas 15 --publico "alumnos de primero"
python pdf_a_pptx.py apunte.pdf --sin-notas --sin-cierre

# Plantillas
python pdf_a_pptx.py --listar-plantillas
python pdf_a_pptx.py apunte.pdf --plantilla umh-azul
python pdf_a_pptx.py apunte.pdf --plantilla umh-azul --color 7A1F3D
python pdf_a_pptx.py --crear-plantilla presentacion.pptx --nombre-plantilla mi-estilo

# Dos fases
python pdf_a_pptx.py apunte.pdf --guion-salida guion.json
python pdf_a_pptx.py --desde-guion guion.json -o tema3.pptx --color 7A1F3D

# Diagnóstico
python pdf_a_pptx.py apunte.pdf -v
```

---

Rafael Puerto · Departamento de Ingeniería de Sistemas y Automática, UMH · r.puerto@umh.es
*Generado con IA · Revisado por el autor*

## 37. Moodle, PDF, tiempos y coste

- **Moodle:** si las preguntas de repaso van a documento (o a ambos), junto al `.md` sale un
  `.gift` para importarlo en el banco de preguntas (formato GIFT, una categoría por bloque).
- **Tiempos y coste:** cada lote muestra lo gastado hasta ese momento y, al acabar el guion,
  se anota lo que ha tardado cada fase. El modo lote de carpeta deja también su registro.
- **PDF:** `--exportar-pdf` guarda además un PDF junto al `.pptx` (necesita LibreOffice).

## 38. El modelo elige las figuras

Con `--figuras`, el modelo recibe la lista numerada de figuras (F9.1 es la primera de la
página 9) y dice cuál usa cada diapositiva. Las de una página sin diapositiva reciben una propia.

Si una página tiene más figuras que diapositivas, las que sobran reciben una diapositiva propia.

## 39. Máximo automático y revisión

- **Máx. diapositivas → Automático** (o `--max-diapositivas 0`): el tope se ajusta a cada PDF
  (tres por página, mínimo 12). Con cualquier valor, no se recorta nada.
- Al terminar se avisa de **diapositivas que parecen repetidas** y de **accesibilidad**:
  diapositivas sin título o con el mismo, y colores de la plantilla con poco contraste.
  Solo avisa; no cambia nada.

## 40. Unir, traducir y comparar

- **Unir varios PDF** (menú Archivo, o `uno.pdf --unir dos.pdf tres.pdf`): los junta en orden
  alfabético (en consola, en el orden escrito) con un marcador por fichero, y deja el unido como entrada.
- **Traducir un guion** (o `--desde-guion g.json --traducir inglés`): guarda el guion traducido y
  monta su presentación. El código no se traduce. Las figuras salen del PDF que tengas puesto.
- **Comparar dos modelos** (o `--comparar modelo1 modelo2`): dos conversiones completas, a dos
  ficheros, con diapositivas, coste y tiempo de cada una. Se pagan las dos.

## 41. Gasto de la sesión, texto como entrada y cambios con palabras

- La barra de estado muestra el **gasto de la sesión** (en rojo): lo de las conversiones
  terminadas desde que abriste la app. Una cancelada o fallida puede haber costado algo que no suma.
- **Markdown y texto:** puedes elegir o arrastrar un `.md` o `.txt` como entrada
  (`apunte.md` en consola). Se pasa a un PDF sencillo junto al original, respetando títulos,
  listas y código; las tablas de Markdown quedan como texto y los caracteres no latinos, como «?».
- **Modificar un guion con palabras** (Archivo, o `--desde-guion g.json --modificar "pon los
  títulos como pregunta"`): una consulta corta por diapositiva con texto; el código y las tablas
  no se tocan. Guarda `g-mod.json` y monta su presentación. Sin PDF original, no añade datos.
