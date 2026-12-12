# Guía técnica: arquitectura de la app «PDF2PPTXMulti»

Documento para quien vaya a modificar la app, no para usarla (eso es [`MANUAL_VSCODE.md`](../MANUAL_VSCODE.md)).

## 1. Idea general

La app es una envoltura fina de Qt sobre el motor de línea de órdenes. La regla de oro: **la lógica de conversión vive en el paquete `motor/`, nunca en la interfaz**. `ventana.py` solo recoge parámetros y pinta resultados; `trabajador.py` es el único puente entre los dos mundos.

```
ventana.py + ventana_*.py (Qt, hilo de interfaz)
    │  crea una Peticion y la pasa a…
    ▼
trabajador.py: Trabajador (QObject, se mueve a un QThread)
    │  traduce Peticion → motor.Config y llama a…
    ▼
motor/ (sin Qt, el mismo código que la CLI)
```

## 2. Por qué un `QThread`

`generar_guion` hace llamadas de red que pueden tardar minutos. Si se ejecutaran en el hilo de la interfaz, la ventana se quedaría congelada (la famosa rueda de colores de macOS). `Trabajador` es un `QObject` que se mueve a un `QThread` con `moveToThread`; toda la comunicación de vuelta a la ventana pasa por **señales** (`registro`, `paso`, `terminado`, `fallo`, `detenido`), que Qt entrega de forma segura al hilo de la interfaz sin necesidad de *locks* manuales.

**Regla:** nunca toques un widget desde dentro de `Trabajador` ni desde una función del motor. Solo emite una señal; quien actualiza la interfaz es siempre un slot de `Ventana`, en el hilo de la interfaz.

## 3. Cancelación cooperativa

El motor no tiene ningún concepto de «hilo» ni de «cancelar»: solo expone `Config.cancelado: Callable[[], bool] | None`, que se comprueba en puntos bien definidos (antes de cada llamada a la API, dentro de la espera entre reintentos, al empezar cada lote). Si devuelve `True`, se lanza `Cancelado` (subclase de `ErrorDeUso`).

`Trabajador` conecta eso a un `threading.Event`:

```python
cfg.cancelado = self._parar.is_set     # en Trabajador._configuracion()
...
def cancelar(self) -> None:
    self._parar.set()                  # lo llama el botón «Cancelar» de la ventana
```

Esto significa que cancelar **no es instantáneo**: el motor termina la llamada HTTP en curso (o el tramo de espera en el que esté) antes de pararse. Es una limitación conocida y aceptable: interrumpir una petición HTTP a medias sería más complejo y no ahorra casi nada.

## 4. `PuenteRegistro`: del `logging` del motor a las señales de Qt

El motor usa el módulo estándar `logging` (`logging.getLogger("pdf_a_pptx")`) y marca el avance con líneas que empiezan por `→` (por ejemplo, `→ lote 2/5 (págs. 13-24)`). `PuenteRegistro` es un `logging.Handler` que:

1. Reenvía **toda** línea registrada a la señal `Trabajador.registro` (para el panel de registro de la ventana).
2. Detecta las líneas `→ …` con una expresión regular y, además, emite `Trabajador.paso` con una cuenta de progreso.

Así el motor no sabe nada de Qt — solo escribe en su logger de siempre — y la app obtiene progreso estructurado sin tener que *parsear* texto en `ventana.py`.

## 5. Dónde vive cada ajuste

| Necesito… | Está en… |
|---|---|
| Un valor que el usuario configura y se recuerda entre sesiones | `ajustes.POR_DEFECTO` + `Ajustes.obtener`/`fijar` (usa `QSettings`, en macOS un `.plist` en `~/Library/Preferences/`) |
| Un parámetro de una conversión concreta (no se recuerda aparte) | Campo nuevo en `Peticion` (`trabajador.py`) |
| Un secreto (la clave de la API) | **Nunca** en `QSettings`. Va al Llavero de macOS vía `security` (`ajustes.py`, sección final) |

`QSettings` escribe en claro (un `.plist` normal); por eso la clave de la API tiene su propio camino, separado de todo lo demás, y `Ajustes` no tiene ningún método que la toque.

## 6. Claves de API: el llavero guarda, el motor elige

La app puede manejar varias cuentas. El reparto de responsabilidades es:

- **El motor** (`motor/claves.py`) encuentra las claves del entorno y del
  `.env`, y sabe elegir una por nombre (`elegir_clave`). Es lo mismo que usa
  `--clave` en la línea de órdenes.
- **`ajustes.py`** le añade las del llavero con `registrar_clave`, porque el
  llavero es cosa de macOS y el motor no tiene por qué saber de él.
- **La ventana** solo enseña el desplegable si hay más de una: elegir entre
  una cosa no es elegir.

Dos detalles que cuestan un rato de depuración si se olvidan:

1. **El llavero no se puede listar** sin pedirle permiso al usuario en cada
   consulta, así que los *nombres* de las claves guardadas se apuntan en las
   preferencias (`claves_llavero`) y el valor se pide por nombre, uno a uno.
   Por eso «Restablecer parámetros» no toca esa lista: borrarla dejaría las
   claves en el llavero pero invisibles para la app.
2. **La clave elegida no se escribe en el entorno.** Antes el trabajador hacía
   `os.environ["ANTHROPIC_API_KEY"] = clave` (cuando solo había Anthropic), y eso hacía que la lista de
   claves mostrara dos nombres con el mismo valor. Ahora viaja en
   `Config.clave`, que el motor acepta tal cual.

Y la regla de siempre: una clave **nunca** se escribe entera en el registro, en
la interfaz ni en la orden que copia «Copiar la orden equivalente». Se
identifica solo por su nombre: no se enseña ningún trozo de ella.

---

## 7. Colores: `estilo.py`, nunca a mano

**Regla:** en la interfaz no se escribe ningún color. Todos salen de `estilo.py`.

El motivo es concreto. La primera versión atenuaba los textos de ayuda con
`setStyleSheet("color: palette(mid)")`, y en modo oscuro `mid` queda casi del
color del fondo: los textos desaparecían. Un color fijo tiene el problema
simétrico. Así que `estilo.py`:

- Decide el tema mirando la luminosidad real del fondo (`es_oscuro`), no un
  ajuste del sistema, de modo que funciona también con temas a medida.
- Calcula el gris del texto secundario (`atenuado`) **mezclando** el color del
  texto con el del fondo lo máximo que permita mantener un contraste de 4,5:1
  (el mínimo de la WCAG para texto normal). Se mide con `contraste()`, que
  implementa la fórmula de luminancia relativa.
- Tiene cuatro colores con significado —`acento`, `exito`, `aviso`, `error`—
  con una variante para cada tema, todas por encima de 5:1 de contraste.
- Genera la hoja de estilo de la ventana (`hoja_de_estilo`) con esos colores ya
  resueltos: títulos de grupo en el color de acento, marcos suaves y barra de
  progreso.

Si el usuario cambia de claro a oscuro con la app abierta, `Ventana.changeEvent`
detecta el `PaletteChange` y lo repinta todo. Las pruebas comprueban el
contraste en los dos temas, así que un color nuevo que no se lea hace fallar
`probar_app.py`.

**Dónde se ve el color:** títulos de los grupos, línea de estado con su punto,
datos del PDF (verde si está bien, ámbar si parece escaneado, rojo si falla),
barra de progreso y, sobre todo, el registro: los pasos `→` en el color de
acento, los `✓` en verde, los `⚠`/`■` en ámbar y los `✖` en rojo.

## 8. `Ventana` está troceada en mezclas

`ventana.py` solo arranca, coloca y cierra la ventana (226 líneas); el resto vive en
nueve mezclas (`ventana_formulario`, `_ajuste`, `_menus`, `_valores`, `_perfiles`, `_acciones`,
`_prevision`, `_conversion`, `_estado`) más `ventana_comun` (versión, nombres fijos y
anchos). Cada una agrupa los métodos de UNA responsabilidad y se mezcla en
`class Ventana(FormularioMixin, …, QMainWindow)`.

Son **mezclas y no paneles con estado propio** a propósito. Los widgets siguen
colgando de la ventana (`self.campo_pdf`, `self.combo_modelo`…), así que un método
de `ventana_conversion` lee los campos igual que antes y ningún método ni prueba
necesita saber en qué fichero vive lo que usa. Convertir cada panel en un widget con
sus propias señales sería más limpio, pero obliga a reescribir cómo se leen y se
guardan todos los valores (`_cargar_valores`, `_guardar_valores`, `_peticion_base`) a
la vez; con las pruebas actuales se puede hacer panel a panel, no de golpe.

Dos reglas para no estropearlo: un método va en la mezcla de su responsabilidad (y la
prueba 26 comprueba que **ningún nombre se repite entre mezclas**, porque con
herencia múltiple el segundo taparía al primero sin avisar); y lo que usen varias
mezclas (constantes, `_fuente_monoespaciada`) va en `ventana_comun.py`, no en
`ventana.py`, para no crear importaciones circulares.

## 9. El formulario cabe entero en la ventana inicial

Los parámetros van en **dos columnas de grupos** (`_panel_parametros`), cada
una con su `QVBoxLayout` propio y un `addStretch` al final. Dos detalles que
cuestan un rato descubrir:

- Las columnas son *layouts* independientes, no una `QGridLayout`. Con una
  rejilla, las filas se igualan en altura y los grupos cortos se estiran con un
  hueco muerto dentro del marco.
- Una `QLabel` con `setWordWrap(True)` calcula su `sizeHint` como si fuera de
  una sola línea. Dentro de un grupo que adopta su altura natural, eso recorta
  el texto o lo hace pisar la fila siguiente. Por eso `_ajustar_alto()` le pone
  `setHeightForWidth(True)`: es obligatorio en toda etiqueta que ajuste línea.

`_restaurar_geometria()` abre la ventana a 1340×790 (o lo que quepa en la
pantalla), restaura el tamaño que dejó el usuario si todavía cabe, y fija un
mínimo calculado a partir de lo que de verdad ocupa el formulario.

## 10. Plantillas: dos carpetas, no una

- `motor/plantillas/`: las plantillas **incorporadas** (`clasica.json`, `umh-azul.json`, `esmeralda-moderna.json`, `terracota-editorial.json`, `grafito-tecnico.json`, `azul-pizarra.json`, `musgo-calido.json`, `lavanda-suave.json`), junto a `motor/pdf_a_pptx.py`. Es la ruta que usa `DIR_PLANTILLAS_LOCAL` dentro del propio motor (`Path(__file__).resolve().parent / "plantillas"`) — por eso tienen que vivir ahí y no en la raíz de la app. Si las mueves, el motor deja de encontrarlas.
- La carpeta configurable en Preferencias (por defecto `/Users/rafa/Programas/tmp/plantillas_pptx`, la misma ruta que usa la versión de línea de órdenes): plantillas **del usuario**, añadidas o creadas con *Plantillas → Crear desde una presentación…*. Si no existe o no se puede crear, la app sigue funcionando solo con las incorporadas.

`Ventana.recargar_plantillas()` fija `nucleo.DIR_PLANTILLAS` a la carpeta de Preferencias y vuelve a listar (`motor.plantillas_disponibles()` ya mira las dos carpetas).

## 11. Convención: app autocontenida y un solo motor

Como el resto de apps del repositorio (ver el `CLAUDE.md` de la raíz), esta carpeta no comparte ficheros con otras: el motor es el paquete `motor/` y está **aquí dentro**. Antes era un único fichero de 11.000 líneas que existía dos veces (aquí y en `cli/`) y había que mantener idéntico a mano. Ahora hay **una sola copia** repartida en medio centenar de módulos pequeños, y la línea de órdenes (`cli/pdf_a_pptx.py`) es un lanzador de pocas líneas que lo importa desde esta carpeta.

- **`motor/pdf_a_pptx.py` es la fachada.** Importa todo de los módulos y lo reúne con los nombres de siempre, así que `from motor import pdf_a_pptx as nucleo` y `nucleo.generar_guion(...)` siguen valiendo. Si añades una función a un módulo, hay que importarla también en la fachada (`ruff check motor` avisa; la fachada se generó una vez y se mantiene a mano).
- **Qué hay en cada módulo:** `configuracion` (constantes, carpetas), `datos` (Config, Guion, Diapositiva…), `utiles` y `claves`; `perfiles`, `historial` y `plantillas`; `pdf_origen`, `figuras_*`, `extractos` y `reparto_figuras` (leer el PDF y sus figuras); `redaccion`, `guion`, `contenido`, `cliente`, `lotes`, `cache`, `previsiones` y `revision` (hablar con el modelo); `constructor` (monta y guarda), `constructor_dibujo` y `constructor_figuras` (lo común), `diapositiva_*` (un módulo por tipo: `portada`, `seccion`, `contenido`, `codigo_tabla`, `columnas`, `cita`), `texto_pptx`, `ecuaciones` y `copia_pptx` (escribir el .pptx); `terminal`, `argumentos`, `ejecucion`, `carpeta` y `unir_traducir` (la línea de órdenes y los procesos por carpeta).
- **Los módulos no se importan en círculo**: cada uno solo mira «hacia abajo» (por ejemplo, `lotes` usa `cliente` y `redaccion`, pero ninguno de los dos usa `lotes`). Si al añadir código aparece un `ImportError` por importación circular, el código nuevo está en el módulo equivocado: muévelo al de abajo.
- **Cosas que se cambian en caliente.** Las pruebas (y la app, con `DIR_PLANTILLAS` y `DIR_SALIDAS`) sustituyen algunos nombres: carpetas, esperas, `llamar_modelo`, `carpeta_cache`… Escribir `nucleo.DIR_PLANTILLAS = x` funciona porque la fachada lo reenvía al módulo donde el nombre se define (`_EN_CALIENTE` en `pdf_a_pptx.py`), y los demás módulos lo leen siempre como `_modulo.NOMBRE`, nunca copiado. Si una prueba nueva necesita sustituir otro nombre, añádelo a `_EN_CALIENTE` y, en los módulos que lo usan, léelo igual (`_cliente.llamar_modelo(...)`).
- **La línea de órdenes** se prueba con `python -m motor …` desde `app-macos/`, o con `python ../cli/pdf_a_pptx.py …`.

## 12. Figuras: PyMuPDF es opcional, y se nota

La casilla «llevar las figuras» acaba en `motor/figuras_*.py` (regiones, imagen, búsqueda y figuras propias).
Allí se buscan **regiones con contenido gráfico** de la página de origen —rásteres y
trazos vectoriales fusionados— en vez de «la imagen más grande», que en un apunte técnico
casi siempre es el logotipo de la cabecera o un trozo de un mosaico.

Lo importante para la app: **PyMuPDF es una dependencia opcional**. Si no está instalada,
el motor se repliega a las imágenes incrustadas (pypdf) y los esquemas vectoriales se
quedan fuera; avisa una vez por el registro, que la ventana enseña en su panel derecho.
Por eso la casilla lo dice en su tooltip y `requirements.txt` la lista como recomendada.
No hay que detectar nada desde la interfaz: el motor ya avisa por donde mira el usuario.

La casilla «Esquemas vectoriales también como SVG» (`casilla_svg`) viaja en
`Peticion.figuras_vectoriales` → `Config.figuras_vectoriales`, se guarda en `Ajustes` como
`figuras_vectoriales` y solo está activa con las figuras puestas y sin «hueco»
(`_actualizar_casilla_svg`, en `ventana_acciones.py`). En el motor, `imagen_de_pagina(...,
vectorial=True)` deja el SVG de la región en el registro `_SVG_DE_PNG`, con la huella sha1
del PNG como clave: si la figura se recorta o se sustituye, el PNG cambia y el SVG ya no
corresponde, así que se descarta solo. `_insertar_figura` lo engancha después con la
extensión `asvg:svgBlip` de PowerPoint, dejando el PNG como `a:blip` principal.

---

## 13. Código y tablas (motor)

`extractos_de_pagina` lee con PyMuPDF los listados (letra monoespaciada; la sangría sale de
la posición) y las tablas (`find_tables`). Se usan tres veces: se añaden al encargo de cada
lote, corrigen lo que devuelve el modelo (`ajustar_a_origen`) y rellenan lo que omite
(`anadir_lo_que_falta`). Después `fusionar_pobres`, `dividir_largas` y
`partir_codigo_y_tablas` reparten el contenido. Si cambia el esquema o el prompt, hay que
subir `VERSION_CACHE`.

## 14. El repaso del guion: una parada, no un flujo aparte

`repaso.py` es un `QDialog` y nada más: no conoce la API, no escribe ficheros y no sabe
montar un `.pptx`. La parada se decide en el motor y la organiza `trabajador.py`.

Cómo encaja:

1. La casilla «Repasar el guion antes de montar» viaja en `Peticion.parar_en_guion`.
2. `Trabajador._convertir()` genera el guion, lo verifica contra el PDF y, si esa bandera
   está puesta, **vuelve antes de montar** con `tarea="para_repasar"` y el `Guion` entero
   en `guion_objeto` (el objeto, no el JSON: los avisos de la verificación no se guardan en
   disco porque dependen del documento, no de la diapositiva).
3. `Ventana._al_terminar` ve esa tarea y abre `DialogoRepaso` **desde un
   `QTimer.singleShot(0, …)`**, no directamente: la señal `terminado` llega antes de que el
   hilo acabe de recogerse, y un diálogo modal abierto en ese momento deja el siguiente
   arranque encontrándose un hilo vivo.
4. Al aceptar, la ventana lanza otra petición con `tarea="montar"` y el guion corregido.
   `Trabajador._montar_repasado()` construye el `.pptx` sin tocar la API: coste cero.

Dos decisiones que conviene no deshacer:

- **El diálogo trabaja sobre una copia** (`copy.deepcopy`) del guion. Cancelar tiene que
  dejar las cosas exactamente como estaban, y editar en vivo el objeto del resultado no lo
  permitiría.
- **Los puntos se editan como texto**, una línea por punto, con dos espacios de sangría por
  nivel (`puntos_a_texto` / `texto_a_puntos`). Una rejilla de celdas con un desplegable de
  nivel por fila es más «correcta» y mucho más lenta de usar para corregir cuatro palabras,
  que es el caso real.

La miniatura de la figura se pide a `figuras_de_pagina()` y se guarda en una caché por
página: el mismo PDF se mira muchas veces al recorrer la lista. Si falla, se enseña un
texto y ya está — una miniatura nunca debe impedir montar la presentación.

---

## 15. La galería: el segundo hilo de la app

`galeria.py` es el único sitio, aparte de `trabajador.py`, donde la app lanza un
`QThread`. El motivo es el mismo: `catalogo_de_figuras()` extrae o rasteriza cada región de cada
página, y en un PDF de cincuenta páginas eso son varios segundos con la ventana
congelada si se hace en el hilo de la interfaz.

El patrón es el de siempre —worker `QObject` movido al hilo, señales `progreso`,
`terminado` y `fallo`—, con dos detalles propios:

- El diálogo se puede **cerrar mientras busca**: `closeEvent` avisa al buscador, pide al
  hilo que termine y lo espera con un tope. Sin ese `wait`, Qt destruye el `QThread` con
  el hilo todavía corriendo y lo dice por consola.
- `nucleo.Cancelado` no es un fallo: el buscador emite `terminado` con la lista vacía.

**Las decisiones viajan por huella, no por posición.** Descartar «la segunda figura de la
página 7» se rompe en cuanto cambia el umbral de detección o se reanaliza el PDF. La
huella es el dHash que el motor ya calcula para no repetir figuras, y se compara con
`nucleo.misma_figura()` (con holgura: dos rasterizaciones de la misma región no dan el
mismo número exacto). De ahí que `Config.figuras_excluidas` sea un `set[int]` y
`Config.figuras_elegidas` un `dict[página, huella]`.

La ventana olvida esas decisiones al cargar otro PDF, en `_al_cambiar_pdf`: eran de aquel
documento y en este apuntarían a cualquier cosa.

---

## 16. La previsión de coste: barata de calcular, por eso en vivo

`nucleo.estimar_tokens()` no lee el PDF: solo usa el `InfoPdf` que ya está en memoria
(páginas, media de caracteres) más los parámetros del formulario. Como cuesta microsegundos,
`_actualizar_prevision()` se puede colgar directamente de las señales de los campos que la
afectan —modelo, modo, páginas, lotes, cupos— sin temporizador ni hilo.

Dos cosas que conviene respetar:

- Si el rango de páginas no se entiende todavía (el usuario está escribiendo «1-»), la
  línea se **vacía** en vez de enseñar un número que no corresponde a nada.
- La previsión se construye con una `Config` nueva y desechable, no con la de la
  conversión: aquí no hay plantilla que cargar ni clave que resolver, y pedirlas haría
  lenta una línea que se recalcula con cada tecla.

---

## 17. Rehacer una diapositiva: el tercer hilo, y por qué hay un `configuracion_de()`

`Rehacedor` (en `trabajador.py`) es el tercer worker de la app, y el único que vive fuera
de la ventana principal: lo lanza y lo recoge el propio `DialogoRepaso`, que es quien está
esperando. Patrón de siempre, con una precaución propia: mientras se rehace, se desactivan
la lista de diapositivas y el botón de montar, para que nadie cambie de fila o monte la
presentación con una diapositiva en vuelo.

La traducción de `Peticion` a `nucleo.Config` está extraída a la función de módulo
**`configuracion_de()`** justo por esto. Si el `Rehacedor` construyera su propia Config, la
diapositiva rehecha podría salir con otro público, otro idioma u otra plantilla que el
resto del guion, y sería dificilísimo de ver. `Trabajador._configuracion()` llama a esa
misma función y solo añade el `cancelado` de su botón.

Lo que el panel decidió a mano no lo decide el modelo: `rehacer_diapositiva()` devuelve la
diapositiva nueva con la página, el bloque, el `sin_figura` y la figura elegida de la
vieja. Los avisos de la verificación sí se borran al sustituirla, porque describían un
texto que ya no existe.

---

## 18. Los bloques temáticos: una decisión del documento, no del formulario

`DialogoBloques` (en `dialogos.py`) vive con los demás diálogos y no sabe nada de hilos:
leer los marcadores de un PDF es instantáneo, porque no hay que rasterizar nada.

Como las decisiones de la galería, los bloques son **de ese documento**: la ventana los
olvida en `_al_cambiar_pdf`. Y como aquellas, no van a las preferencias: un bloque llamado
«Transporte neumático» no tiene sentido en el PDF siguiente.

En el formulario, la fila de bloques es deliberadamente **de una sola línea**, con la lista
entera en el tooltip. El formulario ya va justo de alto —ver §9— y una etiqueta que crece
con el número de bloques lo desbordaría en cuanto se usen cinco o seis.

---

## 19. El cierre de una conversión vive en `_montar()`

El documento de preguntas y el apunte del historial se escriben en
`Trabajador._montar()`, no en `_convertir()`. No es casualidad: hay **tres** caminos que
acaban en un `.pptx` —la conversión entera, el guion repasado en el panel y la
reconstrucción desde un JSON—, y los tres pasan por `_montar()`. Puesto en cada uno, el
siguiente camino que se añada se quedaría sin anotar y nadie lo notaría hasta echar de
menos una línea en el historial.

De ahí también `self._inicio` y `self._paginas` como estado del trabajador: `_montar()`
no recibe el `InfoPdf`, y arrastrarlo hasta allí por tres firmas distintas solo para dos
números sería peor.

En el motor, `anotar_conversion()` toma el nombre del PDF de la propia `Config` por el
mismo motivo: así la puede llamar cualquiera sin un `InfoPdf` a mano.

**El historial nunca interrumpe una conversión.** Si el fichero no se puede escribir
—carpeta de solo lectura, disco lleno—, `anotar_en_historial()` lo registra en el log de
depuración y devuelve `None`. El trabajo ya está hecho y guardado; perder el apunte es
molesto, perder la presentación sería inaceptable.

---

## 20. Recortes y rutas: dos decisiones que hay que entender

**El recorte se guarda en proporciones, no en píxeles.** `LienzoRecorte` traduce el
arrastre del ratón a cuatro números entre 0 y 1 antes de devolverlo. Es imprescindible: la
miniatura del panel está a 420 px de ancho, la figura real es mucho mayor, y al
reabrir un guion guardado se vuelve a extraer. Un recorte en píxeles de la miniatura
señalaría otra cosa cada vez.

**De la imagen propia se guarda la ruta, no una copia.** Así, si rehaces el diagrama y
vuelves a montar, sale la versión nueva sin tocar el guion. El precio es que una imagen
movida deja la diapositiva sin figura; por eso `_mostrar_figura` dice «no he podido leer
X» en vez de callarse, y `cargar_figura_propia()` valida en cuanto se elige, no al montar.

**La miniatura enseña lo que va a acabar en el `.pptx`**, con su recorte ya aplicado. Si
enseñara la figura entera, el recorte se haría a ciegas. De ahí que la caché de miniaturas
tenga por clave la tupla (imagen propia, página, figura elegida, recorte) y no solo la
página: cualquiera de las cuatro cambia lo que se ve.

**Los documentos extra se escriben en `_montar()`**, con el documento de preguntas y el
apunte del historial, por el mismo motivo que aquellos: los tres caminos que acaban en un
`.pptx` pasan por ahí.

---

## 21. La cola y la caché: dos cosas que conviene entender juntas

**`convertir_uno()` es el cuerpo compartido.** Antes, el flujo entero vivía dentro de
`ejecutar()`. Al añadir la conversión por carpetas se sacó a `convertir_uno()`, que es lo
que llaman tanto la conversión suelta como `convertir_carpeta()`. Así una cola de diez
ficheros hace exactamente lo mismo que diez conversiones sueltas: sin dos versiones del
flujo que se desincronicen a la tercera mejora.

**Cada fichero de la cola lleva su propia Config**, con `replace(cfg, pdf=…, salida=None,
contador=Contador())`. El contador nuevo es lo importante: sin él, el coste del décimo
PDF incluiría el de los nueve anteriores. Y `salida=None` es deliberado: si se fijó un
nombre a mano, se ignora, porque no se pueden escribir diez presentaciones sobre el mismo
fichero.

**Un fallo no para la cola.** `convertir_carpeta()` captura todo menos `Cancelado` y lo
anota en un `ResultadoDeFichero` con su motivo. `Cancelado` sí sube, porque ahí el usuario
ha pedido parar de verdad.

**La caché se escribe lote a lote, no al final.** Es lo que permite reanudar: si la
conversión muere en el lote 7, los seis anteriores ya están en disco. Y se escribe sobre
un temporal que después se renombra, de modo que un proceso muerto a media escritura deja
la versión anterior completa y no un JSON a medias.

**La clave de conversión decide qué se reutiliza.** Entra el contenido del PDF (no su
nombre) y todo lo que llega al prompt; NO entra lo que solo afecta al montaje —plantilla,
nombre de salida, figuras—, porque eso no se le pide al modelo. Si algún día cambian los
prompts o el esquema, hay que subir `VERSION_CACHE`: lo guardado deja de valer sin tener
que borrar nada.

**En las pruebas la caché va apagada.** Las baterías convierten el mismo PDF una y otra
vez; con la caché puesta, la segunda no llamaría a la API y no se comprobaría nada. El
ayudante `ejecutar()` de `probar.py` añade `--sin-cache` salvo que la prueba pida
`--con-cache`, y `peticion_base()` de `probar_app.py` pone `cache=False`. El grupo de la
caché es el único que la pide.

---

## 22. El modo lote: por qué por rondas y no de golpe

La Batch API invita a mandar las cuarenta llamadas de una carpeta en un solo envío. No se
puede: `prompt_lote()` le pasa a cada lote los títulos ya generados para que no repita, de
modo que el lote 3 de un PDF depende del 1 y el 2. Mandados a la vez, ninguno tendría ese
contexto y los guiones saldrían con ideas repetidas.

De ahí las **rondas**: la ronda k manda el lote k de CADA PDF. Dentro de un PDF se
conserva el orden y el contexto; entre PDF se aprovecha el envío en grupo. Con diez PDF de
cuatro lotes son cinco envíos (cuatro de contenido más el de portadas) en vez de cincuenta
llamadas.

Detalles que conviene no deshacer:

- **La espera se trocea.** `_esperar_envio()` consulta cada `ESPERA_LOTE` segundos, pero
  duerme de 0,25 en 0,25 comprobando `cfg.cancelado`. Sin eso, «Parar» tardaría veinte
  segundos en responder.
- **Cancelar cancela en la API**, con `batches.cancel()`, no solo aquí. Si no, se seguiría
  pagando por un trabajo que ya nadie va a recoger.
- **Una petición fallida no se lleva la ronda.** `enviar_ronda()` devuelve solo lo que
  salió; quien llama decide si eso es grave, que no es lo mismo un lote perdido en medio de
  un PDF que el de preguntas de repaso.
- **No se repesca.** Haría falta otra ronda por PDF y la espera se dispararía. El aviso de
  `revisar_guion()` sigue saliendo.

El coste va a mitad de precio con `Contador.coste(modelo, por_lotes=True)`, y en el
historial se reparte a partes iguales entre los PDF del envío: el contador es uno solo
para toda la ronda y no hay forma honesta de atribuirlo mejor.

---

## 23. El editor de plantillas: dos trampas de Qt

**La señal propia del botón de color.** `BotonColor` tiene `cambiado` en vez de reutilizar
`clicked`. Con `clicked` conectado al selector de color, cambiar el color desde el código
volvería a abrir el selector, y en una prueba sin pantalla el diálogo se queda colgado
esperando a que alguien lo cierre. Costó un cuelgue descubrirlo.

**La validación, separada de los diálogos.** `comprobar_nombre()` es un método estático
que devuelve `(destino, título, explicación)` sin tocar la interfaz; `guardar()` solo
enseña lo que aquella decide. Un `QMessageBox` dentro de la lógica hace que la lógica no
se pueda comprobar sin una pantalla delante.

El contraste se calcula con la fórmula de luminancia relativa de la WCAG, la misma que se
usó para diseñar las plantillas que vienen con el programa. Las parejas que se miden están
en `PAREJAS` y son solo las que de verdad acaban una encima de otra: medir todas contra
todas daría avisos de combinaciones que nunca se ven juntas.

---

## 24. El vocabulario de la interfaz: lo que se lee y lo que se envía

`vocabulario.py` guarda, en un solo sitio, los textos de los desplegables y el valor que
cada uno manda al motor: se lee «Medium» y viaja `medium`, se lee «Documento · el modelo
ve las figuras» y viaja `documento`. Antes la lista de esfuerzos estaba copiada en
`ventana.py` y en `dialogos.py`, y las etiquetas de los modos vivían sueltas en un `dict`
de la ventana: tocar una de las dos caras dejaba la otra atrás.

Tres funciones y ya: `llenar(combo, pares)` carga el desplegable, `elegir(combo, valor)`
selecciona por valor **o** por etiqueta y sin distinguir mayúsculas —hace falta porque en
los ajustes guardados antes de este cambio hay un `medium` donde ahora se lee «Medium»—, y
`valor(combo)` devuelve lo que hay que enviar. En un desplegable que se puede escribir,
`valor()` devuelve lo escrito, que es lo que permite que «Idioma» ofrezca *Español* e
*Inglés* y acepte igualmente «Valenciano».

La regla de la casa está escrita ahí arriba: **todo texto que lee el usuario empieza por
mayúscula**. Las excepciones son los identificadores literales (`claude-sonnet-5-5`,
`sk-ant-…`) y los nombres de plantilla, que el propio programa obliga a escribir en
minúsculas y con guiones. La prueba 21 recorre todos los `placeholderText` de la ventana y
falla si alguno empieza por minúscula, así que la regla se mantiene sola.

**Los perfiles tienen dos nombres.** El que escribió el usuario («SCTR») vive dentro del
JSON y es el que se enseña; el del fichero (`sctr.json`) va en minúsculas y con guiones
porque tiene que valer como nombre de fichero y como argumento de `--perfil`. Las tildes se
reducen a su letra de base antes de limpiar (`Año Técnico` → `ano-tecnico`), porque el
filtro anterior las tiraba y dejaba agujeros: `t-cnico`. `perfiles_disponibles()` devuelve
el nombre de dentro y `cargar_perfil()` acepta los dos, así que la lista, la línea de
órdenes y el botón de borrar siguen hablando del mismo perfil.


## 25. La tarjeta de avisos, «Avanzado» y la notificación de fin

**Los avisos no se parsean del texto del registro a ojo.** El motor avisa con
`log.warning`, una línea por llamada, y `PuenteRegistro` ya recibe cada línea. Allí mismo
`RecogeAvisos` (en `trabajador.py`) las agrupa: «⚠ título» abre un aviso y las líneas con
sangría que le siguen son su detalle; una línea de información lo cierra. Salen en el
resultado como `avisos` (lista de `{"titulo", "detalles"}`), junto a `figuras` y
`figuras_svg`, que lee de `ConstructorPptx`. `Ventana._acumular_avisos` los suma sin repetir
entre las dos partes de una conversión con repaso, y `_mostrar_tarjeta` los enseña.

**«Avanzado»** es un `QPushButton` plegable que llama a `QFormLayout.setRowVisible` sobre
las filas de esfuerzo, tokens, lote y máximo de diapositivas (`_filas_avanzadas`). Su estado
se guarda en `avanzado_abierto`. No hay que tocar nada más al añadir un campo: basta
meterlo en esa tupla.

**La notificación** (`_notificar` en `ventana_estado.py`) decide si hace falta —ajuste
`avisar_al_terminar` y ventana no activa— y delega en `_mostrar_notificacion`, que es la
única parte que habla con el sistema: `QApplication.alert` (rebote del Dock) y un
`QSystemTrayIcon` que solo existe mientras dura el aviso. Está separada para poder probar
la decisión sin notificaciones de verdad.

---

## 26. Formulario en dos grupos, cuadros de texto, perfiles completos, tope de coste

- **Cuadros de varias líneas.** Público, tono e instrucciones adicionales usan `CampoTexto`
  (`campo_texto.py`, un `QPlainTextEdit`) con la misma interfaz que `QLineEdit` (`text()`,
  `setText()`), así que el resto de la ventana no cambió. Hay que sobreescribir `sizeHint` **y**
  `minimumSizeHint`: Qt pide 70 px como mínimo a cualquier área de desplazamiento y un cuadro
  de dos líneas sale de tres. `una_linea_logica` lee los saltos de línea como espacios (público
  y tono); las instrucciones los conservan. En la orden de terminal, las comillas, `$` y `` ` ``
  se escapan (`_para_shell`).
- **Dos grupos.** `_grupos_contenido()` devuelve *Contenido* (idioma, textos, perfil) y
  *Estructura y extras* (bloques, repaso, además, incluir, figuras). Columnas: PDF de entrada,
  Diseño, Estructura y extras | Modelo, Contenido, Dónde se guarda. `ANCHO_RUTA` bajó de 300
  a 220 para que el ancho mínimo del formulario (968 px) no crezca: con «Dónde se guarda» en
  la columna ancha el mínimo era 1.126 px y salía barra horizontal. La comprobación «el formulario entero
  cabe en la ventana inicial» vigila que ninguna barra aparezca al abrir.
- **Perfiles con opciones.** `Perfil.opciones` (dict, opcional) guarda plantilla, figuras, SVG,
  hueco, repaso, notas, índice, cierre, guion de clase, resumen y preguntas. El motor no lo usa
  y lo conserva en el JSON; un perfil sin opciones se escribe como antes. Aplicar un perfil solo
  toca las claves que trae.
- **Tope de coste.** `Config.tope_coste` (+ `coste_previo` para las colas) lo vigila
  `comprobar_cancelacion`, que ya se llama antes de cada llamada al modelo. `TopeDeCoste` hereda
  de `Cancelado` para que todo el motor la respete, pero el `Trabajador` la captura antes y emite
  `parado_por_coste(str)`, para no contarla como cancelación del usuario. Sin tarifa conocida
  (modelo desconocido) no se vigila nada.
- **Tamaño de letra.** `aplicar_letras()` (formulario y registro), desde Preferencias →
  Apariencia; `letra_formulario` 0 = la del sistema.

## 27. Pruebas

Las pruebas viven en [`pruebas/`](../../pruebas/) (no usan `pytest`: son tres guiones, `probar.py` para el motor, `probar_app.py` para la app y `probar_proveedores.py`, que lanza los SDK de OpenAI y Google contra un servidor local que imita sus API). Los dos primeros comparten un cliente de API simulado que sustituye `anthropic.Anthropic` por una clase que responde con JSON conforme al esquema pedido — sin llamadas de red reales ni gasto. `crear_pdfs.py` genera los PDF de ejemplo la primera vez (`../pruebas/entradas/` y `../pruebas/salidas/` no se versionan; hace falta `reportlab`). La tarea **«Ejecutar las pruebas (motor + app)»** las lanza, y en GitHub las ejecuta el flujo `.github/workflows/pdf2pptxmulti.yml` en cada PR que toque `pdf2pptxmulti/`: `ruff`, `mypy`, pruebas y `bash -n` de los scripts.

**`except Exception`.** El motor tiene unos 45; casi todos son deliberados (una página rota de un PDF no debe tumbar la conversión). La regla es que **ninguno se traga el fallo en silencio**: o relanza, o informa, o deja un `log.debug(..., exc_info=True)`, que con `--verbose` enseña el traceback entero. Así un `TypeError` de verdad (un error de programación) no se confunde con «página ilegible». La prueba 28 de `probar.py` lo vigila: recorre el código y falla si aparece un `except Exception` mudo.

Para probar la interfaz sin un Mac ni pantalla, usa `QT_QPA_PLATFORM=offscreen` (ya configurado en la tarea y en el `launch.json` correspondiente). Dos cosas no se pueden probar así:

- El Llavero de macOS (`security`): en Linux, `ajustes.hay_llavero()` devuelve `False` y la app cae a la variable de entorno o a un `.env`. Compórtate como si eso fuera correcto: no es un error, es el *fallback* previsto.
- `QMessageBox.about` y otros diálogos modales bloquean esperando interacción; en una prueba automática no los abras directamente (prueba la lógica que hay detrás, no el cuadro de diálogo en sí).

## 28. Empaquetado: PyInstaller, no py2app

**Los datos de un paquete no son su código.** `python-pptx` guarda sus plantillas XML
(`templates/notesMaster.xml` y compañía) como datos del paquete y las abre en tiempo de
ejecución; PyInstaller no las ve al analizar los `import`, así que sin `--collect-data pptx`
la app se construye perfectamente y revienta al escribir las notas del ponente. Ese fallo
costó una conversión entera ya pagada, así que hay tres defensas y no una: el
`--collect-data`, un aviso **antes** de llamar a la API (`aviso_notas()`) y un
`try/except` en `ConstructorPptx._notas()` que monta la presentación sin notas en vez de
perderla. La prueba «6 novodecies» quita la plantilla a propósito y comprueba que el
`.pptx` se escribe igual.

**Lo que acabó funcionando: convertir el dato en código.** La pista decisiva fue «desde
VS Code sí funciona, empaquetada no»: el problema no era *dónde* acababan los datos, sino
que no acababan. Un empaquetador trata distinto el código y los datos: el código siempre
viaja —si no, la app ni arrancaría—, los datos pueden quedarse fuera. Así que las tres
plantillas XML de python-pptx están ahora **dentro de un `.py`**,
`motor/plantillas_pptx_incrustadas.py`, generado desde los XML de
`motor/plantillas_pptx/` por `generar_incrustadas.py`. La prueba «6 novodecies» compara
los dos byte a byte, así que no pueden separarse sin que salte, y además monta una
presentación con notas sin ninguna carpeta a mano.

El import va dentro de un `try` (el motor vale también como script suelto, donde el módulo
está en otro sitio), y PyInstaller **a veces** no ve los imports dentro de un `try`: por eso
`construir_app.sh` lo nombra con `--hidden-import`. Comprobado que llega al paquete.

**Lo que no acabó de funcionar: no depender del empaquetador.** Dos intentos se fueron al
traste por dar por bueno dónde deja PyInstaller los datos de python-pptx. La app lleva
ahora su propia copia de esas tres plantillas XML en `motor/plantillas_pptx/`, que viaja
por el mismo `--add-data` que `motor/plantillas/` — el único camino que sabemos que
funciona dentro del `.app`, porque las plantillas de diseño nunca han fallado ahí. Lo
demás son refuerzos, no la defensa principal.

`--collect-data pptx` **no bastó**: en un `.app` de macOS los datos pueden acabar en
`Contents/Resources/pptx/templates` mientras el código va a `Contents/Frameworks`, que es
lo que `__file__` apunta y donde python-pptx mira. Lo que sí funciona —y es lo que ya se
hacía con `motor/plantillas/`— es `--add-data` con destino explícito. Además,
`instalar_respaldo_pptx()` enseña a python-pptx a mirar también en `sys._MEIPASS` y en
`Contents/Resources`, parcheando `parse_from_template` solo si sus plantillas no están
donde él cree. Ojo: `pptx.oxml.slide` y `pptx.oxml.theme` importan esa función **por su
nombre**, así que hay que sustituirla en los tres módulos, no solo en `pptx.oxml`.

**La causa de verdad (Python 3.15.2 + PyInstaller).** Nada de lo anterior arreglaba las
notas porque el parche se saltaba el caso «las plantillas existen». En la app, el código
de `pptx.oxml` va dentro del archivo comprimido: su `__file__` apunta a una carpeta
`oxml/` que **no existe en disco**, y python-pptx abre `<__file__>/../templates/…`. El
sistema falla al pasar por `oxml/` aunque `pptx/templates/notesMaster.xml` esté en su sitio
(por eso `Presentation()`, que usa `pptx/templates/default.pptx` sin pasar por `oxml/`,
sí funcionaba). La comprobación «¿están donde deben?» miraba la ruta directa, decía que sí
y no instalaba nada. Moraleja: **no se comprueba si el dato existe, se comprueba si lo que
lo carga funciona**. Ahora el respaldo se instala siempre (llama primero a la función
original y solo si falla busca en otro sitio, y al final en las plantillas incrustadas) y
es idempotente. La prueba 26 de `probar.py` finge esa ruta rota con `pptx.oxml.__file__`;
las anteriores tocaban `pptx.__file__`, que no es la que cuenta, y por eso pasaban.

**Dentro de la app y junto a la app no son lo mismo.** `ajustes.carpeta_de_recursos()`
devuelve `sys._MEIPASS` cuando está congelada (ahí viajan los manuales) y
`carpeta_junto_a_la_app()` sube desde `sys.executable` hasta la carpeta que contiene el
`.app` (ahí busca el usuario su `.env`; dentro del bundle no vale, va firmado y es de solo
lectura). Antes las dos eran `Path(__file__).parent`, y por eso el menú Ayuda no
encontraba nada en una app copiada a `~/Applications`.

**El script comprueba lo que empaqueta, dos veces.** Lo que tiene que viajar dentro del
`.app` se declara una sola vez en el array `DATOS`; antes de construir se comprueba que
cada origen existe (si falta, la copia de trabajo está incompleta y más vale enterarse
ahí), y después de construir se comprueba que los ficheros esenciales están **dentro** del
bundle, mirando en `Contents/Resources` y en `Contents/Frameworks`. Si falta alguno, el
script sale con error y enseña lo que sí hay. Esto nació de una tarde de arreglos que
parecían no funcionar: la app se construía «correctamente» y le faltaban ficheros dentro,
y no había forma de saberlo hasta usarla.

**Nada de comentarios dentro de un array de argumentos.** Según la versión de bash, un `#`
dentro de `ARGS=( … )` puede no tratarse como comentario y acabar como argumento de
`pyinstaller`. Los comentarios van encima del array. La prueba 22 lo comprueba.

**La carpeta de preparación va fuera de `build/`.** Dentro de `build/` manda PyInstaller
(`--clean` la vacía), así que las plantillas que se juntan para empaquetar se preparan en
`.empaquetado/`, que está en el `.gitignore`.

**La versión se enseña al convertir.** `nucleo.VERSION` sale en la primera línea del
registro, con «(empaquetada)» si lo está. Sin eso no hay manera de saber, desde una
captura de pantalla, si lo que se está ejecutando lleva el arreglo o es la copia de
`~/Applications` de hace media hora.

**La copia instalada no se actualiza sola.** `construir_app.sh` deja la app en `dist/`;
quien la abre desde el Launchpad usa la de `~/Applications`. Por eso el script la copia
allí siempre y sobrescribe la anterior (antes preguntaba, y solo si ya había una). Copia
con `ditto` a un nombre provisional y después renombra, para no dejar la instalada a
medias si la copia falla. La prueba 36 lo ejercita.

## 29. Ver el resultado sin salir de la app y el `.dmg` con `diskutil image`

- **Visor de diapositivas** (`vista_resultado.py`). No se renderiza el `.pptx`: se reutiliza el
  dibujo de `VistaPlantilla`, que ahora admite una `Diapositiva` real (`mostrar(plantilla,
  diapositiva, numero)`) y, sin ella, sigue pintando el texto de muestra del editor de
  plantillas. Menos fiel que LibreOffice, pero sin dependencias ni procesos externos.
- **En Linux, con LibreOffice** (`render_libreoffice.py`): un `QProcess` convierte el `.pptx` a
  PDF con un perfil temporal (`-env:UserInstallation`, para no chocar con un LibreOffice
  abierto), PyMuPDF dibuja las páginas y sustituyen a la vista aproximada. Los avisos se
  sitúan emparejando títulos, porque el `.pptx` tiene además portada, índice y cierre. En
  macOS no se activa. Inkscape no se usa.
- **De dónde sale el guion.** `Trabajador._montar` es el punto por el que pasan los tres
  caminos que acaban en un `.pptx`; guarda ahí `(guion, plantilla)` y `run()` lo añade al
  resultado como `"vista"`. La ventana lo conserva en `vista_resultado` y activa el botón.
  Es un objeto Python que cruza la señal `terminado(dict)`; no se serializa.
- **Texto largo.** Títulos, viñetas y remate se recortan con `elidedText`: una diapositiva
  real, al contrario que la de muestra, puede traer líneas más largas que la miniatura.
- **Previsión de diapositivas.** `prever_diapositivas(cfg, info, apuntes)` (motor) devuelve
  mínimo/probable/máximo. Con historial usa la mediana de (diapositivas − portada/índice/cierre)
  por página; sin él, una rampa lineal de 1,0 a 0,45 diapositivas por página entre 800 y 3.500
  caracteres por página. Son cifras de partida, no medidas: la horquilla es ×0,75–×1,30. El
  máximo del formulario es orientativo (la previsión lo usa de tope, el motor no recorta) y, si
  es bajo para el PDF, `sugerido` alimenta el botón
  «Subir el máximo a N».
- **Regenerar.** `Peticion.regenerar` hace que `_convertir` calcule la clave de la conversión
  y llame a `nucleo.olvidar_conversion(clave)` antes de `generar_guion`: no se lee nada
  antiguo y lo nuevo se guarda. Convertir nunca lee el JSON del guion (solo la caché), así que
  borrar la entrada basta. Si la caché está desactivada en Preferencias, no hay nada que borrar.
- **La ventana del `.dmg`.** `crear_dmg.sh` usa `dmgbuild` (se instala solo en el `.venv`)
  con `dmg_ajustes.py` (tamaño de la ventana, posición de los iconos, sin barras) y un fondo
  que dibuja `fondo_dmg.py` con Pillow, a 1× y 2× unidos con `tiffutil` para Retina. Las
  coordenadas de los dos ficheros tienen que coincidir (la prueba 31 bis lo comprueba).
  Si algo falla, cae al `.dmg` sencillo de abajo, y `DMG_SENCILLO=1` lo fuerza.
- **`crear_dmg.sh` y `diskutil image` (el `.dmg` sencillo).** Se crea solo con
  `diskutil image create from --format UDZO --volumeName …` (macOS 14+), sin respaldo a
  `hdiutil create`. Para comprobarlo se monta con `diskutil image attach` y se expulsa con
  `diskutil eject`, con `hdiutil` como respaldo; `hdiutil verify` se mantiene porque
  `diskutil image` no tiene orden equivalente. Probado solo con programas simulados
  (prueba 31); falta una pasada real en un Mac, incluida la firma y la notarización.

Las demás apps PySide6 del repositorio (`macos/notas-rapidas/app_pyside6`) también usan **PyInstaller**, no `py2app`: con Qt, PyInstaller detecta mejor los *plugins* nativos (plataforma, estilos, códecs de imagen) sin configuración adicional. `construir_app.sh` sigue el mismo patrón que esa app: entorno virtual propio, conversión de icono con `sips`/`iconutil`, `pyinstaller --windowed`, firma *ad-hoc* con `codesign`. Para distribuir el `.app` a otros Macs (fuera del que lo construyó) hace falta una cuenta de desarrollador de Apple, firma con certificado real y notarización — fuera del alcance de este script.

## 30. Versión para Linux

Mismo código; en `../../app-linux/` solo hay scripts. Lo que cambia según el sistema se decide en
`ajustes.py` (`ES_MAC`, `EXPLORADOR`, `NOMBRE_LLAVERO`): el llavero es `security` en macOS y
`secret-tool` en Linux (el secreto entra por la entrada estándar). Empaquetada en Linux, el `.env`
se busca en `~/.config/pdf2pptxmulti/` y `main.py` repone `LD_LIBRARY_PATH` para que las órdenes
del sistema no hereden las bibliotecas de PyInstaller. Se ha construido y arrancado en Ubuntu 24.04
con Python 3.13; **falta probarla en Debian 13**.

## 31. Ecuaciones de Word y MathType

Word con MathType escribe cada paréntesis, signo y variable como un fragmento suelto (fuentes
`SymbolMT` y `MT-Extra`), y buscar líneas casi enteras en fuente matemática no encuentra nada.
`_cajas_de_ecuacion_fragmentada` agrupa esos fragmentos y une matriz, «=» y vector en una sola
caja. Viene del PR #78 de pdf-a-pptx.


## 32. Nombre de salida y cambio de PDF

El campo **Nombre** se rellena solo con el del PDF (`clase.pdf` → `clase.pptx`). Al elegir otro
PDF se actualiza, **salvo que el nombre se haya escrito a mano**: `_nombre_desde_pdf()` solo lo
cambia si está vacío o si es el que se puso solo con el PDF anterior. Si se vacía el campo, vuelve
a tomarse del PDF. La prueba 38 de `probar_app.py` lo comprueba.

## 33. Requisitos y fallos no previstos

- `requisitos.py` no importa Qt ni el motor: `main.py` mira las bibliotecas obligatorias antes
  de cargar la ventana, y la ventana repite la comprobación completa al mostrarse
  (`al_arrancar`). Cada comprobación va protegida: ninguna puede impedir el arranque.
- `errores.py` pone `sys.excepthook` y `threading.excepthook`. La ventana del fallo se abre
  siempre en el hilo de la interfaz (señal en cola) y no se apila si el fallo se repite.
- `MACOS_MINIMO` (en `requisitos.py`) y `construir_app.sh` tienen que decir lo mismo.

## 34. Funciones grandes: cómo se trocearon y cómo mantenerlas pequeñas

Entre la 1.10.12 y la 1.10.25 se refactorizaron las catorce funciones más complejas del motor y de la app (complejidad ciclomática de 23 a 70), sin cambiar su comportamiento. Quedan como orquestadoras que llaman a funciones pequeñas con un nombre que dice lo que hacen. La media del código es A (4,6) y no queda ninguna función de nivel E (30 o más); las once de nivel D (21–30) se dejaron como están a propósito, porque son geometría de PDF donde un cambio sutil pasa sin verse.

| Función | Fichero | Antes → después | Piezas nuevas |
|---|---|---|---|
| `crear_plantilla_desde_pptx` | `motor/plantillas.py` | 70 → 9 | `_abrir_presentacion`, `_colores_deducidos`, `_tamanos_deducidos`, `_pie_deducido`, `_portada_oscura`, `_datos_de_plantilla` |
| `_candidatas` | `motor/figuras_regiones.py` | 38 → 9 | `_palabras_de`, `_tamano_admisible`, `_tope_de_texto`, `_candidata_de_region`, `_anadir_ecuaciones` |
| `ConstructorPptx.construir` | `motor/constructor.py` | 35 → 3 | `_planificar_figuras`, `_figura_de`, `_figuras_extra_de`, `_montar_diapositivas`, `_ecuaciones_del_texto`, `_informar_de_figuras` |
| `generar_guion` | `motor/guion.py` | 34 → 13 | `_Cronometro`, `_lo_ya_generado`, `_planificar`, `_datos_del_lote`, `_adelantar_si_toca`, `_sumar_diapositivas`, `_rematar_guion` |
| `_componer_listado` | `motor/extractos.py` | 31 → 7 | `_ancho_de_letra`, `_lineas_del_listado`, `_sin_numeros_de_linea` |
| `imagen_de_pagina` | `motor/figuras_propias.py` | 29 → 8 | `_candidatas_de_la_pagina`, `_entregar_figura` |
| `completar_notas` | `motor/notas.py` | 23 → 9 | `_sin_notas`, `_textos_de_las_paginas`, `_pedir_las_nuevas` |
| `_Copia._montar` | `motor/copia_pptx.py` | 40 → 16 | `_encajar_en_la_diapositiva`, `_borrar_el_texto_escrito`, `_poner_lo_grafico`, `_poner_los_textos` |
| `main` (línea de órdenes) | `motor/ejecucion.py` | 40 → 4 | `_orden_que_no_necesita_pdf`, `_preparar_el_pdf`, `_orden_sobre_el_pdf`, `_reconstruir_desde_guion`, `_copiar_desde_pptx`, `_ejecutar_orden` |
| `revisar_guion` | `motor/revision.py` | 38 → 14 | `_avisar_de_paginas_sin_cubrir`, `_avisar_de_bloques`, `_avisar_de_lo_no_verificado` |
| `_unica_imagen` | `motor/figuras_imagen.py` | 32 → 3 | `_imagen_sin_deformar`, `_hay_algo_mas_en_la_region` |
| `_orden_equivalente` | `ventana_conversion.py` | 31 → 1 | `_orden_de_entrada_y_salida`, `_orden_del_modelo`, `_orden_del_aspecto_y_el_texto`, `_orden_de_las_casillas`, `_orden_de_los_ajustes` |
| `_sin_formulas_repetidas` | `motor/constructor_figuras.py` | 31 → 9 | `_formulas_candidatas`, `_quitar_las_ya_escritas`, `_se_queda_vacia` |
| `lo_que_queda_fuera` | `motor/cobertura.py` | 31 → 17 | `_hay_listado_sin_poner`, `_hay_tabla_sin_poner`, `_figuras_sin_poner`, `_informe_de_lo_que_falta` |

(`_renglones` de `texto_pptx.py` y `colocar_huerfanas` de `reparto_figuras.py` se troceaban ya en la 1.10.10 y la 1.10.11: complejidad 56 → 1 y 56 → 9.)

**Medirlo.** Con `radon` (no es dependencia de la app; se instala aparte): `radon cc -s -n C motor *.py` lista lo que pasa de 15, y `radon cc -a motor *.py` da la media. Criterio práctico: una función por encima de 30 se trocea al tocarla; por encima de 20, se mira.

**Cambiar una función grande sin romperla.** Las baterías de `pruebas/` no bastan para refactorizar: pasan aunque cambie un detalle que no comprueban. El método que se usó, una función por PR:

1. Antes de tocar nada, un script que ejecuta la función sobre muchas entradas (todos los PDF de `pruebas/entradas/` y `pruebas/referencia/`, más entradas aleatorias con semilla fija) y saca un hash de lo que devuelve y de lo que registra. Se ejecuta dos veces: si no sale igual, la entrada no es determinista y hay que fijarla antes de seguir. Lo que depende de un modelo se simula (`ClienteFalso` de `probar.py`, o una sustitución de `llamar_modelo`).
2. Se trocea, y el hash tiene que salir idéntico. Si cambia, el cambio es del refactor, no de la prueba.
3. Después, las tres baterías, `ruff`, `mypy` y la auditoría del repositorio.

Los lotes en paralelo de `generar_guion` y la conversión de una carpeta entera no son deterministas ni antes del refactor; en esos casos se comparó solo lo estable (código de salida, o el conjunto de resultados).
