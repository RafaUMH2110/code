"""
Prueba de extremo a extremo de la app PySide6 (sin pantalla, cliente falso).

Reutiliza el cliente de API simulado de pruebas/probar.py, pero lo monta
contra el motor (el paquete app-macos/motor/, la única copia), y ejercita
Trabajador directamente (sin hilo de Qt: se llama a ejecutar() en el hilo
principal, que es más simple de comprobar) para cubrir: conversión completa,
cancelación a media conversión, "solo guion", construir desde un guion ya
guardado y creación de una plantilla.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

def _buscar_carpeta(candidatas: list[str]) -> Path:
    """
    Localiza una carpeta del proyecto sin depender de dónde esté todo.

    Vale igual para el repositorio y para una copia suelta (`pruebas/`, `cli/` y
    `app-macos/` hermanas), probando los nombres en orden desde esta carpeta hacia arriba.
    """
    aqui = Path(__file__).resolve().parent
    for carpeta_base in (aqui, *aqui.parents):
        for relativa in candidatas:
            candidata = carpeta_base / relativa
            if candidata.is_dir():
                return candidata
    raise SystemExit(f"No encuentro ninguna de estas carpetas: {', '.join(candidatas)}")


RAIZ_PRUEBAS = Path(__file__).resolve().parent
APP = RAIZ_PRUEBAS.parent / "app-macos"
sys.path.insert(0, str(RAIZ_PRUEBAS))
sys.path.insert(0, str(APP))
os.environ["ANTHROPIC_API_KEY"] = "sk-ant-falsa-para-pruebas"
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import anthropic  # noqa: E402

from motor import pdf_a_pptx as nucleo  # noqa: E402

# El motor es uno solo: `probar` (que también lo usa) sustituye `carpeta_cache` al
# importarse, así que la de verdad se guarda antes.
_CARPETA_CACHE_REAL = nucleo.carpeta_cache

import probar as base  # noqa: E402  (trae ClienteFalso, lote(), marco(), ENTRADAS)

anthropic.Anthropic = base.ClienteFalso  # type: ignore[assignment]

from trabajador import Peticion, Trabajador  # noqa: E402
import vocabulario as voc  # noqa: E402

SALIDAS = RAIZ_PRUEBAS / "salidas" / "app"
shutil.rmtree(SALIDAS, ignore_errors=True)
SALIDAS.mkdir(parents=True)

FALLOS: list[str] = []


def comprobar(condicion: bool, mensaje: str) -> None:
    print(("  ✓ " if condicion else "  ✖ ") + mensaje)
    if not condicion:
        FALLOS.append(mensaje)


# La caché del motor, a «salidas/» y apagada por defecto: las pruebas convierten
# el mismo PDF una y otra vez, y con ella puesta la segunda no llamaría a la API.
nucleo.carpeta_cache = lambda: SALIDAS / "cache"  # type: ignore[assignment]


def peticion_base(**extra) -> Peticion:
    base_kwargs = dict(
        cache=False,
        pdf=RAIZ_PRUEBAS / "entradas" / "apunte.pdf",
        salida=None,
        guardar_guion=False,
        modelo="claude-sonnet-5",
        effort="high",
        max_tokens=8000,
        modo="texto",
        paginas=None,
        paginas_por_lote=12,
        max_diapositivas=30,
        idioma="español",
        publico="alumnado universitario",
        tono="docente",
        notas=True,
        indice=True,
        cierre=True,
        figuras=False,
        plantilla="",
        color="",
        contrasena="",
        clave_api="sk-ant-falsa-para-pruebas",
        autoria={"nombre": "Rafael Puerto", "departamento": "ISA", "email": "r@umh.es", "leyenda": ""},
        carpeta_plantillas=APP / "motor" / "plantillas",
        carpeta_salidas=SALIDAS,
    )
    base_kwargs.update(extra)
    return Peticion(**base_kwargs)


def ejecutar_sincrono(trabajador: Trabajador) -> dict:
    """Llama a Trabajador.ejecutar() directamente y recoge el primer resultado."""
    resultado: dict = {}

    def capturar_ok(valor):
        resultado["ok"] = valor

    def capturar_fallo(mensaje):
        resultado["fallo"] = mensaje

    def capturar_detenido():
        resultado["detenido"] = True

    lineas: list[str] = []
    trabajador.registro.connect(lineas.append)
    trabajador.terminado.connect(capturar_ok)
    trabajador.fallo.connect(capturar_fallo)
    trabajador.detenido.connect(capturar_detenido)
    trabajador.ejecutar()
    resultado["registro"] = lineas
    return resultado


# ── 1. Conversión completa, plantilla incorporada ───────────────────────────
print("1) Conversión completa (plantilla incorporada)")
base.ClienteFalso.libreto_global = []
peticion = peticion_base(tarea="convertir", guardar_guion=True)
res = ejecutar_sincrono(Trabajador(peticion))
comprobar("ok" in res, f"termina sin fallo ({res.get('fallo')})")
if "ok" in res:
    salida = res["ok"]["salida"]
    comprobar(isinstance(salida, Path) and salida.is_file(), f"escribe el .pptx en {salida}")
    comprobar(res["ok"]["plantilla"] == "clasica", f"usa la plantilla incorporada por defecto ({res['ok']['plantilla']})")
    comprobar(res["ok"]["diapositivas"] > 0, "cuenta diapositivas > 0")
    comprobar(res["ok"]["guion"] is not None and Path(res["ok"]["guion"]).is_file(), "guarda también el guion en JSON")

base.ClienteFalso.libreto_global = []
res = ejecutar_sincrono(Trabajador(peticion_base(tarea="convertir", regenerar=True)))
comprobar("ok" in res, f"«Regenerar» también termina sin fallo ({res.get('fallo')})")

# ── 2. Con una plantilla concreta (umh-azul) y color de override ───────────
print("\n2) Conversión con --plantilla umh-azul y color de override")
peticion = peticion_base(tarea="convertir", plantilla="umh-azul", color="2E7D32")
res = ejecutar_sincrono(Trabajador(peticion))
comprobar("ok" in res, f"termina sin fallo ({res.get('fallo')})")
if "ok" in res:
    comprobar(res["ok"]["plantilla"] == "umh-azul", f"respeta la plantilla elegida ({res['ok']['plantilla']})")

# ── 3. Solo guion (sin montar el .pptx) ─────────────────────────────────────
print("\n3) Solo guion")
peticion = peticion_base(tarea="guion")
res = ejecutar_sincrono(Trabajador(peticion))
comprobar("ok" in res, f"termina sin fallo ({res.get('fallo')})")
guion_json = None
if "ok" in res:
    guion_json = res["ok"]["guion"]
    comprobar(guion_json is not None and Path(guion_json).is_file(), "escribe el guion en JSON")
    comprobar("salida" not in res["ok"], "no monta ningún .pptx")

# ── 4. Construir desde ese guion (sin llamar a la API) ──────────────────────
print("\n4) Construir desde un guion ya guardado")
if guion_json is not None:
    llamadas_antes = sum(len(c.llamadas) for c in [base.ClienteFalso.ultimo])
    peticion = peticion_base(tarea="desde_guion", guion=Path(guion_json))
    res = ejecutar_sincrono(Trabajador(peticion))
    comprobar("ok" in res, f"termina sin fallo ({res.get('fallo')})")
    if "ok" in res:
        comprobar(res["ok"]["uso"] == "sin llamadas a la API", "no llama a la API")
        comprobar(Path(res["ok"]["salida"]).is_file(), "escribe el .pptx del guion")
else:
    comprobar(False, "(saltada: no hubo guion del paso 3)")

# ── 5. Cancelación a media conversión ───────────────────────────────────────
print("\n5) Cancelación a media conversión")
trabajador = Trabajador(peticion_base(tarea="convertir"))
original_llamar = nucleo.llamar_modelo
contador_llamadas = {"n": 0}


def llamar_y_cancelar(*args, **kwargs):
    # Cancelamos en la primera llamada real al modelo (no basta con mirar
    # `trabajador.hechos`: ese contador ya sube con el aviso de «→ lote…»
    # que se registra ANTES de llamar, así que en la primera llamada real
    # ya valdría 1).
    contador_llamadas["n"] += 1
    if contador_llamadas["n"] == 1:
        trabajador.cancelar()
    return original_llamar(*args, **kwargs)


nucleo.llamar_modelo = llamar_y_cancelar
try:
    res = ejecutar_sincrono(trabajador)
finally:
    nucleo.llamar_modelo = original_llamar
comprobar(res.get("detenido") is True, "emite «detenido» en vez de «terminado» o «fallo»")
comprobar("ok" not in res and "fallo" not in res, "no deja un resultado a medias")

# ── 6. Sin clave de API: el motor debe quejarse con claridad ───────────────
print("\n6) Falta la clave de API")
peticion = peticion_base(tarea="convertir", clave_api="")
if "ANTHROPIC_API_KEY" in os.environ:
    del os.environ["ANTHROPIC_API_KEY"]
res = ejecutar_sincrono(Trabajador(peticion))
comprobar("fallo" in res, "termina con «fallo», no con una excepción sin controlar")
comprobar("API_KEY" in res.get("fallo", "") or "clave" in res.get("fallo", "").lower(), f"el mensaje menciona la clave: {res.get('fallo')!r}")
os.environ["ANTHROPIC_API_KEY"] = "sk-ant-falsa-para-pruebas"

# ── 7. PDF que no existe: error claro, no traza ────────────────────────────
print("\n7) PDF inexistente")
peticion = peticion_base(tarea="convertir", pdf=Path("/no/existe.pdf"))
res = ejecutar_sincrono(Trabajador(peticion))
comprobar("fallo" in res, "termina con «fallo» controlado")

# ── 8. Crear una plantilla desde una presentación ──────────────────────────
print("\n8) Crear plantilla desde una presentación de ejemplo")
# Construimos primero una presentación de la que partir (la del paso 1/2).
pptx_existente = next(SALIDAS.glob("*.pptx"), None)
comprobar(pptx_existente is not None, "hay una presentación de la que partir")
if pptx_existente is not None:
    peticion = peticion_base(
        tarea="crear_plantilla",
        origen_plantilla=pptx_existente,
        nombre_plantilla="prueba-app",
        carpeta_plantillas=SALIDAS / "plantillas_creadas",
    )
    res = ejecutar_sincrono(Trabajador(peticion))
    comprobar("ok" in res, f"termina sin fallo ({res.get('fallo')})")
    if "ok" in res:
        destino = (SALIDAS / "plantillas_creadas" / "prueba-app.json")
        comprobar(destino.is_file(), f"escribe el JSON de la plantilla en {destino}")
        if destino.is_file():
            datos = json.loads(destino.read_text(encoding="utf-8"))
            comprobar("colores" in datos, "el JSON tiene una sección de colores")


# ── 9. La ventana: que todo quepa y nada quede ilegible ─────────────────────
#
# Esta comprobación nace de dos fallos reales: campos y etiquetas recortados, y
# textos de ayuda invisibles en modo oscuro por usar `palette(mid)`.
print("\n9) Ventana: tamaño, recortes y contraste")

from PySide6.QtGui import QColor, QPalette  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QScrollArea  # noqa: E402


def _paleta_oscura() -> QPalette:
    paleta = QPalette()
    for rol, tono in (
        (QPalette.ColorRole.Window, "#1E1E1E"),
        (QPalette.ColorRole.WindowText, "#E8E8E8"),
        (QPalette.ColorRole.Base, "#2A2A2A"),
        (QPalette.ColorRole.Text, "#E8E8E8"),
        (QPalette.ColorRole.Button, "#333333"),
        (QPalette.ColorRole.ButtonText, "#E8E8E8"),
        (QPalette.ColorRole.PlaceholderText, "#8A8A8A"),
        (QPalette.ColorRole.Mid, "#3A3A3A"),
    ):
        paleta.setColor(rol, QColor(tono))
    return paleta


def _luminancia(color: QColor) -> float:
    """Luminancia relativa de la WCAG, para medir el contraste de verdad."""
    canales = []
    for valor in (color.redF(), color.greenF(), color.blueF()):
        canales.append(valor / 12.92 if valor <= 0.03928 else ((valor + 0.055) / 1.055) ** 2.4)
    return 0.2126 * canales[0] + 0.7152 * canales[1] + 0.0722 * canales[2]


def _contraste(frente: QColor, fondo: QColor) -> float:
    uno, otro = _luminancia(frente), _luminancia(fondo)
    claro, oscuro = max(uno, otro), min(uno, otro)
    return (claro + 0.05) / (oscuro + 0.05)


def _revisar_ventana(modo: str) -> None:
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    app.setPalette(_paleta_oscura() if modo == "oscuro" else QApplication.style().standardPalette())

    import ajustes as aj_
    from ventana import Ventana

    ajustes = aj_.Ajustes()
    ajustes.restablecer()
    ventana = Ventana(ajustes, APP)
    # El tamaño de apertura lo calcula la propia ventana a partir de lo que
    # pide el formulario; se le pregunta a ella en vez de fijar un número, pero
    # sin el recorte a la pantalla (aquí no hay monitor de verdad).
    ventana.resize(*ventana._tamano_preferido())
    ventana.show()
    app.processEvents()

    # a) Todo el formulario cabe sin barras de desplazamiento.
    area = ventana.findChild(QScrollArea)
    comprobar(
        area.horizontalScrollBar().maximum() == 0 and area.verticalScrollBar().maximum() == 0,
        f"[{modo}] el formulario entero cabe en la ventana inicial "
        f"(ventana {ventana.width()}×{ventana.height()}, sobra {area.horizontalScrollBar().maximum()} "
        f"en horizontal y {area.verticalScrollBar().maximum()} en vertical)",
    )

    # b) Ninguna etiqueta visible se queda sin sitio para su texto.
    recortadas = [
        etiqueta.text()[:40]
        for etiqueta in ventana.findChildren(QLabel)
        if etiqueta.isVisible()
        and etiqueta.text()
        and etiqueta.wordWrap()
        and etiqueta.heightForWidth(etiqueta.width()) > etiqueta.height() + 1
    ]
    comprobar(not recortadas, f"[{modo}] ninguna etiqueta recortada ({recortadas})")

    # c) Los textos atenuados siguen teniendo contraste suficiente con el fondo.
    fondo = ventana.palette().color(QPalette.ColorRole.Window)
    peor = min(
        (
            _contraste(etiqueta.palette().color(QPalette.ColorRole.WindowText), fondo)
            for etiqueta in ventana.findChildren(QLabel)
            if etiqueta.isVisible() and etiqueta.text()
        ),
        default=99.0,
    )
    comprobar(peor >= 4.5, f"[{modo}] el texto más tenue contrasta {peor:.1f}:1 (mínimo 4,5:1)")

    # d) Los colores con significado también tienen que leerse sobre el fondo.
    import estilo

    flojos = {
        nombre: round(_contraste(estilo.color(nombre, ventana), fondo), 1)
        for nombre in ("acento", "exito", "aviso", "error")
        if _contraste(estilo.color(nombre, ventana), fondo) < 4.5
    }
    comprobar(not flojos, f"[{modo}] los colores con significado contrastan bien ({flojos or 'todos'})")
    ventana.close()


for _modo in ("claro", "oscuro"):
    _revisar_ventana(_modo)


def _revisar_pantallas_pequenas() -> None:
    """A pantalla completa en un portátil, el formulario se compacta para caber sin desplazarse."""
    from PySide6.QtTest import QTest

    print("\n9 bis) Ajuste a pantallas pequeñas")
    app = QApplication.instance() or QApplication([])
    import ajustes as aj_
    from ventana import Ventana

    ajustes = aj_.Ajustes()
    ajustes.restablecer()
    ventana = Ventana(ajustes, APP)
    area = ventana.findChild(QScrollArea)

    def poner(ancho: int, alto: int) -> None:
        ventana.resize(ancho, alto)
        ventana.show()
        QTest.qWait(450)
        app.processEvents()

    def sobra() -> int:
        return area.verticalScrollBar().maximum()

    # Lo que se toca poco arranca plegado: la ventana no necesita todo el alto de la pantalla.
    ocultos = (ventana.campo_paginas, ventana.campo_contrasena, ventana.casilla_color, ventana.vista_plantilla,
               ventana.spin_preguntas, ventana.casilla_svg, ventana.campo_publico, ventana.campo_nombre)
    poner(1512, 830)
    comprobar(not any(w.isVisible() for w in ocultos), "las opciones secundarias arrancan plegadas")
    comprobar(ventana._nivel_compacto == 0 and sobra() == 0, "plegado cabe en 14″ sin reducir la letra")
    comprobar(ventana._tamano_preferido()[1] <= 900, f"y se abre baja ({ventana._tamano_preferido()[1]} px)")
    ventana.casilla_desde_pptx.setChecked(True)
    comprobar(ventana.casilla_ecuaciones.isVisible(), "las ecuaciones siguen a la vista copiando un PowerPoint")
    ventana.casilla_desde_pptx.setChecked(False)
    comprobar(ventana.casilla_ecuaciones.isVisible(), "y también en la conversión normal")
    ventana.campo_paginas.setText("8-30")
    ventana.campo_instrucciones.setPlainText("Define cada término.")
    resumenes = [ventana._secciones[c].resumen.text() for c in ("entrada", "contenido")]
    comprobar(resumenes == ["páginas 8-30", "con instrucciones"], f"plegadas, dicen lo que llevan ({resumenes})")
    ventana.campo_paginas.clear()
    ventana.campo_instrucciones.setPlainText("")
    for clave in ventana._secciones:
        ventana.abrir_seccion(clave)
    QTest.qWait(450)
    comprobar(all(w.isVisible() for w in ocultos if w is not ventana.vista_plantilla),
              "al desplegar se ven sus campos")
    comprobar(ventana._nivel_compacto <= ventana.NIVEL_MAXIMO_DESPLEGADO,
              f"desplegado no encoge la letra al máximo (nivel {ventana._nivel_compacto})")
    ventana._guardar_valores()
    otra = Ventana(ajustes, APP)
    comprobar(sorted(otra._secciones_abiertas()) == sorted(ventana._secciones), "y se recuerda al reabrir")
    otra.close()
    for clave in ventana._secciones:
        ventana.abrir_seccion(clave, False)

    poner(2560, 1400)
    comprobar(ventana._nivel_compacto == 0 and sobra() == 0, "monitor grande: tamaño holgado y sin barra")
    letra_grande = ventana.area_parametros.widget().font().pointSizeF()
    poner(1920, 960)  # 1920×1080 con barras del sistema
    comprobar(sobra() == 0, f"1920×1080: cabe sin barra (nivel {ventana._nivel_compacto}, sobra {sobra()})")
    poner(1512, 830)  # MacBook Pro de 14″ a su resolución por defecto
    comprobar(sobra() == 0, f"portátil de 14″: cabe sin barra (nivel {ventana._nivel_compacto}, sobra {sobra()})")
    comprobar(ventana.area_parametros.widget().font().pointSizeF() >= ventana.LETRA_MINIMA_PT - 0.01,
              "y la letra no baja del mínimo legible")
    poner(2560, 1400)
    ventana.abrir_seccion("diseno")
    QTest.qWait(450)
    comprobar(ventana._nivel_compacto == 0 and abs(ventana.area_parametros.widget().font().pointSizeF() - letra_grande) < 0.01
              and ventana.vista_plantilla.isVisible(), "al agrandar la ventana, todo vuelve a su tamaño")

    # Sin cambios no se vuelven a probar niveles: probarlos mueve la barra de desplazamiento,
    # eso pide otro ajuste y el formulario no paraba de moverse (visto en Linux).
    poner(1512, 830)
    pruebas_de_nivel: list[int] = []
    aplicar = ventana._aplicar_nivel_compacto

    def contar(nivel: int, partida: float) -> None:
        pruebas_de_nivel.append(nivel)
        aplicar(nivel, partida)

    ventana._aplicar_nivel_compacto = contar
    for _ in range(3):
        ventana._ajustar_a_pantalla()
        QTest.qWait(200)
    comprobar(not pruebas_de_nivel, f"sin cambios, el ajuste no mueve nada ({pruebas_de_nivel})")
    ventana.boton_avanzado.setChecked(True)
    QTest.qWait(200)
    ventana._ajustar_a_pantalla()
    comprobar(bool(pruebas_de_nivel), "si el formulario crece (Avanzado), sí se reajusta")
    ventana.boton_avanzado.setChecked(False)
    ventana._aplicar_nivel_compacto = aplicar

    ajustes.fijar("ajustar_letra", False)
    for clave in ventana._secciones:
        ventana.abrir_seccion(clave)
    ventana._nivel_compacto = None
    poner(1512, 830)
    comprobar(ventana._nivel_compacto == 0 and sobra() > 0, "con el ajuste desactivado se deja como estaba y se desplaza")
    ajustes.fijar("ajustar_letra", True)
    ventana.close()
    ajustes.restablecer()


_revisar_pantallas_pequenas()


def _revisar_apertura() -> None:
    """La primera vez: centrada, dentro de la pantalla y con las dos columnas."""
    from PySide6.QtCore import QRect
    from PySide6.QtTest import QTest

    import ajustes as aj_
    import ventana as modulo
    from ventana_ajuste import ALTO_TITULO, geometria_inicial

    print("\n9 ter) Tamaño y posición al abrir por primera vez")
    zona = geometria_inicial(QRect(0, 25, 2560, 1415), 1500, 1000)
    comprobar((zona.x(), zona.width(), zona.height()) == (530, 1500, 1000), f"centrada ({zona})")
    comprobar(zona.y() - 25 == (1415 - 1000 - ALTO_TITULO) // 2, "también en vertical, bajo la barra de menús")
    zona = geometria_inicial(QRect(0, 25, 1440, 875), 1500, 1100)
    comprobar((zona.x(), zona.y(), zona.width(), zona.height()) == (0, 25, 1440, 875 - ALTO_TITULO),
              f"en una pantalla pequeña ocupa lo que hay, sin salirse ({zona})")

    # En macOS el panel derecho pide mucho más que aquí: se simula para que no se cuele.
    app = QApplication.instance() or QApplication([])
    clase = next(c for c in modulo.Ventana.__mro__ if "_panel_trabajo" in c.__dict__)
    original = clase.__dict__["_panel_trabajo"]
    pantalla_real = modulo.QApplication.primaryScreen

    def panel_ancho(self):
        panel = original(self)
        panel.setMinimumWidth(490)
        return panel

    class Pantalla:
        def availableGeometry(self):  # noqa: N802 (nombre de Qt)
            return QRect(0, 25, 2560, 1415)

    try:
        clase._panel_trabajo = panel_ancho
        modulo.QApplication.primaryScreen = staticmethod(lambda: Pantalla())
        ajustes = aj_.Ajustes()
        ajustes.restablecer()
        ventana = modulo.Ventana(ajustes, APP)
        ventana.show()
        QTest.qWait(450)
        app.processEvents()
        comprobar(not ventana._una_columna,
                  f"con el panel ancho se abre en dos columnas ({ventana.width()} px, {ventana.division.sizes()})")
        centro = ventana.x() + ventana.width() // 2
        comprobar(abs(centro - 1280) <= 2, f"y centrada ({ventana.x()}, {ventana.y()})")
        ventana.close()
    finally:
        clase._panel_trabajo = original
        modulo.QApplication.primaryScreen = pantalla_real
        aj_.Ajustes().restablecer()


_revisar_apertura()


# ── 10. Los parámetros se quedan guardados entre sesiones ──────────────────
print("\n10) Persistencia de los parámetros")


def _revisar_persistencia() -> None:
    app = QApplication.instance() or QApplication([])
    import ajustes as aj_
    from ventana import Ventana

    ajustes = aj_.Ajustes()
    ajustes.restablecer()

    # Sesión 1: se cambian cosas y se cierra.
    una = Ventana(ajustes, APP)
    una.campo_carpeta.setText("/tmp/otra-carpeta")
    una.combo_modelo.setCurrentText("claude-opus-5-5")
    voc.elegir(una.combo_effort, "medium")
    una.combo_plantilla.setCurrentText("umh-azul")
    una.campo_paginas.setText("8-30")
    una.spin_diapositivas.setValue(45)
    una.casilla_notas.setChecked(False)
    una._cargar_color("#2E7D32", True)
    comprobar(una._guardado.isActive(), "cambiar un parámetro programa el guardado solo")
    una._guardado.stop()
    una._guardar_valores()
    una.close()
    app.processEvents()

    # Sesión 2: se abre de nuevo y todo tiene que seguir ahí.
    otra = Ventana(aj_.Ajustes(), APP)
    for nombre, esperado, obtenido in (
        ("carpeta", "/tmp/otra-carpeta", otra.campo_carpeta.text()),
        ("modelo", "claude-opus-5-5", otra.combo_modelo.currentText()),
        ("esfuerzo", "medium", voc.valor(otra.combo_effort)),
        ("plantilla", "umh-azul", otra.combo_plantilla.currentText()),
        ("páginas", "8-30", otra.campo_paginas.text()),
        ("máx. diapositivas", 45, otra.spin_diapositivas.value()),
        ("notas", False, otra.casilla_notas.isChecked()),
        ("color", "2E7D32", otra.color_elegido),
    ):
        comprobar(esperado == obtenido, f"vuelve {nombre}: {obtenido!r}")
    otra.close()


_revisar_persistencia()


def _revisar_migracion_del_maximo() -> None:
    """El 30 que quedó guardado por defecto pasa a «Automático» una sola vez."""
    import ajustes as aj_

    a = aj_.Ajustes()
    a.restablecer()
    q = a._q
    q.setValue("max_diapositivas", "30")
    q.remove("migracion_max_auto")
    q.sync()
    comprobar(aj_.Ajustes().obtener("max_diapositivas") == 0, "el 30 de versiones anteriores pasa a Automático")
    aj_.Ajustes().fijar("max_diapositivas", 30)
    comprobar(aj_.Ajustes().obtener("max_diapositivas") == 30, "y un 30 elegido después se respeta")
    q.setValue("max_diapositivas", "25")
    q.remove("migracion_max_auto")
    q.sync()
    comprobar(aj_.Ajustes().obtener("max_diapositivas") == 25, "otro valor nunca se toca")
    a.restablecer()
    comprobar(aj_.Ajustes().obtener("max_diapositivas") == 0, "sin nada guardado, el valor por defecto es Automático")


_revisar_migracion_del_maximo()


def _revisar_motor_en_paquete() -> None:
    """El motor es un paquete con una sola copia: la fachada, `-m motor` y el lanzador de cli/."""
    import subprocess

    from motor import configuracion as configuracion_

    print("\n10 bis) El motor, un paquete con una sola copia")
    previa = nucleo.DIR_PLANTILLAS
    nucleo.DIR_PLANTILLAS = Path("/tmp/carpeta-de-prueba")
    try:
        comprobar(configuracion_.DIR_PLANTILLAS == Path("/tmp/carpeta-de-prueba"),
                  "escribir en la fachada llega al módulo donde se usa")
        comprobar(nucleo.carpeta_de_plantillas() == Path("/tmp/carpeta-de-prueba"),
                  "y las funciones del motor ven el valor nuevo")
    finally:
        nucleo.DIR_PLANTILLAS = previa
    comprobar(nucleo.DIR_PLANTILLAS == previa, "y se puede restaurar")
    entorno = {**os.environ, "ANTHROPIC_API_KEY": "sk-ant-falsa-para-pruebas"}
    for orden, donde in (
        ([sys.executable, "-m", "motor", "--listar-modelos"], APP),
        ([sys.executable, str(APP.parent / "cli" / "pdf_a_pptx.py"), "--listar-modelos"], APP.parent / "cli"),
    ):
        resultado = subprocess.run(orden, cwd=donde, capture_output=True, text=True, env=entorno, timeout=120)
        comprobar(resultado.returncode == 0 and "claude-" in resultado.stdout,
                  f"{' '.join(orden[1:3])} lista los modelos (código {resultado.returncode})")
    modulos = sorted(p.stem for p in (APP / "motor").glob("*.py") if p.stem not in {"__init__", "__main__", "pdf_a_pptx"})
    comprobar(len(modulos) >= 30, f"el motor está repartido en módulos ({len(modulos)})")


_revisar_motor_en_paquete()


def _revisar_claves() -> None:
    """
    El desplegable de claves: aparece solo si hay entre qué elegir, recuerda
    la elección y es la clave elegida la que acaba en la petición.
    """
    print("\n11) Elegir entre varias claves de API")
    import ajustes as aj
    from ventana import Ventana

    previas = {k: v for k, v in os.environ.items() if "ANTHROPIC" in k}
    for nombre in previas:
        del os.environ[nombre]
    try:
        # Con una sola clave la fila sobra y se esconde.
        os.environ["ANTHROPIC_API_KEY"] = "sk-ant-una-0001"
        ajustes = aj.Ajustes()
        ajustes.restablecer()
        sola = Ventana(ajustes, APP)
        comprobar(not sola.fila_clave.isVisibleTo(sola), "con una sola clave, la fila no se enseña")
        # En la barra, solo el nombre: los cuatro últimos caracteres y de dónde
        # sale la clave se miran en el tooltip, cuando algo no cuadra.
        comprobar(sola.etiqueta_clave.text() == "Clave API: ANTHROPIC_API_KEY",
                  f"la barra dice el nombre de la clave ({sola.etiqueta_clave.text()})")
        comprobar("sk-ant" not in sola.etiqueta_clave.text(), "y nunca la clave")
        comprobar("0001" not in sola.etiqueta_clave.toolTip(), "ni el tooltip enseña el final de la clave")
        comprobar("el entorno" in sola.etiqueta_clave.toolTip(), "y de dónde sale")
        sola.close()

        # Con dos, se puede elegir, se guarda y se usa.
        os.environ["ANTHROPIC_API_KEY_UMH"] = "sk-ant-dos-0002"
        ajustes = aj.Ajustes()
        ajustes.restablecer()
        una = Ventana(ajustes, APP)
        comprobar(una.fila_clave.isVisibleTo(una), "con dos claves, la fila aparece")
        comprobar(una.combo_clave.count() == 2, f"las dos están en el desplegable ({una.combo_clave.count()})")
        comprobar(
            "sk-ant" not in una.combo_clave.itemText(0),
            f"el desplegable no enseña la clave entera ({una.combo_clave.itemText(0)})",
        )
        una.combo_clave.setCurrentIndex(1)
        comprobar(una.etiqueta_clave.text() == "Clave API: ANTHROPIC_API_KEY_UMH",
                  f"al cambiarla, la barra se entera ({una.etiqueta_clave.text()})")
        comprobar("ANTHROPIC_API_KEY_UMH" in una.etiqueta_clave.toolTip() and "0002" not in una.etiqueta_clave.toolTip(),
                  "y el tooltip dice el nombre, sin el final")
        comprobar(una._peticion_base().clave_api.endswith("0002"), "la petición lleva la clave elegida")
        una._guardar_valores()
        una.close()

        otra = Ventana(aj.Ajustes(), APP)
        comprobar(
            otra._clave_elegida() == "ANTHROPIC_API_KEY_UMH",
            f"la elección sobrevive al reinicio ({otra._clave_elegida()})",
        )

        # Pulsar «Probar» de verdad. No se comprueba el veredicto (haría falta
        # red), sino que el botón arranca su hilo sin romperse: una versión
        # anterior se dejó el atributo sin inicializar y solo saltaba al pulsar,
        # con las pruebas en verde.
        try:
            otra.probar_clave()
            arranca = otra._hilo_clave is not None
            fallo = ""
        except Exception as exc:  # noqa: BLE001 - es justo lo que se vigila
            arranca, fallo = False, f" ({type(exc).__name__}: {exc})"
        comprobar(arranca, f"el botón «Probar» arranca la comprobación sin romperse{fallo}")
        if otra._hilo_clave is not None:
            otra._hilo_clave.quit()
            otra._hilo_clave.wait(3000)
        otra.close()
    finally:
        for nombre in ("ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY_UMH"):
            os.environ.pop(nombre, None)
        os.environ.update(previas)


_revisar_claves()



def _revisar_extras() -> None:
    """Tope del modelo, perfiles de redacción y hueco en lugar de figura."""
    print("\n12) Tope del modelo, perfiles y huecos")
    import tempfile

    import ajustes as aj
    import motor as nucleo
    from ventana import Ventana

    ajustes = aj.Ajustes()
    ajustes.restablecer()
    with tempfile.TemporaryDirectory() as temporal:
        ajustes.fijar("carpeta_plantillas", temporal)
        previa = nucleo.DIR_PLANTILLAS
        nucleo.DIR_PLANTILLAS = Path(temporal)
        try:
            v = Ventana(ajustes, APP)

            # a) El tope de salida del modelo elegido se enseña y limita el campo.
            texto = v.ayuda_tokens.text()
            comprobar("tokens de salida" in texto, f"dice cuántos tokens admite el modelo ({texto[:58]}…)")
            comprobar("$/M" in texto, "y lo que cuesta ese modelo")
            v.combo_modelo.setCurrentText("claude-opus-5-5")
            comprobar(
                v.spin_tokens.maximum() == nucleo.max_tokens_del_modelo("claude-opus-5-5", preguntar=False),
                f"el campo se limita al tope del modelo ({v.spin_tokens.maximum()})",
            )

            # b) El hueco solo tiene sentido con las figuras activadas.
            comprobar(not v.casilla_hueco.isEnabled(), "el hueco está desactivado si no se llevan figuras")
            v.casilla_figuras.setChecked(True)
            comprobar(v.casilla_hueco.isEnabled(), "y se activa al marcarlas")
            v.casilla_hueco.setChecked(True)
            comprobar(v._peticion_base().figuras_hueco, "la petición lleva el modo hueco")
            comprobar(not v.casilla_svg.isEnabled(), "el SVG se apaga con «hueco»: no hay figura que vectorizar")
            v.casilla_hueco.setChecked(False)
            comprobar(v.casilla_svg.isEnabled(), "y se activa con figuras de verdad")
            v.casilla_svg.setChecked(True)
            comprobar(v._peticion_base().figuras_vectoriales, "la petición lleva el SVG")
            comprobar("--figuras-vectoriales" in v._orden_equivalente(), "la orden equivalente lo refleja")
            v.casilla_figuras.setChecked(False)
            comprobar(not v._peticion_base().figuras_vectoriales, "sin figuras no hay SVG aunque la casilla siga marcada")
            v.casilla_svg.setChecked(False)
            v.casilla_figuras.setChecked(True)
            v.casilla_hueco.setChecked(True)

            # c) Perfiles: guardar, recuperar y aplicar.
            v.campo_publico.setText("alumnos de primero, sin base previa")
            v.campo_tono.setText("divulgativo, con ejemplos cotidianos")
            v.campo_instrucciones.setPlainText("Define cada término la primera vez.")
            nucleo.guardar_perfil(
                nucleo.Perfil(
                    nombre="primero", publico=v.campo_publico.text(),
                    tono=v.campo_tono.text(), instrucciones=v.campo_instrucciones.toPlainText(),
                )
            )
            v.recargar_perfiles()
            nombres = [v.combo_perfil.itemText(i) for i in range(v.combo_perfil.count())]
            comprobar("primero" in nombres, f"el perfil guardado sale en el desplegable ({nombres})")

            v.campo_publico.setText("otra cosa")
            v.campo_instrucciones.setPlainText("")
            v.combo_perfil.setCurrentText("primero")
            comprobar(
                v.campo_publico.text().startswith("alumnos de primero"),
                f"al elegirlo vuelve el público ({v.campo_publico.text()[:30]})",
            )
            comprobar(
                v.campo_instrucciones.toPlainText().startswith("Define cada término"),
                "y vuelve el encargo",
            )
            comprobar(v._peticion_base().instrucciones != "", "el encargo llega a la petición")
            v.close()
        finally:
            nucleo.DIR_PLANTILLAS = previa




def _revisar_repaso() -> None:
    """Parada tras el guion, panel de repaso y montaje de lo corregido."""
    print("\n13) Repasar el guion antes de montar")
    from pptx import Presentation

    import copy

    import repaso
    from repaso import DialogoRepaso

    # a) Con la parada puesta, el trabajo acaba en el guion y no escribe .pptx.
    base.ClienteFalso.libreto_global = [base.lote(1, (1, 4))]
    res = ejecutar_sincrono(
        Trabajador(
            peticion_base(
                tarea="convertir",
                parar_en_guion=True,
                figuras=False,
                salida=SALIDAS / "repasado.pptx",
            )
        )
    )
    comprobar("ok" in res, f"termina sin fallo ({res.get('fallo')})")
    resultado = res.get("ok", {})
    comprobar(resultado.get("tarea") == "para_repasar", f"se para en el guion ({resultado.get('tarea')})")
    guion = resultado.get("guion_objeto")
    cuantas = len(guion.diapositivas) if guion else 0
    comprobar(cuantas >= 5, f"el guion viene entero en memoria ({cuantas} diapositivas)")
    comprobar(not (SALIDAS / "repasado.pptx").exists(), "todavía no hay presentación escrita")

    # b) Los puntos van y vuelven de texto sin perder el nivel.
    puntos = [
        nucleo.Punto(texto="raíz", nivel=0),
        nucleo.Punto(texto="hija", nivel=1),
        nucleo.Punto(texto="nieta", nivel=2),
        nucleo.Punto(texto="derecha", nivel=0, columna=1),
    ]
    texto = repaso.puntos_a_texto(puntos, 0)
    comprobar(texto.splitlines()[1].startswith("  hija"), f"la sangría marca el nivel ({texto!r})")
    comprobar("derecha" not in texto, "cada columna va por su lado")
    vuelta = repaso.texto_a_puntos(texto, 0)
    comprobar(
        [(p.texto, p.nivel) for p in vuelta] == [("raíz", 0), ("hija", 1), ("nieta", 2)],
        f"y vuelve igual ({[(p.texto, p.nivel) for p in vuelta]})",
    )
    comprobar(repaso.texto_a_puntos("\n  \n\nuno\n") == [nucleo.Punto("uno", 0, 0)], "ignora líneas vacías")

    # c) El panel enseña el guion y recoge lo editado.
    dialogo = DialogoRepaso(None, guion, None, con_figuras=True)
    comprobar(dialogo.lista.count() == cuantas, f"la lista trae todas ({dialogo.lista.count()} de {cuantas})")
    comprobar(
        str(guion.diapositivas[0].pagina) in dialogo.lista.item(0).text(),
        f"cada fila enseña su página ({dialogo.lista.item(0).text()!r})",
    )
    comprobar(
        dialogo.guion is not guion and dialogo.guion.diapositivas[0] is not guion.diapositivas[0],
        "trabaja sobre una copia: cancelar no toca el original",
    )

    dialogo.lista.setCurrentRow(1)
    dialogo.campo_titulo.setText("Título corregido a mano")
    dialogo.campo_puntos.setPlainText("primero\n  matiz del primero\nsegundo")
    dialogo.campo_notas.setPlainText("esto lo digo yo")
    dialogo.casilla_sin_figura.setChecked(True)
    dialogo.lista.setCurrentRow(2)  # cambiar de fila guarda lo anterior
    corregida = dialogo.guion.diapositivas[1]
    comprobar(corregida.titulo == "Título corregido a mano", f"recoge el título ({corregida.titulo!r})")
    comprobar(
        [(p.texto, p.nivel) for p in corregida.puntos] == [("primero", 0), ("matiz del primero", 1), ("segundo", 0)],
        "recoge los puntos con su nivel",
    )
    comprobar(corregida.notas == "esto lo digo yo", "recoge las notas")
    comprobar(corregida.sin_figura, "recoge «aquí no va figura»")
    comprobar(guion.diapositivas[1].titulo != "Título corregido a mano", "y no toca el guion original")

    # c bis) Una señalada al final de la lista se encuentra sin buscarla.
    con_aviso = copy.deepcopy(guion)
    for diapositiva in con_aviso.diapositivas:
        diapositiva.avisos = []
    con_aviso.diapositivas[-1].avisos = ["«2555» no aparece en el PDF"]
    otro = DialogoRepaso(None, con_aviso, None, con_figuras=False)
    ultima = len(con_aviso.diapositivas)
    comprobar(otro.lista.currentRow() == ultima - 1, "el repaso se abre en la señalada")
    comprobar(otro.lista.item(ultima - 1).text().startswith(f"⚠ {ultima:>2}."), "la marca va delante del número")
    comprobar(f"<a href='{ultima}'>{ultima}</a>" in otro.resumen.text(), "y arriba se dice cuál es")
    otro.lista.setCurrentRow(0)
    otro.resumen.linkActivated.emit(str(ultima))
    comprobar(otro.lista.currentRow() == ultima - 1, "al pulsar su número va a ella")
    otro.deleteLater()

    # c ter) La miniatura solo sale donde el montaje pondrá la figura.
    pedidas: list = []
    con_figuras = DialogoRepaso(None, copy.deepcopy(guion), None, con_figuras=True)
    con_figuras._miniatura = lambda d: pedidas.append(d.tipo)
    for tipo in ("seccion", "dos_columnas", "cita", "contenido"):
        muestra = copy.deepcopy(guion.diapositivas[0])
        muestra.tipo, muestra.codigo, muestra.tabla, muestra.sin_figura = tipo, "", [], False
        con_figuras._icono_de_lista(muestra)
    comprobar(pedidas == ["contenido"], f"separadores y columnas no enseñan figura ({pedidas})")
    con_figuras.deleteLater()

    # d) El tipo manda sobre lo que se enseña.
    dialogo.lista.setCurrentRow(0)
    dialogo.combo_tipo.setCurrentIndex(dialogo.combo_tipo.findData("dos_columnas"))
    comprobar(dialogo.campo_puntos2.isVisibleTo(dialogo), "«dos columnas» enseña la segunda columna")
    dialogo.campo_puntos.setPlainText("izquierda")
    dialogo.campo_puntos2.setPlainText("derecha")
    dialogo._guardar_actual()
    columnas = {p.columna for p in dialogo.guion.diapositivas[0].puntos}
    comprobar(columnas == {0, 1}, f"y reparte los puntos entre las dos ({columnas})")
    dialogo.combo_tipo.setCurrentIndex(dialogo.combo_tipo.findData("seccion"))
    comprobar(not dialogo.campo_puntos.isVisibleTo(dialogo), "un separador de sección no lleva puntos")
    dialogo.combo_tipo.setCurrentIndex(dialogo.combo_tipo.findData("contenido"))

    # e) Orden, duplicado y borrado.
    titulos = lambda: [d.titulo for d in dialogo.guion.diapositivas]  # noqa: E731
    antes = titulos()
    dialogo.lista.setCurrentRow(0)
    dialogo._mover(1)
    comprobar(titulos()[:2] == [antes[1], antes[0]], f"bajar una diapositiva la mueve ({titulos()[:2]})")
    comprobar(dialogo.lista.currentRow() == 1, "y la selección la sigue")
    dialogo.lista.setCurrentRow(dialogo.lista.count() - 1)
    dialogo._mover(1)  # ya es la última: no debe pasar nada
    comprobar(len(dialogo.guion.diapositivas) == cuantas, "al final de la lista no se pierde ninguna")
    dialogo._duplicar()
    comprobar(len(dialogo.guion.diapositivas) == cuantas + 1, "duplicar añade una")
    dialogo._borrar()
    comprobar(len(dialogo.guion.diapositivas) == cuantas, "borrar quita la elegida")
    while len(dialogo.guion.diapositivas) > 1:
        dialogo.lista.setCurrentRow(0)
        dialogo._borrar()
    dialogo._borrar()
    comprobar(len(dialogo.guion.diapositivas) == 1, "nunca se queda el guion sin diapositivas")

    # e2) Fase 2b: deshacer/repetir, partir y unir.
    dx = DialogoRepaso(None, guion, None, con_figuras=False)
    total = len(dx.guion.diapositivas)
    comprobar(not dx.boton_deshacer.isEnabled(), "sin cambios, no hay nada que deshacer")
    dx.lista.setCurrentRow(0)
    dx._duplicar()
    dx._borrar()
    comprobar(len(dx.guion.diapositivas) == total, "duplicar y borrar dejan el total")
    dx.deshacer()
    comprobar(len(dx.guion.diapositivas) == total + 1, "deshacer recupera la borrada")
    dx.deshacer()
    comprobar(len(dx.guion.diapositivas) == total, "y deshacer otra vez quita la copia")
    dx.repetir()
    comprobar(len(dx.guion.diapositivas) == total + 1, "repetir vuelve a aplicarla")
    while dx._pasado:
        dx.deshacer()
    comprobar(not dx.boton_deshacer.isEnabled() and dx.boton_rehacer_cambio.isEnabled(),
              "botones de deshacer y repetir según haya pila")
    # partir y unir sobre una diapositiva de puntos
    simple = next((i for i, d in enumerate(dx.guion.diapositivas)
                   if len(d.puntos) >= 2 and not d.codigo and not d.tabla
                   and d.tipo not in {"portada", "seccion", "cierre"}), None)
    if simple is None:
        comprobar(False, "hay una diapositiva de puntos para probar partir")
    else:
        dx.lista.setCurrentRow(simple)
        antes = len(dx.guion.diapositivas[simple].puntos)
        dx._partir()
        a, b = dx.guion.diapositivas[simple], dx.guion.diapositivas[simple + 1]
        comprobar(len(dx.guion.diapositivas) == total + 1 and len(a.puntos) + len(b.puntos) == antes,
                  "partir reparte los puntos sin perder ninguno")
        comprobar(b.titulo.endswith("(cont.)"), f"la segunda lleva «(cont.)» ({b.titulo!r})")
        dx.lista.setCurrentRow(simple)
        dx._unir()
        comprobar(len(dx.guion.diapositivas) == total and len(dx.guion.diapositivas[simple].puntos) == antes,
                  "unir deja la diapositiva como estaba")
        dx.deshacer()
        comprobar(len(dx.guion.diapositivas) == total + 1, "y la unión también se deshace")

    # f) Avisos de la verificación, en la fila y junto al formulario.
    g2 = resultado["guion_objeto"]
    g2.diapositivas[0].avisos = ["«42 %» no está en la página 3"]
    aviso = DialogoRepaso(None, g2, None, con_figuras=False)
    comprobar("⚠" in aviso.lista.item(0).text(), "la fila señalada lleva su marca")
    aviso.lista.setCurrentRow(0)
    comprobar("42 %" in aviso.avisos.text(), f"y el aviso se lee entero ({aviso.avisos.text()[:60]!r})")
    señaladas = sum(1 for d in g2.diapositivas if d.avisos)
    comprobar(
        f"{señaladas} con cifras" in aviso.resumen.text(),
        f"el resumen cuenta las {señaladas} señaladas ({aviso.resumen.text()[:90]!r})",
    )

    # g) Lo repasado se monta sin llamar a la API.
    base.ClienteFalso.libreto_global = []  # cualquier llamada a la API reventaría
    res2 = ejecutar_sincrono(
        Trabajador(
            peticion_base(
                tarea="montar",
                guion_objeto=g2,
                salida=SALIDAS / "montado-a-mano.pptx",
            )
        )
    )
    comprobar("ok" in res2, f"monta sin fallo ({res2.get('fallo')})")
    repasado = res2.get("ok", {})
    salida = repasado.get("salida")
    comprobar(isinstance(salida, Path) and salida.exists(), f"monta la presentación ({salida})")
    comprobar("sin llamadas a la API" in repasado.get("uso", ""), "y no gasta tokens")
    presentacion = Presentation(str(salida))
    comprobar(
        len(presentacion.slides) >= len(g2.diapositivas),
        f"con las diapositivas del guion repasado ({len(presentacion.slides)})",
    )

    # h) La ventana pone la parada en la petición y tiene a dónde volver.
    import ajustes as aj
    from ventana import Ventana

    ajustes = aj.Ajustes()
    ajustes.restablecer()
    v = Ventana(ajustes, APP)
    v.casilla_repaso.setChecked(True)
    comprobar(v._peticion_base().parar_en_guion, "la casilla llega a la petición")
    v.casilla_repaso.setChecked(False)
    comprobar(not v._peticion_base().parar_en_guion, "y sin marcarla no se para")
    comprobar(callable(getattr(v, "_repasar_guion", None)), "la ventana sabe abrir el panel")
    v.close()




def _revisar_galeria_y_prevision() -> None:
    """Galería de figuras, elección por diapositiva y previsión de coste."""
    print("\n14) Galería de figuras y previsión de coste")
    import ajustes as aj
    from galeria import DialogoElegirFigura, DialogoGaleria
    from ventana import Ventana

    pdf = RAIZ_PRUEBAS / "entradas" / "figuras.pdf"
    figuras = nucleo.catalogo_de_figuras(pdf)
    comprobar(len(figuras) >= 3, f"el PDF de prueba trae figuras ({len(figuras)})")

    # a) La galería monta una ficha por figura y recoge las decisiones.
    dialogo = DialogoGaleria(None, pdf)
    espera = 0
    while not dialogo.fichas and espera < 300:  # la búsqueda va en su hilo
        QApplication.processEvents()
        espera += 1
    comprobar(len(dialogo.fichas) == len(figuras), f"una ficha por figura ({len(dialogo.fichas)})")
    comprobar(str(figuras[0].pagina) in dialogo.estado.text() or "figura" in dialogo.estado.text(),
              f"el pie resume lo encontrado ({dialogo.estado.text()[:60]!r})")

    dialogo.fichas[0].descartada.setChecked(True)
    comprobar(dialogo.excluidas() == {figuras[0].huella}, "descartar devuelve su huella")
    comprobar("descartada" in dialogo.estado.text(), f"y se cuenta ({dialogo.estado.text()[:70]!r})")
    comprobar(not dialogo.fichas[0].preferida.isEnabled(), "una descartada no puede ser la preferida")
    dialogo._descartar_todas()
    comprobar(len(dialogo.excluidas()) == len(dialogo.fichas),
              f"«Descartar todas» las marca todas ({len(dialogo.excluidas())})")
    comprobar(dialogo.boton_todas.text() == "Descartar todas",
              f"y el botón se llama así ({dialogo.boton_todas.text()})")
    dialogo._no_descartar_ninguna()
    comprobar(dialogo.excluidas() == set(), "«no descartar ninguna» las devuelve todas")

    dialogo.fichas[1].preferida.setChecked(True)
    comprobar(dialogo.elegidas() == {figuras[1].pagina: figuras[1].huella},
              f"elegir devuelve página → huella ({dialogo.elegidas()})")
    dialogo.close()

    # b) Una sola preferida por página.
    pagina = figuras[0].pagina
    hermanas = [f for f in figuras if f.pagina == pagina]
    if len(hermanas) > 1:
        otro = DialogoGaleria(None, pdf, paginas=(pagina, pagina))
        espera = 0
        while not otro.fichas and espera < 300:
            QApplication.processEvents()
            espera += 1
        otro.fichas[0].preferida.setChecked(True)
        otro.fichas[1].preferida.setChecked(True)
        comprobar(len(otro.elegidas()) == 1, f"solo una preferida por página ({otro.elegidas()})")
        otro.close()

    # c) El selector de una sola página.
    elegir = DialogoElegirFigura(None, pdf, figuras[0].pagina, None)
    elegir._aceptar()
    comprobar(elegir.elegida == figuras[0].huella, f"devuelve la huella elegida ({elegir.elegida})")
    vacio = DialogoElegirFigura(None, pdf, 4, None)  # página sin figura aprovechable
    comprobar(vacio.figuras == [] or vacio.elegida == 0, "una página sin figuras no revienta")

    # d) La ventana: previsión en vivo, botón de galería y paso a la petición.
    ajustes = aj.Ajustes()
    ajustes.restablecer()
    v = Ventana(ajustes, APP)
    comprobar(v.prevision.text() == "", "sin PDF no hay previsión que enseñar")
    comprobar(not v.boton_galeria.isEnabled(), "ni galería que abrir")

    v.cargar_pdf(RAIZ_PRUEBAS / "entradas" / "apunte.pdf")
    comprobar(v.boton_galeria.isEnabled() and not v.casilla_figuras.isChecked(),
              "con PDF la galería se abre sin tener que marcar las figuras")
    v.casilla_figuras.setChecked(True)
    comprobar("Previsión" in v.prevision.text(), f"con PDF aparece la previsión ({v.prevision.text()[:60]!r})")
    comprobar("$" in v.prevision.text(), "con su coste")
    comprobar(v.boton_galeria.isEnabled(), "y la galería se puede abrir")

    v.combo_modelo.setCurrentText("claude-opus-5")
    caro = v.prevision.text()
    v.combo_modelo.setCurrentText("claude-haiku-5-5")
    barato = v.prevision.text()
    comprobar(caro != barato, "cambiar de modelo cambia la previsión")
    comprobar("haiku" not in barato, "con el más barato ya no se sugiere otro")
    comprobar("haiku" in caro, f"con el caro se sugiere haiku ({caro[-40:]!r})")

    v.campo_paginas.setText("1-2")
    comprobar("2 página(s)" in v.prevision.text(), f"el rango se refleja ({v.prevision.text()[:70]!r})")
    v.campo_paginas.setText("mal escrito")
    comprobar(v.prevision.text() == "", "un rango que no se entiende no enseña números inventados")
    v.campo_paginas.setText("")

    v.figuras_excluidas = {figuras[0].huella}
    v.figuras_elegidas = {figuras[1].pagina: figuras[1].huella}
    peticion = v._peticion_base()
    comprobar(peticion.figuras_excluidas == {figuras[0].huella}, "los descartes llegan a la petición")
    comprobar(peticion.figuras_elegidas == {figuras[1].pagina: figuras[1].huella},
              "y las elegidas también")

    # Cambiar de PDF olvida unas decisiones que eran de otro documento.
    v.cargar_pdf(pdf)
    comprobar(not v.figuras_excluidas and not v.figuras_elegidas,
              "cambiar de PDF olvida lo decidido para el anterior")
    v.close()

    # e) Y el trabajador las traduce a la Config del motor.
    trabajo = Trabajador(peticion_base(
        tarea="convertir",
        figuras_excluidas={figuras[0].huella},
        figuras_elegidas={figuras[1].pagina: figuras[1].huella},
    ))
    cfg = trabajo._configuracion()
    comprobar(cfg.figuras_excluidas == {figuras[0].huella}, "el motor recibe los descartes")
    comprobar(cfg.figuras_elegidas == {figuras[1].pagina: figuras[1].huella},
              "y recibe las elegidas")




def _revisar_bloques_y_rehacer() -> None:
    """Bloques temáticos en la ventana y rehacer una diapositiva en el repaso."""
    print("\n15) Bloques temáticos y rehacer una diapositiva")
    import ajustes as aj
    from dialogos import DialogoBloques
    from repaso import ATAJOS, ORDEN_MATICES, DialogoRepaso
    from trabajador import Rehacedor, configuracion_de
    from ventana import Ventana

    con_indice = RAIZ_PRUEBAS / "entradas" / "con-indice.pdf"
    apunte = RAIZ_PRUEBAS / "entradas" / "apunte.pdf"

    # a) El diálogo los toma del índice del PDF.
    dialogo = DialogoBloques(None, con_indice, None)
    comprobar(dialogo.bloques() == [], "arranca vacío")
    dialogo.desde_el_indice()
    comprobar(dialogo.bloques() == ["Transporte neumático", "Transporte mecánico", "Trazabilidad y control"],
              f"los toma del índice ({dialogo.bloques()})")
    comprobar("3 del índice" in dialogo.aviso.text(), f"y lo dice ({dialogo.aviso.text()[:40]!r})")
    dialogo.campo.clear()
    comprobar(dialogo.bloques() == [], "vaciar los quita")

    # b) Sin marcadores lo explica en vez de callarse.
    sin_indice = DialogoBloques(None, apunte, None)
    sin_indice.desde_el_indice()
    comprobar(sin_indice.bloques() == [], "un PDF sin marcadores no inventa bloques")
    comprobar("marcadores" in sin_indice.aviso.text(), f"y lo explica ({sin_indice.aviso.text()[:50]!r})")

    # c) Lo escrito a mano se limpia de líneas vacías.
    a_mano = DialogoBloques(None, None, None, ["Uno"])
    a_mano.campo.setPlainText("  Primero  \n\n   \nSegundo\n")
    comprobar(a_mano.bloques() == ["Primero", "Segundo"], f"limpia lo escrito ({a_mano.bloques()})")

    # d) La ventana los enseña y los lleva a la petición.
    ajustes = aj.Ajustes()
    ajustes.restablecer()
    v = Ventana(ajustes, APP)
    comprobar("decide el modelo" in v.resumen_bloques.text(), "sin bloques lo dice la ventana")
    comprobar(v._peticion_base().bloques == [], "y la petición va sin ellos")

    v.bloques = ["Transporte neumático", "Transporte mecánico", "Trazabilidad"]
    v._actualizar_resumen_bloques()
    comprobar(v.resumen_bloques.text().startswith("3 · "), f"los cuenta ({v.resumen_bloques.text()})")
    comprobar("Transporte mecánico" in v.resumen_bloques.toolTip(), "y la lista entera está en el tooltip")
    comprobar(v._peticion_base().bloques == v.bloques, "llegan a la petición")
    comprobar(configuracion_de(v._peticion_base()).bloques == v.bloques, "y de ahí al motor")

    v.cargar_pdf(con_indice)
    comprobar(v.bloques == [], "cambiar de PDF los olvida: eran de otro documento")
    v.close()

    # e) El panel de repaso sabe rehacer, y sin petición lo dice en vez de fallar.
    guion = nucleo.Guion(titulo="T", diapositivas=[
        nucleo.Diapositiva(tipo="contenido", titulo="Primera", pagina=1),
        nucleo.Diapositiva(tipo="contenido", titulo="La que no convence", pagina=2,
                           puntos=[nucleo.Punto("Algo flojo", 0)]),
        nucleo.Diapositiva(tipo="contenido", titulo="Tercera", pagina=3),
    ])
    panel = DialogoRepaso(None, guion, apunte, con_figuras=False, peticion=None)
    comprobar(hasattr(panel, "boton_rehacer"), "el panel tiene su botón")
    comprobar(set(ORDEN_MATICES) <= set(nucleo.MATICES), "los atajos del panel existen en el motor")
    comprobar(all(ATAJOS[c] for c in ORDEN_MATICES), "y todos tienen su texto")
    panel.close()

    # f) Con petición, el Rehacedor devuelve la diapositiva nueva en su sitio.
    base.ClienteFalso.libreto_global = []
    peticion = peticion_base(tarea="convertir", pdf=apunte, modo="texto")
    panel2 = DialogoRepaso(None, guion, apunte, con_figuras=False, peticion=peticion)
    panel2.lista.setCurrentRow(1)
    vieja = panel2.guion.diapositivas[1]
    vecinas = [d.titulo for d in panel2.guion.diapositivas if d is not vieja]
    rehacedor = Rehacedor(peticion, vieja, "concreta", vecinas)
    recogido: list = []
    rehacedor.terminado.connect(recogido.append)
    rehacedor.fallo.connect(lambda m: recogido.append(RuntimeError(m)))
    rehacedor.ejecutar()
    comprobar(recogido and not isinstance(recogido[0], Exception),
              f"el Rehacedor devuelve algo ({recogido[:1]})")
    if recogido and not isinstance(recogido[0], Exception):
        nueva = recogido[0]
        comprobar(nueva.pagina == 2, f"conservando su página ({nueva.pagina})")
        panel2._posicion_rehecha = 1
        panel2._al_rehacer(nueva)
        comprobar(panel2.guion.diapositivas[1].titulo == nueva.titulo,
                  "y el panel la pone en su sitio")
        comprobar(len(panel2.guion.diapositivas) == 3, "sin añadir ni quitar ninguna")
        comprobar(panel2.guion.diapositivas[0].titulo == "Primera", "y sin tocar las demás")
        comprobar(nueva.titulo in panel2.lista.item(1).text(), "la lista se actualiza")
    panel2.close()




def _revisar_historial_y_preguntas() -> None:
    """Historial de conversiones y preguntas de repaso en la app."""
    print("\n16) Historial de conversiones y preguntas de repaso")
    import ajustes as aj
    from dialogos import DialogoHistorial
    from trabajador import configuracion_de
    from ventana import Ventana

    fichero = SALIDAS / "historial-app.jsonl"
    fichero.unlink(missing_ok=True)
    original = nucleo.ruta_historial
    nucleo.ruta_historial = lambda: fichero
    try:
        # a) Sin apuntes, el diálogo lo dice en vez de enseñar una tabla vacía.
        vacio = DialogoHistorial(None)
        comprobar(vacio.tabla.rowCount() == 0, "sin apuntes, tabla vacía")
        comprobar("Todavía no hay" in vacio.total.text(), f"y lo explica ({vacio.total.text()[:40]!r})")
        comprobar(not vacio.boton_abrir.isEnabled(), "y no hay carpeta que abrir")
        vacio.close()

        # b) Con apuntes, una fila por conversión y el total del mes.
        hoy = nucleo.datetime.now().astimezone().isoformat(timespec="seconds")
        for pdf, coste in (("uno.pdf", 0.12), ("dos.pdf", 0.30)):
            nucleo.anotar_en_historial(
                nucleo.Apunte(fecha=hoy, pdf=pdf, paginas=10, diapositivas=8,
                              modelo="claude-sonnet-5-5", modo="texto", plantilla="clasica",
                              salida=str(SALIDAS / f"{pdf}.pptx"), entrada=1000,
                              salida_tokens=500, coste=coste, segundos=10.0),
                fichero,
            )
        dialogo = DialogoHistorial(None)
        comprobar(dialogo.tabla.rowCount() == 2, f"una fila por conversión ({dialogo.tabla.rowCount()})")
        comprobar("0,42 $" in dialogo.total.text(), f"con el total del mes ({dialogo.total.text()[-70:]!r})")
        celdas = [dialogo.tabla.item(0, c).text() for c in range(6)]
        comprobar(len(celdas[0]) == 16, f"la fecha cabe entera ({celdas[0]!r})")
        comprobar("sonnet-5-5" in celdas[2], f"el modelo, sin el «claude-» ({celdas[2]!r})")
        comprobar("$" in celdas[4], f"y su coste ({celdas[4]!r})")
        tooltip = dialogo.tabla.item(0, 5).toolTip()
        comprobar(tooltip.splitlines()[0].endswith(".pptx"),
                  f"la ruta entera está en el tooltip ({tooltip.splitlines()[0][-30:]!r})")
        comprobar("ya no está ahí" in tooltip, "y avisa si el fichero ya no está")
        comprobar(dialogo._elegido() is not None, "sabe qué fila está elegida")

        # c) Vaciarlo lo deja vacío.
        nucleo.borrar_historial(fichero)
        dialogo.recargar()
        comprobar(dialogo.tabla.rowCount() == 0, "recargar tras vaciar deja la tabla vacía")
        dialogo.close()

        # d) Una conversión desde la app deja su apunte.
        base.ClienteFalso.libreto_global = []
        res = ejecutar_sincrono(Trabajador(peticion_base(
            tarea="convertir", figuras=False, salida=SALIDAS / "desde-la-app.pptx",
        )))
        comprobar("ok" in res, f"la conversión termina bien ({res.get('fallo')})")
        anotados = nucleo.leer_historial(fichero)
        comprobar(len(anotados) == 1, f"y queda anotada ({len(anotados)})")
        comprobar(anotados[0].paginas == 5, f"con las páginas del PDF ({anotados[0].paginas})")

        # e) Con el historial apagado, no se anota.
        base.ClienteFalso.libreto_global = []
        ejecutar_sincrono(Trabajador(peticion_base(
            tarea="convertir", figuras=False, historial=False,
            salida=SALIDAS / "sin-anotar.pptx",
        )))
        comprobar(len(nucleo.leer_historial(fichero)) == 1, "con el historial apagado no se anota")
    finally:
        nucleo.ruta_historial = original

    # f) La fila de preguntas de la ventana.
    ajustes = aj.Ajustes()
    ajustes.restablecer()
    v = Ventana(ajustes, APP)
    comprobar(v.spin_preguntas.value() == 0, "por defecto, sin preguntas")
    comprobar(not v.combo_preguntas.isEnabled(), "y el destino apagado")
    comprobar(v._peticion_base().preguntas == 0, "la petición va sin ellas")

    v.spin_preguntas.setValue(3)
    comprobar(v.combo_preguntas.isEnabled(), "al pedirlas se enciende el destino")
    v.combo_preguntas.setCurrentIndex(v.combo_preguntas.findData("ambos"))
    peticion = v._peticion_base()
    comprobar(peticion.preguntas == 3, f"cuántas llegan a la petición ({peticion.preguntas})")
    comprobar(peticion.preguntas_destino == "ambos", f"y a dónde van ({peticion.preguntas_destino})")
    cfg = configuracion_de(peticion)
    comprobar(cfg.preguntas == 3 and cfg.preguntas_destino == "ambos", "y de ahí al motor")
    comprobar(callable(getattr(v, "ver_historial", None)), "la ventana sabe abrir el historial")
    v.close()

    # g) Y el trabajador escribe el documento cuando toca.
    base.ClienteFalso.libreto_global = []
    res = ejecutar_sincrono(Trabajador(peticion_base(
        tarea="convertir", figuras=False, preguntas=3, preguntas_destino="ambos",
        historial=False, salida=SALIDAS / "app-con-preguntas.pptx",
    )))
    comprobar("ok" in res, f"termina bien ({res.get('fallo')})")
    documentos = sorted(SALIDAS.glob("app-con-preguntas*-preguntas.md"))
    comprobar(documentos, f"escribe el .md de preguntas ({[d.name for d in documentos]})")
    registro = " ".join(res.get("registro", []))
    comprobar("preguntas de repaso en" in registro, "y lo dice en el registro")




def _revisar_figura_propia_y_salidas() -> None:
    """Imagen propia, recorte a mano y documentos extra."""
    print("\n17) Figura propia, recorte y salidas extra")
    import ajustes as aj
    from galeria import DialogoRecorte
    from repaso import DialogoRepaso
    from trabajador import configuracion_de
    from ventana import Ventana
    from PIL import Image
    from PySide6.QtCore import QPoint

    propia = SALIDAS / "mia-app.png"
    Image.new("RGB", (400, 200), (30, 90, 160)).save(propia)
    datos = nucleo.cargar_figura_propia(propia)
    pdf = RAIZ_PRUEBAS / "entradas" / "figuras.pdf"

    # a) El lienzo traduce el arrastre a proporciones.
    dialogo = DialogoRecorte(None, datos)
    comprobar(dialogo.recorte() == [], "sin arrastrar no hay recorte")
    comprobar("Sin recorte" in dialogo.estado.text(), f"y lo dice ({dialogo.estado.text()[:30]!r})")
    lienzo = dialogo.lienzo
    lienzo._desde = QPoint(0, 0)
    lienzo._hasta = QPoint(lienzo.width() // 2, lienzo.height())
    r = lienzo.recorte()
    comprobar(len(r) == 4 and abs(r[2] - 0.5) < 0.02, f"media figura sale como 0,5 ({r})")
    comprobar(r[0] == 0.0 and abs(r[3] - 1.0) < 0.01, "con sus bordes")
    dialogo._al_cambiar()
    comprobar("50 %" in dialogo.estado.text(), f"y lo resume en porcentaje ({dialogo.estado.text()})")
    lienzo._desde = QPoint(10, 10)
    lienzo._hasta = QPoint(13, 13)
    comprobar(lienzo.recorte() == [], "un clic suelto no es un recorte")
    lienzo.poner([0.25, 0.0, 0.75, 1.0])
    puesto = lienzo.recorte()
    comprobar(abs(puesto[0] - 0.25) < 0.02, f"un recorte previo se vuelve a dibujar ({puesto})")
    lienzo.limpiar()
    comprobar(lienzo.recorte() == [], "y se puede quitar")
    dialogo.close()

    # b) El panel de repaso: poner la imagen, recortarla y quitarla.
    guion = nucleo.Guion(titulo="T", diapositivas=[
        nucleo.Diapositiva(tipo="contenido", titulo="Con figura", pagina=1),
    ])
    panel = DialogoRepaso(None, guion, pdf, con_figuras=True)
    panel.lista.setCurrentRow(0)
    d = panel.guion.diapositivas[0]
    comprobar(panel.etiqueta_propia.text() == "", "al principio no hay imagen propia")
    comprobar(panel.boton_recorte.isEnabled(), "pero sí se puede recortar la del PDF")

    sin_recortar = panel._figura_sin_recortar(d)
    comprobar(sin_recortar is not None, "encuentra la figura de la página")

    d.figura_propia = str(propia)
    panel._actualizar_propia(d)
    comprobar("mia-app.png" in panel.etiqueta_propia.text(),
              f"con imagen propia se dice cuál ({panel.etiqueta_propia.text()})")
    comprobar(panel._figura_sin_recortar(d) == datos, "y es la que se usa")

    d.recorte = [0.0, 0.0, 0.5, 1.0]
    panel._actualizar_propia(d)
    comprobar("50×100 %" in panel.etiqueta_propia.text(),
              f"el recorte se resume ({panel.etiqueta_propia.text()})")
    panel._miniaturas.clear()
    panel._mostrar_figura(d)
    mapa = panel.figura.pixmap()
    comprobar(mapa is not None and not mapa.isNull(), "la miniatura se dibuja")
    comprobar(mapa.width() < mapa.height() * 2, f"y sale recortada ({mapa.width()}×{mapa.height()})")

    panel._quitar_imagen_propia(d)
    comprobar(d.figura_propia == "" and d.recorte == [], "quitarla deja la diapositiva como estaba")
    comprobar(panel.etiqueta_propia.text() == "", "y la etiqueta se vacía")

    d.sin_figura = True
    panel._actualizar_propia(d)
    comprobar(not panel.boton_propia.isEnabled(), "«sin figura» apaga los dos botones")
    panel.close()

    # c) La ventana: las dos casillas llegan al motor.
    ajustes = aj.Ajustes()
    ajustes.restablecer()
    v = Ventana(ajustes, APP)
    comprobar(v._extras_elegidos() == [], "por defecto, sin documentos extra")
    comprobar(v._peticion_base().extras == [], "y la petición va sin ellos")
    v.casilla_guion_clase.setChecked(True)
    v.casilla_resumen.setChecked(True)
    comprobar(v._extras_elegidos() == ["guion-clase", "resumen"],
              f"marcadas, salen las dos ({v._extras_elegidos()})")
    cfg = configuracion_de(v._peticion_base())
    comprobar(cfg.extras == ["guion-clase", "resumen"], "y llegan al motor")
    v.close()

    # d) Y el trabajador las escribe.
    for viejo in SALIDAS.glob("app-extras*"):
        viejo.unlink()
    base.ClienteFalso.libreto_global = []
    res = ejecutar_sincrono(Trabajador(peticion_base(
        tarea="convertir", figuras=False, historial=False,
        extras=["guion-clase", "resumen"],
        salida=SALIDAS / "app-extras.pptx",
    )))
    comprobar("ok" in res, f"termina bien ({res.get('fallo')})")
    producidos = sorted(x.name for x in SALIDAS.glob("app-extras*"))
    comprobar(any("guion-de-clase.md" in x for x in producidos), f"escribe el guion de clase ({producidos})")
    comprobar(any("resumen.md" in x for x in producidos), "y el resumen")
    registro = " ".join(res.get("registro", []))
    comprobar("También:" in registro, "y lo dice en el registro")




def _revisar_cola_y_cache() -> None:
    """La cola de una carpeta y el vaciado de la caché."""
    print("\n18) Cola de una carpeta y caché")
    import shutil as _shutil

    import ajustes as aj
    from cola import DialogoCola, TrabajadorCola
    from trabajador import configuracion_de
    from ventana import Ventana

    carpeta = SALIDAS / "cola-app"
    if carpeta.exists():
        _shutil.rmtree(carpeta)
    (carpeta / "mas").mkdir(parents=True)
    _shutil.copy(RAIZ_PRUEBAS / "entradas" / "apunte.pdf", carpeta / "uno.pdf")
    _shutil.copy(RAIZ_PRUEBAS / "entradas" / "apunte.pdf", carpeta / "dos.pdf")
    _shutil.copy(RAIZ_PRUEBAS / "entradas" / "apunte.pdf", carpeta / "mas" / "tres.pdf")
    (carpeta / "roto.pdf").write_text("no soy un pdf")

    peticion = peticion_base(tarea="convertir", figuras=False, historial=False, cache=False)
    peticion.pdf = None
    peticion.salida = None

    # a) La ventana lista los PDF del primer nivel y cuenta lo que hay.
    dialogo = DialogoCola(None, carpeta, peticion)
    comprobar(dialogo.tabla.rowCount() == 3, f"tres PDF del primer nivel ({dialogo.tabla.rowCount()})")
    comprobar("3 PDF" in dialogo.estado.text(), f"y lo dice ({dialogo.estado.text()[:40]!r})")
    comprobar(dialogo.tabla.item(0, 1).text() == "", "los del primer nivel no llevan subcarpeta")
    comprobar(dialogo.boton_convertir.isEnabled(), "y se puede aceptar")

    dialogo.casilla_recursivo.setChecked(True)
    comprobar(dialogo.tabla.rowCount() == 4, f"con subcarpetas, cuatro ({dialogo.tabla.rowCount()})")
    dialogo.casilla_recursivo.setChecked(False)

    # b) El trabajador convierte todo, y el roto no para la cola.
    base.ClienteFalso.libreto_global = []
    anterior = nucleo.DIR_SALIDAS
    nucleo.DIR_SALIDAS = SALIDAS / "cola-salidas"
    nucleo.DIR_SALIDAS.mkdir(exist_ok=True)
    try:
        trabajador = TrabajadorCola(peticion, dialogo.rutas)
        pasos: list[str] = []
        acabados: list = []
        trabajador.progreso.connect(lambda n, t, nombre: pasos.append(nombre))
        trabajador.listo.connect(acabados.append)
        finales: list = []
        trabajador.terminado.connect(finales.append)
        fallos: list[str] = []
        trabajador.fallo.connect(fallos.append)
        trabajador.ejecutar()
    finally:
        nucleo.DIR_SALIDAS = anterior

    comprobar(not fallos, f"la cola entera no falla ({fallos})")
    comprobar(len(pasos) == 3, f"avisa de los tres ({pasos})")
    comprobar(len(acabados) == 3, f"y devuelve tres resultados ({len(acabados)})")
    buenos = [r for r in acabados if r.bien]
    comprobar(len(buenos) == 2, f"dos bien ({[r.pdf.name for r in buenos]})")
    comprobar(any(not r.bien for r in acabados), "y el roto fuera")
    comprobar(finales and len(finales[0]) == 3, "el final trae la lista entera")

    # c) El diálogo solo prepara: no lanza hilos y deja la lista en `rutas`.
    comprobar(dialogo.hilo is None if hasattr(dialogo, "hilo") else True, "no lanza ningún hilo")
    comprobar(len(dialogo.rutas) == 3, "y `rutas` trae los tres")
    dialogo.close()

    # d) Parar deja de empezar ficheros nuevos.
    parable = TrabajadorCola(peticion, dialogo.rutas)
    parable.parar()
    paradas: list = []
    parable.detenido.connect(lambda: paradas.append("detenido"))
    parable.terminado.connect(paradas.append)
    base.ClienteFalso.libreto_global = []
    parable.ejecutar()
    comprobar(paradas == ["detenido"], f"parado de antemano, avisa de que se detuvo y no convierte ({paradas})")

    # e) La petición lleva la caché, y la ventana sabe vaciarla.
    ajustes = aj.Ajustes()
    ajustes.restablecer()
    v = Ventana(ajustes, APP)
    comprobar(configuracion_de(v._peticion_base()).cache, "por defecto la caché está puesta")
    comprobar(callable(getattr(v, "convertir_carpeta", None)), "la ventana sabe convertir carpetas")
    comprobar(callable(getattr(v, "vaciar_cache", None)), "y vaciar la caché")
    v.close()

    nucleo.vaciar_cache()
    nucleo.escribir_cache("unaclaveparaprobar0000", {"lotes": {}})
    cuantas, megas = nucleo.tamano_cache()
    comprobar(cuantas == 1, f"la caché sabe lo que tiene ({cuantas}, {megas:.3f} MB)")
    comprobar(nucleo.vaciar_cache() == 1, "y se vacía")

    # f) Se pueden excluir ficheros de la cola.
    from PySide6.QtCore import Qt as _Qt
    from PySide6.QtWidgets import QDialog as _QDialog

    d = DialogoCola(None, carpeta, peticion)
    nombres = [d.tabla.item(f, 0).text() for f in range(d.tabla.rowCount())]
    comprobar(
        all(d.tabla.item(f, 0).checkState() == _Qt.CheckState.Checked for f in range(3)),
        "todos vienen marcados",
    )
    comprobar(len(d.rutas) == 3 and not d.excluidos, "y ninguno está excluido")
    comprobar(d.boton_convertir.text() == "Convertir", "el botón no cuenta si entran todos")

    fila_roto = nombres.index("roto.pdf")
    d.tabla.item(fila_roto, 0).setCheckState(_Qt.CheckState.Unchecked)
    comprobar(
        [r.name for r in d.rutas] == [n for n in nombres if n != "roto.pdf"],
        f"desmarcar uno lo saca ({[r.name for r in d.rutas]})",
    )
    comprobar("2 de 3" in d.estado.text(), f"y el resumen cuenta 2 de 3 ({d.estado.text()[:60]!r})")
    comprobar(
        d.boton_convertir.text() == "Convertir (2)", f"el botón muestra cuántos ({d.boton_convertir.text()!r})"
    )

    # Lo excluido sobrevive a volver a listar (subcarpetas) y a quitarlas.
    d.casilla_recursivo.setChecked(True)
    comprobar(d.tabla.rowCount() == 4, "con subcarpetas, cuatro")
    fila = [d.tabla.item(f, 0).text() for f in range(4)].index("roto.pdf")
    comprobar(d.tabla.item(fila, 0).checkState() == _Qt.CheckState.Unchecked, "el roto sigue desmarcado")
    comprobar(len(d.rutas) == 3, f"y entran los otros tres ({len(d.rutas)})")
    d.casilla_recursivo.setChecked(False)

    # Botones de selección.
    d.boton_quitar.click()
    comprobar(not d.rutas and not d.boton_convertir.isEnabled(), "«Quitar todos» deja sin nada y apaga Convertir")
    comprobar("excluido" in d.estado.text(), f"y avisa ({d.estado.text()[:60]!r})")
    d.boton_marcar.click()
    comprobar(len(d.rutas) == 3 and d.boton_convertir.isEnabled(), "«Marcar todos» los devuelve")
    d.tabla.item(0, 0).setCheckState(_Qt.CheckState.Unchecked)
    d.boton_invertir.click()
    comprobar([r.name for r in d.rutas] == [nombres[0]], "«Invertir» deja solo el que estaba fuera")

    # Aceptar deja en `rutas` solo lo incluido, que es lo que recoge la ventana principal.
    d.boton_marcar.click()
    d.tabla.item(fila_roto, 0).setCheckState(_Qt.CheckState.Unchecked)
    d.boton_convertir.click()
    comprobar(d.result() == _QDialog.DialogCode.Accepted, "«Convertir» acepta el diálogo")
    comprobar(sorted(r.name for r in d.rutas) == ["dos.pdf", "uno.pdf"], f"y entrega solo lo incluido ({d.rutas})")

    # Una conversión real con esas rutas solo toca lo incluido.
    base.ClienteFalso.libreto_global = []
    anterior = nucleo.DIR_SALIDAS
    nucleo.DIR_SALIDAS = SALIDAS / "cola-salidas"
    nucleo.DIR_SALIDAS.mkdir(exist_ok=True)
    try:
        trabajador = TrabajadorCola(peticion, d.rutas, carpeta, d.decisiones)
        hechos: list = []
        trabajador.listo.connect(hechos.append)
        trabajador.ejecutar()
    finally:
        nucleo.DIR_SALIDAS = anterior
    comprobar(sorted(r.pdf.name for r in hechos) == ["dos.pdf", "uno.pdf"], f"solo se convirtieron los incluidos ({[r.pdf.name for r in hechos]})")
    d.close()

_revisar_extras()
_revisar_repaso()
_revisar_galeria_y_prevision()
_revisar_bloques_y_rehacer()
_revisar_historial_y_preguntas()
_revisar_figura_propia_y_salidas()


def _revisar_editor_y_lote() -> None:
    """Editor de plantillas y casilla de modo lote."""
    print("\n19) Editor de plantillas y modo lote")
    import shutil as _shutil

    import ajustes as aj
    from cola import DialogoCola
    from editor_plantilla import BotonColor, DialogoEditorPlantilla, contraste
    from trabajador import configuracion_de
    from ventana import Ventana

    # a) El contraste se mide como manda la WCAG.
    comprobar(abs(contraste("FFFFFF", "000000") - 21.0) < 0.1,
              f"blanco sobre negro da 21:1 ({contraste('FFFFFF', '000000'):.1f})")
    comprobar(abs(contraste("888888", "888888") - 1.0) < 0.01, "un color consigo mismo, 1:1")
    comprobar(contraste("#1F3864", "#FFFFFF") > 4.5, "el azul de la clásica pasa el mínimo")
    comprobar(contraste("CCCCCC", "FFFFFF") < 4.5, "un gris claro sobre blanco, no")
    comprobar(contraste("zzz", "FFFFFF") == 0.0, "un color inventado da 0 en vez de reventar")

    # b) El botón de color no se dispara solo.
    boton = BotonColor("1F3864")
    veces: list[int] = []
    boton.cambiado.connect(lambda: veces.append(1))
    boton.poner("#FF0000")
    comprobar(boton.valor == "FF0000", f"cambia el color ({boton.valor})")
    comprobar(len(veces) == 1, f"y avisa una sola vez ({len(veces)})")
    boton.poner("FF0000")
    comprobar(len(veces) == 1, "poner el mismo color no avisa otra vez")

    # c) El editor carga una plantilla y devuelve lo editado.
    plantilla = nucleo.cargar_plantilla("esmeralda-moderna")
    editor = DialogoEditorPlantilla(None, plantilla)
    comprobar(editor.campo_nombre.text() == "esmeralda-moderna", "carga su nombre")
    comprobar(len(editor.botones_color) >= 10, f"con todos sus colores ({len(editor.botones_color)})")
    comprobar(editor.datos is not plantilla.datos, "trabaja sobre una copia")
    comprobar("Contraste correcto" in editor.avisos.text(),
              f"y la plantilla incorporada pasa el contraste ({editor.avisos.text()[:40]!r})")

    editor.botones_color["texto"].poner("CCCCCC")
    comprobar("por debajo" in editor.avisos.text(), "un texto gris claro se avisa")
    comprobar(":1</b>" in editor.avisos.text(), f"con su cifra ({editor.avisos.text()[:90]!r})")
    editor.botones_color["texto"].poner("1C2724")
    comprobar("Contraste correcto" in editor.avisos.text(), "y al arreglarlo, el aviso se va")

    editor.spins["cuerpo"].setValue(24)
    editor.casillas["filete"].setChecked(False)
    editor.campo_vinetas.setText("• -")
    editada = editor.plantilla_editada()
    comprobar(editada.tam("cuerpo") == 24, f"recoge los tamaños ({editada.tam('cuerpo')})")
    comprobar(editada.estilo("filete") is False, "y los interruptores")
    comprobar(editada.estilo("vinetas") == ["•", "-"], f"y las viñetas ({editada.estilo('vinetas')})")
    comprobar(editada.color("texto") == "1C2724", "y los colores")
    comprobar(plantilla.tam("cuerpo") != 24, "sin tocar la plantilla original")

    # d) Guardar: nombre válido, y el motor la vuelve a leer.
    carpeta = SALIDAS / "plantillas-editor"
    if carpeta.exists():
        _shutil.rmtree(carpeta)
    carpeta.mkdir(parents=True)
    anterior = nucleo.DIR_PLANTILLAS
    nucleo.DIR_PLANTILLAS = carpeta
    try:
        # La validación va aparte de los diálogos: se comprueba sin abrir nada.
        destino, titulo, _ = DialogoEditorPlantilla.comprobar_nombre("Con Mayúsculas")
        comprobar(destino is None and "no me vale" in titulo, f"un nombre con mayúsculas, no ({titulo})")
        comprobar(DialogoEditorPlantilla.comprobar_nombre("con espacios")[0] is None, "ni con espacios")
        comprobar(DialogoEditorPlantilla.comprobar_nombre("acentuación")[0] is None, "ni con acentos")
        bueno, _, _ = DialogoEditorPlantilla.comprobar_nombre("mi-plantilla")
        comprobar(bueno is not None and bueno.name == "mi-plantilla.json",
                  f"uno en minúsculas con guiones, sí ({bueno})")
        editor.campo_nombre.setText("mi-plantilla")
        editor.guardar()
        comprobar(editor.guardada is not None, "y se guarda")
        if editor.guardada:
            comprobar(editor.guardada.name == "mi-plantilla.json", f"con su nombre ({editor.guardada.name})")
            import json as _json
            guardado = _json.loads(editor.guardada.read_text(encoding="utf-8"))
            comprobar(guardado["colores"]["texto"] == "1C2724", "y sus colores dentro")
            comprobar(guardado["tamanos"]["cuerpo"] == 24, "y sus tamaños")
            vuelta = nucleo.cargar_plantilla(str(editor.guardada))
            comprobar(vuelta.tam("cuerpo") == 24, "el motor la vuelve a leer")
    finally:
        nucleo.DIR_PLANTILLAS = anterior
    editor.close()

    # e) Las incorporadas se protegen.
    anterior = nucleo.DIR_PLANTILLAS
    nucleo.DIR_PLANTILLAS = Path("/no/existe/para/que/caiga/en/las/locales")
    try:
        destino, titulo, _ = DialogoEditorPlantilla.comprobar_nombre("grafito-tecnico")
        comprobar(destino is None and "con el programa" in titulo,
                  f"una plantilla incorporada no se sobrescribe ({titulo})")
        comprobar(DialogoEditorPlantilla.comprobar_nombre("una-que-no-existe")[0] is not None,
                  "pero una nueva sí se puede guardar ahí")
    finally:
        nucleo.DIR_PLANTILLAS = anterior

    # f) La casilla de modo lote de la cola.
    carpeta_pdf = SALIDAS / "lote-cola"
    if carpeta_pdf.exists():
        _shutil.rmtree(carpeta_pdf)
    carpeta_pdf.mkdir(parents=True)
    _shutil.copy(RAIZ_PRUEBAS / "entradas" / "apunte.pdf", carpeta_pdf / "uno.pdf")

    peticion = peticion_base(tarea="convertir", figuras=False, historial=False)
    peticion.pdf = None
    cola = DialogoCola(None, carpeta_pdf, peticion)
    comprobar(not cola.casilla_lote.isChecked(), "por defecto, sin modo lote")
    comprobar(not peticion.modo_lote, "y la petición igual")
    cola.casilla_lote.setChecked(True)
    comprobar(peticion.modo_lote, "al marcarla, la petición lo lleva")
    comprobar("Por lotes" in cola.estado.text(), f"y se avisa ({cola.estado.text()[-70:]!r})")
    comprobar(configuracion_de(peticion).modo_lote, "y de ahí al motor")
    cola.close()

    # g) La ventana sabe abrir el editor.
    ajustes = aj.Ajustes()
    ajustes.restablecer()
    v = Ventana(ajustes, APP)
    comprobar(callable(getattr(v, "editar_plantilla", None)), "la ventana sabe abrir el editor")
    v.close()


def _revisar_limite_de_tokens() -> None:
    """El tope de salida de cada modelo: motor, ventana y preferencias."""
    print("\n20) Tope de tokens segun el modelo")
    import ajustes as aj
    from dialogos import DialogoPreferencias
    from ventana import Ventana

    # a) El motor da el tope y la frase, y son los de la tabla.
    tope, frase = nucleo.describir_modelo("claude-sonnet-5-5", preguntar=False)
    comprobar(tope == 128_000, f"sonnet-5-5 admite 128.000 ({tope})")
    comprobar("128.000" in frase, f"y la frase lo dice ({frase[:60]})")
    comprobar("2,00 $/M de entrada" in frase, "con su tarifa de entrada")
    comprobar("10,00 $/M de salida" in frase, "y la de salida")

    # Los dos precios van separados por una coma decimal cada uno: el formateo
    # no puede cargarse el punto de los miles.
    comprobar(frase.count("$/M") == 2, "los dos precios, una sola vez cada uno")

    # b) Un modelo que no esta en la tabla se marca como estimado.
    _, inventada = nucleo.describir_modelo("modelo-que-no-existe", preguntar=False)
    comprobar("estimado" in inventada, f"un modelo desconocido se avisa ({inventada[-40:]})")
    comprobar("estimado" not in frase, "y uno conocido, no")

    # c) Preferencias ensena la frase y ajusta el tope del campo.
    ajustes = aj.Ajustes()
    ajustes.restablecer()
    ajustes.guardar_varios({"modelo": "claude-sonnet-5-5", "max_tokens": 100_000})
    dialogo = DialogoPreferencias(None, ajustes, APP)
    comprobar(dialogo.ayuda_modelo.text() == frase, "preferencias dice lo mismo que el motor")
    comprobar(dialogo.max_tokens.maximum() == 128_000, f"y sube el tope ({dialogo.max_tokens.maximum()})")
    comprobar(dialogo.max_tokens.value() == 100_000,
              f"un valor guardado alto no se recorta ({dialogo.max_tokens.value()})")

    # d) Al cambiar de modelo, la frase y el tope cambian con el.
    dialogo.modelo.setCurrentText("modelo-que-no-existe")
    comprobar(dialogo.max_tokens.maximum() == 64_000,
              f"un modelo sin tabla baja el tope ({dialogo.max_tokens.maximum()})")
    comprobar(dialogo.max_tokens.value() == 64_000, "y recorta el valor a lo que admite")
    comprobar("estimado" in dialogo.ayuda_modelo.text(), "avisando de que es estimado")
    dialogo.close()

    # e) La ventana principal dice exactamente lo mismo.
    ajustes2 = aj.Ajustes()
    ajustes2.restablecer()
    v = Ventana(ajustes2, APP)
    v.combo_modelo.setCurrentText("claude-sonnet-5-5")
    comprobar(v.ayuda_tokens.text() == frase, "la ventana y el motor, una sola frase")
    comprobar(v.spin_tokens.maximum() == 128_000, "y el mismo tope en el campo")
    v.close()


def _revisar_textos_y_perfiles() -> None:
    """Mayusculas, el desplegable de idioma y el nombre de los perfiles."""
    print("\n21) Textos de la interfaz, idioma y perfiles")
    import shutil as _shutil

    import ajustes as aj
    from PySide6.QtWidgets import QComboBox, QLineEdit, QPlainTextEdit
    from dialogos import DialogoPreferencias
    from ventana import Ventana

    # a) Todas las etiquetas del vocabulario empiezan por mayuscula.
    todas = [e for _, e in voc.ESFUERZOS + voc.MODOS + voc.DESTINOS_REPASO]
    todas += voc.IDIOMAS + [voc.OTRO_IDIOMA]
    malas = [t for t in todas if t[:1] != t[:1].upper()]
    comprobar(not malas, f"el vocabulario va en mayuscula ({malas})")

    # b) Lo que se lee y lo que se envia no son lo mismo, y se traducen bien.
    combo = QComboBox()
    voc.llenar(combo, voc.ESFUERZOS)
    voc.elegir(combo, "xhigh")
    comprobar(combo.currentText() == "Xhigh", f"se lee Xhigh ({combo.currentText()})")
    comprobar(voc.valor(combo) == "xhigh", f"y viaja xhigh ({voc.valor(combo)})")
    # Un ajuste guardado antes de este cambio venia en minuscula.
    voc.elegir(combo, "medium")
    comprobar(voc.valor(combo) == "medium", "un valor antiguo en minuscula se reconoce")
    voc.elegir(combo, "High")
    comprobar(voc.valor(combo) == "high", "y la etiqueta tambien")

    # c) Ningun texto de muestra de la ventana empieza por minuscula.
    ajustes = aj.Ajustes()
    ajustes.restablecer()
    v = Ventana(ajustes, APP)
    muestras = [
        w.placeholderText()
        for w in v.findChildren(QLineEdit) + v.findChildren(QPlainTextEdit)
        if w.placeholderText()
    ]
    bajas = [m for m in muestras if m[:1].isalpha() and m[:1] != m[:1].upper()]
    comprobar(not bajas, f"los textos de muestra empiezan por mayuscula ({bajas})")
    comprobar(len(muestras) >= 4, f"y los hay ({len(muestras)})")

    # d) Idioma: desplegable con las dos opciones y la puerta de salida.
    opciones = [v.combo_idioma.itemText(i) for i in range(v.combo_idioma.count())]
    comprobar(opciones == ["Español", "Inglés", "Otro…"],
              f"idioma ofrece los tres ({opciones})")
    voc.elegir(v.combo_idioma, "español")
    comprobar(v.combo_idioma.currentText() == "Español",
              f"un ajuste antiguo en minuscula se pone bien ({v.combo_idioma.currentText()})")
    comprobar(v._idioma() == "Español", "y eso es lo que se envia")

    v._al_elegir_idioma(v.combo_idioma.findText(voc.OTRO_IDIOMA))
    comprobar(v.combo_idioma.currentText() == "", "al elegir Otro… el campo se vacia")
    v.combo_idioma.setCurrentText("Valenciano")
    comprobar(v._idioma() == "Valenciano", "y se puede escribir cualquier idioma")

    voc.elegir(v.combo_idioma, voc.OTRO_IDIOMA)
    comprobar(v._idioma() == "", "«Otro…» sin tocar no cuenta como idioma")

    # e) El esfuerzo llega al motor en minuscula aunque se lea con mayuscula.
    voc.elegir(v.combo_effort, "high")
    comprobar(v.combo_effort.currentText() == "High", "la ventana lee High")
    comprobar("--effort high" in v._orden_equivalente(), "la orden copiada dice high")
    v.close()

    # f) Preferencias, igual.
    d = DialogoPreferencias(None, aj.Ajustes(), APP)
    voc.elegir(d.effort, "max")
    comprobar(d.effort.currentText() == "Max", f"preferencias lee Max ({d.effort.currentText()})")
    comprobar(voc.valor(d.effort) == "max", "y guarda max")
    d.close()

    # g) El perfil se ve con el nombre que se escribio, no con el del fichero.
    carpeta = SALIDAS / "perfiles-nombre"
    if carpeta.exists():
        _shutil.rmtree(carpeta)
    (carpeta / "perfiles").mkdir(parents=True)
    anterior = nucleo.DIR_PLANTILLAS
    try:
        nucleo.DIR_PLANTILLAS = carpeta
        ficha = nucleo.guardar_perfil(nucleo.Perfil(nombre="SCTR", publico="4.º de EEIA"))
        comprobar(ficha.name == "sctr.json", f"el fichero va en minuscula ({ficha.name})")
        comprobar("SCTR" in nucleo.perfiles_disponibles(), "pero en la lista se lee SCTR")
        comprobar("sctr" not in nucleo.perfiles_disponibles(), "y ya no el nombre del fichero")
        comprobar(nucleo.cargar_perfil("SCTR").publico == "4.º de EEIA", "se carga por su nombre")
        comprobar(nucleo.cargar_perfil("sctr").publico == "4.º de EEIA",
                  "y por el del fichero, que es lo que usa --perfil")
        comprobar(nucleo.borrar_perfil("SCTR"), "y se borra por su nombre")
    finally:
        nucleo.DIR_PLANTILLAS = anterior


_revisar_cola_y_cache()
_revisar_editor_y_lote()
_revisar_limite_de_tokens()


def _revisar_interfaz() -> None:
    """Columnas equilibradas, tiempo estimado, avisos de coste, accesibilidad y atajos."""
    print("\n24) Interfaz: columnas, tiempo restante, avisos de coste, accesibilidad, atajos")
    import json as _json
    from datetime import datetime as _dt

    import ajustes as aj
    from PySide6.QtGui import QKeySequence
    from PySide6.QtWidgets import QApplication, QMessageBox
    from ventana import Ventana

    ajustes = aj.Ajustes()
    antes = {k: ajustes.obtener(k) for k in ("aviso_coste", "aviso_coste_mes")}
    fichero = SALIDAS / "historial-interfaz.jsonl"
    fichero.unlink(missing_ok=True)
    ruta_original = nucleo.ruta_historial
    nucleo.ruta_historial = lambda: fichero
    pregunta_original = QMessageBox.question
    try:
        v = Ventana(ajustes, APP)
        v.resize(1400, 900)
        v.show()
        QApplication.processEvents()

        # a) Las dos columnas miden parecido (antes 888 frente a 677 px).
        # Fase 2: con poco ancho los grupos se apilan en una columna y no hay
        # barra horizontal; con ancho de sobra vuelven las dos.
        for ancho in (980, 1280):
            v.resize(ancho, 900)
            QApplication.processEvents()
            comprobar(v.area_parametros.horizontalScrollBar().maximum() == 0,
                      f"sin barra horizontal a {ancho} px")
        comprobar(v._una_columna, "con poco ancho los grupos se apilan en una columna")
        v.resize(1500, 900)
        QApplication.processEvents()
        comprobar(not v._una_columna, "con ancho suficiente vuelven las dos columnas")
        v.accion_ver_registro.setChecked(False)
        comprobar(v.registro.isHidden(), "Ver → Mostrar el registro lo pliega")
        v.accion_ver_registro.setChecked(True)
        comprobar(not v.registro.isHidden(), "y lo vuelve a enseñar")
        # Ancho de sobra para las dos columnas, sea cual sea el reparto del panel de registro.
        v.resize(v.ANCHO_DOS_COLUMNAS + 120 + max(390, v.division.sizes()[1]), 900)
        QApplication.processEvents()
        contenido = v.area_parametros.widget()
        alturas = []
        for i in range(contenido.layout().count()):
            columna = contenido.layout().itemAt(i).layout()
            alturas.append(sum(columna.itemAt(j).widget().height() for j in range(columna.count())
                               if columna.itemAt(j).widget()))
        # Con «Avanzado» plegado (de fábrica) la derecha queda algo más corta: es lo
        # buscado, y desplegado vuelve a igualarse. Se tolera hasta un 15 %.
        comprobar(max(alturas) / min(alturas) < 1.15, f"columnas equilibradas ({alturas})")
        titulos = [[contenido.layout().itemAt(i).layout().itemAt(j).widget().title()
                    for j in range(contenido.layout().itemAt(i).layout().count())
                    if contenido.layout().itemAt(i).layout().itemAt(j).widget()]
                   for i in range(2)]
        comprobar(titulos[0] == ["PDF de entrada", "Diseño", "Estructura y extras"],
                  f"«Estructura y extras» va bajo «Diseño» ({titulos[0]})")
        comprobar(titulos[1] == ["Modelo", "Contenido", "Dónde se guarda"],
                  f"y «Contenido» tiene su sitio en la otra columna ({titulos[1]})")

        # b) Tiempo aproximado y restante.
        comprobar(v._aproximado(3) == "~5 s" and v._aproximado(40) == "~40 s"
                  and v._aproximado(120) == "~2 min" and v._aproximado(7200) == "~2 h 00 min",
                  "el tiempo aproximado se redondea")
        v._avance = None
        comprobar(v._restante(30) == "", "sin ningún paso hecho no se estima")
        v._avance = (0, 4)
        comprobar(v._restante(30) == "", "con 0 de 4 pasos tampoco")
        v._avance = (1, 4)
        comprobar(v._restante(60) == "~3 min", f"1 de 4 en 60 s → quedan ~3 min ({v._restante(60)})")
        v._avance = (4, 4)
        comprobar(v._restante(60) == "", "al terminar no queda nada")
        v._avance = (1, 4)
        v._t_inicio = time.monotonic() - 60
        v._poner_estado("Lote 1/4", "acento")
        comprobar("quedan ~" in v.estado.text(), "el estado enseña lo que queda mientras corre")
        v._parar_reloj()
        comprobar(v._avance is None, "y al parar el reloj se olvida")
        v._poner_estado("Listo", "exito")
        comprobar("quedan" not in v.estado.text(), "sin conversión en marcha no hay estimación")

        # c) Duración prevista con el historial.
        comprobar(v._duracion_prevista(10, "m") == "", "sin historial no se inventa nada")
        ahora = _dt.now().astimezone().isoformat()
        base = {"fecha": ahora, "pdf": "a.pdf", "paginas": 10, "diapositivas": 8, "modelo": "m",
                "modo": "texto", "plantilla": "", "salida": "", "entrada": 1, "salida_tokens": 1}
        with fichero.open("w", encoding="utf-8") as f:
            for seg, coste in ((60, 1.0), (100, 1.0), (80, 0.5)):
                f.write(_json.dumps({**base, "segundos": seg, "coste": coste}) + "\n")
        v._cache_historial = (-1.0, [])
        comprobar(v._duracion_prevista(20, "m") == "~3 min",
                  f"mediana de 6-10 s por página × 20 páginas ({v._duracion_prevista(20, 'm')})")
        comprobar(v._duracion_prevista(20, "otro") == "~3 min", "sin el mismo modelo usa todos")

        # d) Avisos de coste.
        comprobar(v._calcular_avisos(5.0) == [], "con los avisos a cero no avisa")
        comprobar(v._calcular_avisos(None) == [], "sin tarifa tampoco")
        ajustes.fijar("aviso_coste", 1.0)
        comprobar(len(v._calcular_avisos(0.5)) == 0, "por debajo del aviso, nada")
        avisos = v._calcular_avisos(1.5)
        comprobar(len(avisos) == 1 and "1,00 $" in avisos[0], f"por encima, avisa ({avisos})")
        ajustes.fijar("aviso_coste", 0.0)
        ajustes.fijar("aviso_coste_mes", 3.0)
        comprobar(v._calcular_avisos(0.4) == [], "el mes (2,50 $) más 0,40 $ no pasa de 3 $")
        avisos = v._calcular_avisos(1.0)
        comprobar(len(avisos) == 1 and "2,50 $" in avisos[0] and "3,00 $" in avisos[0],
                  f"el mes más la previsión sí ({avisos})")
        preguntas = []
        QMessageBox.question = staticmethod(
            lambda *a, **k: preguntas.append(a[2]) or QMessageBox.StandardButton.No
        )
        v._avisos_coste = []
        comprobar(v._confirmar_coste() and not preguntas, "sin avisos no pregunta")
        v._avisos_coste = avisos
        comprobar(not v._confirmar_coste() and len(preguntas) == 1, "con avisos pregunta y respeta el «No»")
        QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
        comprobar(v._confirmar_coste(), "y deja seguir con el «Sí»")
        QMessageBox.question = pregunta_original

        # e) Las preferencias guardan los avisos.
        from dialogos import DialogoPreferencias

        ajustes.fijar("aviso_coste", 2.5)
        d = DialogoPreferencias(v, ajustes, APP)
        comprobar(d.aviso_coste.value() == 2.5 and d.aviso_coste_mes.value() == 3.0,
                  "el diálogo lee los avisos")
        comprobar(d.aviso_coste.specialValueText() == "Sin aviso", "y el cero se lee «Sin aviso»")
        d.aviso_coste.setValue(4.25)
        d.guardar()
        comprobar(ajustes.obtener("aviso_coste") == 4.25, "y los guarda con decimales")

        # e bis) En macOS los botones y las etiquetas de Preferencias salían cortados: con una
        # letra grande, cada control debe medir lo que pide su texto y cada etiqueta, su ancho.
        import estilo
        from PySide6.QtWidgets import QComboBox, QLabel, QPushButton, QWidget

        grande = d.font()
        grande.setPointSize(grande.pointSize() + 4)
        d2 = DialogoPreferencias(v, ajustes, APP)
        d2.setFont(grande)
        for hijo in d2.findChildren(QWidget):
            hijo.setFont(grande)
        d2.show()
        estilo.sin_recortes(d2)
        QApplication.processEvents()
        cortados = [
            c.text() if isinstance(c, QPushButton) else "desplegable"
            for c in [*d2.findChildren(QPushButton), *d2.findChildren(QComboBox)]
            if c.minimumHeight() < c.fontMetrics().height() + 8
        ]
        comprobar(not cortados, f"botones y desplegables miden lo que pide su letra ({cortados[:3]})")
        estrechas = [
            e.text() for e in d2.findChildren(QLabel)
            if e.text() and not e.wordWrap() and len(e.text()) < 48 and e.minimumWidth() < e.sizeHint().width()
        ]
        comprobar(not estrechas, f"y las etiquetas no ceden su ancho ({estrechas[:3]})")
        d2.close()

        # f) Accesibilidad y atajos.
        for nombre in ("campo_pdf", "campo_carpeta", "spin_preguntas", "registro", "barra"):
            comprobar(bool(getattr(v, nombre).accessibleName()), f"{nombre} tiene nombre accesible")
        atajos = {a.text(): a.shortcut().toString() for a in v.findChildren(type(v.menuBar().actions()[0]))
                  if a.text() and a.shortcut().toString()}
        for texto, atajo in (("Limpiar el registro", "Ctrl+K"), ("Copiar el registro", "Ctrl+Shift+L"),
                             ("Mostrar el resultado en el Finder" if aj.ES_MAC else "Abrir la carpeta del resultado",
                              "Ctrl+Shift+J")):
            comprobar(atajos.get(texto) == atajo, f"«{texto}» → {atajo}")
        repetidos = [a for a in atajos.values() if list(atajos.values()).count(a) > 1]
        comprobar(not repetidos, f"ningún atajo repetido ({repetidos})")
        nativo = QKeySequence("Ctrl+R").toString(QKeySequence.SequenceFormat.NativeText)
        comprobar(nativo in v.boton_convertir.toolTip(), "el botón Convertir dice su atajo")
        comprobar(nativo != "" and "Cmd" not in v.boton_cancelar.toolTip(), "y Cancelar también")
        v.close()
    finally:
        QMessageBox.question = pregunta_original
        nucleo.ruta_historial = ruta_original
        for clave, valor in antes.items():
            ajustes.fijar(clave, valor)


def _revisar_dependencias_e_idioma() -> None:
    """requirements.lock (versiones fijadas) y la etiqueta de idioma visible."""
    print("\n25) Dependencias fijadas e idioma visible")
    import re as _re
    import tempfile

    import ajustes as aj
    import dependencias as dep
    from PySide6.QtWidgets import QApplication
    from ventana import Ventana

    # a) requirements.txt: todo con tope de versión mayor.
    lineas = [l.split("#", 1)[0].strip() for l in (APP / "requirements.txt").read_text().splitlines()]
    lineas = [l for l in lineas if l and not l.startswith("-")]
    comprobar(len(lineas) >= 6, f"requirements.txt tiene sus paquetes ({len(lineas)})")
    sin_tope = [l for l in lineas if "<" not in l]
    comprobar(not sin_tope, f"todos llevan tope de versión mayor ({sin_tope})")
    comprobar(dep.normalizar("PySide6_Essentials") == "pyside6-essentials", "los nombres se normalizan")
    pedidos = dep.nombres_pedidos()
    comprobar("anthropic" in pedidos and "python-pptx" in pedidos and "pyside6-essentials" in pedidos,
              f"se leen los nombres pedidos ({pedidos})")

    # b) El cierre trae lo directo y lo transitivo, con versiones reales.
    fijadas = dep.cierre(pedidos)
    comprobar(all(_re.fullmatch(r"\d[\w.+-]*", v) for v in fijadas.values()), "todas con versión")
    comprobar("anthropic" in fijadas and "python-pptx" in fijadas, "incluye las directas")
    comprobar("lxml" in fijadas, "y las que arrastran (lxml, de python-pptx)")
    comprobar("no-existe-xyz" not in dep.cierre(["no-existe-xyz"]), "lo no instalado se salta")

    # c) Ida y vuelta del fichero, y detección de diferencias.
    with tempfile.TemporaryDirectory() as carpeta:
        ruta = Path(carpeta) / "requirements.lock"
        ruta.write_text(dep.texto_del_bloqueo(pedidos), encoding="utf-8")
        leidas = dep.leer_bloqueo(ruta)
        comprobar(leidas["anthropic"] == fijadas["anthropic"], "el .lock se escribe y se lee igual")
        comprobar(dep.diferencias(ruta) == [], "el entorno coincide con su propio .lock")
        comprobar(dep.resumen(ruta).startswith("coinciden"), f"y lo dice ({dep.resumen(ruta)})")
        ruta.write_text("anthropic==0.0.1\npaquete-que-no-esta==9.9\n", encoding="utf-8")
        problemas = dep.diferencias(ruta)
        comprobar(len(problemas) == 2 and "0.0.1" in problemas[0] and "falta" in problemas[1],
                  f"detecta versión distinta y paquete que falta ({problemas})")
        comprobar(dep.resumen(ruta).startswith("DIFIEREN"), "y el resumen avisa")
        comprobar(dep.resumen(Path(carpeta) / "no-hay.lock").startswith("sin requirements.lock"),
                  "sin .lock no se queja")

    # d) Los scripts y el diagnóstico lo usan.
    construir = (APP / "construir_app.sh").read_text(encoding="utf-8")
    comprobar("requirements.lock" in construir and "pip install --quiet -r requirements.lock" in construir,
              "construir_app.sh instala desde el .lock si existe")
    comprobar("dependencias.py fijar" in construir, "y explica cómo fijarlas")
    comprobar("dependencias.py" in (APP / "ejecutar.sh").read_text(encoding="utf-8"),
              "ejecutar.sh --comprobar compara con el .lock")
    import diagnostico as diag

    comprobar("Dependencias: " in diag.texto_diagnostico("1"), "el diagnóstico las incluye")

    # e) La etiqueta de idioma, al momento.
    v = Ventana(aj.Ajustes(), APP)
    v.show()
    QApplication.processEvents()
    for escrito, esperado in (("Español", "es-ES"), ("fr", "fr-FR"), ("Francés (Canadá)", "fr-CA")):
        v.combo_idioma.setCurrentText(escrito)
        comprobar(esperado in v.etiqueta_idioma.text(), f"«{escrito}» → {esperado}")
    v.combo_idioma.setCurrentText("klingon")
    texto = v.etiqueta_idioma.text()
    comprobar("No reconozco «klingon»" in texto and "fr-FR" in texto, "un idioma raro se avisa al escribirlo")
    aviso = v.etiqueta_idioma.palette().color(v.etiqueta_idioma.foregroundRole())
    v.combo_idioma.setCurrentText("")
    comprobar("Sin idioma" in v.etiqueta_idioma.text(), "vacío también se explica")
    v.combo_idioma.setCurrentText("Español")
    comprobar("es-ES" in v.etiqueta_idioma.text(), "y se recupera al volver a uno conocido")
    comprobar(aviso != v.etiqueta_idioma.palette().color(v.etiqueta_idioma.foregroundRole()),
              "el aviso lleva otro color que el texto normal")
    # Lo que se lee es lo que escribirá el motor.
    comprobar(nucleo.etiqueta_de_idioma("Francés (Canadá)") == "fr-CA", "es la misma función del motor")
    v.close()


def _revisar_estructura_de_la_ventana() -> None:
    """`Ventana` troceada en mezclas: nada duplicado, nada sin dueño, ventana pequeña."""
    print("\n26) Estructura de la ventana")
    import ast

    carpeta = APP
    ficheros = sorted(carpeta.glob("ventana_*.py"))
    nombres = {f.stem for f in ficheros}
    comprobar(
        nombres >= {"ventana_formulario", "ventana_menus", "ventana_valores", "ventana_perfiles",
                    "ventana_acciones", "ventana_prevision", "ventana_conversion", "ventana_estado",
                    "ventana_comun"},
        f"están todas las mezclas ({sorted(nombres)})",
    )
    duenos: dict[str, list[str]] = {}
    for f in ficheros:
        if f.stem == "ventana_comun":
            continue
        for nodo in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(nodo, ast.ClassDef):
                for m in nodo.body:
                    if isinstance(m, ast.FunctionDef):
                        duenos.setdefault(m.name, []).append(f.stem)
    repetidos = {k: v for k, v in duenos.items() if len(v) > 1}
    comprobar(not repetidos, f"ningún método está en dos mezclas ({repetidos})")

    from ventana import Ventana

    propios = {m.name for nodo in ast.walk(ast.parse((carpeta / "ventana.py").read_text(encoding="utf-8")))
               if isinstance(nodo, ast.ClassDef) for m in nodo.body if isinstance(m, ast.FunctionDef)}
    tapados = propios & set(duenos)
    comprobar(not tapados, f"ventana.py no repite métodos de las mezclas ({tapados})")
    largo = len((carpeta / "ventana.py").read_text(encoding="utf-8").splitlines())
    comprobar(largo < 400, f"ventana.py sigue siendo pequeña ({largo} líneas)")
    for f in ficheros:
        n = len(f.read_text(encoding="utf-8").splitlines())
        comprobar(n < 900, f"{f.name} no pasa de 900 líneas ({n})")
    for nombre in duenos:
        comprobar(hasattr(Ventana, nombre), f"Ventana tiene «{nombre}»") if nombre in (
            "convertir", "cancelar", "copiar_diagnostico", "_peticion_base", "_poner_estado",
            "_actualizar_prevision", "recargar_perfiles", "_crear_menus", "_grupo_entrada") else None


def _revisar_diagnostico() -> None:
    """«Ayuda ▸ Copiar diagnóstico»: versiones, sistema y registro, sin claves."""
    print("\n23) Copiar diagnóstico")
    import ajustes as aj
    import diagnostico as diag
    from PySide6.QtWidgets import QApplication
    from ventana import Ventana

    texto = diag.texto_diagnostico("9.9.9", "línea uno\nclave sk-ant-api03-ABCDEFGH12345678 fin", "8.8.8")
    comprobar("App: 9.9.9 · motor 8.8.8" in texto, "dice la versión de la app y la del motor")
    comprobar("Python: 3" in texto and "Sistema:" in texto, "dice Python y el sistema")
    comprobar("python-pptx: " in texto and "PySide6: " in texto, "lista los paquetes")
    comprobar("Notas del orador: funcionan" in texto, "comprueba que las notas funcionan")
    comprobar("línea uno" in texto, "incluye el registro")
    comprobar("ABCDEFGH" not in texto and "sk-…(tachada)" in texto, "tacha las claves de API")
    comprobar(str(Path.home()) not in texto or str(Path.home()) == "/", "no reparte la carpeta personal")
    comprobar("(vacío)" in diag.texto_diagnostico("1"), "sin registro lo dice")
    comprobar(diag.entorno_breve().startswith("Python 3"), "la línea breve para el registro sigue ahí")

    # Si las notas fallan, el diagnóstico lo dice en vez de romperse.
    import pptx
    original = pptx.Presentation
    pptx.Presentation = lambda *a, **k: (_ for _ in ()).throw(KeyError("notesMaster.xml"))
    try:
        comprobar("Notas del orador: FALLA (KeyError" in diag.texto_diagnostico("1"),
                  "si las notas fallan, lo cuenta")
    finally:
        pptx.Presentation = original

    v = Ventana(aj.Ajustes(), APP)
    v.registro.setPlainText("Inicio: hoy")
    acciones = [a.text() for m in v.menuBar().findChildren(type(v.menuBar().addMenu("x")))
                for a in m.actions()]
    comprobar("Copiar diagnóstico" in acciones, "está en el menú Ayuda")
    v.copiar_diagnostico()
    pegado = QApplication.clipboard().text()
    comprobar(pegado.startswith("Diagnóstico de PDF2PPTXMulti") and "Inicio: hoy" in pegado,
              "al usarlo, el portapapeles lleva el diagnóstico con el registro")
    v.close()


def _revisar_ayuda_y_carpetas() -> None:
    """Los manuales, las carpetas de una app empaquetada y el respaldo de pptx."""
    print("\n22) Ayuda, carpetas y plantillas de python-pptx")
    import ajustes as aj
    import re

    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import QApplication, QMessageBox
    from ventana import Ventana

    # a) Sin empaquetar, las dos carpetas son la del programa.
    comprobar((aj.carpeta_de_recursos() / "main.py").is_file(),
              f"los recursos salen de la carpeta del programa ({aj.carpeta_de_recursos().name})")
    comprobar((aj.carpeta_junto_a_la_app() / "main.py").is_file(),
              "y el .env se busca ahí mismo")

    # b) Los manuales que abre el menú Ayuda existen y van dentro de la app.
    for manual in ("MANUAL.md", "MANUAL_VSCODE.md"):
        comprobar((APP / manual).is_file(), f"{manual} está donde el menú lo busca")
    guion_construir = (APP / "construir_app.sh").read_text(encoding="utf-8")
    for manual in ("MANUAL.md", "MANUAL_VSCODE.md"):
        comprobar(f'"{manual}:."' in guion_construir,
                  f"y se empaqueta dentro del .app ({manual})")
    comprobar("pptx/templates" in guion_construir,
              "las plantillas de python-pptx van con destino explícito")
    comprobar('"motor/plantillas_pptx:motor/plantillas_pptx"' in guion_construir,
              "y la copia de respaldo viaja con el motor")
    comprobar((APP / "motor" / "plantillas_pptx" / "notesMaster.xml").is_file(),
              "que está donde el motor la busca")

    # Lo que se mete en la app se declara en un sitio y se comprueba dos veces:
    # antes de construir (que el origen exista) y después (que haya llegado).
    comprobar("DATOS=(" in guion_construir, "los datos a empaquetar van en una lista")
    comprobar("No encuentro «${ORIGEN}»" in guion_construir,
              "y se avisa si falta el origen antes de construir")
    comprobar("ESENCIALES=(" in guion_construir and "NO está dentro de la app" in guion_construir,
              "y se comprueba el paquete ya construido")
    comprobar("La app está incompleta" in guion_construir,
              "fallando en vez de dar por buena una app a medias")
    # Un «#» dentro del array de argumentos puede no ser un comentario según la
    # versión de bash, y acabaría como argumento de pyinstaller.
    dentro, comentadas = False, []
    for linea in guion_construir.splitlines():
        if linea.startswith(("ARGS=(", "ARGS+=(", "DATOS=(", "ESENCIALES=(")):
            dentro = not linea.rstrip().endswith(")")
            continue
        if dentro:
            if linea.strip().startswith("#"):
                comentadas.append(linea.strip()[:40])
            if linea.rstrip().endswith(")"):
                dentro = False
    comprobar(not comentadas,
              f"sin comentarios dentro de los arrays de argumentos ({comentadas})")
    # Para llevarla a otro Mac: ditto, no zip (un .app lleva enlaces simbólicos).
    comprobar("ditto -c -k" in guion_construir, "el paquete para otro Mac se hace con ditto")
    comprobar("IDENTIDAD_FIRMA" in guion_construir, "y admite firma de desarrollador")
    comprobar("notarytool" in guion_construir, "y notarización")
    comprobar("com.apple.quarantine" in guion_construir,
              "y explica la cuarentena si no se notariza")

    # Las plantillas del usuario viajan dentro de la app: en otro Mac su
    # carpeta no existe y solo queda la que va empaquetada.
    comprobar('"$PREPARADAS:motor/plantillas"' in guion_construir,
              "se empaqueta la carpeta preparada, no solo las incorporadas")
    comprobar("carpeta_plantillas" in guion_construir,
              "que se arma con las plantillas del usuario")
    comprobar("perfiles" in guion_construir, "y con sus perfiles")

    # La versión: se enseña al empezar cada conversión, para saber de un
    # vistazo qué build se está ejecutando.
    import ventana as mod_ventana

    comprobar(mod_ventana.VERSION == nucleo.VERSION,
              f"la app y el motor dicen la misma versión ({mod_ventana.VERSION} / {nucleo.VERSION})")
    trabajo = (APP / "trabajador.py").read_text(encoding="utf-8")
    comprobar("PDF2PPTXMulti {nucleo.VERSION}" in trabajo,
              "y se escribe en el registro al convertir")

    # c) `_abrir_doc`, el de verdad: se intercepta lo que abre el sistema y el
    #    cuadro de aviso (que sin pantalla dejaría la prueba colgada).
    ajustes = aj.Ajustes()
    ajustes.restablecer()
    v = Ventana(ajustes, APP)
    avisos: list[str] = []
    abiertos: list[str] = []
    original_aviso = QMessageBox.information
    original_abrir = QDesktopServices.openUrl
    try:
        QMessageBox.information = staticmethod(lambda *a, **k: avisos.append(a[-1]))
        QDesktopServices.openUrl = staticmethod(lambda url: abiertos.append(url.toLocalFile()))
        v._abrir_doc("MANUAL.md")
        comprobar(not avisos, f"el manual se abre sin protestar ({avisos})")
        visor = v.visor_ayuda
        comprobar(visor.isVisible() and visor.ruta.name == "MANUAL.md" and not abiertos,
                  f"en la ventana de ayuda, sin visor externo ({abiertos})")
        comprobar(visor.indice.topLevelItemCount() > 10, "con su índice")
        visor.indice.setMaximumWidth(200)
        QApplication.processEvents()
        arbol = visor.indice
        altos = [arbol.visualItemRect(arbol.topLevelItem(i)).height()
                 for i in range(arbol.topLevelItemCount())]
        comprobar(max(altos) > arbol.fontMetrics().height() * 1.8,
                  f"y los títulos largos ocupan dos líneas, no salen cortados ({max(altos)})")
        visor.indice.setMaximumWidth(16_777_215)
        QApplication.processEvents()
        comprobar(visor.texto.verticalScrollBar().value() == 0, "abierto por el principio")
        enlaces = re.findall(r"\]\(#([^)]+)\)", (APP / "MANUAL.md").read_text(encoding="utf-8"))
        rotos = [e for e in enlaces if e not in visor.anclas]
        comprobar(enlaces and not rotos, f"los enlaces del índice del manual tienen destino ({rotos})")
        visor.seguir(QUrl("#14-atajos-de-teclado"))
        QApplication.processEvents()
        comprobar(visor.texto.verticalScrollBar().value() > 0, "y saltan a su apartado")
        visor.volver()
        comprobar(visor.texto.verticalScrollBar().value() == 0, "«Atrás» devuelve donde estabas")
        visor.seguir(QUrl("MANUAL_VSCODE.md"))
        comprobar(visor.ruta.name == "MANUAL_VSCODE.md", "un enlace a otro manual lo abre")
        visor.seguir(QUrl("../cli/NO_ESTA.md"))
        comprobar("no va incluido" in visor.aviso.text(), "si no está, lo dice")
        visor.buscador.setText("PyInstaller")
        comprobar(visor.buscar() and visor.texto.textCursor().hasSelection(), "la búsqueda encuentra")
        visor.buscador.setText("zzz-no-existe")
        comprobar(not visor.buscar() and visor.aviso.text(), "y avisa cuando no")
        visor.seguir(QUrl("https://pyinstaller.org"))
        comprobar(len(abiertos) == 1, "las webs sí van al navegador")
        visor.close()
        v._abrir_doc("NO_EXISTE.md")
        comprobar(len(avisos) == 1, "y de uno que no existe, avisa")
        comprobar("construir_app.sh" in avisos[0], "diciendo cómo arreglarlo")
    finally:
        QMessageBox.information = original_aviso
        QDesktopServices.openUrl = original_abrir
    v.close()

    # d) Con python-pptx bien instalado no hay nada que parchear.
    comprobar(nucleo.instalar_respaldo_pptx(), "con las plantillas en su sitio, el respaldo se instala igual (es inocuo)")
    comprobar(nucleo._carpeta_de_plantillas_pptx() is not None, "y las encuentra")


_revisar_textos_y_perfiles()
def _revisar_carpetas_opcionales() -> None:
    """De fábrica no hay carpetas: plantillas de la app y salidas junto al PDF."""
    print("\n23) Carpetas opcionales, galeria y caché")
    import shutil as _shutil

    import ajustes as aj
    from editor_plantilla import DialogoEditorPlantilla
    from ventana import Ventana

    # a) Recién instalada, ninguna de las dos carpetas está puesta.
    ajustes = aj.Ajustes()
    ajustes.restablecer()
    comprobar(ajustes.obtener("carpeta_plantillas") == "", "de fábrica, sin carpeta de plantillas")
    comprobar(ajustes.obtener("carpeta_salidas") == "", "ni de salidas")
    comprobar(ajustes.carpeta("carpeta_salidas") is None, "y carpeta() lo dice con None")

    anterior_p, anterior_s = nucleo.DIR_PLANTILLAS, nucleo.DIR_SALIDAS
    try:
        nucleo.DIR_PLANTILLAS = None
        nucleo.DIR_SALIDAS = None

        # b) Sin carpeta propia se ven las plantillas que trae el programa.
        carpetas = nucleo.carpetas_plantillas()
        comprobar(carpetas == [nucleo.DIR_PLANTILLAS_LOCAL],
                  f"solo la carpeta de la app ({[c.name for c in carpetas]})")
        nombres = nucleo.plantillas_disponibles()
        comprobar("clasica" in nombres and len(nombres) >= 5,
                  f"y están todas las suyas ({len(nombres)})")

        # c) Sin carpeta de salidas, la presentación va junto a su PDF.
        pdf = RAIZ_PRUEBAS / "entradas" / "apunte.pdf"
        destino = nucleo.resolver_salida(None, pdf.with_suffix(".pptx"))
        comprobar(destino.parent == pdf.parent,
                  f"la presentación se guarda junto al PDF ({destino.parent.name})")
        comprobar(destino.name == "apunte.pptx", f"con su nombre ({destino.name})")
        # Una ruta con carpeta sigue mandando.
        a_mano = nucleo.resolver_salida(SALIDAS / "x.pptx", pdf.with_suffix(".pptx"))
        comprobar(a_mano.parent == SALIDAS, "y una carpeta indicada a mano se respeta")

        # d) Con carpeta propia se ven las dos, y la suya manda.
        propia = SALIDAS / "plantillas-propias"
        if propia.exists():
            _shutil.rmtree(propia)
        propia.mkdir(parents=True)
        (propia / "mi-estilo.json").write_text('{"nombre": "mi-estilo"}', encoding="utf-8")
        nucleo.DIR_PLANTILLAS = propia
        nombres2 = nucleo.plantillas_disponibles()
        comprobar("mi-estilo" in nombres2, "con carpeta propia, se ve la tuya")
        comprobar("clasica" in nombres2, "y siguen las de la app")

        # e) El historial y la caché no se escriben dentro de la app.
        nucleo.DIR_PLANTILLAS = None
        datos = nucleo.carpeta_de_datos()
        comprobar(nucleo.ruta_historial().parent == datos,
                  f"el historial va a la carpeta de datos ({nucleo.ruta_historial().parent.name})")
        # Arriba se sustituye `carpeta_cache` para que las pruebas no escriban
        # fuera de lo suyo: aquí se recupera la de verdad un momento.
        falsa, nucleo.carpeta_cache = nucleo.carpeta_cache, _CARPETA_CACHE_REAL
        try:
            comprobar(nucleo.carpeta_cache().parent == datos, "y la caché también")
        finally:
            nucleo.carpeta_cache = falsa
        comprobar(nucleo.ruta_historial().parent != nucleo.DIR_PLANTILLAS_LOCAL,
                  "nunca dentro de la app, que va firmada y es de solo lectura")

        # f) Sin carpeta propia no se pueden guardar plantillas nuevas.
        destino_p, titulo, explicacion = DialogoEditorPlantilla.comprobar_nombre("mi-plantilla")
        comprobar(destino_p is None and "carpeta" in titulo.lower(),
                  f"sin carpeta, no se guarda y se dice por qué ({titulo})")
        comprobar("Preferencias" in explicacion, "diciendo dónde elegirla")
        # Y una incorporada no se pisa ni con carpeta puesta.
        nucleo.DIR_PLANTILLAS = propia
        destino_p, titulo, _ = DialogoEditorPlantilla.comprobar_nombre("clasica")
        comprobar(destino_p is None and "con el programa" in titulo,
                  f"una incorporada no se pisa ni con carpeta propia ({titulo})")
    finally:
        nucleo.DIR_PLANTILLAS, nucleo.DIR_SALIDAS = anterior_p, anterior_s

    # g) La ventana enseña el hueco en vez de una ruta inventada.
    v = Ventana(aj.Ajustes(), APP)
    comprobar(v.campo_carpeta.text() == "", "la ventana arranca sin carpeta de salidas")
    comprobar("PDF" in v.campo_carpeta.placeholderText(),
              f"y lo explica ({v.campo_carpeta.placeholderText()})")
    v.close()

    # h) «Lote» con mayúscula allí donde se lee, y los avisos de la caché.
    v2 = Ventana(aj.Ajustes(), APP)
    v2.cargar_pdf(RAIZ_PRUEBAS / "entradas" / "apunte.pdf")
    v2._actualizar_prevision()
    comprobar("lote(s)" in v2.prevision.text(),
              f"la previsión dice «lote(s)» en minúscula ({v2.prevision.text()[:60]})")
    comprobar("Lote(s)" not in v2.prevision.text(), "y no con mayúscula")
    v2._al_paso("lote 1/3 (págs. 1-7)", 1, 5)
    comprobar(v2.barra.format().endswith("Lote 1/3 (págs. 1-7)"),
              f"la barra de progreso dice «Lote 1/3» ({v2.barra.format()})")
    comprobar(v2.statusBar().currentMessage() == "Lote 1/3 (págs. 1-7)",
              f"y la barra inferior también dice «Lote» ({v2.statusBar().currentMessage()})")
    comprobar("Modo «" in v2.prevision.text() and "modo «" not in v2.prevision.text(),
              f"la previsión dice «Modo» con mayúscula ({v2.prevision.text()[:70]})")
    comprobar([v2._tiempo(x) for x in (5, 65, 3725)] == ["5 s", "1 min 05 s", "1 h 02 min"],
              "el tiempo se escribe como «5 s», «1 min 05 s», «1 h 02 min»")
    import time as _t
    v2._t_inicio = _t.monotonic() - 65
    v2._poner_estado("Lote 1/2", "acento")
    comprobar("Lote 1/2 · 1 min 0" in v2.estado.text(),
              f"mientras convierte, el estado suma el tiempo transcurrido ({v2.estado.text()[-40:]})")
    comprobar(v2._parar_reloj().startswith("1 min"), "y al parar devuelve el total")
    v2._poner_estado("Listo", "exito")
    comprobar("min" not in v2.estado.text(), "sin conversión en marcha no hay reloj")
    # Con repaso del guion: el tiempo de las consultas se conserva y el de
    # revisar no cuenta.
    v2._acumulado = 0.0
    v2._t_inicio = _t.monotonic() - 30
    v2._pausar_reloj()
    comprobar(29 <= v2._acumulado <= 32 and v2._t_inicio is None,
              f"al pausar se guarda lo de las consultas ({v2._acumulado:.0f} s)")
    v2._poner_estado("Guion listo", "acento")
    comprobar(" s" not in v2.estado.text().split("Guion listo")[-1],
              "y durante el repaso el estado no suma tiempo")
    v2._t_inicio = _t.monotonic() - 12  # el montaje posterior
    comprobar(v2._parar_reloj() == "42 s", "el total suma consultas y montaje (42 s)")
    comprobar(v2._acumulado == 0.0, "y el reloj queda a cero")
    import trabajador as _tr
    pet = _tr.Peticion()
    comprobar(pet.segundos_previos == 0.0, "la petición lleva «segundos_previos»")
    trab = _tr.Trabajador(pet)
    trab._inicio = _t.monotonic() - 5
    pet.segundos_previos = 30
    comprobar(34 <= trab._segundos() <= 36,
              f"el historial recibe consultas + montaje ({trab._segundos():.0f} s)")
    comprobar("python-pptx" in _tr.Trabajador._entorno() and "Python 3" in _tr.Trabajador._entorno(),
              f"el registro dice con qué corre ({_tr.Trabajador._entorno()})")
    v2._marcar("Fin", "1 min 05 s")
    comprobar(v2.registro.toPlainText().strip().splitlines()[-1].endswith("Tiempo total: 1 min 05 s"),
              "el «Fin» del registro lleva el tiempo total")
    v2._marcar("Inicio")
    import re as _re
    ultima = v2.registro.toPlainText().strip().splitlines()[-1]
    comprobar(bool(_re.match(r"Inicio: \d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}$", ultima)),
              f"el registro marca el inicio con fecha y hora ({ultima})")
    v2.close()


def _revisar_ranuras_en_hilo_principal() -> None:
    """Lo que emite el hilo de trabajo se ejecuta en el hilo principal (no toca widgets desde fuera)."""
    import threading

    from PySide6.QtCore import QObject, QThread, Signal

    from ventana_comun import en_hilo_principal

    print("\n27) Las señales del hilo de trabajo llegan al hilo principal")

    class Emisor(QObject):
        senal = Signal(str)

        def emitir(self) -> None:
            self.senal.emit("hola")

    hilos: list[object] = []
    recibido: list[str] = []

    def al_recibir(texto: str) -> None:
        hilos.append(threading.current_thread())
        recibido.append(texto)

    hilo = QThread()
    emisor = Emisor()
    emisor.moveToThread(hilo)
    en_hilo_principal(emisor.senal, al_recibir)
    hilo.started.connect(emisor.emitir)
    hilo.start()
    limite = time.time() + 5
    while not recibido and time.time() < limite:
        QApplication.processEvents()
        time.sleep(0.01)
    hilo.quit()
    hilo.wait()
    comprobar(recibido == ["hola"], "la señal llega")
    comprobar(bool(hilos) and hilos[0] is threading.main_thread(), "y se atiende en el hilo principal")


def _revisar_avisos_avanzado_y_notificacion() -> None:
    """Tarjeta de avisos, sección «Avanzado» plegable y aviso de fin con la ventana detrás."""
    import logging

    from PySide6.QtWidgets import QApplication

    import trabajador as _tr

    print("\n28) Tarjeta de avisos, «Avanzado» plegable y notificación")

    # a) El motor avisa línea a línea; se agrupan por «⚠ título» y sus sangrías.
    r = _tr.RecogeAvisos()
    for nivel, linea in (
        (logging.INFO, "→ lote 1/1"),
        (logging.WARNING, "⚠ 2 de 11 páginas no han dado ninguna diapositiva: 2, 11"),
        (logging.WARNING, "  Si llevan contenido, sube --max-diapositivas."),
        (logging.INFO, "   28 diapositiva(s)"),
        (logging.WARNING, "   Esto ya no es detalle del anterior"),
        (logging.WARNING, "⚠ 3 diapositiva(s) con cifras que no están en su página:"),
        (logging.WARNING, "   4. Definición"),
        (logging.WARNING, "      «61131» no aparece en el PDF"),
        (logging.WARNING, ""),
    ):
        r.anotar(nivel, linea)
    comprobar(len(r.avisos) == 3, f"tres avisos agrupados ({len(r.avisos)})")
    comprobar(r.avisos[0]["detalles"] == ["Si llevan contenido, sube --max-diapositivas."],
              "el detalle con sangría cuelga de su aviso")
    comprobar(r.avisos[1]["titulo"] == "Esto ya no es detalle del anterior" and not r.avisos[1]["detalles"],
              "una línea tras otra de información abre aviso nuevo")
    comprobar(r.avisos[2]["detalles"] == ["4. Definición", "   «61131» no aparece en el PDF"],
              f"la sangría de segundo nivel se conserva ({r.avisos[2]['detalles']})")

    import tempfile

    import ajustes as aj_
    from ventana import Ventana

    ajustes = aj_.Ajustes()
    ajustes.restablecer()
    v = Ventana(ajustes, Path(tempfile.mkdtemp()))
    v.resize(1400, 900)
    v.show()
    QApplication.processEvents()

    # b) Avanzado: plegado de fábrica, con sus valores resumidos, y recuerda cómo se dejó.
    comprobar(not v.boton_avanzado.isChecked(), "«Avanzado» arranca plegado")
    comprobar(not v.spin_tokens.isVisible() and not v.combo_effort.isVisible(), "y sus campos no se ven")
    comprobar(v.combo_modelo.isVisible() and v.combo_modo.isVisible(), "pero modelo y lectura sí")
    comprobar("tokens" in v.resumen_avanzado.text() and v.resumen_avanzado.isVisible(),
              f"plegado, resume sus valores ({v.resumen_avanzado.text()})")
    v.boton_avanzado.click()
    QApplication.processEvents()
    comprobar(v.spin_tokens.isVisible() and v.spin_lote.isVisible() and v.spin_diapositivas.isVisible(),
              "al desplegar se ven los campos")
    comprobar(not v.resumen_avanzado.isVisible(), "y el resumen se esconde")
    v._guardar_valores()
    comprobar(bool(v.ajustes.obtener("avanzado_abierto")), "queda guardado desplegado")
    v.close()
    v2 = Ventana(v.ajustes, Path(tempfile.mkdtemp()))
    v2.show()
    QApplication.processEvents()
    comprobar(v2.boton_avanzado.isChecked() and v2.spin_tokens.isVisible(), "y se recuerda al reabrir")

    # c) La tarjeta al terminar.
    comprobar(not v2.tarjeta.isVisible(), "sin conversión no hay tarjeta")
    avisadas: list[tuple[str, str]] = []
    v2._mostrar_notificacion = lambda t, m: avisadas.append((t, m))  # type: ignore[method-assign]
    v2.isActiveWindow = lambda: False  # type: ignore[method-assign]
    v2._avisos_conversion = []
    v2._al_terminar({
        "tarea": "convertir", "salida": Path("/tmp/x.pptx"), "diapositivas": 38,
        "plantilla": "umh-azul", "uso": "5 llamadas", "coste": "Coste aproximado 0,01 $ · tarifa de 3-12-2026",
        "figuras": 5, "figuras_svg": 4, "segundos": 61,
        "avisos": r.avisos,
    })
    QApplication.processEvents()
    comprobar(v2.tarjeta.isVisible(), "al terminar aparece la tarjeta")
    resumen = v2.tarjeta_resumen.text()
    comprobar("38 diapositivas" in resumen and "5 figuras (4 con SVG)" in resumen and "0,01 $" in resumen,
              "con diapositivas, figuras, SVG y coste")
    comprobar(v2.boton_avisos.text() == "Ver 3 avisos" and not v2.lista_avisos.isVisible(),
              f"los avisos están a un clic ({v2.boton_avisos.text()})")
    v2.boton_avisos.click()
    QApplication.processEvents()
    comprobar(v2.lista_avisos.isVisible() and "Definición" in v2.lista_avisos.toPlainText(),
              "al pulsar se leen")
    v2.copiar_avisos()
    comprobar("61131" in QApplication.clipboard().text(), "y se pueden copiar")
    comprobar(avisadas and avisadas[0][0] == "Presentación lista",
              f"con la ventana detrás se avisa del fin ({avisadas})")

    # d) La repetición de avisos entre tareas no los duplica; sin avisos no hay botón.
    v2._acumular_avisos(r.avisos)
    comprobar(len(v2._avisos_conversion) == 3, "los mismos avisos de otra tarea no se repiten")
    v2._avisos_conversion = []
    v2._mostrar_tarjeta({"diapositivas": 3}, "5 s")
    comprobar(not v2.fila_avisos.isVisible(), "sin avisos no se ofrece verlos")

    # e) La notificación respeta la ventana al frente y el ajuste.
    avisadas.clear()
    v2.isActiveWindow = lambda: True  # type: ignore[method-assign]
    v2._notificar("x", "y")
    comprobar(not avisadas, "con la ventana al frente no se avisa")
    v2.isActiveWindow = lambda: False  # type: ignore[method-assign]
    v2.ajustes.fijar("avisar_al_terminar", False)
    v2._notificar("x", "y")
    comprobar(not avisadas, "con el ajuste apagado tampoco")
    v2.ajustes.fijar("avisar_al_terminar", True)
    v2._notificar("x", "y")
    comprobar(len(avisadas) == 1, "y con todo a favor, sí")
    v2.close()


def _revisar_ficha_contenido_perfiles_letra() -> None:
    """Cuadros de texto de varias líneas, perfiles con opciones, tope de coste y tamaño de letra."""
    import tempfile

    from PySide6.QtWidgets import QApplication, QLabel, QPlainTextEdit

    import ajustes as aj_
    from campo_texto import CampoTexto
    from dialogos import DialogoPreferencias
    from ventana import Ventana

    print("\n30) Ficha Contenido, perfiles completos, tope de coste y letra")
    ajustes = aj_.Ajustes()
    ajustes.restablecer()
    v = Ventana(ajustes, Path(tempfile.mkdtemp()))
    v.resize(*v._tamano_preferido())
    v.show()
    QApplication.processEvents()

    # a) Público, tono e instrucciones: varias líneas, ajuste de línea y barra propia.
    for nombre in ("campo_publico", "campo_tono", "campo_instrucciones"):
        campo = getattr(v, nombre)
        comprobar(isinstance(campo, CampoTexto) and isinstance(campo, QPlainTextEdit),
                  f"{nombre} es un cuadro de varias líneas")
    comprobar(v.campo_publico.lineWrapMode() == QPlainTextEdit.LineWrapMode.WidgetWidth,
              "el texto se ajusta al ancho, no se desplaza en una sola línea")
    altura_linea = v.campo_publico.fontMetrics().lineSpacing()
    comprobar(v.campo_publico.height() >= altura_linea * 2 and v.campo_instrucciones.height() >= altura_linea * 5,
              f"con sitio para varias líneas ({v.campo_publico.height()} y {v.campo_instrucciones.height()} px)")
    v.campo_instrucciones.setPlainText("\n".join(f"Instrucción número {i}" for i in range(40)))
    QApplication.processEvents()
    comprobar(v.campo_instrucciones.verticalScrollBar().maximum() > 0,
              "si el texto no cabe, sale su barra de desplazamiento")
    v.campo_publico.setText("alumnado\n  de primero")
    comprobar(v.campo_publico.text() == "alumnado de primero", "el público se lee en una sola línea lógica")
    etiquetas = [e.text() for e in v.findChildren(QLabel)]
    comprobar("Instrucciones adicionales:" in etiquetas and not any(e.startswith("Encargo") for e in etiquetas),
              "«Encargo» ahora es «Instrucciones adicionales»")

    # b) El perfil guarda también plantilla, figuras, repaso y extras.
    v.casilla_figuras.setChecked(True)
    v.casilla_svg.setChecked(True)
    v.casilla_repaso.setChecked(True)
    v.casilla_guion_clase.setChecked(True)
    v.casilla_cierre.setChecked(False)
    opciones = v._opciones_de_perfil()
    comprobar(opciones["figuras"] is True and opciones["repaso"] is True and opciones["cierre"] is False
              and opciones["guion_clase"] is True and "plantilla" in opciones, "recoge las opciones del formulario")
    perfil = nucleo.Perfil(nombre="prueba-completo", publico="x", opciones=opciones)
    recuperado = nucleo.Perfil.desde_json(perfil.a_json(), "prueba-completo")
    comprobar(recuperado.opciones == opciones, "van y vuelven por el JSON del perfil sin perder nada")
    comprobar("opciones" not in nucleo.Perfil(nombre="a", publico="x").a_json(),
              "un perfil sin opciones se guarda como antes")
    v.casilla_figuras.setChecked(False)
    v.casilla_repaso.setChecked(False)
    v.casilla_guion_clase.setChecked(False)
    v.casilla_cierre.setChecked(True)
    faltante = v._aplicar_opciones_de_perfil(recuperado.opciones)
    comprobar(v.casilla_figuras.isChecked() and v.casilla_repaso.isChecked()
              and v.casilla_guion_clase.isChecked() and not v.casilla_cierre.isChecked() and not faltante,
              "al aplicar el perfil el formulario vuelve a como estaba")
    antes = v.casilla_notas.isChecked()
    v._aplicar_opciones_de_perfil({})
    comprobar(v.casilla_notas.isChecked() == antes, "un perfil antiguo, sin opciones, no toca nada")
    comprobar(v._aplicar_opciones_de_perfil({"plantilla": "no-existe-esta"}) == "no-existe-esta",
              "si la plantilla del perfil ya no existe, lo dice")

    # c) El tope de coste viaja hasta el motor y aparece en la orden equivalente.
    ajustes.fijar("tope_coste", 1.5)
    comprobar(v._peticion_base().tope_coste == 1.5, "el tope de Preferencias llega a la petición")
    comprobar("--tope-coste 1.5" in v._orden_equivalente(), "y a la orden de terminal equivalente")
    ajustes.fijar("tope_coste", 0.0)
    comprobar("--tope-coste" not in v._orden_equivalente(), "sin tope no sale nada")
    v.campo_instrucciones.setPlainText('Di "hola"\ny $HOME')
    comprobar('\\"hola\\"' in v._orden_equivalente() and "\\$HOME" in v._orden_equivalente(),
              "los textos con comillas o $ no rompen la orden de terminal")

    v._t_inicio = time.monotonic()
    v._al_parar_por_coste("Parada por el tope de coste: llevas 2,00 $ y el tope es de 1,50 $.")
    comprobar("Parada por el tope de coste" in v.registro.toPlainText()
              and "Cancelado. No se ha escrito" not in v.registro.toPlainText(),
              "la parada por el tope se cuenta como tal, no como una cancelación")

    # d) Preferencias: tope y tamaños de letra se guardan y se aplican.
    dialogo = DialogoPreferencias(v, ajustes, APP)
    dialogo.tope_coste.setValue(2.0)
    dialogo.letra_registro.setValue(14)
    dialogo.letra_formulario.setValue(15)
    dialogo.guardar()
    comprobar(float(ajustes.obtener("tope_coste")) == 2.0, "Preferencias guarda el tope de coste")
    v.aplicar_letras()
    comprobar(v.registro.font().pointSize() == 14, f"letra del registro ({v.registro.font().pointSize()} pt)")
    comprobar(v.area_parametros.widget().font().pointSize() == 15,
              f"letra del formulario ({v.area_parametros.widget().font().pointSize()} pt)")
    ajustes.fijar("letra_formulario", 0)
    v.aplicar_letras()
    comprobar(v.area_parametros.widget().font().pointSize() == QApplication.font().pointSize(),
              "con 0 vuelve la letra del sistema")
    ajustes.restablecer()
    v.close()


def _revisar_visor_de_diapositivas() -> None:
    """Test 32: el visor de miniaturas dibuja el guion con la plantilla."""
    print("\n32. Ver el resultado sin salir de la app")
    from PySide6.QtGui import QImage
    from vista_resultado import DialogoDiapositivas
    from ventana import Ventana
    import ajustes as aj
    from vista_plantilla import VistaPlantilla

    guion = nucleo.Guion(
        titulo="Prueba",
        diapositivas=[
            nucleo.Diapositiva(
                titulo="Primera", subtitulo="Con subtítulo", seccion="Bloque A", remate="Idea de cierre",
                puntos=[nucleo.Punto("Uno"), nucleo.Punto("Dos", nivel=1)], notas="Nota larga", pagina=3,
            ),
            nucleo.Diapositiva(titulo="Segunda " + "muy larga " * 20, avisos=["Cifra sin respaldo"]),
        ],
    )
    plantilla = nucleo.Plantilla()
    vista = VistaPlantilla(alto=120)
    vista.resize(300, 120)
    vista.mostrar(plantilla, guion.diapositivas[0], 1)
    imagen = QImage(300, 120, QImage.Format.Format_ARGB32)
    imagen.fill(0)
    vista.render(imagen)
    comprobar(not imagen.isNull(), "la miniatura con contenido real se dibuja sin fallar")

    dialogo = DialogoDiapositivas(None, guion, plantilla, "prueba.pptx")
    comprobar(len(dialogo.miniaturas) == 2, "una miniatura por diapositiva")
    ocupa = {m.height() for m in dialogo.miniaturas}
    comprobar(len(ocupa) == 1 and min(ocupa) > 130, f"las miniaturas tienen alto propio y no se encogen ({ocupa})")
    dialogo.elegir(1)
    comprobar("Cifra sin respaldo" in dialogo.notas.toPlainText(), "al elegir una se ven sus avisos")
    dialogo.elegir(0)
    comprobar("Nota larga" in dialogo.notas.toPlainText() and "Página del PDF: 3" in dialogo.notas.toPlainText(),
              "y sus notas y su página")
    dialogo.close()

    v = Ventana(aj.Ajustes(), APP)
    comprobar(not v.boton_diapositivas.isEnabled(), "el botón empieza desactivado")
    v.vista_resultado = (guion, plantilla)
    v.boton_diapositivas.setEnabled(True)
    comprobar(hasattr(v, "ver_diapositivas"), "la ventana sabe abrir el visor")
    v.close()


def _revisar_diapositivas_con_libreoffice() -> None:
    """Test 32 bis: en Linux con LibreOffice se ven las diapositivas reales del .pptx."""
    print("\n32 bis. Diapositivas dibujadas por LibreOffice")
    import tempfile
    import time

    import render_libreoffice
    from vista_resultado import DialogoDiapositivas

    original = render_libreoffice.sys.platform
    render_libreoffice.sys = type("S", (), {"platform": "darwin"})  # type: ignore[assignment]
    comprobar(render_libreoffice.buscar_soffice() is None, "fuera de Linux no se usa LibreOffice")
    render_libreoffice.sys = sys
    comprobar(sys.platform == original, "y la plataforma queda como estaba")

    guion = nucleo.Guion(titulo="Prueba", diapositivas=[
        nucleo.Diapositiva(titulo="Primera", notas="Nota larga", pagina=3),
        nucleo.Diapositiva(titulo="Segunda", avisos=["Cifra sin respaldo"]),
    ])
    plantilla = nucleo.Plantilla()
    with tempfile.TemporaryDirectory() as temporal:
        cfg = nucleo.Config(plantilla=plantilla, notas=True, indice=True, cierre=True)
        constructor = nucleo.ConstructorPptx(cfg)
        constructor.construir(guion)
        pptx = constructor.guardar(Path(temporal) / "con espacios y ñ.pptx")

        if render_libreoffice.disponible() is None:
            print("  (sin LibreOffice: no se prueba el dibujo real)")
            return
        dialogo = DialogoDiapositivas(None, guion, plantilla, pptx.name, pptx)
        limite = time.monotonic() + 120
        while not dialogo.imagenes and time.monotonic() < limite:
            QApplication.processEvents()
            time.sleep(0.05)
        comprobar(len(dialogo.miniaturas) > 2 and len(dialogo.imagenes) == len(dialogo.miniaturas),
                  f"una imagen por diapositiva, portada incluida ({len(dialogo.imagenes)})")
        textos = []
        for i in range(len(dialogo.miniaturas)):
            dialogo.elegir(i)
            textos.append(dialogo.notas.toPlainText())
        comprobar(any("Nota larga" in t and "Página del PDF: 3" in t for t in textos), "con sus notas y página")
        comprobar(any("Cifra sin respaldo" in t for t in textos), "y sus avisos en su diapositiva")
        dialogo.close()

        roto = Path(temporal) / "roto.pptx"
        roto.write_bytes(b"no es un pptx")
        dialogo = DialogoDiapositivas(None, guion, plantilla, roto.name, roto)
        dialogo.reject()  # cerrar a media conversión no debe fallar
        comprobar(not dialogo.imagenes, "al cerrar antes de tiempo se cancela")


def _revisar_regenerar() -> None:
    """Test 33: «Regenerar» lanza la conversión marcada como limpia."""
    print("\n33. Botón Regenerar")
    from ventana import Ventana
    import ajustes as aj
    from trabajador import Peticion

    comprobar(Peticion().regenerar is False, "por defecto no se regenera")
    v = Ventana(aj.Ajustes(), APP)
    comprobar(v.boton_regenerar.isEnabled(), "el botón existe y está activo")
    lanzadas: list[Peticion] = []
    v._arrancar = lambda peticion, titulo, continuar=False: lanzadas.append(peticion)  # type: ignore[method-assign]
    v._confirmar_coste = lambda: True  # type: ignore[method-assign]
    v._peticion_base = lambda: Peticion(clave_api="x")  # type: ignore[method-assign]
    v.campo_pdf.setText(str(SALIDAS / "no-importa.pdf"))
    v.convertir()
    v.regenerar()
    comprobar(len(lanzadas) == 2, "los dos botones lanzan una conversión")
    comprobar(lanzadas[0].regenerar is False and lanzadas[1].regenerar is True,
              "solo Regenerar pide empezar de cero")
    comprobar(lanzadas[1].tarea == "convertir", "y es una conversión completa")
    v._bloquear(True)
    comprobar(not v.boton_regenerar.isEnabled(), "se desactiva mientras se trabaja")
    v._bloquear(False)
    v.close()


def _revisar_prevision_diapositivas() -> None:
    """Test 34: la previsión enseña las diapositivas y propone subir el máximo."""
    print("\n34. Previsión de diapositivas")
    from ventana import Ventana
    import ajustes as aj

    v = Ventana(aj.Ajustes(), APP)
    comprobar(not v.boton_ajustar_maximo.isVisibleTo(v), "el botón de ajustar el máximo empieza oculto")
    from pathlib import Path as _P
    pdf = _P(__file__).resolve().parent / "entradas" / "apunte.pdf"
    v.cargar_pdf(pdf)
    comprobar(v._info_pdf is not None, "el PDF de prueba se carga")
    if v._info_pdf is not None:
        v.spin_diapositivas.setValue(1)
        v._actualizar_prevision()
        texto = v.prevision.text()
        comprobar("diapositivas" in texto, f"la previsión nombra las diapositivas ({texto[:90]}…)")
        previsto = v._prevision_diapositivas
        if previsto.recortado:
            comprobar(v.boton_ajustar_maximo.isVisibleTo(v), "con un máximo corto aparece el botón")
            v.ajustar_maximo()
            comprobar(v.spin_diapositivas.value() == min(previsto.sugerido, v.spin_diapositivas.maximum()),
                      "y sube el máximo a lo previsto")
    v.close()


def _revisar_requisitos_y_errores() -> None:
    """Lo que se comprueba al arrancar y lo que pasa con un fallo no previsto."""
    print("\n) Requisitos al arrancar y fallos no previstos")
    import tempfile
    import threading

    import ajustes as aj_
    import errores
    import requisitos as rq
    from ventana import Ventana

    def estados(lista):
        return {r.nombre: r.estado for r in lista}

    bien = estados(rq.equipo("darwin", "arm64", "15.2"))
    comprobar(bien == {"Procesador": "ok", "macOS": "ok"}, f"Apple Silicon con macOS 15 cumple ({bien})")
    mal = estados(rq.equipo("darwin", "x86_64", "13.6"))
    comprobar(mal == {"Procesador": "error", "macOS": "error"}, f"Intel con macOS 13 no ({mal})")
    comprobar(estados(rq.equipo("darwin", "arm64", "10.16"))["macOS"] == "aviso",
              "una versión que no dice nada no se da por mala")
    comprobar(estados(rq.equipo("linux", "x86_64")) == {"Sistema": "ok"}, "en Linux no se mira el Mac")
    comprobar(rq.ubicacion("/Volumes/X/X.app/Contents/MacOS/X")[0].estado == "aviso",
              "abierta desde el .dmg, se dice que hay que instalarla")
    comprobar(not rq.ubicacion("/Applications/X.app/Contents/MacOS/X"), "instalada, no")

    carpeta = Path(tempfile.mkdtemp())
    ausente = carpeta / "disco-que-no-esta"
    vistos = estados(rq.comprobar(carpeta / "datos", ausente, False))
    comprobar(vistos["Carpeta de salidas"] == "aviso" and not ausente.exists(),
              "una carpeta de salidas que no está se avisa, sin crearla")
    comprobar(vistos["Clave de API"] == "aviso" and vistos["Carpeta de datos"] == "ok", f"({vistos})")
    comprobar(not [r for r in rq.bibliotecas() if r.estado == "error"], "las obligatorias están")

    original = rq.diagnostico._version
    rq.diagnostico._version = lambda modulo: None
    try:
        sin_nada = estados(rq.bibliotecas())
    finally:
        rq.diagnostico._version = original
    comprobar(sin_nada["pypdf"] == "error" and sin_nada["pymupdf"] == "aviso",
              f"sin una obligatoria es error; sin una opcional, aviso ({sin_nada})")

    mostrados: list = []
    de_verdad = (errores.mostrar, sys.excepthook, threading.excepthook)
    errores.mostrar = lambda *a: mostrados.append(a)
    try:
        errores.instalar(carpeta / "registros")
        try:
            raise ValueError("clave sk-ant-abcdefghij1234 rota")
        except ValueError:
            sys.excepthook(*sys.exc_info())
        QApplication.processEvents()
    finally:
        errores.mostrar, sys.excepthook, threading.excepthook = de_verdad
    apuntado = (carpeta / "registros" / "errores.log").read_text(encoding="utf-8")
    comprobar("ValueError" in apuntado, "el fallo queda en errores.log")
    comprobar(len(mostrados) == 1 and "ValueError" in mostrados[0][1], "y se cuenta en una ventana")
    comprobar("abcdefghij" not in "".join(mostrados[0]) + apuntado, "sin enseñar claves")

    ventana = Ventana(aj_.Ajustes(), Path(tempfile.mkdtemp()))
    antes = rq.comprobar
    rq.comprobar = lambda *a: [rq.Requisito("macOS", "aviso", "dato de prueba")]
    try:
        ventana.revisar_requisitos_al_arrancar()
        QApplication.processEvents()
    finally:
        rq.comprobar = antes
    comprobar("dato de prueba" in ventana.registro.toPlainText(), "al arrancar, los avisos van al registro")
    ventana.close()


def _revisar_boton_repasar() -> None:
    """Tras «Solo el guion» se puede repasar ese guion sin volver a pedirlo."""
    print("\n37 bis) Botón «Repasar el guion»")
    import ajustes as aj_
    import tempfile
    from PySide6.QtWidgets import QApplication
    from ventana import Ventana
    import motor as nucleo_

    QApplication.instance() or QApplication([])
    v = Ventana(aj_.Ajustes(), APP)
    abiertos: list[dict] = []
    v._repasar_guion = abiertos.append  # no abrir el panel de verdad
    try:
        comprobar(v.boton_repasar.isHidden(), "al abrir la app no está")
        guion = nucleo_.Guion(titulo="T", diapositivas=[
            nucleo_.Diapositiva(titulo="Una", notas="lo que cuento")])
        v._al_terminar({"tarea": "guion", "guion": Path(tempfile.mkdtemp()) / "g.json",
                        "guion_objeto": guion, "diapositivas": 1})
        comprobar(not v.boton_repasar.isHidden(), "aparece al terminar «Solo el guion»")
        comprobar("«Repasar el guion»" in v.registro.toPlainText(), "y el registro lo dice")
        v.boton_repasar.click()
        comprobar(len(abiertos) == 1 and abiertos[0]["guion_objeto"].diapositivas[0].notas == "lo que cuento",
                  "al pulsarlo se abre el guion, con sus notas")
        abiertos[0]["guion_objeto"].diapositivas.clear()
        comprobar(len(guion.diapositivas) == 1, "sobre una copia: cancelar no lo estropea")
        v.campo_pdf.setText("/otro/documento.pdf")
        v._al_cambiar_pdf()
        comprobar(v.boton_repasar.isHidden(), "al cambiar de PDF desaparece")
    finally:
        v.deleteLater()


def _revisar_notas_empaquetada() -> None:
    """En el .app no existe la carpeta pptx/oxml: la comprobación no debe dar un fallo falso."""
    print("\n37 ter) Comprobación de las notas en la app empaquetada")
    import subprocess

    guion = (
        "import sys; sys.path.insert(0, sys.argv[1]); import pptx.oxml; "
        "pptx.oxml.__file__ = '/no/existe/pptx/oxml/__init__.py'; "
        "import requisitos; r = requisitos.notas(); print(r.estado == requisitos.OK, r.detalle)"
    )
    # En otro proceso: aquí el respaldo ya está instalado y no probaría nada.
    salida = subprocess.run(
        [sys.executable, "-c", guion, str(APP)], capture_output=True, text=True, timeout=120
    )
    comprobar(salida.stdout.startswith("True"), f"las notas funcionan ({salida.stdout.strip()[:80]})")


def _revisar_exportar_importar_perfiles() -> None:
    print("\n37 quater) Exportar e importar perfiles")
    import tempfile

    import ajustes as aj_
    from motor import perfiles as motor_perfiles
    from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
    from ventana import Ventana

    QApplication.instance() or QApplication([])
    originales = (motor_perfiles.carpeta_perfiles, None,
                  motor_perfiles._configuracion.DIR_PLANTILLAS_LOCAL,
                  QFileDialog.getSaveFileName, QFileDialog.getOpenFileName,
                  QMessageBox.information, QMessageBox.warning)
    with tempfile.TemporaryDirectory() as temporal:
        raiz = Path(temporal)
        avisos: list[str] = []
        try:
            motor_perfiles._configuracion.DIR_PLANTILLAS_LOCAL = raiz / "local"
            motor_perfiles.carpeta_perfiles = lambda: raiz / "uno"
            nucleo.guardar_perfil(nucleo.Perfil(nombre="SCTR", publico="4º curso", tono="claro",
                                                instrucciones="Define cada término.", opciones={"figuras": True}))
            nucleo.guardar_perfil(nucleo.Perfil(nombre="ARP", publico="Moda"))
            v = Ventana(aj_.Ajustes(), APP)
            comprobar(v.boton_importar_perfiles.text() == "Importar…" and v.boton_exportar_perfiles.menu() is not None,
                      "hay botones de importar y exportar")
            destino = raiz / "todos"
            QFileDialog.getSaveFileName = lambda *a, **k: (str(destino), "")
            v.exportar_perfiles(True)
            fichero = raiz / "todos.json"
            datos = json.loads(fichero.read_text(encoding="utf-8"))
            comprobar(sorted(p["nombre"] for p in datos["perfiles"]) == ["ARP", "SCTR"], "exporta todos, con .json")

            motor_perfiles.carpeta_perfiles = lambda: raiz / "dos"  # como en otro equipo
            QFileDialog.getOpenFileName = lambda *a, **k: (str(fichero), "")
            QMessageBox.information = lambda *a, **k: avisos.append(a[2])
            QMessageBox.warning = lambda *a, **k: avisos.append(a[2])
            v.importar_perfiles()
            sctr = nucleo.cargar_perfil("SCTR")
            comprobar((sctr.publico, sctr.tono, sctr.instrucciones, sctr.opciones)
                      == ("4º curso", "claro", "Define cada término.", {"figuras": True}), "y se recuperan enteros")
            comprobar(v.combo_perfil.findText("ARP") >= 0, "aparecen en el desplegable")
            v.importar_perfiles()
            comprobar("ya los tenías" in avisos[-1], "importar lo mismo no duplica")

            nucleo.guardar_perfil(nucleo.Perfil(nombre="SCTR", publico="cambiado"))
            v._preguntar_repetidos = lambda nombres: None
            v.importar_perfiles()
            comprobar(nucleo.cargar_perfil("SCTR").publico == "cambiado", "cancelar no toca nada")
            v._preguntar_repetidos = lambda nombres: False
            v.importar_perfiles()
            comprobar(nucleo.cargar_perfil("SCTR").publico == "cambiado"
                      and nucleo.cargar_perfil("SCTR (2)").publico == "4º curso", "conservar ambos")
            v._preguntar_repetidos = lambda nombres: True
            v.importar_perfiles()
            comprobar(nucleo.cargar_perfil("SCTR").publico == "4º curso", "sustituir")

            fichero.write_text('{"colores": {}}', encoding="utf-8")
            v.importar_perfiles()
            comprobar("no contiene ningún perfil" in avisos[-1], "un JSON ajeno se rechaza con un aviso")
            fichero.write_text("no es json", encoding="utf-8")
            v.importar_perfiles()
            comprobar("no es un JSON" in avisos[-1], "y un fichero roto también")
            fichero.write_text(json.dumps({"nombre": "Raro", "tono": "x",
                                           "opciones": {"preguntas": "muchas", "figuras": 1}}), encoding="utf-8")
            v.importar_perfiles()
            comprobar(nucleo.cargar_perfil("Raro").opciones == {}, "las opciones mal formadas no entran")
            v.close()
        finally:
            (motor_perfiles.carpeta_perfiles, _, motor_perfiles._configuracion.DIR_PLANTILLAS_LOCAL,
             QFileDialog.getSaveFileName, QFileDialog.getOpenFileName,
             QMessageBox.information, QMessageBox.warning) = originales


def _revisar_numeracion_del_manual() -> None:
    print("\n37 quinquies) Numeración de los manuales")
    import re

    def titulos(ruta, patron=r"(?m)^(##+) (.+)$"):
        texto = re.sub(r"(?ms)^```.*?^```", "", ruta.read_text(encoding="utf-8"))
        return re.findall(patron, texto)

    for ruta in (APP / "MANUAL.md", APP / "MANUAL_VSCODE.md", APP.parent / "app-linux" / "MANUAL_LINUX.md"):
        capitulo, sub, mal = 0, 0, []
        for nivel, titulo in titulos(ruta):
            if titulo == "Índice" or len(nivel) > 3:
                continue
            capitulo, sub = (capitulo + 1, 0) if nivel == "##" else (capitulo, sub + 1)
            esperado = f"{capitulo}. " if nivel == "##" else f"{capitulo}.{sub} "
            if not titulo.startswith(esperado):
                mal.append(titulo)
        comprobar(not mal, f"{ruta.name}: apartados numerados en orden ({mal[:3]})")
    problemas = (APP / "MANUAL.md").read_text(encoding="utf-8").split("## 16. Problemas frecuentes\n")[1]
    numeros = re.findall(r"(?m)^### 16\.\d+ ", problemas.split("\n## ")[0])
    comprobar(len(numeros) > 10, f"cada problema tiene su título ({len(numeros)})")


def _revisar_casilla_ecuaciones() -> None:
    print("\n37) Casilla «Ecuaciones editables»")
    import ajustes as aj_
    from PySide6.QtWidgets import QApplication
    from ventana import Ventana

    QApplication.instance() or QApplication([])
    ajustes = aj_.Ajustes()
    antes = ajustes.obtener("ecuaciones_editables")
    v = Ventana(ajustes, APP)
    try:
        v.casilla_desde_pptx.setChecked(False)
        comprobar(v.casilla_ecuaciones.isEnabled(), "vale también en la conversión normal")
        v.casilla_desde_pptx.setChecked(True)
        comprobar(v.casilla_ecuaciones.isEnabled(), "y copiando un PowerPoint")
        v.casilla_ecuaciones.setChecked(False)
        comprobar("sin API, sin coste" in v.prevision.text(), "sin la casilla, la previsión dice «sin coste»")
        if v._info_pdf is None:
            comprobar(v.prevision.text().startswith("Una diapositiva"), "y empieza por mayúscula")
        v.casilla_ecuaciones.setChecked(True)
        comprobar("ecuaciones" in v.prevision.text() and "sin coste" not in v.prevision.text(),
                  "con ella, la previsión avisa de que se usa la API")
        orden = v._orden_equivalente()
        comprobar("--desde-pptx" in orden and orden.count("--ecuaciones-editables") == 1, "la orden equivalente la lleva")
        comprobar(v._peticion_base().ecuaciones_editables, "la petición también")
        v.casilla_desde_pptx.setChecked(False)
        comprobar(v._peticion_base().ecuaciones_editables, "sin copiar, también")
        orden = v._orden_equivalente()
        comprobar("--desde-pptx" not in orden and orden.count("--ecuaciones-editables") == 1, "con su orden")
        v.casilla_ecuaciones.setChecked(False)
        comprobar(not v._peticion_base().ecuaciones_editables, "y es optativa")
    finally:
        v.casilla_ecuaciones.setChecked(bool(antes))
        v.casilla_desde_pptx.setChecked(False)
        ajustes.fijar("ecuaciones_editables", antes)


def _revisar_nombre_de_salida() -> None:
    print("\n38) El nombre de salida sigue al PDF elegido")
    from PySide6.QtWidgets import QApplication
    import ajustes as aj_
    from ventana import Ventana
    import pymupdf

    QApplication.instance() or QApplication([])
    pdfs = []
    for nombre in ("primero.pdf", "segundo.pdf"):
        ruta = SALIDAS / nombre
        doc = pymupdf.open()
        doc.new_page()
        doc.save(str(ruta))
        doc.close()
        pdfs.append(ruta)
    v = Ventana(aj_.Ajustes(), APP)
    try:
        v.campo_nombre.clear()
        v.campo_pdf.setText(str(pdfs[0]))
        v._al_cambiar_pdf()
        comprobar(v.campo_nombre.text() == "primero.pptx", f"con el primer PDF: {v.campo_nombre.text()}")
        v.campo_pdf.setText(str(pdfs[1]))
        v._al_cambiar_pdf()
        comprobar(v.campo_nombre.text() == "segundo.pptx", f"al elegir otro PDF se actualiza: {v.campo_nombre.text()}")
        v.campo_nombre.setText("mi-clase.pptx")
        v.campo_pdf.setText(str(pdfs[0]))
        v._al_cambiar_pdf()
        comprobar(v.campo_nombre.text() == "mi-clase.pptx", "un nombre escrito a mano no se pisa")
        v.campo_nombre.clear()
        v.campo_pdf.setText(str(pdfs[1]))
        v._al_cambiar_pdf()
        comprobar(v.campo_nombre.text() == "segundo.pptx", "si se vacía, vuelve a tomarse del PDF")
    finally:
        v.close()


def _revisar_asistente() -> None:
    print("\n36) Asistente de primer uso")
    import ajustes as aj_
    from asistente import PASOS, DialogoAsistente, dependencias_opcionales
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    ajustes = aj_.Ajustes()
    claves = ("asistente_visto", "carpeta_salidas", "autor_nombre")
    antes = {k: ajustes.obtener(k) for k in claves}
    try:
        nombres = [n for n, _, _ in dependencias_opcionales()]
        comprobar(nombres == ["PyMuPDF", "Pillow"], f"comprueba PyMuPDF y Pillow ({nombres})")
        d = DialogoAsistente(None, ajustes, APP)
        comprobar(d.paginas.count() == len(PASOS) == 3, "tiene tres pasos")
        comprobar(not d.boton_atras.isEnabled() and d.boton_siguiente.text() == "Siguiente", "empieza por el primero")
        d._ir(1)
        d._ir(1)
        comprobar(d.paginas.currentIndex() == 2 and d.boton_siguiente.text() == "Terminar", "el último paso dice «Terminar»")
        d._ir(-1)
        comprobar(d.paginas.currentIndex() == 1, "se puede volver atrás")
        d._ir(1)
        d.campo_carpeta.setText("/tmp/salidas-asistente")
        d.campos_autor["autor_nombre"].setText("Prueba")
        d._terminar()
        comprobar(ajustes.obtener("asistente_visto") is True and ajustes.obtener("autor_nombre") == "Prueba"
                  and str(ajustes.obtener("carpeta_salidas")) == "/tmp/salidas-asistente",
                  "terminar guarda carpeta, firma y que ya se ha visto")
        ajustes.fijar("asistente_visto", False)
        DialogoAsistente(None, ajustes, APP)._saltar()
        comprobar(ajustes.obtener("asistente_visto") is True, "saltar también lo da por visto")
        from ventana import Ventana
        v = Ventana(ajustes, APP)
        ajustes.fijar("asistente_visto", True)
        comprobar(v.asistente_si_toca() is False, "si ya se ha visto, no vuelve a salir")
        ayuda = next(m for m in v.menuBar().findChildren(__import__("PySide6.QtWidgets", fromlist=["QMenu"]).QMenu)
                     if m.title().replace("&", "") == "Ayuda")
        comprobar(any(x.text().startswith("Asistente") for x in ayuda.actions()), "y está en el menú Ayuda")
    finally:
        for k, valor in antes.items():
            ajustes.fijar(k, valor)


def _revisar_sello_de_modificacion() -> None:
    """Test 35: main.py lleva la misma fecha en cabecera y constante, y no es del futuro."""
    print("\n35. Fecha de última modificación en main.py")
    import re
    from datetime import datetime
    from zoneinfo import ZoneInfo

    texto = (APP / "main.py").read_text(encoding="utf-8")
    cab = re.findall(r"Última modificación: (\d{4}-\d\d-\d\d \d\d:\d\d) \(hora de España\)", texto)
    const = re.findall(r'"última modificación (\d{4}-\d\d-\d\d \d\d:\d\d)"', texto)
    comprobar(len(cab) == 1 and len(const) == 1, "están las dos marcas")
    if cab and const:
        comprobar(cab[0] == const[0], f"y dicen lo mismo ({cab[0]})")
        sello = datetime.strptime(cab[0], "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo("Europe/Madrid"))
        comprobar(sello <= datetime.now(ZoneInfo("Europe/Madrid")),
                  "la fecha no es del futuro (se pone con ./sellar_modificacion.sh, no a mano)")


def _revisar_crear_dmg() -> None:
    """crear_dmg.sh crea el .dmg solo con `diskutil image create from`."""
    import os
    import shutil
    import stat
    import subprocess
    import tempfile

    print("\n31) crear_dmg.sh: el .dmg se crea con diskutil image")
    base = Path(tempfile.mkdtemp())
    (base / "bin").mkdir()
    for fichero in ("crear_dmg.sh", "fondo_dmg.py", "dmg_ajustes.py"):
        shutil.copy(APP / fichero, base / fichero)
    (base / "dist" / "PDF2PPTXMulti.app" / "Contents").mkdir(parents=True)
    (base / "dist" / "PDF2PPTXMulti.app" / "Contents" / "Info.plist").write_text("x", encoding="utf-8")

    falsos = {
        "uname": 'echo Darwin',
        "ditto": 'cp -a "$1" "$2"',
        # `diskutil image create from --help` no crea nada; sin --help, crea el destino (último argumento).
        "diskutil": (
            '[ "${FALTA_DISKUTIL:-}" = 1 ] && exit 1\n'
            'echo "diskutil $*" >> "$REGISTRO"\n'
            'case "$*" in *--help*) exit 0;; esac\n'
            'if [ "$2" = attach ]; then\n'
            '  [ "${FALTA_ATTACH:-}" = 1 ] && exit 64\n'
            '  while [ $# -gt 0 ]; do [ "$1" = --mountPoint ] && punto="$2"; shift; done\n'
            '  mkdir -p "$punto/PDF2PPTXMulti.app"; ln -s /Applications "$punto/Applications"; exit 0\n'
            'fi\n'
            '[ "$1" = eject ] && { rm -rf "$2/PDF2PPTXMulti.app" "$2/Applications"; exit 0; }\n'
            'for ultimo; do :; done; : > "$ultimo"'
        ),
        "hdiutil": (
            'echo "hdiutil $*" >> "$REGISTRO"\n'
            'case "$1" in\n'
            '  attach) while [ $# -gt 0 ]; do [ "$1" = -mountpoint ] && punto="$2"; shift; done\n'
            '          mkdir -p "$punto/PDF2PPTXMulti.app"; ln -s /Applications "$punto/Applications";;\n'
            'esac\n'
            'exit 0'
        ),
    }
    for nombre, cuerpo in falsos.items():
        ruta = base / "bin" / nombre
        ruta.write_text(f"#!/usr/bin/env bash\n{cuerpo}\n", encoding="utf-8")
        ruta.chmod(ruta.stat().st_mode | stat.S_IEXEC)

    def lanzar(**entorno: str) -> tuple[int, str, str]:
        registro = base / "registro.txt"
        registro.write_text("", encoding="utf-8")
        env = {**os.environ, "PATH": f"{base / 'bin'}:{os.environ['PATH']}", "REGISTRO": str(registro),
               "DMG_SENCILLO": "1", **entorno}
        r = subprocess.run(["bash", str(base / "crear_dmg.sh")], capture_output=True, text=True, env=env, cwd=base)
        return r.returncode, r.stdout + r.stderr, registro.read_text(encoding="utf-8")

    codigo, salida, registro = lanzar()
    comprobar(codigo == 0, f"con diskutil image disponible, termina bien ({codigo}: {salida[-120:]})")
    comprobar("diskutil image create from --format UDZO --volumeName PDF2PPTXMulti" in registro,
              "crea el .dmg con diskutil image, en UDZO y con el nombre del volumen")
    comprobar("hdiutil create" not in registro, "y no llama a hdiutil create (el de la obsolescencia)")
    comprobar((base / "dist" / "PDF2PPTXMulti.dmg").exists() and "Comprobado" in salida,
              "el .dmg existe y se comprueba que se monta")

    comprobar("diskutil image attach" in registro and "hdiutil attach" not in registro,
              "y lo monta con diskutil")

    codigo, salida, registro = lanzar(FALTA_ATTACH="1")
    comprobar(codigo == 0 and "hdiutil attach" in registro, "si diskutil no puede montarlo, comprueba con hdiutil")

    codigo, salida, registro = lanzar(FALTA_DISKUTIL="1")
    comprobar(codigo != 0 and "macOS 14" in salida and "hdiutil create" not in registro,
              "sin diskutil image avisa y termina, sin recurrir a hdiutil create")

    # La ventana decorada: dmgbuild falso (anota cómo se le llama y crea el destino).
    falso = base / "bin" / "dmgbuild"
    falso.write_text('#!/usr/bin/env bash\n[ "${FALLA_DMGBUILD:-}" = 1 ] && exit 1\n'
                     'echo "dmgbuild $*" >> "$REGISTRO"\nfor ultimo; do :; done; : > "$ultimo"\n', encoding="utf-8")
    falso.chmod(falso.stat().st_mode | stat.S_IEXEC)
    codigo, salida, registro = lanzar(DMG_SENCILLO="")
    comprobar(codigo == 0 and "decorada" in salida, f"con dmgbuild, decora la ventana ({codigo}: {salida[-100:]})")
    comprobar("dmgbuild -s dmg_ajustes.py" in registro and "app=dist/PDF2PPTXMulti.app" in registro
              and ("fondo=dist/.dmg-fondo/fondo.png" in registro
                   or "fondo=dist/.dmg-fondo/fondo.tiff" in registro),  # en macOS, con tiffutil, sale el TIFF Retina
              "le pasa los ajustes, la app y el fondo")
    comprobar("diskutil image create" not in registro, "y no crea además el sencillo")
    comprobar(not (base / "dist" / ".dmg-fondo").exists(), "ni deja el fondo por medio")
    codigo, salida, registro = lanzar(DMG_SENCILLO="", FALLA_DMGBUILD="1")
    comprobar(codigo == 0 and "No se ha podido decorar" in salida and "diskutil image create from" in registro,
              "si dmgbuild falla, avisa y crea el .dmg sencillo")
    comprobar((base / "dist" / "PDF2PPTXMulti.dmg").exists(), "y el .dmg existe")
    shutil.rmtree(base, ignore_errors=True)


def _revisar_fondo_del_dmg() -> None:
    """fondo_dmg.py dibuja el fondo a las dos resoluciones y dmg_ajustes.py cuadra con él."""
    import tempfile

    from PIL import Image

    print("\n31 bis) Fondo y ajustes de la ventana del .dmg")
    import importlib.util

    def cargar(nombre: str):
        spec = importlib.util.spec_from_file_location(nombre, APP / f"{nombre}.py")
        modulo = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
        spec.loader.exec_module(modulo)  # type: ignore[union-attr]
        return modulo

    fondo = cargar("fondo_dmg")
    with tempfile.TemporaryDirectory() as t:
        fondo.dibujar(1, "PDF2PPTXMulti", "").save(Path(t) / "a.png")
        fondo.dibujar(2, "PDF2PPTXMulti", "nota").save(Path(t) / "b.png")
        comprobar(Image.open(Path(t) / "a.png").size == (fondo.ANCHO, fondo.ALTO), "el fondo mide lo que la ventana")
        comprobar(Image.open(Path(t) / "b.png").size == (2 * fondo.ANCHO, 2 * fondo.ALTO), "y el @2x, el doble")
    ajustes_dmg: dict = {"defines": {"app": "dist/PDF2PPTXMulti.app", "fondo": "f.png", "icono": "i.icns"}}
    exec((APP / "dmg_ajustes.py").read_text(encoding="utf-8"), ajustes_dmg)
    (_, _), (ancho, alto) = ajustes_dmg["window_rect"]
    comprobar((ancho, alto) == (fondo.ANCHO, fondo.ALTO), "la ventana tiene el tamaño del fondo")
    sitios = ajustes_dmg["icon_locations"]
    comprobar(sitios["PDF2PPTXMulti.app"] == (fondo.APP_X, fondo.CENTRO_ICONOS_Y)
              and sitios["Applications"] == (fondo.CARPETA_X, fondo.CENTRO_ICONOS_Y),
              "los iconos están donde el fondo dibuja la flecha")
    comprobar(ajustes_dmg["symlinks"] == {"Applications": "/Applications"}, "lleva el acceso a Aplicaciones")
    comprobar(ajustes_dmg["format"] == "UDZO" and not ajustes_dmg["show_toolbar"], "UDZO y sin barras")


def _revisar_instalacion_en_applications() -> None:
    """construir_app.sh copia siempre la app a ~/Applications y sobrescribe la que haya."""
    import os
    import shutil
    import subprocess
    import tempfile

    print("\n36. construir_app.sh: copia a ~/Applications")
    guion = (APP / "construir_app.sh").read_text(encoding="utf-8")
    bloque = guion[guion.index('DESTINO="$HOME/Applications"'):guion.index("# El instalador (.dmg)")]
    comprobar("read " not in bloque, "no pregunta nada")

    base = Path(tempfile.mkdtemp())
    (base / "bin").mkdir()
    (base / "bin" / "ditto").write_text('#!/usr/bin/env bash\ncp -a "$1" "$2"\n', encoding="utf-8")
    (base / "bin" / "ditto").chmod(0o755)
    nueva = base / "dist" / "PDF2PPTXMulti.app"
    nueva.mkdir(parents=True)
    (nueva / "version.txt").write_text("nueva", encoding="utf-8")
    instalada = base / "casa" / "Applications" / "PDF2PPTXMulti.app"
    env = {**os.environ, "HOME": str(base / "casa"), "PATH": f"{base / 'bin'}:{os.environ['PATH']}"}

    def instalar() -> int:
        orden = 'set -euo pipefail\nAPP="dist/PDF2PPTXMulti.app"\n' + bloque
        return subprocess.run(["bash", "-c", orden], env=env, cwd=base, capture_output=True,
                              stdin=subprocess.DEVNULL).returncode

    comprobar(instalar() == 0 and (instalada / "version.txt").is_file(),
              "sin copia previa, la instala (y crea ~/Applications)")
    (instalada / "version.txt").write_text("vieja", encoding="utf-8")
    (instalada / "sobra.txt").write_text("x", encoding="utf-8")
    comprobar(instalar() == 0 and (instalada / "version.txt").read_text(encoding="utf-8") == "nueva",
              "con copia previa, la sobrescribe sin terminal")
    comprobar(not (instalada / "sobra.txt").exists() and not (instalada / "PDF2PPTXMulti.app").exists(),
              "no quedan restos ni una app dentro de otra")
    shutil.rmtree(base, ignore_errors=True)


def _revisar_linux() -> None:
    """En Linux: llavero con secret-tool, .env en ~/.config e instalación en ~/.local."""
    import os
    import shutil
    import subprocess
    import sys
    import tempfile

    import ajustes as aj

    print("\n37. Linux: llavero, .env e instalación")
    base = Path(tempfile.mkdtemp())
    falso = base / "secret-tool"
    falso.write_text(
        '#!/usr/bin/env bash\n'
        'almacen="$(dirname "$0")/guardado"\n'
        'echo "$*" >> "$(dirname "$0")/registro"\n'
        'for ultimo; do :; done\n'
        'case "$1" in\n'
        '  store) cat > "$almacen.$ultimo";;\n'
        '  lookup) [ -f "$almacen.$ultimo" ] && cat "$almacen.$ultimo" || exit 1;;\n'
        '  clear) rm -f "$almacen.$ultimo";;\n'
        'esac\n', encoding="utf-8")
    falso.chmod(0o755)

    originales = (aj.ES_MAC, aj._secret_tool, getattr(sys, "frozen", None))
    try:
        aj.ES_MAC = False
        aj._secret_tool = lambda: str(falso)
        clave = "sk-ant-prueba-linux"
        bien, mensaje = aj.guardar_clave_llavero(clave, "UMH")
        comprobar(bien and aj.leer_clave_llavero("UMH") == clave, f"guarda y lee con secret-tool ({mensaje})")
        comprobar(clave not in (base / "registro").read_text(encoding="utf-8"),
                  "la clave no va en la orden (no se ve en la lista de procesos)")
        comprobar(aj.borrar_clave_llavero("UMH")[0] and not aj.leer_clave_llavero("UMH"), "la borra")
        comprobar(not aj.borrar_clave_llavero("UMH")[0], "y avisa si no había ninguna")
        aj._secret_tool = lambda: ""
        bien, mensaje = aj.guardar_clave_llavero(clave)
        comprobar(not bien and "libsecret-tools" in mensaje, "sin secret-tool dice qué instalar")
        sys.frozen = True
        comprobar(aj.carpeta_junto_a_la_app() == Path.home() / ".config" / "pdf2pptxmulti",
                  "empaquetada, el .env se busca en ~/.config/pdf2pptxmulti")
    finally:
        aj.ES_MAC, aj._secret_tool = originales[0], originales[1]
        if originales[2] is None:
            del sys.frozen

    shutil.copytree(APP.parent / "app-linux", base / "app-linux",
                    ignore=shutil.ignore_patterns(".venv", "build", "dist", ".empaquetado"))
    scripts = base / "app-linux"
    binario = scripts / "dist" / "PDF2PPTXMulti" / "PDF2PPTXMulti"
    binario.parent.mkdir(parents=True)
    binario.write_text("nueva", encoding="utf-8")
    binario.chmod(0o755)
    casa = base / "casa con espacios"
    env = {**os.environ, "HOME": str(casa), "XDG_DATA_HOME": str(casa / ".local" / "share")}

    def instalar(*args: str) -> int:
        return subprocess.run(["bash", str(scripts / "instalar.sh"), *args], env=env,
                              capture_output=True, stdin=subprocess.DEVNULL).returncode

    destino = casa / ".local" / "opt" / "PDF2PPTXMulti"
    lanzador = casa / ".local" / "share" / "applications" / "es.umh.isa.pdf2pptxmulti.desktop"
    comprobar(instalar() == 0 and (destino / "PDF2PPTXMulti").is_file(), "instala en ~/.local/opt")
    (destino / "sobra.txt").write_text("x", encoding="utf-8")
    comprobar(instalar() == 0 and not (destino / "sobra.txt").exists()
              and not (destino / "PDF2PPTXMulti").is_dir(), "sobrescribe la anterior sin preguntar")
    comprobar(f'Exec="{destino}/PDF2PPTXMulti"' in lanzador.read_text(encoding="utf-8"),
              "el lanzador apunta a la copia instalada")
    comprobar(instalar("--desinstalar") == 0 and not destino.exists() and not lanzador.exists(),
              "--desinstalar la quita")
    shutil.rmtree(base, ignore_errors=True)


def _revisar_acerca_de_titulo_y_claves() -> None:
    """«Acerca de» con la fecha de generación, título PDF2PPTXMulti y claves sin su final."""
    import re
    import sys
    import tempfile

    from PySide6.QtWidgets import QApplication, QLabel

    import ajustes as aj_
    import diagnostico
    from dialogos import construir_acerca_de
    from ventana import Ventana

    print("\n29) Acerca de, título PDF2PPTXMulti y claves sin su final")

    # a) La fecha de generación sale del fichero que mete construir_app.sh.
    carpeta = Path(tempfile.mkdtemp())
    (carpeta / "generada.txt").write_text("2026-12-05 13:25\n", encoding="utf-8")
    sys.frozen = True  # type: ignore[attr-defined]
    sys._MEIPASS = str(carpeta)  # type: ignore[attr-defined]
    try:
        comprobar(diagnostico.generada_el() == "05/12/2026 13:25",
                  f"empaquetada, lee su fecha de generación ({diagnostico.generada_el()})")
        (carpeta / "generada.txt").unlink()
        comprobar(diagnostico.generada_el().startswith("no consta"), "y si no la trae, lo dice")
    finally:
        del sys.frozen  # type: ignore[attr-defined]
        del sys._MEIPASS  # type: ignore[attr-defined]
    sin = diagnostico.generada_el()
    comprobar(re.search(r"sin empaquetar · código modificado el \d\d/\d\d/\d{4} \d\d:\d\d", sin) is not None,
              f"sin empaquetar da la fecha del código ({sin})")
    comprobar("Generada: " in diagnostico.texto_diagnostico("1.0", "", "1.0"), "el diagnóstico también la lleva")

    # b) El diálogo, más ancho y con la fecha a la vista.
    ajustes = aj_.Ajustes()
    ajustes.restablecer()
    v = Ventana(ajustes, Path(tempfile.mkdtemp()))
    dialogo = construir_acerca_de(v, "1.10.10", "1.10.10")
    dialogo.show()
    QApplication.processEvents()
    textos = " ".join(e.text() for e in dialogo.findChildren(QLabel))
    comprobar("PDF2PPTXMulti 1.10.10" in textos, "el título del diálogo es PDF2PPTXMulti")
    comprobar("Generada el" in textos and re.search(r"\d\d/\d\d/\d{4} \d\d:\d\d", textos) is not None,
              "enseña la fecha y la hora de generación")
    comprobar("motor 1.10.10" in textos and "Python" in textos, "y de qué copia se trata")
    comprobar(dialogo.width() >= 640, f"y es más ancho que antes ({dialogo.width()} px)")
    comprobar(dialogo.windowTitle() == "Acerca de PDF2PPTXMulti", "con título propio en la barra")
    comprobar(all(not e.wordWrap() for e in dialogo.findChildren(QLabel) if e.text() and "<" not in e.text()),
              "los datos técnicos no se parten ni se cortan")
    comprobar("Ejecución" in textos and "·" in textos and "platform" not in textos,
              "Python y Sistema van en líneas cortas")
    # El registro pinta el coste en rojo y con mayúscula inicial.
    html_coste = v._html_de_linea("  Coste aproximado 0,01 $ · tarifa de 3-12-2026")
    comprobar("Coste aproximado" in html_coste and "#B3261E".lower() in html_coste.lower() or "#ff9b92" in html_coste.lower(),
              "el coste sale en rojo")
    dialogo.close()

    # c) El nombre de la app, también en la ventana.
    comprobar(v.windowTitle() == "PDF2PPTXMulti", f"la ventana se llama PDF2PPTXMulti ({v.windowTitle()})")

    # d) Las claves, solo por su nombre.
    for i in range(v.combo_clave.count()):
        comprobar("…" not in v.combo_clave.itemText(i) and "·" not in v.combo_clave.itemText(i),
                  f"el desplegable enseña solo el nombre ({v.combo_clave.itemText(i)})")
    clave = nucleo.ClaveApi("ANTHROPIC_API_KEY_ARP", "sk-ant-xxxxxxxxxxxxhgAA", "el entorno")
    comprobar(clave.descripcion == "ANTHROPIC_API_KEY_ARP (el entorno)",
              f"la descripción no enseña el final ({clave.descripcion})")
    v.close()


def _revisar_desde_pptx() -> None:
    """La casilla «El PDF viene de un PowerPoint»."""
    print("\n38. PDF que viene de un PowerPoint")
    import ajustes as aj_
    from PySide6.QtWidgets import QApplication
    from ventana import Ventana

    QApplication.instance() or QApplication([])
    ventana = Ventana(aj_.Ajustes(), APP)
    ventana.casilla_desde_pptx.setChecked(True)
    comprobar(not ventana.boton_guion.isEnabled() and not ventana.grupos_de_redaccion[0].isEnabled(),
              "se apaga lo que solo vale con el modelo")
    comprobar("sin coste" in ventana.prevision.text(), "y la previsión dice que no cuesta")
    ventana.casilla_desde_pptx.setChecked(False)
    comprobar(ventana.boton_guion.isEnabled() and ventana.casilla_repaso.isEnabled(), "al desmarcar, vuelve")

    ventana.casilla_planificar.setChecked(True)
    comprobar(ventana._peticion_base().planificar and "--planificar" in ventana._orden_equivalente(),
              "«Planificar antes de redactar» llega a la petición y a la orden")
    ventana.casilla_planificar.setChecked(False)

    comprobar(ventana.casilla_verificar.isChecked() and ventana._peticion_base().verificar
              and "--sin-verificar" not in ventana._orden_equivalente(),
              "la verificación va activada por defecto")
    ventana.casilla_verificar.setChecked(False)
    comprobar(not ventana._peticion_base().verificar and "--sin-verificar" in ventana._orden_equivalente(),
              "al desmarcar «Contrastar con el PDF», llega a la petición y a la orden")
    ventana.casilla_verificar.setChecked(True)

    recibido: list = []
    trabajador = Trabajador(peticion_base(tarea="copiar", salida=SALIDAS / "copiada.pptx", clave_api=""))
    trabajador.terminado.connect(recibido.append)
    trabajador.fallo.connect(recibido.append)
    trabajador.ejecutar()
    bien = bool(recibido) and isinstance(recibido[0], dict)
    comprobar(bien and recibido[0]["salida"].exists() and recibido[0]["diapositivas"] == 5,
              f"copia las cinco páginas sin clave de API ({recibido})")


_revisar_diagnostico()
_revisar_interfaz()
_revisar_dependencias_e_idioma()
_revisar_estructura_de_la_ventana()
_revisar_ayuda_y_carpetas()
_revisar_carpetas_opcionales()
_revisar_ranuras_en_hilo_principal()
_revisar_avisos_avanzado_y_notificacion()
_revisar_acerca_de_titulo_y_claves()
_revisar_ficha_contenido_perfiles_letra()
_revisar_crear_dmg()
_revisar_fondo_del_dmg()
_revisar_instalacion_en_applications()
if sys.platform.startswith("linux"):  # instaladores y paquete de Linux
    _revisar_linux()
_revisar_visor_de_diapositivas()
_revisar_diapositivas_con_libreoffice()
_revisar_regenerar()
_revisar_prevision_diapositivas()
_revisar_desde_pptx()
_revisar_asistente()
_revisar_casilla_ecuaciones()
_revisar_numeracion_del_manual()
_revisar_exportar_importar_perfiles()
_revisar_notas_empaquetada()
_revisar_boton_repasar()
_revisar_requisitos_y_errores()
_revisar_nombre_de_salida()
_revisar_sello_de_modificacion()


def prueba_proveedores_en_la_ventana() -> None:
    """Al cambiar de modelo cambian claves, esfuerzos y parámetros; el llavero va por proveedor."""
    import tempfile

    import ajustes as aj
    import vocabulario as voc
    from ventana import Ventana

    print("\n39) Varios proveedores: ventana y llavero")
    previas = {k: v for k, v in os.environ.items() if "API_KEY" in k}
    for nombre in previas:
        del os.environ[nombre]
    nucleo.olvidar_claves_externas()
    os.environ["ANTHROPIC_API_KEY"] = "sk-ant-falsa-para-pruebas"
    os.environ["OPENAI_API_KEY"] = "sk-proj-falsa-para-pruebas-0001"
    os.environ["OPENAI_API_KEY_UMH"] = "sk-proj-falsa-para-pruebas-0002"
    sin_llavero = aj.hay_llavero
    try:
        aj.hay_llavero = lambda: False
        ajustes = aj.Ajustes()
        ajustes.restablecer()
        v = Ventana(ajustes, Path(tempfile.mkdtemp()))
        v.show()
        v.boton_avanzado.setChecked(True)
        propios = (v.combo_detalle, v.combo_verbosidad, v.combo_servicio, v.casilla_pro)
        v.combo_modelo.setCurrentText("claude-sonnet-5-5")
        comprobar(not any(w.isVisible() for w in propios), "con Claude no se ven los parámetros de otros")
        comprobar(v.spin_tokens.value() == 16_000, f"y propone 16 000 tokens ({v.spin_tokens.value()})")

        v.combo_modelo.setCurrentText("gpt-6.1-terra")
        comprobar(all(w.isVisible() for w in propios), "con GPT aparecen detalle, verbosidad, servicio y pro")
        comprobar(v.spin_tokens.value() == 32_000, f"propone 32 000 tokens ({v.spin_tokens.value()})")
        comprobar(v.combo_clave.count() == 2, f"solo las claves de OpenAI ({v.combo_clave.count()})")
        v.combo_clave.setCurrentIndex(1)
        voc.elegir(v.combo_effort, "max")
        voc.elegir(v.combo_servicio, "flex")
        v.casilla_pro.setChecked(True)
        peticion = v._peticion_base()
        comprobar(
            (peticion.effort, peticion.servicio, peticion.modo_pro) == ("max", "flex", True)
            and peticion.clave_api.endswith("0002"),
            "la petición lleva sus parámetros y la clave elegida",
        )
        orden = v._orden_equivalente()
        comprobar("--servicio flex" in orden and "--modo-pro" in orden, "y la orden equivalente también")

        v.combo_modelo.setCurrentText("gemini-4-carbon")
        comprobar(
            [w.isVisible() for w in propios] == [True, False, True, False],
            "con Gemini, solo detalle y servicio",
        )
        comprobar(voc.valor(v.combo_effort) == "high", "«max» no existe en Carbon: queda «high»")
        comprobar(v.spin_tokens.maximum() == 65_536, f"tope de Google ({v.spin_tokens.maximum()})")
        comprobar(
            v._peticion_base().clave_api == "" and "Google" in v.etiqueta_clave.text(),
            f"sin clave de Google lo dice y no manda la de otro ({v.etiqueta_clave.text()})",
        )
        peticion = v._peticion_base()
        comprobar(peticion.modo_pro is False and peticion.verbosidad == "auto",
                  "lo que no aplica no viaja")

        v.combo_modelo.setCurrentText("claude-opus-5-5")
        comprobar(voc.valor(v.combo_effort) == "max", "al volver se recupera «max»")
        v.combo_modelo.setCurrentText("gpt-6.1-terra")
        comprobar(v._clave_elegida() == "OPENAI_API_KEY_UMH", "cada proveedor recuerda su clave")
        v._guardar_valores()
        otra = Ventana(ajustes, Path(tempfile.mkdtemp()))
        comprobar(
            (otra.combo_modelo.currentText(), voc.valor(otra.combo_servicio), otra.casilla_pro.isChecked())
            == ("gpt-6.1-terra", "flex", True),
            "al reabrir se conservan modelo y parámetros",
        )
        otra.close()

        v.boton_avanzado.setChecked(True)
        izquierda, derecha = v._grupos_columna
        comprobar(v._grupo_de_salida in izquierda, "con «Avanzado» abierto, la salida va a la izquierda")
        v.boton_avanzado.setChecked(False)
        comprobar(v._grupo_de_salida in derecha, "y plegado vuelve a la derecha")

        # La lista de un desplegable no es parte del formulario: compactar no debe tocarla.
        cajas = [c.view().parentWidget() for c in (v.combo_proveedor, v.combo_modo, v.combo_effort)]
        for nivel in range(len(v.NIVELES_COMPACTOS)):
            v._aplicar_nivel_compacto(nivel, 10.0)
        comprobar(
            all(c.layout().spacing() <= 0 and c.layout().contentsMargins().top() == 0 for c in cajas),
            "al compactar, las listas desplegables conservan su alto",
        )

        # El selector de proveedor: filtra la lista, recuerda el modelo y avisa si falta la clave.
        avisos: list[str] = []
        v._error_proveedor_sin_clave = avisos.append

        def elegir_proveedor(proveedor: str) -> None:
            voc.elegir(v.combo_proveedor, proveedor)
            v.combo_proveedor.activated.emit(v.combo_proveedor.currentIndex())

        def lista() -> list[str]:
            return [v.combo_modelo.itemText(i) for i in range(v.combo_modelo.count())]

        v.combo_modelo.setCurrentText("claude-opus-5-5")
        comprobar(
            voc.valor(v.combo_proveedor) == "anthropic" and all(m.startswith("claude") for m in lista()),
            f"la lista solo tiene modelos del proveedor ({lista()})",
        )
        elegir_proveedor("openai")
        comprobar(
            v.combo_modelo.currentText() == "gpt-6.1-terra" and all(m.startswith("gpt") for m in lista()),
            f"vuelve al último modelo usado de OpenAI ({v.combo_modelo.currentText()})",
        )
        comprobar(not avisos and v.fila_sin_clave.isHidden(), "con clave no hay error")
        elegir_proveedor("google")
        comprobar(v.combo_modelo.currentText().startswith("gemini"), "con Google, un Gemini")
        comprobar(avisos == ["google"], f"sin clave de Google sale el mensaje de error ({avisos})")
        comprobar(
            not v.fila_sin_clave.isHidden() and "Google" in v.aviso_sin_clave.text(),
            f"y queda escrito en el panel ({v.aviso_sin_clave.text()})",
        )
        elegir_proveedor("anthropic")
        comprobar(
            v.combo_modelo.currentText() == "claude-opus-5-5" and v.fila_sin_clave.isHidden(),
            "al volver, su modelo y sin error",
        )
        v.combo_modelo.setCurrentText("gemini-4-neon")
        comprobar(
            voc.valor(v.combo_proveedor) == "google" and avisos == ["google"],
            "un modelo cargado o escrito mueve el proveedor, sin mensaje emergente",
        )
        v.close()

        # Llavero (con un secret-tool de mentira): una cuenta por proveedor.
        base = Path(tempfile.mkdtemp())
        falso = base / "secret-tool"
        falso.write_text(
            '#!/usr/bin/env bash\n'
            'almacen="$(dirname "$0")/guardado"\n'
            'for ultimo; do :; done\n'
            'case "$1" in\n'
            '  store) cat > "$almacen.$ultimo";;\n'
            '  lookup) [ -f "$almacen.$ultimo" ] && cat "$almacen.$ultimo" || exit 1;;\n'
            '  clear) rm -f "$almacen.$ultimo";;\n'
            'esac\n', encoding="utf-8")
        falso.chmod(0o755)
        originales = (aj.ES_MAC, aj._secret_tool)
        try:
            aj.ES_MAC, aj._secret_tool, aj.hay_llavero = False, lambda: str(falso), sin_llavero
            google = "AIzaFalsaParaPruebas000000000000001"
            bien, mensaje = aj.guardar_clave_llavero(google, "", "openai")
            comprobar(not bien and "Google" in mensaje, f"no guarda una clave de Google como de OpenAI ({mensaje})")
            comprobar(aj.guardar_clave_llavero(google, "", "google")[0], "la guarda como de Google")
            comprobar(aj.guardar_clave_llavero("sk-proj-del-llavero-000001", "UMH", "openai")[0],
                      "y otra con nombre de OpenAI")
            aj.anotar_nombre_llavero("UMH", "openai")
            de_google = aj.claves_disponibles(base, "google")
            comprobar([c.nombre for c in de_google] == ["llavero Google"], f"{[c.nombre for c in de_google]}")
            comprobar("llavero: UMH (OpenAI)" in [c.nombre for c in aj.claves_disponibles(base, "openai")],
                      "la de OpenAI sale con su nombre")
            comprobar(aj.borrar_clave_llavero("", "google")[0] and not aj.claves_disponibles(base, "google"),
                      "y se borra")
        finally:
            aj.ES_MAC, aj._secret_tool = originales
    finally:
        aj.hay_llavero = sin_llavero
        for nombre in [k for k in os.environ if "API_KEY" in k]:
            del os.environ[nombre]
        os.environ.update(previas)
        nucleo.olvidar_claves_externas()
        aj.Ajustes().restablecer()


prueba_proveedores_en_la_ventana()

print()
if FALLOS:
    print(f"✖ {len(FALLOS)} comprobación(es) han fallado:")
    for f in FALLOS:
        print(f"   - {f}")
    raise SystemExit(1)
print("Todas las comprobaciones de la app han pasado.")
