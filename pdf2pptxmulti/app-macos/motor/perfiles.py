"""
Módulo `perfiles` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from dataclasses import field
from dataclasses import replace
from pathlib import Path
from typing import Any
from typing import Final

from . import configuracion as _configuracion
from .configuracion import (
    carpeta_de_datos,
    carpeta_de_plantillas,
)
from .datos import (
    Config,
    ErrorDeUso,
)

# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 3 quater. PERFILES DE REDACCIÓN                                          ║
# ╚═══════════════════════════════════════════════════════════════════════════╝
#
# Una plantilla dice cómo se ve la presentación; un perfil, cómo está escrita:
# para quién, con qué tono y con qué instrucciones adicionales. Son los parámetros que
# se repiten clase tras clase («alumnos de primero, sin base previa», «máster,
# con criterio de diseño») y que, escribiéndolos a mano cada vez, acaban
# saliendo distintos.
#
# Se guardan como JSON junto a las plantillas, para que viajen con ellas.


@dataclass(slots=True)
class Perfil:
    """Para quién y cómo se redacta: lo que no decide la plantilla."""

    nombre: str = ""
    descripcion: str = ""
    idioma: str = ""
    publico: str = ""
    tono: str = ""
    instrucciones: str = ""  # instrucciones adicionales, libres, que se añaden al prompt
    # Lo que la app de escritorio guarda además: plantilla, figuras, SVG, repaso
    # y extras. El motor no lo usa; lo conserva tal cual para que ida y vuelta
    # por el fichero no lo pierdan.
    opciones: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def desde_json(cls, datos: dict[str, Any], nombre: str) -> Perfil:
        opciones = datos.get("opciones")
        return cls(
            nombre=str(datos.get("nombre") or nombre),
            descripcion=str(datos.get("descripcion") or ""),
            idioma=str(datos.get("idioma") or ""),
            publico=str(datos.get("publico") or ""),
            tono=str(datos.get("tono") or ""),
            instrucciones=str(datos.get("instrucciones") or ""),
            opciones=dict(opciones) if isinstance(opciones, dict) else {},
        )

    def a_json(self) -> dict[str, Any]:
        datos: dict[str, Any] = {
            "nombre": self.nombre,
            "descripcion": self.descripcion,
            "idioma": self.idioma,
            "publico": self.publico,
            "tono": self.tono,
            "instrucciones": self.instrucciones,
        }
        if self.opciones:
            datos["opciones"] = self.opciones
        return datos

    def aplicar(self, cfg: Config) -> None:
        """Vuelca el perfil en la configuración, sin pisar lo que esté vacío."""
        if self.idioma:
            cfg.idioma = self.idioma
        if self.publico:
            cfg.publico = self.publico
        if self.tono:
            cfg.tono = self.tono
        if self.instrucciones:
            cfg.instrucciones = self.instrucciones


# ── Historial de conversiones ────────────────────────────────────────────────
#
# Una línea JSON por conversión, en un fichero que solo crece por el final. Al
# cabo de un cuatrimestre lo que se quiere saber es sencillo: qué convertí, con
# qué modelo, cuánto me costó y dónde quedó, y cuánto llevo este mes.
#
# Append-only y una línea por apunte a propósito: dos conversiones a la vez no
# se pisan, y una línea corrupta se salta sin perder el resto del fichero.

# Tope de apuntes que se guardan. Al pasarse se recortan los más antiguos: un
# historial de dos mil conversiones ya ha dejado de ser un historial.
MAX_APUNTES: Final[int] = 2_000


def carpeta_perfiles() -> Path:
    """Dónde viven los perfiles: junto a las plantillas."""
    propia = carpeta_de_plantillas()
    if propia is not None and propia.is_dir():
        return propia / "perfiles"
    return carpeta_de_datos() / "perfiles"


def _nombre_de_perfil(ruta: Path) -> str:
    """El nombre que lleva dentro el perfil; si no se puede leer, el del fichero."""
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ruta.stem
    if not isinstance(datos, dict):
        return ruta.stem
    return str(datos.get("nombre") or "").strip() or ruta.stem


def perfiles_disponibles() -> dict[str, Path]:
    """
    Nombre → ruta de los perfiles guardados.

    El nombre es el que lleva dentro el JSON, que es como lo escribió quien lo
    guardó («SCTR»), no el del fichero, que va en minúsculas y con guiones
    porque tiene que valer a la vez como nombre de fichero y como argumento de
    `--perfil`. Si dos perfiles distintos se llamaran igual, el segundo se
    queda con el nombre de su fichero para no desaparecer de la lista.
    """
    encontrados: dict[str, Path] = {}
    for carpeta in (carpeta_perfiles(), _configuracion.DIR_PLANTILLAS_LOCAL / "perfiles"):
        if carpeta.is_dir():
            for ruta in sorted(carpeta.glob("*.json")):
                nombre = _nombre_de_perfil(ruta)
                if encontrados.get(nombre, ruta) != ruta:
                    nombre = ruta.stem
                encontrados.setdefault(nombre, ruta)
    return encontrados


def cargar_perfil(nombre: str) -> Perfil:
    """Carga un perfil por nombre o por ruta."""
    if not nombre:
        return Perfil()
    candidatas = [Path(nombre).expanduser()]
    for carpeta in (carpeta_perfiles(), _configuracion.DIR_PLANTILLAS_LOCAL / "perfiles"):
        candidatas += [carpeta / nombre, carpeta / f"{nombre}.json"]
    ruta = next((c for c in candidatas if c.is_file()), None)
    if ruta is None:
        # Puede llegar con el nombre que se lee en la lista («SCTR») en vez del
        # que tiene el fichero («sctr»): se busca también por ahí.
        guardados = perfiles_disponibles()
        buscado = nombre.strip().casefold()
        ruta = guardados.get(nombre) or next(
            (r for n, r in guardados.items() if n.casefold() == buscado), None
        )
    if ruta is None:
        disponibles = ", ".join(perfiles_disponibles()) or "ninguno"
        raise ErrorDeUso(
            f"No encuentro el perfil «{nombre}».\nDisponibles: {disponibles}.\n"
            f"Se buscan en {carpeta_perfiles()}."
        )
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ErrorDeUso(f"El perfil «{ruta.name}» no es un JSON válido: {exc}") from exc
    if not isinstance(datos, dict):
        raise ErrorDeUso(f"El perfil «{ruta.name}» debería ser un objeto JSON.")
    if "perfiles" in datos:
        raise ErrorDeUso(f"«{ruta.name}» es una exportación de perfiles: impórtalo desde la app.")
    return Perfil.desde_json(datos, ruta.stem)


def _nombre_de_fichero(nombre: str) -> str:
    """
    El nombre de un perfil, convertido en algo que valga como nombre de fichero.

    Las tildes y la eñe se reducen a su letra de base antes de limpiar, porque
    si no desaparecían y dejaban agujeros: «Técnico» se guardaba como
    «t-cnico» y «Año 1» como «a-o-1».
    """
    base = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")


def guardar_perfil(perfil: Perfil, destino: Path | None = None) -> Path:
    """Guarda un perfil con el nombre que lleve dentro."""
    nombre = _nombre_de_fichero(perfil.nombre)
    if not nombre:
        raise ErrorDeUso("El perfil necesita un nombre.")
    carpeta = destino or carpeta_perfiles()
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
    except OSError:
        carpeta = _configuracion.DIR_PLANTILLAS_LOCAL / "perfiles"
        carpeta.mkdir(parents=True, exist_ok=True)
    # Si ya existe un perfil que se llama así, se actualiza el suyo aunque su
    # fichero tenga otro nombre: volver a guardar no debe dejar dos perfiles
    # iguales en la lista. Solo vale si vive en esta misma carpeta: los que
    # vienen dentro de la app no se tocan, se copian a la del usuario.
    anterior = perfiles_disponibles().get(perfil.nombre) if destino is None else None
    if anterior is not None and anterior.parent != carpeta:
        anterior = None
    ruta = anterior or carpeta / f"{nombre}.json"
    ruta.write_text(
        json.dumps(perfil.a_json(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return ruta


def borrar_perfil(nombre: str) -> bool:
    """Quita un perfil guardado. Devuelve si había algo que borrar."""
    ruta = perfiles_disponibles().get(nombre)
    if ruta is None:
        return False
    try:
        ruta.unlink()
    except OSError:
        return False
    return True


# ── Exportar e importar ──────────────────────────────────────────────────────
#
# Un único JSON con uno o varios perfiles, para llevarlos a otro equipo, pasarlos
# entre PDF2PPTXGraph y PDF2PPTXMulti o guardar una copia.

FORMATO_PERFILES: Final[str] = "pdf2pptx-perfiles"
MAX_BYTES_PERFILES: Final[int] = 2_000_000
_OPCIONES_SI_NO: Final[tuple[str, ...]] = (
    "figuras", "figuras_hueco", "figuras_vectoriales", "planificar", "repaso",
    "notas", "indice", "cierre", "guion_clase", "resumen",
)


def _opciones_validas(opciones: dict[str, Any]) -> dict[str, Any]:
    """Solo las opciones conocidas y del tipo esperado: el fichero viene de fuera."""
    validas: dict[str, Any] = {
        c: opciones[c] for c in _OPCIONES_SI_NO if isinstance(opciones.get(c), bool)
    }
    for clave in ("plantilla", "preguntas_destino"):
        if isinstance(opciones.get(clave), str):
            validas[clave] = opciones[clave]
    preguntas = opciones.get("preguntas")
    if type(preguntas) is int and 0 <= preguntas <= 1000:
        validas["preguntas"] = preguntas
    return validas


def exportar_perfiles(nombres: list[str], destino: Path) -> int:
    """Escribe en `destino` los perfiles indicados. Devuelve cuántos."""
    perfiles = []
    guardados = perfiles_disponibles()
    for nombre in nombres:
        ruta = guardados.get(nombre)
        perfil = cargar_perfil(str(ruta) if ruta else nombre)
        perfil.nombre = nombre
        perfiles.append(perfil.a_json())
    if not perfiles:
        raise ErrorDeUso("No hay ningún perfil que exportar.")
    contenido = {"formato": FORMATO_PERFILES, "version": 1, "perfiles": perfiles}
    try:
        destino.write_text(
            json.dumps(contenido, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    except OSError as exc:
        raise ErrorDeUso(f"No he podido escribir «{destino.name}»: {exc}") from exc
    return len(perfiles)


def leer_perfiles(origen: Path) -> list[Perfil]:
    """Los perfiles de un fichero exportado (o de uno suelto de la carpeta de perfiles)."""
    try:
        if origen.stat().st_size > MAX_BYTES_PERFILES:
            raise ErrorDeUso(f"«{origen.name}» es demasiado grande para ser de perfiles.")
        datos = json.loads(origen.read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise ErrorDeUso(f"No he podido leer «{origen.name}»: {exc}") from exc
    except (ValueError, RecursionError) as exc:
        raise ErrorDeUso(f"«{origen.name}» no es un JSON válido.") from exc
    if isinstance(datos, dict) and datos.get("formato") == FORMATO_PERFILES:
        lista = datos.get("perfiles")
    else:
        lista = [datos]
    perfiles = []
    for uno in lista if isinstance(lista, list) else []:
        if not isinstance(uno, dict):
            continue
        if not any(c in uno for c in ("publico", "tono", "instrucciones")):
            continue  # otro JSON cualquiera (una plantilla, un guion)
        perfil = Perfil.desde_json(uno, origen.stem)
        perfil.nombre = perfil.nombre.strip()
        perfil.opciones = _opciones_validas(perfil.opciones)
        if _nombre_de_fichero(perfil.nombre):
            perfiles.append(perfil)
    if not perfiles:
        raise ErrorDeUso(f"«{origen.name}» no contiene ningún perfil.")
    return perfiles


def _guardado_como(nombre: str) -> str:
    """El nombre del perfil guardado que chocaría con este (mismo nombre o fichero)."""
    clave = _nombre_de_fichero(nombre)
    return next(
        (n for n, r in perfiles_disponibles().items()
         if n == nombre or _nombre_de_fichero(n) == clave or r.stem == clave),
        "",
    )


def perfiles_repetidos(perfiles: list[Perfil]) -> list[str]:
    """Los que ya existen con otro contenido: hay que preguntar qué hacer con ellos."""
    repetidos = []
    for perfil in perfiles:
        actual = _guardado_como(perfil.nombre)
        if actual and cargar_perfil(str(perfiles_disponibles()[actual])).a_json() != perfil.a_json():
            repetidos.append(perfil.nombre)
    return repetidos


def importar_perfiles(perfiles: list[Perfil], sustituir: bool = False) -> list[str]:
    """
    Guarda los perfiles y devuelve los nombres con los que han quedado.

    Uno idéntico a otro ya guardado se salta. Si el nombre está ocupado por uno
    distinto, lo sustituye o entra como «Nombre (2)».
    """
    importados = []
    for perfil in perfiles:
        actual = _guardado_como(perfil.nombre)
        if actual:
            ruta = perfiles_disponibles()[actual]
            if cargar_perfil(str(ruta)).a_json() == perfil.a_json():
                continue
            if sustituir:
                perfil = replace(perfil, nombre=actual)
            else:
                numero = 2
                while _guardado_como(f"{perfil.nombre} ({numero})"):
                    numero += 1
                perfil = replace(perfil, nombre=f"{perfil.nombre} ({numero})")
        try:
            guardar_perfil(perfil)
        except OSError as exc:
            raise ErrorDeUso(f"No he podido guardar «{perfil.nombre}»: {exc}") from exc
        importados.append(perfil.nombre)
    return importados
