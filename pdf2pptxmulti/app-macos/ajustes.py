"""
Preferencias de la app y acceso al llavero (macOS y Linux).

Las preferencias se guardan con `QSettings`, que en macOS escribe un
`~/Library/Preferences/es.umh.isa.pdf2pptxmulti.plist`. **La clave de API no se
guarda ahí**: va al llavero del sistema, que es el sitio correcto para un
secreto, y la app solo pide al llavero lo que necesita cuando va a convertir.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from PySide6.QtCore import QSettings

import motor
from motor import AUTORIA, EFFORT, MAX_TOKENS, MODELO, catalogo

ORGANIZACION: str = "UMH · Ingeniería de Sistemas y Automática"
DOMINIO: str = "es.umh.isa"
APLICACION: str = "pdf2pptxmulti"

# Nombre del secreto en el llavero (Acceso a Llaveros lo muestra con este nombre).
# Dentro del servicio hay una cuenta por clave: la principal de cada proveedor se
# llama como su variable (OPENAI_API_KEY…) y las demás «proveedor:nombre».
SERVICIO_LLAVERO: str = "pdf2pptxmulti · API"

# Cómo se llaman las cosas en cada sistema: la interfaz usa estos textos.
ES_MAC: bool = sys.platform == "darwin"
NOMBRE_LLAVERO: str = "el llavero de macOS" if ES_MAC else "el llavero del sistema"
EXPLORADOR: str = "el Finder" if ES_MAC else "el explorador de archivos"

# Valor por defecto de cada preferencia. El tipo de este diccionario manda al
# leer, porque QSettings en macOS devuelve casi todo como texto.
#: Se cambia cuando el tamaño que se abría antes no debe volver a usarse.
CLAVE_GEOMETRIA = "geometria_v3"

POR_DEFECTO: dict[str, Any] = {
    # Vacías a propósito: un programa recién instalado no da por hecho
    # carpetas de nadie. Sin carpeta de plantillas se usan las que trae la
    # app; sin carpeta de salidas, cada presentación se guarda junto a su PDF.
    "carpeta_plantillas": "",
    "carpeta_salidas": "",
    "plantilla": "",
    "modelo": MODELO,
    "letra_ayuda": 0,  # 0: la de partida de la ventana de ayuda
    # El último que usaste de cada proveedor, para volver a él al cambiar.
    "modelo_anthropic": "",
    "modelo_openai": "",
    "modelo_google": "",
    "effort": EFFORT or "high",
    "max_tokens": MAX_TOKENS,
    "detalle_pdf": "auto",  # OpenAI y Google
    "verbosidad": "auto",  # OpenAI
    "servicio": "estandar",  # estandar | flex
    "modo_pro": False,  # OpenAI
    "lotes_paralelo": 0,  # lotes que se redactan a la vez; 0 = automático
    "modo": "auto",
    "paginas_por_lote": 12,
    "max_diapositivas": 0,  # automático
    "idioma": "español",
    "publico": "alumnado universitario",
    "tono": "docente, claro y concreto",
    "notas": True,
    "indice": True,
    "cierre": True,
    "figuras": False,
    "guardar_guion": False,
    "ecuaciones_editables": False,  # al copiar un PowerPoint, las ecuaciones como ecuaciones (usa la API)
    "planificar": False,  # una llamada previa que reparte el contenido
    "verificar": True,  # contrastar cifras y siglas con el PDF y avisar de erratas
    "repasar_guion": False,  # abrir el guion para corregirlo antes de montar
    "guion_de_clase": False,  # .md con las notas del ponente
    "resumen": False,  # .md con lo expuesto, para publicar
    "preguntas": 0,  # preguntas de repaso por bloque (0 = ninguna)
    "preguntas_destino": "diapositivas",  # diapositivas | documento | ambos
    "paginas": "",
    "usar_color": False,
    "color": "",
    "ultima_carpeta_pdf": "",
    "autor_nombre": AUTORIA["nombre"],
    "autor_departamento": AUTORIA["departamento"],
    "autor_email": AUTORIA["email"],
    "autor_leyenda": AUTORIA["leyenda"],
    "figuras_hueco": False,  # dejar un marco vacío en vez de la imagen
    "figuras_vectoriales": False,  # los esquemas vectoriales, además, como SVG
    "instrucciones": "",  # instrucciones adicionales, libres, que se añaden al prompt
    "perfil": "",  # perfil de redacción elegido
    # Clave elegida de cada proveedor; "" = la preferida.
    "clave_anthropic": "",
    "clave_openai": "",
    "clave_google": "",
    "claves_llavero": [],  # «proveedor:nombre» de las claves guardadas en el llavero
    "recientes": [],
    "abrir_al_terminar": True,
    "avisar_al_terminar": True,  # notificación y rebote del Dock si la ventana está en segundo plano
    "asistente_visto": False,  # el asistente de primer uso ya se ha cerrado (terminado o saltado)
    "avanzado_abierto": False,  # sección «Avanzado» del formulario desplegada
    "secciones_abiertas": [],  # las otras secciones plegables que se dejaron abiertas
    "aviso_coste": 0.0,  # avisar si una conversión prevé pasar de X $ (0 = nunca)
    "aviso_coste_mes": 0.0,  # avisar si el mes pasaría de X $ (0 = nunca)
    "tope_coste": 0.0,  # parar la conversión si el gasto llega a X $ (0 = sin tope)
    "letra_registro": 11,  # tamaño de letra del registro, en puntos
    "letra_formulario": 0,  # tamaño de letra del formulario; 0 = la del sistema
    "ajustar_letra": True,  # reducir la letra del formulario si no cabe en la pantalla
}


class Ajustes:
    """Lectura y escritura de preferencias, con tipos estables."""

    def __init__(self) -> None:
        self._q = QSettings(DOMINIO, APLICACION)
        self._migrar()

    def _migrar(self) -> None:
        """
        Pasa a «Automático» el máximo de diapositivas que quedó guardado en 30.

        30 era el valor fijo de versiones anteriores, no una elección: al
        guardarse con cada conversión, tapaba el nuevo valor por defecto (0,
        automático). Se hace una sola vez; después, lo que se elija se respeta.
        """
        if str(self._q.value("migracion_max_auto", "")) == "1":
            return
        if str(self._q.value("max_diapositivas", "")) == "30":
            self._q.remove("max_diapositivas")
        self._q.setValue("migracion_max_auto", "1")
        self._q.sync()

    # ── Valores sueltos ─────────────────────────────────────────────────────

    def obtener(self, clave: str) -> Any:
        """Devuelve la preferencia con el mismo tipo que su valor por defecto."""
        defecto = POR_DEFECTO[clave]
        valor = self._q.value(clave, defecto)
        if isinstance(defecto, bool):
            # QSettings puede devolver "true"/"false" como texto.
            return valor if isinstance(valor, bool) else str(valor).lower() in {"true", "1", "sí", "si"}
        if isinstance(defecto, float):
            try:
                return float(str(valor).replace(",", "."))
            except (TypeError, ValueError):
                return defecto
        if isinstance(defecto, int):
            try:
                return int(str(valor))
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

    def carpeta(self, clave: str) -> Path | None:
        """La carpeta guardada, o None si no se ha puesto ninguna."""
        texto = str(self.obtener(clave)).strip()
        return Path(texto).expanduser() if texto else None

    # ── Geometría de la ventana ─────────────────────────────────────────────
    #
    # Va aparte de POR_DEFECTO porque no es una preferencia que el usuario
    # edite: es un QByteArray que guarda y restaura la propia Qt.

    def guardar_geometria(self, datos: Any) -> None:
        self._q.setValue(CLAVE_GEOMETRIA, datos)

    def leer_geometria(self) -> Any:
        return self._q.value(CLAVE_GEOMETRIA)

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
# ║ Llavero del sistema                                                      ║
# ╚═══════════════════════════════════════════════════════════════════════════╝
#
# Sin dependencias de Python: en macOS se usa la orden `security`, que viene con
# el sistema; en Linux, `secret-tool` (paquete libsecret-tools), que guarda en
# GNOME Keyring o KWallet. Si no hay ninguna, estas funciones devuelven False y
# la app se queda con la variable de entorno o el .env.

AVISO_SIN_LLAVERO: str = (
    "No encuentro la orden security de macOS."
    if ES_MAC
    else "Falta secret-tool (sudo apt install libsecret-tools). Mientras tanto, usa las "
    "variables ANTHROPIC_API_KEY, OPENAI_API_KEY o GEMINI_API_KEY, o un fichero .env."
)
# En Linux el llavero puede pedir la contraseña para desbloquearse: se da tiempo
# a escribirla.
ESPERA_LLAVERO: int = 15 if ES_MAC else 60


def _secret_tool() -> str:
    """Ruta de `secret-tool` en Linux; cadena vacía si no está o no toca."""
    return "" if ES_MAC else (shutil.which("secret-tool") or "")


def hay_llavero() -> bool:
    """¿Hay una orden con la que usar el llavero del sistema?"""
    if ES_MAC:
        return Path("/usr/bin/security").is_file()
    return bool(_secret_tool())


def _orden_llavero(orden: list[str], entrada: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(orden, input=entrada, capture_output=True, text=True, timeout=ESPERA_LLAVERO)


def cuenta_llavero(nombre: str = "", proveedor: str = catalogo.ANTHROPIC) -> str:
    """Con qué «cuenta» se guarda en el llavero la clave de ese proveedor y nombre."""
    return f"{proveedor}:{nombre}" if nombre else catalogo.PROVEEDORES[proveedor].variable


def leer_clave_llavero(nombre: str = "", proveedor: str = catalogo.ANTHROPIC) -> str:
    """Clave de API guardada en el llavero (sin nombre, la principal), o cadena vacía."""
    if not hay_llavero():
        return ""
    cuenta = cuenta_llavero(nombre, proveedor)
    if ES_MAC:
        orden = ["/usr/bin/security", "find-generic-password", "-s", SERVICIO_LLAVERO, "-a", cuenta, "-w"]
    else:
        orden = [_secret_tool(), "lookup", "service", SERVICIO_LLAVERO, "account", cuenta]
    try:
        resultado = _orden_llavero(orden)
    except (OSError, subprocess.SubprocessError):
        return ""
    return resultado.stdout.strip() if resultado.returncode == 0 else ""


def guardar_clave_llavero(
    clave: str, nombre: str = "", proveedor: str = catalogo.ANTHROPIC
) -> tuple[bool, str]:
    """Guarda (o sustituye) una clave en el llavero. Devuelve (bien, mensaje)."""
    if not hay_llavero():
        return False, AVISO_SIN_LLAVERO
    if not clave.strip():
        return False, "La clave está vacía."
    de_quien = catalogo.proveedor_de_clave(clave)
    if de_quien and de_quien != proveedor:
        return False, (
            f"Esa clave parece de {catalogo.nombre_proveedor(de_quien)} y has elegido "
            f"{catalogo.nombre_proveedor(proveedor)}. No la he guardado."
        )
    cuenta = cuenta_llavero(nombre, proveedor)
    etiqueta = f"{SERVICIO_LLAVERO} · {cuenta}"
    entrada = None
    if ES_MAC:
        orden = ["/usr/bin/security", "add-generic-password", "-s", SERVICIO_LLAVERO,
                 "-a", cuenta, "-w", clave.strip(), "-U",
                 "-l", etiqueta,
                 "-D", "clave de API",
                 "-j", f"Clave de la API de {catalogo.nombre_proveedor(proveedor)} que usa pdf2pptxmulti"]
    else:
        # secret-tool lee el secreto por la entrada: no queda a la vista en la
        # lista de procesos.
        orden = [_secret_tool(), "store", f"--label={etiqueta}",
                 "service", SERVICIO_LLAVERO, "account", cuenta]
        entrada = clave.strip()
    try:
        resultado = _orden_llavero(orden, entrada)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"No he podido usar el llavero: {exc}"
    if resultado.returncode != 0:
        return False, resultado.stderr.strip() or "El llavero ha rechazado la operación."
    return True, f"Clave de {catalogo.nombre_proveedor(proveedor)} guardada en el llavero."


def borrar_clave_llavero(nombre: str = "", proveedor: str = catalogo.ANTHROPIC) -> tuple[bool, str]:
    """Quita una clave del llavero."""
    if not hay_llavero():
        return False, AVISO_SIN_LLAVERO
    cuenta = cuenta_llavero(nombre, proveedor)
    if ES_MAC:
        orden = ["/usr/bin/security", "delete-generic-password", "-s", SERVICIO_LLAVERO, "-a", cuenta]
    else:
        # `secret-tool clear` no distingue entre borrar y no encontrar nada.
        if not leer_clave_llavero(nombre, proveedor):
            return False, "No había ninguna clave guardada."
        orden = [_secret_tool(), "clear", "service", SERVICIO_LLAVERO, "account", cuenta]
    try:
        resultado = _orden_llavero(orden)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"No he podido usar el llavero: {exc}"
    if resultado.returncode != 0:
        return False, "No había ninguna clave guardada."
    return True, "Clave borrada del llavero."


def carpeta_de_recursos() -> Path:
    """
    Dónde viven los ficheros que viajan **dentro** de la app: los manuales.

    Sin empaquetar es la carpeta del programa. Empaquetada, PyInstaller los
    deja en una carpeta temporal cuyo camino deja en `sys._MEIPASS`.
    """
    base = getattr(sys, "_MEIPASS", "")
    return Path(base) if base else Path(__file__).resolve().parent


def carpeta_junto_a_la_app() -> Path:
    """
    Dónde mira el usuario: la carpeta que **contiene** la app.

    Es donde tiene sentido buscar un `.env` suyo. Dentro del `.app` no vale:
    va firmado y es de solo lectura, así que nadie pone ahí sus cosas.

    En Linux la app instalada vive en /opt o en ~/.local, donde tampoco se ponen
    ficheros propios: el `.env` va en ~/.config/pdf2pptxmulti/.
    """
    if getattr(sys, "frozen", False):
        if not ES_MAC:
            return Path.home() / ".config" / APLICACION
        try:
            # …/PDF2PPTXMulti.app/Contents/MacOS/PDF2PPTXMulti → la carpeta de arriba
            return Path(sys.executable).resolve().parents[3]
        except IndexError:
            return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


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


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ Varias claves a la vez                                                   ║
# ╚═══════════════════════════════════════════════════════════════════════════╝
#
# Se puede tener más de una cuenta (la del departamento, la personal, una de
# pruebas) y elegir cuál paga cada conversión. El motor ya sabe encontrar las
# del entorno y las del `.env`; aquí se le añaden las del llavero.
#
# El llavero no se puede listar sin pedirle permiso al usuario por cada
# consulta, así que los nombres de las claves guardadas se apuntan en las
# preferencias y el valor se pide por nombre, uno a uno.


def nombres_en_llavero() -> list[tuple[str, str]]:
    """(proveedor, nombre) de las claves con nombre que la app ha guardado en el llavero."""
    pares = []
    for apunte in Ajustes().obtener("claves_llavero"):
        proveedor, _, nombre = str(apunte).partition(":")
        if proveedor in catalogo.PROVEEDORES and nombre.strip():
            pares.append((proveedor, nombre))
    return pares


def anotar_nombre_llavero(nombre: str, proveedor: str = catalogo.ANTHROPIC, quitar: bool = False) -> None:
    """Apunta (o borra) una clave en la lista de las guardadas en el llavero."""
    pares = [par for par in nombres_en_llavero() if par != (proveedor, nombre)]
    if not quitar:
        pares.append((proveedor, nombre))
    Ajustes().fijar("claves_llavero", [f"{p}:{n}" for p, n in sorted(pares)])


def etiqueta_llavero(nombre: str, proveedor: str) -> str:
    """El nombre con que esa clave del llavero aparece en la lista (único por proveedor)."""
    ficha = catalogo.nombre_proveedor(proveedor)
    return f"llavero: {nombre} ({ficha})" if nombre else f"llavero {ficha}"


def nombre_visible(nombre: str) -> str:
    """Cómo se enseña el nombre de una clave: «Llavero…», con mayúscula."""
    return "L" + nombre[1:] if nombre.startswith("llavero") else nombre


def claves_disponibles(carpeta_app: Path, proveedor: str | None = None) -> list[Any]:
    """
    Todas las claves entre las que se puede elegir, la preferida primero.

    Junta las que encuentra el motor (entorno y `.env`) con las del llavero,
    que se le registran antes de preguntar. Devuelve objetos `ClaveApi` del
    motor: tienen `nombre`, `origen`, `proveedor`, `pista` y `descripcion`, y el
    valor nunca se enseña entero. Con `proveedor`, solo las suyas.
    """
    cargar_env(carpeta_app)
    # Primero se lee todo el llavero y después se registra de golpe: mientras
    # tanto, una conversión en marcha sigue viendo las claves de antes.
    pares = [(ficha, "") for ficha in catalogo.PROVEEDORES]
    pares += nombres_en_llavero()
    leidas = [(p, n, leer_clave_llavero(n, p)) for p, n in pares]
    motor.olvidar_claves_externas()
    for de_quien, nombre, valor in leidas:
        if valor:
            motor.registrar_clave(etiqueta_llavero(nombre, de_quien), valor, NOMBRE_LLAVERO, de_quien)

    return list(motor.claves_disponibles(proveedor))


def clave_elegida(carpeta_app: Path, nombre: str, proveedor: str | None = None) -> tuple[str, Any]:
    """
    Valor y ficha de la clave que toca usar con ese proveedor.

    Si el nombre guardado ya no existe (se ha borrado la variable, o se ha
    cambiado de equipo), se cae a la preferida sin dar la lata. Devuelve
    ("", None) si no hay ninguna clave de ese proveedor en ninguna parte.

    Se devuelve la `ClaveApi` entera, y no una frase ya montada, porque cada
    sitio enseña una cosa distinta: la barra de estado solo el nombre, el
    desplegable de preferencias el nombre con su origen.
    """
    disponibles = claves_disponibles(carpeta_app, proveedor)
    if not disponibles:
        return "", None
    elegida = next((c for c in disponibles if c.nombre == nombre), disponibles[0])
    return elegida.valor, elegida


def comprobar_clave(carpeta_app: Path, nombre: str, proveedor: str | None = None) -> tuple[bool, str]:
    """Pregunta a la API si esa clave sirve. No gasta tokens."""
    valor, ficha = clave_elegida(carpeta_app, nombre, proveedor)
    if not valor:
        return False, "No hay ninguna clave configurada."
    return motor.comprobar_clave(valor, ficha.proveedor)
