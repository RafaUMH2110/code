# PDF2PPTXMulti: posibles mejoras

11 de diciembre de 2026 · Rafa

## Resumen

El desarrollo sigue solo en PDF2PPTXMulti; PDF2PPTXGraph se deja como está desde el 11-12-2026. Lo que más conviene ahora es comprobarla con uso real.

| Prioridad | Qué haría | Por qué | Esfuerzo |
| --- | --- | --- | --- |
| 1 | Usarla con materiales distintos (apuntes largos, tablas, código, esquemas) | Se ha revisado sobre todo con documentos cortos con fórmulas | P |
| 2 | Publicar los instaladores desde GitHub | Evita construir en cada equipo | M |
| 3 | Actualizar una presentación cuando cambia el PDF | Conserva las correcciones de un curso a otro | G |

Esfuerzo estimado: **P** (menos de medio día), **M** (uno o dos días), **G** (varios días).

## Ecuaciones

| Mejora | Detalle | Esfuerzo |
| --- | --- | --- |
| Ecuaciones en tablas y grupos | Hoy quedan como texto en una línea | M |
| Fórmulas en títulos y notas | No se piden en LaTeX | P |
| Ver la fórmula al repasar | El repaso muestra el LaTeX; una vista compuesta ayudaría a detectar errores | M |

## Perfiles

| Mejora | Detalle | Esfuerzo |
| --- | --- | --- |
| Exportar también la plantilla | El fichero lleva solo su nombre: en otro equipo puede no existir | M |
| Importar y exportar desde la línea de órdenes | Hoy `--perfil` rechaza un fichero exportado | P |

## Resultado e interfaz

| Mejora | Detalle | Esfuerzo |
| --- | --- | --- |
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
| Prueba opcional con la API real | Manual y con tope de coste | M |
| Publicar versiones | Generar `.dmg` y `.deb` al etiquetar, con notas de versión | M |
| Firmar y notarizar en macOS | Evita el permiso manual en cada Mac; requiere cuenta de desarrollador de Apple | P |
| Revisar los `except Exception` | 59 en el motor | M |
| Dividir los ficheros grandes | Más de 8.000 líneas de pruebas en pocos ficheros, y `ventana_conversion.py` está cerca del tope de 900 | M |
| Ordenar los manuales | Los apartados 18 a 23 del manual de la app son añadidos sueltos: repartirlos en sus capítulos | P |
| Índice del manual de línea de órdenes | No coincide con la numeración de sus apartados | P |

## Hecho el 11-12-2026

- Perfiles que se exportan e importan (1.8.0).
- Sin fórmulas repetidas ni separadores sin contenido (1.8.1).
- Fórmulas cortas, bandas de título, márgenes y «Ecuaciones editables» sin repetir el guion (1.9.0).
- Notas del ponente en las diapositivas que se quedaban sin ellas (1.10.0).

## Plan por fases

Cada fase con su propio PR y probada por ti antes de seguir.

1. **Uso real:** dos o tres materiales distintos de tus asignaturas.
2. **Distribución:** publicar y firmar los instaladores.
3. **Ampliaciones:** las funciones nuevas que vayas a usar.

## Alcance

- Actualizado con PDF2PPTXMulti 1.10.0.
- Es una revisión dirigida, no de cada línea del motor. Los esfuerzos son estimaciones.
- No incluye pruebas con las API reales ni en un Mac.
- Ninguna propuesta está implementada.
