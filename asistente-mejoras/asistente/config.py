"""
Configuración del asistente.

Todos los ajustes viven en un único objeto `Config`. Se construye en capas, de
menos a más prioridad:

    1. valores por defecto (los de los campos de la clase),
    2. el fichero `asistente.toml`,
    3. los argumentos de la línea de órdenes,

y después se puede modificar durante la sesión con las órdenes `/modelo`,
`/tokens`, etc. (por eso la clase NO es inmutable).

También aquí se resuelve qué carpeta es «el código a modificar»: puede ser una
ruta fija o la primera carpeta del workspace de VS Code que no sea el propio
asistente.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

# Carpeta del propio asistente (la que contiene asistente.toml y este paquete).
CARPETA_ASISTENTE: Final[Path] = Path(__file__).resolve().parent.parent
FICHERO_WORKSPACE: Final[str] = "asistente-mejoras.code-workspace"

ESFUERZOS: Final[tuple[str, ...]] = ("low", "medium", "high", "xhigh", "max")

# Lo que el asistente nunca lista, lee ni busca (se le suma lo que pongas en
# `proyecto.ignorar`). Son patrones fnmatch que se comparan con cada componente
# de la ruta: basta con que UNA carpeta o el fichero case.
IGNORAR_SIEMPRE: Final[tuple[str, ...]] = (
    ".git", ".venv*", "venv", "__pycache__", "*.pyc", ".env", ".env.*", ".DS_Store",
    ".mypy_cache", ".ruff_cache", ".pytest_cache", "node_modules", "build", "dist",
    "salidas", "entradas", "sesiones",
    "*.pdf", "*.pptx", "*.png", "*.jpg", "*.jpeg", "*.gif", "*.webp", "*.icns", "*.ico",
    "*.zip", "*.dmg", "*.deb", "*.so", "*.dylib", "*.whl", "*.pkl", "*.sqlite*",
)  # fmt: skip


class ErrorDeConfiguracion(Exception):
    """Un ajuste no válido: se enseña el mensaje tal cual, sin traza."""


@dataclass
class Config:
    """Todos los ajustes. Los valores por defecto sirven si no existe asistente.toml."""

    # ── [modelo] ─────────────────────────────────────────────────────────────
    modelo: str = "claude-sonnet-5-5"
    max_tokens: int = 16_000
    esfuerzo: str | None = "high"  # None = no enviar el parámetro

    # ── [proyecto] ───────────────────────────────────────────────────────────
    carpeta_asistente: Path = CARPETA_ASISTENTE
    objetivo: Path = CARPETA_ASISTENTE.parent
    documentos: Path = CARPETA_ASISTENTE / "documentos"
    contexto: list[Path] = field(default_factory=list)
    espejos: list[tuple[str, str]] = field(default_factory=list)
    ignorar: list[str] = field(default_factory=list)

    # ── [lectura] ────────────────────────────────────────────────────────────
    max_lineas: int = 500
    max_caracteres_resultado: int = 20_000

    # ── [seguridad] ──────────────────────────────────────────────────────────
    confirmar_ediciones: bool = True
    comandos_autorizados: list[str] = field(default_factory=list)
    comandos_permitidos: list[str] = field(default_factory=list)
    entorno_comandos: dict[str, str] = field(default_factory=dict)
    tiempo_maximo_comando: int = 900
    # Intérprete de Python con las dependencias del código objetivo (anthropic, PyQt, ruff…).
    #   "auto"    = busca un .venv en el código objetivo o junto a él (valor por defecto);
    #   "ninguno" = usa el «python3» que haya en el PATH;
    #   una ruta  = ese intérprete.
    python_objetivo: str = "auto"

    # ── [costes] ─────────────────────────────────────────────────────────────
    presupuesto_usd: float = 0.0
    cambio_eur: float = 0.0
    aviso_contexto_tokens: int = 150_000

    # ── [agente] ─────────────────────────────────────────────────────────────
    max_iteraciones: int = 40

    # ── [terminal] ───────────────────────────────────────────────────────────
    # Nombre que aparece en el indicador de entrada («rafa> »).
    nombre_usuario: str = "rafa"
    # Paleta de colores de las salidas: «claro» (fondo claro), «oscuro» o «auto».
    tema: str = "claro"

    # ── [registro] ───────────────────────────────────────────────────────────
    carpeta_sesiones: Path = CARPETA_ASISTENTE / "sesiones"
    max_resultado_log: int = 4_000
    max_diff_traspaso: int = 300
    # Carpeta donde se guarda en Markdown lo que el modelo escribe en pantalla (un .md por
    # turno). None = no guardar. Por defecto, ~/tmp/asistente-mejoras.
    carpeta_markdown: Path | None = field(default_factory=lambda: Path("~/tmp/asistente-mejoras").expanduser())

    # ── [imagenes] ───────────────────────────────────────────────────────────
    # Carpeta de capturas de pantalla (solo lectura; para el modelo es «capturas/»).
    carpeta_capturas: Path = CARPETA_ASISTENTE / "documentos" / "capturas"
    # Tamaño máximo de cada imagen en MB (la API no admite más de 5).
    imagen_max_mb: float = 5.0

    # ── [lote] ───────────────────────────────────────────────────────────────
    carpeta_lotes: Path = CARPETA_ASISTENTE / "lotes"
    # Qué ficheros del código se incluyen en el mensaje de un lote (patrones sobre el nombre).
    lote_incluir: list[str] = field(default_factory=lambda: ["*.py", "*.md", "*.sh", "*.toml"])
    # Tope de caracteres de código que se envían (≈ 3,5 caracteres por token).
    lote_max_caracteres: int = 500_000
    # Segundos entre consultas cuando se espera a que termine un lote.
    lote_espera_segundos: int = 60

    # ── Solo de esta ejecución (no vienen del .toml) ─────────────────────────
    color: bool | None = None  # None = automático (solo si la salida es una terminal)

    # ─────────────────────────────────────────────────────────────────────────
    @property
    def ignorados(self) -> tuple[str, ...]:
        """Patrones a ignorar: los de siempre más los del usuario."""
        return (*IGNORAR_SIEMPRE, *self.ignorar)

    def validar(self) -> None:
        """Comprueba los ajustes; lanza ErrorDeConfiguracion con un mensaje claro."""
        if not self.modelo.strip():
            raise ErrorDeConfiguracion("El nombre del modelo no puede estar vacío.")
        if not 1_000 <= self.max_tokens <= 128_000:
            raise ErrorDeConfiguracion("max_tokens debe estar entre 1000 y 128000.")
        if self.esfuerzo is not None and self.esfuerzo not in ESFUERZOS:
            raise ErrorDeConfiguracion(f"El esfuerzo debe ser uno de {', '.join(ESFUERZOS)} o «ninguno».")
        if not 0.1 <= self.imagen_max_mb <= 5:
            raise ErrorDeConfiguracion("imagenes.max_mb debe estar entre 0,1 y 5 (límite de la API).")
        if self.tema not in ("claro", "oscuro", "auto"):
            raise ErrorDeConfiguracion("terminal.tema debe ser «claro», «oscuro» o «auto».")
        if self.lote_max_caracteres < 10_000:
            raise ErrorDeConfiguracion("lote.max_caracteres debe ser al menos 10000.")
        if self.lote_espera_segundos < 1:
            raise ErrorDeConfiguracion("lote.espera_segundos debe ser al menos 1.")
        if self.max_iteraciones < 1:
            raise ErrorDeConfiguracion("max_iteraciones debe ser al menos 1.")
        if self.presupuesto_usd < 0:
            raise ErrorDeConfiguracion("El presupuesto no puede ser negativo.")
        if (
            self.python_objetivo not in ("", "auto", "ninguno")
            and not Path(self.python_objetivo).expanduser().is_file()
        ):
            raise ErrorDeConfiguracion(mensaje_python_inexistente(self.python_objetivo, self.pythons_candidatos()))
        if not self.objetivo.is_dir():
            raise ErrorDeConfiguracion(
                f"No encuentro la carpeta del código a modificar: {self.objetivo}\n"
                "Revisa «objetivo» en asistente.toml o la carpeta del workspace."
            )

    def pythons_candidatos(self) -> list[Path]:
        """Los intérpretes de entornos virtuales que se encuentran en el código objetivo (para ayudar a elegir)."""
        relativos = (Path(".venv/bin/python"), Path(".venv/Scripts/python.exe"), Path("venv/bin/python"))
        encontrados: list[Path] = []
        for base in (self.objetivo, self.objetivo.parent):
            for relativo in relativos:
                ruta = base / relativo
                if ruta.is_file() and ruta not in encontrados:
                    encontrados.append(ruta)
        return encontrados

    def python_efectivo(self) -> Path | None:
        """
        El intérprete con el que se lanzan las órdenes, o None si se usa el del PATH.

        En modo «auto» se prueban, por este orden, los entornos virtuales habituales del
        código objetivo: `.venv` dentro de él, `.venv` en su carpeta padre y `venv`.
        """
        if self.python_objetivo == "ninguno":
            return None
        if self.python_objetivo not in ("", "auto"):
            return Path(self.python_objetivo).expanduser()
        relativos = (Path(".venv/bin/python"), Path(".venv/Scripts/python.exe"), Path("venv/bin/python"))
        for base in (self.objetivo, self.objetivo.parent):
            for relativo in relativos:
                if (base / relativo).is_file():
                    return base / relativo
        return None

    def resumen(self) -> list[str]:
        """Los ajustes principales, en líneas legibles (para /config y el traspaso)."""
        return [
            f"Modelo: {self.modelo}",
            f"max_tokens: {self.max_tokens:,}",
            f"Esfuerzo: {self.esfuerzo or 'ninguno'}",
            f"Código objetivo: {self.objetivo}",
            f"Documentos: {self.documentos}",
            f"Confirmar ediciones: {'sí' if self.confirmar_ediciones else 'no'}",
            f"Presupuesto de la sesión: {f'${self.presupuesto_usd:.2f}' if self.presupuesto_usd else 'sin tope'}",
            f"Iteraciones máximas por mensaje: {self.max_iteraciones}",
            f"Nombre en el indicador: {self.nombre_usuario}",
            f"Tema de colores: {self.tema}",
            f"Capturas de pantalla en: {self.carpeta_capturas}",
            f"Markdown guardado en: {self.carpeta_markdown or '(no se guarda)'}",
            f"Python para las órdenes: {self.python_efectivo() or '(el del PATH: ' + (shutil.which('python3') or '¿?') + ')'}",
        ]


# ══════════════════════════════════════════════════════════════════════════════
#  Lectura del workspace de VS Code
# ══════════════════════════════════════════════════════════════════════════════
def leer_jsonc(texto: str) -> Any:
    """
    Lee JSON «con comentarios» (el formato de los .code-workspace de VS Code).

    Quita los comentarios `//` y `/* */` respetando lo que haya dentro de cadenas,
    y las comas finales, y entrega el resultado a `json.loads`.
    """
    salida: list[str] = []
    i, n, en_cadena = 0, len(texto), False
    while i < n:
        c = texto[i]
        if en_cadena:
            salida.append(c)
            if c == "\\" and i + 1 < n:  # carácter escapado: se copia tal cual
                salida.append(texto[i + 1])
                i += 2
                continue
            if c == '"':
                en_cadena = False
            i += 1
        elif c == '"':
            en_cadena = True
            salida.append(c)
            i += 1
        elif texto.startswith("//", i):
            fin = texto.find("\n", i)
            i = n if fin == -1 else fin
        elif texto.startswith("/*", i):
            fin = texto.find("*/", i + 2)
            i = n if fin == -1 else fin + 2
        else:
            salida.append(c)
            i += 1
    return json.loads(re.sub(r",(\s*[}\]])", r"\1", "".join(salida)))


def objetivo_del_workspace(carpeta_asistente: Path = CARPETA_ASISTENTE) -> Path:
    """
    Devuelve la carpeta del código a modificar según el .code-workspace.

    Se salta la carpeta del propio asistente. Si alguna se llama «Objetivo…», esa
    tiene preferencia; si no, vale la primera que quede.
    """
    ruta = carpeta_asistente / FICHERO_WORKSPACE
    if not ruta.is_file():
        raise ErrorDeConfiguracion(f"No encuentro el workspace {ruta}.")
    try:
        carpetas = leer_jsonc(ruta.read_text(encoding="utf-8")).get("folders", [])
    except (OSError, ValueError) as exc:
        raise ErrorDeConfiguracion(f"No puedo leer {ruta.name}: {exc}") from exc

    candidatas: list[tuple[str, Path]] = []
    for entrada in carpetas:
        destino = (ruta.parent / str(entrada.get("path", "."))).resolve()
        if destino != carpeta_asistente.resolve():
            candidatas.append((str(entrada.get("name", "")), destino))
    if not candidatas:
        raise ErrorDeConfiguracion(
            f"El workspace {ruta.name} solo tiene la carpeta del asistente: añade la del código a modificar."
        )
    for nombre, destino in candidatas:
        if nombre.lower().startswith("objetivo"):
            return destino
    return candidatas[0][1]


def cargar_env(carpeta: Path = CARPETA_ASISTENTE) -> None:
    """
    Carga `.env` (líneas CLAVE=valor) en el entorno, sin pisar lo que ya esté definido.

    Es un lector mínimo para no depender de python-dotenv.
    """
    ruta = carpeta / ".env"
    if not ruta.is_file():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, _, valor = linea.partition("=")
        os.environ.setdefault(clave.strip(), valor.strip().strip("\"'"))


# ══════════════════════════════════════════════════════════════════════════════
#  Construcción de la configuración
# ══════════════════════════════════════════════════════════════════════════════
def ruta_probable(texto: str) -> str | None:
    """
    Si una ruta trae dos rutas pegadas («~/Programas//Users/rafa/…»), devuelve la última,
    que casi siempre es la buena. Si no hay nada que corregir, devuelve None.
    """
    marca = max(texto.rfind("/Users/"), texto.rfind("/home/"), texto.rfind("/opt/"))
    if marca <= 0:
        return None
    antes = texto[:marca]
    # Hay una ruta pegada si lo que precede a la marca ya es una ruta que termina en «/».
    if antes.endswith("/"):
        return texto[marca:]
    return None


def mensaje_python_inexistente(texto: str, candidatos: list[Path]) -> str:
    """Explica por qué no vale la ruta y qué intérpretes sí existen."""
    lineas = [f"No existe el intérprete «{texto}»."]
    probable = ruta_probable(texto)
    if probable:
        lineas.append(f"¿Quisiste decir «{probable}»? Parece que la ruta se pegó dos veces.")
    if candidatos:
        lineas.append("Intérpretes encontrados en el proyecto:")
        lineas += [f"  {c}" for c in candidatos]
        lineas.append("Usa uno de ellos con /python RUTA.")
    else:
        lineas.append(
            "No encuentro ningún .venv en el código objetivo. Créalo con el Python del proyecto "
            "(ver «Pruebas y entorno de Python» en el manual de uso) y vuelve a intentarlo."
        )
    return "\n".join(lineas)


def carpeta_o_nada(base: Path, texto: str) -> Path | None:
    """Una carpeta de salida: vacía o «no» significa «no guardar» (None)."""
    if texto.strip().lower() in ("", "no", "off", "ninguna", "ninguno"):
        return None
    return _ruta(base, texto)


def _ruta(base: Path, texto: str) -> Path:
    """Una ruta del .toml: absoluta tal cual, relativa respecto a la carpeta del asistente."""
    ruta = Path(texto).expanduser()
    return (ruta if ruta.is_absolute() else base / ruta).resolve()


def cargar_config(
    fichero: Path | None = None,
    cambios: dict[str, Any] | None = None,
    carpeta_asistente: Path = CARPETA_ASISTENTE,
) -> Config:
    """
    Construye la configuración: valores por defecto, luego el .toml y al final `cambios`
    (lo que venga de la línea de órdenes; solo se aplican las claves con valor).
    """
    fichero = fichero or carpeta_asistente / "asistente.toml"
    datos: dict[str, Any] = {}
    if fichero.is_file():
        try:
            datos = tomllib.loads(fichero.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError) as exc:
            raise ErrorDeConfiguracion(f"No puedo leer {fichero}: {exc}") from exc

    cfg = Config(carpeta_asistente=carpeta_asistente)
    cfg.documentos = carpeta_asistente / "documentos"
    cfg.carpeta_sesiones = carpeta_asistente / "sesiones"

    modelo = datos.get("modelo", {})
    cfg.modelo = str(modelo.get("nombre", cfg.modelo))
    cfg.max_tokens = int(modelo.get("max_tokens", cfg.max_tokens))
    esfuerzo = str(modelo.get("esfuerzo", cfg.esfuerzo or "ninguno")).lower()
    cfg.esfuerzo = None if esfuerzo in ("ninguno", "none", "") else esfuerzo

    proyecto = datos.get("proyecto", {})
    objetivo = str(proyecto.get("objetivo", "workspace"))
    cfg.objetivo = (
        objetivo_del_workspace(carpeta_asistente) if objetivo == "workspace" else _ruta(carpeta_asistente, objetivo)
    )
    cfg.documentos = _ruta(carpeta_asistente, str(proyecto.get("documentos", "documentos")))
    cfg.contexto = [_ruta(carpeta_asistente, str(p)) for p in proyecto.get("contexto", [])]
    cfg.espejos = [(str(a), str(b)) for a, b in proyecto.get("espejos", [])]
    cfg.ignorar = [str(p) for p in proyecto.get("ignorar", [])]

    lectura = datos.get("lectura", {})
    cfg.max_lineas = int(lectura.get("max_lineas", cfg.max_lineas))
    cfg.max_caracteres_resultado = int(lectura.get("max_caracteres_resultado", cfg.max_caracteres_resultado))

    seguridad = datos.get("seguridad", {})
    cfg.confirmar_ediciones = bool(seguridad.get("confirmar_ediciones", cfg.confirmar_ediciones))
    cfg.comandos_autorizados = [str(c) for c in seguridad.get("comandos_autorizados", [])]
    cfg.comandos_permitidos = [str(c) for c in seguridad.get("comandos_permitidos", [])]
    cfg.entorno_comandos = {str(k): str(v) for k, v in seguridad.get("entorno", {}).items()}
    cfg.tiempo_maximo_comando = int(seguridad.get("tiempo_maximo_comando", cfg.tiempo_maximo_comando))
    cfg.python_objetivo = str(seguridad.get("python_objetivo", cfg.python_objetivo)).strip() or "auto"

    costes = datos.get("costes", {})
    cfg.presupuesto_usd = float(costes.get("presupuesto_usd", cfg.presupuesto_usd))
    cfg.cambio_eur = float(costes.get("cambio_eur", cfg.cambio_eur))
    cfg.aviso_contexto_tokens = int(costes.get("aviso_contexto_tokens", cfg.aviso_contexto_tokens))

    cfg.max_iteraciones = int(datos.get("agente", {}).get("max_iteraciones", cfg.max_iteraciones))

    cfg.nombre_usuario = (
        str(datos.get("terminal", {}).get("nombre_usuario", cfg.nombre_usuario)).strip() or cfg.nombre_usuario
    )

    cfg.tema = str(datos.get("terminal", {}).get("tema", cfg.tema)).strip().lower() or cfg.tema

    registro = datos.get("registro", {})
    cfg.carpeta_sesiones = _ruta(carpeta_asistente, str(registro.get("carpeta", "sesiones")))
    cfg.max_resultado_log = int(registro.get("max_resultado_log", cfg.max_resultado_log))
    cfg.max_diff_traspaso = int(registro.get("max_diff_traspaso", cfg.max_diff_traspaso))
    if "carpeta_markdown" in registro:
        cfg.carpeta_markdown = carpeta_o_nada(carpeta_asistente, str(registro["carpeta_markdown"]))

    imagenes = datos.get("imagenes", {})
    cfg.carpeta_capturas = _ruta(carpeta_asistente, str(imagenes.get("carpeta", "documentos/capturas")))
    cfg.imagen_max_mb = float(imagenes.get("max_mb", cfg.imagen_max_mb))

    lote = datos.get("lote", {})
    cfg.carpeta_lotes = _ruta(carpeta_asistente, str(lote.get("carpeta", "lotes")))
    cfg.lote_incluir = [str(p) for p in lote.get("incluir", cfg.lote_incluir)]
    cfg.lote_max_caracteres = int(lote.get("max_caracteres", cfg.lote_max_caracteres))
    cfg.lote_espera_segundos = int(lote.get("espera_segundos", cfg.lote_espera_segundos))

    # Línea de órdenes: solo cuenta lo que se haya indicado de verdad.
    for clave, valor in (cambios or {}).items():
        if valor is None:
            continue
        if clave == "esfuerzo":
            valor = None if str(valor).lower() in ("ninguno", "none") else str(valor).lower()
        if clave == "carpeta_markdown":
            valor = carpeta_o_nada(Path.cwd(), str(valor))
        if clave == "python_objetivo":
            valor = str(valor).strip() or "auto"
        if clave == "carpeta_capturas":
            valor = _ruta(Path.cwd(), str(valor))
        if clave == "tema":
            valor = str(valor).strip().lower()
        if clave == "nombre_usuario":
            valor = str(valor).strip() or cfg.nombre_usuario
        if clave == "objetivo":
            valor = _ruta(Path.cwd(), str(valor))
        setattr(cfg, clave, valor)

    cfg.validar()
    return cfg
