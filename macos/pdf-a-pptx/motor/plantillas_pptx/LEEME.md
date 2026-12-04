# Plantillas XML de python-pptx (copia de respaldo)

Estos tres ficheros son **de python-pptx**, no nuestros. Son los que esa
biblioteca usa para crear la vista de notas del ponente y el tema de una
presentación nueva, y los abre en tiempo de ejecución a partir de la ruta de su
propio código.

## Por qué hay una copia aquí

Al empaquetar la app con PyInstaller, los datos de un paquete y su código no
acaban necesariamente en la misma carpeta dentro del `.app`: el código va a
`Contents/Frameworks` y los datos pueden ir a `Contents/Resources`. python-pptx
mira donde está su código, no los encuentra, y la conversión fallaba justo al
escribir las notas del ponente.

Esta carpeta viaja por el mismo camino que `motor/plantillas/`, que lleva años
funcionando en la app empaquetada. Si las plantillas de python-pptx no están
donde él las busca, `instalar_respaldo_pptx()` (en el motor) las coge de aquí.

## Procedencia y licencia

- Copiados de **python-pptx 1.0.2**, carpeta `pptx/templates/`.
- Licencia MIT, en `LICENCIA-python-pptx.txt`.

Son ficheros estáticos que no han cambiado en años. Si algún día se actualiza
python-pptx y cambian, basta con volver a copiarlos:

```bash
python3 - <<'PY'
import pathlib, shutil, pptx
origen = pathlib.Path(pptx.__file__).parent / "templates"
destino = pathlib.Path("motor/plantillas_pptx")
for nombre in ("notesMaster.xml", "notes.xml", "theme.xml"):
    shutil.copy(origen / nombre, destino / nombre)
print("Copiados de python-pptx", pptx.__version__)
PY
```

La prueba «6 novodecies» comprueba que esta copia sirve: finge una app
empaquetada sin las plantillas de python-pptx y verifica que la presentación
sale **con** notas.
