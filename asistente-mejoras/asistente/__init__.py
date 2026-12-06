"""
Asistente de mejoras
====================

Programa de terminal que lee el código de otro proyecto (por defecto, el que
está en el workspace de VS Code junto a este), analiza un documento de mejoras
y propone —y, con tu permiso, aplica— modificaciones usando la API de Anthropic.

Mapa del paquete (de lo más básico a lo más alto):

    config        Ajustes: valores por defecto + asistente.toml + línea de órdenes.
    costes        Tabla de precios, contador de tokens y cálculo del coste.
    terminal      Toda la entrada/salida por consola (colores, diffs, preguntas).
    raices        Qué carpetas puede ver el modelo y cuáles puede escribir.
    registro      Registro detallado de la sesión y fichero de traspaso.
    herramientas  Lo que el modelo puede hacer: listar, leer, buscar, editar…
    cliente       Llamadas a la API con streaming, reintentos y coste.
    agente        El bucle «modelo → herramientas → modelo» de cada turno.
    comandos      Órdenes que escribes tú con «/» (/modelo, /coste, /traspaso…).
    aplicacion    Punto de entrada: argumentos, arranque y bucle de la consola.
"""

VERSION = "1.0.0"
