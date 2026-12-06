"""
Guarda en ficheros Markdown lo que el modelo escribe en pantalla.

Cada turno (lo que contesta el modelo a un mensaje tuyo, incluidos los comentarios que
hace entre herramienta y herramienta) se guarda como un fichero `.md` independiente en una
carpeta fija, por defecto `~/tmp/asistente-mejoras/`, para poder abrirlo en VS Code, pegarlo
en un documento o consultarlo después sin buscar en el registro de la sesión.

Nombre de cada fichero: `<id de la sesión>_t<NN>.md`, p. ej. `2026-12-06_190512_t03.md`.
El contenido es el texto del modelo tal cual, sin añadidos: ya es Markdown.

Un fallo al escribir (disco lleno, permisos…) nunca interrumpe el trabajo: se avisa una
sola vez y se sigue sin guardar.
"""

from __future__ import annotations

from pathlib import Path

from .terminal import Terminal


class ExportadorMarkdown:
    """Escribe un `.md` por turno en `carpeta`; con `carpeta=None` no hace nada."""

    def __init__(self, carpeta: Path | None, sesion: str, terminal: Terminal) -> None:
        self.carpeta = carpeta
        self.sesion = sesion
        self.terminal = terminal
        self._avisado = False  # para no repetir el aviso de error en cada turno

    def _siguiente_numero(self) -> int:
        """
        Número del próximo turno. Se cuenta lo que ya hay en disco, así una sesión
        reanudada (mismo id) sigue la numeración en lugar de pisar los ficheros previos.
        """
        assert self.carpeta is not None
        return len(list(self.carpeta.glob(f"{self.sesion}_t*.md"))) + 1

    def guardar_con_nombre(self, nombre: str, contenido: str) -> Path | None:
        """Guarda `contenido` como `<nombre>.md` (p. ej. el resultado de un lote), sin numerar."""
        if self.carpeta is None or not contenido.strip():
            return None
        try:
            self.carpeta.mkdir(parents=True, exist_ok=True)
            ruta = self.carpeta / f"{nombre}.md"
            ruta.write_text(contenido.strip() + "\n", encoding="utf-8")
        except OSError as exc:
            if not self._avisado:
                self.terminal.aviso(f"No puedo guardar el Markdown en {self.carpeta}: {exc}")
                self._avisado = True
            return None
        return ruta

    def guardar_turno(self, textos: list[str]) -> Path | None:
        """Guarda los textos del turno (en orden) y devuelve la ruta, o None si no hay nada que guardar."""
        contenido = "\n\n".join(t.strip() for t in textos if t.strip())
        if self.carpeta is None or not contenido:
            return None
        try:
            self.carpeta.mkdir(parents=True, exist_ok=True)
            ruta = self.carpeta / f"{self.sesion}_t{self._siguiente_numero():02d}.md"
            ruta.write_text(contenido + "\n", encoding="utf-8")
        except OSError as exc:
            if not self._avisado:
                self.terminal.aviso(f"No puedo guardar el Markdown en {self.carpeta}: {exc}")
                self._avisado = True
            return None
        return ruta
