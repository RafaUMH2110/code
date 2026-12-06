# PDF2PPTXGraph: análisis de mejoras

Dec 5, 2026 · @Rafa

## Resumen

Lo primero es asegurar la calidad del resultado y la comodidad de la ventana; las funciones nuevas pueden esperar. PDF2PPTXGraph tiene muchas funciones y buenas pruebas con la API simulada, pero los últimos fallos aparecieron al usarlo con un documento real.

| Prioridad | Qué haría | Por qué |
| --- | --- | --- |
| 1 | Probar en GitHub con PyMuPDF 1.x y 2.x, y con documentos reales de referencia | Las tablas falsas del organigrama no se detectaron porque solo se probó con 2.x |
| 2 | Que la ventana se adapte a pantallas de menos de 1440 puntos de ancho | A 1280 ya aparece desplazamiento horizontal |
| 3 | Vista previa fiel en el repaso, con figuras y tablas | Los errores de figuras y tablas se ven hoy al abrir el .pptx |
| 4 | Que el modelo elija la figura de una lista numerada | El reparto por posición sigue siendo una suposición |
| 5 | Usar los marcadores de posición de PowerPoint | Permitiría cambiar de diseño y mejoraría la accesibilidad |

En las tablas siguientes, el esfuerzo es una estimación: **P** (menos de medio día), **M** (uno o dos días) y **G** (varios días).

## Código

El principal problema de mantenimiento es el motor: 9.678 líneas en un solo fichero, copiado además dos veces.

### Arquitectura

| Mejora | Detalle | Esfuerzo |
| --- | --- | --- |
| Dividir el motor en un paquete | Módulos para lectura del PDF, figuras, tablas y código, diálogo con el modelo, guion, montaje y línea de órdenes | G |
| Eliminar la copia duplicada | La app y el script importarían el mismo paquete. Requiere decidir cómo convive con la norma de apps autocontenidas | M |
| Partir `ConstructorPptx` | Unas 1.000 líneas y 32 métodos; un módulo por tipo de diapositiva | M |
| Agrupar `Config` | 41 campos en una sola clase; separar lectura, modelo, contenido y montaje | M |
| Partir las funciones largas de la ventana | `_grupos_contenido` tiene 203 líneas | P |

### Robustez

| Mejora | Detalle | Esfuerzo |
| --- | --- | --- |
| Versionar las instrucciones en la clave de caché | La clave no incluye las instrucciones fijas al modelo: tras mejorarlas, se sigue reutilizando el texto antiguo | P |
| Revisar los `except Exception` | 51 en el motor; limitar cada uno a los errores esperados y registrar el resto | M |
| Guardar el registro en fichero | Un registro por conversión, con rotación, facilitaría diagnosticar fallos sin copiar el terminal | P |
| Avisar de lo que se queda fuera | Informe final con figuras, tablas y páginas del PDF que no están en ninguna diapositiva | M |

### Rendimiento

- **Lotes en paralelo (M).** Hoy se redactan uno tras otro. Con «Planificar antes de redactar», cada lote ya conoce su parte y podrían lanzarse a la vez, vigilando los límites de la API.
- **Figuras en segundo plano (P).** Analizarlas mientras responde el modelo, y guardar el resultado por huella del PDF.
- **Medir antes de optimizar (P).** Registrar el tiempo de cada fase.

### Pruebas y distribución

| Mejora | Detalle | Esfuerzo |
| --- | --- | --- |
| Matriz de versiones en GitHub | Hoy solo Ubuntu con Python 3.12; añadir PyMuPDF 1.28 y 2.2, Python 3.14 y un ejecutor de macOS | P |
| Documentos de referencia | Varios PDF reales con lo que se espera de cada uno: figuras, tablas y orden | M |
| Prueba opcional con la API real | Manual y con tope de coste, para vigilar cambios de comportamiento del modelo | M |
| Probar el `.deb` en un Debian 13 limpio | El icono y el lanzador no se han probado en un escritorio real | P |
| Publicar versiones desde GitHub | Generar `.dmg` y `.deb` al etiquetar, con número de versión y notas | M |
| Firmar y notarizar la app de macOS | El script ya lo contempla; falta el certificado de desarrollador | P |
| Cambiar el modelo por defecto | De `claude-sonnet-5` a `claude-sonnet-5-5`: [mismo precio de entrada y salida](https://platform.claude.com/docs/en/models/overview). Comparar antes con tus documentos | P |

## Calidad de la conversión

El mayor margen está en las figuras y en cómo se escribe el `.pptx`. Los ejemplos salen de tu capítulo de TCP/IP.

| Mejora | Detalle | Esfuerzo |
| --- | --- | --- |
| El modelo elige la figura | Darle la lista de figuras con su pie («Figura 2.2…») y que indique cuál usa, en lugar de deducirlo de la página y la posición | M |
| Colocar figuras huérfanas | El organigrama de la página 17 no aparece porque ninguna diapositiva cita esa página | P |
| Varias figuras por diapositiva | Útil para comparar, por ejemplo las clases A y B | M |
| Marcadores de posición reales | Las diapositivas generadas usan un diseño en blanco con cuadros de texto. Con títulos y cuerpos de PowerPoint funcionarían la vista Esquema y el cambio de tema | G |
| Texto alternativo en las figuras | No se escribe ninguno; puede salir del pie o del propio modelo | P |
| Fórmulas como ecuaciones editables | Hoy se tratan como texto o imagen | G |
| Esquemas como formas editables | Convertir organigramas y diagramas de bloques sencillos en formas de PowerPoint | G |
| Detección de repeticiones | Tras redactar, buscar diapositivas casi iguales y fusionarlas | M |
| Preferir columnas para comparar | TCP y UDP salieron en dos diapositivas al planificar | P |
| Aviso de erratas del original | Señalar valores imposibles, como la dirección `10.255.255.2555`, sin corregirlos en silencio | M |
| Análisis de disposición de PyMuPDF 2.2 | Probar si mejora la detección de figuras. Requiere Python 3.14 o anterior; sin comprobar | M |

## Interfaz gráfica

La ventana pide más anchura de la que ofrecen muchos portátiles. El panel de parámetros mide 968 puntos fijos junto al registro.

| Ancho de la ventana | Parámetros ocultos a la derecha |
| --- | --- |
| 980 | 382 puntos |
| 1280 | 82 puntos |
| 1440 o más | ninguno |

### Distribución

| Mejora | Detalle | Esfuerzo |
| --- | --- | --- |
| Diseño adaptable | Pasar a una columna cuando no quepan dos, o repartir en pestañas: Documento, Diseño, Contenido, Modelo | M |
| Registro plegable | El panel derecho ocupa mucho espacio antes de convertir; mostrar ahí primero un resumen y la previsión de coste | M |
| Opciones básicas y avanzadas | A la vista solo PDF, plantilla, público y Convertir | M |
| Reubicar opciones | «Planificar» y «Repasar» están en «Dónde se guarda», aunque son pasos de la conversión | P |
| Jerarquía de botones | Destacar «Convertir» y agrupar «Solo el guion» y «Regenerar» como opciones secundarias | P |

### Repaso y resultado

| Mejora | Detalle | Esfuerzo |
| --- | --- | --- |
| Vista previa fiel | La vista aproximada no muestra figuras, tablas ni portada; la real solo existe en Linux con LibreOffice. Dibujar esos elementos, o usar LibreOffice también en macOS | M |
| Miniaturas en la lista | Ver de un vistazo qué diapositivas están vacías o llevan figura | M |
| Cambiar figuras arrastrando | Mover una figura de una diapositiva a otra, como habría convenido con las clases A y B | M |
| Deshacer y rehacer | El repaso permite borrar, mover y duplicar, pero no deshacer | M |
| Unir y dividir diapositivas | Complemento natural del repaso | M |
| Comparar con el PDF | La página de origen junto a la diapositiva que se edita | M |

### Uso diario

- **Explicaciones donde faltan (P).** En la ventana principal no tienen ayuda emergente 4 de los 8 desplegables.
- **Progreso por fases (P).** Plan, lote 2 de 5, figuras y montaje, con tiempo y coste acumulados.
- **Errores con solución (P).** Cada fallo habitual con un botón que lleve a arreglarlo, como abrir Preferencias si falta la clave.
- **Accesibilidad (M).** Revisar nombres para lectores de pantalla, orden del tabulador y modo oscuro; no los he comprobado.
- **Asistente de primera vez (M).** Clave de API, carpetas y un PDF de ejemplo.

## Funcionalidades nuevas

Las de mayor valor para docencia son las que aprovechan el guion ya generado, sin repetir toda la conversión.

| Funcionalidad | Qué permitiría | Esfuerzo |
| --- | --- | --- |
| Otros formatos de salida | Apuntes del alumnado, guion de clase o cuestionario para Moodle (GIFT o XML) a partir del mismo guion | M |
| Exportar a PDF | La presentación y las páginas de notas, mediante LibreOffice o PowerPoint | P |
| Varios PDF en una presentación | Un tema repartido en varios documentos. Hoy cada PDF genera la suya | M |
| Otras entradas | Word, Markdown o páginas web | G |
| Actualizar una presentación | Cuando cambia el PDF, rehacer solo lo afectado y conservar tus correcciones | G |
| Pedir cambios en lenguaje natural | «Resume el bloque 3 en cinco diapositivas» sobre el guion ya hecho | M |
| Diapositivas de actividad | Preguntas intercaladas al final de cada bloque, con la solución en las notas. Amplía el repaso actual | P |
| Versión en otro idioma | Traducir el guion conservando figuras y estructura | M |
| Animaciones sencillas | Aparición de los puntos uno a uno, como opción | M |
| Narración | Audio a partir de las notas; necesita un servicio de voz externo | G |

## Plan por fases

Propongo cuatro fases, cada una con su propio PR y probada por ti antes de seguir.

1. **Seguridad ante fallos:** matriz de versiones, documentos de referencia, instrucciones en la clave de caché, registro en fichero e informe de lo que queda fuera.
2. **Interfaz:** diseño adaptable, opciones reubicadas, vista previa fiel y miniaturas en el repaso.
3. **Calidad:** elección de figuras por el modelo, figuras huérfanas, texto alternativo y marcadores de posición.
4. **Ampliaciones:** las funcionalidades nuevas que más uses. La división del motor conviene hacerla antes de esta fase.

## Alcance del análisis

- Se basa en la rama del [PR #86](https://github.com/RafaUMH2110/code/pull/86), con medidas sobre el código y las dos presentaciones de tu capítulo.
- La ventana se ha medido en Linux sin pantalla. En macOS, las tipografías pueden dar cifras algo distintas.
- No he hecho conversiones con la API real ni pruebas con usuarios, y no he revisado cada línea del motor.
- Las propuestas no están implementadas.
