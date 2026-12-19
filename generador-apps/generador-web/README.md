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

## Mejoras sobre el script
Gemini como tercer proveedor; respuesta en streaming con cancelación; vista previa (móvil/tableta/completa) con consola y «Corregir con IA»; edición manual del código; diff entre versiones y restauración; descarga de variantes en ZIP; sesiones guardadas en el navegador (IndexedDB); tema claro/oscuro; atajos Alt+1…6 y Ctrl+/.

## Probar tras cambiarla
Abre el fichero, genera una app con tu clave y comprueba que el pie muestra la fecha actual. Al modificar `GenApp.html`, actualiza la «Última modificación» de su pie.
