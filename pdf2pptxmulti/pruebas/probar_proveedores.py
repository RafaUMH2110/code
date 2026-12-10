"""
Pruebas de las peticiones a OpenAI y Google contra un servidor local que las imita.

Aquí no se simula el SDK, sino el otro extremo del cable: los paquetes `openai` y
`google-genai` de verdad serializan la petición y leen la respuesta, y se
comprueba qué JSON sale exactamente, cómo se cuentan los tokens y qué pasa con
los errores y los envíos por lotes. No se llama a ninguna API real ni se gasta
nada.

Lo que NO demuestra: que el servicio real acepte esas peticiones. Los formatos
salen de su documentación; la primera conversión con una clave tuya es la que
lo confirma.

    python probar_proveedores.py
"""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ.parent / "app-macos"))

CLAVE_OPENAI = "sk-proj-falsa-para-pruebas-000000000001"
CLAVE_GOOGLE = "AIzaFalsaParaPruebas000000000000001"

# Nada de claves del equipo, ni de su historial, ni de salir a la red.
for _nombre in list(os.environ):
    if "KEY" in _nombre and re.match(r"(ANTHROPIC|OPENAI|GEMINI|GOOGLE)", _nombre):
        del os.environ[_nombre]
os.environ["OPENAI_API_KEY"] = CLAVE_OPENAI
os.environ["GEMINI_API_KEY"] = CLAVE_GOOGLE
os.environ["HOME"] = tempfile.mkdtemp(prefix="pdf2pptxmulti-pruebas-")
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"


# ── El servidor de mentira ──────────────────────────────────────────────────


def ejemplo(esquema: dict[str, Any]) -> Any:
    """Un valor que cumple el esquema JSON pedido (lo justo para montar diapositivas)."""
    if "enum" in esquema:
        return esquema["enum"][0]
    tipo = esquema.get("type")
    if isinstance(tipo, list):
        tipo = tipo[0]
    if tipo == "object":
        return {nombre: ejemplo(hijo) for nombre, hijo in esquema.get("properties", {}).items()}
    if tipo == "array":
        return [ejemplo(esquema["items"]) for _ in range(2)]
    if tipo == "integer":
        return 1
    if tipo == "number":
        return 1.0
    if tipo == "boolean":
        return False
    return "La realimentación reduce el error"


@dataclass
class Visto:
    metodo: str
    ruta: str
    cabeceras: dict[str, str]
    cuerpo: bytes

    @property
    def json(self) -> Any:
        return json.loads(self.cuerpo or b"null")


@dataclass
class Estado:
    vistos: list[Visto] = field(default_factory=list)
    guion: list[tuple[str, int, Any]] = field(default_factory=list)  # (ruta, código, cuerpo) por orden
    ficheros: dict[str, bytes] = field(default_factory=dict)
    lotes: dict[str, str] = field(default_factory=dict)  # envío → fichero de entrada
    borrados: list[str] = field(default_factory=list)

    def reiniciar(self) -> None:
        self.__init__()

    def peticiones(self, trozo: str) -> list[Visto]:
        return [v for v in self.vistos if trozo in v.ruta and v.metodo == "POST"]


ESTADO = Estado()


def respuesta_openai(peticion: dict[str, Any], **cambios: Any) -> dict[str, Any]:
    texto = json.dumps(ejemplo(peticion["text"]["format"]["schema"]), ensure_ascii=False)
    base = {
        "id": "resp_1", "object": "response", "created_at": 0, "model": peticion["model"],
        "status": "completed", "parallel_tool_calls": False, "tool_choice": "auto", "tools": [],
        "output": [
            {"type": "reasoning", "id": "rs_1", "summary": []},
            {"type": "message", "id": "msg_1", "status": "completed", "role": "assistant",
             "content": [{"type": "output_text", "text": texto, "annotations": []}]},
        ],
        "usage": {
            "input_tokens": 1000, "input_tokens_details": {"cached_tokens": 100, "cache_write_tokens": 50},
            "output_tokens": 200, "output_tokens_details": {"reasoning_tokens": 60}, "total_tokens": 1200,
        },
    }
    return {**base, **cambios}


def respuesta_interaccion(peticion: dict[str, Any], **cambios: Any) -> dict[str, Any]:
    texto = json.dumps(ejemplo(peticion["response_format"]["schema"]), ensure_ascii=False)
    base = {
        "id": "int_1", "status": "completed", "model": peticion["model"], "object": "interaction",
        "created": "2026-12-10T00:00:00Z", "updated": "2026-12-10T00:00:00Z",
        "steps": [
            {"type": "thought", "signature": "x"},
            {"type": "model_output", "content": [{"type": "text", "text": texto}]},
        ],
        "usage": {"total_input_tokens": 1000, "total_cached_tokens": 100, "total_output_tokens": 200,
                  "total_thought_tokens": 50, "total_tokens": 1250},
    }
    return {**base, **cambios}


def respuesta_generacion(peticion: dict[str, Any]) -> dict[str, Any]:
    esquema = peticion["generation_config"]["response_json_schema"]
    texto = json.dumps(ejemplo(esquema), ensure_ascii=False)
    return {
        "candidates": [{"content": {"role": "model", "parts": [{"text": texto}]}, "finishReason": "STOP"}],
        "usageMetadata": {"promptTokenCount": 1000, "candidatesTokenCount": 200, "thoughtsTokenCount": 50},
    }


class Manejador(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_args: Any) -> None:  # en silencio
        pass

    def _enviar(self, codigo: int, cuerpo: Any, cabeceras: dict[str, str] | None = None) -> None:
        datos = cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(datos)))
        for nombre, valor in (cabeceras or {}).items():
            self.send_header(nombre, valor)
        self.end_headers()
        self.wfile.write(datos)

    def _cuerpo(self) -> bytes:
        if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
            trozos = []
            while True:
                largo = int(self.rfile.readline().strip() or b"0", 16)
                if largo == 0:
                    self.rfile.readline()
                    return b"".join(trozos)
                trozos.append(self.rfile.read(largo))
                self.rfile.readline()
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def _atender(self) -> None:
        cuerpo = self._cuerpo()
        ruta = self.path.split("?")[0]
        ESTADO.vistos.append(
            Visto(self.command, ruta, {k.lower(): v for k, v in self.headers.items()}, cuerpo)
        )
        for i, (trozo, codigo, respuesta) in enumerate(ESTADO.guion):
            if trozo in ruta and self.command == "POST":
                del ESTADO.guion[i]
                if callable(respuesta):
                    respuesta = respuesta(json.loads(cuerpo))
                return self._enviar(codigo, respuesta)
        # Las dos API cuelgan de /v1: las de Google se reconocen por su cabecera y se
        # renombran a /g/ (según la versión del SDK es /v1 o /v1beta).
        if self.headers.get("x-goog-api-key"):
            ruta = re.sub(r"/v1(beta)?/", "/g/", ruta)
        manejar = getattr(self, f"_{self.command.lower()}")
        manejar(ruta, cuerpo)

    do_GET = do_POST = do_DELETE = _atender

    def _post(self, ruta: str, cuerpo: bytes) -> None:
        host = f"http://127.0.0.1:{self.server.server_address[1]}"
        if ruta == "/v1/responses":
            return self._enviar(200, respuesta_openai(json.loads(cuerpo)))
        if ruta == "/v1/files":  # multipart: nos quedamos con las líneas JSONL
            nombre = f"file-{len(ESTADO.ficheros)}"
            lineas = [x for x in cuerpo.split(b"\r\n") if x.startswith(b'{"custom_id"')]
            ESTADO.ficheros[nombre] = lineas[0] if lineas else b""
            return self._enviar(200, {"id": nombre, "object": "file", "bytes": len(cuerpo), "created_at": 0,
                                      "filename": "x.jsonl", "purpose": "batch", "status": "processed"})
        if ruta == "/v1/batches":
            nombre = f"batch_{len(ESTADO.lotes)}"
            ESTADO.lotes[nombre] = json.loads(cuerpo)["input_file_id"]
            return self._enviar(200, self._lote_openai(nombre, "validating"))
        if ruta == "/g/interactions":
            return self._enviar(200, respuesta_interaccion(json.loads(cuerpo)))
        if ruta == "/upload/g/files":
            return self._enviar(200, {}, {"x-goog-upload-url": f"{host}/sesion/{len(ESTADO.ficheros)}",
                                          "x-goog-upload-status": "active"})
        if ruta.startswith("/sesion/"):
            nombre = f"entrada{len(ESTADO.ficheros)}"
            ESTADO.ficheros[nombre] = cuerpo
            return self._enviar(
                200, {"file": {"name": f"files/{nombre}", "mimeType": "jsonl", "state": "ACTIVE"}},
                {"x-goog-upload-status": "final"},
            )
        if ruta.endswith(":batchGenerateContent"):
            nombre = f"lote{len(ESTADO.lotes)}"
            ESTADO.lotes[nombre] = json.loads(cuerpo)["batch"]["inputConfig"]["fileName"].split("/")[-1]
            return self._enviar(200, {"name": f"batches/{nombre}", "metadata": {"state": "BATCH_STATE_PENDING"}})
        self._enviar(404, {"error": {"message": f"ruta desconocida {ruta}", "code": 404}})

    def _lote_openai(self, nombre: str, estado: str) -> dict[str, Any]:
        return {
            "id": nombre, "object": "batch", "endpoint": "/v1/responses", "completion_window": "24h",
            "created_at": 0, "status": estado, "input_file_id": ESTADO.lotes[nombre],
            "output_file_id": f"salida-{nombre}" if estado == "completed" else None,
            "request_counts": {"total": 1, "completed": 1 if estado == "completed" else 0, "failed": 0},
        }

    def _get(self, ruta: str, _cuerpo: bytes) -> None:
        if ruta == "/v1/models":
            return self._enviar(200, {"object": "list", "data": [
                {"id": "gpt-6.2-sol", "object": "model", "created": 0, "owned_by": "openai"}]})
        if ruta == "/g/models":
            return self._enviar(200, {"models": [{"name": "models/gemini-4-hydrogen",
                                                  "displayName": "Gemini 4 Hydrogen",
                                                  "outputTokenLimit": 65536}]})
        if ruta.startswith("/v1/batches/"):
            return self._enviar(200, self._lote_openai(ruta.rsplit("/", 1)[1], "completed"))
        if ruta.startswith("/v1/files/salida-"):
            entrada = ESTADO.lotes[ruta.split("/")[3].removeprefix("salida-")]
            salida = []
            for linea in ESTADO.ficheros[entrada].splitlines():
                peticion = json.loads(linea)
                salida.append(json.dumps({
                    "id": "br", "custom_id": peticion["custom_id"], "error": None,
                    "response": {"status_code": 200, "body": respuesta_openai(peticion["body"])},
                }))
            return self._enviar(200, "\n".join(salida).encode())
        if ruta.startswith("/g/batches/"):
            nombre = ruta.rsplit("/", 1)[1]
            return self._enviar(200, {"name": f"batches/{nombre}", "done": True, "metadata": {
                "state": "BATCH_STATE_SUCCEEDED", "output": {"responsesFile": f"files/salida-{nombre}"}}})
        if "/files/salida-" in ruta:
            nombre = ruta.split("salida-")[1].split(":")[0]
            salida = []
            for linea in ESTADO.ficheros[ESTADO.lotes[nombre]].decode().splitlines():
                peticion = json.loads(linea)
                salida.append(json.dumps(
                    {"key": peticion["key"], "response": respuesta_generacion(peticion["request"])}))
            return self._enviar(200, "\n".join(salida).encode())
        self._enviar(404, {"error": {"message": f"ruta desconocida {ruta}", "code": 404}})

    def _delete(self, ruta: str, _cuerpo: bytes) -> None:
        ESTADO.borrados.append(ruta.rsplit("/", 1)[1])
        self._enviar(200, {"id": ruta.rsplit("/", 1)[1], "object": "file", "deleted": True})


SERVIDOR = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
threading.Thread(target=SERVIDOR.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{SERVIDOR.server_address[1]}"
os.environ["OPENAI_BASE_URL"] = f"{BASE}/v1"
os.environ["GOOGLE_GEMINI_BASE_URL"] = BASE

from motor import configuracion, lotes  # noqa: E402
from motor import pdf_a_pptx as app  # noqa: E402

configuracion.ESPERA_BASE_SEGUNDOS = 0.01
lotes.ESPERA_LOTE = 0.25

# ── Utilidades ──────────────────────────────────────────────────────────────

FALLOS: list[str] = []


def comprobar(condicion: Any, que: str) -> None:
    print(("  ✓ " if condicion else "  ✗ ") + que)
    if not condicion:
        FALLOS.append(que)


ENTRADAS = RAIZ / "entradas"
if not (ENTRADAS / "apunte.pdf").exists():
    subprocess.run([sys.executable, str(RAIZ / "crear_pdfs.py")], check=True)
PDF = ENTRADAS / "apunte.pdf"
SALIDAS = RAIZ / "salidas"
SALIDAS.mkdir(exist_ok=True)

ESQUEMA = {
    "type": "object", "additionalProperties": False, "required": ["titulo"],
    "properties": {"titulo": {"type": "string"}},
}
PDF_B64 = base64.b64encode(b"%PDF-1.4 de mentira").decode()
CONTENIDO = [
    {"type": "document", "title": "apunte, páginas 1-2",
     "source": {"type": "base64", "media_type": "application/pdf", "data": PDF_B64}},
    {"type": "text", "text": "Haz las diapositivas"},
]


def pedir(modelo: str, **opciones: Any) -> tuple[dict[str, Any] | None, Any, str]:
    """Una llamada suelta con el motor: (respuesta, cfg, mensaje de error)."""
    cfg = app.Config(modelo=modelo, **{"max_tokens": 4000, **opciones})
    try:
        datos = app.llamar_modelo(
            app.crear_cliente("", modelo), cfg,
            sistema="Eres docente", contenido=CONTENIDO, esquema=ESQUEMA, etiqueta="prueba",
        )
    except app.ErrorDeUso as exc:
        return None, cfg, str(exc)
    return datos, cfg, ""


def error_api(mensaje: str, **extra: Any) -> dict[str, Any]:
    return {"error": {"message": mensaje, **extra}}


# ── 1. OpenAI ───────────────────────────────────────────────────────────────


def prueba_openai() -> None:
    print("\n1) OpenAI · Responses API: qué se envía")
    ESTADO.reiniciar()
    datos, cfg, error = pedir("gpt-6.2-sol", effort="high", detalle_pdf="high", verbosidad="low",
                              modo_pro=True)
    comprobar(datos and not error, f"responde ({error})")
    v = ESTADO.peticiones("/v1/responses")[0]
    p = v.json
    comprobar(v.cabeceras.get("authorization") == f"Bearer {CLAVE_OPENAI}", "con la clave de OpenAI")
    comprobar([m["role"] for m in p["input"]] == ["developer", "user"], "mensajes developer y user")
    fichero, texto = p["input"][1]["content"]
    comprobar(
        fichero["type"] == "input_file" and fichero["file_data"] == f"data:application/pdf;base64,{PDF_B64}"
        and fichero["filename"].endswith(".pdf") and fichero["detail"] == "high",
        f"el PDF va como input_file en base64 con detail=high ({fichero.get('filename')})",
    )
    comprobar(texto == {"type": "input_text", "text": "Haz las diapositivas"}, "y el texto como input_text")
    formato = p["text"]["format"]
    comprobar(formato["type"] == "json_schema" and formato["strict"] and formato["schema"] == ESQUEMA,
              "salida estructurada estricta con nuestro esquema")
    comprobar(p["text"]["verbosity"] == "low", "text.verbosity")
    comprobar(p["reasoning"] == {"effort": "high", "mode": "pro"}, f"reasoning ({p.get('reasoning')})")
    comprobar(p["max_output_tokens"] == 4000 and p["store"] is False, "max_output_tokens y store=false")
    comprobar(
        p["prompt_cache_options"] == {"mode": "explicit", "ttl": "30m"}
        and p["input"][0]["content"][0]["prompt_cache_breakpoint"] == {"mode": "explicit"},
        "caché explícita solo del prompt de sistema",
    )
    comprobar(not {"temperature", "top_p", "service_tier"} & set(p), "sin temperature, top_p ni service_tier")
    c = cfg.contador
    comprobar(
        (c.entrada, c.salida, c.cache_escritura, c.cache_lectura) == (850, 200, 50, 100),
        f"tokens: la entrada no cuenta dos veces la caché ({c.entrada}, {c.salida}, "
        f"{c.cache_escritura}, {c.cache_lectura})",
    )

    print("\n2) OpenAI · Flex")
    ESTADO.reiniciar()
    _, cfg, error = pedir("gpt-6.1-terra", effort="none", servicio="flex")
    p = ESTADO.peticiones("/v1/responses")[0].json
    comprobar(p["service_tier"] == "flex" and cfg.contador.descuento == 0.5,
              f"se pide flex y se cuenta a mitad de precio ({error})")
    comprobar(p["reasoning"] == {"effort": "none"}, "«none» llega tal cual donde existe")
    ESTADO.reiniciar()
    _, cfg, _ = pedir("gpt-6.2-astra", effort="none", servicio="flex")
    p = ESTADO.peticiones("/v1/responses")[0].json
    comprobar("service_tier" not in p and cfg.contador.descuento == 1.0, "astra no tiene flex: no se pide")
    comprobar(p["reasoning"] == {"effort": "low"}, "ni «none»: se sube a «low»")

    print("\n3) OpenAI · errores")
    ESTADO.reiniciar()
    ESTADO.guion = [("/v1/responses", 400, error_api(
        "Unsupported parameter: 'text.verbosity' is not supported with this model.", param="text.verbosity"))]
    datos, _, error = pedir("gpt-6.2-sol", verbosidad="high")
    envios = ESTADO.peticiones("/v1/responses")
    comprobar(datos and len(envios) == 2 and "verbosity" not in envios[1].json["text"],
              f"un parámetro no admitido se quita y se repite ({error})")
    ESTADO.reiniciar()
    ESTADO.guion = [("/v1/responses", 429, error_api("Rate limit reached"))]
    datos, _, error = pedir("gpt-6.2-sol")
    comprobar(datos and len(ESTADO.peticiones("/v1/responses")) == 2, f"un 429 se reintenta ({error})")
    ESTADO.reiniciar()
    ESTADO.guion = [("/v1/responses", 429, error_api("You exceeded your quota", code="insufficient_quota"))]
    datos, _, error = pedir("gpt-6.2-sol")
    comprobar(not datos and "saldo" in error and len(ESTADO.peticiones("/v1/responses")) == 1,
              f"sin saldo no se reintenta ({error})")
    ESTADO.reiniciar()
    ESTADO.guion = [("/v1/responses", 401, error_api(f"Incorrect API key provided: {CLAVE_OPENAI}"))]
    _, _, error = pedir("gpt-6.2-sol")
    comprobar("no es válida" in error and CLAVE_OPENAI not in error, f"clave mala, sin enseñarla ({error})")
    ESTADO.reiniciar()
    ESTADO.guion = [("/v1/responses", 200, lambda p: respuesta_openai(
        p, status="incomplete", incomplete_details={"reason": "max_output_tokens"}))]
    datos, _, error = pedir("gpt-6.2-sol")
    topes = [v.json["max_output_tokens"] for v in ESTADO.peticiones("/v1/responses")]
    comprobar(datos and topes == [4000, 8000], f"truncada: se repite con el doble ({topes} {error})")
    ESTADO.reiniciar()
    ESTADO.guion = [("/v1/responses", 200, lambda p: respuesta_openai(p, output=[
        {"type": "message", "id": "m", "status": "completed", "role": "assistant",
         "content": [{"type": "refusal", "refusal": "No puedo"}]}]))]
    _, _, error = pedir("gpt-6.2-sol")
    comprobar("rechazado" in error, f"la negativa se explica ({error})")


# ── 2. Google ───────────────────────────────────────────────────────────────


def prueba_google() -> None:
    print("\n4) Google · Interactions API: qué se envía")
    ESTADO.reiniciar()
    datos, cfg, error = pedir("gemini-4-hydrogen", effort="medium", detalle_pdf="high", max_tokens=100_000)
    comprobar(datos and not error, f"responde ({error})")
    v = ESTADO.peticiones("/v1/interactions")[0]
    p = v.json
    comprobar(v.cabeceras.get("x-goog-api-key") == CLAVE_GOOGLE, "con la clave de Google")
    comprobar(p["system_instruction"] == "Eres docente", "system_instruction")
    comprobar([paso["type"] for paso in p["input"]] == ["user_input"], "el SDK agrupa los bloques en user_input")
    documento, texto = p["input"][0]["content"]
    comprobar(
        documento == {"type": "document", "data": PDF_B64, "mime_type": "application/pdf", "resolution": "high"},
        f"el PDF va como bloque document con resolution ({sorted(documento)})",
    )
    comprobar(texto == {"type": "text", "text": "Haz las diapositivas"}, "y el texto como bloque text")
    comprobar(p["generation_config"] == {"max_output_tokens": 65_536, "thinking_level": "medium"},
              f"generation_config, sin pasar de 65 536 ({p.get('generation_config')})")
    formato = p["response_format"]
    comprobar(formato == {"type": "text", "mime_type": "application/json", "schema": ESQUEMA},
              f"response_format con nuestro esquema ({sorted(formato)})")
    comprobar(p["store"] is False and "service_tier" not in p, "store=false y sin service_tier")
    comprobar(not {"temperature", "top_p", "top_k"} & set(p["generation_config"]), "sin temperature")
    c = cfg.contador
    comprobar((c.entrada, c.salida, c.cache_lectura) == (900, 250, 100),
              f"tokens: el razonamiento cuenta como salida ({c.entrada}, {c.salida}, {c.cache_lectura})")

    ESTADO.reiniciar()
    _, cfg, error = pedir("gemini-4-carbon", effort="max", servicio="flex")
    p = ESTADO.peticiones("/v1/interactions")[0].json
    comprobar(p.get("service_tier") == "flex" and cfg.contador.descuento == 0.5, f"flex ({error})")
    comprobar(p["generation_config"]["thinking_level"] == "high", "«max» no existe en Carbon: va «high»")

    print("\n5) Google · errores")
    ESTADO.reiniciar()
    ESTADO.guion = [("/v1/interactions", 429, error_api("Resource exhausted", code=429))]
    datos, _, error = pedir("gemini-4-hydrogen")
    n = len(ESTADO.peticiones("/v1/interactions"))
    comprobar(datos and n == 2, f"un 429 lo reintenta el motor, no también el SDK ({n} envíos; {error})")
    ESTADO.reiniciar()
    ESTADO.guion = [("/v1/interactions", 503, error_api("overloaded", code=503))] * 2
    datos, _, error = pedir("gemini-4-hydrogen")
    n = len(ESTADO.peticiones("/v1/interactions"))
    comprobar(datos and n == 3, f"dos 503 seguidos: al tercero ({n} envíos; {error})")
    ESTADO.reiniciar()
    ESTADO.guion = [("/v1/interactions", 400, error_api("thinking_level is not supported", code=400))]
    datos, _, error = pedir("gemini-4-hydrogen", effort="low")
    envios = ESTADO.peticiones("/v1/interactions")
    comprobar(datos and len(envios) == 2 and "thinking_level" not in envios[1].json["generation_config"],
              f"un parámetro no admitido se quita y se repite ({error})")
    ESTADO.reiniciar()
    ESTADO.guion = [("/v1/interactions", 400, error_api("API key not valid. Please pass a valid API key.",
                                                            code=400, status="INVALID_ARGUMENT"))]
    _, _, error = pedir("gemini-4-hydrogen")
    comprobar("no es válida" in error and CLAVE_GOOGLE not in error, f"clave mala ({error})")
    ESTADO.reiniciar()
    ESTADO.guion = [("/v1/interactions", 404, error_api("model not found", code=404))]
    _, _, error = pedir("gemini-no-existe")
    comprobar("no existe" in error, f"modelo desconocido ({error})")
    ESTADO.reiniciar()
    ESTADO.guion = [("/v1/interactions", 200, lambda p: respuesta_interaccion(p, status="incomplete"))]
    datos, _, error = pedir("gemini-4-hydrogen")
    topes = [v.json["generation_config"]["max_output_tokens"] for v in ESTADO.peticiones("/v1/interactions")]
    comprobar(datos and topes == [4000, 8000], f"truncada: se repite con el doble ({topes} {error})")


# ── 3. Conversión entera y lotes ────────────────────────────────────────────


def convertir(modelo: str, nombre: str, *extra: str) -> int:
    salida = SALIDAS / nombre
    salida.unlink(missing_ok=True)
    return app.main([str(PDF), "-o", str(salida), "--modelo", modelo, "--sin-cache", "--sin-historial", *extra])


def convertir_carpeta(modelo: str, *extra: str) -> tuple[int, Path]:
    """El modo lote solo actúa al convertir una carpeta: se prepara una con el PDF."""
    carpeta = Path(tempfile.mkdtemp(prefix="pdf2pptxmulti-lote-"))
    shutil.copy(PDF, carpeta / "apunte.pdf")
    codigo = app.main([str(carpeta), "--modelo", modelo, "--sin-cache", "--sin-historial", "--modo-lote", *extra])
    return codigo, carpeta / "pptx" / "apunte.pptx"


def prueba_conversiones() -> None:
    from pptx import Presentation

    for numero, modelo, ruta in (
        (6, "gpt-6.2-sol", "/v1/responses"), (7, "gemini-4-hydrogen", "/v1/interactions"),
    ):
        print(f"\n{numero}) Conversión entera con {modelo}")
        ESTADO.reiniciar()
        nombre = f"proveedor-{modelo}.pptx"
        codigo = convertir(modelo, nombre)
        salida = SALIDAS / nombre
        comprobar(codigo == 0 and salida.is_file(), f"genera el .pptx (código {codigo})")
        if salida.is_file():
            comprobar(len(Presentation(str(salida)).slides) >= 3, "con sus diapositivas")
        comprobar(ESTADO.peticiones(ruta), f"{len(ESTADO.peticiones(ruta))} llamada(s) a {ruta}")

    print("\n8) OpenAI · modo lote")
    ESTADO.reiniciar()
    codigo, salida = convertir_carpeta("gpt-6.1-terra", "--servicio", "flex")
    comprobar(codigo == 0 and salida.is_file(), f"genera el .pptx (código {codigo})")
    envio = ESTADO.peticiones("/v1/batches")
    comprobar(envio and envio[0].json == {
        "input_file_id": "file-0", "endpoint": "/v1/responses", "completion_window": "24h"}, "crea el envío")
    linea = json.loads(next(iter(ESTADO.ficheros.values())).splitlines()[0])
    comprobar(
        linea["method"] == "POST" and linea["url"] == "/v1/responses" and linea["body"]["store"] is False
        and "service_tier" not in linea["body"],
        "cada línea del JSONL es una petición a /v1/responses, sin flex",
    )
    subida = ESTADO.peticiones("/v1/files")[0]
    comprobar(b'name="purpose"\r\n\r\nbatch' in subida.cuerpo, "el fichero se sube con purpose=batch")
    comprobar("file-0" in ESTADO.borrados, f"y se borra al terminar ({ESTADO.borrados})")
    comprobar(not ESTADO.peticiones("/v1/responses"), "sin llamadas sueltas")

    print("\n9) Google · modo lote")
    ESTADO.reiniciar()
    codigo, salida = convertir_carpeta("gemini-4-hydrogen", "--detalle-pdf", "low",
                                       "--effort", "high", "--modo", "documento")
    comprobar(codigo == 0 and salida.is_file(), f"genera el .pptx (código {codigo})")
    comprobar(ESTADO.peticiones(":batchGenerateContent"), "usa la Batch API (formato generateContent)")
    linea = json.loads(next(iter(ESTADO.ficheros.values())).decode().splitlines()[0])
    pedido = linea["request"]
    generacion = pedido["generation_config"]
    comprobar(
        generacion["thinking_config"] == {"thinking_level": "HIGH"}
        and generacion["media_resolution"] == "MEDIA_RESOLUTION_LOW"
        and generacion["response_mime_type"] == "application/json" and "response_json_schema" in generacion,
        f"parámetros del JSONL ({sorted(generacion)})",
    )
    comprobar(any("inline_data" in x for x in pedido["contents"][0]["parts"]), "con el PDF incrustado")
    # El JSONL no pasa por el SDK, así que se valida contra sus tipos.
    from google.genai import types

    types.GenerateContentConfig.model_validate(generacion)
    types.Content.model_validate(pedido["contents"][0])
    comprobar(True, "y los tipos del SDK lo aceptan")
    comprobar(any(b.startswith("entrada") for b in ESTADO.borrados), f"borra lo subido ({ESTADO.borrados})")

    print("\n10) Claves: comprobar sin gastar")
    ESTADO.reiniciar()
    bien, mensaje = app.comprobar_clave("", "openai")
    comprobar(bien and ESTADO.vistos[-1].ruta == "/v1/models", f"OpenAI ({mensaje})")
    bien, mensaje = app.comprobar_clave("", "google")
    comprobar(bien and ESTADO.vistos[-1].ruta.endswith("/models"), f"Google ({mensaje})")


for prueba in (prueba_openai, prueba_google, prueba_conversiones):
    prueba()

SERVIDOR.shutdown()
print("\n" + "═" * 70)
if FALLOS:
    print(f"  ✖ {len(FALLOS)} comprobación(es) han fallado:")
    for fallo in FALLOS:
        print(f"     - {fallo}")
    sys.exit(1)
print("  Todas las comprobaciones de proveedores han pasado.")
