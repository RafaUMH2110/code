# asistente-mejoras

Programa de terminal, pensado para ejecutarse desde VS Code, que **lee el código de otro proyecto** (por defecto PDF2PPTXMulti, la segunda carpeta de su workspace), **analiza un documento de mejoras** y **propone y aplica modificaciones** con la API de Anthropic. Es el mismo en macOS, Windows y Linux.

- **Diálogo y salidas en la terminal:** respuesta del modelo en directo, diffs en color y preguntas de confirmación.
- **Modelo configurable:** nombre, `max_tokens` y esfuerzo, en `asistente.toml`, por argumentos o en caliente (`/modelo`, `/tokens`, `/esfuerzo`).
- **Coste de cada consulta:** tokens y dólares por llamada, por turno y por sesión, con caché de prompts para abaratar las sesiones largas y un tope de gasto configurable.
- **Capturas de pantalla:** `/imagen captura.png ¿qué ves?`; el modelo ve la imagen y busca la causa en el código.
- **API por lotes:** análisis de solo lectura al 50 % del precio (`--lote`, `/lote`); se envía, se espera y se recoge después.
- **Respuestas en Markdown:** cada turno se guarda en `~/tmp/asistente-mejoras/` (configurable).
- **Registro detallado:** cada sesión deja `eventos.jsonl`, `estado.json` (para reanudarla), `traspaso.md` (para retomar el trabajo en otra conversación) y `cambios.patch`.
- **Seguro por diseño:** solo escribe dentro del código objetivo, enseña cada diff antes de aplicarlo, ejecuta únicamente las órdenes que permita la configuración y mantiene idénticos los ficheros gemelos del repo.

## Puesta en marcha

1. Abre `asistente-mejoras.code-workspace` en VS Code (*Archivo → Abrir workspace desde archivo*).
2. Ejecuta la tarea **Crear entorno e instalar dependencias** (o `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`).
3. Copia `.env.example` como `.env` y escribe tu `ANTHROPIC_API_KEY`.
4. Pulsa **F5** con la configuración *Asistente (interactivo)*, o desde la terminal: `python -m asistente`.

**Sin VS Code:** desde cualquier terminal, `./asistente-mejoras` (macOS y Linux) o `asistente-mejoras.bat` (Windows). Crean el entorno la primera vez y funcionan desde cualquier carpeta; ver el [manual](MANUAL.md).

Primer uso recomendado: `/analizar`. Lee el documento de `documentos/`, lo contrasta con el código y te propone las tareas pendientes y su orden.

Guía paso a paso: [manual de uso](MANUAL_DE_USO.md). Todo el detalle (configuración, órdenes, flujo de trabajo, traspaso, seguridad y cómo ampliarlo) está en el [manual](MANUAL.md).

## Estructura

```
asistente-mejoras/
├── asistente-mejoras.code-workspace   ← workspace propio: el asistente + el código objetivo
├── asistente-mejoras / .bat           ← lanzadores para usarlo desde cualquier terminal
├── asistente.toml                     ← configuración (modelo, tokens, seguridad, costes…)
├── .env.example                       ← plantilla de la clave de API
├── instrucciones/sistema.md           ← instrucciones que recibe el modelo (editables)
├── documentos/                        ← aquí van los documentos de mejoras (solo lectura para el modelo)
├── asistente/                         ← el programa (un módulo por responsabilidad)
├── pruebas/probar.py                  ← pruebas con la API simulada
├── sesiones/                          ← registro de cada sesión (no se versiona)
└── .vscode/                           ← ejecución, depuración y tareas
```

## Pruebas

`python pruebas/probar.py` (tarea **Pruebas**): recorre configuración, rutas seguras, herramientas, cliente, bucle del agente, coste, registro, reanudación y una sesión interactiva guionizada, sin red y sin gastar nada.
