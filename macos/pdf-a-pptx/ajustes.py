"""
Preferencias de la app y acceso al llavero de macOS.

Las preferencias se guardan con `QSettings`, que en macOS escribe un
`~/Library/Preferences/es.umh.isa.pdf-a-pptx.plist`. **La clave de API no se
guarda ahí**: va al llavero del sistema, que es el sitio correcto para un
secreto, y la app solo pide al llavero lo que necesita cuando va a convertir.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

from PySide6.QtCore import QSettings

from motor import AUTORIA, DIR_PLANTILLAS, DIR_SALIDAS, EFFORT, MAX_TOKENS, MODELO

ORGANIZACION: str = "UMH · Ingeniería de Sistemas y Automática"
DOMINIO: str = "es.umh.isa"
APLICACION: str = "pdf-a-pptx"

# Nombre del secreto en el llavero (Acceso a Llaveros lo muestra con este nombre).
SERVICIO_LLAVERO: str = "pdf-a-pptx · Anthropic API"
CUENTA_LLAVERO: str = "ANTHROPIC_API_KEY"
VARIABLE_CLAVE: str = "ANTHROPIC_API_KEY"

# Valor por defecto de cada preferencia. El tipo de este diccionario manda al
# leer, porque QSettings en macOS devuelve casi todo como texto.
POR_DEFECTO: dict[str, Any] = {
    "carpeta_plantillas": str(DIR_PLANTILLAS),
    "carpeta_salidas": str(DIR_SALIDAS),
    "plantilla": "",
    "modelo": MODELO,
    "effort": EFFORT or "high",
    "max_tokens": MAX_TOKENS,
    "modo": "auto",
    "paginas_por_lote": 12,
    "max_diapositivas": 30,
    "idioma": "español",
    "publico": "alumnado universitario",
    "tono": "docente, claro y concreto",
    "notas": True,
    "indice": True,
    "cierre": True,
    "figuras": False,
    "guardar_guion": False,
    "paginas": "",
    "usar_color": False,
    "color": "",
    "ultima_carpeta_pdf": "",
    "autor_nombre": AUTORIA["nombre"],
    "autor_departamento": AUTORIA["departamento"],
    "autor_email": AUTORIA["email"],
    "autor_leyenda": AUTORIA["leyenda"],
    "recientes": [],
    "abrir_al_terminar": True,
}


class Ajustes:
    """Lectura y escritura de preferencias, con tipos estables."""

    def __init__(self) -> None:
        self._q = QSettings(DOMINIO, APLICACION)

    # ── Valores sueltos ─────────────────────────────────────────────────────

    def obtener(self, clave: str) -> Any:
        """Devuelve la preferencia con el mismo tipo que su valor por defecto."""
        defecto = POR_DEFECTO[clave]
        valor = self._q.value(clave, defecto)
        if isinstance(defecto, bool):
            # QSettings puede devolver "true"/"false" como texto.
            return valor if isinstance(valor, bool) else str(valor).lower() in {"true", "1", "sí", "si"}
        if isinstance(defecto, int):
            try:
                return int(valor)
            except (TypeError, ValueError):
                return defecto
        if isinstance(defecto, list):
            if isinstance(valor, list):
                return valor
            return [valor] if valor else []
        return str(valor) if valor is not None else defecto

    def fijar(self, clave: str, valor: Any) -> None:
        self._q.setValue(clave, valor)

    def guardar_varios(self, valores: dict[str, Any]) -> None:
        for clave, valor in valores.items():
            self.fijar(clave, valor)
        self._q.sync()

    def restablecer(self) -> None:
        """Borra todas las preferencias (la clave del llavero no se toca)."""
        self._q.clear()
        self._q.sync()

    # ── Rutas ───────────────────────────────────────────────────────────────

    def carpeta(self, clave: str) -> Path:
        return Path(str(self.obtener(clave))).expanduser()

    # ── Geometría de la ventana ─────────────────────────────────────────────
    #
    # Va aparte de POR_DEFECTO porque no es una preferencia que el usuario
    # edite: es un QByteArray que guarda y restaura la propia Qt.

    def guardar_geometria(self, datos: Any) -> None:
        self._q.setValue("geometria", datos)

    def leer_geometria(self) -> Any:
        return self._q.value("geometria")

    # ── Lista de ficheros recientes ─────────────────────────────────────────

    def recientes(self) -> list[str]:
        """PDF abiertos últimamente, los más nuevos primero y sin repetir."""
        vistos, limpios = set(), []
        for ruta in self.obtener("recientes"):
            if ruta and ruta not in vistos and Path(ruta).is_file():
                vistos.add(ruta)
                limpios.append(ruta)
        return limpios[:10]

    def anotar_reciente(self, ruta: Path) -> None:
        lista = [str(ruta)] + [r for r in self.recientes() if r != str(ruta)]
        self.fijar("recientes", lista[:10])

    def olvidar_recientes(self) -> None:
        self.fijar("recientes", [])

    # ── Autoría, tal como la espera el motor ────────────────────────────────

    def autoria(self) -> dict[str, str]:
        return {
            "nombre": str(self.obtener("autor_nombre")),
            "departamento": str(self.obtener("autor_departamento")),
            "email": str(self.obtener("autor_email")),
            "leyenda": str(self.obtener("autor_leyenda")),
        }


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ Llavero de macOS                                                         ║
# ╚═══════════════════════════════════════════════════════════════════════════╝
#
# Se usa la orden `security`, que viene con el sistema: así no hace falta
# ninguna dependencia más. En otro sistema operativo estas funciones devuelven
# False y la app se queda con la variable de entorno o el .env.


def hay_llavero() -> bool:
    """¿Está disponible la orden `security` de macOS?"""
    return Path("/usr/bin/security").is_file()


def leer_clave_llavero() -> str:
    """Clave de API guardada en el llavero, o cadena vacía."""
    if not hay_llavero():
        return ""
    try:
        resultado = subprocess.run(
            ["/usr/bin/security", "find-generic-password", "-s", SERVICIO_LLAVERO,
             "-a", CUENTA_LLAVERO, "-w"],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return resultado.stdout.strip() if resultado.returncode == 0 else ""


def guardar_clave_llavero(clave: str) -> tuple[bool, str]:
    """Guarda (o sustituye) la clave en el llavero. Devuelve (bien, mensaje)."""
    if not hay_llavero():
        return False, "El llavero solo está disponible en macOS."
    if not clave.strip():
        return False, "La clave está vacía."
    try:
        resultado = subprocess.run(
            ["/usr/bin/security", "add-generic-password", "-s", SERVICIO_LLAVERO,
             "-a", CUENTA_LLAVERO, "-w", clave.strip(), "-U",
             "-l", SERVICIO_LLAVERO, "-D", "clave de API",
             "-j", "Clave de la API de Anthropic que usa la app pdf-a-pptx"],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"No he podido usar el llavero: {exc}"
    if resultado.returncode != 0:
        return False, resultado.stderr.strip() or "El llavero ha rechazado la operación."
    return True, "Clave guardada en el llavero."


def borrar_clave_llavero() -> tuple[bool, str]:
    """Quita la clave del llavero."""
    if not hay_llavero():
        return False, "El llavero solo está disponible en macOS."
    try:
        resultado = subprocess.run(
            ["/usr/bin/security", "delete-generic-password", "-s", SERVICIO_LLAVERO,
             "-a", CUENTA_LLAVERO],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"No he podido usar el llavero: {exc}"
    if resultado.returncode != 0:
        return False, "No había ninguna clave guardada."
    return True, "Clave borrada del llavero."


def cargar_env(directorio: Path) -> None:
    """Lee un `.env` sencillo (CLAVE=valor) sin pisar lo que ya haya."""
    ruta = directorio / ".env"
    if not ruta.is_file():
        return
    try:
        for linea in ruta.read_text(encoding="utf-8").splitlines():
            linea = linea.strip()
            if not linea or linea.startswith("#") or "=" not in linea:
                continue
            nombre, _, valor = linea.partition("=")
            os.environ.setdefault(nombre.strip(), valor.strip().strip("'\""))
    except OSError:
        pass


def origen_de_la_clave(carpeta_app: Path) -> tuple[str, str]:
    """
    Busca la clave de API y dice de dónde sale.

    Orden: llavero → variable de entorno → `.env` junto a la app. Devuelve
    (clave, origen); si no hay ninguna, ("", "").
    """
    clave = leer_clave_llavero()
    if clave:
        return clave, "el llavero de macOS"
    if os.environ.get(VARIABLE_CLAVE, "").strip():
        return os.environ[VARIABLE_CLAVE].strip(), "la variable de entorno"
    cargar_env(carpeta_app)
    if os.environ.get(VARIABLE_CLAVE, "").strip():
        return os.environ[VARIABLE_CLAVE].strip(), "el fichero .env"
    return "", ""
