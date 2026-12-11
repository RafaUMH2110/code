# PDF2PPTXMulti en Linux (Debian 13)

La app es la misma que la de macOS: el uso se explica en [MANUAL.md](../app-macos/MANUAL.md)
(dentro de la app, *Ayuda → Manual de la app*). Aquí va solo lo que cambia en Linux. Los
requisitos están en su apartado 1, y *Ayuda → Comprobar requisitos…* dice si se cumplen.

## 1. Construir e instalar

```bash
sudo apt install python3-venv binutils libxcb-cursor0 libsecret-tools
cd PDF2PPTXMulti/app-linux
./construir_app.sh
```

La primera vez descarga las bibliotecas (hace falta internet). Al terminar:

- La app queda instalada para tu usuario en `~/.local/opt/PDF2PPTXMulti`, **sobrescribiendo
  sin preguntar** la que hubiera, y aparece en el menú de aplicaciones.
- En `dist/` queda un paquete `pdf2pptxmulti_…_amd64.deb` para repartirla.

Si estaba abierta, ciérrala y vuelve a abrirla. Para quitarla: `./instalar.sh --desinstalar`.

El icono está en `iconos/` (SVG y PNG de 16 a 512 px) y se instala solo, tanto con
`construir_app.sh` como con el `.deb`. Si el menú sigue enseñando el anterior, cierra la
sesión y vuelve a entrar.

## 2. Instalar el paquete .deb en otro equipo

```bash
sudo apt install ./pdf2pptxmulti_*.deb      # quitar: sudo apt remove pdf2pptxmulti
```

El `./` es obligatorio. Vale para Debian 13 y la misma arquitectura (amd64). No instales a
la vez el paquete y la copia de tu usuario: tendrías dos y podrías abrir la antigua.

## 3. Diapositivas reales con LibreOffice (opcional)

```bash
sudo apt install libreoffice-impress fonts-crosextra-carlito fonts-crosextra-caladea
```

Con LibreOffice instalado, *Ver diapositivas…* enseña primero la vista aproximada y, a los
pocos segundos, la sustituye por las diapositivas del `.pptx`: portada, figuras y tablas
incluidas. En PowerPoint pueden variar algo las fuentes y los saltos de línea (los dos
paquetes `fonts-…` equivalen a Calibri y Cambria en medidas). Sin LibreOffice, la app
funciona como en macOS. No hace falta reconstruirla al instalarlo.

## 4. Las claves de API

Por orden de preferencia:

1. **Llavero del sistema** (GNOME Keyring o KWallet): *Preferencias → Claves*. Necesita el
   paquete `libsecret-tools`; el escritorio puede pedir tu contraseña para desbloquearlo.
2. **Fichero `.env`** en `~/.config/pdf2pptxmulti/.env`, con la línea
   `ANTHROPIC_API_KEY=…`, `OPENAI_API_KEY=…` o `GEMINI_API_KEY=…` (las que uses).
   Protégelo con `chmod 600`.
3. **Variable de entorno** con esos mismos nombres. Si abres la app desde el menú, las que
   definas en `~/.bashrc` **no le llegan**.

## 5. Diferencias con macOS

| En macOS | En Linux |
|---|---|
| *Ver diapositivas…* aproximada | Con LibreOffice, las diapositivas reales |
| Teclas con `Cmd` | Las mismas con `Ctrl` |
| *Mostrar en el Finder* | *Abrir su carpeta* (abre la carpeta; no deja el fichero seleccionado) |
| `.app` y `.dmg` | Carpeta de programa y `.deb` |
| Historial y caché sin carpeta de plantillas, en `~/Library/Application Support/` | En `~/.pdf2pptxmulti/` |

## 6. Ejecutar desde el código, sin construir

```bash
cd PDF2PPTXMulti/app-linux
python3 -m venv .venv
.venv/bin/pip install -r ../app-macos/requirements.txt
.venv/bin/python3 ../app-macos/main.py
```

Para tenerla en el menú de aplicaciones **con su icono** sin construirla:

```bash
./instalar.sh --lanzador        # quitar: ./instalar.sh --desinstalar
```

Ábrela desde el menú. Esa entrada ejecuta el código de esa carpeta: si la mueves, repite la
orden. Una construcción posterior la sustituye por la app instalada.

## 7. Si la app no abre

Ejecuta `pdf2pptxmulti-app` en un terminal y mira el error. Si menciona el *plugin* `xcb`:
`sudo apt install libxcb-cursor0`. Si falla al construir, copia la salida completa.
