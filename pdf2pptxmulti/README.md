# PDF2PPTXMulti

Conversor de PDF a PowerPoint con las API de **Anthropic (Claude), OpenAI (GPT) y Google
(Gemini)**. Nace como copia de [`pdf2pptxgraph/`](../pdf2pptxgraph/) (diciembre de 2026), que
se queda como está y sigue siendo solo de Anthropic.

**[Cómo se consulta cada proveedor y qué parámetros admite](PROVEEDORES.md).**

> Las peticiones a OpenAI y Google están probadas contra un servidor que imita sus API, **no
> contra los servicios reales**. Conviene empezar con un PDF corto y un modelo económico.

| Carpeta | Contenido |
|---|---|
| [`app-macos/`](app-macos/) | App de escritorio (PySide6). Ábrela como carpeta raíz en VS Code. [Manual](app-macos/MANUAL_VSCODE.md) |
| [`app-linux/`](app-linux/) | Scripts para construir la misma app en Linux (Debian 13): instalación y paquete `.deb`. El código es el de `app-macos/`. [Manual](app-linux/MANUAL_LINUX.md) |
| [`cli/`](cli/) | Script de línea de órdenes. [Manual](cli/MANUAL.md) |
| [`pruebas/`](pruebas/) | Pruebas del motor, de la app y de los proveedores, con las API simuladas, y `banco.py`, que mide la calidad de las figuras |

El motor es **un paquete con una sola copia**, `app-macos/motor/` (medio centenar de módulos pequeños: `configuracion`, `datos`, `figuras_*`, `redaccion`, `lotes`, `cache`, `constructor`…). `motor/pdf_a_pptx.py` es su fachada: reúne todos los nombres. `cli/pdf_a_pptx.py` es solo el lanzador de la línea de órdenes, así que la CLI necesita tener `app-macos/` al lado.

**Requisitos:** Mac con Apple Silicon y macOS 14 o posterior, o Debian 13 (amd64). Detalle en
el apartado 1 del [manual](app-macos/MANUAL.md).

## PDF que viene de un PowerPoint

La casilla **El PDF viene de un PowerPoint** (o `--desde-pptx`) copia cada página como una
diapositiva, sin usar la API. Ver el apartado 10 del [manual](app-macos/MANUAL.md).

## Medir las figuras

```bash
cd pruebas
python3 banco.py                      # corpus sintético
python3 banco.py ~/Documentos/*.pdf   # además, tus PDF (no llama a la API)
```

## Documentos de referencia

```bash
cd pruebas
python3 referencia.py --anotar mi.pdf   # guarda lo que se saca hoy de él (revísalo)
python3 referencia.py                   # comprueba que sigue saliendo igual
```

Tus PDF quedan en `pruebas/referencia_local/`, que no se versiona. No llama a la API.

## Primera vez

```bash
cd app-macos
python3 -m venv .venv && .venv/bin/python3 -m pip install -r requirements.txt
./ejecutar.sh
```

La app tiene identidad propia (`es.umh.isa.pdf2pptxmulti`), así que convive con PDF2PPTXGraph:
preferencias, claves del Llavero, historial y caché son independientes. La primera vez hay que
introducir las claves de API y elegir las carpetas de plantillas y salidas.

## Pruebas

```bash
cd pruebas
python3 probar.py                # motor
python3 probar_app.py            # ventana (sin pantalla)
python3 probar_proveedores.py    # OpenAI y Google contra un servidor local
```
