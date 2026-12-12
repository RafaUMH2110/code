# Manual de «PDF2PPTXMulti»

App de escritorio para macOS (y Linux: ver [MANUAL_LINUX.md](../app-linux/MANUAL_LINUX.md)) que convierte un PDF —apuntes, un artículo, unas
transparencias— en una presentación de PowerPoint redactada, maquetada y con
notas del ponente.

Este manual cubre **la aplicación**. Si lo que buscas es usar el mismo motor
desde la terminal, está en [`../cli/MANUAL.md`](../cli/MANUAL.md).
Si lo que quieres es programarla o construir el `.app`, en
[`MANUAL_VSCODE.md`](MANUAL_VSCODE.md). Y si quieres entender cómo está hecha
por dentro, en [`docs/GUIA_APP_MACOS.md`](docs/GUIA_APP_MACOS.md).

---

## Índice

1. [Requisitos](#1-requisitos)
2. [Qué hace, en una página](#2-qué-hace-en-una-página)
3. [Antes de empezar](#3-antes-de-empezar)
4. [La ventana de un vistazo](#4-la-ventana-de-un-vistazo)
5. [El formulario, panel a panel](#5-el-formulario-panel-a-panel)
6. [El panel de trabajo](#6-el-panel-de-trabajo)
7. [Una conversión, de principio a fin](#7-una-conversión-de-principio-a-fin)
8. [Las herramientas](#8-las-herramientas)
9. [Las plantillas](#9-las-plantillas)
10. [Si el PDF viene de un PowerPoint](#10-si-el-pdf-viene-de-un-powerpoint)
11. [Los tipos de diapositiva](#11-los-tipos-de-diapositiva)
12. [Preferencias](#12-preferencias)
13. [Los menús](#13-los-menús)
14. [Atajos de teclado](#14-atajos-de-teclado)
15. [Qué revisar antes de usar la presentación](#15-qué-revisar-antes-de-usar-la-presentación)
16. [Problemas frecuentes](#16-problemas-frecuentes)
17. [Dónde está cada cosa](#17-dónde-está-cada-cosa)
18. [Carpeta «json»](#18-carpeta-json)
19. [Moodle, PDF, tiempos y coste](#19-moodle-pdf-tiempos-y-coste)
20. [Cambiar parámetros con la carpeta abierta, y figuras](#20-cambiar-parámetros-con-la-carpeta-abierta-y-figuras)
21. [Máximo automático y revisión](#21-máximo-automático-y-revisión)
22. [Unir, traducir y comparar](#22-unir-traducir-y-comparar)
23. [Gasto de la sesión, texto como entrada y cambios con palabras](#23-gasto-de-la-sesión-texto-como-entrada-y-cambios-con-palabras)

---

## 1. Requisitos

### 1.1 Hardware

| Qué | macOS | Linux |
|---|---|---|
| Equipo | Mac con **Apple Silicon** (M1 o posterior). No funciona en Mac con procesador Intel. | PC de 64 bits (amd64) |
| Disco libre | Al menos 500 MB para instalar y guardar presentaciones y caché | Igual |
| Red | Conexión a internet para redactar con el modelo | Igual |

### 1.2 Software

| Qué | Para qué | ¿Obligatorio? |
|---|---|---|
| **macOS 14 (Sonoma) o posterior**, o **Debian 13** en Linux | Ejecutar la app | Sí |
| **Permiso de macOS para abrirla** la primera vez (ver 1.3) | La app no está notarizada por Apple | Sí, en cada Mac donde se instale |
| **Una clave de API** de Anthropic, OpenAI o Google | Redactar las diapositivas | Sí, salvo para copiar un PowerPoint o montar un guion ya hecho |
| PowerPoint, Keynote o similar | Abrir el `.pptx` | Para ver el resultado |
| LibreOffice (solo Linux) | Ver las diapositivas reales y exportarlas a PDF | No |

**Python y las bibliotecas van dentro de la app**: no hay que instalarlos. Solo hacen falta si
la ejecutas desde el código, con Python 3.11 o posterior (ver [`MANUAL_VSCODE.md`](MANUAL_VSCODE.md)).
En Linux, el paquete `.deb` pide al sistema las bibliotecas que le faltan.

### 1.3 Abrirla la primera vez en un Mac

1. Abre el `.dmg` y arrastra la app a **Aplicaciones**. No la ejecutes desde el propio `.dmg`.
2. Ábrela. Si macOS la bloquea, cierra el aviso (sin llevarla a la Papelera).
3. Ve a **Ajustes del Sistema → Privacidad y seguridad**, baja hasta *Seguridad* y pulsa
   **Abrir igualmente**. En macOS 14 basta con **clic derecho → Abrir**.
4. Confirma. Las siguientes veces se abre con doble clic.

Si no aparece el botón, desde Terminal:

```bash
xattr -dr com.apple.quarantine "/Applications/PDF2PPTXMulti.app"
```

Si la copiaste a otra carpeta, cambia la ruta.

### 1.4 Qué se comprueba al arrancar

La app comprueba el procesador, la versión de macOS, las bibliotecas, que las carpetas de datos
y de salidas se puedan escribir, el espacio en disco, que esté instalada y que haya una clave.
Lo que **impide trabajar** sale en una ventana; lo que solo **deja sin una función** se anota en
el registro. La lista completa está en **Ayuda → Comprobar requisitos…**.

No se comprueban al arrancar la conexión a internet ni la validez de la clave: usa el botón
**Probar** de la clave, que no gasta tokens.

Si algo falla sin que la app lo esperase, sale una ventana con los detalles, que quedan además
en `errores.log` (**Ayuda → Abrir la carpeta de registros**).

---

## 2. Qué hace, en una página

Le das un PDF y te devuelve un `.pptx`. Por el camino:

1. **Mira el PDF**: cuántas páginas tiene, cuánto texto extraíble, si parece
   escaneado. Con eso decide si le manda al modelo el documento entero —que así
   *ve* las figuras— o solo su texto, que es más barato.
2. **Lo trocea en lotes** de páginas y pide al modelo (Claude, GPT o Gemini) un guion para cada uno,
   diciéndole en cada llamada qué diapositivas lleva ya generadas para que no
   se repita.
3. **Repasa lo que ha salido**: si se ha saltado páginas, las vuelve a pedir; y
   contrasta las cifras y siglas del guion con el texto del PDF,
   para marcar lo que no cuadre.
   También avisa de valores imposibles en el propio PDF (una IP con un octeto de
   2555, el 31 de abril…), sin corregirlos: aparecen en el registro como
   «Posibles erratas en el PDF original».
   Se apaga con la casilla «Contrastar con el PDF y avisar de erratas» (Modelo).
4. **Pide la portada, el índice y el cierre** con todo el contenido ya a la
   vista, que es cuando se puede titular bien.
5. **Monta el `.pptx`**: aplica la plantilla, reparte los puntos, mete las
   figuras que haya encontrado en el PDF y escribe las notas del ponente.

Nada de esto es obligatorio: puedes parar en el guion y corregirlo antes de
montar, pedir solo el guion, quitar las figuras, añadir preguntas de repaso o
convertir una carpeta entera de golpe.

**Lo único que hay que tener claro**: el texto lo redacta un modelo de lenguaje.
Acierta mucho, pero la responsabilidad de lo que proyectes en clase es tuya. El
§15 dice qué revisar siempre.

---

## 3. Antes de empezar

### 3.1 Qué hace falta

Lo de §1. Además, las claves: basta con una, la del proveedor del modelo que vayas a usar.
Es lo que paga las llamadas.
Qué se envía a cada proveedor y qué parámetros admite:
[`PROVEEDORES.md`](../PROVEEDORES.md).

### 3.2 La clave de la API

La app busca la clave en tres sitios, y puede usar **varias a la vez**:

| Dónde | Cómo se pone |
|---|---|
| **El llavero de macOS** | Preferencias → *Clave de API*. Es el sitio recomendado: la clave no queda en ningún fichero. |
| **El entorno** | `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` o `GEMINI_API_KEY` (también `GOOGLE_API_KEY`), y variantes como `ANTHROPIC_UMH_KEY` u `OPENAI_API_KEY_UMH`. |
| **Un fichero `.env`** | Junto a la app, con esas mismas variables (hay un `.env.example`). Está excluido del control de versiones. |

Cada proveedor usa sus claves. Si del proveedor del modelo elegido hay **más de
una**, aparece una fila **Clave** en el panel *Modelo* para
elegir cuál paga cada conversión; con una sola, esa fila se oculta porque solo
estorbaría. El botón **Probar** pregunta a la API si la clave sirve, y no gasta
tokens.

La clave **nunca se enseña entera**: ni en pantalla, ni en el registro, ni en la
orden que copia *Edición → Copiar la orden equivalente*. Solo se ve su nombre,
sin ningún trozo de la clave.

### 3.3 Arrancarla

Doble clic en el `.app`, o desde VS Code con la tarea de ejecución. La primera
vez conviene pasar por **Preferencias** (`Cmd+,`) y poner:

- la **clave**, si no está ya en el entorno;
- la **carpeta de salidas**, donde quieres que aparezcan las presentaciones;
- tus datos de **autoría**, que van al pie de las diapositivas.

---

### 3.4 Asistente de configuración

La primera vez que se abre la app **sin ninguna clave de API** sale un asistente de tres pasos: qué bibliotecas opcionales faltan (PyMuPDF y Pillow), la clave (se puede pegar y guardar en el llavero, y comprobar sin gastar tokens) y la carpeta de las presentaciones con la firma. *Saltar* lo cierra sin más. Quien ya tenía clave no lo ve. Se vuelve a abrir cuando quieras en **Ayuda → Asistente de configuración…**.

## 4. La ventana de un vistazo

La ventana tiene dos columnas:

- **Izquierda, el formulario**: seis paneles en dos columnas —*PDF de entrada*,
  *Diseño* y *Estructura y extras*, a un lado; *Modelo*, *Contenido* y *Dónde se
  guarda*, al otro— con todo lo que se puede ajustar. Con *Avanzado* desplegado,
  *Dónde se guarda* pasa a la primera para que las dos columnas sigan parejas.
  Se desplaza si no cabe.
- **Derecha, el trabajo**: los botones, la previsión de coste, el estado, la
  barra de progreso y el registro de lo que va pasando.

Puedes mover la división entre las dos arrastrándola.

**Lo que se toca poco va plegado**, para que la ventana no necesite todo el alto
de la pantalla. Pulsa en el título con ▸ para verlo:

| Panel | Se despliega | Contiene |
|---|---|---|
| PDF de entrada | **Páginas y contraseña** | Páginas, Contraseña (se abre sola si el PDF la pide) |
| Diseño | **Color y vista previa** | Color principal y la miniatura de la plantilla |
| Estructura y extras | **Repaso y opciones de figuras** | Hueco, SVG y preguntas de repaso |
| Modelo | **Avanzado** | Esfuerzo, parámetros del proveedor, tokens, lotes |
| Contenido | **Público, tono e instrucciones** | Los tres cuadros de texto |
| Dónde se guarda | **Nombre y guion** | Nombre del fichero y guardar el guion |

Plegada, cada sección dice al lado lo que lleve puesto (*páginas 8-30*, *con
instrucciones*…), y la app recuerda cuáles dejaste abiertas. *Ecuaciones
editables* solo aparece al marcar *El PDF viene de un PowerPoint*.

**La primera vez** la ventana se abre centrada y con el ancho necesario para ver
el formulario en sus dos columnas (todo el que haya, si la pantalla es pequeña).
Después se abre donde y como la dejaste.

**Todo lo que pongas se guarda solo.** Al cerrar y volver a abrir, el formulario
está como lo dejaste. *Edición → Restablecer los parámetros* lo devuelve a los
valores de fábrica.

**Arrastrar y soltar**: suelta un `.pdf` en cualquier parte de la ventana y se
carga; un `.json` lo abre como guion; un `.pptx` lo usa para crear una plantilla.
La ventana se ilumina mientras arrastras para avisarte de que lo va a aceptar.

**Tema claro u oscuro**: sigue al del sistema y cambia en caliente si cambias el
del Mac.

---

## 5. El formulario, panel a panel

### 5.1 PDF de entrada

| Campo | Qué hace |
|---|---|
| **Fichero** | El PDF a convertir. Arrastra uno, escribe la ruta o pulsa *Elegir…* |
| *(línea de datos)* | En cuanto cargas un PDF: páginas, tamaño, caracteres por página y un aviso si parece escaneado. |
| **Páginas** | Un tramo, como `8-30`. Vacío = todas. Útil para probar con las diez primeras antes de lanzar un documento entero. |
| **Contraseña** | Solo si el PDF está protegido. No se guarda. |

Si la línea de datos dice **«parece escaneado»**, el PDF no tiene texto
extraíble: habrá que leerlo en modo *documento*, que cuesta más, y aun así el
resultado dependerá de lo legible que esté.

### 5.2 Dónde se guarda

| Campo | Qué hace |
|---|---|
| **Carpeta** | Dónde van las presentaciones. **Déjala vacía** y cada una se guarda junto a su PDF. *Abrir* la enseña en el Finder. |
| **Nombre** | El del `.pptx`. Vacío = el del PDF. |
| **Guardar también el guion en JSON** | Deja el guion junto a la presentación, para revisarlo o volver a montarlo después sin gastar tokens. |

> **Planificar antes de redactar** y **Repasar el guion antes de montar** ya no
> están aquí: son pasos de la conversión y viven en el grupo **Modelo**, encima
> de *Avanzado*.
> - *Planificar*: una llamada más lee el documento entero y reparte el contenido antes de redactar (bloques, qué diapositivas hay, qué figuras, tablas y ejemplos no pueden faltar). Cuesta más; desmarcada por defecto.
> - *Repasar*: abre el panel de repaso (§8.2) en cuanto el guion está listo.

**Nunca se sobrescribe nada.** Si el nombre ya existe, se añade `-1`, `-2`…

### 5.3 Contenido

| Campo | Qué hace |
|---|---|
| **Idioma** | En el que se redacta; puede no ser el del PDF. Desplegable con *Español* e *Inglés*; con **Otro…** se escribe cualquier otro. Debajo se lee la **etiqueta de idioma** que llevarán los textos del `.pptx` (`es-ES`, `fr-CA`…, la que usa PowerPoint para el corrector); si el idioma escrito no se reconoce, avisa al momento con un ⚠ en vez de esperar al registro. |
| **Público** | Cambia el nivel de detalle y el vocabulario: «alumnado de primero», «profesionales del sector», «jurado de un TFG». |
| **Tono** | «docente, claro y concreto», «divulgativo», «técnico y seco». |
| **Instrucciones adicionales** | Instrucciones libres para *esta* presentación: «define cada término la primera vez», «no uses ejemplos de automoción». Se añaden al final del prompt, donde más pesan, y mandan sobre el resto si algo se contradice. |
| **Perfil** | Público, tono, instrucciones adicionales y —si quieres— las opciones de la presentación, guardados juntos (§8.12). |

**Público, Tono e Instrucciones adicionales son cuadros de varias líneas**: el texto se ajusta al ancho en vez de desplazarse en una sola línea, y cada cuadro saca su propia barra de desplazamiento cuando lo que escribes no cabe. *Tab* pasa al campo siguiente. En Público y Tono los saltos de línea se leen como espacios; en Instrucciones adicionales se respetan.

«Bloques», «Repaso», «Además», las casillas y las figuras están en el grupo de al lado, **Estructura y extras**.
| **Bloques** | Bloques temáticos fijados de antemano (§8.3). |
| **Repaso** | Preguntas de repaso (§8.4). |
| **Además** | Guion de clase y resumen en Markdown (§8.5). |

Y cuatro casillas:

- **Notas del ponente** — lo que se dice y no se proyecta. Déjala puesta: es
  donde acaba la mitad del valor de la conversión.
  Las diapositivas que crea o parte el programa (figuras sin sitio, continuaciones de tabla o
  código) y las que el modelo deje sin ellas se completan después con una petición adicional,
  con un coste pequeño; las de solo figura envían también la imagen. Revísalas.
- **Índice** — la diapositiva de índice, tras la portada.
- **Cierre** — la diapositiva de cierre, con las ideas para recordar.
- **Llevar las figuras del PDF a las diapositivas** — busca esquemas, gráficas,
  tablas y fotos en la página de origen de cada diapositiva y lleva la mejor.
  Descarta logotipos, cabeceras y párrafos enmarcados, y no repite la misma
  figura dos veces. Una franja de título con logotipo no es figura; un par de
  gráficas con un mismo pie (la versión en PNG y la vectorial) se lleva como una
  sola; el recorte deja un pequeño margen para no cortar flechas ni etiquetas; y
  las figuras que el modelo no ha asignado a ninguna diapositiva van a la libre de su
  página con la que más palabras comparten (el pie y el texto del propio dibujo,
  como los títulos de ejes y las leyendas), y solo si no hay afinidad, por orden;
  los recortes de ecuación llevan la fórmula entera (sumatorios con sus límites, integrales)
  y nada de las frases de al lado;
  el pie no entra en la imagen: si el pie es el título de la diapositiva, se usa
  sin «Figura N.» y sin pasar de una frase. Si el modelo pide varias de la misma página para una
  diapositiva (por ejemplo «antes y después»), llevan hasta **tres** figuras,
  colocadas en fila o en columna según la forma del hueco, sin pisarse; en el
  JSON del guion van en `figuras_extra`.
- **Título de la portada y figuras sin inventar.** Al redactar la portada, el modelo ve el comienzo
  de la primera página del PDF y usa el título que el documento trae, en vez de inventarse uno. Y de
  una figura cuenta solo lo que dice el texto (su pie, el párrafo que la explica): no interpreta
  colores, marcas ni objetos de la imagen que el texto no explique. Como cambian las
  instrucciones al modelo, lo que tenías en la caché no se reutiliza: se vuelve a redactar.
  La cabecera que se repite en todas las páginas («Tecnologías de control · …») no se toma por
  título: se descarta, y se señala la línea de letra más grande de la portada.
- **Detección de figuras más rápida.** El texto de las ecuaciones se examina una sola vez por palabra
  y los PNG se guardan con compresión normal en vez de «optimizada»: mismo resultado y mismo tamaño,
  un 20 % menos de tiempo en la detección de figuras de un PDF de siete páginas.
- **Preferencias sin recortes.** Los botones, los desplegables y las etiquetas de la ventana de
  Preferencias miden lo que pide su letra, así que en macOS ya no salen cortados («Guardar en el
  llavero», «Borrar del llavero», «Presentaciones generadas:»).
- **Figuras completas.** El SVG que lleva cada figura vectorial (el que enseñan Keynote y
  PowerPoint en lugar del PNG) cubre ahora lo mismo que el PNG: antes perdía el borde de arriba, el
  título de la gráfica y la mitad ráster de una figura doble. Y un esquema pequeño con su «Figura N»
  debajo (un lazo de realimentación de una línea de alto) es una figura con su pie, con las etiquetas
  de los extremos (`r(t)`, `y(k)`), no una ecuación.
- **Figura de una diapositiva de columnas.** Una diapositiva de columnas o de tabla no lleva figura.
  Si la figura trata de una de ellas, va a una diapositiva propia justo detrás, en vez de a otra de
  la misma página que habla de otra cosa.
- **Marcadores de PowerPoint de verdad.** Los títulos (y el texto principal de las
  diapositivas de contenido) son marcadores del diseño de la plantilla, no cuadros
  sueltos: aparecen en la vista Esquema, los lectores de pantalla los leen como
  título y «Restablecer» los recoloca. Si la plantilla no tiene un diseño con
  título, se usan cuadros de texto como antes. Una diapositiva que el programa añade
  para una figura sin sitio ya no repite el título de la anterior.
  - **Dejar un hueco en vez de la imagen** (debajo, solo activa con la anterior)
    — marca dónde iría cada figura con un recuadro de su forma y la página de la
    que sale, para pegarla tú a mano. La maqueta queda igual.
  - **Esquemas vectoriales también como SVG** (solo con figuras, y no con el
    hueco) — los esquemas dibujados con trazos (GRAFCET, diagramas de bloques,
    gráficas) y las ecuaciones se meten además como SVG: en PowerPoint se amplían sin perder
    nitidez y se pueden editar con «Convertir en forma». La imagen sigue ahí como
    alternativa para Keynote, Google Slides y versiones antiguas. Necesita
    PyMuPDF; sin él, todo va como imagen y no hay error. Una figura recortada o
    sustituida a mano va solo como imagen. El fichero crece unos 20 KB por figura.
  - **Ver las figuras…** — abre la galería (§8.1).

### 5.4 Modelo

Si no hay ninguna clave de API del proveedor elegido, sale un **mensaje de error**
al elegirlo y queda en rojo bajo *Proveedor* («Falta la clave de API de …»), con
el botón **Añadir clave…**, que abre las Preferencias por ese proveedor.

| Campo | Qué hace |
|---|---|
| **Clave** | Qué cuenta paga esto. Solo aparece si tienes más de una (§3.2). |
| **Proveedor** | *Anthropic*, *OpenAI* o *Google*. Al cambiarlo, la lista de **Modelo** enseña solo los suyos y vuelve al último que usaste de ese proveedor. |
| **Modelo** | Los del proveedor elegido; el desplegable dice para qué va bien cada uno. Se puede escribir otro a mano (`gpt-…`, `gemini-…`, `claude-…`) y el proveedor se ajusta solo. |
| **▸ Avanzado** | Pliega o despliega **Esfuerzo**, los parámetros del proveedor, **Máx. tokens**, **Páginas por lote** y **Máx. diapositivas**, que casi nunca se tocan. Plegado (de fábrica) resume sus valores a la derecha («high · 16.000 tokens · 12 págs./lote · 30 diap.»). La app recuerda cómo lo dejaste. |
| **Esfuerzo** | Cuánto piensa antes de responder. Los niveles dependen del modelo (de *None* o *Minimal* a *Max*). En la orden equivalente y en el script va en minúscula (`--effort high`). |
| **Detalle del PDF** | OpenAI y Google: con cuánta resolución mira las páginas. *Low* es más barato; *High* lee mejor la letra pequeña. |
| **Verbosidad** | Solo OpenAI: cuánto se extiende al redactar. |
| **Servicio** | OpenAI (algunos modelos) y Google: *Flex* cuesta la mitad, tarda más y puede ser rechazado (se reintenta). |
| **Modo Pro** | Solo OpenAI: razona más y gasta más tokens. |
| **Máx. tokens** | Tope de salida por llamada. Debajo se dice cuánto admite el modelo elegido y lo que cuesta; si te pasas, se ajusta solo. |
| **Lectura** | `auto` (decide el programa), `documento` (el modelo ve las figuras y las explica) o `texto` (solo el texto, más barato). |
| **Páginas por lote** | Cuántas van en cada llamada. Menos páginas = más detalle y más llamadas. |
| **Máx. diapositivas** | Orientativo, sin contar portada, índice ni cierre: se le pide al modelo, pero no se descarta nada, y las continuaciones de código y tablas y las figuras sin sitio pueden superarlo (la app avisa de cuántas salen). «Automático» (0) lo ajusta a cada PDF. Si tenías guardado el 30 de versiones anteriores, la primera vez que abres esta versión pasa a Automático; si luego eliges un número, se respeta. |

Los de Anthropic, de más capaz a más económico (los de OpenAI y Google están en
[`PROVEEDORES.md`](../PROVEEDORES.md)):

| Modelo | Para qué |
|---|---|
| `claude-opus-5-5` | El más capaz; PDF densos o con mucha figura |
| `claude-opus-5` | Muy capaz; buen criterio de síntesis |
| `claude-sonnet-5-5` | Por defecto: va bien para apuntes y artículos |
| `claude-sonnet-5` | El anterior por defecto |
| `claude-haiku-5-5` | El más rápido y económico; PDF sencillos |

### 5.5 Diseño

| Campo | Qué hace |
|---|---|
| **Plantilla** | Cuál de las instaladas (§9). *Desde .pptx…* crea una nueva a partir de una presentación tuya (§8.11). |
| **Color** | Cambia el color principal solo para esta conversión. Sin marcar, manda el de la plantilla. |
| *(vista previa)* | Una miniatura de cómo queda una diapositiva de contenido, y debajo la descripción de la plantilla. |

Si la plantilla pide una tipografía que no tienes instalada, la miniatura lo
dice y usa una parecida para dibujarse. **La presentación la pedirá igualmente**:
quien la abra con esa tipografía la verá como toca.

---

## 6. El panel de trabajo

**Los cuatro botones.** *Convertir* hace todo; *Solo el guion* para en el JSON, sin
montar nada; *Regenerar* (también con «El PDF viene de un PowerPoint», donde no reutiliza lo leído de las ecuaciones) repite todo el proceso con el mismo PDF y las opciones
que haya ahora (por si has cambiado alguna), **sin reutilizar la caché ni ningún
guion anterior**: borra lo guardado de esa conversión, vuelve a pedirlo todo a la
API y cuesta lo mismo que una conversión nueva (guarda lo nuevo en la caché);
*Cancelar* detiene lo que esté en marcha.

Cuando *Solo el guion* termina, bajo el resumen aparece **Repasar el guion**: abre ese guion en el
panel de repaso para borrar, ordenar o corregir diapositivas y montar la presentación, sin volver a
llamar al modelo. Desaparece al empezar otra conversión o cambiar de PDF.

**La previsión**, justo debajo:

```
Previsión: 24 página(s) en 2 lote(s) · Modo «documento» · entre 0,12 y 0,25 $ (con haiku-5-5, ~0,01 $) · ~21 diapositivas (16–27)
```

**El número de diapositivas** va al final de la previsión, con su horquilla y contando
portada, índice y cierre. Se calcula con la mediana de diapositivas por página de tus
últimas conversiones (historial); sin historial parte de la densidad de texto del PDF
(un PDF que ya es una presentación da casi una por página; unos apuntes densos, menos de
la mitad). Si el *Máximo de diapositivas* es bajo para ese PDF, la previsión avisa y aparece
**Subir el máximo a N** debajo, que lo ajusta con un clic.

Es un cálculo local, sin llamar a la API, y se recalcula sola al cambiar de
modelo, de modo, de rango de páginas o de cupos. Va como horquilla a propósito:
depende de cuánto texto tenga de verdad cada página y de lo que el modelo decida
escribir. **El coste real sale al terminar.**

Si ya has convertido antes, añade también **cuánto tardará** («~3 min según tu
historial»): la mediana de segundos por página de tus últimas conversiones (con el
mismo modelo, si lo hay) por las páginas que vas a procesar. Sin historial no
inventa nada.

Si has puesto un **aviso de coste** (Preferencias → *Valores por defecto*) y la
previsión lo supera, lo dice con un «⚠» en la misma línea y, al pulsar
*Convertir* o *Solo el guion*, **pide confirmación** antes de gastar. Hay dos: por
conversión, y por mes (suma lo ya gastado este mes, que sale del historial, más
la previsión). Se compara con el extremo alto de la horquilla. Cero = sin aviso.

El aviso solo avisa; el **tope de coste** (Preferencias → *Valores por defecto* →
*Parar la conversión si pasa de*) **para** la conversión durante el trabajo: antes de
cada llamada al modelo se mira lo gastado y, si llega al tope, se detiene con un
mensaje («Parada por el tope de coste: llevas 2,00 $ y el tope es de 1,50 $»), sin
escribir la presentación. Lo ya generado queda en la **caché** (§8.9): si subes o
quitas el tope y repites la conversión, sigue desde donde se quedó sin volver a
pagar los lotes hechos. El margen es, como mucho, una llamada. Vale también para
una cola de PDF (suma lo de todos) y en la línea de órdenes es `--tope-coste`.
Cero = sin tope.

**El registro** cuenta lo que va pasando, incluidos los avisos: páginas que no
han dado diapositiva, diapositivas sin notas, cifras que no cuadran con el PDF.
Se puede copiar entero desde *Edición*.

Empieza con «Inicio: fecha y hora» y acaba con «Fin: fecha y hora · Tiempo
total», también si se cancela o falla. Mientras convierte, la línea de estado
(el punto de color de la columna de Convertir) suma el **tiempo transcurrido**
(«Lote 1/2 (págs. 1-12) · 1 min 05 s · quedan ~1 min») y al terminar deja el total («Listo · 12
diapositivas · tiempo total 1 min 05 s»).

El «quedan ~…» aparece en cuanto hay un paso hecho y se calcula con el ritmo de
esa misma conversión, no con una media; es una orientación, no un cronómetro.

Con *Repasar el guion antes de montar*, la conversión se parte en dos: las
consultas al modelo y, después de revisar, el montaje. El tiempo que pasas
revisando **no cuenta**; el de las consultas **se conserva** y se suma al del
montaje. El registro sigue en el mismo sitio y la segunda parte empieza con
«Reanudado: fecha y hora». El historial anota ese mismo total.

**Al terminar**, se encienden *Abrir presentación* y *Mostrar en el Finder*. Si
tienes puesta la preferencia correspondiente, la presentación se abre sola.

**La tarjeta de resultado** aparece entre la barra de estado y el registro con
lo que ha salido: diapositivas, figuras (y cuántas llevan SVG), coste y tiempo.
Si la conversión ha dejado avisos —páginas sin diapositiva, diapositivas sin notas,
cifras o siglas que no están en el PDF…— sale un botón **Ver N avisos** que los
despliega agrupados, y **Copiar avisos** los deja en el portapapeles. Son los
mismos que están en el registro, pero juntos y sin tener que buscarlos. Con
*Repasar el guion antes de montar*, la tarjeta suma los avisos de las dos partes.
La tarjeta se oculta al empezar otra conversión.

**El aviso de fin.** Si la ventana está detrás de otra cuando termina (o falla)
una conversión, el icono del Dock bota y, si el sistema lo permite, sale una
notificación; al pulsarla vuelves a la app. Con la ventana al frente no se avisa
de nada. Se apaga en Preferencias → *Valores por defecto* → *Avisar al terminar
si la ventana está detrás*.

**Ver las diapositivas sin salir de la app.** Al terminar una conversión (también
la de un guion repasado o la de *Construir desde un guion*), junto a *Abrir
presentación* se activa **Ver diapositivas…**. Abre una cuadrícula de miniaturas,
dibujadas con los colores y la tipografía de la plantilla y con el texto real de
cada diapositiva; al pulsar una se ve en grande, con sus notas del ponente, su
página del PDF y los avisos de verificación (⚠). Es una vista **aproximada**: no
incluye figuras, tablas ni la portada, y no usa PowerPoint. Sirve para ver el
reparto del contenido y los títulos; el resultado exacto es el `.pptx`. En Linux con
LibreOffice se ven además las diapositivas reales
(ver [MANUAL_LINUX.md](../app-linux/MANUAL_LINUX.md)).

---

## 7. Una conversión, de principio a fin

1. **Arrastra el PDF** a la ventana. Aparecen sus datos y la previsión de coste.
2. **Mira la previsión.** Si el modelo caro no compensa para este documento, se
   ve aquí, antes de gastar nada.
3. **Ajusta el contenido**: idioma, público, tono. Si das esta asignatura todos
   los años, guárdalo como perfil y ya no lo vuelves a escribir. El idioma no
   solo decide en qué se redacta: se **etiqueta** en el .pptx (diapositivas,
   notas del ponente y propiedades del documento), así PowerPoint corrige con el
   diccionario de ese idioma y no subraya en rojo un texto bien escrito. Vale
   cualquier idioma: elige «Otro…» y escribe su nombre («Francés», «Català»,
   «English UK») o un código («fr-FR», «pt-BR»). Si no lo reconoce, el registro
   lo avisa y los textos salen sin etiqueta.
4. **Decide los bloques** si el PDF trae índice (§8.3). Es lo que evita que
   salgan veinte diapositivas con la misma etiqueta de sección.
5. **Mira las figuras** con *Ver las figuras…* y descarta lo que no sirva.
6. **Marca «Repasar el guion antes de montar»** si es material para clase.
7. **Convertir.** El registro va contando; la barra avanza por lotes.
8. **Repasa el guion** en el panel que se abre: corrige lo marcado con ⚠, rehaz
   lo que no convenza, reordena, borra. Luego *Montar la presentación*.
9. **Abre el `.pptx`** y revisa lo del §15 antes de usarlo.

---

## 8. Las herramientas

### 8.1 Galería de figuras

Botón **Ver las figuras…** del panel *Contenido*, activo cuando hay un PDF
cargado (salvo con «El PDF viene de un PowerPoint»). Si aceptas la selección, se marca
*Llevar las figuras del PDF a las diapositivas*; si cancelas, nada cambia.

Enseña **todas** las candidatas que detecta el motor, cada una con su miniatura,
su página, su tamaño y su puntuación. Sobre cada una puedes:

- **Descartar** — no se usará en ninguna diapositiva.
- **Usar esta de la página** — cuál es la buena, cuando una página tiene varias.

Abajo, dos botones para no ir una por una: **Descartar todas** —la presentación
sale sin ninguna imagen del PDF— y **No descartar ninguna**, que las devuelve
todas.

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
Computer Modern, STIX…) se ofrecen también como figuras, con el tipo «ecuación»: se recorta cada
una con sus fracciones, sus radicales y su recuadro. Valen como figura de una página solo si no hay
nada mejor: un esquema o una imagen de esa página siempre pasan por delante. Van como imagen
(PNG), salvo que marques **Ecuaciones editables (usa el modelo)**, en el panel del PDF de entrada.

Con esa casilla marcada, una figura que sea una fórmula **ya escrita en el texto de una
diapositiva de la misma página** no se repite: el texto ocupa su sitio y el registro dice cuántas se han omitido.

También se reconocen las igualdades cortas con una fracción, como `G(s) = 1/(s(s−1))`, aunque no
estén en una fuente matemática. Las bandas de color de un título (franjas de lado a lado sin
columnas) no se toman como figura.

**Qué hace esa casilla en la conversión normal:**

- **En el texto:** se pide al modelo que escriba cada expresión en LaTeX entre signos de dólar, y al
  montar sale como ecuación de PowerPoint dentro de la frase. En el repaso del guion la verás como
  `$T=0.5$`; puedes corregirla ahí. En las tablas queda como texto.
- **En las figuras** (si las llevas): el modelo lee cada fórmula recortada del PDF y la escribe como
  ecuación en el mismo sitio. Las que no lea con seguridad, las que formen parte de un esquema y las
  recortadas o sustituidas a mano se quedan como imagen.
- Keynote, Google Slides y LibreOffice enseñan la fórmula en texto o como imagen.
- Al marcarla o desmarcarla con un guion ya guardado en la caché, no se vuelve a pedir entero: al
  marcarla solo se envían los textos con fórmulas para escribirlas en LaTeX (sin el PDF); al
  desmarcarla no se llama al modelo. «Regenerar» sí lo pide todo de nuevo.

Si una página tiene varias, la galería las
enseña todas y se elige cuál usar. Los rectángulos invisibles que PowerPoint añade al exportar a
PDF alrededor de los cuadros de texto no cuentan como dibujo: antes unían todo el contenido de la
diapositiva en una sola región del 97 % de la página, que se descartaba, y por eso casi no se
encontraba ninguna figura en las diapositivas con ecuaciones.

La búsqueda rasteriza cada región, así que en un PDF largo tarda: va en su propio
hilo, con barra de progreso y botón de parar, y la ventana se puede cerrar
mientras busca.

Las decisiones se guardan por la **huella visual** de cada figura, no por su
posición, así que siguen valiendo si se vuelve a analizar el PDF. Eso sí: son de
*ese* documento y se olvidan al cargar otro.

### 8.2 Panel de repaso

El corazón de la aplicación. Se abre si marcas **Repasar el guion antes de
montar**, en cuanto el guion está redactado y verificado, antes de montar nada.

**A la izquierda**, la lista de diapositivas con una **miniatura** de su figura
(un recuadro vacío si no lleva ninguna), su número, tipo y página. Si la
verificación encontró algo raro, la fila va en color de aviso y con **⚠** delante
del número; arriba se dice cuáles son (pulsa el número para ir a ella) y el repaso
se abre en la primera.

**A la derecha**, todo lo editable de la diapositiva elegida:

| Campo | Notas |
|---|---|
| **Tipo** | Contenido, dos columnas, separador de sección o cita. Lo que se enseña debajo cambia con él. |
| **Página** | De la que sale; es de ahí de donde se toma su figura. |
| **Título**, **Subtítulo**, **Sección** | |
| **Puntos** | Una línea por punto. **Dos espacios de sangría = un nivel más.** En «dos columnas» hay un cuadro por columna. |
| **Código** | Solo si la diapositiva trae un listado. Se escribe tal como saldrá, con su sangría. |
| **Tabla** | Solo si trae una tabla. Una fila por línea, celdas separadas por `\|`; la primera es la cabecera. |
| **Remate** | Frase de cierre; algunas plantillas la ponen en una banda. |
| **Notas** | Lo que dice el ponente. |

Y cuatro acciones sobre la figura y el texto:

- **En esta diapositiva no pongas figura.**
- **Elegir otra figura…** — las de esa página, para escoger.
- **Usar una imagen mía…** — sustituye la del PDF por un fichero tuyo (PNG,
  JPEG, GIF, BMP o TIFF, hasta 25 MB). Se guarda **la ruta, no una copia**: si
  rehaces el diagrama y vuelves a montar, sale la versión nueva.
- **Recortar…** — arrastra sobre la figura para quedarte con un trozo. Lo de
  fuera se vela y debajo dice con qué porcentaje te quedas. El recorte se guarda
  en proporciones, no en píxeles, así que sigue valiendo si la figura se vuelve
  a extraer.

**La miniatura enseña siempre lo que va a acabar en el `.pptx`**, ya recortado.

**Rehacer esta…** pide otra versión solo de esa diapositiva. Primero eliges qué
cambiar —más concreta, con menos texto, más sencilla, con más profundidad, otro
titular, lleva demasiado— o lo escribes con tus palabras. Es una llamada corta:
solo viaja la página de la que salió, no el documento entero. Lo que decidiste a
mano (página, bloque, figura) no lo toca el modelo.

Abajo: **subir**, **bajar**, **duplicar** y **borrar**. Al pulsar *Montar la
presentación* se construye el `.pptx` **sin volver a llamar a la API**. Cancelar
no toca nada: el panel trabaja sobre una copia.

### 8.3 Bloques temáticos

Botón **Bloques…** del panel *Contenido*.

Sin bloques, el modelo decide lote a lote dónde empieza un tema, y en un
documento largo eso sale mal de dos maneras: diez bloques distintos, o uno solo
repetido como etiqueta en las veinte diapositivas.

**«Tomarlos del índice del PDF»** los saca de los marcadores del documento —los
escribió quien lo hizo, así que son la mejor fuente posible—, solo los de primer
nivel. Si el PDF no los trae, los escribes a mano, uno por línea.

Con los bloques fijados: el prompt los lista y prohíbe inventarse otros; a cada
lote se le dicen solo los que caen en sus páginas; y al terminar se avisa de las
secciones con un título que no estaba y de los bloques que no se abrieron.

Son de ese documento: al cargar otro PDF se olvidan.

### 8.4 Preguntas de repaso

Fila **Repaso** del panel *Contenido*: cuántas por bloque, y a dónde van.

Salen **del guion ya escrito, no del PDF**. Es la diferencia que importa: si
algo estaba en el documento pero no se contó en clase, no se pregunta.

Cada una lleva cuatro opciones y una sola correcta, con las tres falsas
verosímiles. Cuando algo se entiende mejor razonándolo que eligiendo, sale como
pregunta abierta para lanzarla en clase.

**La respuesta no se proyecta**: va a las notas del ponente, con su
justificación. Una diapositiva que enseña la pregunta y la respuesta a la vez no
sirve para preguntar nada.

| Destino | Qué hace |
|---|---|
| al final del `.pptx` | Un separador «Preguntas de repaso» y una diapositiva por pregunta |
| en un `.md` aparte | Enunciados arriba, respuestas al final, junto al `.pptx` |
| las dos cosas | Lo uno y lo otro |

### 8.5 Guion de clase y resumen

Fila **Además** del panel *Contenido*. No cuestan ninguna llamada más: la
conversión ya ha pagado lo caro.

- **Guion de clase** (`-guion-de-clase.md`) — para ti mientras expones: cada
  diapositiva con sus notas citadas **antes** de lo que se proyecta (que ya se
  está viendo) y la página del PDF de la que sale. Dice cuáles se quedaron sin
  notas.
- **Resumen** (`-resumen.md`) — para quien asistió: lo expuesto, sin notas ni
  páginas, con índice y tu pie de autoría. Markdown corriente, para subirlo tal
  cual a isa.umh.es o a GitHub Pages.

### 8.6 Convertir una carpeta

**Archivo → Convertir una carpeta…** (`Cmd+Shift+F`). Coge todos los PDF de una
carpeta y los convierte seguidos con los parámetros que tengas puestos en la
ventana.

La ventana que se abre solo **prepara**: lista los PDF que va a convertir (y en
qué subcarpeta está cada uno) y deja marcar «Incluir las subcarpetas» y «Enviar
por lotes».

**Se pueden excluir ficheros.** Cada PDF lleva una casilla, marcada por norma;
desmarca los que no quieras convertir (el enunciado antiguo, un duplicado…) y no
se convierten ni se pagan. **Espacio** marca o desmarca los seleccionados, y
**Marcar todos**, **Quitar todos** e **Invertir** cambian la lista de golpe. El
botón pasa a **Convertir (N)** con los que entran y se apaga si no queda
ninguno. Lo excluido se recuerda al marcar o desmarcar *Incluir las subcarpetas*. Al pulsar **Convertir** esa ventana se cierra y la conversión sigue
en la ventana principal.

**Dónde quedan las presentaciones.** Todas se guardan en
`<carpeta elegida>/pptx`, con el nombre de cada PDF; la carpeta `pptx` se crea si
no existe. Vale aunque tengas una carpeta de salidas en las preferencias, y con
las subcarpetas también: hay una sola `pptx`, en la carpeta elegida (si dos PDF se
llaman igual, el segundo sale como `nombre-1.pptx`).

**Figuras de cada PDF.** La columna **Figuras** de la ventana tiene un botón
**Ver figuras…** por PDF. Abre la galería (§8.1) de ese PDF para descartar las que
no quieras o elegir la buena de una página. El botón resume lo decidido
(«2 descartada(s)»), y cada decisión vale solo para su PDF. Al aceptar se activa
la casilla «Figuras» de la conversión. La galería usa la contraseña y el rango de
páginas del formulario principal. «Repetir los de la carpeta que no salieron»
conserva estas decisiones.

Mientras convierte:

- **Abajo a la izquierda, en la barra de estado**, qué se está haciendo
  («Convirtiendo 3 de 7 · tema2.pdf») y una barra con los ficheros hechos.
- **En el registro** de la derecha, todo lo que cuenta el motor fichero a
  fichero (✓ los que salen, ⚠ los que fallan) y, al final, el resumen: cuántos
  se han convertido, cuánto ha costado y cuánto ha tardado.
- Mientras dura, el resto de conversiones están bloqueadas y **Cancelar** (el de
  siempre) la para.

Detalles:

- **Un fichero que falla no para la cola.** Se anota en el registro y se sigue.
- **Archivo → Repetir los de la carpeta que no salieron** reintenta solo esos
  (y los que quedaron sin hacer si cancelaste), con los mismos parámetros; los
  que salieron bien están en la caché y no se vuelven a pagar. Solo está activo
  cuando la última carpeta dejó algo sin convertir.
- Solo el primer nivel por norma; **Incluir las subcarpetas** baja a ellas. Se
  saltan los ocultos y los temporales.
- **Cancelar** deja terminar el fichero en curso en vez de cortarlo, para no dejar
  un `.pptx` a medias. Lo ya convertido se conserva.
- Si hay **tope de coste** en las preferencias y se alcanza, la cola se para y el
  registro lo dice, con lo que llevas gastado.
- En modo lote, hasta que el envío vuelve la barra de estado cuenta en qué ronda
  va; después avanza fichero a fichero, mientras se montan las presentaciones.

### 8.7 Modo lote

Casilla **Enviar por lotes** en esa misma ventana. Manda el trabajo por la API de
lotes del proveedor del modelo: **la mitad de precio** a cambio de no responder al momento
—casi siempre menos de una hora, el tope son 24—.

Se manda por rondas: la ronda *k* es el lote *k* de **cada** PDF. Con diez PDF de
cuatro lotes son cinco envíos en vez de cincuenta llamadas, y ninguno pierde el
contexto de los suyos.

Dos diferencias: **no se repescan** las páginas que se queden sin diapositiva
(el aviso sigue saliendo), y si una petición falla, el resto de la ronda sigue.
Cancelar cancela el envío **en la API**, no solo aquí.

Con OpenAI y Google se sube un fichero con las peticiones (el PDF va dentro) y se
borra al recoger los resultados. Si cancelas o cierras la app antes, puede quedarse
en tu cuenta: bórralo desde la consola del proveedor.

### 8.8 Historial de conversiones

**Archivo → Historial de conversiones…** (`Cmd+Shift+H`).

Qué convertiste, con qué modelo, cuántas diapositivas, cuánto costó y dónde
quedó, con el **total del mes** arriba. Doble clic en una fila abre su carpeta.

El fichero es `historial.jsonl`, junto a las plantillas: una línea JSON por
conversión, que solo crece por el final. Se guardan los 2.000 apuntes más
recientes. Los costes quedan con la tarifa del día de cada conversión, así que
si cambian los precios los apuntes viejos siguen diciendo lo que costaron.

**Vaciar el historial** borra la lista, nunca una presentación.

### 8.9 La caché

Cada lote se guarda en cuanto el modelo lo devuelve. Eso arregla dos cosas:

- **Una conversión que se corta** —red, cancelación, portátil cerrado— se
  reanuda sin volver a pagar los lotes ya hechos.
- **Repetirla igual** sale a coste cero: otra plantilla, otro nombre de salida,
  poner o quitar figuras… nada de eso se le pide al modelo.

Lo que **sí** la invalida: modelo, modo, idioma, público, tono, instrucciones adicionales,
bloques, páginas, tamaño de lote, tope de diapositivas, preguntas… y el PDF, que
entra por su **contenido**: renombrarlo no invalida nada, editarlo sí. También
la invalida una versión de la app que le pida las cosas al modelo de otra manera.

**Borrar caché** (botón bajo los de conversión, o **Archivo → Borrar la caché…**) la limpia, diciendo
antes cuánto ocupa. Incluye las ecuaciones que el modelo ya leyó. No toca presentaciones ni guiones.

### 8.10 Editor de plantillas

**Plantillas → Editar la plantilla elegida…** (`Cmd+Shift+E`).

Once colores con su selector, las dos tipografías, los diez tamaños de letra,
los interruptores de estilo, las viñetas y el pie, con la miniatura
actualizándose en vivo.

**El contraste se mide mientras editas.** Cada pareja de colores que acaba junta
—el cuerpo sobre el fondo, el texto sobre los separadores, el remate dentro de
su banda— se compara con el mínimo de la WCAG (4,5:1) y lo que no llega se avisa
con su cifra:

```
3 combinación(es) por debajo de 4.5:1
  · el cuerpo sobre el fondo: 1.6:1
```

No impide guardar, pero te enteras antes de proyectar. Una combinación que se ve
bien en la pantalla del portátil puede ser ilegible en un aula con luz.

El nombre va en minúsculas, con guiones y sin acentos. **Las plantillas
incorporadas no se sobrescriben**: ponle otro nombre y se guarda como tuya.

### 8.11 Crear una plantilla desde un `.pptx`

Botón **Desde .pptx…** del panel *Diseño*, o arrastra un `.pptx` a la ventana.

Deduce colores y tipografías de una presentación que ya tengas —la del
departamento, por ejemplo— y crea una plantilla a partir de ella. Luego se puede
afinar con el editor.

### 8.12 Perfiles

Fila **Perfil** del grupo *Contenido*. Guarda juntos **público, tono, idioma e
instrucciones adicionales**, que es lo que se repite de una clase a otra, y —con la
casilla *Guardar también la plantilla, las figuras, el repaso y los extras*, marcada
de fábrica— también las **opciones de la presentación**: plantilla, figuras (y SVG,
hueco), repaso del guion, notas, índice, cierre, guion de clase, resumen y
preguntas de repaso. Así se pasa de «ARP» a «ARP con figuras» en un clic.
*Guardar…* crea uno con los valores actuales; elegirlo en el desplegable los pone
de vuelta. Un perfil guardado sin opciones (o uno antiguo) solo cambia público,
tono, idioma e instrucciones, y deja el resto como estaba. Si la plantilla del
perfil ya no existe, lo dice en la barra de estado y mantiene la que tengas.

El nombre se ve **tal y como lo escribas**: si guardas «SCTR», en la lista pone
*SCTR*. El fichero sí va en minúsculas y con guiones (`sctr.json`), porque es lo
que admite `--perfil` en la línea de órdenes; las tildes se reducen a su letra de
base, así que «Año Técnico» se guarda en `ano-tecnico.json`. Volver a guardar con
el mismo nombre actualiza ese perfil, no crea otro.

**Llevarlos a otro equipo o guardar una copia.** Debajo de la fila *Perfil*:

- *Exportar* → *El perfil «…»* o *Todos los perfiles*: crea un fichero `.json` con
  público, tono, idioma, instrucciones adicionales y, si el perfil las guarda, las
  opciones. De la plantilla va solo el nombre, no el fichero.
- *Importar…*: añade los perfiles de ese fichero (vale entre PDF2PPTXGraph y
  PDF2PPTXMulti). Si alguno ya existe con otro contenido, pregunta si **sustituirlo**
  o **conservar ambos** (entra como «Nombre (2)»); los idénticos no se duplican.
  Después elígelo en *Perfil* para aplicarlo.

---

## 9. Las plantillas

| Plantilla | Cómo es |
|---|---|
| `clasica` | Sobria, azul oscuro sobre blanco, con filete de acento |
| `umh-azul` | Azul marino UMH: portada y cierre oscuros, etiqueta de sección y banda de remate |
| `esmeralda-moderna` | Verde esmeralda: portada clara, cierre oscuro, tarjetas suaves en dos columnas |
| `terracota-editorial` | Terracota cálida con títulos en serif (Garamond) |
| `grafito-tecnico` | Grafito con acento turquesa (Segoe UI), portada y cierre oscuros |
| `azul-pizarra` | Contenido sobre fondo celeste suave, no blanco |
| `musgo-calido` | Contenido sobre fondo verde oliva suave |
| `lavanda-suave` | Contenido sobre fondo violeta pálido |

Todas están comprobadas contra el mínimo de contraste de la WCAG. Las tres
últimas existen porque un fondo blanco en un aula a oscuras deslumbra.

---

## 10. Si el PDF viene de un PowerPoint

Marca **El PDF viene de un PowerPoint** (grupo «PDF de entrada») y pulsa *Convertir*.
Cada página pasa a ser **una diapositiva con el mismo contenido y colocación**:

- el texto, en cuadros editables, con sus viñetas y el título como título de diapositiva;
- las tablas, como tablas, y el código, con su sangría;
- fotos, esquemas, fondos y fórmulas, como imágenes. Una frase con ecuaciones dentro queda como texto editable y solo la ecuación es imagen, en su hueco (el texto se parte en varios cuadros porque PowerPoint no admite imágenes dentro de una frase).
>
> Con la casilla **Ecuaciones editables (usa el modelo)** las fórmulas salen como ecuaciones de PowerPoint que se editan con su editor, y no como imagen. El modelo lee cada una (coste pequeño, por fórmula) y, si alguna no se lee con seguridad, se queda como imagen. Cada ecuación lleva su imagen de reserva para Keynote, Google Slides y LibreOffice.

No usa la API (no hace falta clave ni cuesta nada), no resume ni reescribe, y no aplica la
plantilla: por eso se apagan Diseño, Modelo, Contenido y Estructura. Sí valen «Páginas»,
«Contraseña», la carpeta y el nombre.

Lo que no se puede recuperar desde un PDF: animaciones, transiciones, notas del ponente,
vídeos y los gráficos o SmartArt como objetos editables. La letra puede variar si en tu
equipo no está la original. «Ver diapositivas…» no está disponible en este modo: abre la
presentación.

La casilla no se recuerda al cerrar la aplicación ni vale para «Convertir una carpeta».

---

## 11. Los tipos de diapositiva

| Tipo | Cuándo lo usa el modelo |
|---|---|
| **Portada** | Siempre, la primera. Título, subtítulo y autoría. |
| **Índice** | Si lo pides: los bloques temáticos de la presentación. |
| **Contenido** | El caso normal: título, subtítulo opcional, puntos con hasta tres niveles, remate y figura. |
| **Dos columnas** | Comparaciones: «ventajas / inconvenientes», «antes / después». |
| **Separador de sección** | Abre cada bloque temático. Su título es el que aparece como etiqueta sobre las diapositivas siguientes. Solo lleva título y subtítulo: si el modelo le pone puntos, pasan a una diapositiva detrás; si no viene nada del bloque, se quita y el registro avisa. |
| **Cita** | Definiciones y enunciados de norma, a cuerpo grande. |
| **Cierre** | Si lo pides, la última: las ideas para recordar. |

### 11.1 Código, tablas y reparto

Se hace solo, sin ninguna casilla:

- **El código** del PDF (Python, C, MATLAB…) sale tal cual, con su sangría y coloreado.
  Los listados largos se reparten en varias diapositivas.
- **Las tablas** salen como tablas de PowerPoint, editables. Una tabla larga se reparte en
  varias diapositivas con la cabecera repetida, y la última nunca se queda con una o dos filas
  sueltas: se le pasan filas de la anterior (tres y dos, no cuatro y una).
- Si el modelo se deja un listado o una tabla, se añade una diapositiva con ello, aunque
  se pase del máximo de diapositivas (que es orientativo).
- **Para que no queden medio vacías**, las diapositivas con muy poco se unen, la letra
  crece cuando sobra sitio y la figura se coloca donde salga más grande.

Conviene repasar el código que en el PDF era una captura de pantalla y las tablas sin
líneas verticales: en esos casos solo los lee el modelo. Las diapositivas con código o
tabla no llevan figura.

---

## 12. Preferencias

`Cmd+,`. Cuatro pestañas:

**Clave de API.** Lista todas las claves que encuentra y de dónde sale cada una.
Abajo, para añadir o quitar claves del llavero: el proveedor, un nombre, la clave,
*Guardar*.
Las guardadas se pueden borrar desde ahí.

**Carpetas.** Las dos son **opcionales**, y recién instalada la app no tiene
ninguna puesta:

- **Plantillas.** Vacía, se usan solo las que vienen con el programa. Pon una
  cuando quieras añadir plantillas tuyas: entonces se ven las dos, y las tuyas
  mandan si coinciden los nombres. Una plantilla incorporada nunca se
  sobrescribe: ponle otro nombre y se guarda como tuya.
- **Presentaciones generadas.** Vacía, cada presentación se guarda **junto a su
  PDF**, que es donde uno la busca. Con una carpeta puesta, van todas allí.

El historial y la caché se guardan junto a tus plantillas si has elegido
carpeta; si no, en `~/Library/Application Support/pdf2pptxmulti/`. Nunca dentro de
la app, que va firmada y es de solo lectura.

**Autoría.** Nombre, departamento, correo y leyenda. Van al pie de las
diapositivas y al final del resumen en Markdown. La leyenda por defecto es
*«Generado con IA · Revisado por el autor»*.

**Valores por defecto.** Modelo, esfuerzo y máximo de tokens con los que arranca
una conversión nueva, si **abrir la presentación al terminar**, si **avisar al
terminar** cuando la ventana está detrás (§6), y los dos
**avisos de coste** (por conversión y por mes; «Sin aviso» = desactivados) y el
**tope de coste** que para la conversión («Sin tope» = desactivado).

**Apariencia.** El **tamaño de letra del formulario** (0 = la del sistema) y el del
**registro** y de la lista de avisos. Se aplican al guardar, sin reiniciar.

**Se ajusta a tu pantalla.** Si la ventana es más baja que el formulario —por ejemplo a
pantalla completa en un portátil de 14″ o en un monitor de 1920×1080— el formulario se
compacta solo para caber sin barra de desplazamiento: primero baja un poco la letra (nunca
de 8 pt), luego estrecha los espacios (sin llegar a pegar unas filas con otras), acorta los cuadros de varias líneas y, si aún no
basta, oculta la muestra de la plantilla. Al agrandar la ventana vuelve todo a su tamaño. El
registro de la derecha también cede ancho para que el formulario siga en dos columnas.
Desmarca *Reducir la letra del formulario si hace falta…* en Preferencias → Apariencia para
dejarlo siempre como lo has elegido (y desplazarte si no cabe). En una ventana estrecha
(una sola columna) no se toca.

**Lotes a la vez.** Cuántos lotes de páginas se redactan a la vez (Preferencias → Modelo).
*Automático* (por defecto) redacta tres a la vez si está marcado «Planificar antes de
redactar», y uno a uno si no, porque sin plan cada lote necesita ver lo que cuentan los
anteriores. Acaba antes y cuesta lo mismo. Con 2–4 se fuerza ese número aunque no haya plan
(puede haber diapositivas repetidas); 1 es siempre uno a uno.

Debajo de *Máx. tokens por llamada* aparece lo que admite el modelo elegido y su
tarifa, igual que en la ventana (§5.4): «claude-sonnet-5-5 admite hasta 128.000
tokens de salida por llamada · 2,00 $/M de entrada y 10,00 $/M de salida». El
campo no te deja pasarte de ese tope, y al cambiar de modelo se ajusta solo. Si
escribes un identificador que no está en la tabla, el número sale marcado como
*estimado*: el bueno lo pregunta el motor a la API al convertir.

---

## 13. Los menús

### 13.1 Archivo

| Entrada | Atajo | Qué hace |
|---|---|---|
| Abrir PDF… | `Cmd+O` | |
| Abrir reciente | | Los últimos PDF convertidos |
| Convertir una carpeta… | `Cmd+Shift+F` | §8.6 |
| Repetir los de la carpeta que no salieron | — | §8.6 |
| Construir desde un guion… | `Cmd+Shift+O` | Monta un `.pptx` desde un JSON, sin llamar a la API |
| Abrir la carpeta de salidas | | En el Finder |
| Mostrar el resultado en el Finder | `Cmd+Shift+J` | La última presentación |
| Historial de conversiones… | `Cmd+Shift+H` | §8.8 |
| Borrar la caché… | | §8.9 |
| Preferencias… | `Cmd+,` | §12 |
| Salir | `Cmd+Q` | |

### 13.2 Edición

| Entrada | Atajo | Qué hace |
|---|---|---|
| Copiar la orden equivalente | `Cmd+Shift+C` | La orden de terminal que haría exactamente esto, con la clave oculta. Útil para automatizar o para pedir ayuda. |
| Copiar el registro | `Cmd+Shift+L` | |
| Limpiar el registro | `Cmd+K` | |
| Restablecer los parámetros | | Vuelve a los valores de fábrica |

### 13.3 Plantillas

Lista las instaladas para elegir una, y **Editar la plantilla elegida…**
(`Cmd+Shift+E`, §8.10).

### 13.4 Ejecutar

| Entrada | Atajo |
|---|---|
| Convertir | `Cmd+R` |
| Solo el guion | `Cmd+Shift+R` |
| Cancelar | `Cmd+.` |

### 13.5 Ayuda

Este manual, la guía del código, **Copiar diagnóstico** y el «Acerca de». *Copiar diagnóstico* pone en el portapapeles las versiones, el sistema, si las notas del orador funcionan en esa instalación y el registro de la sesión (sin claves de API ni tu carpeta personal): lo que hace falta para pedir ayuda.

**Abrir la carpeta de registros** enseña el registro de cada conversión (los 30 últimos),
con la traza si falló. Contiene nombres de fichero y títulos, no la clave de API.

Al terminar de montar, la app avisa además de lo que **ha quedado fuera**: figuras (si
las pediste), tablas, listados y páginas con texto sin ninguna diapositiva.
Las ecuaciones no cuentan como figuras que faltan (van escritas en el texto o como ecuación
de PowerPoint), y el índice del documento no cuenta como tabla: la presentación ya lleva su
diapositiva de contenido.

---

### 13.6 La ayuda

Los manuales del menú **Ayuda** se abren en una ventana de la propia aplicación,
sin visor externo. A la izquierda está el índice; arriba, **← Atrás**, el buscador
(`Cmd+F` en macOS, `Ctrl+F` en Linux) y **A−** / **A+** para la letra, que se
recuerda. Se puede dejar abierta mientras trabajas. Los enlaces a una web se abren
en el navegador.

## 14. Atajos de teclado

| Atajo | Qué hace |
|---|---|
| `Cmd+O` | Abrir PDF |
| `Cmd+Shift+O` | Construir desde un guion |
| `Cmd+Shift+F` | Convertir una carpeta |
| `Cmd+Shift+H` | Historial de conversiones |
| `Cmd+Shift+E` | Editar la plantilla elegida |
| `Cmd+,` | Preferencias |
| `Cmd+R` | Convertir |
| `Cmd+Shift+R` | Solo el guion |
| `Cmd+.` | Cancelar |
| `Cmd+Shift+C` | Copiar la orden equivalente |
| `Cmd+Shift+L` | Copiar el registro |
| `Cmd+K` | Limpiar el registro |
| `Cmd+Shift+J` | Mostrar el resultado en el Finder |
| `Cmd+Q` | Salir |

En el panel de repaso, `Cmd+Return` monta la presentación. Los botones *Convertir*,
*Solo el guion* y *Cancelar* enseñan su atajo al pasar el ratón.

**VoiceOver y teclado.** Todos los campos tienen nombre para el lector de pantalla
(los del formulario toman el de su etiqueta; los demás, uno propio). El
tabulador recorre la columna izquierda de arriba abajo, luego la derecha y por
último los botones y el registro.

---

## 15. Qué revisar antes de usar la presentación

El texto lo ha redactado un modelo de lenguaje. Acierta mucho, pero los fallos
que más molestan son los silenciosos. El programa ya te ayuda con dos —vuelve a
pedir las páginas que se saltó y marca las cifras que no encuentra en el PDF—,
pero quedan estos, por orden de importancia:

1. **Las cifras, fórmulas y unidades**, contrastadas con el original. Empieza
   por las que lleven ⚠ en el panel de repaso. Es lo único que no se puede
   corregir «a ojo» después.
2. **Las figuras**: que la que acompaña a cada diapositiva sea la que toca, y que
   no esté cortada.
3. **Los enunciados de norma y las definiciones**, que es donde una palabra
   cambiada lo cambia todo.
4. **Las notas del ponente**, si vas a leerlas en clase.
5. **El reparto**: que no haya quedado una diapositiva con doce puntos y otra
   con dos.

Un aviso del programa no significa que algo esté mal: un porcentaje bien
calculado a partir de dos cifras del PDF se avisa igual, porque el número como
tal no está escrito. Lo que significa es *mira aquí*.

---

## 16. Problemas frecuentes

### 16.1 «No encuentro ninguna clave de API»

No hay clave en el llavero, ni en el entorno, ni en un `.env`. Ponla en
Preferencias → *Clave de API*.

### 16.2 La conversión falla con un error de autenticación

La clave existe pero no sirve, o no tiene saldo. Pulsa *Probar* junto al
desplegable de claves: te lo dice sin gastar tokens.

### 16.3 No detecta ninguna figura

Si son esquemas vectoriales —GRAFCET, diagramas— hace falta PyMuPDF. Sin él solo
se ven las imágenes incrustadas. Compruébalo con *Ver las figuras…*: si la
galería sale vacía, lo dice ahí.

### 16.4 Salen veinte diapositivas con la misma etiqueta de sección

El modelo ha decidido que todo es un solo bloque. Fíjalos tú con *Bloques…*
(§8.3); si el PDF trae índice, se toman de ahí.

### 16.5 Se ha saltado las últimas páginas

Debería repescarlas solo. Si no, baja *Páginas por lote* o sube *Máx.
diapositivas*: el modelo tenía demasiado que resumir en una llamada.

### 16.6 La presentación sale demasiado larga o demasiado corta

*Máx. diapositivas* orienta al modelo (no recorta: si salen de más, bórralas al repasar el
guion); *Páginas por lote* reparte el detalle. Menos
páginas por lote = más diapositivas por página.

### 16.7 Sale muy cara

Mira la previsión antes de lanzar. Para abaratar: modo *texto*, un modelo más
pequeño, menos esfuerzo, o convertir solo un tramo de páginas. Y si no corre
prisa, el modo lote cuesta la mitad (§8.7).

### 16.8 Una tipografía no aparece en la presentación

La plantilla la pide por su nombre; si quien abre el `.pptx` no la tiene
instalada, PowerPoint pondrá otra. La miniatura te avisa de cuáles te faltan a ti.

### 16.9 La conversión se cortó a la mitad

Vuelve a lanzarla igual: los lotes ya pagados están en la caché y no se repiten
(§8.9). El registro lo dice al empezar: «⚡ Caché: 2 de 3 lote(s) ya estaban
hechos y no se vuelven a pedir», y cada lote recuperado lleva su «⚡ de la
caché, sin llamar a la API».

### 16.10 Avisa de que no puede escribir las notas del ponente

A python-pptx le falta una plantilla interna suya (`templates/notesMaster.xml`).
Con la app construida a partir del 4-12-2026 no debería pasar: el programa sabe
buscarla también donde la deja el empaquetador. Si aun así sale el aviso, la
presentación se monta igual **sin notas** —el *guion de clase* sí las lleva— y
el aviso aparece **antes** de llamar a la API, así que puedes cancelar sin
gastar. Reconstruye la app con `./construir_app.sh`.

Las versiones anteriores no avisaban: se caían al final, con la conversión ya
pagada. Si te pasa con una app vieja, el guion en JSON está guardado;
*Archivo → Construir desde un guion…* monta la presentación sin volver a pagar.

### 16.11 Quiero pasarle la app a otro profesor

Al construirla quedan también un `dist/PDF2PPTXMulti.zip` listo para copiar y un
`dist/PDF2PPTXMulti.dmg` para instalarla arrastrándola a *Aplicaciones* (§8 de
`MANUAL_VSCODE.md`). Dentro de la app van **todas las plantillas y perfiles que tengas ahora**, no solo los
que vienen con el programa: en el otro Mac tu carpeta de plantillas no existe,
así que la app usa las que lleva dentro. En ese Mac, la primera vez hay que
permitir que se abra (§1.3): macOS bloquea cualquier app que no venga notarizada por Apple.
Si quieres que se abra con doble clic, hace falta cuenta de desarrollador; está en
`MANUAL_VSCODE.md`, apartado 8.

### 16.12 ¿Qué versión estoy ejecutando?

La primera línea del registro, al empezar cada conversión: `PDF2PPTXMulti 1.10.14`.
Si has reconstruido la app y ahí sigue saliendo la versión de antes, estás
abriendo otra copia —normalmente la de `~/Applications`— y no la que acabas de
construir.

Más claro aún: *PDF2PPTXMulti → Acerca de PDF2PPTXMulti* enseña **la fecha y la hora en que
se generó** esa copia (`Generada el …`), junto a las versiones de la app, del
motor, de Python y de las bibliotecas. Si esa hora es anterior a tu última
construcción, estás abriendo otra copia. La hora la anota `construir_app.sh` al
empaquetar; si ejecutas desde el código, el diálogo da la fecha de la última
modificación. Al renombrar la app a «PDF2PPTXMulti», una copia antigua
`PDF a PPTX.app` en `~/Applications` **no se borra sola**: bórrala a mano.

### 16.13 El menú Ayuda dice que no encuentra el manual

Los manuales viajan dentro de la app desde el 4-12-2026. Una app construida
antes no los lleva: reconstrúyela con `./construir_app.sh`.

### 16.14 He reconstruido la app y sigue fallando igual

Al terminar, `construir_app.sh` copia la app a `~/Applications` y sobrescribe la
que hubiera, sin preguntar. Si la tenías abierta, ciérrala (`Cmd+Q`) y vuelve a
abrirla. Si sigue igual, mira la fecha en *Acerca de*: puede que estés abriendo
otra copia, por ejemplo una arrastrada a `/Applications` desde el `.dmg`.

### 16.15 Algo va raro y no sé qué

*Ayuda → Copiar diagnóstico*: deja en el portapapeles las versiones, el sistema, si
las notas del orador funcionan en esa instalación y el registro de la sesión (sin
claves de API ni tu carpeta personal), listo para pegar en un correo. Con eso y
*Edición → Copiar la orden equivalente* se puede reproducir el problema.

---

## 17. Dónde está cada cosa

| Qué | Dónde |
|---|---|
| Las presentaciones | La carpeta de salidas (Preferencias → *Carpetas*) |
| Las plantillas | La carpeta de plantillas; las incorporadas, dentro de la app |
| Los perfiles | `perfiles/`, junto a las plantillas |
| El historial | `historial.jsonl`, junto a las plantillas |
| La caché | `cache/`, junto a las plantillas |
| Las claves | El llavero de macOS, como «pdf2pptxmulti · API» (son independientes de las de PDF2PPTXGraph) |
| Las preferencias | Las de macOS, con el resto de apps |

En la barra de abajo, a la derecha, está siempre **el nombre de la clave que se
va a usar**. De dónde sale y en qué cuatro caracteres termina, en su tooltip.

---

*Manual de la app. Para la línea de órdenes, [`../cli/MANUAL.md`](../cli/MANUAL.md);
para programarla, [`MANUAL_VSCODE.md`](MANUAL_VSCODE.md); para entender el
código, [`docs/GUIA_APP_MACOS.md`](docs/GUIA_APP_MACOS.md).*


### 17.1 Repaso: deshacer, partir, unir y ver la página

Bajo la lista del repaso hay cuatro botones más:

| Botón | Qué hace |
|---|---|
| **Partir** | Divide una diapositiva de puntos en dos, repartiendo los puntos por la mitad; la segunda sale como «(cont.)» y sin figura. |
| **Unir con la siguiente** | Suma los puntos y las notas de la siguiente a esta y la quita. No vale con código, tabla, portada, sección ni cierre. |
| **Deshacer / Repetir** | Deshacen o rehacen los cambios de orden, duplicado, borrado, partido, unión y «Rehacer esta…» (hasta 50). Atajos Ctrl+Z y Ctrl+Mayús+Z con el foco en la lista. |
| **Ver la página** (en la ficha) | Enseña la página del PDF de la que sale la diapositiva, para compararla. Necesita PyMuPDF. |

El menú **Ver → Mostrar el registro** (Ctrl+L) pliega el registro para dejar solo los botones y la tarjeta de resultado; se vuelve a mostrar al empezar una conversión.

### 17.2 Ventana estrecha

Con menos de unos 1000 px de ancho útil, los grupos del formulario pasan de dos
columnas a una sola, y no hace falta desplazar en horizontal. **Convertir** es
el botón destacado; *Solo el guion*, *Regenerar* y *Cancelar* son secundarios.


## 18. Carpeta «json»

Los guiones nuevos (*Solo el guion*, o la casilla de guardar el guion) se escriben en una carpeta
**`json/`** dentro de la de salida, junto a las presentaciones: `salidas/tema.pptx` y
`salidas/json/tema.json`. *Montar desde un guion…* empieza a buscar ahí si existe. Con la CLI, un
`--guion-salida guion.json` suelto también va a `json/guion.json`; si pones una ruta con carpeta, se
respeta tal cual.

## 19. Moodle, PDF, tiempos y coste

- **Moodle:** si las preguntas de repaso van a documento (o a ambos), junto al `.md` sale un
  `.gift` para importarlo en el banco de preguntas (formato GIFT, una categoría por bloque).
- **Tiempos y coste:** cada lote muestra lo gastado hasta ese momento y, al acabar el guion,
  se anota lo que ha tardado cada fase. El modo lote de carpeta deja también su registro.
- **PDF:** **Archivo → Exportar el resultado a PDF**, solo en Linux (necesita LibreOffice).
- **Carpeta:** **Seleccionar carpeta…**, bajo el fichero, convierte todos los PDF de una carpeta.
- **Errores de clave:** el aviso trae el botón **Abrir Preferencias…**.

## 20. Cambiar parámetros con la carpeta abierta, y figuras

- La ventana de **Seleccionar carpeta…** no bloquea la principal: cambia modelo, plantilla o
  lo que quieras y pulsa **Convertir**; se usa lo que haya en ese momento.
- Con **Llevar las figuras**, el modelo recibe la lista de figuras de cada página con su pie y
  elige la de cada diapositiva. Las de una página sin diapositiva reciben una propia. Lo que
  decidas en la galería manda sobre el modelo.

En el registro, **Inicio** y **Fin** van resaltados y las cifras de coste, en rojo.
La ventana de la carpeta es independiente: se abre a un lado y puedes poner la principal delante.

Si una página tiene más figuras que diapositivas, las que sobran reciben una diapositiva propia.

## 21. Máximo automático y revisión

- **Máx. diapositivas → Automático** (o `--max-diapositivas 0`): el tope se ajusta a cada PDF
  (tres por página, mínimo 12). Con cualquier valor, no se recorta nada.
- Al terminar se avisa de **diapositivas que parecen repetidas** y de **accesibilidad**:
  diapositivas sin título o con el mismo, y colores de la plantilla con poco contraste.
  Solo avisa; no cambia nada.

## 22. Unir, traducir y comparar

- **Unir varios PDF** (menú Archivo, o `uno.pdf --unir dos.pdf tres.pdf`): los junta en orden
  alfabético (en consola, en el orden escrito) con un marcador por fichero, y deja el unido como entrada.
- **Traducir un guion** (o `--desde-guion g.json --traducir inglés`): guarda el guion traducido y
  monta su presentación. El código no se traduce. Las figuras salen del PDF que tengas puesto.
- **Comparar dos modelos** (o `--comparar modelo1 modelo2`): dos conversiones completas, a dos
  ficheros, con diapositivas, coste y tiempo de cada una. Se pagan las dos.

## 23. Gasto de la sesión, texto como entrada y cambios con palabras

- La barra de estado muestra el **gasto de la sesión** (en rojo): lo de las conversiones
  terminadas desde que abriste la app. Una cancelada o fallida puede haber costado algo que no suma.
- **Markdown y texto:** puedes elegir o arrastrar un `.md` o `.txt` como entrada
  (`apunte.md` en consola). Se pasa a un PDF sencillo junto al original, respetando títulos,
  listas y código; las tablas de Markdown quedan como texto y los caracteres no latinos, como «?».
- **Modificar un guion con palabras** (Archivo, o `--desde-guion g.json --modificar "pon los
  títulos como pregunta"`): una consulta corta por diapositiva con texto; el código y las tablas
  no se tocan. Guarda `g-mod.json` y monta su presentación. Sin PDF original, no añade datos.
