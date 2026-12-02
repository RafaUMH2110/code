# Manual de uso · pdf-a-pptx

Manual del script `pdf_a_pptx.py`, que convierte un PDF en una presentación de PowerPoint
usando la API de Anthropic. Pensado para trabajar desde VS Code en macOS, Windows o Linux.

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
9. Ajustar el contenido de la presentación
10. Los cinco tipos de diapositiva
11. Editar el guion a mano
12. Personalizar el diseño y la autoría
13. Coste y consumo de tokens
14. Qué revisar siempre antes de usar la presentación
15. Problemas frecuentes
16. Limitaciones conocidas
17. Referencia rápida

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

**Una clave de API de Anthropic.** Se obtiene en
[console.anthropic.com](https://console.anthropic.com) → *API Keys*. Es de **pago por uso**
y hay que tener saldo en la cuenta: la suscripción a Claude es otro producto y no sirve.

**Python 3.11 o posterior** y VS Code con las extensiones *Python* y *Python Debugger*.

Orden de magnitud del coste: convertir unos apuntes de 20 páginas cuesta céntimos; ver la
sección 13 para calcularlo con precisión.

---

## 3. Instalación paso a paso

Abre **la carpeta `pdf-a-pptx/`** como carpeta raíz en VS Code (*Archivo → Abrir carpeta…*).
Es importante abrir esa carpeta y no el repositorio entero: así se aplican su `.vscode/` y
su entorno virtual.

En la terminal integrada (*Terminal → Nueva terminal*):

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Después copia `.env.example` a `.env` y pega la clave dentro:

```
ANTHROPIC_API_KEY=sk-ant-...
```

El `.env` está excluido por `.gitignore`: nunca se sube al repositorio. Si prefieres no usar
`.env`, define la variable de entorno `ANTHROPIC_API_KEY` en tu sistema; el script busca en
los dos sitios.

Comprueba que todo está en su sitio:

```bash
python pdf_a_pptx.py --listar-modelos
```

Si aparece la lista de modelos de tu cuenta, la clave funciona.

---

## 4. La primera conversión

```bash
python pdf_a_pptx.py apunte.pdf
```

Verás algo así (cifras de ejemplo):

```
PDF: 18 páginas, 2.4 MB, ~1850 caracteres por página
Convirtiendo «apunte.pdf»: 18 páginas en 2 lote(s), modo «documento», modelo claude-sonnet-5.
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
| `claude-sonnet-5-5` | Equilibrio entre calidad, velocidad y coste |
| `claude-sonnet-5` | **Por defecto**; suficiente para apuntes y artículos |
| `claude-haiku-5-5` | El más rápido y económico; documentos sencillos |

**El esfuerzo (`--effort`)** es el control de cuánto piensa el modelo antes de responder:
`low`, `medium`, `high` (por defecto), `xhigh` y `max`. Más esfuerzo significa mejor síntesis
y mejores titulares, a cambio de más tiempo y más tokens.

En la práctica: empieza con el modelo por defecto y `high`. Si la presentación sale plana o
mal agrupada, sube de modelo antes que de esfuerzo.

> **Nota sobre `temperature`.** En los modelos de la generación 5.x la API eliminó
> `temperature`, `top_p` y `top_k`; `--effort` es lo que los sustituye. Si usas un modelo
> antiguo (`claude-3-5-sonnet-20241022`, `claude-opus-4-5`…) y rellenas `PARAMETROS_LEGADO`
> en la cabecera del script, sí se envían. Con un modelo 5.x se ignoran y el script lo avisa.

---

## 9. Ajustar el contenido de la presentación

```bash
python pdf_a_pptx.py apunte.pdf \
  --max-diapositivas 15 \
  --publico "alumnos de primero, sin base previa" \
  --tono "divulgativo, con ejemplos cotidianos" \
  --paginas 8-30
```

| Opción | Efecto |
|---|---|
| `--max-diapositivas` | Reparte un cupo entre los lotes y recorta al final si hace falta |
| `--publico` | Cambia el nivel de detalle y el vocabulario |
| `--tono` | Cambia cómo se redacta |
| `--idioma` | Idioma de la presentación (el script sigue hablándote en español) |
| `--paginas 8-30` | Convierte solo ese tramo: útil para saltarse portada y bibliografía |
| `--sin-notas` | No genera notas del ponente |
| `--sin-indice` / `--sin-cierre` | Quitan esas diapositivas |
| `--figuras` | Intenta llevar las imágenes del PDF a las diapositivas |

`--publico` es más efectivo de lo que parece: «alumnado de máster» y «alumnos de primero, sin
base previa» producen presentaciones distintas del mismo PDF.

Dos avisos sobre `--max-diapositivas`: es un **máximo**, no un objetivo (si el PDF da para
menos, saldrán menos), y se reparte entre los lotes. Si el modelo se pasa de su cupo, el
recorte final quita las últimas diapositivas, que son las del final del documento. Si ves que
pasa, sube `--paginas-por-lote` para que haya menos lotes y cada uno vea más contexto.

---

## 10. Los cinco tipos de diapositiva

El modelo elige el tipo según el contenido; no hay que pedirlo.

| Tipo | Aspecto | Cuándo lo usa |
|---|---|---|
| **portada** | Banda de color, título, subtítulo y tu autoría | Siempre, la primera |
| **sección** | Fondo de color con número grande | Al empezar un bloque temático |
| **contenido** | Título, subtítulo y puntos con tres niveles de sangría | El caso normal |
| **dos columnas** | Dos bloques con encabezado | Comparaciones, antes/después, ventajas/inconvenientes |
| **cita** | Texto grande en cursiva sobre fondo suave | Definiciones e ideas que deben quedar grabadas |
| **cierre** | Ideas para recordar y la leyenda de autoría | Siempre, la última |

Si una diapositiva de contenido se pasa de seis puntos, el script la parte en dos y añade
«(cont.)» al título de la segunda.

---

## 11. Editar el guion a mano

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
| `notas` | Notas del ponente (no se ven en la proyección) |
| `pagina` | Página del PDF de origen; la usa `--figuras` para buscar la imagen |

Puedes borrar diapositivas, reordenarlas, cambiar textos o añadir una a mano. Guarda y
reconstruye con `--desde-guion`. Si el JSON tiene un error de sintaxis, el script dice en
qué línea está.

---

## 12. Personalizar el diseño y la autoría

Todo está en el **bloque de configuración del principio del script**, antes del código:

- **`AUTORIA`** — nombre, departamento, correo y la leyenda del pie. Cámbialo una vez y vale
  para todas las presentaciones.
- **`DISENO`** — colores, tipografías, márgenes y las viñetas de cada nivel. El color
  principal también se puede cambiar por llamada con `--color 7A1F3D`; el de acento se
  calcula a partir de él.
- **`prompt_sistema`** — las diez reglas que recibe el modelo: longitud de los títulos,
  número de puntos, cuándo usar cada tipo de diapositiva, qué datos conservar literales. Es
  la palanca más potente: un cambio ahí afecta a todo lo que generes.
- **`MAX_PUNTOS_POR_DIAPOSITIVA`**, **`PAGINAS_POR_LOTE`**, **`REINTENTOS`** y los topes de
  tokens, por si quieres otro comportamiento por defecto.

La tipografía es Arial porque existe en los tres sistemas. Si la presentación es solo para tu
equipo, cámbiala en `DISENO` por la corporativa.

---

## 13. Coste y consumo de tokens

Al terminar, el script informa de los tokens de la sesión. **No los convierte a euros** a
propósito: las tarifas cambian y una cifra escrita en el código sería una cifra falsa.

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
convertir solo lo que te interesa. La cifra real de tu PDF la ves en la última línea del
informe: haz una primera prueba con `--paginas 1-10` antes de lanzar un documento entero.

---

## 14. Qué revisar siempre antes de usar la presentación

Las diapositivas las ha redactado un modelo de lenguaje. Acierta mucho, pero los fallos que
más molestan son los silenciosos. Antes de proyectar:

1. **Las cifras, fórmulas y unidades**, contrastadas con el PDF original. Es lo único que no
   se puede corregir «a ojo» después.
2. **Los titulares**: que afirmen lo que de verdad dice el documento y no una versión
   simplificada que cambie el sentido.
3. **Lo que falta.** El modelo descarta por su cuenta; comprueba que no ha dejado fuera algo
   que para ti era el núcleo del tema.
4. **Las notas del ponente**, si las vas a usar: se generan con el mismo criterio que el resto.

El pie dice «Generado con IA · Revisado por el autor»: la primera mitad la garantiza el
script, la segunda la pones tú.

---

## 15. Problemas frecuentes

| Síntoma | Causa y solución |
|---|---|
| `Falta la clave de API` | No hay `.env` o no tiene `ANTHROPIC_API_KEY`. Copia `.env.example` |
| `La clave de API no es válida` | Mal copiada (un espacio de más) o revocada. Vuelve a pegarla |
| `El modelo «…» no existe` | Identificador cambiado o sin acceso. Mira `--listar-modelos` |
| `No encuentro el fichero` | Ruta mal escrita. Arrastra el PDF a la terminal para pegarla |
| `«x.pdf» está protegido con contraseña` | Pásala con `--contrasena` o guarda una copia sin protección |
| `La petición es demasiado grande` | Baja `--paginas-por-lote` o usa `--modo texto` |
| `Límite de peticiones` | El script ya reintenta solo; si insiste, espera un minuto |
| `Problema de saldo o cuota` | Hay que cargar saldo en la cuenta de Anthropic |
| `La respuesta se corta` | Baja `--paginas-por-lote` o `--max-diapositivas` |
| `No puedo escribir «x.pptx»` | Lo tienes abierto en PowerPoint; ciérralo |
| Sale muy poca cosa del PDF | Puede ser escaneado: mira la primera línea del informe y prueba `--modo documento` con un modelo más capaz |
| Las figuras no aparecen con `--figuras` | Son vectoriales (habitual en LaTeX): solo se extraen imágenes de mapa de bits |
| Demasiado texto en una diapositiva | Baja `MAX_PUNTOS_POR_DIAPOSITIVA` en la configuración, o edita el guion |
| Se repiten ideas entre bloques | Sube `--paginas-por-lote` para que el modelo vea más contexto de una vez |

Con `-v` se ve el detalle de cada llamada, útil para saber dónde falla.

---

## 16. Limitaciones conocidas

- **Figuras vectoriales**: `--figuras` solo recupera imágenes de mapa de bits. En modo
  `documento` el modelo sí entiende las vectoriales y las describe en los puntos, pero no se
  pueden pegar en la diapositiva.
- **Tablas**: se resumen como texto, no se reconstruyen como tablas de PowerPoint.
- **Sin plantilla corporativa**: las diapositivas se dibujan desde cero sobre el diseño en
  blanco. Eso garantiza que se vean igual en cualquier equipo, pero no aplica una plantilla
  `.potx` existente.
- **Un PDF por ejecución**: para juntar varios documentos, únelos antes en un solo PDF.

---

## 17. Referencia rápida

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

# Dos fases
python pdf_a_pptx.py apunte.pdf --guion-salida guion.json
python pdf_a_pptx.py --desde-guion guion.json -o tema3.pptx --color 7A1F3D

# Diagnóstico
python pdf_a_pptx.py apunte.pdf -v
```

---

Rafael Puerto · Departamento de Ingeniería de Sistemas y Automática, UMH · r.puerto@umh.es
*Generado con IA · Revisado por el autor*
