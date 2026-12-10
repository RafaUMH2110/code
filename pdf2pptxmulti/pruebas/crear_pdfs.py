"""
Genera los PDF de prueba.

- apunte.pdf     texto normal con una figura vectorial en cada página
- escaneado.pdf  sin texto extraíble (simula un escaneo)
- figuras.pdf    los casos difíciles de extracción de figuras: esquema vectorial,
                 imagen incrustada, figura partida en mosaico, página de solo texto
                 y párrafo enmarcado, con un logotipo repetido en todas las páginas
"""

from pathlib import Path

from PIL import Image, ImageDraw
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

ANCHO, ALTO = A4

SALIDA = Path(__file__).parent / "entradas"
SALIDA.mkdir(exist_ok=True)

PAGINAS = [
    (
        "1. Sistemas de control realimentados",
        [
            "Un sistema de control en lazo cerrado compara la salida medida con la referencia",
            "y actúa sobre la planta en función del error resultante. La realimentación reduce",
            "la sensibilidad a perturbaciones y a variaciones de los parámetros de la planta.",
            "",
            "La función de transferencia en lazo cerrado es G/(1+GH), donde G es la planta y H",
            "el sensor. El error en régimen permanente ante escalón vale 1/(1+Kp).",
        ],
    ),
    (
        "2. Acciones de control PID",
        [
            "La acción proporcional responde al error instantáneo con ganancia Kp.",
            "La acción integral anula el error en régimen permanente pero añade retardo de fase.",
            "La acción derivativa anticipa la evolución del error y amortigua la respuesta.",
            "",
            "Regla de Ziegler-Nichols en lazo abierto: Kp = 1,2 T/(L K), Ti = 2L, Td = 0,5L.",
            "Un Ti demasiado pequeño provoca sobreoscilación y puede desestabilizar el lazo.",
        ],
    ),
    (
        "3. Automatización de una célula textil",
        [
            "La célula consta de cinta de alimentación, brazo de carga, prensa de termofijado",
            "y cinta de salida. El ciclo se describe con un GRAFCET de cuatro etapas.",
            "",
            "Seguridad: la prensa no baja si la barrera óptica detecta presencia. El rearme",
            "es manual y con doble confirmación. Tiempo de ciclo objetivo: 12 segundos.",
        ],
    ),
    (
        "4. Indicadores de producción",
        [
            "OEE = disponibilidad x rendimiento x calidad. Objetivo de planta: 85 %.",
            "El cuello de botella está en el termofijado, con 9,4 s de los 12 s de ciclo.",
            "",
            "La trazabilidad por lote se almacena en una base de datos SQLite y se exporta",
            "a CSV al final de cada turno para el informe de producción.",
        ],
    ),
    (
        "5. Conclusiones y trabajo futuro",
        [
            "El prototipo cumple el tiempo de ciclo con un margen del 8 %.",
            "Queda pendiente la integración con el ERP y el mantenimiento predictivo.",
        ],
    ),
]


def crear_normal(ruta: Path) -> None:
    c = canvas.Canvas(str(ruta), pagesize=A4)
    ancho, alto = A4
    for titulo, lineas in PAGINAS:
        c.setFont("Helvetica-Bold", 16)
        c.drawString(2.5 * cm, alto - 3 * cm, titulo)
        c.setFont("Helvetica", 11)
        y = alto - 4.2 * cm
        for linea in lineas:
            c.drawString(2.5 * cm, y, linea)
            y -= 0.62 * cm
        # Una «figura» vectorial para que la página tenga contenido visual.
        c.setStrokeColorRGB(0.12, 0.22, 0.39)
        c.setLineWidth(2)
        c.rect(2.5 * cm, y - 7 * cm, 12 * cm, 6 * cm)
        c.setFont("Helvetica-Oblique", 9)
        c.drawString(2.6 * cm, y - 7.5 * cm, f"Figura del apartado: {titulo[:30]}")
        c.showPage()
    c.save()


def _logotipo() -> ImageReader:
    """Logotipo pequeño, el mismo en todas las páginas (no debe salir nunca)."""
    img = Image.new("RGB", (240, 80), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 70, 79], fill=(11, 37, 69))
    d.text((80, 30), "UMH · ISA", fill=(11, 37, 69))
    return ImageReader(img)


def _foto(semilla: int) -> ImageReader:
    """Imagen «de verdad»: degradado con formas, para que tenga tinta variada."""
    img = Image.new("RGB", (900, 600), "white")
    d = ImageDraw.Draw(img)
    for i in range(0, 900, 6):
        tono = (40 + (i + semilla) % 180, 70, 150)
        d.line([(i, 0), (i - 200, 600)], fill=tono, width=6)
    d.ellipse([250, 150, 650, 450], fill=(250, 240, 210), outline=(20, 20, 20), width=6)
    return ImageReader(img)


def _cabecera(c: canvas.Canvas, titulo: str) -> None:
    c.drawImage(_logotipo(), ANCHO - 6 * cm, ALTO - 2.2 * cm, 4 * cm, 1.3 * cm, mask=None)
    c.setFont("Helvetica-Bold", 15)
    c.drawString(2.5 * cm, ALTO - 3 * cm, titulo)
    c.setFont("Helvetica", 10)
    c.drawString(2.5 * cm, 1.5 * cm, "Apuntes de Automatización · UMH")  # pie repetido


def _parrafos(c: canvas.Canvas, y: float, lineas: list[str]) -> float:
    c.setFont("Helvetica", 10.5)
    for linea in lineas:
        c.drawString(2.5 * cm, y, linea)
        y -= 0.55 * cm
    return y


def _pagina_grafcet(c: canvas.Canvas) -> None:
    """Página 1: esquema VECTORIAL (lo que el extractor antiguo no veía)."""
    _cabecera(c, "1. Ciclo de la célula: GRAFCET")
    y = _parrafos(c, ALTO - 4.2 * cm, [
        "El ciclo se describe con cuatro etapas y sus transiciones asociadas.",
        "La etapa inicial se dibuja con doble marco, según la norma IEC 60848.",
    ])
    x0, y0 = 6.0 * cm, y - 11.5 * cm
    c.setLineWidth(1.6)
    c.setStrokeColorRGB(0.07, 0.2, 0.35)
    for i in range(4):
        cy = y0 + (3 - i) * 2.6 * cm
        c.rect(x0, cy, 4.2 * cm, 1.2 * cm)
        if i == 0:
            c.rect(x0 - 0.12 * cm, cy - 0.12 * cm, 4.44 * cm, 1.44 * cm)
        c.setFont("Helvetica-Bold", 11)
        c.drawString(x0 + 0.4 * cm, cy + 0.45 * cm, f"Etapa {i}")
        if i < 3:
            c.line(x0 + 2.1 * cm, cy, x0 + 2.1 * cm, cy - 1.4 * cm)
            c.line(x0 + 1.3 * cm, cy - 0.7 * cm, x0 + 2.9 * cm, cy - 0.7 * cm)
            c.setFont("Helvetica", 9)
            c.drawString(x0 + 3.1 * cm, cy - 0.85 * cm, f"t{i}: sensor_{i}")
    c.setFont("Helvetica-Oblique", 9)
    c.drawString(x0, y0 - 0.8 * cm, "Figura 1: GRAFCET del ciclo de termofijado")
    c.showPage()


def _pagina_foto(c: canvas.Canvas) -> None:
    """Página 2: imagen incrustada de verdad, con rótulo."""
    _cabecera(c, "2. Célula de confección")
    y = _parrafos(c, ALTO - 4.2 * cm, [
        "Vista general de la célula instalada en el laboratorio de la Escuela.",
    ])
    c.drawImage(_foto(0), 4 * cm, y - 9.5 * cm, 12 * cm, 8 * cm, mask=None)
    c.setFont("Helvetica-Oblique", 9)
    c.drawString(4 * cm, y - 10.1 * cm, "Figura 2: brazo de carga y prensa")
    c.showPage()


def _pagina_mosaico(c: canvas.Canvas) -> None:
    """Página 3: una figura partida en cuatro trozos (mosaico)."""
    _cabecera(c, "3. Curva de respuesta del lazo")
    y = _parrafos(c, ALTO - 4.2 * cm, [
        "Respuesta ante escalón con el regulador PID ajustado por Ziegler-Nichols.",
    ])
    trozos = []
    base = Image.new("RGB", (800, 520), "white")
    d = ImageDraw.Draw(base)
    d.line([(40, 480), (760, 480)], fill=(0, 0, 0), width=4)
    d.line([(40, 480), (40, 40)], fill=(0, 0, 0), width=4)
    puntos = [(40 + i, 480 - int(300 * (1 - pow(2.718, -i / 120)))) for i in range(0, 720, 4)]
    d.line(puntos, fill=(190, 40, 40), width=5)
    for fila in range(2):
        for col in range(2):
            trozos.append(base.crop((col * 400, fila * 260, (col + 1) * 400, (fila + 1) * 260)))
    for i, trozo in enumerate(trozos):
        fila, col = divmod(i, 2)
        c.drawImage(
            ImageReader(trozo),
            4 * cm + col * 6 * cm, y - 4.5 * cm - fila * 3.9 * cm,
            6 * cm, 3.9 * cm, mask=None,
        )
    c.setFont("Helvetica-Oblique", 9)
    c.drawString(4 * cm, y - 8.9 * cm, "Figura 3: respuesta al escalón")
    c.showPage()


def _pagina_solo_texto(c: canvas.Canvas) -> None:
    """Página 4: solo texto (y el membrete). No debe dar figura."""
    _cabecera(c, "4. Indicadores de producción")
    _parrafos(c, ALTO - 4.2 * cm, [
        "OEE = disponibilidad x rendimiento x calidad. Objetivo de planta: 85 %.",
        "El cuello de botella está en el termofijado, con 9,4 s de los 12 s de ciclo.",
        "La trazabilidad por lote se almacena en una base de datos y se exporta a CSV.",
        "El informe de producción se genera al final de cada turno.",
    ])
    c.showPage()


def _pagina_parrafo_enmarcado(c: canvas.Canvas) -> None:
    """Página 5: un párrafo dentro de un marco. Tampoco es una figura."""
    _cabecera(c, "5. Advertencia de seguridad")
    y = _parrafos(c, ALTO - 4.2 * cm, ["Antes de operar la célula, leer el procedimiento completo."])
    c.setStrokeColorRGB(0.6, 0.1, 0.1)
    c.setLineWidth(1.2)
    c.rect(2.5 * cm, y - 4.6 * cm, 15 * cm, 4 * cm)
    c.setFont("Helvetica", 10.5)
    texto = [
        "La prensa no debe bajar si la barrera óptica detecta presencia en la zona",
        "de carga. El rearme es siempre manual y con doble confirmación desde el",
        "pupitre. Cualquier anomalía debe anotarse en el parte de incidencias del",
        "turno, con la hora exacta y el estado del GRAFCET en ese momento.",
    ]
    yy = y - 1.3 * cm
    for linea in texto:
        c.drawString(2.9 * cm, yy, linea)
        yy -= 0.62 * cm
    c.showPage()


def crear_figuras(ruta: Path) -> None:
    """PDF con los casos difíciles de extracción de figuras."""
    c = canvas.Canvas(str(ruta), pagesize=A4)
    _pagina_grafcet(c)
    _pagina_foto(c)
    _pagina_mosaico(c)
    _pagina_solo_texto(c)
    _pagina_parrafo_enmarcado(c)
    c.save()


def crear_con_indice(ruta: Path) -> None:
    """
    PDF con marcadores de primer y segundo nivel (el índice lateral del lector).

    Es lo que usa `bloques_del_pdf()` para proponer los bloques temáticos, así
    que hace falta un PDF que los traiga. Los subniveles están a propósito: la
    función debe ignorarlos y quedarse solo con los tres bloques grandes.
    """
    c = canvas.Canvas(str(ruta), pagesize=A4)
    ancho, alto = A4
    bloques = [
        ("Transporte neumático", ["Sopladores", "Ciclones"]),
        ("Transporte mecánico", ["Cintas", "Elevadores de cangilones"]),
        ("Trazabilidad y control", ["Lectores", "Integración con el SGA"]),
    ]
    pagina = 0
    for titulo, hijos in bloques:
        c.setFont("Helvetica-Bold", 18)
        c.drawString(2 * cm, alto - 3 * cm, titulo)
        c.setFont("Helvetica", 11)
        c.drawString(2 * cm, alto - 4.2 * cm, f"Contenido del bloque «{titulo}».")
        c.drawString(2 * cm, alto - 5.0 * cm, "El caudal nominal es de 42 toneladas por hora.")
        c.bookmarkPage(f"b{pagina}")
        c.addOutlineEntry(titulo, f"b{pagina}", level=0)
        c.showPage()
        pagina += 1
        for hijo in hijos:
            c.setFont("Helvetica-Bold", 14)
            c.drawString(2 * cm, alto - 3 * cm, hijo)
            c.setFont("Helvetica", 11)
            c.drawString(2 * cm, alto - 4.2 * cm, f"Detalle de {hijo.lower()} dentro de {titulo.lower()}.")
            c.bookmarkPage(f"b{pagina}")
            c.addOutlineEntry(hijo, f"b{pagina}", level=1)
            c.showPage()
            pagina += 1
    c.save()


def crear_escaneado(ruta: Path) -> None:
    """PDF sin texto extraíble: solo rectángulos (simula un escaneo)."""
    c = canvas.Canvas(str(ruta), pagesize=A4)
    ancho, alto = A4
    for i in range(3):
        c.setFillColorRGB(0.85, 0.85, 0.85)
        for fila in range(18):
            c.rect(2 * cm, alto - (4 + fila * 0.8) * cm, 15 * cm, 0.35 * cm, fill=1, stroke=0)
        c.showPage()
    c.save()


PYTHON_DE_PRUEBA = [
    "import numpy as np",
    "",
    "def control_pid(error, kp=1.2, ki=0.5):",
    "    integral = 0.0",
    "    salida = []",
    "    for e in error:",
    "        integral += e",
    "        if integral > 10:",
    "            integral = 10  # anti-windup",
    "        salida.append(kp * e + ki * integral)",
    "    return np.array(salida)",
]
C_DE_PRUEBA = [
    "#include <stdio.h>",
    "int main(void) {",
    "    int i;",
    "    for (i = 0; i < 10; i++) {",
    '        printf("%d\\n", i);',
    "    }",
    "    return 0;",
    "}",
]
MATLAB_DE_PRUEBA = [
    "% Respuesta ante escalon",
    "G = tf(1, [1 2 1]);",
    "t = linspace(0, 10, 100);",
    "y = step(G, t);",
    "plot(t, y); xlabel('t (s)')",
]
TABLA_DE_PRUEBA = [
    ["Controlador", "Kp", "Ti", "Td"],
    ["P", "T/L", "-", "-"],
    ["PI", "0,9 T/L", "L/0,3", "-"],
    ["PID", "1,2 T/L", "2L", "0,5 L"],
]


def crear_codigo(ruta: Path) -> None:
    """Páginas con listados en Courier (sangrados) y una tabla con rejilla."""
    c = canvas.Canvas(str(ruta), pagesize=A4)

    def listado(y: float, lineas: list[str]) -> float:
        c.setFont("Courier", 9.5)
        for linea in lineas:
            if linea:
                c.drawString(3 * cm, y, linea)
            y -= 0.45 * cm
        return y

    _cabecera(c, "1. Control PID en Python")
    y = _parrafos(c, ALTO - 4.2 * cm, ["La función acumula el error y satura la integral:"])
    y = listado(y - 0.4 * cm, PYTHON_DE_PRUEBA)
    _parrafos(c, y - 0.6 * cm, ["La saturación evita que la acción integral se dispare."])
    c.showPage()

    _cabecera(c, "2. C y MATLAB")
    y = _parrafos(c, ALTO - 4.2 * cm, ["Un bucle en C:"])
    y = listado(y - 0.4 * cm, C_DE_PRUEBA)
    y = _parrafos(c, y - 0.6 * cm, ["La misma planta en MATLAB:"])
    listado(y - 0.4 * cm, MATLAB_DE_PRUEBA)
    c.showPage()

    _cabecera(c, "3. Reglas de Ziegler-Nichols")
    y = _parrafos(c, ALTO - 4.2 * cm, ["Parámetros según el tipo de controlador:"]) - 0.4 * cm
    columnas = [3 * cm, 7 * cm, 10 * cm, 13 * cm, 16 * cm]
    alto_fila = 0.7 * cm
    for f, fila in enumerate(TABLA_DE_PRUEBA):
        c.setFont("Helvetica-Bold" if f == 0 else "Helvetica", 10)
        for x, celda in zip(columnas, fila, strict=False):
            c.drawString(x + 0.15 * cm, y - (f + 1) * alto_fila + 0.22 * cm, celda)
    c.setLineWidth(0.8)
    for f in range(len(TABLA_DE_PRUEBA) + 1):
        c.line(columnas[0], y - f * alto_fila, columnas[-1], y - f * alto_fila)
    for x in columnas:
        c.line(x, y, x, y - len(TABLA_DE_PRUEBA) * alto_fila)
    c.showPage()
    c.save()


def crear_referencia(ruta: Path) -> None:
    """Los casos que ya han fallado con documentos reales (ver referencia.py)."""
    c = canvas.Canvas(str(ruta), pagesize=A4)

    def esquema(y: float, bloques: int, pie: str) -> None:
        c.setLineWidth(1.2)
        for i in range(bloques):
            x = 3 * cm + i * 3.6 * cm
            c.setFillColorRGB(0.55 + 0.1 * (i % 3), 0.7, 0.85)
            c.rect(x, y, 3 * cm, 2 * cm, fill=1)
            c.setFillColorRGB(0, 0, 0)
            c.drawString(x + 0.5 * cm, y + 0.9 * cm, f"campo {i + 1}")
            if i:
                c.line(x - 0.6 * cm, y + cm, x, y + cm)
        c.setFont("Helvetica-Oblique", 9)
        c.drawString(5 * cm, y - 0.7 * cm, pie)
        c.setFont("Helvetica", 10)

    def tabla(y: float, filas: list[list[str]]) -> None:
        columnas = [3 * cm, 6 * cm, 10 * cm, 13.5 * cm, 17 * cm]
        for f, fila in enumerate(filas):
            for x, celda in zip(columnas, fila, strict=False):
                c.drawString(x + 0.15 * cm, y - (f + 1) * 0.7 * cm + 0.22 * cm, celda)
        for f in range(len(filas) + 1):
            c.line(columnas[0], y - f * 0.7 * cm, columnas[-1], y - f * 0.7 * cm)
        for x in columnas:
            c.line(x, y, x, y - len(filas) * 0.7 * cm)

    _cabecera(c, "1. Dos figuras en la misma página")
    _parrafos(c, ALTO - 4.2 * cm, ["La figura de arriba es la clase A."])
    esquema(ALTO - 9 * cm, 3, "Figura 1.1 Campos de la clase A")
    _parrafos(c, ALTO - 11.5 * cm, ["La de abajo, con más campos, es la clase B."])
    esquema(ALTO - 17 * cm, 4, "Figura 1.2 Campos de la clase B")
    c.showPage()

    cabecera = ["Clase", "Máscara", "Inicio", "Final"]
    _cabecera(c, "2. Dos tablas parecidas")
    _parrafos(c, ALTO - 4.2 * cm, ["Rangos públicos y privados:"])
    tabla(ALTO - 5.5 * cm, [cabecera, ["A", "255.0.0.0", "0.0.0.0", "127.255.255.255"],
                            ["B", "255.255.0.0", "128.0.0.0", "191.255.255.255"]])
    tabla(ALTO - 10 * cm, [cabecera, ["A", "255.0.0.0", "10.0.0.0", "10.255.255.255"],
                           ["B", "255.255.0.0", "172.16.0.0", "172.31.255.255"]])
    c.showPage()

    _cabecera(c, "3. Un organigrama con sombras")

    def caja(x: float, y: float, texto: str) -> None:
        c.setFillColorRGB(0.6, 0.6, 0.6)
        c.rect(x + 0.15 * cm, y - 0.15 * cm, 3.4 * cm, 1.2 * cm, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        c.rect(x, y, 3.4 * cm, 1.2 * cm, fill=1)
        c.setFillColorRGB(0, 0, 0)
        c.drawString(x + 0.4 * cm, y + 0.45 * cm, texto)

    caja(8.5 * cm, ALTO - 7 * cm, "Modelo")
    for i, texto in enumerate(["Orígenes", "Capas", "Direcciones"]):
        x = 3 * cm + i * 5.5 * cm
        caja(x, ALTO - 10 * cm, texto)
        c.line(x + 1.7 * cm, ALTO - 8.8 * cm, x + 1.7 * cm, ALTO - 8 * cm)
    c.line(4.7 * cm, ALTO - 8 * cm, 15.7 * cm, ALTO - 8 * cm)
    c.line(10.2 * cm, ALTO - 8 * cm, 10.2 * cm, ALTO - 7 * cm)
    c.showPage()
    c.save()


if __name__ == "__main__":
    crear_referencia(SALIDA / "referencia.pdf")
    crear_normal(SALIDA / "apunte.pdf")
    crear_codigo(SALIDA / "codigo.pdf")
    crear_escaneado(SALIDA / "escaneado.pdf")
    crear_figuras(SALIDA / "figuras.pdf")
    crear_con_indice(SALIDA / "con-indice.pdf")
    for p in sorted(SALIDA.iterdir()):
        print(f"{p.name}: {p.stat().st_size / 1024:.0f} KB")
