"""Permite arrancar con `python -m asistente` (es lo que usa VS Code en launch.json)."""

import sys

from .aplicacion import principal

if __name__ == "__main__":
    sys.exit(principal())
