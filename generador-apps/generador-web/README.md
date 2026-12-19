# GenApp — generador de apps en el navegador

Versión web (un solo fichero, `GenApp.html`) de `../optimizada-vscode/generar_app.py`. Genera o modifica **apps web de un solo HTML** con la API de Anthropic, OpenAI o Gemini, sin instalar nada ni usar terminal.

## Uso
1. Abre `GenApp.html` en el navegador (doble clic). No necesita servidor.
2. En el panel **Modelo** elige proveedor y modelo y pega tu clave de API. Solo se guarda en el navegador si marcas «Recordar» (no lo uses en un equipo compartido).
3. Describe la app y pulsa **Generar**. Después pide cambios en el chat (Ctrl/Cmd+Intro).

## Qué hace (equivale al script)
- Modos: crear, modificar a partir de un HTML (`--base`), variantes con galería (`--variantes`) y chat con comandos `/deshacer`, `/historial`, `/modelo`, `/validar`, `/guardar`, `/gasto`, `/ayuda`.
- Mismo prompt de sistema y misma plantilla base; pie con autoría, «Última modificación» actualizada y «Generado con IA · Revisado por el autor».
- Reintentos con espera creciente; si la respuesta se trunca, duplica `max_tokens` (hasta 64000) y suma el consumo de ambos intentos.
- Caché de prompts de Anthropic (`cache_control`), consumo y coste estimado por llamada y acumulado.
- Validación del HTML, del JavaScript y de claves filtradas; importar/exportar configuración.

## Plantillas de estilo
Además de la base del script, hay cinco plantillas para elegir, todas con el mismo pie de página y compatibles con modo oscuro:

| Plantilla | Carácter |
|---|---|
| Base (clásica) | La del script: cabecera sencilla y tarjeta central |
| Editorial | Papel cálido, serif, columna estrecha |
| Panel oscuro | Barra superior fija, tarjetas en rejilla y cifras destacadas |
| Nórdico | Mucho aire, líneas finas, versalitas |
| Barra lateral | Navegación a la izquierda; se pliega en móvil |
| Colorido | Degradado, esquinas muy redondeadas, botones en píldora |

Bajo el selector hay una miniatura de la elegida. **Vista previa** abre una galería con vista en vivo (móvil, tableta o completo) y el código. La elección se recuerda entre visitas.

**Plantillas propias con nombre.** Desde la galería puedes editar cualquier plantilla y guardarla con **Guardar como nueva** (hasta 40, en este navegador), cambiarla con **Guardar cambios**, borrarla con **Eliminar**, o traer otras con **Importar** (un `.json` exportado o un `.html` suelto). **Exportar** descarga todas tus plantillas en un `genapp_plantillas.json` para llevarlas a otro equipo. Si editas una plantilla y pulsas «Usar esta plantilla» sin guardarla, se conserva como «… (editada)».

## Revisión previa a la entrega
El botón **Revisar** de la vista previa (y su aviso numérico, que se calcula solo tras cada generación) comprueba la versión mostrada: campos y botones sin etiqueta, imágenes sin `alt`, título `h1`, contenido sobrante de la plantilla («Nombre de la app», ejemplos), pie de página (leyenda y fecha con formato), desbordamiento horizontal a 390 px, tamaño de los controles y contraste de texto (WCAG AA). **Pedir a la IA que lo corrija** rellena el chat con los avisos. La revisión es orientativa: no ejecuta el JavaScript de la app, y el contraste se mide en el tema del navegador actual (los fondos con imagen o degradado se omiten).

## Tope de gasto por sesión
En «Opciones avanzadas» puedes fijar un tope en USD (0 = sin tope). Antes de cada petición se suma lo gastado en la sesión y una estimación de la siguiente (entrada conocida y salida estimada según el tamaño del HTML); si pasa del tope se pide confirmación. El indicador de consumo de la cabecera se pone ámbar al 80 % y rojo al alcanzarlo. Requiere que el modelo tenga tarifa (Ajustes → Tarifas).

## Mejoras sobre el script
Gemini como tercer proveedor; respuesta en streaming con cancelación; vista previa (móvil/tableta/completa) con consola y «Corregir con IA»; edición manual del código; diff entre versiones y restauración; descarga de variantes en ZIP; sesiones guardadas en el navegador (IndexedDB); tema claro/oscuro; atajos Alt+1…6 y Ctrl+/.

## Probar tras cambiarla
Abre el fichero, genera una app con tu clave y comprueba que el pie muestra la fecha actual. Al modificar `GenApp.html`, actualiza la «Última modificación» de su pie.
