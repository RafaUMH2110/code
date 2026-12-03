# Guía técnica: arquitectura de la app «PDF a PPTX»

Documento para quien vaya a modificar la app, no para usarla (eso es [`MANUAL_VSCODE.md`](../MANUAL_VSCODE.md)).

## 1. Idea general

La app es una envoltura fina de Qt sobre el motor de línea de órdenes. La regla de oro: **la lógica de conversión vive en `motor/pdf_a_pptx.py`, nunca en la interfaz**. `ventana.py` solo recoge parámetros y pinta resultados; `trabajador.py` es el único puente entre los dos mundos.

```
ventana.py (Qt, hilo de interfaz)
    │  crea una Peticion y la pasa a…
    ▼
trabajador.py: Trabajador (QObject, se mueve a un QThread)
    │  traduce Peticion → motor.Config y llama a…
    ▼
motor/pdf_a_pptx.py (sin Qt, el mismo código que la CLI)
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

## 6. Plantillas: dos carpetas, no una

- `motor/plantillas/`: las plantillas **incorporadas** (`clasica.json`, `umh-azul.json`), junto a `motor/pdf_a_pptx.py`. Es la ruta que usa `DIR_PLANTILLAS_LOCAL` dentro del propio motor (`Path(__file__).resolve().parent / "plantillas"`) — por eso tienen que vivir ahí y no en la raíz de la app. Si las mueves, el motor deja de encontrarlas.
- La carpeta configurable en Preferencias (por defecto `/Users/rafa/Programas/tmp/plantillas_pptx`, la misma ruta que usa la versión de línea de órdenes): plantillas **del usuario**, añadidas o creadas con *Plantillas → Crear desde una presentación…*. Si no existe o no se puede crear, la app sigue funcionando solo con las incorporadas.

`Ventana.recargar_plantillas()` fija `nucleo.DIR_PLANTILLAS` a la carpeta de Preferencias y vuelve a listar (`motor.plantillas_disponibles()` ya mira las dos carpetas).

## 7. Convención: app autocontenida y copia del motor

Como el resto de apps del repositorio (ver el `CLAUDE.md` de la raíz), esta carpeta no comparte ficheros con otras. `motor/pdf_a_pptx.py` es una **copia exacta** de [`pdf-a-pptx/pdf_a_pptx.py`](../../../pdf-a-pptx/pdf_a_pptx.py) (la versión de línea de órdenes). Cuando cambies uno, replica el cambio en el otro — la tarea de VS Code *«Comprobar que el motor está al día»* hace un `diff` entre ambos y avisa si han divergido. Es una comprobación manual (no se ejecuta sola en cada guardado) porque dos ficheros idénticos byte a byte en dos apps distintas es justo lo que la convención del repositorio pide, y automatizar la sincronía (por ejemplo con un símbolo o un paquete compartido) rompería la autocontención.

## 8. Pruebas

No hay pruebas con `pytest` dentro de esta carpeta: se reutiliza el cliente de API simulado de `pruebas/probar.py` (en la raíz del repositorio de pruebas, fuera de este repositorio de código), que sustituye `anthropic.Anthropic` por una clase que responde con JSON conforme al esquema pedido — sin llamadas de red reales. La tarea **«Ejecutar las pruebas (motor + app)»** lo lanza.

Para probar la interfaz sin un Mac ni pantalla, usa `QT_QPA_PLATFORM=offscreen` (ya configurado en la tarea y en el `launch.json` correspondiente). Dos cosas no se pueden probar así:

- El Llavero de macOS (`security`): en Linux, `ajustes.hay_llavero()` devuelve `False` y la app cae a la variable de entorno o a un `.env`. Compórtate como si eso fuera correcto: no es un error, es el *fallback* previsto.
- `QMessageBox.about` y otros diálogos modales bloquean esperando interacción; en una prueba automática no los abras directamente (prueba la lógica que hay detrás, no el cuadro de diálogo en sí).

## 9. Empaquetado: PyInstaller, no py2app

Las demás apps PySide6 del repositorio (`macos/notas-rapidas/app_pyside6`) también usan **PyInstaller**, no `py2app`: con Qt, PyInstaller detecta mejor los *plugins* nativos (plataforma, estilos, códecs de imagen) sin configuración adicional. `construir_app.sh` sigue el mismo patrón que esa app: entorno virtual propio, conversión de icono con `sips`/`iconutil`, `pyinstaller --windowed`, firma *ad-hoc* con `codesign`. Para distribuir el `.app` a otros Macs (fuera del que lo construyó) hace falta una cuenta de desarrollador de Apple, firma con certificado real y notarización — fuera del alcance de este script.
