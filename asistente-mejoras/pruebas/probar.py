"""
Pruebas del asistente de mejoras, sin red y sin gastar nada.

Se sustituye la API por un cliente falso que devuelve respuestas guionizadas y la
consola por una que contesta lo que se le diga. Así se recorre el flujo real:
configuración, herramientas, bucle del agente, coste, registro y reanudación.

Ejecutar:  python pruebas/probar.py        (o la tarea «Pruebas» de VS Code)
"""

from __future__ import annotations

import io
import json
import os
import shutil
import struct
import sys
import tempfile
import zlib
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import anthropic

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from asistente import aplicacion  # noqa: E402
from asistente.agente import Agente  # noqa: E402
from asistente.cliente import ClienteModelo, ErrorDeApi, con_marca_de_cache, crear_cliente_api  # noqa: E402
from asistente.comandos import Comandos  # noqa: E402
from asistente.config import (  # noqa: E402
    Config,
    ErrorDeConfiguracion,
    cargar_config,
    leer_jsonc,
    objetivo_del_workspace,
)
from asistente.costes import Contador, Uso, coste_de  # noqa: E402
from asistente.exportar import ExportadorMarkdown  # noqa: E402
from asistente.herramientas import Herramientas  # noqa: E402
from asistente.imagenes import ErrorDeImagen, Imagen, dimensiones, sin_imagenes  # noqa: E402
from asistente.lotes import Lotes  # noqa: E402
from asistente.raices import ErrorDeRuta, Raices  # noqa: E402
from asistente.registro import Registro  # noqa: E402
from asistente.terminal import PALETAS, Terminal, tema_automatico  # noqa: E402

FALLOS: list[str] = []


def comprobar(condicion: bool, texto: str) -> None:
    print(f"  {'✓' if condicion else '✖'} {texto}")
    if not condicion:
        FALLOS.append(texto)


# ══════════════════════════════════════════════════════════════════════════════
#  Piezas falsas
# ══════════════════════════════════════════════════════════════════════════════
class Bloque:
    """Un bloque de contenido de la SDK (con `model_dump`, como los reales)."""

    def __init__(self, **datos: Any) -> None:
        self.datos = datos

    def model_dump(self, **_: Any) -> dict[str, Any]:
        return dict(self.datos)


def texto(t: str) -> Bloque:
    return Bloque(type="text", text=t)


def uso_herramienta(id_: str, nombre: str, **entrada: Any) -> Bloque:
    return Bloque(type="tool_use", id=id_, name=nombre, input=entrada)


class ApiFalsa:
    """`api.messages.stream(**p)` que sirve respuestas guionizadas y guarda cada petición."""

    def __init__(self, respuestas: list[tuple[list[Bloque], str]]) -> None:
        self.respuestas = list(respuestas)
        self.peticiones: list[dict[str, Any]] = []
        self.lotes_creados: list[dict[str, Any]] = []
        self.estado_lote = "in_progress"  # lo cambian las pruebas a «ended»
        self.resultado_lote: Any = None
        self.messages = SimpleNamespace(
            stream=self._stream,
            batches=SimpleNamespace(
                create=self._crear_lote, retrieve=self._ver_lote, results=self._resultados_lote, cancel=lambda id_: None
            ),
        )
        self.models = SimpleNamespace(
            list=lambda limit=100: SimpleNamespace(
                data=[SimpleNamespace(id="claude-sonnet-5-5", display_name="Sonnet 5.5")]
            )
        )

    def _crear_lote(self, requests: list[dict[str, Any]]) -> Any:
        self.lotes_creados.append(requests[0])
        return SimpleNamespace(id="msgbatch_PRUEBA", processing_status="in_progress")

    def _ver_lote(self, id_: str) -> Any:
        terminado = self.estado_lote == "ended"
        return SimpleNamespace(
            id=id_,
            processing_status=self.estado_lote,
            request_counts=SimpleNamespace(
                processing=0 if terminado else 1, succeeded=1 if terminado else 0, errored=0, canceled=0, expired=0
            ),
        )

    def _resultados_lote(self, id_: str) -> list[Any]:
        return [SimpleNamespace(custom_id="consulta-1", result=self.resultado_lote)]

    def _stream(self, **parametros: Any) -> Any:
        self.peticiones.append(parametros)
        bloques, stop = self.respuestas.pop(0)
        textos = [b.datos["text"] for b in bloques if b.datos["type"] == "text"]
        final = SimpleNamespace(
            content=bloques,
            stop_reason=stop,
            usage=SimpleNamespace(
                input_tokens=1_000, output_tokens=500, cache_creation_input_tokens=2_000, cache_read_input_tokens=10_000
            ),
        )

        class Flujo:
            text_stream = textos

            def __enter__(self) -> Flujo:
                return self

            def __exit__(self, *_: Any) -> None:
                return None

            def get_final_message(self) -> Any:
                return final

        return Flujo()


def consola(*respuestas: str) -> tuple[Terminal, io.StringIO]:
    """Una consola que contesta lo guionizado y guarda lo que se escribe."""
    pendientes = list(respuestas)
    salida = io.StringIO()
    return Terminal(color=False, salida=salida, entrada=lambda _: pendientes.pop(0)), salida


# ══════════════════════════════════════════════════════════════════════════════
#  Entorno de prueba: una carpeta del asistente y un proyecto objetivo de juguete
# ══════════════════════════════════════════════════════════════════════════════
def crear_entorno(base: Path, toml_extra: str = "") -> Path:
    asistente = base / "asistente"
    objetivo = base / "objetivo"
    (asistente / "instrucciones").mkdir(parents=True)
    (asistente / "documentos").mkdir()
    shutil.copy(RAIZ / "instrucciones" / "sistema.md", asistente / "instrucciones" / "sistema.md")
    (asistente / "documentos" / "mejoras.md").write_text("# Mejoras\n\n1. Mejorar el módulo.\n", encoding="utf-8")
    (asistente / "asistente-mejoras.code-workspace").write_text(
        '{\n // comentario\n "folders": [\n  {"name": "Asistente", "path": "."},\n'
        '  {"name": "Objetivo · Juguete", "path": "../objetivo"},\n ],\n}\n',
        encoding="utf-8",
    )
    (asistente / "asistente.toml").write_text(
        '[registro]\ncarpeta_markdown = "markdown"\n'  # dentro de la carpeta temporal, nunca en el ~ real
        '[proyecto]\nobjetivo = "workspace"\nespejos = [["cli/mod.py", "app/mod.py"]]\n'
        '[seguridad]\ncomandos_autorizados = ["python3 -c"]\ncomandos_permitidos = ["python3 pruebas/"]\n' + toml_extra,
        encoding="utf-8",
    )
    (objetivo / "cli").mkdir(parents=True)
    (objetivo / "app").mkdir()
    (objetivo / "pruebas").mkdir()
    (objetivo / ".git").mkdir()
    (objetivo / ".env").write_text("SECRETO=1\n", encoding="utf-8")
    (objetivo / ".git" / "config").write_text("x", encoding="utf-8")
    codigo = "def suma(a, b):\n    return a + b\n\n\ndef resta(a, b):\n    return a - b\n"
    (objetivo / "cli" / "mod.py").write_text(codigo, encoding="utf-8")
    (objetivo / "app" / "mod.py").write_text(codigo, encoding="utf-8")
    (objetivo / "pruebas" / "probar.py").write_text("print('ok')\n", encoding="utf-8")
    return asistente


class Montaje:
    """Todas las piezas conectadas, como las deja `principal()`."""

    def __init__(self, base: Path, api: ApiFalsa, entradas: tuple[str, ...] = (), toml_extra: str = "") -> None:
        self.carpeta = crear_entorno(base, toml_extra)
        self.cfg: Config = cargar_config(carpeta_asistente=self.carpeta)
        self.terminal, self.salida = consola(*entradas)
        self.contador = Contador()
        self.registro = Registro(self.cfg, "sesion-prueba")
        self.raices = Raices(self.cfg)
        self.api = api
        self.cliente = ClienteModelo(api, self.cfg, self.contador, self.registro, self.terminal, dormir=lambda _: None)
        self.herramientas = Herramientas(self.cfg, self.raices, self.registro, self.terminal)
        self.agente = Agente(
            self.cfg, self.cliente, self.herramientas, self.raices, self.registro, self.terminal, self.contador
        )
        self.comandos = Comandos(self.agente, self.cfg)


def con_montaje(
    respuestas: list[tuple[list[Bloque], str]], entradas: tuple[str, ...] = (), toml_extra: str = ""
) -> Callable[[Callable[[Montaje], None]], None]:
    # Se usa como decorador: la prueba se ejecuta en el acto, con un montaje nuevo y una carpeta temporal.
    def ejecutar(prueba: Callable[[Montaje], None]) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            prueba(Montaje(Path(tmp), ApiFalsa(respuestas), entradas, toml_extra))

    return ejecutar


# ══════════════════════════════════════════════════════════════════════════════
#  Pruebas
# ══════════════════════════════════════════════════════════════════════════════
def prueba_costes() -> None:
    print("\n1) Costes")
    uso = Uso(entrada=1_000_000, salida=1_000_000, cache_escrita=1_000_000, cache_leida=1_000_000)
    comprobar(
        abs((coste_de("claude-sonnet-5-5", uso) or 0) - (2.0 + 10.0 + 2.5 + 0.1)) < 1e-9, "suma las cuatro tarifas"
    )
    comprobar(coste_de("modelo-inventado", uso) is None, "un modelo sin tarifa da None")
    contador = Contador(cambio_eur=0.5)
    contador.registrar("claude-sonnet-5-5", Uso(entrada=500_000))
    contador.registrar("claude-opus-5-5", Uso(salida=100_000))
    comprobar(abs(contador.coste_total() - (1.0 + 2.0)) < 1e-9, "el total mezcla modelos con su tarifa")
    comprobar("€" in contador.formatear(1.0), "con tipo de cambio enseña euros")
    contador.registrar("raro", Uso(entrada=10))
    comprobar("raro" in contador.sin_tarifa, "recuerda los modelos sin tarifa")
    otro = Contador()
    otro.cargar(contador.a_dict())
    comprobar(otro.llamadas == 3 and abs(otro.coste_total() - contador.coste_total()) < 1e-9, "se guarda y se recupera")


def prueba_config() -> None:
    print("\n2) Configuración y workspace")
    comprobar(
        leer_jsonc('{"a": "x // no", /* c */ "b": [1,2,],}') == {"a": "x // no", "b": [1, 2]},
        "lee JSON con comentarios",
    )
    with tempfile.TemporaryDirectory() as tmp:
        carpeta = crear_entorno(Path(tmp))
        comprobar(
            objetivo_del_workspace(carpeta) == (Path(tmp) / "objetivo").resolve(),
            "toma la carpeta «Objetivo» del workspace",
        )
        cfg = cargar_config(carpeta_asistente=carpeta)
        comprobar(cfg.modelo == "claude-sonnet-5-5" and cfg.max_tokens == 16_000, "valores por defecto")
        comprobar(cfg.espejos == [("cli/mod.py", "app/mod.py")], "lee los espejos del .toml")
        cfg = cargar_config(
            carpeta_asistente=carpeta, cambios={"modelo": "claude-opus-5-5", "max_tokens": 4000, "esfuerzo": "ninguno"}
        )
        comprobar(
            cfg.modelo == "claude-opus-5-5" and cfg.max_tokens == 4000 and cfg.esfuerzo is None,
            "la línea de órdenes manda sobre el .toml",
        )
        for cambio, texto_ in (({"max_tokens": 10}, "max_tokens"), ({"esfuerzo": "enorme"}, "esfuerzo")):
            try:
                cargar_config(carpeta_asistente=carpeta, cambios=cambio)
                comprobar(False, f"rechaza {texto_} no válido")
            except ErrorDeConfiguracion:
                comprobar(True, f"rechaza {texto_} no válido")


def prueba_raices() -> None:
    print("\n3) Raíces y rutas seguras")
    with tempfile.TemporaryDirectory() as tmp:
        cfg = cargar_config(carpeta_asistente=crear_entorno(Path(tmp)))
        raices = Raices(cfg)
        comprobar(raices.resolver("codigo/cli/mod.py").relativa == "cli/mod.py", "resuelve «codigo/…»")
        comprobar(raices.resolver("cli/mod.py").raiz == "codigo", "sin prefijo se entiende «codigo»")
        for ruta, motivo in (
            ("codigo/../asistente/asistente.toml", "«..» no sale de la raíz"),
            ("codigo/.env", "no deja leer el .env"),
            ("codigo/.git/config", "no deja entrar en .git"),
        ):
            try:
                raices.resolver(ruta)
                comprobar(False, motivo)
            except ErrorDeRuta:
                comprobar(True, motivo)
        try:
            raices.resolver("docs/mejoras.md", escritura=True)
            comprobar(False, "«docs» es de solo lectura")
        except ErrorDeRuta:
            comprobar(True, "«docs» es de solo lectura")
        arbol = raices.arbol(raices.resolver("codigo"), 2)
        comprobar("mod.py" in arbol and ".git" not in arbol and ".env" not in arbol, "el árbol esconde lo ignorado")


def prueba_herramientas() -> None:
    print("\n4) Herramientas")

    @con_montaje([], entradas=("s", "n", "", "s", "s"))
    def _(m: Montaje) -> None:
        h = m.herramientas
        leido = h.ejecutar("leer", {"ruta": "codigo/cli/mod.py", "desde": 1, "hasta": 2})
        comprobar("def suma" in leido.texto and "[líneas 1-2 de 6]" in leido.texto, "leer devuelve el tramo numerado")
        comprobar(h.ejecutar("leer", {"ruta": "codigo/.env"}).error, "leer rechaza lo ignorado")
        comprobar(
            "docs/mejoras.md" in h.ejecutar("buscar", {"patron": "mejorar", "ruta": "docs"}).texto,
            "buscar encuentra en docs",
        )
        comprobar("Sin coincidencias" in h.ejecutar("buscar", {"patron": "SECRETO"}).texto, "buscar no ve el .env")

        # Edición aprobada (respuesta «s»): se aplica y se copia al gemelo.
        editado = h.ejecutar(
            "editar",
            {"ruta": "codigo/cli/mod.py", "antiguo": "return a + b", "nuevo": "return a + b + 0", "motivo": "prueba"},
        )
        comprobar(not editado.error and "app/mod.py" in editado.texto, "editar aplica y avisa de la copia")
        original = (m.cfg.objetivo / "cli" / "mod.py").read_text(encoding="utf-8")
        gemela = (m.cfg.objetivo / "app" / "mod.py").read_text(encoding="utf-8")
        comprobar("a + b + 0" in original and original == gemela, "el gemelo queda idéntico")

        # Edición rechazada (respuesta «n» y sin motivo).
        rechazada = h.ejecutar(
            "editar", {"ruta": "codigo/cli/mod.py", "antiguo": "a - b", "nuevo": "a - b - 0", "motivo": "otra"}
        )
        comprobar(rechazada.error and "RECHAZADO" in rechazada.texto, "una edición rechazada no se aplica")
        comprobar(
            "a - b - 0" not in (m.cfg.objetivo / "cli" / "mod.py").read_text(encoding="utf-8"), "y el fichero no cambia"
        )

        comprobar(
            h.ejecutar("editar", {"ruta": "codigo/cli/mod.py", "antiguo": "return", "nuevo": "x", "motivo": "m"}).error,
            "rechaza un fragmento que no es único",
        )
        comprobar(
            h.ejecutar(
                "editar", {"ruta": "codigo/cli/mod.py", "antiguo": "no existe", "nuevo": "x", "motivo": "m"}
            ).error,
            "rechaza un fragmento que no existe",
        )
        comprobar(
            "Edita"
            in h.ejecutar("editar", {"ruta": "codigo/app/mod.py", "antiguo": "def", "nuevo": "x", "motivo": "m"}).texto,
            "no deja editar la copia: manda al original",
        )

        # Crear: un fichero nuevo (respuesta «s») y uno que ya existe.
        comprobar(
            not h.ejecutar("crear", {"ruta": "codigo/cli/nuevo.py", "contenido": "x = 1\n", "motivo": "m"}).error,
            "crear escribe el fichero nuevo",
        )
        comprobar(
            h.ejecutar("crear", {"ruta": "codigo/cli/nuevo.py", "contenido": "y", "motivo": "m"}).error,
            "crear no pisa un fichero existente",
        )
        comprobar(
            h.ejecutar("crear", {"ruta": "docs/x.md", "contenido": "y", "motivo": "m"}).error,
            "crear no escribe en docs",
        )

        # Órdenes: autorizada, permitida con confirmación («s»), rechazada por el usuario y no permitida.
        comprobar(
            not h.ejecutar("ejecutar", {"comando": 'python3 -c "print(7)"', "motivo": "m"}).error,
            "una orden autorizada se ejecuta",
        )
        comprobar(
            h.ejecutar("ejecutar", {"comando": "rm -rf /", "motivo": "m"}).error, "una orden no permitida se rechaza"
        )
        comprobar(
            not h.ejecutar("ejecutar", {"comando": "python3 pruebas/probar.py", "motivo": "m"}).error,
            "una permitida pregunta y se ejecuta",
        )

        # Una orden que falla enseña el final de su salida en pantalla (no solo «FALLÓ»).
        fallida = h.ejecutar("ejecutar", {"comando": "python3 -c \"raise SystemExit('PORQUE_FALLA')\"", "motivo": "m"})
        comprobar(fallida.error and "PORQUE_FALLA" in m.salida.getvalue(), "una orden fallida enseña su salida")

        # python_objetivo: las órdenes salen del intérprete indicado y se valida que exista.
        m.cfg.python_objetivo = sys.executable
        con_python = h.ejecutar("ejecutar", {"comando": 'python3 -c "import sys; print(sys.prefix)"', "motivo": "m"})
        comprobar(not con_python.error, "con python_objetivo las órdenes siguen funcionando")
        m.cfg.python_objetivo = "/no/existe/python"
        try:
            m.cfg.validar()
            comprobar(False, "un python_objetivo inexistente se rechaza")
        except ErrorDeConfiguracion:
            comprobar(True, "un python_objetivo inexistente se rechaza")
        m.cfg.python_objetivo = "auto"

        # Una ruta pegada dos veces se explica y se sugiere la buena; no se cambia el ajuste.
        from asistente.config import ruta_probable

        comprobar(
            ruta_probable("~/Programas//Users/rafa/Programas/x/.venv") == "/Users/rafa/Programas/x/.venv",
            "una ruta pegada dos veces sugiere la última",
        )
        comprobar(ruta_probable("~/Programas/x/.venv/bin/python") is None, "una ruta normal no se toca")
        antes_python = m.cfg.python_objetivo
        m.comandos.ejecutar("/python ~/Programas//Users/rafa/no-existe/.venv/bin/python")
        comprobar(m.cfg.python_objetivo == antes_python, "una ruta inexistente no cambia el ajuste")
        comprobar("¿Quisiste decir" in m.salida.getvalue(), "y se explica con la ruta sugerida")

        # Modo «auto»: sin .venv se usa el PATH; con un .venv dentro del código objetivo se elige ese.
        comprobar(m.cfg.python_efectivo() is None, "auto sin .venv usa el del PATH")
        falso = m.cfg.objetivo / ".venv" / "bin" / "python"
        falso.parent.mkdir(parents=True)
        falso.write_text("", encoding="utf-8")
        comprobar(m.cfg.python_efectivo() == falso, "auto encuentra el .venv del código objetivo")
        falso.unlink()

        # Un módulo que falta se explica como problema del entorno, no del código.
        sin_modulo = h.ejecutar("ejecutar", {"comando": 'python3 -c "import modulo_que_no_existe"', "motivo": "m"})
        comprobar(
            sin_modulo.error and "NO edites el código" in sin_modulo.texto and "/python" in m.salida.getvalue(),
            "ModuleNotFoundError avisa de que es el entorno",
        )

        h.ejecutar("anotar", {"tipo": "pendiente", "titulo": "T", "texto": "Detalle"})
        comprobar(len(m.registro.notas) == 1, "anotar guarda la nota")

        revertido = h.revertir("codigo/cli/mod.py")
        comprobar(
            not revertido.error and "a + b + 0" not in (m.cfg.objetivo / "cli" / "mod.py").read_text(encoding="utf-8"),
            "revertir devuelve el original",
        )
        comprobar(
            not (m.cfg.objetivo / "app" / "mod.py").read_text(encoding="utf-8").count("+ 0"), "y también el del gemelo"
        )


def prueba_cliente() -> None:
    print("\n5) Cliente: caché, reintentos y coste")
    mensajes = [{"role": "user", "content": "hola"}]
    marcados = con_marca_de_cache(mensajes)
    comprobar(marcados[-1]["content"][-1].get("cache_control") is not None, "marca de caché en el último bloque")
    comprobar(mensajes[0]["content"] == "hola", "sin tocar la conversación original")

    @con_montaje([([texto("hola")], "end_turn")])
    def _(m: Montaje) -> None:
        r = m.cliente.llamar(
            "sistema", mensajes, [{"name": "t", "description": "d", "input_schema": {"type": "object"}}]
        )
        p = m.api.peticiones[0]
        comprobar(r.texto == "hola" and r.stop_reason == "end_turn", "devuelve el texto y el motivo de parada")
        comprobar(
            p["system"][0]["cache_control"] and p["tools"][-1]["cache_control"], "cachea instrucciones y herramientas"
        )
        comprobar(
            p["output_config"] == {"effort": "high"} and "temperature" not in p, "envía esfuerzo y no temperature"
        )
        esperado = coste_de("claude-sonnet-5-5", Uso(1_000, 500, 2_000, 10_000))
        comprobar(r.coste == esperado and m.contador.llamadas == 1, f"calcula el coste ({r.coste:.6f} $)")

    # Reintento: la primera llamada falla con un límite de velocidad.
    @con_montaje([([texto("ok")], "end_turn")])
    def _(m: Montaje) -> None:
        original = m.api._stream
        fallos = [1]

        def inestable(**p: Any) -> Any:
            if fallos[0]:
                fallos[0] = 0
                # La SDK solo necesita de la respuesta el código y las cabeceras.
                respuesta = SimpleNamespace(status_code=429, headers={}, request=None)
                raise anthropic.RateLimitError("límite", response=respuesta, body=None)  # type: ignore[arg-type]
            return original(**p)

        m.api.messages.stream = inestable
        comprobar(m.cliente.llamar("s", mensajes, []).texto == "ok", "reintenta tras un límite de velocidad")
        comprobar("tools" not in m.api.peticiones[0], "sin herramientas no envía la lista vacía")

    clave = os.environ.pop("ANTHROPIC_API_KEY", None)
    try:
        crear_cliente_api()
        comprobar(False, "sin clave de API da un error claro")
    except ErrorDeApi as exc:
        comprobar("ANTHROPIC_API_KEY" in str(exc), "sin clave de API da un error claro")
    finally:
        if clave is not None:
            os.environ["ANTHROPIC_API_KEY"] = clave


def prueba_agente() -> None:
    print("\n6) Agente: turno con herramientas, registro y reanudación")
    respuestas = [
        ([texto("Voy a leer."), uso_herramienta("t1", "leer", ruta="codigo/cli/mod.py")], "tool_use"),
        ([uso_herramienta("t2", "anotar", tipo="hecho", titulo="Leído", texto="mod.py leído")], "tool_use"),
        ([texto("Listo: el módulo tiene dos funciones.")], "end_turn"),
    ]

    @con_montaje(respuestas)
    def _(m: Montaje) -> None:
        m.agente.turno("¿Qué hay en mod.py?")
        roles = [x["role"] for x in m.agente.mensajes]
        comprobar(
            roles == ["user", "assistant", "user", "assistant", "user", "assistant"],
            f"la conversación alterna bien ({roles})",
        )
        resultado = m.agente.mensajes[2]["content"][0]
        comprobar(
            resultado["type"] == "tool_result"
            and resultado["tool_use_id"] == "t1"
            and "def suma" in resultado["content"],
            "el resultado de la herramienta vuelve al modelo",
        )
        comprobar(m.contador.llamadas == 3, "tres llamadas, tres anotaciones de coste")
        comprobar(
            "{{" not in m.agente.sistema and "mod.py" in m.agente.sistema and "mejoras.md" in m.agente.sistema,
            "las instrucciones se rellenan (árbol y documentos)",
        )
        # Markdown: un .md por turno con lo que escribió el modelo (todos sus textos, en orden).
        md = sorted((m.cfg.carpeta_markdown or Path()).glob("sesion-prueba_t*.md"))
        contenido_md = md[0].read_text(encoding="utf-8") if md else ""
        comprobar(
            len(md) == 1 and "Voy a leer." in contenido_md and "dos funciones" in contenido_md,
            "el turno se guarda en un .md con lo que escribió el modelo",
        )
        carpeta = m.registro.carpeta
        comprobar(
            all((carpeta / f).is_file() for f in ("eventos.jsonl", "estado.json", "traspaso.md", "cambios.patch")),
            "deja eventos, estado, traspaso y parche",
        )
        eventos = [json.loads(linea) for linea in (carpeta / "eventos.jsonl").read_text(encoding="utf-8").splitlines()]
        tipos = [e["tipo"] for e in eventos]
        comprobar(
            {"usuario", "llamada", "herramienta", "nota"} <= set(tipos),
            f"el registro tiene los eventos clave ({sorted(set(tipos))})",
        )
        comprobar(any(e["tipo"] == "llamada" and e["coste_usd"] for e in eventos), "cada llamada lleva su coste")
        traspaso = (carpeta / "traspaso.md").read_text(encoding="utf-8")
        comprobar(
            "¿Qué hay en mod.py?" in traspaso and "Leído" in traspaso and "Coste total" in traspaso,
            "el traspaso resume lo pedido, las notas y el gasto",
        )

        # Reanudar en un registro nuevo sobre la misma carpeta.
        contador = Contador()
        registro, mensajes = Registro.reanudar(m.cfg, "sesion-prueba", contador)
        comprobar(
            len(mensajes) == 6 and contador.llamadas == 3 and len(registro.notas) == 1,
            "una sesión se reanuda con su conversación, gasto y notas",
        )
        comprobar(Registro.ultima(m.cfg) == "sesion-prueba", "«ultima» encuentra la sesión")

    # Una edición aprobada llega al traspaso con su diff.
    respuestas = [
        (
            [
                uso_herramienta(
                    "t1", "editar", ruta="codigo/cli/mod.py", antiguo="a - b", nuevo="a - b - 1", motivo="probar"
                )
            ],
            "tool_use",
        ),
        ([texto("Hecho.")], "end_turn"),
    ]

    @con_montaje(respuestas, entradas=("s",))
    def _(m: Montaje) -> None:
        m.agente.turno("cambia resta")
        traspaso = (m.registro.carpeta / "traspaso.md").read_text(encoding="utf-8")
        comprobar(
            "+    return a - b - 1" in traspaso and "codigo/cli/mod.py" in traspaso,
            "el traspaso incluye el diff de la edición",
        )
        comprobar("app/mod.py" in traspaso, "y la copia al gemelo")
        parche = (m.registro.carpeta / "cambios.patch").read_text(encoding="utf-8")
        comprobar("--- a/cli/mod.py" in parche, "cambios.patch usa rutas aplicables con git apply")

    # Respuesta cortada por max_tokens con una herramienta a medias: no se ejecuta.
    @con_montaje([([texto("parcial"), uso_herramienta("t1", "leer", ruta="codigo/cli/mod.py")], "max_tokens")])
    def _(m: Montaje) -> None:
        m.agente.turno("lee")
        comprobar(
            m.agente.mensajes[-1]["content"] == [{"type": "text", "text": "parcial"}],
            "una herramienta a medias se descarta",
        )
        comprobar("tope" in m.salida.getvalue(), "se avisa del tope de tokens")

    # Presupuesto: con tope mínimo, se detiene y pregunta (respuesta «n»).
    @con_montaje([([texto("a")], "end_turn")], entradas=("n",), toml_extra="[costes]\npresupuesto_usd = 0.0001\n")
    def _(m: Montaje) -> None:
        m.contador.registrar("claude-sonnet-5-5", Uso(entrada=1_000_000))
        m.agente.turno("hola")
        comprobar(
            not m.api.peticiones and "Presupuesto" in m.salida.getvalue(), "al llegar al presupuesto no llama al modelo"
        )


def prueba_comandos() -> None:
    print("\n7) Órdenes con «/»")

    @con_montaje([([texto("resumen del trabajo")], "end_turn"), ([texto("otro")], "end_turn")])
    def _(m: Montaje) -> None:
        c = m.comandos
        c.ejecutar("/modelo claude-opus-5-5")
        comprobar(m.cfg.modelo == "claude-opus-5-5", "/modelo cambia el modelo")
        c.ejecutar("/tokens 32.000")
        comprobar(m.cfg.max_tokens == 32_000, "/tokens cambia max_tokens")
        c.ejecutar("/tokens 5")
        comprobar(m.cfg.max_tokens == 32_000, "/tokens rechaza un valor no válido y lo deja como estaba")
        c.ejecutar("/esfuerzo max")
        comprobar(m.cfg.esfuerzo == "max", "/esfuerzo cambia el esfuerzo")
        c.ejecutar("/esfuerzo ninguno")
        comprobar(m.cfg.esfuerzo is None, "/esfuerzo ninguno quita el parámetro")
        c.ejecutar("/auto on")
        comprobar(m.herramientas.aceptar_todo, "/auto on aplica sin preguntar")
        c.ejecutar("/presupuesto 12,5")
        comprobar(m.cfg.presupuesto_usd == 12.5, "/presupuesto cambia el tope")
        comprobar(
            c.ejecutar("/noexiste") is True and "No conozco" in m.salida.getvalue(), "una orden desconocida se avisa"
        )
        m.agente.mensajes = [
            {"role": "user", "content": "hola"},
            {"role": "assistant", "content": [{"type": "text", "text": "ey"}]},
        ]
        c.ejecutar("/compactar")
        comprobar(
            len(m.agente.mensajes) == 2 and "resumen del trabajo" in m.agente.mensajes[0]["content"],
            "/compactar sustituye la conversación por un resumen",
        )
        c.ejecutar("/coste")
        comprobar("Total" in m.salida.getvalue(), "/coste enseña el total")
        comprobar(c.ejecutar("/salir") is False, "/salir termina")


def prueba_colores() -> None:
    print("\n7d) Colores de la salida")
    claro = io.StringIO()
    Terminal(color=True, salida=claro, tema="claro").tenue("secundario")
    oscuro = io.StringIO()
    Terminal(color=True, salida=oscuro, tema="oscuro").tenue("secundario")
    comprobar(
        "\033[38;5;241m" in claro.getvalue() and "\033[2m" not in claro.getvalue(),
        "tema claro: gris medio, no atenuado",
    )
    comprobar("\033[2m" in oscuro.getvalue(), "tema oscuro: atenuado clásico")
    for estilo in ("rojo", "verde", "amarillo", "azul", "magenta", "cian", "tenue", "negrita"):
        comprobar(estilo in PALETAS["claro"] and estilo in PALETAS["oscuro"], f"ambas paletas definen «{estilo}»")
    comprobar("\033[33m" not in claro.getvalue(), "el tema claro no usa el amarillo puro")
    os.environ["COLORFGBG"] = "15;0"
    comprobar(tema_automatico() == "oscuro", "COLORFGBG con fondo 0 → oscuro")
    os.environ["COLORFGBG"] = "0;15"
    comprobar(tema_automatico() == "claro", "COLORFGBG con fondo 15 → claro")
    os.environ.pop("COLORFGBG")
    comprobar(tema_automatico() == "claro", "sin COLORFGBG → claro")
    try:
        Config(tema="verde").validar()
        comprobar(False, "un tema desconocido se rechaza")
    except ErrorDeConfiguracion:
        comprobar(True, "un tema desconocido se rechaza")
    comprobar(Config().tema == "claro", "el tema por defecto es claro")


def _png(ancho: int, alto: int, relleno: int = 0) -> bytes:
    """Un PNG válido (gris) de ancho × alto, con `relleno` bytes extra al final si se quiere un fichero pesado."""

    def trozo(tipo: bytes, datos: bytes) -> bytes:
        return struct.pack(">I", len(datos)) + tipo + datos + struct.pack(">I", zlib.crc32(tipo + datos))

    cabecera = struct.pack(">IIBBBBB", ancho, alto, 8, 0, 0, 0, 0)
    filas = b"".join(b"\x00" + b"\x80" * ancho for _ in range(alto))
    return (
        b"\x89PNG\r\n\x1a\n"
        + trozo(b"IHDR", cabecera)
        + trozo(b"IDAT", zlib.compress(filas))
        + trozo(b"IEND", b"")
        + b"\0" * relleno
    )


def prueba_imagenes() -> None:
    print("\n7e) Capturas de pantalla")
    jpeg = (
        b"\xff\xd8\xff\xe0\x00\x10JFIF\x00"
        + b"\x00" * 9
        + b"\xff\xc0\x00\x11\x08"
        + struct.pack(">HH", 300, 400)
        + b"\x03"
        + b"\x00" * 9
    )
    gif = b"GIF89a" + struct.pack("<HH", 120, 80) + b"\x00" * 8
    webp = (
        b"RIFF\x00\x00\x00\x00WEBPVP8X\x0a\x00\x00\x00\x00\x00\x00\x00"
        + (639).to_bytes(3, "little")
        + (479).to_bytes(3, "little")
    )
    comprobar(dimensiones(_png(40, 30)) == (40, 30), "dimensiones de un PNG")
    comprobar(dimensiones(jpeg) == (400, 300), "dimensiones de un JPEG")
    comprobar(dimensiones(gif) == (120, 80), "dimensiones de un GIF")
    comprobar(dimensiones(webp) == (640, 480), "dimensiones de un WebP")
    try:
        dimensiones(b"esto no es una imagen")
        comprobar(False, "un fichero que no es imagen se rechaza")
    except ErrorDeImagen:
        comprobar(True, "un fichero que no es imagen se rechaza")
    grande = Imagen("capturas/x.png", "image/png", "", 3000, 2000, 1)
    comprobar(grande.tokens_estimados < 2_000, "una imagen enorme cuesta como máximo ≈ 1.600 tokens (la API la reduce)")
    comprobar(Imagen("c", "image/png", "", 750, 1, 1).tokens_estimados == 1, "ancho × alto / 750 tokens")

    respuestas = [
        ([uso_herramienta("t1", "ver_imagen", ruta="diseno.png")], "tool_use"),
        ([texto("Veo la ficha Diseño.")], "end_turn"),
        ([texto("Respuesta con imagen adjunta.")], "end_turn"),
        ([texto("Segunda respuesta.")], "end_turn"),
    ]

    @con_montaje(respuestas)
    def _(m: Montaje) -> None:
        capturas = m.cfg.carpeta_capturas
        comprobar(
            capturas == m.carpeta / "documentos" / "capturas",
            "la carpeta de capturas por defecto es documentos/capturas",
        )
        capturas.mkdir(parents=True)
        (capturas / "diseno.png").write_bytes(_png(60, 40))
        (capturas / "Captura de pantalla 12.38.png").write_bytes(_png(50, 50))
        (capturas / "notas.txt").write_text("no es imagen", encoding="utf-8")
        (capturas / "pesada.png").write_bytes(_png(10, 10, relleno=300_000))
        (m.cfg.objetivo / "pruebas" / "dentro.png").write_bytes(_png(5, 5))

        # La raíz «capturas» enseña las imágenes; en «codigo» siguen ignoradas.
        comprobar(m.raices.resolver("capturas/diseno.png").absoluta.is_file(), "capturas/ permite imágenes")
        try:
            m.raices.resolver("codigo/pruebas/dentro.png")
            comprobar(False, "las imágenes del código siguen ignoradas")
        except ErrorDeRuta:
            comprobar(True, "las imágenes del código siguen ignoradas")
        comprobar("capturas/diseno.png" in m.agente.construir_sistema(), "las instrucciones listan las capturas")

        # Herramienta ver_imagen: resultado con bloque de imagen, y errores explicados.
        ok = m.herramientas.ejecutar("ver_imagen", {"ruta": "capturas/diseno.png"})
        comprobar(
            not ok.error and len(ok.imagenes) == 1 and ok.imagenes[0]["source"]["media_type"] == "image/png",
            "ver_imagen devuelve la imagen",
        )
        comprobar(
            m.herramientas.ejecutar("ver_imagen", {"ruta": "diseno.png"}).imagenes != [],
            "un nombre suelto se busca en capturas/",
        )
        comprobar(
            m.herramientas.ejecutar("ver_imagen", {"ruta": "capturas/notas.txt"}).error,
            "un fichero que no es imagen da error",
        )
        comprobar(
            m.herramientas.ejecutar("ver_imagen", {"ruta": "capturas/no-existe.png"}).error,
            "una imagen inexistente da error",
        )
        comprobar(
            m.herramientas.ejecutar("ver_imagen", {"ruta": "capturas/../../x.png"}).error,
            "no se puede salir de la carpeta",
        )
        m.cfg.imagen_max_mb = 0.1
        pesada = m.herramientas.ejecutar("ver_imagen", {"ruta": "capturas/pesada.png"})
        comprobar(pesada.error and "tope" in pesada.texto, "una imagen demasiado pesada se rechaza")
        m.cfg.imagen_max_mb = 5.0

        # Turno completo: el modelo abre la captura y la imagen llega en el siguiente envío.
        m.agente.turno("¿Qué ves en diseno.png?")
        resultado = m.agente.mensajes[2]["content"][0]
        comprobar(
            isinstance(resultado["content"], list) and resultado["content"][1]["type"] == "image",
            "el resultado de ver_imagen lleva el bloque de imagen",
        )
        enviado = m.api.peticiones[1]["messages"][2]["content"][0]["content"]
        comprobar(any(b.get("type") == "image" for b in enviado), "la imagen se envía al modelo en la vuelta siguiente")
        carpeta = m.registro.carpeta
        base64_png = resultado["content"][1]["source"]["data"]
        comprobar(
            base64_png not in (carpeta / "estado.json").read_text(encoding="utf-8")
            and base64_png not in (carpeta / "eventos.jsonl").read_text(encoding="utf-8")
            and base64_png not in (carpeta / "traspaso.md").read_text(encoding="utf-8"),
            "el estado, el registro y el traspaso no guardan la imagen en base64",
        )
        comprobar(
            "[imagen adjuntada" in (carpeta / "estado.json").read_text(encoding="utf-8"),
            "en su lugar queda una nota de texto",
        )
        comprobar(
            all("image" not in json.dumps(x) for x in sin_imagenes(m.agente.mensajes)[:1]),
            "sin_imagenes no toca los mensajes de texto",
        )

        # /imagen con nombre con espacios y pregunta: la imagen viaja con la pregunta.
        m.comandos.ejecutar("/imagen Captura de pantalla 12.38.png ¿Qué se solapa aquí?")
        ultimo = m.agente.mensajes[-2]["content"]  # [..., usuario con imagen, asistente]
        comprobar(
            [b["type"] for b in ultimo] == ["image", "text"] and ultimo[1]["text"] == "¿Qué se solapa aquí?",
            "/imagen con espacios en el nombre envía imagen y pregunta",
        )
        # /imagen sin pregunta: queda pendiente para el siguiente mensaje.
        m.comandos.ejecutar("/imagen diseno.png")
        comprobar(len(m.agente.adjuntos) == 1, "/imagen sin pregunta deja la imagen pendiente")
        m.agente.turno("Y ahora esta")
        comprobar(
            m.agente.adjuntos == [] and m.agente.mensajes[-2]["content"][0]["type"] == "image",
            "la imagen pendiente viaja con el siguiente mensaje y se consume",
        )
        m.comandos.ejecutar("/imagen no-existe.png")
        comprobar("No existe la imagen" in m.salida.getvalue(), "una imagen que no existe se explica")
        m.comandos.ejecutar("/capturas")
        comprobar("capturas/diseno.png" in m.salida.getvalue(), "/capturas lista las imágenes")


def prueba_markdown() -> None:
    print("\n7b) Guardado del Markdown")
    with tempfile.TemporaryDirectory() as tmp:
        destino = Path(tmp) / "salida" / "md"  # la carpeta no existe: se crea
        exportador = ExportadorMarkdown(destino, "2026-01-01_000000", consola()[0])
        primera = exportador.guardar_turno(["Hola **mundo**", "", "  segundo texto  "])
        segunda = exportador.guardar_turno(["Otro turno"])
        comprobar(
            primera is not None
            and primera.name == "2026-01-01_000000_t01.md"
            and primera.read_text(encoding="utf-8") == "Hola **mundo**\n\nsegundo texto\n",
            "guarda el texto del turno tal cual, creando la carpeta",
        )
        comprobar(segunda is not None and segunda.name.endswith("_t02.md"), "los turnos se numeran")
        comprobar(exportador.guardar_turno(["", "  "]) is None, "sin texto no se crea ningún fichero")
        reanudado = ExportadorMarkdown(destino, "2026-01-01_000000", consola()[0])
        comprobar(
            (reanudado.guardar_turno(["Más"]) or Path()).name.endswith("_t03.md"),
            "una sesión reanudada sigue la numeración sin pisar nada",
        )
        comprobar(
            ExportadorMarkdown(None, "x", consola()[0]).guardar_turno(["a"]) is None, "con carpeta None no guarda"
        )
        # Un fallo de escritura avisa una sola vez y no interrumpe.
        fichero = Path(tmp) / "es_un_fichero"
        fichero.write_text("x", encoding="utf-8")
        terminal, salida = consola()
        roto = ExportadorMarkdown(fichero / "dentro", "s", terminal)
        roto.guardar_turno(["a"])
        roto.guardar_turno(["b"])
        comprobar(salida.getvalue().count("No puedo guardar el Markdown") == 1, "un fallo de escritura avisa una vez")

    @con_montaje([])
    def _(m: Montaje) -> None:
        comprobar(m.cfg.carpeta_markdown is not None, "la carpeta de Markdown viene del toml")
        m.comandos.ejecutar("/markdown no")
        comprobar(m.cfg.carpeta_markdown is None, "/markdown no desactiva el guardado")
        m.comandos.ejecutar("/markdown /tmp/otra-carpeta-md")
        comprobar(m.cfg.carpeta_markdown == Path("/tmp/otra-carpeta-md"), "/markdown RUTA cambia la carpeta")

    comprobar(
        Config().carpeta_markdown == Path("~/tmp/asistente-mejoras").expanduser(),
        "por defecto: ~/tmp/asistente-mejoras",
    )


def prueba_lotes() -> None:
    print("\n7c) API por lotes")
    exito = SimpleNamespace(
        type="succeeded",
        message=SimpleNamespace(
            content=[SimpleNamespace(type="text", text="# Análisis\n\nHay 2 tareas pendientes.")],
            stop_reason="end_turn",
            usage=SimpleNamespace(
                input_tokens=100_000, output_tokens=10_000, cache_creation_input_tokens=0, cache_read_input_tokens=0
            ),
        ),
    )

    @con_montaje([], ("s",))
    def _(m: Montaje) -> None:
        api = m.api
        # Los ficheros gemelos idénticos solo se envían una vez.
        paquete = m.comandos.lotes.preparar("Revisa el módulo")
        rutas = [r for r, _ in paquete.incluidos]
        comprobar("docs/mejoras.md" in rutas and "codigo/cli/mod.py" in rutas, "el lote lleva documentos y código")
        comprobar(
            "codigo/app/mod.py" not in rutas and any("idéntico" in motivo for _, motivo in paquete.omitidos),
            "un gemelo idéntico se omite y se dice",
        )
        comprobar(
            "SECRETO" not in paquete.mensaje and ".git" not in " ".join(rutas), "el lote no lleva ficheros ignorados"
        )
        comprobar(
            "NO dispones de herramientas" in paquete.sistema and "<fichero ruta=" in paquete.mensaje,
            "el lote avisa de que no hay herramientas y marca los ficheros",
        )

        # Enviar (confirma con «s»).
        id_lote = m.comandos.lotes.enviar("Revisa el módulo", confirmar=True)
        peticion = api.lotes_creados[0]
        comprobar(id_lote == "msgbatch_PRUEBA" and peticion["custom_id"] == "consulta-1", "enviar crea el lote")
        comprobar(
            peticion["params"]["model"] == m.cfg.modelo
            and peticion["params"]["max_tokens"] == m.cfg.max_tokens
            and peticion["params"]["output_config"] == {"effort": m.cfg.esfuerzo}
            and "tools" not in peticion["params"],
            "el lote usa el modelo, max_tokens y esfuerzo configurados y no lleva herramientas",
        )
        comprobar(
            (m.cfg.carpeta_lotes / "msgbatch_PRUEBA" / "lote.json").is_file()
            and (m.cfg.carpeta_lotes / "msgbatch_PRUEBA" / "mensaje.md").is_file(),
            "el lote se guarda en disco",
        )
        comprobar(m.comandos.lotes.resolver_id("") == "msgbatch_PRUEBA", "«último» resuelve al más reciente")

        # Recoger antes de tiempo: sigue en curso y no cuesta nada.
        comprobar(m.comandos.lotes.recoger("msgbatch_PRUEBA").estado == "en curso", "un lote en curso no se recoge")
        comprobar(m.contador.llamadas == 0, "y no gasta nada")

        # Recoger terminado: texto, coste con 50 % de descuento y copia en Markdown.
        api.estado_lote, api.resultado_lote = "ended", exito
        m.comandos.recoger_y_mostrar("msgbatch_PRUEBA")
        coste_normal = coste_de(m.cfg.modelo, Uso(entrada=100_000, salida=10_000))
        comprobar(
            coste_normal is not None and abs(m.contador.coste_total() - coste_normal * 0.5) < 1e-9,
            f"el lote se cobra con el 50 % ({m.contador.coste_total():.4f} frente a {coste_normal})",
        )
        comprobar(
            any("(lotes)" in linea for linea in m.contador.desglose()), "el gasto por lotes sale aparte en el desglose"
        )
        comprobar("Hay 2 tareas pendientes." in m.salida.getvalue(), "el resultado se enseña en pantalla")
        comprobar(
            len(list((m.cfg.carpeta_markdown or Path()).glob("lote_PRUEBA.md"))) == 1,
            "el resultado se exporta a Markdown",
        )
        comprobar(
            [x["role"] for x in m.agente.mensajes] == ["user", "assistant"],
            "el resultado pasa a la conversación para poder seguir",
        )

        # Recoger otra vez: copia local, sin cobrar de nuevo.
        antes = m.contador.coste_total()
        segunda = m.comandos.lotes.recoger("msgbatch_PRUEBA")
        comprobar(segunda.ya_recogido and m.contador.coste_total() == antes, "recoger dos veces no cobra dos veces")

        listado = m.comandos.lotes.listar(con_estado=False)
        comprobar(len(listado) == 1 and listado[0]["recogido"] is True, "el lote queda registrado como recogido")

    @con_montaje([])
    def _(m: Montaje) -> None:
        # Errores de la API: se explican; nada se cobra.
        carpeta = m.cfg.carpeta_lotes / "msgbatch_MAL"
        carpeta.mkdir(parents=True)
        (carpeta / "lote.json").write_text('{"id": "msgbatch_MAL", "modelo": "claude-sonnet-5-5"}', encoding="utf-8")
        m.api.estado_lote = "ended"
        m.api.resultado_lote = SimpleNamespace(type="errored", error=SimpleNamespace(message="petición no válida"))
        resultado = m.comandos.lotes.recoger("msgbatch_MAL")
        comprobar(
            resultado.estado == "error" and "petición no válida" in resultado.texto and m.contador.llamadas == 0,
            "un lote con error se explica y no se cobra",
        )
        m.api.resultado_lote = SimpleNamespace(type="expired")
        comprobar(m.comandos.lotes.recoger("msgbatch_MAL").estado == "caducado", "un lote caducado se dice")
        try:
            Lotes(m.agente, m.api, m.registro, m.contador, m.terminal, m.agente.exportador).resolver_id("ultimo")
            comprobar(True, "hay un lote previo")
        except ErrorDeApi:
            comprobar(False, "hay un lote previo")
        comprobar(
            coste_de("claude-sonnet-5-5 (lotes)", Uso(entrada=1_000_000))
            == (coste_de("claude-sonnet-5-5", Uso(entrada=1_000_000)) or 0) * 0.5,
            "coste_de aplica el descuento de lotes",
        )


def prueba_aplicacion() -> None:
    print("\n8) Arranque completo (principal)")
    with tempfile.TemporaryDirectory() as tmp:
        carpeta = crear_entorno(Path(tmp))
        api = ApiFalsa([([texto("Respuesta del modelo.")], "end_turn")])
        terminal, salida = consola()
        antes = aplicacion.cargar_config

        def con_carpeta_de_prueba(fichero: Path | None, cambios: dict[str, Any] | None = None) -> Config:
            return antes(fichero, cambios, carpeta_asistente=carpeta)

        aplicacion.cargar_config = con_carpeta_de_prueba  # type: ignore[assignment]
        try:
            codigo = aplicacion.principal(
                ["--prompt", "hola", "--modelo", "claude-haiku-5-5", "--sin-color"], api=api, terminal=terminal
            )
        finally:
            aplicacion.cargar_config = antes
        comprobar(codigo == 0 and api.peticiones[0]["model"] == "claude-haiku-5-5", "--modelo llega a la petición")
        texto_salida = salida.getvalue()
        comprobar(
            "Respuesta del modelo." in texto_salida
            and "Sesión terminada" in texto_salida
            and "Reanudar" in texto_salida,
            "enseña la respuesta y el resumen final",
        )
        sesiones = list((carpeta / "sesiones").iterdir())
        comprobar(len(sesiones) == 1 and (sesiones[0] / "traspaso.md").is_file(), "deja la sesión guardada")


def prueba_bucle_interactivo() -> None:
    print("\n9) Sesión interactiva guionizada")
    with tempfile.TemporaryDirectory() as tmp:
        carpeta = crear_entorno(Path(tmp))
        api = ApiFalsa([([texto("Análisis hecho.")], "end_turn"), ([texto("Segunda respuesta.")], "end_turn")])
        # Se escribe: una orden desconocida, un mensaje de dos líneas (con «\\»), /analizar, /coste y /salir.
        terminal, salida = consola("/ayuda", "primera línea\\", "segunda línea", "/analizar", "", "/coste", "/salir")
        antes = aplicacion.cargar_config

        def con_carpeta_de_prueba(fichero: Path | None, cambios: dict[str, Any] | None = None) -> Config:
            return antes(fichero, cambios, carpeta_asistente=carpeta)

        aplicacion.cargar_config = con_carpeta_de_prueba  # type: ignore[assignment]
        try:
            codigo = aplicacion.principal(["--sin-color"], api=api, terminal=terminal)
        finally:
            aplicacion.cargar_config = antes
        enviado = next(m for m in api.peticiones[0]["messages"] if m["role"] == "user")["content"]
        envio = enviado if isinstance(enviado, str) else enviado[0]["text"]
        comprobar(
            codigo == 0 and envio == "primera línea\nsegunda línea",
            "un mensaje de varias líneas llega entero al modelo",
        )
        comprobar("Esfuerzo:   high" in salida.getvalue(), "el arranque muestra el esfuerzo")
        comprobar(
            "Órdenes" in salida.getvalue() and "Análisis hecho." in salida.getvalue(),
            "/ayuda y /analizar funcionan en el bucle",
        )
        comprobar(
            "Segunda respuesta." in salida.getvalue() and "Total:" in salida.getvalue(),
            "tras /analizar se puede seguir y ver el coste",
        )

        # El indicador usa el nombre configurado: «rafa» por defecto y cambiable con --nombre.
        comprobar(Config().nombre_usuario == "rafa", "el nombre por defecto del indicador es «rafa»")
        indicadores: list[str] = []

        def entrada_registrando(indicador: str) -> str:
            indicadores.append(indicador)
            return "/salir"

        terminal2 = Terminal(color=False, salida=io.StringIO(), entrada=entrada_registrando)
        aplicacion.cargar_config = con_carpeta_de_prueba  # type: ignore[assignment]
        try:
            aplicacion.principal(["--sin-color", "--nombre", "Ana"], api=ApiFalsa([]), terminal=terminal2)
        finally:
            aplicacion.cargar_config = antes
        comprobar(indicadores == ["Ana> "], "--nombre cambia el indicador de entrada")

        # --lote --esperar: envía (confirma «s»), espera, recoge y termina sin entrar en el diálogo.
        api_lote = ApiFalsa([])
        api_lote.estado_lote = "ended"
        api_lote.resultado_lote = SimpleNamespace(
            type="succeeded",
            message=SimpleNamespace(
                content=[SimpleNamespace(type="text", text="Respuesta del lote")],
                stop_reason="end_turn",
                usage=SimpleNamespace(
                    input_tokens=10, output_tokens=5, cache_creation_input_tokens=0, cache_read_input_tokens=0
                ),
            ),
        )
        terminal3, salida3 = consola("s")
        aplicacion.cargar_config = con_carpeta_de_prueba  # type: ignore[assignment]
        try:
            codigo3 = aplicacion.principal(
                ["--sin-color", "--lote", "Revisa", "--esperar"], api=api_lote, terminal=terminal3
            )
        finally:
            aplicacion.cargar_config = antes
        comprobar(
            codigo3 == 0 and "Respuesta del lote" in salida3.getvalue() and len(api_lote.lotes_creados) == 1,
            "--lote --esperar envía, espera y muestra el resultado",
        )


def main() -> int:
    for prueba in (
        prueba_costes,
        prueba_config,
        prueba_raices,
        prueba_herramientas,
        prueba_cliente,
        prueba_agente,
        prueba_comandos,
        prueba_colores,
        prueba_markdown,
        prueba_lotes,
        prueba_imagenes,
        prueba_aplicacion,
        prueba_bucle_interactivo,
    ):
        prueba()
    print()
    if FALLOS:
        print(f"✖ {len(FALLOS)} comprobación(es) han fallado:")
        for f in FALLOS:
            print(f"   - {f}")
        return 1
    print("Todas las comprobaciones han pasado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
