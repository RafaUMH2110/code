"""
Entrada y salida por consola.

Todo lo que el programa enseña o pregunta pasa por la clase `Terminal`. Así:
  · el resto del código no sabe nada de colores ni de `print`;
  · las pruebas pueden sustituir la consola por una falsa (salida en un
    `StringIO` y respuestas guionizadas), sin tocar el código que se prueba.
"""

from __future__ import annotations

import contextlib
import os
import sys
from collections.abc import Callable, Iterable
from typing import TextIO

with contextlib.suppress(ImportError):  # el historial con flechas funciona donde exista readline (no en Windows)
    import readline  # noqa: F401

# Códigos ANSI. Se aplican solo si la salida es una terminal (ver `Terminal.color`).
_ESTILOS = {
    "tenue": "2",
    "negrita": "1",
    "rojo": "31",
    "verde": "32",
    "amarillo": "33",
    "azul": "34",
    "magenta": "35",
    "cian": "36",
}

LINEA = "─" * 72


class Terminal:
    """La consola: colores, mensajes por tipo, diffs, preguntas y lectura de órdenes."""

    def __init__(
        self,
        color: bool | None = None,
        salida: TextIO | None = None,
        entrada: Callable[[str], str] | None = None,
    ) -> None:
        self.salida = salida or sys.stdout
        if color is None:
            # Color automático: solo en una terminal de verdad y si no se ha pedido lo contrario.
            color = salida is None and sys.stdout.isatty() and "NO_COLOR" not in os.environ
        self.color = color
        self._entrada = entrada or input

    # ── Escritura básica ─────────────────────────────────────────────────────
    def _pintar(self, texto: str, *estilos: str) -> str:
        if not self.color or not estilos:
            return texto
        codigos = ";".join(_ESTILOS[e] for e in estilos)
        return f"\033[{codigos}m{texto}\033[0m"

    def escribir(self, texto: str = "", *estilos: str, fin: str = "\n") -> None:
        """Escribe `texto` (con estilos opcionales) y fuerza la salida inmediata."""
        self.salida.write(self._pintar(texto, *estilos) + fin)
        self.salida.flush()

    # ── Mensajes por tipo ────────────────────────────────────────────────────
    def titulo(self, texto: str) -> None:
        self.escribir()
        self.escribir(LINEA, "tenue")
        self.escribir(texto, "negrita", "cian")
        self.escribir(LINEA, "tenue")

    def info(self, texto: str) -> None:
        self.escribir(texto)

    def tenue(self, texto: str) -> None:
        self.escribir(texto, "tenue")

    def exito(self, texto: str) -> None:
        self.escribir(f"✔ {texto}", "verde")

    def aviso(self, texto: str) -> None:
        self.escribir(f"⚠ {texto}", "amarillo")

    def error(self, texto: str) -> None:
        self.escribir(f"✖ {texto}", "rojo")

    def herramienta(self, nombre: str, detalle: str) -> None:
        """Una línea por cada herramienta que usa el modelo."""
        self.escribir(f"  ▸ {nombre}", "magenta", fin=" ")
        self.escribir(detalle, "tenue")

    def coste(self, texto: str) -> None:
        self.escribir(f"  $ {texto}", "tenue")

    # ── Respuesta del modelo (llega a trozos) ────────────────────────────────
    def texto_modelo(self, trozo: str) -> None:
        """Escribe un trozo de la respuesta según llega (streaming), sin salto de línea."""
        self.salida.write(trozo)
        self.salida.flush()

    def fin_modelo(self) -> None:
        self.escribir()

    # ── Diffs ────────────────────────────────────────────────────────────────
    def diff(self, lineas: Iterable[str]) -> None:
        """Enseña un diff unificado: verde lo que se añade, rojo lo que se quita."""
        for linea in lineas:
            linea = linea.rstrip("\n")
            if linea.startswith("+++") or linea.startswith("---"):
                self.escribir(linea, "negrita")
            elif linea.startswith("+"):
                self.escribir(linea, "verde")
            elif linea.startswith("-"):
                self.escribir(linea, "rojo")
            elif linea.startswith("@@"):
                self.escribir(linea, "cian")
            else:
                self.escribir(linea, "tenue")

    # ── Entrada ──────────────────────────────────────────────────────────────
    def preguntar(self, pregunta: str, opciones: str = "sn", defecto: str = "n") -> str:
        """
        Pregunta de una letra. `opciones` son las letras válidas («snt» = sí/no/todas)
        y `defecto` la que vale con solo pulsar Intro. Devuelve la letra en minúscula.
        """
        letras = "/".join(o.upper() if o == defecto else o for o in opciones)
        while True:
            respuesta = self._entrada(self._pintar(f"{pregunta} [{letras}] ", "amarillo")).strip().lower()
            if not respuesta:
                return defecto
            if respuesta[0] in opciones:
                return respuesta[0]
            self.aviso(f"Responde con una de estas letras: {opciones}")

    def leer_texto(self, pregunta: str) -> str:
        """Una línea libre (puede quedar vacía)."""
        return self._entrada(self._pintar(pregunta, "amarillo")).strip()

    def leer_orden(self, indicador: str = "tú> ") -> str:
        """
        Lee lo que escribe el usuario. Admite mensajes de varias líneas de dos formas:
        terminar una línea con «\\», o abrir y cerrar con una línea que sea solo «\"\"\"».
        """
        primera = self._entrada(self._pintar(indicador, "negrita", "verde"))
        if primera.strip() == '"""':
            lineas: list[str] = []
            while (linea := self._entrada("... ")).strip() != '"""':
                lineas.append(linea)
            return "\n".join(lineas).strip()
        lineas = [primera]
        while lineas[-1].endswith("\\"):
            lineas[-1] = lineas[-1][:-1]
            lineas.append(self._entrada("... "))
        return "\n".join(lineas).strip()
