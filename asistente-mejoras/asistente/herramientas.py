"""
Las herramientas que el modelo puede usar.

El modelo no toca el disco directamente: pide una herramienta («leer este
fichero», «aplica esta edición») y este módulo la ejecuta y le devuelve el
resultado como texto. Eso permite poner controles en un único sitio:

    · Solo lectura:  listar, leer, buscar.
    · Escritura:     editar, crear. Siempre dentro de «codigo/», enseñando el
                     diff y pidiendo confirmación (salvo que se desactive).
    · Órdenes:       ejecutar, solo las que permita asistente.toml, sin shell.
    · Memoria:       anotar decisiones y pendientes para el traspaso.

Cada herramienta devuelve un `Resultado`. Los errores esperados (ruta mala,
texto no encontrado…) NO son excepciones: se devuelven con `error=True` para que
el modelo lea el motivo y lo corrija en su siguiente intento.
"""

from __future__ import annotations

import difflib
import os
import re
import shlex
import shutil
import subprocess
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from xml.etree import ElementTree

from .config import Config
from .imagenes import ErrorDeImagen, preparar_imagen
from .raices import CAPTURAS, CODIGO, ErrorDeRuta, Raices, RutaResuelta
from .registro import TIPOS_NOTA, Edicion, Nota, Orden, Registro
from .terminal import Terminal


@dataclass
class Resultado:
    """Lo que se le devuelve al modelo tras usar una herramienta."""

    texto: str
    error: bool = False
    imagenes: list[dict[str, Any]] = field(default_factory=list)  # bloques de imagen para el modelo


# ══════════════════════════════════════════════════════════════════════════════
#  Definiciones (lo que ve el modelo)
# ══════════════════════════════════════════════════════════════════════════════
def _ruta_param(descripcion: str) -> dict[str, Any]:
    return {"type": "string", "description": descripcion}


DEFINICIONES: list[dict[str, Any]] = [
    {
        "name": "listar",
        "description": (
            "Lista las carpetas y ficheros de una ruta como un árbol. Úsala para orientarte. "
            "Las rutas empiezan por «codigo/» (el proyecto) o «docs/» (documentos de mejoras, solo lectura)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "ruta": _ruta_param("Carpeta a listar, p. ej. «codigo/cli». Por defecto «codigo»."),
                "profundidad": {"type": "integer", "description": "Niveles de carpetas (1-4). Por defecto 2."},
            },
        },
    },
    {
        "name": "leer",
        "description": (
            "Lee un fichero de texto con números de línea. Para ficheros largos pide un tramo con "
            "«desde» y «hasta». Admite también .docx. Lee siempre antes de editar."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "ruta": _ruta_param("Fichero a leer, p. ej. «codigo/app-macos/motor/guion.py» o «docs/mejoras.md»."),
                "desde": {"type": "integer", "description": "Primera línea (empieza en 1)."},
                "hasta": {"type": "integer", "description": "Última línea."},
            },
            "required": ["ruta"],
        },
    },
    {
        "name": "ver_imagen",
        "description": (
            "Abre una imagen (captura de pantalla) para verla. Las capturas están en «capturas/» "
            "(PNG, JPG, GIF o WebP); también sirve una imagen de «docs/» o «codigo/». Úsala cuando "
            "Rafa hable de una captura o de lo que se ve en pantalla: no supongas su contenido."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"ruta": _ruta_param("Imagen a ver, p. ej. «capturas/diseno.png».")},
            "required": ["ruta"],
        },
    },
    {
        "name": "buscar",
        "description": (
            "Busca una expresión regular en los ficheros de texto bajo una ruta. Devuelve fichero:línea: texto. "
            "Útil para localizar definiciones y usos antes de leer o editar."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "patron": {"type": "string", "description": "Expresión regular (sin distinguir mayúsculas)."},
                "ruta": _ruta_param("Dónde buscar. Por defecto «codigo»."),
                "extension": {"type": "string", "description": "Limitar a una extensión, p. ej. «.py»."},
            },
            "required": ["patron"],
        },
    },
    {
        "name": "editar",
        "description": (
            "Reemplaza un fragmento EXACTO de un fichero de «codigo/». «antiguo» debe aparecer una sola vez "
            "(incluye líneas de alrededor para que sea único) y respetar la sangría. Se enseña el diff y el "
            "usuario confirma. Haz ediciones pequeñas y coherentes."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "ruta": _ruta_param("Fichero a modificar, dentro de «codigo/»."),
                "antiguo": {"type": "string", "description": "Texto actual, exacto y único."},
                "nuevo": {"type": "string", "description": "Texto que lo sustituye."},
                "motivo": {"type": "string", "description": "Una frase: por qué se hace este cambio."},
            },
            "required": ["ruta", "antiguo", "nuevo", "motivo"],
        },
    },
    {
        "name": "crear",
        "description": "Crea un fichero NUEVO en «codigo/» (falla si ya existe: para cambiarlo usa «editar»).",
        "input_schema": {
            "type": "object",
            "properties": {
                "ruta": _ruta_param("Fichero a crear, dentro de «codigo/»."),
                "contenido": {"type": "string", "description": "Contenido completo."},
                "motivo": {"type": "string", "description": "Una frase: para qué sirve."},
            },
            "required": ["ruta", "contenido", "motivo"],
        },
    },
    {
        "name": "ejecutar",
        "description": (
            "Ejecuta una orden dentro de «codigo/» (pruebas, ruff, mypy, git status…). Sin shell: nada de «&&», "
            "«|» ni redirecciones. Solo valen las órdenes que permita la configuración; si no, se rechaza."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "comando": {"type": "string", "description": "Orden completa, p. ej. «ruff check cli»."},
                "motivo": {"type": "string", "description": "Una frase: qué se comprueba."},
            },
            "required": ["comando", "motivo"],
        },
    },
    {
        "name": "anotar",
        "description": (
            "Deja constancia para el traspaso de la sesión: una decisión tomada, algo hecho, algo pendiente o "
            "una idea. Úsala al terminar cada paso importante: es lo que permitirá retomar el trabajo."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "tipo": {"type": "string", "enum": list(TIPOS_NOTA)},
                "titulo": {"type": "string", "description": "Título corto."},
                "texto": {"type": "string", "description": "Detalle suficiente para retomarlo sin contexto."},
            },
            "required": ["tipo", "titulo", "texto"],
        },
    },
]


# ══════════════════════════════════════════════════════════════════════════════
#  Implementación
# ══════════════════════════════════════════════════════════════════════════════
# Líneas del final de la salida que se enseñan en pantalla cuando una orden falla.
LINEAS_ERROR_VISIBLES = 15


class Herramientas:
    """Ejecuta las herramientas pedidas por el modelo, con las comprobaciones de seguridad."""

    def __init__(self, cfg: Config, raices: Raices, registro: Registro, terminal: Terminal) -> None:
        self.cfg = cfg
        self.raices = raices
        self.registro = registro
        self.terminal = terminal
        # «todas» en la pregunta de confirmación: se aceptan las ediciones restantes de la sesión.
        self.aceptar_todo = not cfg.confirmar_ediciones
        self._despacho: dict[str, Callable[[dict[str, Any]], Resultado]] = {
            "listar": self._listar,
            "leer": self._leer,
            "ver_imagen": self._ver_imagen,
            "buscar": self._buscar,
            "editar": self._editar,
            "crear": self._crear,
            "ejecutar": self._ejecutar,
            "anotar": self._anotar,
        }

    # ── Entrada única ────────────────────────────────────────────────────────
    def ejecutar(self, nombre: str, entrada: dict[str, Any]) -> Resultado:
        """Ejecuta una herramienta por su nombre; nunca lanza: los fallos vuelven como error."""
        funcion = self._despacho.get(nombre)
        if funcion is None:
            return Resultado(f"No existe la herramienta «{nombre}».", error=True)
        self.terminal.herramienta(nombre, self._detalle(nombre, entrada))
        try:
            resultado = funcion(entrada)
        except ErrorDeRuta as exc:
            resultado = Resultado(str(exc), error=True)
        except (KeyError, TypeError, ValueError) as exc:
            resultado = Resultado(f"Parámetros no válidos para «{nombre}»: {exc!r}", error=True)
        except OSError as exc:
            resultado = Resultado(f"Error del sistema de ficheros: {exc}", error=True)
        resultado.texto = self._limitar(resultado.texto)
        self.registro.evento(
            "herramienta",
            nombre=nombre,
            entrada=self._entrada_para_log(entrada),
            error=resultado.error,
            resultado=self.registro.recortado(resultado.texto),
            caracteres=len(resultado.texto),
            imagenes=len(resultado.imagenes),  # el contenido de la imagen no se guarda en el registro
        )
        return resultado

    # ── Utilidades ───────────────────────────────────────────────────────────
    @staticmethod
    def _detalle(nombre: str, entrada: dict[str, Any]) -> str:
        """Resumen de una línea de lo que se va a hacer, para la consola."""
        if nombre == "ejecutar":
            return str(entrada.get("comando", ""))
        if nombre == "buscar":
            return f"«{entrada.get('patron', '')}» en {entrada.get('ruta', 'codigo')}"
        if nombre == "anotar":
            return f"{entrada.get('tipo', '')}: {entrada.get('titulo', '')}"
        tramo = ""
        if entrada.get("desde") or entrada.get("hasta"):
            tramo = f"  [{entrada.get('desde', 1)}-{entrada.get('hasta', '…')}]"
        return f"{entrada.get('ruta', '')}{tramo}"

    def _entrada_para_log(self, entrada: dict[str, Any]) -> dict[str, Any]:
        """Los textos largos de la entrada (p. ej. el contenido de un fichero) se recortan."""
        return {k: self.registro.recortado(v) if isinstance(v, str) else v for k, v in entrada.items()}

    def _limitar(self, texto: str) -> str:
        """Recorta resultados enormes, conservando el principio y el final, y avisa."""
        tope = self.cfg.max_caracteres_resultado
        if len(texto) <= tope:
            return texto
        mitad = tope // 2
        omitidos = len(texto) - tope
        return f"{texto[:mitad]}\n… [{omitidos:,} caracteres omitidos: pide un tramo más concreto] …\n{texto[-mitad:]}"

    @staticmethod
    def _leer_texto(ruta: RutaResuelta) -> str:
        """Lee un fichero de texto (o un .docx). Lanza ValueError si es binario."""
        if ruta.absoluta.suffix.lower() == ".docx":
            with zipfile.ZipFile(ruta.absoluta) as z:
                raiz = ElementTree.fromstring(z.read("word/document.xml"))
            ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            parrafos = ("".join(t.text or "" for t in p.iter(f"{ns}t")) for p in raiz.iter(f"{ns}p"))
            return "\n".join(parrafos)
        datos = ruta.absoluta.read_bytes()
        if b"\x00" in datos[:4096]:
            raise ValueError("parece un fichero binario")
        return datos.decode("utf-8", errors="replace")

    # ══════════════════════════════════════════════════════════════════════════
    #  Lectura
    # ══════════════════════════════════════════════════════════════════════════
    def _listar(self, e: dict[str, Any]) -> Resultado:
        ruta = self.raices.resolver(str(e.get("ruta", CODIGO)))
        if not ruta.absoluta.is_dir():
            return Resultado(f"«{ruta.para_el_modelo}» no es una carpeta.", error=True)
        profundidad = max(1, min(int(e.get("profundidad", 2)), 4))
        return Resultado(self.raices.arbol(ruta, profundidad))

    def _leer(self, e: dict[str, Any]) -> Resultado:
        ruta = self.raices.resolver(str(e["ruta"]))
        if not ruta.absoluta.is_file():
            return Resultado(f"No existe el fichero «{ruta.para_el_modelo}».", error=True)
        try:
            lineas = self._leer_texto(ruta).splitlines()
        except (ValueError, zipfile.BadZipFile, KeyError) as exc:
            return Resultado(f"No puedo leer «{ruta.para_el_modelo}» como texto: {exc}", error=True)

        total = len(lineas)
        desde = max(1, int(e.get("desde") or 1))
        hasta = int(e.get("hasta") or min(total, desde + self.cfg.max_lineas - 1))
        hasta = min(hasta, total, desde + self.cfg.max_lineas - 1)  # nunca más del tope por lectura
        if desde > total:
            return Resultado(f"«{ruta.para_el_modelo}» solo tiene {total} líneas.", error=True)
        ancho = len(str(hasta))
        cuerpo = "\n".join(f"{n:>{ancho}}  {lineas[n - 1]}" for n in range(desde, hasta + 1))
        pie = f"\n[líneas {desde}-{hasta} de {total}]"
        if hasta < total:
            pie += f" Sigue: pide «desde»={hasta + 1}."
        return Resultado(f"{ruta.para_el_modelo}\n{cuerpo}{pie}")

    def _ver_imagen(self, e: dict[str, Any]) -> Resultado:
        """Devuelve la imagen como contenido visual (más una línea de texto que la describe)."""
        texto = str(e["ruta"]).strip()
        primera = texto.replace("\\", "/").lstrip("/").partition("/")[0]
        if primera not in self.raices.carpetas:
            texto = f"{CAPTURAS}/{texto}"  # un nombre suelto se busca en la carpeta de capturas
        ruta = self.raices.resolver(texto)
        try:
            imagen = preparar_imagen(ruta.absoluta, ruta.para_el_modelo, self.cfg.imagen_max_mb)
        except ErrorDeImagen as exc:
            return Resultado(str(exc), error=True)
        self.terminal.tenue(f"    {imagen.descripcion()}")
        return Resultado(f"Imagen {imagen.descripcion()}.", imagenes=[imagen.bloque()])

    def _buscar(self, e: dict[str, Any]) -> Resultado:
        try:
            patron = re.compile(str(e["patron"]), re.IGNORECASE)
        except re.error as exc:
            return Resultado(f"Expresión regular no válida: {exc}", error=True)
        inicio = self.raices.resolver(str(e.get("ruta", CODIGO)))
        extension = str(e.get("extension") or "")
        coincidencias: list[str] = []
        limite = 80
        for fichero in self.raices.ficheros(inicio):
            if extension and not fichero.relativa.endswith(extension):
                continue
            if fichero.absoluta.stat().st_size > 2_000_000:
                continue  # los ficheros enormes no son código
            try:
                texto = self._leer_texto(fichero)
            except (ValueError, OSError, zipfile.BadZipFile, KeyError):
                continue
            for n, linea in enumerate(texto.splitlines(), start=1):
                if patron.search(linea):
                    coincidencias.append(f"{fichero.para_el_modelo}:{n}: {linea.strip()[:200]}")
                    if len(coincidencias) >= limite:
                        coincidencias.append(f"… (se corta en {limite} resultados: afina el patrón o la ruta)")
                        return Resultado("\n".join(coincidencias))
        if not coincidencias:
            return Resultado("Sin coincidencias.")
        return Resultado("\n".join(coincidencias))

    # ══════════════════════════════════════════════════════════════════════════
    #  Escritura
    # ══════════════════════════════════════════════════════════════════════════
    def _gemelo(self, relativa: str) -> tuple[str | None, str | None]:
        """
        Mira si `relativa` tiene gemelo en `espejos`. Devuelve (original, copia):
        si la ruta es el ORIGINAL de un par, `copia` es su gemelo; si es la COPIA, se
        devuelve `original` para poder decirle al modelo que edite aquel.
        """
        for original, copia in self.cfg.espejos:
            if relativa == original:
                return original, copia
            if relativa == copia:
                return original, None
        return None, None

    def _confirmar(self, ruta: str, motivo: str, diff: list[str]) -> bool:
        """Enseña el diff y pregunta. Devuelve True si se aplica."""
        self.terminal.escribir()
        self.terminal.escribir(f"Cambio propuesto en {ruta}", "negrita")
        self.terminal.tenue(f"Motivo: {motivo}")
        self.terminal.diff(diff)
        if self.aceptar_todo:
            self.terminal.tenue("(aplicado sin preguntar: confirmación desactivada)")
            return True
        respuesta = self.terminal.preguntar("¿Aplicar?  s = sí · n = no · t = sí a todo lo que queda", "snt", "n")
        if respuesta == "t":
            self.aceptar_todo = True
        return respuesta in ("s", "t")

    def _escribir_atomico(self, destino: Any, texto: str) -> None:
        """Escribe a un temporal y lo renombra: un fallo a mitad no deja el fichero a medias."""
        temporal = destino.with_name(destino.name + ".tmp-asistente")
        temporal.write_text(texto, encoding="utf-8")
        temporal.replace(destino)

    def _editar(self, e: dict[str, Any]) -> Resultado:
        ruta = self.raices.resolver(str(e["ruta"]), escritura=True)
        antiguo, nuevo, motivo = str(e["antiguo"]), str(e["nuevo"]), str(e["motivo"])
        if not ruta.absoluta.is_file():
            return Resultado(f"No existe «{ruta.para_el_modelo}». Para un fichero nuevo usa «crear».", error=True)
        if not antiguo:
            return Resultado("«antiguo» está vacío: indica el fragmento a reemplazar.", error=True)
        if antiguo == nuevo:
            return Resultado("«antiguo» y «nuevo» son iguales: no hay nada que cambiar.", error=True)

        original_par, copia = self._gemelo(ruta.relativa)
        if original_par is not None and copia is None:
            return Resultado(
                f"«{ruta.relativa}» es una copia que se sincroniza sola. Edita «codigo/{original_par}».", error=True
            )

        texto = ruta.absoluta.read_text(encoding="utf-8")
        apariciones = texto.count(antiguo)
        if apariciones == 0:
            return Resultado(
                "No encuentro «antiguo» en el fichero. Debe coincidir carácter a carácter (sangría incluida): "
                "vuelve a leer el tramo y copia el texto exacto.",
                error=True,
            )
        if apariciones > 1:
            return Resultado(
                f"«antiguo» aparece {apariciones} veces; debe ser único. Añade líneas de alrededor.", error=True
            )

        resultado = texto.replace(antiguo, nuevo, 1)
        diff = list(
            difflib.unified_diff(
                texto.splitlines(keepends=True),
                resultado.splitlines(keepends=True),
                fromfile=f"a/{ruta.relativa}",
                tofile=f"b/{ruta.relativa}",
                n=3,
            )
        )
        if not self._confirmar(ruta.para_el_modelo, motivo, diff):
            motivo_rechazo = self.terminal.leer_texto(
                "¿Por qué no? (opcional, se lo digo al modelo; Intro para no decir nada) "
            )
            if len(motivo_rechazo) <= 1:  # una «s» o «n» suelta es un descuido, no un motivo
                motivo_rechazo = ""
            self.registro.registrar_edicion(Edicion(ruta.para_el_modelo, motivo, aprobada=False), "".join(diff))
            detalle = f" Motivo: {motivo_rechazo}" if motivo_rechazo else ""
            return Resultado(f"El usuario ha RECHAZADO esta edición.{detalle}", error=True)

        self.registro.guardar_original(ruta.absoluta, ruta.para_el_modelo)
        self._escribir_atomico(ruta.absoluta, resultado)
        espejo = self._copiar_al_gemelo(ruta, copia) if copia else None
        self.registro.registrar_edicion(
            Edicion(ruta.para_el_modelo, motivo, aprobada=True, espejo=espejo), "".join(diff)
        )
        self.terminal.exito(f"Aplicado en {ruta.para_el_modelo}" + (f" y copiado a {espejo}" if espejo else ""))
        aviso = f" También se ha copiado a «{espejo}»." if espejo else ""
        return Resultado(f"Edición aplicada en «{ruta.para_el_modelo}».{aviso}")

    def _copiar_al_gemelo(self, ruta: RutaResuelta, copia_relativa: str) -> str | None:
        """Copia el fichero editado a su gemelo (la regla «las dos copias son idénticas»)."""
        destino = self.raices.resolver(f"{CODIGO}/{copia_relativa}", escritura=True)
        self.registro.guardar_original(destino.absoluta, destino.para_el_modelo)
        shutil.copyfile(ruta.absoluta, destino.absoluta)
        return destino.para_el_modelo

    def _crear(self, e: dict[str, Any]) -> Resultado:
        ruta = self.raices.resolver(str(e["ruta"]), escritura=True)
        contenido, motivo = str(e["contenido"]), str(e["motivo"])
        if ruta.absoluta.exists():
            return Resultado(f"«{ruta.para_el_modelo}» ya existe: para cambiarlo usa «editar».", error=True)
        diff = list(
            difflib.unified_diff(
                [], contenido.splitlines(keepends=True), fromfile="/dev/null", tofile=f"b/{ruta.relativa}"
            )
        )
        if not self._confirmar(ruta.para_el_modelo, motivo, diff):
            self.registro.registrar_edicion(Edicion(ruta.para_el_modelo, motivo, aprobada=False), "".join(diff))
            return Resultado("El usuario ha RECHAZADO crear este fichero.", error=True)
        self.registro.guardar_original(ruta.absoluta, ruta.para_el_modelo)
        ruta.absoluta.parent.mkdir(parents=True, exist_ok=True)
        self._escribir_atomico(ruta.absoluta, contenido)
        self.registro.registrar_edicion(Edicion(ruta.para_el_modelo, motivo, aprobada=True), "".join(diff))
        self.terminal.exito(f"Creado {ruta.para_el_modelo}")
        return Resultado(f"Fichero «{ruta.para_el_modelo}» creado.")

    def revertir(self, ruta_texto: str) -> Resultado:
        """
        Devuelve un fichero a como estaba al empezar la sesión (lo usa la orden /revertir,
        no el modelo). Si lo creó la sesión, lo borra; si tiene gemelo, lo restaura también.
        """
        ruta = self.raices.resolver(ruta_texto, escritura=True)
        modelo = ruta.para_el_modelo
        if modelo not in self.registro.modificados:
            return Resultado(f"«{modelo}» no se ha modificado en esta sesión.", error=True)
        pares = [modelo]
        _, copia = self._gemelo(ruta.relativa)
        if copia:
            pares.append(f"{CODIGO}/{copia}")
        for destino_modelo in pares:
            destino = self.raices.resolver(destino_modelo, escritura=True)
            original = self.registro.original(destino_modelo)
            if original is None:
                destino.absoluta.unlink(missing_ok=True)
            else:
                self._escribir_atomico(destino.absoluta, original)
            self.registro.evento("revertido", ruta=destino_modelo)
        return Resultado("Revertido: " + ", ".join(pares))

    # ══════════════════════════════════════════════════════════════════════════
    #  Órdenes
    # ══════════════════════════════════════════════════════════════════════════
    def _ejecutar(self, e: dict[str, Any]) -> Resultado:
        comando, motivo = str(e["comando"]).strip(), str(e["motivo"])
        autorizado = any(comando.startswith(p) for p in self.cfg.comandos_autorizados)
        permitido = autorizado or any(comando.startswith(p) for p in self.cfg.comandos_permitidos)
        if not permitido:
            self.registro.registrar_orden(Orden(comando, motivo, None, "rechazada: no está permitida"))
            return Resultado(
                f"La orden «{comando}» no está permitida. Las permitidas empiezan por: "
                + ", ".join(self.cfg.comandos_autorizados + self.cfg.comandos_permitidos),
                error=True,
            )
        if not autorizado and not self.aceptar_todo:
            self.terminal.escribir(f"El modelo quiere ejecutar: {comando}", "negrita")
            self.terminal.tenue(f"Motivo: {motivo}")
            if self.terminal.preguntar("¿Ejecutar?", "sn", "s") != "s":
                self.registro.registrar_orden(Orden(comando, motivo, None, "rechazada por el usuario"))
                return Resultado("El usuario ha RECHAZADO ejecutar esta orden.", error=True)

        try:
            argumentos = shlex.split(comando)
            entorno = {**os.environ, **self.cfg.entorno_comandos}
            python = self.cfg.python_efectivo()
            if python:
                # Las órdenes usan el intérprete del código objetivo: su carpeta bin/Scripts
                # va la primera en el PATH, así «python3», «ruff» o «mypy» salen de ese entorno.
                carpeta_bin = python.parent
                entorno["PATH"] = str(carpeta_bin) + os.pathsep + entorno.get("PATH", "")
                if (carpeta_bin.parent / "pyvenv.cfg").is_file():
                    entorno["VIRTUAL_ENV"] = str(carpeta_bin.parent)
                # En Windows «subprocess» no busca el ejecutable en el PATH de «env»: se resuelve aquí.
                argumentos[0] = shutil.which(argumentos[0], path=entorno["PATH"]) or argumentos[0]
            proceso = subprocess.run(  # sin shell: la orden se pasa como lista
                argumentos,
                cwd=self.raices.carpetas[CODIGO],
                env=entorno,
                capture_output=True,
                text=True,
                timeout=self.cfg.tiempo_maximo_comando,
                check=False,
            )
        except subprocess.TimeoutExpired:
            self.registro.registrar_orden(Orden(comando, motivo, None, "agotado el tiempo máximo"))
            return Resultado(f"La orden superó el tiempo máximo ({self.cfg.tiempo_maximo_comando} s).", error=True)
        except (OSError, ValueError) as exc:
            self.registro.registrar_orden(Orden(comando, motivo, None, str(exc)))
            return Resultado(f"No he podido lanzar la orden: {exc}", error=True)

        salida = (proceso.stdout + proceso.stderr).strip()
        self.registro.registrar_orden(Orden(comando, motivo, proceso.returncode, salida[-3000:]))
        marca = "correcta" if proceso.returncode == 0 else "FALLÓ"
        self.terminal.tenue(f"  → código {proceso.returncode} ({marca}) · python: {python or shutil.which('python3')}")
        if proceso.returncode != 0 and salida:
            # Si la orden falla, se enseña el final de su salida: sin esto solo se ve «FALLÓ»
            # y el único que sabe por qué es el modelo.
            for linea in salida.splitlines()[-LINEAS_ERROR_VISIBLES:]:
                self.terminal.tenue(f"    {linea}")
        texto = f"Código de salida: {proceso.returncode}\n{salida or '(sin salida)'}"
        if proceso.returncode != 0 and "ModuleNotFoundError" in salida:
            # Es un problema del entorno, no del código: se dice claro, al usuario y al modelo,
            # para que el modelo no intente «arreglar» el código ni instalar nada por su cuenta.
            donde = python or shutil.which("python3")
            pista = (
                f"Falta un módulo en el intérprete usado ({donde}). Esto es un problema del entorno, no del código: "
                "NO edites el código para evitarlo. Pide al usuario que indique con /python el intérprete del "
                "entorno que tiene las dependencias del proyecto (y que instale en él lo que falte)."
            )
            self.terminal.aviso(f"Falta un módulo en {donde}. Indica el Python correcto con /python RUTA.")
            texto += f"\n\n{pista}"
        return Resultado(texto, error=proceso.returncode != 0)

    # ══════════════════════════════════════════════════════════════════════════
    #  Memoria para el traspaso
    # ══════════════════════════════════════════════════════════════════════════
    def _anotar(self, e: dict[str, Any]) -> Resultado:
        tipo = str(e["tipo"])
        if tipo not in TIPOS_NOTA:
            return Resultado(f"Tipo de nota no válido: usa uno de {', '.join(TIPOS_NOTA)}.", error=True)
        self.registro.registrar_nota(Nota(tipo, str(e["titulo"]), str(e["texto"])))
        return Resultado("Anotado.")
