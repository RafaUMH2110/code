# PDF2PPTXGraph y PDF2PPTXMulti: posibles mejoras

11 de diciembre de 2026 · Rafa

## Resumen

Las dos apps ya hacen mucho. Lo que más conviene ahora es comprobarlas con uso real y dejar de mantener dos copias casi iguales.

| Prioridad | Qué haría | Por qué | Esfuerzo |
| --- | --- | --- | --- |
| 1 | Probar con las API reales y abrir los resultados en PowerPoint | Las ecuaciones en el texto no se han probado así, ni OpenAI y Google contra sus servicios | P |
| 2 | Afinar las ecuaciones con tus prácticas | En `Algebraicos.pdf` queda una fórmula sin detectar y la banda del título entra como figura | M |
| 3 | Decidir qué pasa con Graph y Multi | Hoy cada cambio se hace y se prueba dos veces | G |
| 4 | Publicar los instaladores desde GitHub | Evita construir en cada equipo | M |

Esfuerzo estimado: **P** (menos de medio día), **M** (uno o dos días), **G** (varios días).

## Ecuaciones

| Mejora | Detalle | Esfuerzo |
| --- | --- | --- |
| Detectar fórmulas cortas | La de `G(s)` en la página 1 de `Algebraicos.pdf` tiene pocos fragmentos y no entra como figura | M |
| Descartar bandas decorativas | El fondo gris de un título se toma como figura vectorial | P |
| Ecuaciones en tablas y grupos | Hoy quedan como texto en una línea | M |
| Fórmulas en títulos y notas | No se piden en LaTeX | P |
| No repetir toda la conversión | Marcar o desmarcar «Ecuaciones editables» vuelve a pedir el guion entero, con su coste. Bastaría convertir las fórmulas del guion ya redactado | M |
| Ver la fórmula al repasar | El repaso muestra el LaTeX; una vista compuesta ayudaría a detectar errores | M |

## Perfiles

| Mejora | Detalle | Esfuerzo |
| --- | --- | --- |
| Exportar también la plantilla | El fichero lleva solo su nombre: en otro equipo puede no existir | M |
| Importar y exportar desde la línea de órdenes | Hoy `--perfil` rechaza un fichero exportado | P |

## Resultado e interfaz

| Mejora | Detalle | Esfuerzo |
| --- | --- | --- |
| Notas en todas las diapositivas | Faltan en las de solo figura y en las continuaciones de tabla o código | P |
| Secciones plegables en Graph | Multi las tiene y la ventana ocupa menos | M |
| Mejor entrada de Markdown | Las tablas quedan como texto y los caracteres no latinos salen como «?» | M |

## Funciones nuevas

| Funcionalidad | Qué permitiría | Esfuerzo |
| --- | --- | --- |
| Actualizar una presentación | Cuando cambia el PDF, rehacer solo lo afectado y conservar tus correcciones | G |
| Word como entrada | Convertir apuntes `.docx` sin pasar antes por PDF | M |
| Animaciones sencillas | Puntos que aparecen uno a uno, como opción | M |
| Narración | Audio a partir de las notas, con un servicio de voz externo | G |

## Código, pruebas y distribución

| Mejora | Detalle | Esfuerzo |
| --- | --- | --- |
| Una sola base de código | 47 de los 86 ficheros de código de la app son iguales salvo el nombre. Opciones: dejar solo Multi (que ya usa Claude) o compartir el motor. Lo segundo cambia la norma de apps autocontenidas | G |
| Prueba opcional con la API real | Manual y con tope de coste | M |
| Publicar versiones | Generar `.dmg` y `.deb` al etiquetar, con notas de versión | M |
| Firmar y notarizar en macOS | Evita el permiso manual en cada Mac; requiere cuenta de desarrollador de Apple | P |
| Revisar los `except Exception` | 55 en el motor de Graph y 59 en el de Multi | M |
| Dividir los ficheros grandes | Cada app tiene más de 7.000 líneas de pruebas en pocos ficheros, y `ventana_formulario.py` de Graph está cerca del tope de 900 | M |
| Ordenar los manuales | Los apartados 18 a 23 del manual de la app son añadidos sueltos: repartirlos en sus capítulos | P |
| Índice del manual de línea de órdenes | No coincide con la numeración de sus apartados | P |

## Plan por fases

Cada fase con su propio PR y probada por ti antes de seguir.

1. **Comprobación real:** API reales y PowerPoint, con dos o tres prácticas tuyas.
2. **Ecuaciones:** detección, bandas decorativas y conversión sin repetir el guion.
3. **Una sola base de código:** antes de añadir funciones grandes.
4. **Ampliaciones:** las funciones nuevas que vayas a usar.

## Alcance

- Se basa en la rama `feat/pdf2pptx-exportar-perfiles` (Graph 1.7.0 y Multi 1.8.0).
- Es una revisión dirigida, no de cada línea del motor. Los esfuerzos son estimaciones.
- No incluye pruebas con las API reales ni en un Mac.
- Ninguna propuesta está implementada.
