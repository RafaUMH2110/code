"""
Prueba de pdf_a_pptx.py de punta a punta con un cliente de API simulado.

No se hace ninguna llamada real: se sustituye anthropic.Anthropic por una clase
que devuelve JSON conforme al esquema que el script le pasa, y que además puede
simular truncados, límites de peticiones y rechazos.
"""

from __future__ import annotations

import dataclasses
import json
import logging
import re
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

try:
    import httpx2 as httpx  # SDK de anthropic >= 2.13
except ImportError:  # SDK anterior
    import httpx

RAIZ = Path(__file__).resolve().parent
def _buscar_carpeta(candidatas: list[str]) -> Path:
    """
    Localiza una carpeta del proyecto sin depender de dónde esté todo.

    Vale igual para el repositorio y para una copia suelta (`pruebas/`, `cli/` y
    `app-macos/` hermanas), probando los nombres en orden desde esta carpeta hacia arriba.
    """
    aqui = Path(__file__).resolve().parent
    for base in (aqui, *aqui.parents):
        for relativa in candidatas:
            candidata = base / relativa
            if candidata.is_dir():
                return candidata
    raise SystemExit(f"No encuentro ninguna de estas carpetas: {', '.join(candidatas)}")


# pdf2pptxmulti/: «pruebas/», «cli/» y «app-macos/» son carpetas hermanas.
PROYECTO = _buscar_carpeta(["cli"])
sys.path.insert(0, str(PROYECTO))
os.environ["ANTHROPIC_API_KEY"] = "sk-ant-falsa-para-pruebas"

import anthropic  # noqa: E402

import pdf_a_pptx as app  # noqa: E402

ENTRADAS = RAIZ / "entradas"
if not (ENTRADAS / "apunte.pdf").exists():
    # Los PDF de prueba no se versionan: se generan la primera vez.
    import subprocess

    subprocess.run([sys.executable, str(RAIZ / "crear_pdfs.py")], check=True)
SALIDAS = RAIZ / "salidas"
SALIDAS.mkdir(exist_ok=True)

FALLOS: list[str] = []


def comprobar(condicion: bool, mensaje: str) -> None:
    print(("  ✓ " if condicion else "  ✖ ") + mensaje)
    if not condicion:
        FALLOS.append(mensaje)


# ─────────────────────────────────────────────────────────────────────────────
# Cliente simulado
# ─────────────────────────────────────────────────────────────────────────────
def respuesta_http(codigo: int) -> httpx.Response:
    return httpx.Response(codigo, request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))


class RespuestaFalsa:
    def __init__(self, texto: str, stop_reason: str = "end_turn") -> None:
        self.content = [SimpleNamespace(type="text", text=texto)]
        self.stop_reason = stop_reason
        self.usage = SimpleNamespace(
            input_tokens=1200,
            output_tokens=800,
            cache_creation_input_tokens=300,
            cache_read_input_tokens=900,
        )


class EnviosFalsos:
    """La Batch API del cliente falso: responde en el acto, sin esperas."""

    def __init__(self, padre: ClienteFalso) -> None:
        self.padre = padre
        self.pendientes: dict[str, list[dict]] = {}

    def create(self, requests):  # noqa: ANN001, ANN201
        peticiones = list(requests)
        self.padre.envios.append(peticiones)
        identificador = f"envio_{len(self.padre.envios)}"
        self.pendientes[identificador] = peticiones
        return SimpleNamespace(id=identificador, processing_status="in_progress")

    def retrieve(self, identificador):  # noqa: ANN001, ANN201
        cuantas = len(self.pendientes.get(identificador, []))
        return SimpleNamespace(
            id=identificador,
            processing_status="ended",
            request_counts=SimpleNamespace(succeeded=cuantas, errored=0, processing=0),
        )

    def cancel(self, identificador):  # noqa: ANN001, ANN201
        return SimpleNamespace(id=identificador, processing_status="canceling")

    def results(self, identificador):  # noqa: ANN001, ANN201
        for peticion in self.pendientes.get(identificador, []):
            # La petición se cuenta como llamada, igual que una suelta, para
            # que las pruebas que miran `llamadas` sigan valiendo.
            parametros = peticion["params"]
            self.padre.llamadas.append(parametros)
            if "fallo" in peticion["custom_id"]:
                yield SimpleNamespace(
                    custom_id=peticion["custom_id"],
                    result=SimpleNamespace(type="errored", error=None),
                )
                continue
            respuesta = MensajesFalsos(self.padre).responder(parametros)
            yield SimpleNamespace(
                custom_id=peticion["custom_id"],
                result=SimpleNamespace(type="succeeded", message=respuesta),
            )


class MensajesFalsos:
    def __init__(self, padre: ClienteFalso) -> None:
        self.padre = padre
        self.batches = EnviosFalsos(padre)

    def create(self, **kwargs):  # noqa: ANN003, ANN201
        self.padre.llamadas.append(kwargs)
        guion_libreto = self.padre.libreto
        if guion_libreto:
            accion = guion_libreto.pop(0)
            # Un diccionario en el libreto es la respuesta tal cual: sirve para
            # las llamadas que no son un lote (rehacer una diapositiva suelta).
            if isinstance(accion, dict):
                return RespuestaFalsa(json.dumps(accion, ensure_ascii=False))
            if accion == "rate_limit":
                raise anthropic.RateLimitError("rate limit", response=respuesta_http(429), body=None)
            if accion == "overloaded":
                raise anthropic.InternalServerError("overloaded", response=respuesta_http(529), body=None)
            if accion == "truncado":
                return RespuestaFalsa('{"diapositivas": [', stop_reason="max_tokens")
            if accion == "rechazo":
                return RespuestaFalsa("no puedo ayudar", stop_reason="refusal")
            if accion == "vacio":
                return RespuestaFalsa('{"diapositivas": []}')

        return self.responder(kwargs)

    def responder(self, kwargs: dict):  # noqa: ANN201
        """Qué contestar según el esquema pedido. Lo comparten la llamada suelta y la Batch API."""
        esquema = kwargs["output_config"]["format"]["schema"]
        if "preguntas" in esquema["properties"]:
            return RespuestaFalsa(json.dumps(preguntas_falsas(), ensure_ascii=False))
        if "diapositiva" in esquema["properties"]:
            return RespuestaFalsa(json.dumps(una_diapositiva(), ensure_ascii=False))
        if "plan" in esquema["properties"]:
            return RespuestaFalsa(json.dumps({"plan": [
                {"pagina": 1, "bloque": "Control", "titulo": "Idea del plan", "contenido": "la figura 1"},
                {"pagina": 3, "bloque": "Control", "titulo": "Otra del plan", "contenido": "la tabla"},
            ]}, ensure_ascii=False))
        if set(esquema["properties"]) == {"notas"}:  # las que faltan: una por diapositiva pedida
            pedido = json.dumps(kwargs["messages"], ensure_ascii=False)
            ids = [int(n) for n in re.findall(r'Diapositiva:\\n\{\\"id\\": (\d+)', pedido)]
            return RespuestaFalsa(json.dumps({"notas": [{"id": i, "texto": "Nota añadida"} for i in ids]}))
        es_marco = "titulo" in esquema["properties"]
        self.padre.llamadas_marco += int(es_marco)
        if es_marco:
            return RespuestaFalsa(json.dumps(marco()))
        return RespuestaFalsa(json.dumps(lote(len(self.padre.llamadas), rango_pedido(kwargs))))


class ModelosFalsos:
    @staticmethod
    def list(**_kwargs):  # noqa: ANN003, ANN205
        return SimpleNamespace(
            data=[SimpleNamespace(id="claude-sonnet-5", display_name="Claude Sonnet 5")]
        )


class ClienteFalso:
    """Sustituye a anthropic.Anthropic. `libreto` fuerza fallos en orden."""

    libreto_global: list[str] = []

    def __init__(self, **kwargs) -> None:  # noqa: ANN003
        self.kwargs = kwargs
        self.clave = kwargs.get("api_key", "")
        self.llamadas: list[dict] = []
        self.llamadas_marco = 0
        self.libreto = list(ClienteFalso.libreto_global)
        self.messages = MensajesFalsos(self)
        self.envios: list[list[dict]] = []  # cada ronda de la Batch API
        self.models = ModelosFalsos()
        ClienteFalso.ultimo = self


def rango_pedido(kwargs: dict) -> tuple[int, int] | None:
    """Saca «Páginas 3-4 de 14» de la instrucción que se le manda al modelo."""
    texto = json.dumps(kwargs.get("messages", []), ensure_ascii=False)
    encontrado = re.search(r"[Pp]áginas (\d+)-(\d+)", texto)
    if not encontrado:
        return None
    return (int(encontrado.group(1)), int(encontrado.group(2)))


def lote(n: int, paginas: tuple[int, int] | None = None) -> dict:
    """
    Un lote de diapositivas que ejercita los cuatro tipos y los tres niveles.

    `paginas` es el rango que pedía la instrucción: las diapositivas se
    reparten por él, como haría el modelo de verdad. Sin rango, todas van a
    la página `n`.
    """
    desde, hasta = paginas or (n, n)
    pag = lambda i: min(hasta, desde + i)  # noqa: E731
    return {
        "diapositivas": [
            {
                "tipo": "seccion",
                "titulo": f"Bloque {n}: control y automatización",
                "subtitulo": f"Páginas del lote {n}",
                "puntos": [],
                "notas": "Presentar el bloque en 20 segundos.",
                "pagina": pag(0),
            },
            {
                "tipo": "contenido",
                "titulo": "La realimentación reduce el error en régimen permanente",
                "subtitulo": "Lazo cerrado frente a lazo abierto",
                "puntos": [
                    {"texto": "El error se calcula como diferencia entre referencia y salida medida", "nivel": 0, "columna": 0},
                    {"texto": "Con ganancia Kp el error ante escalón vale 1/(1+Kp)", "nivel": 1, "columna": 0},
                    {"texto": "Caso práctico: Kp = 19 deja un 5 % de error", "nivel": 2, "columna": 0},
                    {"texto": "La realimentación atenúa perturbaciones y deriva de parámetros", "nivel": 0, "columna": 0},
                ],
                "remate": "Sin realimentación no hay forma de corregir el error.",
                "notas": "Recordar que el sensor también introduce dinámica propia.",
                "pagina": pag(1),
            },
            {
                "tipo": "dos_columnas",
                "titulo": "Acción integral frente a acción derivativa",
                "subtitulo": "Integral | Derivativa",
                "puntos": [
                    {"texto": "Anula el error en régimen permanente", "nivel": 0, "columna": 0},
                    {"texto": "Añade retardo de fase y puede desestabilizar", "nivel": 0, "columna": 0},
                    {"texto": "Anticipa la evolución del error", "nivel": 0, "columna": 1},
                    {"texto": "Amplifica el ruido de medida", "nivel": 0, "columna": 1},
                ],
                "remate": "La integral quita el error; la derivada lo anticipa.",
                "notas": "",
                "pagina": pag(2),
            },
            {
                "tipo": "cita",
                "titulo": "Definición",
                "subtitulo": "Norma IEC 61131-3",
                "puntos": [
                    {"texto": "Un GRAFCET describe la evolución de un automatismo mediante etapas, transiciones y receptividades", "nivel": 0, "columna": 0}
                ],
                "notas": "Enlazar con la práctica de laboratorio.",
                "pagina": pag(3),
            },
            {
                "tipo": "contenido",
                "titulo": "Diapositiva con demasiados puntos, debe partirse en dos",
                "subtitulo": "",
                "puntos": [
                    {"texto": f"Punto número {i} de una lista deliberadamente larga para probar el reparto", "nivel": 0, "columna": 0}
                    for i in range(1, 10)
                ],
                "notas": "",
                "pagina": pag(4),
            },
        ]
    }


def preguntas_falsas() -> dict:
    """Respuesta a la petición de preguntas de repaso: dos cerradas y una abierta."""
    return {
        "preguntas": [
            {
                "enunciado": "¿Qué aporta la acción integral en un lazo de control?",
                "opciones": [
                    "Anula el error en régimen permanente",
                    "Elimina el ruido de medida",
                    "Reduce el tiempo de subida sin efectos secundarios",
                    "Hace innecesaria la realimentación",
                ],
                "correcta": 0,
                "porque": "El guion dice que la integral anula el error en régimen permanente.",
                "bloque": "Fundamentos del control",
                "pagina": 2,
            },
            {
                "enunciado": "¿Cuál es el inconveniente de la acción derivativa?",
                "opciones": [
                    "Amplifica el ruido de medida",
                    "Introduce error permanente",
                    "Impide el uso de sensores",
                    "Obliga a trabajar en lazo abierto",
                ],
                "correcta": 0,
                "porque": "La derivada anticipa el error, pero amplifica el ruido.",
                "bloque": "Fundamentos del control",
                "pagina": 2,
            },
            {
                "enunciado": "¿Por qué un GRAFCET describe mejor un automatismo que una lista de pasos?",
                "opciones": [],
                "correcta": 0,
                "porque": "Porque recoge etapas, transiciones y receptividades, y por tanto las condiciones de evolución.",
                "bloque": "Automatismos",
                "pagina": 3,
            },
        ]
    }


def una_diapositiva() -> dict:
    """Respuesta a una petición de rehacer: una sola diapositiva, ya mejorada."""
    return {
        "diapositiva": {
            "tipo": "contenido",
            "titulo": "Un titular rehecho que afirma algo",
            "subtitulo": "",
            "puntos": [{"texto": "Ahora con una cifra del documento", "nivel": 0, "columna": 0}],
            "remate": "Lo que se sigue de ello.",
            "notas": "Lo que se cuenta en voz alta.",
            "pagina": 0,
        }
    }


def marco() -> dict:
    return {
        "titulo": "Control y automatización de una célula textil",
        "subtitulo": "Del lazo de control al indicador de producción",
        "indice": [
            "Sistemas realimentados",
            "Acciones de control PID",
            "Automatización de la célula",
            "Indicadores de producción",
            "Conclusiones",
            "Trabajo futuro",
        ],
        "cierre_titulo": "Para recordar",
        "cierre_puntos": [
            "La realimentación reduce el error y la sensibilidad a perturbaciones",
            "El ajuste del PID es un compromiso entre rapidez y estabilidad",
            "El cuello de botella manda en el tiempo de ciclo",
        ],
    }


# ─────────────────────────────────────────────────────────────────────────────
# Utilidades de inspección del .pptx
# ─────────────────────────────────────────────────────────────────────────────
def leer_pptx(ruta: Path):
    from pptx import Presentation

    prs = Presentation(str(ruta))
    diapositivas = []
    for slide in prs.slides:
        textos = [
            p.text
            for forma in slide.shapes
            if forma.has_text_frame
            for p in forma.text_frame.paragraphs
            if p.text.strip()
        ]
        notas = (
            slide.notes_slide.notes_text_frame.text
            if slide.has_notes_slide
            else ""
        )
        imagenes = sum(1 for f in slide.shapes if f.shape_type == 13)  # PICTURE
        diapositivas.append({"textos": textos, "notas": notas, "imagenes": imagenes})
    return prs, diapositivas


# La caché del motor vive junto a las plantillas; en las pruebas se manda a
# «salidas/» para no ensuciar el repositorio.
app.carpeta_cache = lambda: SALIDAS / "cache"  # type: ignore[assignment]


def ejecutar(argv: list[str], libreto: list[str] | None = None) -> int:
    """
    Lanza una conversión con el cliente falso.

    Se añade «--sin-cache» salvo que la prueba diga lo contrario: las pruebas
    convierten el mismo PDF una y otra vez, y con la caché puesta la segunda no
    llamaría a la API y no se comprobaría nada. El grupo de la caché la pide
    explícitamente.
    """
    ClienteFalso.libreto_global = libreto or []
    ClienteFalso.ultimo = None  # type: ignore[assignment]
    anthropic.Anthropic = ClienteFalso  # type: ignore[misc]
    app.anthropic.Anthropic = ClienteFalso  # type: ignore[misc]
    app._lectores.clear()
    if "--sin-cache" not in argv and "--con-cache" not in argv:
        argv = [*argv, "--sin-cache"]
    return app.main([x for x in argv if x != "--con-cache"])


# ═════════════════════════════════════════════════════════════════════════════
# PRUEBAS
# ═════════════════════════════════════════════════════════════════════════════
def prueba_conversion_completa() -> None:
    print("\n1) Conversión completa (PDF de 5 páginas, 2 páginas por lote)")
    salida = SALIDAS / "completa.pptx"
    salida.unlink(missing_ok=True)
    codigo = ejecutar(
        [
            str(ENTRADAS / "apunte.pdf"),
            "-o",
            str(salida),
            "--paginas-por-lote",
            "2",
            "--max-diapositivas",
            "40",
            "--guion-salida",
            str(SALIDAS / "guion.json"),
        ]
    )
    comprobar(codigo == 0, "termina con código 0")
    comprobar(salida.is_file(), "crea el .pptx")

    prs, diapositivas = leer_pptx(salida)
    plano = " | ".join(" ".join(d["textos"]) for d in diapositivas)
    comprobar(len(diapositivas) >= 12, f"tiene {len(diapositivas)} diapositivas")
    comprobar(round(prs.slide_width.inches, 2) == 13.33, "formato 16:9")
    comprobar("Control y automatización" in diapositivas[0]["textos"][0], "portada con el título del marco")
    comprobar(any("r.puerto@umh.es" in t for t in diapositivas[0]["textos"]), "portada con el correo")
    comprobar(
        any("Generado con IA" in t for t in diapositivas[0]["textos"]), "portada con la leyenda de autoría"
    )
    comprobar("Contenido" in diapositivas[1]["textos"][0], "índice en la segunda diapositiva")
    comprobar("1.  Sistemas realimentados" in " ".join(diapositivas[1]["textos"]), "índice numerado")
    comprobar("(cont.)" in plano, "parte la diapositiva con 9 puntos")
    comprobar("Integral" in plano and "Derivativa" in plano, "encabezados de las dos columnas")
    comprobar("▪" in plano and "–" in plano and "·" in plano, "viñetas de los tres niveles")
    comprobar(any(d["notas"] for d in diapositivas), "notas del ponente")
    comprobar("Para recordar" in plano, "diapositiva de cierre")

    # Los lotes: 5 páginas / 2 = 3 lotes, las notas que faltan y el marco
    cliente = ClienteFalso.ultimo
    comprobar(len(cliente.llamadas) == 5, f"5 llamadas a la API ({len(cliente.llamadas)})")
    comprobar(cliente.llamadas_marco == 1, "una sola llamada para portada/índice/cierre")

    primera = cliente.llamadas[0]
    comprobar(primera["model"] == "claude-sonnet-5-5", "modelo por defecto claude-sonnet-5-5")
    comprobar(primera["output_config"]["effort"] == "high", "effort high por defecto")
    comprobar(
        primera["output_config"]["format"]["type"] == "json_schema", "salida estructurada con esquema"
    )
    comprobar("temperature" not in primera and "top_p" not in primera, "no envía temperature ni top_p")
    comprobar(
        primera["system"][0]["cache_control"]["type"] == "ephemeral", "prompt del sistema en caché"
    )
    tipos = [b["type"] for b in primera["messages"][0]["content"]]
    comprobar("document" in tipos, f"envía el PDF como documento ({tipos})")

    guion = json.loads((SALIDAS / "guion.json").read_text(encoding="utf-8"))
    comprobar(len(guion["diapositivas"]) >= 12, "guardó el guion en JSON")
    comprobar(
        all("remate" in d and "seccion" in d for d in guion["diapositivas"]),
        "el guion guarda remate y sección",
    )
    contenidos = [d for d in guion["diapositivas"] if d["tipo"] == "contenido"]
    comprobar(
        any(d["seccion"].startswith("Bloque") for d in contenidos),
        "cada diapositiva queda marcada con su bloque temático",
    )
    comprobar(
        all(not d["remate"] for d in guion["diapositivas"] if d["titulo"].endswith("(cont.)")),
        "el remate se queda en el último trozo al partir una diapositiva",
    )
    # Con la plantilla incorporada no se dibuja ni etiqueta de sección ni banda
    comprobar("BLOQUE 1" not in plano, "la plantilla incorporada no pone etiqueta de sección")
    comprobar(
        "Sin realimentación no hay forma" not in plano,
        "la plantilla incorporada no dibuja la banda de remate",
    )


def prueba_desde_guion() -> None:
    print("\n2) Reconstrucción desde el guion JSON (sin API)")
    salida = SALIDAS / "desde_guion.pptx"
    salida.unlink(missing_ok=True)
    codigo = ejecutar(["--desde-guion", str(SALIDAS / "guion.json"), "-o", str(salida)])
    comprobar(codigo == 0, "termina con código 0")
    _, diapositivas = leer_pptx(salida)
    comprobar(len(diapositivas) >= 12, f"reconstruye {len(diapositivas)} diapositivas")
    comprobar(ClienteFalso.ultimo is None, "no llama a la API")


def prueba_modo_texto_y_rango() -> None:
    print("\n3) Modo texto, rango de páginas y sin índice ni cierre")
    salida = SALIDAS / "texto.pptx"
    salida.unlink(missing_ok=True)
    codigo = ejecutar(
        [
            str(ENTRADAS / "apunte.pdf"),
            "-o",
            str(salida),
            "--modo",
            "texto",
            "--paginas",
            "2-3",
            "--paginas-por-lote",
            "5",
            "--sin-indice",
            "--sin-cierre",
            "--sin-notas",
        ]
    )
    comprobar(codigo == 0, "termina con código 0")
    cliente = ClienteFalso.ultimo
    comprobar(len(cliente.llamadas) == 2, f"un lote + marco ({len(cliente.llamadas)} llamadas)")
    contenido = cliente.llamadas[0]["messages"][0]["content"]
    comprobar(all(b["type"] == "text" for b in contenido), "envía solo texto")
    comprobar("Página 2" in contenido[0]["text"] and "Página 4" not in contenido[0]["text"], "respeta el rango 2-3")
    _, diapositivas = leer_pptx(salida)
    plano = " | ".join(" ".join(d["textos"]) for d in diapositivas)
    comprobar("Contenido" not in plano.split("|")[1], "sin diapositiva de índice")
    comprobar("Para recordar" not in plano, "sin diapositiva de cierre")
    comprobar(not any(d["notas"] for d in diapositivas), "sin notas del ponente")


def prueba_escaneado_y_figuras() -> None:
    print("\n4) PDF escaneado (fuerza modo documento) y extracción de figuras")
    salida = SALIDAS / "escaneado.pptx"
    salida.unlink(missing_ok=True)
    codigo = ejecutar([str(ENTRADAS / "escaneado.pdf"), "-o", str(salida), "--modo", "texto"])
    comprobar(codigo == 0, "termina con código 0 pese a no tener texto")
    tipos = [b["type"] for b in ClienteFalso.ultimo.llamadas[0]["messages"][0]["content"]]
    comprobar("document" in tipos, f"ignora «--modo texto» en un escaneado ({tipos})")

    salida2 = SALIDAS / "figuras.pptx"
    salida2.unlink(missing_ok=True)
    codigo = ejecutar([str(ENTRADAS / "apunte.pdf"), "-o", str(salida2), "--figuras"])
    comprobar(codigo == 0, "--figuras no rompe nada cuando el PDF no tiene imágenes de mapa de bits")


def prueba_extraccion_de_figuras() -> None:
    """
    Los casos difíciles de «figuras.pdf», uno por página.

    Lo que de verdad se quiere comprobar es que se encuentran los esquemas
    **vectoriales** (que no son imágenes incrustadas y antes se perdían), que
    una figura partida en mosaico vuelve a ser una, y que no se cuela ni el
    logotipo de la cabecera ni un párrafo dentro de un marco.
    """
    print("\n4 bis) Extracción de figuras")
    pdf = ENTRADAS / "figuras.pdf"
    app._figuras_pagina.clear()
    app._huellas_repetidas.clear()

    con_pymupdf = app._pymupdf() is not None
    comprobar(con_pymupdf, "PyMuPDF disponible (sin él solo se sacan imágenes incrustadas)")
    if not con_pymupdf:
        return

    casos = [
        (1, True, "vectorial", "esquema vectorial (GRAFCET): la figura que antes se perdía"),
        (2, True, "imagen", "imagen incrustada"),
        (3, True, "imagen", "figura partida en mosaico: se recompone en una sola"),
        (4, False, "", "página de solo texto: ninguna figura"),
        (5, False, "", "párrafo dentro de un marco: no es una figura"),
    ]
    for pagina, debe_haber, tipo, mensaje in casos:
        figuras = app.figuras_de_pagina(pdf, pagina)
        if debe_haber:
            bien = len(figuras) >= 1 and figuras[0].tipo == tipo and figuras[0].ancho > 300
            detalle = f"{figuras[0].tipo} {figuras[0].ancho}×{figuras[0].alto}" if figuras else "ninguna"
            comprobar(bien, f"pág. {pagina}: {mensaje} ({detalle})")
        else:
            comprobar(not figuras, f"pág. {pagina}: {mensaje}")

    # Diapositiva exportada desde PowerPoint: rectángulo invisible que lo une
    # todo, un esquema y ecuaciones en fuente matemática.
    import tempfile

    import pymupdf

    ruta_dia = Path(tempfile.mkdtemp()) / "diapositiva.pdf"
    doc_dia = pymupdf.open()
    pg = doc_dia.new_page(width=960, height=540)
    pg.draw_rect(pymupdf.Rect(50, 100, 917, 457), color=(0, 0, 0), width=0.14, stroke_opacity=0)
    for i, x in enumerate((100, 300, 500)):  # esquema: cajas unidas por flechas
        pg.draw_rect(pymupdf.Rect(x, 130, x + 90, 190), color=(0.1, 0.2, 0.6), fill=(0.8, 0.9, 1), width=1.5)
        if i < 2:
            pg.draw_line((x + 90, 160), (x + 200, 160), color=(0.1, 0.2, 0.6), width=1.5)
    pg.insert_text((100, 300), "Texto del cuerpo de la diapositiva que no es una figura en absoluto.", fontsize=14)
    import banco

    con_mates = banco.FUENTE_MATES.is_file()  # tipografía de Linux: en macOS no está
    if con_mates:
        pg.insert_font(fontname="mates", fontfile=str(banco.FUENTE_MATES))
        pg.insert_text((250, 380), "M(z) = z^d + M2(z) + 1", fontname="mates", fontsize=24)
    doc_dia.save(ruta_dia)
    doc_dia.close()
    app._figuras_pagina.clear()
    app._huellas_repetidas.clear()
    de_dia = app.figuras_de_pagina(ruta_dia, 1)
    tipos_dia = [f.tipo for f in de_dia]
    comprobar(
        bool(de_dia) and de_dia[0].tipo == "vectorial" and de_dia[0].caja[2] - de_dia[0].caja[0] < 600,
        f"un rectángulo invisible no funde la página en una sola región ({tipos_dia})",
    )
    if con_mates:
        comprobar("ecuación" in tipos_dia, f"una ecuación en fuente matemática se ofrece como figura ({tipos_dia})")
        comprobar(
            tipos_dia.index("ecuación") > 0 if "ecuación" in tipos_dia else False,
            "y va detrás del esquema: nunca lo desplaza",
        )
    app._figuras_pagina.clear()
    app._huellas_repetidas.clear()

    # El logotipo mide 240×80 px en origen: no debe aparecer en ninguna página.
    todas = [f for p in range(1, 6) for f in app.figuras_de_pagina(pdf, p)]
    comprobar(
        all(f.ancho > 300 and f.alto > 250 for f in todas),
        f"el logotipo repetido de la cabecera no se cuela ({len(todas)} figuras, todas grandes)",
    )

    # Los rótulos «Figura N: …» se reconocen y acompañan a la figura.
    rotulos = [f.rotulo for p in (1, 2, 3) for f in app.figuras_de_pagina(pdf, p)[:1]]
    comprobar(
        all(r.lower().startswith("figura") for r in rotulos),
        f"reconoce el rótulo de cada figura ({rotulos})",
    )

    # Dos diapositivas de la misma página no pueden llevar el mismo dibujo.
    usadas: set[int] = set()
    primera = app.imagen_de_pagina(pdf, 1, None, usadas)
    segunda = app.imagen_de_pagina(pdf, 1, None, usadas)
    comprobar(primera is not None and segunda is None, "no repite la misma figura en dos diapositivas")

    # Sin PyMuPDF se sigue pudiendo, pero solo con las imágenes incrustadas.
    app._figuras_pagina.clear()
    real = app._pymupdf
    app._pymupdf = lambda: None
    try:
        sin_pymupdf = (
            len(app.figuras_de_pagina(pdf, 1)),  # vectorial: se pierde
            len(app.figuras_de_pagina(pdf, 2)),  # incrustada: se encuentra
        )
    finally:
        app._pymupdf = real
        app._figuras_pagina.clear()
    comprobar(sin_pymupdf == (0, 1), f"sin PyMuPDF se repliega a las imágenes incrustadas {sin_pymupdf}")

    # Y en un PDF corriente, con figura vectorial en todas las páginas, sale.
    apunte = app.figuras_de_pagina(ENTRADAS / "apunte.pdf", 1)
    comprobar(bool(apunte), f"también en apunte.pdf, que es todo vectorial ({len(apunte)})")


def prueba_imagenes_originales() -> None:
    print("\n30) Imágenes originales, transparencia y duplicados")
    import io
    import tempfile

    import pymupdf
    from PIL import Image

    import banco

    app.liberar_documentos()
    carpeta = Path(tempfile.mkdtemp())
    for nombre, ruta, datos, giro in banco.crear_corpus(carpeta):
        figura = app.figuras_de_pagina(ruta, 1)[0]
        with Image.open(io.BytesIO(datos)) as img:
            medida, modo = img.size, img.mode
        if giro:
            comprobar(not figura.original and figura.alto > figura.ancho, f"{nombre}: girada, se re-dibuja derecha")
            continue
        comprobar(figura.original and (figura.ancho, figura.alto) == medida,
                  f"{nombre}: mismos píxeles que el original ({figura.ancho}×{figura.alto})")
        if modo == "RGB":
            comprobar(figura.datos == datos, f"{nombre}: el JPEG va byte a byte")
        if modo == "RGBA":
            with Image.open(io.BytesIO(figura.datos)) as img:
                comprobar("A" in img.mode and img.getpixel((0, 0))[-1] == 0, f"{nombre}: conserva la transparencia")
            with Image.open(io.BytesIO(app.recortar_imagen(figura.datos, (0, 0, 0.5, 0.5)))) as img:
                comprobar("A" in img.mode, "y el recorte a mano también")
            with Image.open(io.BytesIO(app._aplanar(figura.datos))) as img:
                comprobar(img.mode == "RGB" and img.getpixel((0, 0)) == (255, 255, 255),
                          "sobre fondo oscuro se aplana en blanco")

    # Con algo dibujado encima, la imagen suelta ya no es la figura.
    foto = banco.casos_de_imagen()["jpeg-alta"][0]
    for nombre, anadir in (
        ("una flecha encima", lambda pg: pg.draw_line((150, 200), (400, 200), color=(1, 0, 0), width=3)),
        ("una etiqueta encima", lambda pg: pg.insert_text((200, 200), "Sensor B1", fontsize=14)),
    ):
        doc = pymupdf.open()
        pg = doc.new_page(width=600, height=420)
        pg.insert_image(pymupdf.Rect(100, 80, 460, 320), stream=foto)
        anadir(pg)
        ruta = carpeta / f"{nombre.replace(' ', '-')}.pdf"
        doc.save(ruta)
        figuras = app.figuras_de_pagina(ruta, 1)
        comprobar(bool(figuras) and not any(f.original for f in figuras), f"con {nombre} se re-dibuja")

    # Resolución según el tamaño final, entre el mínimo y el máximo.
    comprobar(app._dpi_para((0, 0, 144, 100)) > app.FIGURA_DPI, "una región pequeña se dibuja con más resolución")
    comprobar(app._dpi_para((0, 0, 900, 500)) == app.FIGURA_DPI, "una grande no baja del mínimo")
    comprobar(app._dpi_para((0, 0, 10, 8)) == app.FIGURA_DPI_MAXIMO, "una diminuta no pasa del máximo")

    # Ecuaciones que solo cambian en un símbolo.
    if banco.FUENTE_MATES.is_file():
        comprobar("Ecuaciones parecidas dadas por iguales: 0 de" in banco.medir_duplicados(app, carpeta),
                  "ecuaciones parecidas no se toman por la misma")
        ecuacion = carpeta / "ec0-0.pdf"
        usadas: set = set()
        primera = app.imagen_de_pagina(ecuacion, 1, None, usadas, vectorial=True)
        comprobar(primera is not None and app.svg_de_figura(primera) is not None, "una ecuación lleva también SVG")
        comprobar(app.imagen_de_pagina(ecuacion, 1, None, usadas) is None, "y la misma no se coloca dos veces")

    # Las cachés no crecen sin límite.
    app.liberar_documentos()
    for n in range(app.DOCUMENTOS_EN_CACHE + 3):
        ruta = carpeta / f"copia-{n}.pdf"
        ruta.write_bytes((carpeta / "jpeg-baja.pdf").read_bytes())
        app.figuras_de_pagina(ruta, 1)
    comprobar(len(app._documentos) == app.DOCUMENTOS_EN_CACHE, f"como mucho {app.DOCUMENTOS_EN_CACHE} PDF abiertos")
    app.liberar_documentos()
    comprobar(not app._documentos and not app._figuras_pagina, "y se pueden liberar todos")


def prueba_ecuaciones_de_word() -> None:
    """Ecuaciones escritas símbolo a símbolo (Word/MathType)."""
    print("\n31) Ecuaciones de Word/MathType")

    def linea(x: float, y: float, texto: str, fuente: str) -> dict:
        return {"lines": [{"bbox": (x, y, x + 6 * len(texto), y + 12),
                           "spans": [{"text": texto, "font": fuente, "size": 12}]}]}

    # Una matriz: corchetes y signos en SymbolMT, variables sueltas en Times.
    bloques = [linea(100, 100, "(", "SymbolMT"), linea(130, 100, "=", "SymbolMT"), linea(160, 100, "x", "TimesNewRoman,Italic"),
               linea(100, 108, "(", "SymbolMT"), linea(130, 108, "+", "SymbolMT"), linea(160, 108, "Bu", "TimesNewRoman,Italic"),
               linea(190, 100, "0  1", "TimesNewRoman"), linea(190, 108, "-3 -5", "TimesNewRoman")]
    cajas = app._cajas_de_ecuacion_fragmentada(bloques)
    comprobar(len(cajas) == 1, f"una matriz suelta se reconoce como una sola ecuación ({len(cajas)})")
    comprobar(bool(cajas) and cajas[0][0] <= 100 and cajas[0][2] >= 200, "la caja abarca los números de dentro de la matriz")
    # Una viñeta en SymbolMT dentro de un párrafo no es una ecuación.
    parrafo = [linea(72, 100, "·", "SymbolMT"),
               linea(90, 100, "Debe entregarse un informe detallado de la práctica", "TimesNewRoman")]
    comprobar(app._cajas_de_ecuacion_fragmentada(parrafo) == [], "una viñeta con su frase no es una ecuación")
    # Pocos fragmentos: ruido, no ecuación.
    comprobar(app._cajas_de_ecuacion_fragmentada(bloques[:3]) == [], "tres fragmentos no bastan para una ecuación")

    # Una página con una ecuación y ni un solo trazo también la ofrece.
    import tempfile

    import pymupdf

    import banco

    if banco.FUENTE_MATES.is_file():
        doc = pymupdf.open()
        pagina = doc.new_page(width=600, height=420)
        pagina.insert_font(fontname="mates", fontfile=str(banco.FUENTE_MATES))
        pagina.insert_text((130, 220), banco.ECUACIONES[2][0], fontname="mates", fontsize=22)
        ruta = Path(tempfile.mkdtemp()) / "sin-trazos.pdf"
        doc.save(ruta)
        tipos = [f.tipo for f in app.figuras_de_pagina(ruta, 1)]
        comprobar(tipos == ["ecuación"], f"una ecuación en una página sin trazos se detecta ({tipos})")


def prueba_reintentos_y_truncado() -> None:
    print("\n5) Reintentos (429, 529) y respuesta truncada")
    salida = SALIDAS / "reintentos.pptx"
    salida.unlink(missing_ok=True)
    app.ESPERA_BASE_SEGUNDOS = 0.01  # no esperar de verdad en las pruebas
    codigo = ejecutar(
        [str(ENTRADAS / "apunte.pdf"), "-o", str(salida), "--paginas-por-lote", "5"],
        libreto=["rate_limit", "overloaded", "truncado"],
    )
    comprobar(codigo == 0, "se recupera de 429, 529 y truncado")
    cliente = ClienteFalso.ultimo
    comprobar(len(cliente.llamadas) == 6, f"6 intentos en total ({len(cliente.llamadas)})")
    comprobar(
        cliente.llamadas[3]["max_tokens"] == app.MAX_TOKENS * 2,
        f"duplica max_tokens tras el truncado ({cliente.llamadas[3]['max_tokens']})",
    )
    comprobar(salida.is_file(), "crea el .pptx igualmente")


def prueba_errores() -> None:
    print("\n6) Errores con mensaje claro (sin traza)")
    casos = [
        (["no_existe.pdf"], "fichero inexistente"),
        ([str(RAIZ / "crear_pdfs.py")], "fichero que no es PDF"),
        ([str(ENTRADAS / "apunte.pdf"), "--color", "azul"], "--color inválido"),
        ([str(ENTRADAS / "apunte.pdf"), "--paginas", "99-1"], "--paginas inválido"),
        ([str(ENTRADAS / "apunte.pdf"), "--max-tokens", "10"], "--max-tokens demasiado bajo"),
        (["--desde-guion", str(RAIZ / "crear_pdfs.py")], "guion que no es JSON"),
    ]
    for argv, descripcion in casos:
        codigo = ejecutar(argv + ["-o", str(SALIDAS / "no_debe_crearse.pptx")])
        comprobar(codigo == 1, f"{descripcion} → código 1")

    print("   rechazo del modelo:")
    codigo = ejecutar(
        [str(ENTRADAS / "apunte.pdf"), "-o", str(SALIDAS / "rechazo.pptx")], libreto=["rechazo"]
    )
    comprobar(codigo == 1, "rechazo del modelo → código 1")

    print("   falta la clave de API:")
    clave = os.environ.pop("ANTHROPIC_API_KEY")
    codigo = ejecutar([str(ENTRADAS / "apunte.pdf"), "-o", str(SALIDAS / "sin_clave.pptx")])
    os.environ["ANTHROPIC_API_KEY"] = clave
    comprobar(codigo == 1, "sin clave → código 1")


def prueba_varias_claves() -> None:
    """
    Elegir entre varias claves de API (--clave) sin tocar el entorno.

    Lo que importa aquí es que se encuentren todas las que hay, que se puedan
    pedir por sufijo cómodo («UMH»), que la elegida sea la que acaba usándose
    y que nunca se escriba una clave entera por ningún sitio.
    """
    print("\n6 bis) Varias claves de API")
    previas = {k: v for k, v in os.environ.items() if "ANTHROPIC" in k}
    for nombre in previas:
        del os.environ[nombre]
    os.environ["ANTHROPIC_API_KEY"] = "sk-ant-principal-1111"
    os.environ["ANTHROPIC_API_KEY_UMH"] = "sk-ant-departamento-2222"
    os.environ["ANTHROPIC_PERSONAL_API_KEY"] = "sk-ant-personal-3333"
    os.environ["NADA_QUE_VER"] = "sk-ant-no-deberia-salir"
    try:
        nombres = [c.nombre for c in app.claves_disponibles()]
        comprobar(
            nombres == ["ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY_UMH", "ANTHROPIC_PERSONAL_API_KEY"],
            f"encuentra las tres claves, la de siempre primero ({nombres})",
        )
        comprobar(
            "NADA_QUE_VER" not in nombres,
            "no se cuela una variable que no parece una clave",
        )
        comprobar(app.elegir_clave("").nombre == "ANTHROPIC_API_KEY", "sin elegir, usa la de siempre")
        comprobar(app.elegir_clave("UMH").valor.endswith("2222"), "la encuentra por sufijo («UMH»)")
        comprobar(app.elegir_clave("personal").valor.endswith("3333"), "y por un trozo del nombre")
        comprobar(app.elegir_clave("sk-ant-suelta-9999").valor.endswith("9999"), "acepta la clave entera")
        try:
            app.elegir_clave("no-existe")
            comprobar(False, "avisa si el nombre no existe")
        except app.ErrorDeUso as exc:
            comprobar("Disponibles" in str(exc), "avisa y enumera las disponibles si el nombre no existe")

        clave = app.elegir_clave("UMH")
        comprobar(clave.pista == "…2222", f"solo enseña los cuatro últimos ({clave.pista})")
        comprobar(clave.pista not in clave.descripcion, f"la descripción no enseña el final ({clave.descripcion})")
        comprobar(
            clave.valor not in clave.descripcion,
            "la descripción no contiene la clave entera",
        )

        # Y la conversión completa usa la que se le pide.
        salida = SALIDAS / "con-clave.pptx"
        salida.unlink(missing_ok=True)
        codigo = ejecutar([str(ENTRADAS / "apunte.pdf"), "-o", str(salida), "--clave", "UMH"])
        comprobar(codigo == 0, "--clave UMH convierte sin problemas")
        comprobar(
            ClienteFalso.ultimo.clave == "sk-ant-departamento-2222",
            f"el cliente se crea con la clave elegida ({ClienteFalso.ultimo.clave[-4:]})",
        )

        # Con una sola clave todo sigue como siempre.
        del os.environ["ANTHROPIC_API_KEY_UMH"]
        del os.environ["ANTHROPIC_PERSONAL_API_KEY"]
        comprobar(len(app.claves_disponibles()) == 1, "con una sola clave, la lista tiene una")
    finally:
        for nombre in ("ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY_UMH", "ANTHROPIC_PERSONAL_API_KEY", "NADA_QUE_VER"):
            os.environ.pop(nombre, None)
        os.environ.update(previas)


def prueba_revision_del_guion() -> None:
    """
    Los avisos de lo que el guion se deja por el camino.

    Sale de un caso real: un tema de 14 páginas del que solo se convirtieron
    10, con un único bloque temático y sin una sola nota del ponente. Nada de
    eso se avisaba, así que el fallo era invisible.
    """
    print("\n6 ter) Revisión del guion: cobertura, bloques y notas")
    comprobar(app.rangos([11, 12, 13, 14]) == "11-14", "los números sueltos se agrupan en rangos")
    comprobar(app.rangos([1, 2, 3, 7, 9, 10]) == "1-3, 7, 9-10", "y los tramos se separan por comas")
    comprobar(app.rangos([]) == "", "sin números, cadena vacía")

    import logging

    class Cazador(logging.Handler):
        def __init__(self) -> None:
            super().__init__(level=logging.WARNING)
            self.avisos: list[str] = []

        def emit(self, registro: logging.LogRecord) -> None:
            self.avisos.append(registro.getMessage())  # getMessage ya aplica los argumentos

    def avisos_de(diapositivas, lotes, notas=True):
        cazador = Cazador()
        app.log.addHandler(cazador)
        try:
            guion = app.Guion(origen="x.pdf")
            guion.diapositivas = diapositivas
            info = app.InfoPdf(ruta=Path("x.pdf"), paginas=14, caracteres=5000, megabytes=0.3)
            app.revisar_guion(guion, app.Config(notas=notas), info, lotes)
        finally:
            app.log.removeHandler(cazador)
        return cazador.avisos

    # Caso real: 14 páginas pedidas, 10 cubiertas, un solo bloque, sin notas.
    flojo = [
        app.Diapositiva(tipo="contenido", titulo=f"t{i}", pagina=i, seccion="Bloque único")
        for i in range(1, 11)
    ]
    avisos = avisos_de(flojo, [(1, 12), (13, 14)])
    comprobar(any("11-14" in a for a in avisos), f"avisa de las páginas que no han dado nada ({len(avisos)} avisos)")
    comprobar(any("un solo bloque" in a for a in avisos), "avisa de que todo ha quedado en un bloque")
    comprobar(any("sin notas" in a for a in avisos), "avisa de las notas del ponente que faltan")

    # Un guion correcto no debe dar la lata.
    bueno = [
        app.Diapositiva(
            tipo="contenido", titulo=f"t{i}", pagina=i,
            seccion="A" if i < 8 else "B", notas="Lo que cuenta el ponente.",
        )
        for i in range(1, 15)
    ]
    comprobar(avisos_de(bueno, [(1, 14)]) == [], "con un guion completo no avisa de nada")

    # Saltarse la portada no es motivo de aviso.
    casi = [
        app.Diapositiva(tipo="contenido", titulo=f"t{i}", pagina=i,
                        seccion="A" if i < 8 else "B", notas="Nota.")
        for i in range(2, 15)
    ]
    comprobar(avisos_de(casi, [(1, 14)]) == [], "saltarse una portada no genera aviso")

    # Y sin notas pedidas, no se echan de menos.
    sin_notas = [
        app.Diapositiva(tipo="contenido", titulo=f"t{i}", pagina=i, seccion="A" if i < 8 else "B")
        for i in range(1, 15)
    ]
    comprobar(avisos_de(sin_notas, [(1, 14)], notas=False) == [], "con --sin-notas no avisa de notas")


def prueba_coste_limites_y_perfiles() -> None:
    """Coste aproximado, tope de salida por modelo y perfiles de redacción."""
    print("\n6 quater) Coste, límites del modelo y perfiles")

    contador = app.Contador(entrada=48_200, salida=12_400, cache_escritura=6_000,
                            cache_lectura=36_000, llamadas=3)
    caro = contador.coste("claude-opus-5-5")
    barato = contador.coste("claude-haiku-5-5")
    comprobar(caro is not None and barato is not None, "calcula el coste de los modelos conocidos")
    comprobar(caro > barato * 10, f"opus sale mucho más caro que haiku ({caro:.3f} vs {barato:.3f} $)")
    comprobar(contador.coste("modelo-inventado") is None, "con un modelo desconocido no se inventa un coste")
    escrito = contador.coste_escrito("claude-opus-5-5")
    comprobar("aproximado" in escrito and app.FECHA_TARIFA in escrito, f"lo presenta como aproximado y fechado ({escrito})")
    comprobar(app.Contador().coste_escrito("claude-opus-5-5").startswith("Coste aproximado menos de"),
              "sin consumo dice «menos de 0,01 $»")

    tope = app.max_tokens_del_modelo("claude-sonnet-5", preguntar=False)
    comprobar(tope >= 64_000, f"conoce el tope de salida del modelo ({tope})")
    cfg = app.Config(modelo="claude-sonnet-5", max_tokens=tope * 2)
    app.ajustar_max_tokens(cfg)
    comprobar(cfg.max_tokens == tope, "baja --max-tokens al tope del modelo si se pasa")
    cfg2 = app.Config(modelo="claude-sonnet-5", max_tokens=8_000)
    app.ajustar_max_tokens(cfg2)
    comprobar(cfg2.max_tokens == 8_000, "y no toca un valor que cabe")

    # Tope duro de coste: para entre dos llamadas, y vale para el total de una cola.
    gastado = app.Contador(entrada=2_000_000, salida=400_000, llamadas=9)
    en_dolares = gastado.coste("claude-opus-5-5") or 0.0
    comprobar(en_dolares > 1.0, f"de partida, un consumo que cuesta más de 1 $ ({en_dolares:.2f} $)")
    sin_tope = app.Config(modelo="claude-opus-5-5", contador=gastado)
    app.comprobar_cancelacion(sin_tope)
    comprobar(True, "sin tope (0) no se para nunca")
    try:
        app.comprobar_cancelacion(app.Config(modelo="claude-opus-5-5", contador=gastado, tope_coste=1.0))
        parada = ""
    except app.TopeDeCoste as exc:
        parada = str(exc)
    comprobar("tope de coste" in parada and "caché" not in parada and "repite la orden" in parada,
              f"con el gasto por encima del tope, para y lo explica ({parada[:60]}…)")
    comprobar(issubclass(app.TopeDeCoste, app.Cancelado), "es una cancelación: el resto del motor ya la respeta")
    app.comprobar_cancelacion(
        app.Config(modelo="claude-opus-5-5", contador=gastado, tope_coste=en_dolares + 5)
    )
    comprobar(True, "con margen todavía, sigue")
    try:
        app.comprobar_cancelacion(
            app.Config(modelo="claude-opus-5-5", contador=app.Contador(), tope_coste=1.0, coste_previo=1.0)
        )
        sumado = False
    except app.TopeDeCoste:
        sumado = True
    comprobar(sumado, "lo gastado antes en la cola cuenta para el tope")
    app.comprobar_cancelacion(app.Config(modelo="modelo-sin-tarifa", contador=gastado, tope_coste=0.01))
    comprobar(True, "sin tarifa conocida no se vigila (no se inventa un coste)")
    comprobar(app.construir_parser().parse_args(["x.pdf", "--tope-coste", "2.5"]).tope_coste == 2.5,
              "--tope-coste existe en la línea de órdenes")

    import tempfile
    with tempfile.TemporaryDirectory() as temporal:
        previa = app.DIR_PLANTILLAS
        local_previa = app.DIR_PLANTILLAS_LOCAL
        app.DIR_PLANTILLAS = Path(temporal)
        # El motor trae un perfil de ejemplo en su carpeta: aquí se parte de cero.
        app.DIR_PLANTILLAS_LOCAL = Path(temporal) / "sin-nada"
        try:
            perfil = app.Perfil(
                nombre="Primero de carrera", publico="alumnos de primero, sin base previa",
                tono="divulgativo", instrucciones="Define cada término la primera vez.",
            )
            ruta = app.guardar_perfil(perfil)
            comprobar(ruta.is_file() and ruta.stem == "primero-de-carrera",
                      f"guarda el perfil con un nombre de fichero limpio ({ruta.stem})")
            # En la lista se lee el nombre que se escribió; el del fichero es
            # solo para el disco y para --perfil.
            comprobar(list(app.perfiles_disponibles()) == ["Primero de carrera"],
                      f"y aparece con su nombre ({list(app.perfiles_disponibles())})")

            recuperado = app.cargar_perfil("primero-de-carrera")
            comprobar(recuperado.publico == perfil.publico, "vuelve el público tal cual")
            comprobar(recuperado.instrucciones == perfil.instrucciones, "y el encargo")

            cfg3 = app.Config()
            recuperado.aplicar(cfg3)
            comprobar(cfg3.publico == perfil.publico, "aplicar() vuelca el perfil en la configuración")
            comprobar("Define cada término" in app.prompt_sistema(cfg3), "el encargo llega al prompt del modelo")
            vacio = app.Config()
            comprobar("14." not in app.prompt_sistema(vacio), "sin encargo, el prompt no añade la regla 14")

            comprobar(app.cargar_perfil("Primero de carrera").tono == perfil.tono,
                      "y se carga también por el nombre de la lista")

            # Tildes y eñes: antes se perdían y dejaban agujeros en el nombre.
            acentuado = app.guardar_perfil(app.Perfil(nombre="Año Técnico", tono="llano"))
            comprobar(acentuado.stem == "ano-tecnico",
                      f"las tildes se reducen, no se tiran ({acentuado.stem})")
            comprobar("Año Técnico" in app.perfiles_disponibles(), "y el nombre se conserva")
            # Guardarlo otra vez actualiza el mismo fichero, no crea otro.
            app.guardar_perfil(app.Perfil(nombre="Año Técnico", tono="técnico"))
            comprobar(len(app.perfiles_disponibles()) == 2,
                      f"guardar dos veces no duplica ({list(app.perfiles_disponibles())})")
            comprobar(app.cargar_perfil("Año Técnico").tono == "técnico", "y se queda lo último")
            app.borrar_perfil("Año Técnico")
            comprobar(app.borrar_perfil("Primero de carrera"), "se puede borrar")
            comprobar(not app.perfiles_disponibles(), "y desaparece de la lista")
            try:
                app.cargar_perfil("no-existe")
                comprobar(False, "avisa si el perfil no existe")
            except app.ErrorDeUso as exc:
                comprobar("Disponibles" in str(exc), "avisa y enumera los disponibles si no existe")
        finally:
            app.DIR_PLANTILLAS = previa
            app.DIR_PLANTILLAS_LOCAL = local_previa


def prueba_huecos_de_figura() -> None:
    """
    El modo «hueco»: un marco con la forma de la figura, sin la imagen.

    Se monta el .pptx directamente con un guion escrito a mano, porque lo que
    se comprueba es el montaje: qué pone el constructor en la diapositiva.
    """
    print("\n6 quinquies) Huecos en lugar de figuras")
    from pptx import Presentation

    def guion_con_figuras() -> app.Guion:
        guion = app.Guion(titulo="Prueba de figuras", origen="figuras.pdf")
        guion.diapositivas = [
            app.Diapositiva(
                tipo="contenido", titulo=f"Diapositiva de la página {pagina}", pagina=pagina,
                puntos=[app.Punto("Un punto cualquiera", 0)],
            )
            for pagina in (1, 2, 3)  # las tres páginas con figura de figuras.pdf
        ]
        return guion

    resultados = {}
    for hueco in (False, True):
        cfg = app.Config(
            pdf=ENTRADAS / "figuras.pdf", plantilla=app.Plantilla(),
            figuras=True, figuras_hueco=hueco, indice=False, cierre=False,
        )
        constructor = app.ConstructorPptx(cfg)
        constructor.construir(guion_con_figuras())
        salida = constructor.guardar(SALIDAS / ("hueco.pptx" if hueco else "imagen.pptx"))
        presentacion = Presentation(str(salida))
        resultados[hueco] = (
            sum(1 for s in presentacion.slides for f in s.shapes if f.shape_type == 13),
            sum(
                1 for s in presentacion.slides for f in s.shapes
                if f.has_text_frame and f.text_frame.text.startswith("Figura · página")
            ),
            constructor.figuras_puestas,
        )

    imagenes, marcos, puestas = resultados[False]
    comprobar(imagenes == 3, f"en modo normal se incrustan las tres figuras ({imagenes})")
    comprobar(marcos == 0, "y no se dibuja ningún marco vacío")
    comprobar(puestas == 3, f"el recuento cuadra con lo insertado ({puestas})")

    imagenes, marcos, puestas = resultados[True]
    comprobar(imagenes == 0, f"en modo hueco no se incrusta ninguna imagen ({imagenes})")
    comprobar(marcos == 3, f"y se dibuja un marco por figura, con su página ({marcos})")
    comprobar(puestas == 3, f"el recuento también cuadra ({puestas})")


def prueba_repesca_de_paginas() -> None:
    """
    Las páginas que no dan ninguna diapositiva se vuelven a mirar.

    Sale del tema real de SCTR: cuatro de catorce páginas se quedaron fuera y
    lo único que pasaba era un aviso. Ahora se reintentan, y las diapositivas
    recuperadas van a su sitio, no al final.
    """
    print("\n6 sexies) Repesca de páginas sin diapositiva")

    # Utilidades de orden, que son lo que coloca lo recuperado en su sitio.
    comprobar(app.agrupar_en_tramos([11, 12, 13, 17]) == [(11, 13), (17, 17)],
              "las páginas sueltas se agrupan en tramos seguidos")
    previas = [app.Diapositiva(tipo="contenido", titulo=f"p{n}", pagina=n) for n in (1, 2, 5, 6)]
    app.insertar_en_orden(previas, [app.Diapositiva(tipo="contenido", titulo="p3", pagina=3)])
    comprobar([d.pagina for d in previas] == [1, 2, 3, 5, 6],
              f"lo recuperado se inserta por su página ({[d.pagina for d in previas]})")

    # Y de extremo a extremo: el segundo lote vuelve vacío.
    salida = SALIDAS / "repesca.pptx"
    salida.unlink(missing_ok=True)
    codigo = ejecutar(
        [str(ENTRADAS / "apunte.pdf"), "-o", str(salida), "--paginas-por-lote", "2"],
        libreto=["", "vacio"],  # el segundo lote no devuelve nada
    )
    comprobar(codigo == 0, "la conversión termina bien aunque un lote venga vacío")

    cliente = ClienteFalso.ultimo
    peticiones = [json.dumps(ll.get("messages", []), ensure_ascii=False) for ll in cliente.llamadas]
    repescas = [p for p in peticiones if "no produjeron ninguna diapositiva" in p]
    comprobar(len(repescas) == 1, f"se pide una repesca de las páginas que fallaron ({len(repescas)})")
    comprobar("Páginas 3-4" in repescas[0], "y se piden exactamente esas páginas")

    guion = app.cargar_guion(SALIDAS / "repesca.json") if (SALIDAS / "repesca.json").is_file() else None
    if guion is None:  # el guion no se guarda por defecto: se mira el .pptx
        from pptx import Presentation
        laminas = len(Presentation(str(salida)).slides)
        comprobar(laminas > 6, f"la presentación recoge también lo repescado ({laminas} diapositivas)")

    # Con --sin-repesca no se intenta nada.
    salida2 = SALIDAS / "sin-repesca.pptx"
    salida2.unlink(missing_ok=True)
    ejecutar(
        [str(ENTRADAS / "apunte.pdf"), "-o", str(salida2), "--paginas-por-lote", "2", "--sin-repesca"],
        libreto=["", "vacio"],
    )
    peticiones2 = [json.dumps(ll.get("messages", []), ensure_ascii=False) for ll in ClienteFalso.ultimo.llamadas]
    comprobar(
        not any("no produjeron ninguna diapositiva" in p for p in peticiones2),
        "con --sin-repesca no se hace ninguna llamada extra",
    )


def prueba_verificacion_contra_origen() -> None:
    """
    Las cifras y siglas de cada diapositiva se contrastan con su página.

    Lo que importa aquí son las dos caras: que cace lo inventado y que no dé
    la lata con lo que es correcto. Un verificador que señala media
    presentación no se mira, y entonces no sirve de nada.
    """
    print("\n6 septies) Verificación contra el PDF de origen")
    pdf = ENTRADAS / "apunte.pdf"
    cfg = app.Config(pdf=pdf)
    lector = app.abrir_pdf(pdf, None)
    original = app.texto_de_pagina(lector, 1)  # página 2, para citarla de verdad
    numero_real = next((n for n in app._numeros_comprobables(original)), None)

    def guion_con(texto: str, pagina: int = 2) -> app.Guion:
        guion = app.Guion(origen=pdf.name)
        guion.diapositivas = [
            app.Diapositiva(tipo="contenido", titulo="Una diapositiva", pagina=pagina,
                            puntos=[app.Punto(texto, 0)])
        ]
        return guion

    # a) Lo que está en la página no se señala.
    fiel = guion_con(" ".join(original.split()[:12]) or "Texto del apunte")
    comprobar(app.verificar_contra_origen(fiel, cfg) == 0,
              "no señala una diapositiva copiada de su página")

    # b) Una cifra inventada sí.
    inventado = guion_con("El ciclo tarda 4937 ms en el peor caso")
    comprobar(app.verificar_contra_origen(inventado, cfg) == 1, "señala una cifra que no está")
    comprobar(any("4937" in a for a in inventado.diapositivas[0].avisos),
              f"y dice cuál ({inventado.diapositivas[0].avisos})")

    # c) Una sigla inventada también.
    siglas = guion_con("Lo gestiona el módulo ZORGON del núcleo")
    comprobar(app.verificar_contra_origen(siglas, cfg) == 1, "señala una sigla que no aparece")

    # d) Las versales de énfasis no son siglas inventadas.
    enfasis = guion_con("El programa es una entidad PASIVA" if "pasiva" in original.lower()
                        else "Es una entidad " + (original.split()[0].upper() if original.split() else "TEXTO"))
    comprobar(app.verificar_contra_origen(enfasis, cfg) == 0,
              "no confunde una palabra en versales con una sigla inventada")

    # e) Una cifra que está en otra página no se señala.
    otra = app.texto_de_pagina(lector, 3)
    numero_otra = next((n for n in app._numeros_comprobables(otra)
                        if app._normalizar_numero(n) not in
                        {app._normalizar_numero(x) for x in app._numeros_comprobables(original)}), None)
    if numero_otra:
        movida = guion_con(f"Una cifra traída de otro sitio: {numero_otra}")
        app.verificar_contra_origen(movida, cfg)
        avisos = movida.diapositivas[0].avisos
        comprobar(not avisos, f"no avisa de una cifra que está en otra página ({avisos})")

    # f) Y se puede desactivar.
    cfg_sin = app.Config(pdf=pdf, verificar=False)
    invent2 = guion_con("El ciclo tarda 4937 ms en el peor caso")
    app.revisar_guion(invent2, cfg_sin, app.InfoPdf(ruta=pdf, paginas=5, caracteres=100, megabytes=0.1), [(1, 5)])
    comprobar(not invent2.diapositivas[0].avisos, "con --sin-verificar no se comprueba nada")
    comprobar(numero_real is not None, "el apunte de prueba trae cifras que contrastar")


def prueba_modo_lote() -> None:
    """Modo lote: la Batch API, por rondas."""
    print("\n6 octodecies) Modo lote (Batch API)")
    import shutil as _shutil

    carpeta = SALIDAS / "lote-carpeta"
    if carpeta.exists():
        _shutil.rmtree(carpeta)
    carpeta.mkdir(parents=True)
    for nombre in ("uno.pdf", "dos.pdf"):
        _shutil.copy(ENTRADAS / "apunte.pdf", carpeta / nombre)

    app.vaciar_cache()
    anterior_espera, app.ESPERA_LOTE = app.ESPERA_LOTE, 0.0
    destino = SALIDAS / "lote-salidas"
    destino.mkdir(exist_ok=True)
    anterior_salidas, app.DIR_SALIDAS = app.DIR_SALIDAS, destino
    try:
        ClienteFalso.libreto_global = []
        anthropic.Anthropic = ClienteFalso  # type: ignore[misc]
        app.anthropic.Anthropic = ClienteFalso  # type: ignore[misc]
        cfg = app.Config(
            modelo="claude-sonnet-5", modo="texto", paginas_por_lote=2,
            cache=False, historial=False, modo_lote=True,
            plantilla=app.cargar_plantilla(""),
        )
        rutas = app.pdfs_de_carpeta(carpeta)
        resultados = app.convertir_carpeta(cfg, rutas)
    finally:
        app.ESPERA_LOTE = anterior_espera
        app.DIR_SALIDAS = anterior_salidas

    cliente = ClienteFalso.ultimo
    comprobar(len(resultados) == 2, f"convierte los dos ({len(resultados)})")
    comprobar(all(r.bien for r in resultados), f"y los dos salen bien ({[r.error for r in resultados]})")
    comprobar(all(r.salida and r.salida.exists() for r in resultados), "con su .pptx")

    # a) Rondas: la k manda el lote k de CADA PDF, no todos los de uno.
    tamanos = [len(e) for e in cliente.envios]
    comprobar(len(cliente.envios) == 4, f"3 rondas de contenido + 1 de portadas ({len(cliente.envios)})")
    comprobar(tamanos == [2, 2, 2, 2], f"dos peticiones por ronda, una por PDF ({tamanos})")

    # b) Cada petición lleva su custom_id y los parámetros de siempre.
    primera = cliente.envios[0][0]
    comprobar("custom_id" in primera and "params" in primera, "la petición tiene la forma del envío")
    import re as _re
    comprobar(_re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", primera["custom_id"]),
              f"el custom_id vale para la API ({primera['custom_id']})")
    parametros = primera["params"]
    comprobar("output_config" in parametros and "schema" in parametros["output_config"]["format"],
              "con su esquema de salida")
    comprobar(parametros["messages"][0]["role"] == "user", "y su mensaje")
    comprobar("stream" not in parametros, "sin «stream», que la Batch API no admite")

    # c) Dentro de un PDF se conserva el contexto: la ronda 2 cita lo de la 1.
    import json as _json
    segunda = _json.dumps(cliente.envios[1][0], ensure_ascii=False)
    comprobar("Diapositivas ya generadas" in segunda,
              "la segunda ronda lleva los títulos ya generados")

    # d) El coste va a mitad de precio.
    contador = app.Contador(entrada=1_000_000, salida=1_000_000)
    entero = contador.coste("claude-sonnet-5")
    mitad = contador.coste("claude-sonnet-5", por_lotes=True)
    comprobar(entero and mitad and abs(mitad - entero / 2) < 1e-9,
              f"la Batch API cuesta la mitad ({mitad} vs {entero})")
    comprobar("$" in contador.coste_escrito("claude-sonnet-5", por_lotes=True), "y se escribe igual")

    # e) Una petición que falla no se lleva la ronda.
    peticiones = [
        {"custom_id": "bien", "params": {"output_config": {"format": {"schema": app.ESQUEMA_MARCO}},
                                          "messages": [{"role": "user", "content": "x"}]}},
        {"custom_id": "fallo", "params": {"output_config": {"format": {"schema": app.ESQUEMA_MARCO}},
                                           "messages": [{"role": "user", "content": "x"}]}},
    ]
    cfg2 = app.Config(modelo="claude-sonnet-5")
    app.ESPERA_LOTE = 0.0
    respuestas = app.enviar_ronda(ClienteFalso(api_key="sk-ant-falsa"), cfg2, peticiones, "prueba")
    app.ESPERA_LOTE = anterior_espera
    comprobar(list(respuestas) == ["bien"], f"solo vuelve lo que salió ({list(respuestas)})")
    comprobar(app.enviar_ronda(ClienteFalso(api_key="x"), cfg2, [], "vacía") == {},
              "una ronda vacía no manda nada")

    # f) El tope por envío se explica en vez de reventar en la API.
    try:
        app.enviar_ronda(ClienteFalso(api_key="x"), cfg2, [{"custom_id": f"c{i}", "params": {}}
                                                            for i in range(app.MAX_PETICIONES_ENVIO + 1)],
                         "demasiadas")
    except app.ErrorDeUso as exc:
        comprobar("tope" in str(exc), f"pasarse del tope se explica ({str(exc)[:50]})")
    else:
        comprobar(False, "pasarse del tope se explica")


def prueba_cache() -> None:
    """Caché de lo ya generado y reanudación de lo interrumpido."""
    print("\n6 sexdecies) Caché y reanudación")
    app.vaciar_cache()
    pdf = ENTRADAS / "apunte.pdf"
    info = app.analizar_pdf(pdf)

    # a) La clave depende de lo que cambia el resultado, y solo de eso.
    base_cfg = app.Config(pdf=pdf, modelo="claude-sonnet-5", paginas_por_lote=2)
    clave = app.clave_de_conversion(base_cfg, info, "texto")
    comprobar(len(clave) == 24, f"la clave es corta y estable ({clave})")
    comprobar(app.clave_de_conversion(base_cfg, info, "texto") == clave, "y determinista")

    # a ter) Previsión del número de diapositivas.
    from dataclasses import replace as _rp
    p0 = app.prever_diapositivas(base_cfg, info)
    comprobar(p0.minimo <= p0.probable <= p0.maximo and p0.origen == "densidad del PDF",
              f"sin historial se parte de la densidad ({p0.escrito()})")
    comprobar(p0.probable >= 1 + p0.extras - 1, "incluye portada, índice y cierre")
    pequeno = app.prever_diapositivas(_rp(base_cfg, max_diapositivas=1), info)
    comprobar(pequeno.probable == 1 + pequeno.extras and (pequeno.recortado or info.paginas <= 1),
              "el máximo de diapositivas manda sobre la previsión")
    ap = app.Apunte(fecha="2026-12-01T10:00:00+01:00", pdf="a.pdf", paginas=10, diapositivas=24, modelo="m",
                    modo="texto", plantilla="p", salida="a.pptx", entrada=1, salida_tokens=1, coste=None, segundos=5)
    ph = app.prever_diapositivas(_rp(base_cfg, max_diapositivas=200), info, [ap])
    comprobar(ph.origen == "historial", "con historial se usa el ritmo real")
    ritmo = (24 - ph.extras) / 10
    esperado = max(1, round(info.paginas * ritmo)) + ph.extras
    comprobar(ph.probable == esperado, f"y es el del historial ({ph.probable} = {esperado})")

    # a bis) olvidar_conversion borra solo esa entrada (base de «Regenerar»).
    app.escribir_cache(clave, {"lotes": {"1": {}}})
    app.escribir_cache("otra" * 6, {"lotes": {}})
    comprobar(bool(app.leer_cache(clave)), "la entrada se guarda")
    comprobar(app.olvidar_conversion(clave) is True, "olvidar_conversion borra la de esta conversión")
    comprobar(app.leer_cache(clave) == {}, "y ya no se lee")
    comprobar(bool(app.leer_cache("otra" * 6)), "sin tocar las demás")
    comprobar(app.olvidar_conversion(clave) is False, "y si no había nada, lo dice")

    from dataclasses import replace as _replace
    cambian = {
        "modelo": "claude-opus-5",
        "idioma": "inglés",
        "publico": "otro público",
        "tono": "otro tono",
        "instrucciones": "haz algo distinto",
        "paginas_por_lote": 3,
        "max_diapositivas": 7,
        "notas": False,
        "preguntas": 3,
        "bloques": ["Uno"],
    }
    for campo, valor in cambian.items():
        otra = app.clave_de_conversion(_replace(base_cfg, **{campo: valor}), info, "texto")
        comprobar(otra != clave, f"cambiar «{campo}» cambia la clave")
    comprobar(app.clave_de_conversion(base_cfg, info, "documento") != clave, "y el modo también")

    no_cambian = {"plantilla": app.cargar_plantilla("grafito-tecnico"), "figuras": True}
    for campo, valor in no_cambian.items():
        igual = app.clave_de_conversion(_replace(base_cfg, **{campo: valor}), info, "texto")
        comprobar(igual == clave, f"cambiar «{campo}» NO cambia la clave (es del montaje)")

    # b) Escribir y leer.
    app.escribir_cache(clave, {"lotes": {"1-2": {"diapositivas": []}}, "pdf": "x.pdf"})
    guardado = app.leer_cache(clave)
    comprobar(list(guardado.get("lotes", {})) == ["1-2"], f"se guarda y se lee ({guardado.get('lotes')})")
    comprobar(app.leer_cache("noexiste" * 3) == {}, "una clave que no está da vacío")
    roto = app.carpeta_cache() / "roto.json"
    roto.write_text("{ esto no", encoding="utf-8")
    comprobar(app.leer_cache("roto") == {}, "un fichero corrupto no revienta")

    # c) Una conversión repetida no llama a la API.
    app.vaciar_cache()
    salida1 = SALIDAS / "cache-1.pptx"
    salida2 = SALIDAS / "cache-2.pptx"
    for x in (salida1, salida2):
        x.unlink(missing_ok=True)
    argv = [str(pdf), "--paginas-por-lote", "2", "--sin-historial", "--con-cache"]
    ejecutar([*argv, "-o", str(salida1)])
    primera = ClienteFalso.ultimo.llamadas
    comprobar(len(primera) >= 3, f"la primera vez llama varias veces ({len(primera)})")
    comprobar(salida1.exists(), "y deja su presentación")

    ejecutar([*argv, "-o", str(salida2)])
    comprobar(len(ClienteFalso.ultimo.llamadas) == 0,
              f"la segunda, idéntica, no llama ni una vez ({len(ClienteFalso.ultimo.llamadas)})")
    comprobar(salida2.exists(), "y aun así monta la presentación")
    from pptx import Presentation
    comprobar(
        len(Presentation(str(salida1)).slides) == len(Presentation(str(salida2)).slides),
        "con las mismas diapositivas",
    )

    # c bis) Se dice por escrito cuándo se trabaja con la caché: es dinero que
    #        no se gasta, y conviene verlo en el registro.
    import logging as _logging

    class Recogedor(_logging.Handler):
        def __init__(self):
            super().__init__()
            self.lineas: list[str] = []

        def emit(self, registro):
            self.lineas.append(registro.getMessage())

    recogedor = Recogedor()
    app.log.addHandler(recogedor)
    try:
        ejecutar([*argv, "-o", str(SALIDAS / "cache-mensaje.pptx")])
        texto_registro = "\n".join(recogedor.lineas)
    finally:
        app.log.removeHandler(recogedor)

    comprobar("Caché:" in texto_registro,
              f"se avisa de que la caché ahorra llamadas ({texto_registro[:60]!r})")
    comprobar("no se vuelven a pedir" in texto_registro, "diciendo qué significa")
    comprobar("de la caché, sin llamar a la API" in texto_registro,
              "y cada lote recuperado lo dice")
    comprobar("lote 1/" in texto_registro,
              "con «lote» en minúscula")

    # El registro cuenta las páginas que se convierten, no las del PDF entero.
    recogedor.lineas.clear()
    app.log.addHandler(recogedor)
    try:
        ejecutar([str(ENTRADAS / "apunte.pdf"), "--paginas", "1-2", "--sin-cache",
                  "-o", str(SALIDAS / "rango-mensaje.pptx")])
    except SystemExit:
        pass
    finally:
        app.log.removeHandler(recogedor)
    conv = [l for l in recogedor.lineas if l.startswith("Convirtiendo")]
    comprobar(bool(conv) and " 2 páginas en " in conv[0],
              f"con un rango, «Convirtiendo» cuenta solo las elegidas ({conv[:1]})")

    # Con la caché apagada también se dice, para que no haya dudas.
    recogedor.lineas.clear()
    app.log.addHandler(recogedor)
    try:
        ejecutar([str(pdf), "--paginas-por-lote", "2", "--sin-historial",
                  "-o", str(SALIDAS / "cache-apagada.pptx")])
        sin_cache = "\n".join(recogedor.lineas)
    finally:
        app.log.removeHandler(recogedor)
    comprobar("Caché desactivada" in sin_cache,
              f"y cuando está apagada, también se dice ({sin_cache[:50]!r})")

    # d) Cambiar algo del prompt la invalida; cambiar la plantilla no.
    ejecutar([*argv, "-o", str(SALIDAS / "cache-3.pptx"), "--plantilla", "grafito-tecnico"])
    comprobar(len(ClienteFalso.ultimo.llamadas) == 0, "otra plantilla sigue saliendo de la caché")
    ejecutar([*argv, "-o", str(SALIDAS / "cache-4.pptx"), "--idioma", "inglés"])
    comprobar(len(ClienteFalso.ultimo.llamadas) > 0, "otro idioma vuelve a pedirlo")

    # e) Reanudar: una conversión que se corta deja hechos los lotes de antes.
    app.vaciar_cache()
    cortada = SALIDAS / "cache-cortada.pptx"
    cortada.unlink(missing_ok=True)
    try:
        # El tercer lote revienta: los dos primeros ya están pagados.
        ejecutar([*argv, "-o", str(cortada)], ["", "", "rechazo", "rechazo", "rechazo", "rechazo"])
    except Exception:
        pass
    guardados = app.leer_cache(app.clave_de_conversion(
        app.Config(pdf=pdf, modelo="claude-sonnet-5-5", paginas_por_lote=2), info, "documento"
    ))
    comprobar(len(guardados.get("lotes", {})) >= 1,
              f"lo hecho antes del corte queda guardado ({list(guardados.get('lotes', {}))})")

    reanudada = SALIDAS / "cache-reanudada.pptx"
    reanudada.unlink(missing_ok=True)
    ejecutar([*argv, "-o", str(reanudada)])
    comprobar(reanudada.exists(), "y al repetir, la conversión termina")
    comprobar(len(ClienteFalso.ultimo.llamadas) < len(primera),
              f"pidiendo menos que la primera vez ({len(ClienteFalso.ultimo.llamadas)} < {len(primera)})")

    # f) --sin-cache no guarda nada.
    app.vaciar_cache()
    ejecutar([*argv[:-1], "-o", str(SALIDAS / "cache-no.pptx")])  # sin --con-cache → --sin-cache
    comprobar(app.tamano_cache()[0] == 0, "«--sin-cache» no deja nada guardado")

    # g) La purga deja solo las más recientes.
    anterior = app.MAX_CONVERSIONES_CACHE
    app.MAX_CONVERSIONES_CACHE = 3
    try:
        for i in range(6):
            app.escribir_cache(f"clave{i:020d}", {"lotes": {}})
        comprobar(app.tamano_cache()[0] == 3, f"se queda con las últimas ({app.tamano_cache()[0]})")
    finally:
        app.MAX_CONVERSIONES_CACHE = anterior

    cuantas = app.vaciar_cache()
    comprobar(cuantas == 3 and app.tamano_cache()[0] == 0, f"y se puede vaciar ({cuantas})")


def prueba_carpeta() -> None:
    """Convertir una carpeta entera."""
    print("\n6 septdecies) Convertir una carpeta")
    carpeta = SALIDAS / "una-carpeta"
    import shutil as _shutil
    if carpeta.exists():
        _shutil.rmtree(carpeta)
    (carpeta / "recursos").mkdir(parents=True)
    _shutil.copy(ENTRADAS / "apunte.pdf", carpeta / "tema1.pdf")
    _shutil.copy(ENTRADAS / "figuras.pdf", carpeta / "tema2.pdf")
    _shutil.copy(ENTRADAS / "apunte.pdf", carpeta / "recursos" / "anexo.pdf")
    (carpeta / "roto.pdf").write_text("no soy un pdf")
    (carpeta / ".oculto.pdf").write_text("tampoco")
    (carpeta / "~temporal.pdf").write_text("ni yo")
    (carpeta / "notas.txt").write_text("no es un pdf")

    # a) Qué ficheros se cogen.
    rutas = app.pdfs_de_carpeta(carpeta)
    nombres = [r.name for r in rutas]
    comprobar(nombres == ["roto.pdf", "tema1.pdf", "tema2.pdf"], f"los PDF del primer nivel ({nombres})")
    comprobar(".oculto.pdf" not in nombres, "sin los ocultos")
    comprobar("~temporal.pdf" not in nombres, "ni los temporales")
    comprobar("notas.txt" not in nombres, "ni lo que no es PDF")
    hondos = [r.name for r in app.pdfs_de_carpeta(carpeta, recursivo=True)]
    comprobar("anexo.pdf" in hondos, f"con --recursivo baja a las subcarpetas ({hondos})")
    try:
        app.pdfs_de_carpeta(carpeta / "tema1.pdf")
    except app.ErrorDeUso:
        comprobar(True, "un fichero no es una carpeta")
    else:
        comprobar(False, "un fichero no es una carpeta")

    # b) Un fichero roto no para la cola.
    app.vaciar_cache()
    ClienteFalso.libreto_global = []
    anthropic.Anthropic = ClienteFalso  # type: ignore[misc]
    app.anthropic.Anthropic = ClienteFalso  # type: ignore[misc]
    destino = SALIDAS / "salidas-carpeta"
    destino.mkdir(exist_ok=True)
    cfg = app.Config(modelo="claude-sonnet-5", modo="texto", cache=False, historial=False,
                     plantilla=app.cargar_plantilla(""))
    anterior_salidas = app.DIR_SALIDAS
    app.DIR_SALIDAS = destino
    try:
        avisados: list[str] = []
        resultados = app.convertir_carpeta(
            cfg, rutas, progreso=lambda n, t, r: avisados.append(r.name)
        )
    finally:
        app.DIR_SALIDAS = anterior_salidas

    comprobar(len(resultados) == 3, f"devuelve un resultado por fichero ({len(resultados)})")
    comprobar(avisados == nombres, f"y avisa de cada uno al empezarlo ({avisados})")
    bien = [r for r in resultados if r.bien]
    mal = [r for r in resultados if not r.bien]
    comprobar(len(bien) == 2, f"dos salen bien ({[r.pdf.name for r in bien]})")
    comprobar(len(mal) == 1 and mal[0].pdf.name == "roto.pdf", "y el roto se queda fuera")
    comprobar(mal[0].error and mal[0].salida is None, f"con su motivo ({mal[0].error[:40]})")
    comprobar(all(r.salida and r.salida.exists() for r in bien), "los buenos dejan su .pptx")
    comprobar(len({r.salida.name for r in bien}) == 2, "cada uno con su nombre, sin pisarse")
    comprobar(all(r.diapositivas > 0 for r in bien), "y con diapositivas dentro")

    # c) Cada uno lleva su propio contador: los costes no se mezclan.
    comprobar(all(r.coste is not None for r in bien), "cada uno sabe lo que costó")
    comprobar(bien[0].coste == bien[1].coste, "y son conversiones comparables")

    # d) El resumen.
    texto = app.resumen_de_carpeta(resultados)
    comprobar("2 de 3 convertidos" in texto, f"dice cuántos salieron ({texto})")
    comprobar("roto.pdf" in texto, "y cuál no")
    solo_buenos = app.resumen_de_carpeta(bien)
    comprobar("2 de 2 convertidos" in solo_buenos and "problemas" not in solo_buenos,
              f"sin problemas, no los menciona ({solo_buenos})")

    # e) Desde la línea de órdenes, una carpeta como entrada.
    app.DIR_SALIDAS = destino
    try:
        codigo = ejecutar([str(carpeta), "--sin-historial"])
    finally:
        app.DIR_SALIDAS = anterior_salidas
    comprobar(codigo == 1, f"devuelve 1 si alguno falló ({codigo})")

    vacia = SALIDAS / "carpeta-vacia"
    vacia.mkdir(exist_ok=True)
    comprobar(ejecutar([str(vacia), "--sin-historial"]) == 0, "una carpeta sin PDF no es un error")


def prueba_figura_propia() -> None:
    """Sustituir una figura por una imagen propia, y recortarla."""
    print("\n6 quaterdecies) Figura propia y recorte")
    from PIL import Image

    # Una imagen de prueba, con mitades de colores distintos para ver el recorte.
    propia = SALIDAS / "mi-figura.png"
    lienzo = Image.new("RGB", (400, 200), (240, 240, 240))
    for x in range(200):
        for y in range(200):
            lienzo.putpixel((x, y), (30, 90, 160))
    lienzo.save(propia)

    # a) Se carga, se normaliza a PNG y se rechaza lo que no vale.
    datos = app.cargar_figura_propia(propia)
    comprobar(datos[:8] == b"\x89PNG\r\n\x1a\n", "la imagen propia sale como PNG")
    with Image.open(__import__("io").BytesIO(datos)) as img:
        comprobar(img.size == (400, 200), f"con su tamaño ({img.size})")

    enorme = SALIDAS / "enorme.png"
    Image.new("RGB", (app.FIGURA_ANCHO_MAXIMO_PX + 900, 400), (10, 10, 10)).save(enorme)
    with Image.open(__import__("io").BytesIO(app.cargar_figura_propia(enorme))) as img:
        comprobar(img.width == app.FIGURA_ANCHO_MAXIMO_PX, f"una enorme se reduce ({img.width})")

    for malo, motivo in ((SALIDAS / "no-existe.png", "no existe"), (SALIDAS / "x.txt", "no es imagen")):
        if motivo == "no es imagen":
            malo.write_text("hola")
        try:
            app.cargar_figura_propia(malo)
        except app.ErrorDeUso:
            comprobar(True, f"se rechaza lo que {motivo}")
        else:
            comprobar(False, f"se rechaza lo que {motivo}")

    # b) El recorte va en proporciones y se aplica de verdad.
    recortada = app.recortar_imagen(datos, [0.0, 0.0, 0.5, 1.0])
    with Image.open(__import__("io").BytesIO(recortada)) as img:
        comprobar(img.size == (200, 200), f"recorta a la mitad ({img.size})")
        comprobar(img.getpixel((10, 10))[2] > 120, "y se queda con la mitad azul")
    comprobar(app.recortar_imagen(datos, [0.4, 0.4, 0.401, 0.9]) == datos,
              "un recorte de dos píxeles se ignora")
    comprobar(app.recortar_imagen(datos, [0.1, 0.1]) == datos, "y uno mal formado también")

    # c) El validador del JSON.
    comprobar(app._recorte_valido([0.1, 0.2, 0.8, 0.9]) == [0.1, 0.2, 0.8, 0.9], "un recorte bueno pasa")
    comprobar(app._recorte_valido([0.8, 0.2, 0.1, 0.9]) == [], "uno del revés se descarta")
    comprobar(app._recorte_valido("mal") == [] and app._recorte_valido(None) == [], "y la basura también")
    comprobar(app._recorte_valido([-1, 0, 5, 1]) == [0.0, 0.0, 1.0, 1.0], "se ciñe al 0–1")

    # d) imagen_de_pagina usa la propia por delante de todo.
    pdf = ENTRADAS / "figuras.pdf"
    delpdf = app.imagen_de_pagina(pdf, 1)
    comprobar(delpdf is not None, "la página 1 tiene figura propia del PDF")
    con_mia = app.imagen_de_pagina(pdf, 1, propia=str(propia))
    comprobar(con_mia != delpdf, "la imagen propia sustituye a la del PDF")
    comprobar(con_mia == datos, "y es exactamente la mía")
    con_recorte = app.imagen_de_pagina(pdf, 1, propia=str(propia), recorte=[0, 0, 0.5, 1])
    comprobar(con_recorte != con_mia, "y se le aplica el recorte")

    # e) Viaja en el guion y la respeta el constructor.
    guion = app.Guion(titulo="Con mi figura", diapositivas=[
        app.Diapositiva(tipo="contenido", titulo="Mía", pagina=1, figura_propia=str(propia),
                        recorte=[0.0, 0.0, 0.5, 1.0]),
    ])
    destino = SALIDAS / "guion-figura-propia.json"
    destino.unlink(missing_ok=True)
    app.guardar_guion(guion, destino, sobrescribir=True)
    import json as _json
    crudo = _json.loads(destino.read_text())["diapositivas"][0]
    comprobar(crudo["figura_propia"] == str(propia), "la ruta se guarda")
    comprobar(crudo["recorte"] == [0.0, 0.0, 0.5, 1.0], f"y el recorte ({crudo['recorte']})")
    vuelta = app.cargar_guion(destino)
    comprobar(vuelta.diapositivas[0].figura_propia == str(propia), "vuelven del JSON")
    comprobar(vuelta.diapositivas[0].recorte == [0.0, 0.0, 0.5, 1.0], "con el recorte entero")

    cfg = app.Config(pdf=pdf, figuras=True, plantilla=app.cargar_plantilla(""))
    constructor = app.ConstructorPptx(cfg)
    constructor.construir(vuelta)
    comprobar(constructor.figuras_puestas == 1, "el constructor la pone")

    # f) Y por página, desde la Config.
    cfg2 = app.Config(pdf=pdf, figuras=True, plantilla=app.cargar_plantilla(""),
                      figuras_propias={1: str(propia)})
    c2 = app.ConstructorPptx(cfg2)
    c2.construir(app.Guion(titulo="T", diapositivas=[
        app.Diapositiva(tipo="contenido", titulo="De la 1", pagina=1),
    ]))
    comprobar(c2.figuras_puestas == 1, "la sustitución por página también funciona")

    # g) Desde la línea de órdenes.
    propias = app._figuras_propias([f"3={propia}"])
    comprobar(propias == {3: str(propia)}, f"«--figura 3=…» se entiende ({propias})")
    for malo in ("sin-igual", "x=" + str(propia), "0=" + str(propia)):
        try:
            app._figuras_propias([malo])
        except app.ErrorDeUso:
            comprobar(True, f"«--figura {malo[:12]}…» se explica")
        else:
            comprobar(False, f"«--figura {malo[:12]}…» se explica")


def prueba_salidas_extra() -> None:
    """Un guion, varias salidas: guion de clase y resumen."""
    print("\n6 quindecies) Guion de clase y resumen")
    guion = app.Guion(
        titulo="Control de procesos",
        subtitulo="Tema 3",
        origen="apunte.pdf",
        indice=["Fundamentos", "Automatismos"],
        cierre_titulo="Para recordar",
        cierre_puntos=["La realimentación corrige el error"],
        diapositivas=[
            app.Diapositiva(tipo="seccion", titulo="Fundamentos"),
            app.Diapositiva(tipo="contenido", titulo="Realimentación", subtitulo="Lazo cerrado",
                            pagina=2, seccion="Fundamentos",
                            puntos=[app.Punto("Compara medida y consigna", 0),
                                    app.Punto("El error tiende a cero", 1)],
                            remate="Sin ella no hay corrección.",
                            notas="Recordar el ejemplo del horno."),
            app.Diapositiva(tipo="contenido", titulo="Sin notas", pagina=3, seccion="Fundamentos",
                            puntos=[app.Punto("Algo", 0)]),
        ],
    )

    # a) El guion de clase pone las notas delante y dice de qué página sale.
    clase = app.guion_de_clase(guion)
    comprobar(clase.startswith("# Control de procesos"), "lleva su título")
    comprobar("Guion de clase" in clase, "y se identifica como tal")
    comprobar("pág. 2" in clase, "con la página de origen de cada diapositiva")
    comprobar("> Recordar el ejemplo del horno." in clase, "las notas, citadas")
    comprobar(clase.index("Recordar el ejemplo") < clase.index("En pantalla"),
              "y antes que lo que se proyecta")
    comprobar("*(sin notas)*" in clase, "y dice cuáles se quedaron sin notas")
    comprobar("  - El error tiende a cero" in clase, "los puntos conservan su nivel")

    # b) El resumen es para publicar: sin notas, sin páginas, con pie de autoría.
    resumen = app.guion_a_markdown(guion)
    comprobar("## Contenido" in resumen, "lleva el índice")
    comprobar("Recordar el ejemplo" not in resumen, "y NO las notas del ponente")
    comprobar("pág. 2" not in resumen, "ni las páginas del PDF")
    comprobar("## Fundamentos" in resumen, "con sus bloques como apartados")
    comprobar(app.AUTORIA["nombre"] in resumen, "y el pie de autoría")
    comprobar(app.AUTORIA["leyenda"] in resumen, "con su leyenda")
    comprobar("Para recordar" in resumen and "Para recordar" in clase, "los dos llevan el cierre")

    # c) Se escriben junto al .pptx, y solo los pedidos.
    base_salida = SALIDAS / "extras.pptx"
    for viejo in SALIDAS.glob("extras*"):
        viejo.unlink()
    cfg = app.Config(extras=["resumen"])
    escritos = app.guardar_extras(cfg, guion, base_salida)
    comprobar(len(escritos) == 1 and escritos[0].name == "extras-resumen.md",
              f"solo el pedido ({[e.name for e in escritos]})")
    cfg2 = app.Config(extras=["guion-clase", "resumen"])
    escritos2 = app.guardar_extras(cfg2, guion, base_salida)
    comprobar(len(escritos2) == 2, f"los dos cuando se piden los dos ({len(escritos2)})")
    comprobar(any("guion-de-clase" in e.name for e in escritos2), "con su nombre")
    comprobar(app.guardar_extras(app.Config(), guion, base_salida) == [], "y ninguno si no se pide")
    comprobar(app.guardar_extras(app.Config(extras=["inventado"]), guion, base_salida) == [],
              "un extra que no existe se ignora")

    # d) De punta a punta.
    for viejo in SALIDAS.glob("de-punta-a-punta*"):
        viejo.unlink()
    ejecutar([str(ENTRADAS / "apunte.pdf"), "-o", str(SALIDAS / "de-punta-a-punta.pptx"),
              "--guion-de-clase", "--resumen", "--sin-historial"])
    producidos = sorted(x.name for x in SALIDAS.glob("de-punta-a-punta*"))
    comprobar(any("guion-de-clase.md" in x for x in producidos), f"escribe el guion de clase ({producidos})")
    comprobar(any("resumen.md" in x for x in producidos), "y el resumen")
    comprobar(any(x.endswith(".pptx") for x in producidos), "sin dejar de hacer el .pptx")


def prueba_historial() -> None:
    """Historial de conversiones."""
    print("\n6 duodecies) Historial de conversiones")
    fichero = SALIDAS / "historial-de-prueba.jsonl"
    fichero.unlink(missing_ok=True)

    def apunte(fecha: str, pdf: str, coste, modelo="claude-sonnet-5") -> app.Apunte:
        return app.Apunte(
            fecha=fecha, pdf=pdf, paginas=10, diapositivas=8, modelo=modelo,
            modo="texto", plantilla="clasica", salida=f"/tmp/{pdf}.pptx",
            entrada=1000, salida_tokens=500, coste=coste, segundos=12.5,
        )

    # a) Un apunte va y vuelve entero.
    app.anotar_en_historial(apunte("2026-12-04T10:00:00+01:00", "uno.pdf", 0.12), fichero)
    leidos = app.leer_historial(fichero)
    comprobar(len(leidos) == 1, f"anota y lee un apunte ({len(leidos)})")
    comprobar(leidos[0].pdf == "uno.pdf" and leidos[0].coste == 0.12, "con sus datos")
    comprobar(leidos[0].mes == "2026-12", f"y sabe de qué mes es ({leidos[0].mes})")

    # b) Se añade por el final y se lee del más reciente al más antiguo.
    app.anotar_en_historial(apunte("2026-12-05T09:00:00+01:00", "dos.pdf", 0.30), fichero)
    app.anotar_en_historial(apunte("2026-11-20T09:00:00+01:00", "viejo.pdf", 0.05), fichero)
    leidos = app.leer_historial(fichero)
    comprobar([a.pdf for a in leidos] == ["dos.pdf", "uno.pdf", "viejo.pdf"],
              f"el más reciente primero ({[a.pdf for a in leidos]})")

    # c) Una línea corrupta no se lleva por delante el resto del fichero.
    with fichero.open("a", encoding="utf-8") as f:
        f.write("esto no es JSON\n{\n")
    leidos = app.leer_historial(fichero)
    comprobar(len(leidos) == 3, f"una línea rota se salta ({len(leidos)})")

    # d) El total del mes suma solo ese mes y avisa si falta alguna tarifa.
    cuantas, total, incompleto = app.resumen_de_mes(leidos, "2026-12")
    comprobar(cuantas == 2, f"cuenta las de diciembre ({cuantas})")
    comprobar(abs(total - 0.42) < 1e-9, f"y suma su coste ({total})")
    comprobar(not incompleto, "sin tarifas desconocidas")
    app.anotar_en_historial(apunte("2026-12-06T09:00:00+01:00", "raro.pdf", None), fichero)
    _, _, incompleto = app.resumen_de_mes(app.leer_historial(fichero), "2026-12")
    comprobar(incompleto, "avisa si alguna no tenía tarifa conocida")
    comprobar(app.resumen_de_mes(leidos, "2020-01") == (0, 0, False), "un mes sin nada da cero")

    # e) Un fichero que no existe no es un error.
    comprobar(app.leer_historial(SALIDAS / "no-existe.jsonl") == [], "sin fichero, lista vacía")

    # f) Vaciarlo.
    comprobar(app.borrar_historial(fichero), "borrar dice que había algo")
    comprobar(not app.borrar_historial(fichero), "y la segunda vez que ya no")
    comprobar(app.leer_historial(fichero) == [], "queda vacío")

    # g) Una conversión de verdad deja su apunte, y --sin-historial no.
    propio = SALIDAS / "historial-real.jsonl"
    propio.unlink(missing_ok=True)
    original = app.ruta_historial
    app.ruta_historial = lambda: propio
    try:
        ejecutar([str(ENTRADAS / "apunte.pdf"), "-o", str(SALIDAS / "con-historial.pptx")])
        anotados = app.leer_historial(propio)
        comprobar(len(anotados) == 1, f"la conversión queda anotada ({len(anotados)})")
        comprobar(anotados[0].pdf == "apunte.pdf", f"con su PDF ({anotados[0].pdf})")
        comprobar(anotados[0].paginas == 5, f"y sus páginas ({anotados[0].paginas})")
        comprobar(anotados[0].coste is not None and anotados[0].coste > 0, "y su coste")
        comprobar(anotados[0].salida.endswith(".pptx"), "y dónde quedó")

        ejecutar([str(ENTRADAS / "apunte.pdf"), "-o", str(SALIDAS / "sin-historial.pptx"),
                  "--sin-historial"])
        comprobar(len(app.leer_historial(propio)) == 1, "«--sin-historial» no anota")

        codigo = app.main(["--historial"])
        comprobar(codigo == 0, "«--historial» termina bien")
    finally:
        app.ruta_historial = original

    # h) Se recorta cuando se pasa del tope.
    tope = SALIDAS / "historial-largo.jsonl"
    tope.unlink(missing_ok=True)
    anterior = app.MAX_APUNTES
    app.MAX_APUNTES = 5
    try:
        for i in range(9):
            app.anotar_en_historial(apunte(f"2026-12-{i + 1:02d}T09:00:00+01:00", f"p{i}.pdf", 0.01), tope)
        quedan = app.leer_historial(tope)
        comprobar(len(quedan) == 5, f"se queda con los más recientes ({len(quedan)})")
        comprobar("p8.pdf" in [a.pdf for a in quedan], "incluido el último")
        comprobar("p0.pdf" not in [a.pdf for a in quedan], "y fuera el más viejo")
    finally:
        app.MAX_APUNTES = anterior


def prueba_preguntas() -> None:
    """Preguntas de repaso."""
    print("\n6 terdecies) Preguntas de repaso")
    guion = app.Guion(titulo="Control de procesos", origen="apunte.pdf", diapositivas=[
        app.Diapositiva(tipo="seccion", titulo="Fundamentos"),
        app.Diapositiva(tipo="contenido", titulo="Realimentación", pagina=1,
                        puntos=[app.Punto("Compara medida y consigna", 0)], seccion="Fundamentos"),
        app.Diapositiva(tipo="seccion", titulo="Automatismos"),
        app.Diapositiva(tipo="contenido", titulo="GRAFCET", pagina=3,
                        puntos=[app.Punto("Etapas y transiciones", 0)], seccion="Automatismos"),
    ])
    cfg = app.Config(pdf=ENTRADAS / "apunte.pdf", idioma="español")

    # a) Los bloques salen del guion, sin contar las diapositivas de sección.
    bloques = app.bloques_del_guion(guion)
    comprobar(list(bloques) == ["Fundamentos", "Automatismos"], f"agrupa por bloque ({list(bloques)})")
    comprobar(all(len(v) == 1 for v in bloques.values()), "sin contar las secciones")

    # b) El prompt pide sobre el guion, no sobre el PDF.
    texto = app.prompt_preguntas(cfg, guion, 3)
    comprobar("Realimentación" in texto and "GRAFCET" in texto, "el prompt lleva el guion")
    comprobar("3 preguntas por cada bloque" in texto, "y cuántas por bloque")
    comprobar("Pregunta SOLO sobre lo que dice el guion" in texto,
              "con la regla de no salirse del guion")
    comprobar("notas del ponente" in texto, "y de dónde va la respuesta")

    # c) Una llamada devuelve preguntas cerradas y abiertas.
    ClienteFalso.libreto_global = []
    cliente = ClienteFalso(api_key="sk-ant-falsa")
    preguntas = app.generar_preguntas(cliente, cfg, guion, 3)
    comprobar(len(preguntas) == 3, f"devuelve las preguntas ({len(preguntas)})")
    comprobar(not preguntas[0].abierta and preguntas[2].abierta,
              "distingue cerradas de abiertas")
    comprobar(preguntas[0].respuesta().startswith("a)"), f"la respuesta va con su letra ({preguntas[0].respuesta()})")
    comprobar(preguntas[2].respuesta() == preguntas[2].porque, "la abierta contesta con su porqué")

    # d) Un «correcta» fuera de rango no revienta.
    raras = app.convertir_preguntas([{"enunciado": "¿?", "opciones": ["a", "b"], "correcta": 9}])
    comprobar(raras[0].correcta == 0, f"un índice imposible se corrige ({raras[0].correcta})")
    comprobar(app.convertir_preguntas([{"enunciado": ""}]) == [], "sin enunciado, no hay pregunta")

    # e) Como diapositivas: la respuesta va a las notas, nunca al cuerpo.
    laminas = app.preguntas_a_diapositivas(preguntas)
    comprobar(laminas[0].tipo == "seccion" and laminas[0].titulo == app.TITULO_PREGUNTAS,
              "abre con su separador")
    primera = laminas[1]
    comprobar(primera.titulo.startswith("1. "), f"las numera ({primera.titulo[:20]})")
    comprobar(len(primera.puntos) == 4, f"con sus cuatro opciones ({len(primera.puntos)})")
    comprobar(primera.puntos[0].texto.startswith("a) "), "etiquetadas a), b)…")
    comprobar("Respuesta:" in primera.notas, "la respuesta va a las notas")
    cuerpo = " ".join(p.texto for p in primera.puntos)
    comprobar("Respuesta:" not in cuerpo, "y NO al cuerpo de la diapositiva")
    comprobar(primera.sin_figura and primera.pagina == 0, "y no llevan figura del documento")
    abierta = laminas[3]
    comprobar(abierta.puntos == [], "una pregunta abierta sale sin opciones")
    comprobar(app.preguntas_a_diapositivas([]) == [], "sin preguntas no se añade nada")

    # f) Como documento: enunciados arriba, respuestas al final.
    md = app.preguntas_a_markdown(guion, preguntas)
    comprobar(md.startswith(f"# {app.TITULO_PREGUNTAS}: Control de procesos"), "el .md lleva su título")
    comprobar("## Fundamentos" in md and "## Automatismos" in md, "agrupado por bloques")
    comprobar(md.index("**1.** ¿Qué aporta") < md.index("## Respuestas"), "las preguntas, antes")
    comprobar(md.count("## Respuestas") == 1, "y las respuestas, al final")

    # g) El guion se guarda y se recupera con sus preguntas.
    guion.preguntas = preguntas
    destino = SALIDAS / "guion-con-preguntas.json"
    destino.unlink(missing_ok=True)
    app.guardar_guion(guion, destino, sobrescribir=True)
    vuelta = app.cargar_guion(destino)
    comprobar(len(vuelta.preguntas) == 3, f"vuelven del JSON ({len(vuelta.preguntas)})")
    comprobar(vuelta.preguntas[0].opciones == preguntas[0].opciones, "con sus opciones")
    sin_ellas = app.Guion(titulo="T", diapositivas=[])
    comprobar("preguntas" not in app.guion_a_json(sin_ellas), "y sin preguntas no ensucian el JSON")

    # h) De punta a punta, con las dos salidas.
    salida = SALIDAS / "repaso-completo.pptx"
    ejecutar([str(ENTRADAS / "apunte.pdf"), "-o", str(salida),
              "--preguntas", "3", "--preguntas-destino", "ambos", "--sin-historial"])
    documentos = sorted(SALIDAS.glob("repaso-completo*-preguntas.md"))
    comprobar(documentos, f"escribe el documento de preguntas ({[d.name for d in documentos]})")
    if documentos:
        contenido = documentos[-1].read_text(encoding="utf-8")
        comprobar("## Respuestas" in contenido, "con sus respuestas")
    from pptx import Presentation
    laminas_pptx = [s for s in Presentation(str(sorted(SALIDAS.glob("repaso-completo*.pptx"))[-1])).slides]
    textos = " ".join(
        f.text_frame.text for s in laminas_pptx for f in s.shapes if f.has_text_frame
    )
    comprobar(app.TITULO_PREGUNTAS in textos, "y las preguntas también van al .pptx")


def prueba_bloques() -> None:
    """Bloques temáticos decididos antes de generar."""
    print("\n6 decies) Bloques temáticos")
    pdf = ENTRADAS / "con-indice.pdf"

    # a) Del índice del PDF salen los de primer nivel, con su página.
    bloques = app.bloques_del_pdf(pdf)
    nombres = [t for t, _ in bloques]
    comprobar(nombres == ["Transporte neumático", "Transporte mecánico", "Trazabilidad y control"],
              f"toma los bloques de primer nivel ({nombres})")
    comprobar("Sopladores" not in nombres, "y se salta los subniveles")
    comprobar([pg for _, pg in bloques] == [1, 4, 7], f"con su página de inicio ({[pg for _, pg in bloques]})")
    comprobar(app.bloques_del_pdf(ENTRADAS / "apunte.pdf") == [], "un PDF sin marcadores devuelve una lista vacía")

    # b) A cada lote se le dicen solo los bloques que le tocan.
    toca = app.bloques_en_paginas(nombres, bloques, 1, 3)
    comprobar(toca == ["Transporte neumático"], f"el primer lote solo ve el suyo ({toca})")
    toca = app.bloques_en_paginas(nombres, bloques, 4, 9)
    comprobar(toca == ["Transporte mecánico", "Trazabilidad y control"], f"y el segundo los dos suyos ({toca})")
    sin_paginas = app.bloques_en_paginas(["A", "B"], [], 1, 5)
    comprobar(sin_paginas == ["A", "B"], "escritos a mano (sin páginas) se ofrecen todos")

    # c) Los prompts los llevan, y con una orden clara.
    cfg = app.Config(pdf=pdf, bloques=nombres)
    sistema = app.prompt_sistema(cfg)
    comprobar(all(b in sistema for b in nombres), "el prompt de sistema los lista")
    comprobar("No inventes bloques nuevos" in sistema, "y prohíbe inventarse otros")
    comprobar("Transporte neumático" not in app.prompt_sistema(app.Config(pdf=pdf)),
              "sin bloques, el prompt es el de siempre")
    del_lote = app.prompt_lote(cfg, 1, 3, 9, 6, [], ["Transporte neumático"])
    comprobar("Transporte neumático" in del_lote and "literalmente" in del_lote,
              "el prompt del lote dice cuáles le tocan")

    # d) La revisión avisa de los bloques inventados y de los que no se abrieron.
    guion = app.Guion(titulo="T", diapositivas=[
        app.Diapositiva(tipo="seccion", titulo="Transporte neumático", pagina=1),
        app.Diapositiva(tipo="contenido", titulo="Sopladores", pagina=2, seccion="Transporte neumático"),
        app.Diapositiva(tipo="seccion", titulo="Un bloque que me he inventado", pagina=5),
    ])
    info = app.InfoPdf(ruta=pdf, paginas=9, caracteres=4000, megabytes=0.1)
    registros: list[str] = []
    import logging as _log
    class _Captura(_log.Handler):
        def emit(self, registro): registros.append(registro.getMessage())
    manejador = _Captura()
    app.log.addHandler(manejador)
    try:
        app.revisar_guion(guion, cfg, info, [(1, 9)])
    finally:
        app.log.removeHandler(manejador)
    texto = "\n".join(registros)
    comprobar("Un bloque que me he inventado" in texto, f"avisa del bloque inventado ({texto[:80]!r})")
    comprobar("no han llegado a abrirse" in texto, "y de los que no se abrieron")

    # e) Desde la línea de órdenes.
    codigo = app.main([str(pdf), "--listar-bloques"])
    comprobar(codigo == 0, "«--listar-bloques» termina bien")
    ejecutar([str(pdf), "-o", str(SALIDAS / "con-bloques.pptx"), "--paginas-por-lote", "9",
              "--bloques", "Uno | Dos | Tres"], [lote(1, (1, 9))])
    enviado = ClienteFalso.ultimo.llamadas[0]
    sistema_enviado = enviado.get("system")
    texto_sistema = sistema_enviado if isinstance(sistema_enviado, str) else str(sistema_enviado)
    comprobar("Uno" in texto_sistema and "Tres" in texto_sistema,
              "«--bloques» llega hasta el prompt de sistema")


def prueba_rehacer() -> None:
    """Rehacer una diapositiva suelta."""
    print("\n6 undecies) Rehacer una diapositiva")
    pdf = ENTRADAS / "apunte.pdf"
    cfg = app.Config(pdf=pdf, modelo="claude-sonnet-5", modo="texto", notas=True)
    vieja = app.Diapositiva(
        tipo="contenido",
        titulo="Un titular flojo",
        puntos=[app.Punto("Algo muy genérico", 0)],
        notas="Poca cosa",
        pagina=2,
        seccion="Bloque original",
        sin_figura=True,
        figura=12345,
    )

    # a) El prompt lleva la diapositiva entera, sus vecinas y el matiz.
    texto = app.prompt_rehacer(cfg, vieja, "más concreta", ["La anterior", "La siguiente"])
    comprobar("Un titular flojo" in texto, "el prompt incluye el titular actual")
    comprobar("Algo muy genérico" in texto, "y sus puntos")
    comprobar("La anterior" in texto and "La siguiente" in texto, "y las diapositivas de alrededor")
    comprobar("más concreta" in texto, "y lo que hay que cambiar")
    comprobar("la página 2" in texto, "y de qué página salió")
    sin_matiz = app.prompt_rehacer(cfg, vieja, "", [])
    comprobar("Rehazla mejor" in sin_matiz, "sin matiz, pide una versión mejor sin más")

    # b) Los atajos se expanden al texto completo.
    comprobar("concreta" in app.MATICES and "cifras" in app.MATICES["concreta"],
              "los atajos tienen su texto")

    # c) Una llamada devuelve una diapositiva, y se respeta lo decidido a mano.
    ClienteFalso.libreto_global = [{"diapositiva": {
        "tipo": "contenido",
        "titulo": "Un titular que afirma algo",
        "subtitulo": "",
        "puntos": [{"texto": "Con una cifra del documento", "nivel": 0, "columna": 0}],
        "remate": "Lo que se sigue de ello.",
        "notas": "Lo que se cuenta en voz alta.",
        "pagina": 0,
    }}]
    cliente = ClienteFalso(api_key="sk-ant-falsa")
    nueva = app.rehacer_diapositiva(cliente, cfg, vieja, "concreta", ["La anterior"], "texto")
    comprobar(nueva.titulo == "Un titular que afirma algo", f"devuelve la nueva ({nueva.titulo})")
    comprobar(nueva.pagina == 2, "conserva la página de origen aunque el modelo la deje en 0")
    comprobar(nueva.seccion == "Bloque original", "conserva su bloque")
    comprobar(nueva.sin_figura and nueva.figura == 12345,
              "y lo que se decidió a mano sobre su figura")

    # d) El esquema pide una sola diapositiva.
    esquema = ClienteFalso.ultimo.llamadas[-1]
    comprobar("diapositiva" in str(esquema), "la llamada usa el esquema de una sola diapositiva")

    # e) Desde la línea de órdenes, sobre un guion guardado.
    guion = app.Guion(titulo="T", diapositivas=[
        app.Diapositiva(tipo="contenido", titulo="Primera", pagina=1),
        app.Diapositiva(tipo="contenido", titulo="La que no convence", pagina=2),
    ])
    destino = SALIDAS / "para-rehacer.json"
    destino.unlink(missing_ok=True)
    app.guardar_guion(guion, destino, sobrescribir=True)
    ClienteFalso.libreto_global = [{"diapositiva": {
        "tipo": "contenido", "titulo": "La rehecha", "subtitulo": "",
        "puntos": [{"texto": "Mejor", "nivel": 0, "columna": 0}],
        "remate": "", "notas": "", "pagina": 2,
    }}]
    codigo = app.main([str(pdf), "--desde-guion", str(destino), "--rehacer", "2", "--matiz", "breve"])
    comprobar(codigo == 0, "«--rehacer 2» termina bien")
    vuelta = app.cargar_guion(destino)
    comprobar(vuelta.diapositivas[1].titulo == "La rehecha", f"y deja el guion corregido ({vuelta.diapositivas[1].titulo})")
    comprobar(vuelta.diapositivas[0].titulo == "Primera", "sin tocar las demás")
    comprobar(len(vuelta.diapositivas) == 2, "ni añadir ninguna")

    # f) Un número que no existe se explica, no revienta.
    try:
        app.main([str(pdf), "--desde-guion", str(destino), "--rehacer", "99"])
    except app.ErrorDeUso:
        comprobar(True, "una diapositiva que no existe se explica")
    else:
        comprobar(app.main([str(pdf), "--desde-guion", str(destino), "--rehacer", "99"]) == 1,
                  "una diapositiva que no existe se explica")


def prueba_estimacion() -> None:
    """Previsión de coste antes de convertir, sin llamar a la API."""
    print("\n6 octies) Previsión de coste")
    pdf = ENTRADAS / "apunte.pdf"
    info = app.analizar_pdf(pdf)

    # a) Lo básico cuadra: páginas, lotes y tokens crecen como deben.
    cfg = app.Config(pdf=pdf, modelo="claude-sonnet-5", paginas_por_lote=2, max_diapositivas=20)
    est = app.estimar_tokens(cfg, info, "texto")
    comprobar(est.paginas == info.paginas, f"cuenta todas las páginas ({est.paginas})")
    comprobar(est.lotes == 3, f"5 páginas de 2 en 2 son 3 lotes ({est.lotes})")
    comprobar(est.entrada > 0 and est.salida > 0, "da tokens de entrada y de salida")

    # b) El modo documento manda cada página también como imagen: cuesta más.
    doc = app.estimar_tokens(cfg, info, "documento")
    comprobar(doc.entrada > est.entrada * 2, f"«documento» cuesta mucho más ({doc.entrada} vs {est.entrada})")

    # c) Un rango de páginas reduce la previsión.
    cfg_rango = app.Config(pdf=pdf, modelo="claude-sonnet-5", paginas=(1, 2), paginas_por_lote=2)
    corta = app.estimar_tokens(cfg_rango, info, "texto")
    comprobar(corta.paginas == 2 and corta.entrada < est.entrada, "el rango de páginas la recorta")

    # d) El coste sale de la tabla de precios, y haiku es el más barato.
    caro = est.coste("claude-opus-5")
    barato = est.coste("claude-haiku-5-5")
    comprobar(caro is not None and barato is not None and caro > barato * 10,
              f"opus cuesta mucho más que haiku ({caro} vs {barato})")
    comprobar(est.coste("modelo-inventado") is None, "un modelo sin tarifa no inventa un precio")

    # e) Lo escrito se lee en español y es una horquilla, no una cifra exacta.
    escrito = est.escrito("claude-opus-5")
    comprobar("$" in escrito and "." not in escrito.split("$")[0],
              f"el coste va con coma decimal ({escrito})")
    comprobar("entre" in escrito or "hasta" in escrito or "menos" in escrito,
              f"se presenta como horquilla ({escrito})")
    resumen = est.resumen("claude-sonnet-5")
    comprobar("lote(s), modo" in resumen, f"el resumen conserva sus comas ({resumen})")

    # f) La comparación entre modelos viene ordenada de barato a caro.
    orden = [nombre for nombre, _ in app.comparar_modelos(est, "claude-sonnet-5")]
    comprobar(orden and orden[0] == "claude-haiku-5-5", f"el primero es el más barato ({orden[:2]})")
    costes = [c for _, c in app.comparar_modelos(est, "claude-sonnet-5")]
    comprobar(costes == sorted(costes), "y la lista va de menos a más")

    # g) Desde la línea de órdenes, --estimar no llama a la API.
    ClienteFalso.ultimo = None
    codigo = app.main([str(pdf), "--estimar"])
    comprobar(codigo == 0, "«--estimar» termina bien")
    comprobar(ClienteFalso.ultimo is None, "y no ha llamado a la API ni una vez")


def prueba_catalogo_figuras() -> None:
    """Catálogo de figuras, descartes y elección manual."""
    print("\n6 nonies) Galería de figuras: catálogo, descartes y elección")
    pdf = ENTRADAS / "figuras.pdf"

    # a) El catálogo recorre el PDF y avisa de por dónde va.
    pasos: list[tuple[int, int]] = []
    figuras = app.catalogo_de_figuras(pdf, progreso=lambda h, t: pasos.append((h, t)))
    comprobar(len(figuras) >= 3, f"encuentra las figuras del PDF de prueba ({len(figuras)})")
    comprobar(pasos and pasos[-1][0] == pasos[-1][1], f"el progreso llega al final ({pasos[-1] if pasos else None})")
    comprobar([f.pagina for f in figuras] == sorted(f.pagina for f in figuras),
              "vienen en orden de página")

    # b) Un rango de páginas lo limita.
    pocas = app.catalogo_de_figuras(pdf, paginas=(1, 1))
    comprobar(all(f.pagina == 1 for f in pocas), f"el rango se respeta ({[f.pagina for f in pocas]})")

    # c) Se puede abandonar a media búsqueda.
    try:
        app.catalogo_de_figuras(pdf, cancelado=lambda: True)
    except app.Cancelado:
        comprobar(True, "cancelar corta la búsqueda")
    else:
        comprobar(False, "cancelar corta la búsqueda")

    # d) Una figura descartada no se usa, y se usa la siguiente.
    primera = figuras[0]
    sola = app.imagen_de_pagina(pdf, primera.pagina)
    comprobar(sola == primera.datos, "sin descartes sale la mejor de la página")
    fuera = app.imagen_de_pagina(pdf, primera.pagina, excluidas={primera.huella})
    comprobar(fuera != primera.datos, "descartada no vuelve a salir")

    # e) La preferida se cuela por delante de la puntuación.
    de_la_pagina = app.figuras_de_pagina(pdf, primera.pagina)
    if len(de_la_pagina) > 1:
        segunda = de_la_pagina[1]
        elegida = app.imagen_de_pagina(pdf, primera.pagina, preferida=segunda.huella)
        comprobar(elegida == segunda.datos, "la elegida a mano gana a la puntuación")
    else:
        comprobar(app.misma_figura(primera.huella, primera.huella), "misma_figura reconoce la propia")

    # f) La elección viaja en el guion y la respeta el constructor.
    guion = app.Guion(titulo="Con figura elegida", diapositivas=[
        app.Diapositiva(tipo="contenido", titulo="Una", pagina=primera.pagina, figura=primera.huella),
        app.Diapositiva(tipo="contenido", titulo="Otra", pagina=primera.pagina, sin_figura=True),
    ])
    destino = SALIDAS / "guion-con-figura.json"
    app.guardar_guion(guion, destino)
    import json as _json
    crudo = _json.loads(destino.read_text())
    comprobar(crudo["diapositivas"][0].get("figura") == primera.huella, "la figura elegida se guarda")
    comprobar("figura" not in crudo["diapositivas"][1], "y no se guarda cuando no se ha elegido ninguna")
    vuelta = app.cargar_guion(destino)
    comprobar(vuelta.diapositivas[0].figura == primera.huella, "y se recupera al cargar")

    cfg = app.Config(pdf=pdf, figuras=True, plantilla=app.cargar_plantilla(""))
    constructor = app.ConstructorPptx(cfg)
    constructor.construir(vuelta)
    comprobar(constructor.figuras_puestas == 1, f"una figura puesta, la otra no ({constructor.figuras_puestas})")

    # g) Con todo descartado no se pone ninguna.
    cfg_fuera = app.Config(
        pdf=pdf, figuras=True, plantilla=app.cargar_plantilla(""),
        figuras_excluidas={f.huella for f in figuras},
    )
    constructor2 = app.ConstructorPptx(cfg_fuera)
    constructor2.construir(app.Guion(titulo="Sin nada", diapositivas=[
        app.Diapositiva(tipo="contenido", titulo="Una", pagina=f.pagina) for f in figuras
    ]))
    comprobar(constructor2.figuras_puestas == 0, "descartadas todas, no se pone ninguna")


def prueba_modelo_antiguo() -> None:
    print("\n7) Parámetros de muestreo según la generación del modelo")
    app.PARAMETROS_LEGADO["temperature"] = 0.4
    try:
        # Modelo 5.x: debe ignorar temperature.
        ejecutar(
            [str(ENTRADAS / "apunte.pdf"), "-o", str(SALIDAS / "moderno.pptx"), "--paginas-por-lote", "5"]
        )
        comprobar("temperature" not in ClienteFalso.ultimo.llamadas[0], "claude-sonnet-5 ignora temperature")

        # Modelo antiguo: debe enviarla.
        ejecutar(
            [
                str(ENTRADAS / "apunte.pdf"),
                "-o",
                str(SALIDAS / "antiguo.pptx"),
                "--modelo",
                "claude-3-5-sonnet-20241022",
                "--paginas-por-lote",
                "5",
            ]
        )
        comprobar(
            ClienteFalso.ultimo.llamadas[0].get("temperature") == 0.4,
            "claude-3-5-sonnet sí recibe temperature",
        )
    finally:
        app.PARAMETROS_LEGADO["temperature"] = None


def prueba_listar_modelos() -> None:
    print("\n8) --listar-modelos")
    codigo = ejecutar(["--listar-modelos"])
    comprobar(codigo == 0, "termina con código 0")


def prueba_plantillas() -> None:
    print("\n9) Plantillas")
    codigo = ejecutar(["--listar-plantillas"])
    comprobar(codigo == 0, "--listar-plantillas termina con código 0")

    salida = SALIDAS / "con_plantilla.pptx"
    salida.unlink(missing_ok=True)
    codigo = ejecutar(
        ["--desde-guion", str(SALIDAS / "guion.json"), "--plantilla", "umh-azul", "-o", str(salida)]
    )
    comprobar(codigo == 0, "umh-azul construye el .pptx")

    from pptx import Presentation

    prs, diapositivas = leer_pptx(salida)
    plano = " | ".join(" ".join(d["textos"]) for d in diapositivas)
    comprobar("BLOQUE 1: CONTROL Y AUTOMATIZACIÓN" in plano, "pone la etiqueta de sección en mayúsculas")
    comprobar("Sin realimentación no hay forma" in plano, "dibuja la banda de remate")
    comprobar(
        "Control y automatización de una célula textil · Automatización" in plano,
        "el pie usa {titulo} y {asignatura} de la plantilla",
    )

    # Fondo oscuro en portada y cierre, claro en el resto
    def fondo(slide) -> str:
        try:
            return str(slide.background.fill.fore_color.rgb)
        except Exception:
            return "?"

    fondos = [fondo(s) for s in prs.slides]
    comprobar(fondos[0] == "0B2545", f"portada oscura ({fondos[0]})")
    comprobar(fondos[-1] == "0B2545", f"cierre oscuro ({fondos[-1]})")
    comprobar(fondos[1] == "FFFFFF", f"las de contenido, claras ({fondos[1]})")

    # Tipografía y tamaños de la plantilla
    fuentes = {
        r.font.name
        for s in prs.slides
        for f in s.shapes
        if f.has_text_frame
        for p in f.text_frame.paragraphs
        for r in p.runs
    }
    comprobar(fuentes == {"Calibri"}, f"todo en Calibri ({fuentes})")

    # --color manda sobre la plantilla
    salida2 = SALIDAS / "con_color.pptx"
    salida2.unlink(missing_ok=True)
    ejecutar(
        [
            "--desde-guion", str(SALIDAS / "guion.json"),
            "--plantilla", "umh-azul", "--color", "7A1F3D", "-o", str(salida2),
        ]
    )
    prs2 = Presentation(str(salida2))
    comprobar(fondo(prs2.slides[0]) == "7A1F3D", "--color sustituye al color principal")

    # Plantilla inexistente y JSON inválido
    comprobar(
        ejecutar(["--desde-guion", str(SALIDAS / "guion.json"), "--plantilla", "no-existe"]) == 1,
        "plantilla inexistente → código 1",
    )
    rota = SALIDAS / "rota.json"
    rota.write_text("{ esto no es json", encoding="utf-8")
    comprobar(
        ejecutar(["--desde-guion", str(SALIDAS / "guion.json"), "--plantilla", str(rota)]) == 1,
        "plantilla con JSON roto → código 1",
    )
    mal_color = SALIDAS / "malcolor.json"
    mal_color.write_text('{"colores": {"principal": "azul"}}', encoding="utf-8")
    comprobar(
        ejecutar(["--desde-guion", str(SALIDAS / "guion.json"), "--plantilla", str(mal_color)]) == 1,
        "plantilla con un color inválido → código 1",
    )


def prueba_crear_plantilla() -> None:
    print("\n10) --crear-plantilla a partir de un .pptx")
    destino = SALIDAS / "plantillas"
    destino.mkdir(exist_ok=True)
    for viejo in destino.glob("*.json"):
        viejo.unlink()
    app.DIR_PLANTILLAS = destino  # las plantillas nuevas van aquí

    origen = SALIDAS / "con_plantilla.pptx"  # la construida con umh-azul
    codigo = ejecutar(["--crear-plantilla", str(origen), "--nombre-plantilla", "ida-y-vuelta"])
    comprobar(codigo == 0, "deduce la plantilla de un .pptx")

    ruta = destino / "ida-y-vuelta.json"
    comprobar(ruta.is_file(), "la escribe en la carpeta de plantillas")
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    comprobar(datos["colores"]["principal"] == "0B2545", f"recupera el principal ({datos['colores']['principal']})")
    comprobar(datos["colores"]["acento"] == "1F5FA8", f"recupera el acento ({datos['colores']['acento']})")
    comprobar(datos["tipografia"]["cuerpo"] == "Calibri", "recupera la tipografía")
    comprobar(datos["estilo"]["portada_oscura"] is True, "detecta la portada oscura")
    comprobar("{titulo}" in datos["pie"], f"generaliza el pie ({datos['pie']!r})")

    # Y la plantilla deducida vuelve a construir una presentación
    salida = SALIDAS / "ida_y_vuelta.pptx"
    salida.unlink(missing_ok=True)
    codigo = ejecutar(
        ["--desde-guion", str(SALIDAS / "guion.json"), "--plantilla", "ida-y-vuelta", "-o", str(salida)]
    )
    comprobar(codigo == 0 and salida.is_file(), "la plantilla deducida se puede usar")

    comprobar(
        ejecutar(["--crear-plantilla", str(SALIDAS / "guion.json")]) == 1,
        "--crear-plantilla con algo que no es .pptx → código 1",
    )
    app.DIR_PLANTILLAS = Path("/no/existe")  # se cae a la carpeta local del script
    comprobar(len(app.plantillas_disponibles()) >= 2, "sin carpeta externa usa plantillas/ del script")


def _respaldo_desenvuelto(funcion):
    """La función original de python-pptx, sin los parches de `instalar_respaldo_pptx`."""
    while getattr(funcion, "_respaldo_pptx", False):
        funcion = funcion.__wrapped__
    return funcion


def _reiniciar_respaldo() -> None:
    """Deja python-pptx como si nunca se hubiera instalado el respaldo."""
    import pptx.oxml as oxml
    import pptx.oxml.slide as oxml_slide
    import pptx.oxml.theme as oxml_tema

    real = _respaldo_desenvuelto(oxml.parse_from_template)
    for modulo in (oxml, oxml_slide, oxml_tema):
        modulo.parse_from_template = real


def prueba_fallos_ignorados_dejan_rastro() -> None:
    """Un `except Exception` que se traga un fallo deja el traceback en el registro de depuración."""
    import logging

    print("\n28) Los fallos que se ignoran dejan rastro en el registro de depuración")

    class PaginaRota:
        def extract_text(self):
            raise KeyError("/Contents")

    lector = SimpleNamespace(pages=[PaginaRota()])
    registros: list[logging.LogRecord] = []

    class Captura(logging.Handler):
        def emit(self, registro):
            registros.append(registro)

    log = logging.getLogger("pdf_a_pptx")
    captura = Captura(level=logging.DEBUG)
    nivel = log.level
    log.addHandler(captura)
    log.setLevel(logging.DEBUG)
    try:
        resultado = app.texto_de_pagina(lector, 0)
    finally:
        log.removeHandler(captura)
        log.setLevel(nivel)
    comprobar(resultado == "", "una página rota se da por vacía, sin abortar")
    con_traceback = [r for r in registros if r.exc_info and r.exc_info[0] is KeyError]
    comprobar(len(con_traceback) == 1, "pero el fallo queda en el registro de depuración con su traceback")

    # Ningún «except Exception» se queda mudo, ni en el motor ni en la app: o
    # registra, o relanza, o informa (print/warning), o devuelve el propio error.
    # Se leen todos los módulos del paquete (la fachada ya no tiene ninguno).
    import ast

    mudos = []
    carpeta_motor = Path(app.__file__).resolve().parent
    for fichero in sorted([*carpeta_motor.glob("*.py"), *carpeta_motor.parent.glob("*.py")]):
        fuente = fichero.read_text(encoding="utf-8")
        for nodo in ast.walk(ast.parse(fuente)):
            if isinstance(nodo, ast.ExceptHandler) and isinstance(nodo.type, ast.Name) and nodo.type.id == "Exception":
                texto = "\n".join(ast.get_source_segment(fuente, n) or "" for n in nodo.body)
                if not any(clave in texto for clave in ("log.", "logging", "raise", "print(", "exc", "exc_info", "handleError", "emit(")):
                    mudos.append(f"{fichero.name}:{nodo.lineno}")
    comprobar(not mudos, f"ningún «except Exception» del motor ni de la app se traga el fallo en silencio ({mudos})")


def prueba_figuras_vectoriales_en_svg() -> None:
    """Las figuras vectoriales, además, como SVG dentro del .pptx (con el PNG de alternativa)."""
    import re as _re
    import zipfile

    from lxml import etree
    from pptx import Presentation

    print("\n6 sexies) Figuras vectoriales como SVG")

    def montar(nombre: str, **opciones) -> tuple[Path, app.ConstructorPptx, app.Guion]:
        guion = app.Guion(titulo="Prueba de SVG", origen="apunte.pdf")
        guion.diapositivas = [
            app.Diapositiva(tipo="contenido", titulo=f"Página {pagina}", pagina=pagina,
                            puntos=[app.Punto("Un punto", 0)])
            for pagina in (1, 2)
        ]
        for d, recorte in zip(guion.diapositivas, opciones.pop("recortes", [(), ()]), strict=False):
            d.recorte = list(recorte)
        cfg = app.Config(pdf=ENTRADAS / "apunte.pdf", plantilla=app.Plantilla(), figuras=True,
                         indice=False, cierre=False, **opciones)
        constructor = app.ConstructorPptx(cfg)
        constructor.construir(guion)
        return constructor.guardar(SALIDAS / nombre), constructor, guion

    def contar(ruta: Path) -> tuple[int, int, list[str]]:
        with zipfile.ZipFile(ruta) as z:
            svgs = [n for n in z.namelist() if n.endswith(".svg")]
            imagenes = [n for n in z.namelist() if n.startswith("ppt/media/") and n.endswith(".png")]
            return len(svgs), len(imagenes), svgs

    app._SVG_DE_PNG.clear()
    ruta, constructor, _ = montar("sin-svg.pptx")
    n_svg, n_png, _ = contar(ruta)
    comprobar(n_svg == 0 and n_png >= 1, f"sin la opción no se mete ningún SVG ({n_svg} SVG, {n_png} PNG)")

    ruta, constructor, _ = montar("con-svg.pptx", figuras_vectoriales=True)
    n_svg2, n_png2, svgs = contar(ruta)
    comprobar(n_svg2 >= 1, f"con la opción, las figuras vectoriales llevan su SVG ({n_svg2})")
    comprobar(n_png2 == n_png, f"y el PNG de alternativa sigue ahí ({n_png2} = {n_png})")
    comprobar(constructor.figuras_svg == n_svg2, f"el recuento cuadra ({constructor.figuras_svg})")

    with zipfile.ZipFile(ruta) as z:
        tipos = z.read("[Content_Types].xml").decode()
        comprobar("image/svg+xml" in tipos, "[Content_Types].xml declara el tipo del SVG")
        tamano_max = 0
        for nombre in svgs:
            contenido = z.read(nombre)
            tamano_max = max(tamano_max, len(contenido))
            raiz = etree.fromstring(contenido)
            comprobar(raiz.tag.endswith("}svg") and raiz.get("viewBox") is not None,
                      f"{nombre} es un SVG válido con viewBox")
            comprobar(b"<text" not in contenido, f"{nombre} lleva el texto como trazos (sin <text>)")
        comprobar(tamano_max < 60_000, f"cada SVG pesa poco, no la página entera ({tamano_max} bytes)")

        # Cada diapositiva con SVG lo enlaza bien: svgBlip → relación → fichero.
        enlazados = 0
        for nombre in [n for n in z.namelist() if _re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]:
            xml = z.read(nombre).decode()
            if "svgBlip" not in xml:
                continue
            rels = z.read(nombre.replace("slides/", "slides/_rels/") + ".rels").decode()
            for rid in _re.findall(r'svgBlip[^>]*r:embed="(rId\d+)"', xml):
                destino = _re.search(rf'Id="{rid}"[^>]*Target="([^"]+)"', rels) or _re.search(
                    rf'Target="([^"]+)"[^>]*Id="{rid}"', rels)
                if destino and destino.group(1).endswith(".svg"):
                    enlazados += 1
            comprobar("{96DAC541-7B7A-43D3-8B79-37D633B846F1}" in xml, "con el uri de extensión que usa PowerPoint")
        comprobar(enlazados == n_svg2, f"cada svgBlip apunta a su fichero SVG ({enlazados})")

    presentacion = Presentation(str(ruta))
    comprobar(sum(1 for s in presentacion.slides for f in s.shapes if f.shape_type == 13) == n_png2,
              "python-pptx reabre el fichero y ve las mismas imágenes")

    # El SVG se ve igual que la figura: se renderiza con PyMuPDF y se compara con el PNG.
    import io as _io

    from PIL import Image, ImageChops

    app._SVG_DE_PNG.clear()
    png = app.imagen_de_pagina(ENTRADAS / "apunte.pdf", 1, vectorial=True)
    svg = app.svg_de_figura(png) if png else None
    comprobar(svg is not None, "imagen_de_pagina deja el SVG a mano cuando se pide")
    if png and svg:
        import pymupdf

        referencia = Image.open(_io.BytesIO(png)).convert("L")
        dibujo = pymupdf.open("svg", svg)[0]
        escala = referencia.width / dibujo.rect.width
        vista = Image.open(_io.BytesIO(dibujo.get_pixmap(matrix=pymupdf.Matrix(escala, escala),
                                                         alpha=False).tobytes("png"))).convert("L")
        vista = vista.resize(referencia.size)
        medio = sum(ImageChops.difference(referencia, vista).tobytes()) / (referencia.width * referencia.height)
        comprobar(medio < 12, f"el SVG se ve como el PNG (diferencia media {medio:.1f} de 255)")
    app._SVG_DE_PNG.clear()
    png = app.imagen_de_pagina(ENTRADAS / "apunte.pdf", 1)
    comprobar(png is not None and app.svg_de_figura(png) is None, "sin pedirlo no se genera SVG")
    png = app.imagen_de_pagina(ENTRADAS / "apunte.pdf", 1, recorte=(0.0, 0.0, 0.5, 0.5), vectorial=True)
    comprobar(png is not None and app.svg_de_figura(png) is None, "una figura recortada va solo como PNG")

    # Con hueco no hay figura, así que tampoco SVG.
    ruta, constructor, _ = montar("hueco-svg.pptx", figuras_vectoriales=True, figuras_hueco=True)
    comprobar(contar(ruta)[0] == 0, "con «hueco» no se mete ningún SVG")

    # Un PDF sin PyMuPDF disponible: sigue yendo como PNG, sin error.
    original = app._pymupdf
    app._pymupdf = lambda: None  # type: ignore[assignment]
    app._documentos.clear()
    try:
        app._SVG_DE_PNG.clear()
        ruta, constructor, _ = montar("sin-pymupdf.pptx", figuras_vectoriales=True)
        comprobar(contar(ruta)[0] == 0 and constructor.figuras_svg == 0, "sin PyMuPDF no hay SVG ni fallo")
    finally:
        app._pymupdf = original  # type: ignore[assignment]
        app._documentos.clear()
    app._lectores.clear()

    # Por la línea de órdenes: --figuras-vectoriales implica --figuras.
    salida = SALIDAS / "cli-svg.pptx"
    salida.unlink(missing_ok=True)
    # Sin diapositivas de sección: la primera de cada página se queda la figura y la
    # sección no la dibuja.
    libreto = []
    for n, rango in ((1, (1, 2)), (3, (3, 4)), (5, None)):
        bloque = lote(n, rango)
        bloque["diapositivas"] = [d for d in bloque["diapositivas"] if d["tipo"] != "seccion"]
        libreto.append(bloque)
    codigo = ejecutar([str(ENTRADAS / "apunte.pdf"), "-o", str(salida), "--figuras-vectoriales"],
                      libreto=libreto)
    comprobar(codigo == 0 and salida.exists() and contar(salida)[0] >= 1,
              "la opción --figuras-vectoriales funciona de punta a punta")


def prueba_notas_que_fallan() -> None:
    """Si las notas del ponente no se pueden escribir, no se pierde el .pptx."""
    print("\n6 novodecies) Notas del ponente que no se pueden escribir")
    from pptx import Presentation
    from pptx.slide import Slide

    guion = app.Guion(titulo="Con notas", origen="apunte.pdf")
    guion.diapositivas = [
        app.Diapositiva(titulo="Una", puntos=[app.Punto(texto="Algo")], notas="Decir esto"),
        app.Diapositiva(titulo="Otra", puntos=[app.Punto(texto="Más")], notas="Y esto"),
    ]

    # a) En condiciones normales las notas se escriben.
    cfg = app.Config(plantilla=app.Plantilla(), notas=True, indice=False, cierre=False)
    constructor = app.ConstructorPptx(cfg)
    constructor.construir(guion)
    salida = constructor.guardar(SALIDAS / "con-notas.pptx")
    comprobar(not constructor.sin_notas, "con la plantilla en su sitio, no avisa")
    leida = Presentation(str(salida))
    textos = [s.notes_slide.notes_text_frame.text for s in leida.slides]
    comprobar("Decir esto" in textos, f"y las notas están ahí ({textos})")

    # b) Sin la plantilla de python-pptx, la presentación se monta igual.
    #    Antes se perdía entera, con las llamadas a la API ya pagadas.
    original = Slide.notes_slide

    def revienta(self):
        raise FileNotFoundError(2, "No such file or directory", "notesMaster.xml")

    try:
        Slide.notes_slide = property(revienta)
        cfg2 = app.Config(plantilla=app.Plantilla(), notas=True, indice=False, cierre=False)
        roto = app.ConstructorPptx(cfg2)
        roto.construir(guion)
        salida2 = roto.guardar(SALIDAS / "sin-notas.pptx")
    finally:
        Slide.notes_slide = original

    comprobar(salida2.is_file(), "la presentación se escribe igual")
    comprobar(roto.sin_notas, "y queda constancia de que va sin notas")
    sin = Presentation(str(salida2))
    comprobar(len(sin.slides) == len(leida.slides),
              f"con todas sus diapositivas ({len(sin.slides)})")

    # c) El aviso previo: se da antes de gastar, y solo si se piden notas.
    comprobar(app.aviso_notas(app.Config(notas=False)) == "", "sin notas, no avisa de nada")
    comprobar(app.aviso_notas(app.Config(notas=True)) == "",
              "con la plantilla instalada, tampoco")

    # d) El caso de la app empaquetada: las plantillas de python-pptx están,
    #    pero NO donde python-pptx las busca. Se finge moviéndolas a otra
    #    carpeta y haciendo creer al módulo que vive en un sitio que no existe.
    import shutil as _shutil

    import pptx
    import pptx.oxml as _oxml
    import pptx.oxml.slide as _oxml_slide  # noqa: F401 - hay que importarlos para que existan
    import pptx.oxml.theme as _oxml_tema  # noqa: F401

    verdadero_file = pptx.__file__
    verdadero_oxml_file = _oxml.__file__
    _reiniciar_respaldo()
    # Ruta rota como en PyInstaller: la que cuenta es la de `pptx.oxml`, que es
    # donde `parse_from_template` calcula `<__file__>/../templates`.
    rota_pptx = str(Path(verdadero_file).parent.parent / "no-existe" / "__init__.py")
    rota_oxml = str(Path(verdadero_file).parent.parent / "no-existe" / "oxml" / "__init__.py")
    habia_meipass = hasattr(sys, "_MEIPASS")
    copia = SALIDAS / "pptx-empaquetado"
    if copia.exists():
        _shutil.rmtree(copia)
    _shutil.copytree(Path(verdadero_file).resolve().parent / "templates",
                     copia / "pptx" / "templates")
    try:
        pptx.__file__ = rota_pptx
        _oxml.__file__ = rota_oxml
        sys._MEIPASS = str(copia)
        comprobar(app._carpeta_de_plantillas_pptx() is not None,
                  "las encuentra donde las deja el empaquetador")
        comprobar(app.instalar_respaldo_pptx(), "y se da cuenta de que hay que parchear")
        comprobar(app.aviso_notas(app.Config(notas=True)) == "",
                  "así que tampoco avisa: las notas van a salir")

        cfg3 = app.Config(plantilla=app.Plantilla(), notas=True, indice=False, cierre=False)
        empaquetado = app.ConstructorPptx(cfg3)
        empaquetado.construir(guion)
        salida3 = empaquetado.guardar(SALIDAS / "notas-empaquetado.pptx")
        comprobar(not empaquetado.sin_notas, "la presentación se monta CON notas")
        textos3 = [s.notes_slide.notes_text_frame.text for s in Presentation(str(salida3)).slides]
        comprobar("Decir esto" in textos3, f"y las notas están ahí ({textos3})")
    finally:
        pptx.__file__ = verdadero_file
        _oxml.__file__ = verdadero_oxml_file
        _reiniciar_respaldo()
        if not habia_meipass:
            del sys._MEIPASS

    # e) Nuestra copia de respaldo basta ella sola: es el único sitio que no
    #    depende de dónde ponga las cosas el empaquetador.
    comprobar((app.DIR_PLANTILLAS_PPTX / "notesMaster.xml").is_file(),
              f"la copia de respaldo está en el repositorio ({app.DIR_PLANTILLAS_PPTX.name})")
    try:
        pptx.__file__ = rota_pptx
        _oxml.__file__ = rota_oxml
        comprobar(app._carpeta_de_plantillas_pptx() == app.DIR_PLANTILLAS_PPTX,
                  "y se usa cuando las de python-pptx no aparecen")
        comprobar(app.instalar_respaldo_pptx(), "parcheando a partir de ella")
        cfg4 = app.Config(plantilla=app.Plantilla(), notas=True, indice=False, cierre=False)
        respaldo = app.ConstructorPptx(cfg4)
        respaldo.construir(guion)
        salida4 = respaldo.guardar(SALIDAS / "notas-respaldo.pptx")
        comprobar(not respaldo.sin_notas, "la presentación sale CON notas solo con el respaldo")
        textos4 = [s.notes_slide.notes_text_frame.text for s in Presentation(str(salida4)).slides]
        comprobar("Y esto" in textos4, f"y son las que tocan ({textos4})")
    finally:
        pptx.__file__ = verdadero_file
        _oxml.__file__ = verdadero_oxml_file
        _reiniciar_respaldo()

    # f) Lo último que queda si falla todo lo demás: las plantillas incrustadas
    #    en el propio código. Un empaquetador puede perder datos, pero no
    #    código, porque entonces la app ni arrancaría.
    respaldo_real = app.DIR_PLANTILLAS_PPTX
    incrustadas = app._plantillas_incrustadas()
    comprobar(sorted(incrustadas) == ["notes", "notesMaster", "theme"],
              f"las tres plantillas van dentro del código ({sorted(incrustadas)})")
    for nombre, contenido in incrustadas.items():
        original = (respaldo_real / f"{nombre}.xml").read_bytes()
        comprobar(contenido == original,
                  f"{nombre}.xml incrustado dice lo mismo que el original")

    try:
        pptx.__file__ = rota_pptx
        _oxml.__file__ = rota_oxml
        app.DIR_PLANTILLAS_PPTX = SALIDAS / "tampoco-existe"
        comprobar(app._carpeta_de_plantillas_pptx() is None, "sin ninguna carpeta a mano")
        comprobar(app.instalar_respaldo_pptx(), "aun así parchea, con el código")
        comprobar(app.aviso_notas(app.Config(notas=True)) == "", "y no hay nada que avisar")
        cfg5 = app.Config(plantilla=app.Plantilla(), notas=True, indice=False, cierre=False)
        solo_codigo = app.ConstructorPptx(cfg5)
        solo_codigo.construir(guion)
        salida5 = solo_codigo.guardar(SALIDAS / "notas-incrustadas.pptx")
        comprobar(not solo_codigo.sin_notas, "la presentación sale CON notas solo con el código")
        textos5 = [s.notes_slide.notes_text_frame.text for s in Presentation(str(salida5)).slides]
        comprobar("Decir esto" in textos5, f"y son las que tocan ({textos5})")
    finally:
        app.DIR_PLANTILLAS_PPTX = respaldo_real
        pptx.__file__ = verdadero_file
        _oxml.__file__ = verdadero_oxml_file
        _reiniciar_respaldo()

    # g) Si no están en ninguna parte —ni la copia—, avisa antes de gastar, y
    #    dice dónde ha mirado para que se pueda arreglar.
    sin_incrustadas = lambda: {}
    incrustadas_reales = app._plantillas_incrustadas
    try:
        pptx.__file__ = rota_pptx
        _oxml.__file__ = rota_oxml
        app.DIR_PLANTILLAS_PPTX = SALIDAS / "tampoco-existe"
        app._plantillas_incrustadas = sin_incrustadas
        aviso = app.aviso_notas(app.Config(notas=True))
        comprobar("notesMaster.xml" in aviso, f"sin plantillas en ningún sitio, avisa ({aviso[:40]})")
        comprobar("SIN notas" in aviso, "y dice qué va a pasar")
        comprobar("He mirado en" in aviso and "tampoco-existe" in aviso,
                  "enseñando dónde ha buscado")
    finally:
        app._plantillas_incrustadas = incrustadas_reales
        app.DIR_PLANTILLAS_PPTX = respaldo_real
        pptx.__file__ = verdadero_file
        _oxml.__file__ = verdadero_oxml_file
        _reiniciar_respaldo()

    # h) El nombre corto de una clave, para la barra de estado.
    llavero = app.ClaveApi("llavero: ANTHROPIC_API_KEY_ARP", "sk-ant-0000hgAA", "el llavero de macOS")
    comprobar(llavero.etiqueta == "ANTHROPIC_API_KEY_ARP", f"quita el prefijo ({llavero.etiqueta})")
    entorno = app.ClaveApi("ANTHROPIC_API_KEY", "sk-ant-1111", "el entorno")
    comprobar(entorno.etiqueta == "ANTHROPIC_API_KEY", "y deja en paz a las del entorno")
    comprobar(llavero.pista == "…hgAA", f"la pista sigue siendo los cuatro últimos ({llavero.pista})")


def prueba_carpeta_de_salidas() -> None:
    print("\n11) Carpeta de salidas")
    carpeta = SALIDAS / "salidas_pptx"
    app.DIR_SALIDAS = carpeta
    for viejo in carpeta.glob("*.pptx") if carpeta.is_dir() else []:
        viejo.unlink()

    # Nombre suelto → carpeta de salidas
    codigo = ejecutar(["--desde-guion", str(SALIDAS / "guion.json"), "-o", "suelta.pptx"])
    comprobar(codigo == 0 and (carpeta / "suelta.pptx").is_file(), "un nombre suelto va a DIR_SALIDAS")

    # Ruta con carpeta → se respeta
    propia = SALIDAS / "propia.pptx"
    propia.unlink(missing_ok=True)
    ejecutar(["--desde-guion", str(SALIDAS / "guion.json"), "-o", str(propia)])
    comprobar(propia.is_file(), "una ruta con carpeta se respeta")

    # Sin -o, también va a la carpeta de salidas
    ejecutar(["--desde-guion", str(SALIDAS / "guion.json")])
    comprobar((carpeta / "guion.pptx").is_file(), "sin -o también va a DIR_SALIDAS")

    # Si no se puede crear, cae junto al origen
    app.DIR_SALIDAS = Path("/proc/no-se-puede-crear")
    ejecutar(["--desde-guion", str(SALIDAS / "guion.json"), "-o", "respaldo.pptx"])
    comprobar((SALIDAS / "respaldo.pptx").is_file(), "si DIR_SALIDAS falla, escribe junto al origen")
    app.DIR_SALIDAS = carpeta



def prueba_esquemas_de_la_api() -> None:
    print("\n24) Esquemas de salida estructurada: nada que la API rechace")
    prohibidas = {"minimum", "maximum", "minItems", "maxItems", "minLength",
                  "maxLength", "pattern", "uniqueItems", "exclusiveMinimum",
                  "exclusiveMaximum", "multipleOf"}

    def claves(nodo) -> set[str]:
        if isinstance(nodo, dict):
            return set(nodo) | {k for v in nodo.values() for k in claves(v)}
        if isinstance(nodo, list):
            return {k for v in nodo for k in claves(v)}
        return set()

    esquemas = {n: v for n, v in vars(app).items()
                if n.startswith("ESQUEMA_") and isinstance(v, dict)}
    comprobar(len(esquemas) >= 3, f"se revisan los esquemas ({sorted(esquemas)})")
    for nombre, esquema in sorted(esquemas.items()):
        malas = claves(esquema) & prohibidas
        comprobar(not malas, f"{nombre} no usa palabras no admitidas ({sorted(malas)})")

    cruda = [{"enunciado": "¿Qué?", "opciones": ["a", "b", "c", "d", "e", "f"],
              "correcta": 9, "porque": "x", "bloque": "B", "pagina": -3}]
    p = app.convertir_preguntas(cruda)[0]
    comprobar(len(p.opciones) == 4, "más de cuatro opciones: se queda con cuatro")
    comprobar(p.correcta == 0, "una «correcta» fuera de rango se corrige")
    comprobar(p.pagina == 0, "y una página negativa pasa a 0")



def prueba_idioma_de_las_notas() -> None:
    print("\n25) Idioma de los textos y de las notas del ponente")
    import zipfile

    from pptx import Presentation

    # a) Del nombre que escribe el usuario a la etiqueta de PowerPoint.
    casos = {
        "Español": "es-ES", "español": "es-ES", "Inglés": "en-US", "English": "en-US",
        "Francés": "fr-FR", "Deutsch": "de-DE", "Català": "ca-ES", "Valencià": "ca-ES-valencia",
        "Euskera": "eu-ES", "日本語": "ja-JP", "русский": "ru-RU", "العربية": "ar-SA",
        "pt-BR": "pt-BR", "fr": "fr-FR", "es_MX": "es-MX",
        "Español (México)": "es-MX", "English UK": "en-GB", "Chino tradicional": "zh-TW",
        "Klingon": "", "": "",
    }
    for texto, esperado in casos.items():
        obtenido = app.etiqueta_de_idioma(texto)
        comprobar(obtenido == esperado, f"«{texto}» → «{obtenido}» (esperado «{esperado}»)")

    guion = app.Guion(titulo="Notas con idioma", origen="apunte.pdf")
    guion.diapositivas = [
        app.Diapositiva(titulo="Una", puntos=[app.Punto(texto="Algo")], notas="Decir esto\nY lo otro"),
        app.Diapositiva(titulo="Otra", puntos=[app.Punto(texto="Más")], notas="Y esto"),
    ]

    def construir(idioma: str, nombre: str):
        cfg = app.Config(plantilla=app.Plantilla(), notas=True, idioma=idioma,
                         indice=False, cierre=False)
        c = app.ConstructorPptx(cfg)
        c.construir(guion)
        return c.guardar(SALIDAS / nombre)

    def langs(ruta, parte_regex: str) -> set[str]:
        with zipfile.ZipFile(ruta) as z:
            xml = "".join(z.read(n).decode("utf-8") for n in z.namelist()
                          if re.search(parte_regex, n))
        return set(re.findall(r'lang="([^"]+)"', xml))

    def tramos_sin_idioma(ruta, parte_regex: str) -> int:
        with zipfile.ZipFile(ruta) as z:
            xml = "".join(z.read(n).decode("utf-8") for n in z.namelist()
                          if re.search(parte_regex, n))
        # <a:r> cuyo primer hijo no es un rPr con lang
        return len(re.findall(r"<a:r>(?!<a:rPr[^>]*lang=)", xml))

    # b) Español y, por lo menos, otros dos idiomas, de punta a punta.
    for idioma, etiqueta in (("Español", "es-ES"), ("Francés", "fr-FR"),
                             ("Japonés", "ja-JP"), ("English UK", "en-GB")):
        ruta = construir(idioma, f"idioma-{etiqueta}.pptx")
        notas = langs(ruta, r"ppt/notesSlides/notesSlide\d+\.xml$")
        comprobar(notas == {etiqueta}, f"{idioma}: las notas llevan solo «{etiqueta}» ({notas})")
        comprobar(tramos_sin_idioma(ruta, r"ppt/notesSlides/") == 0,
                  f"{idioma}: ningún tramo de notas sin idioma")
        diap = langs(ruta, r"ppt/slides/slide\d+\.xml$")
        comprobar(diap == {etiqueta}, f"{idioma}: las diapositivas también ({diap})")
        comprobar(tramos_sin_idioma(ruta, r"ppt/slides/slide") == 0,
                  f"{idioma}: ningún tramo de diapositiva sin idioma")
        maestro = langs(ruta, r"ppt/notesMasters/")
        comprobar(maestro == {etiqueta}, f"{idioma}: el patrón de notas ya no dice en-US ({maestro})")
        leida = Presentation(str(ruta))
        comprobar(leida.core_properties.language == etiqueta,
                  f"{idioma}: dc:language = {leida.core_properties.language}")
        textos = [s.notes_slide.notes_text_frame.text for s in leida.slides]
        comprobar(textos[-2:] == ["Decir esto\nY lo otro", "Y esto"],
                  f"{idioma}: el texto de las notas no cambia ({textos})")
        comprobar("en-US" not in langs(ruta, r"ppt/(slides|notesSlides|notesMasters)/"),
                  f"{idioma}: no queda «en-US» en diapositivas ni notas")

    # c) Un idioma desconocido: avisa y no inventa una etiqueta.
    class Recogedor(__import__("logging").Handler):
        def __init__(self):
            super().__init__()
            self.lineas: list[str] = []

        def emit(self, registro):
            self.lineas.append(registro.getMessage())

    rec = Recogedor()
    app.log.addHandler(rec)
    try:
        ruta = construir("Klingon", "idioma-desconocido.pptx")
    finally:
        app.log.removeHandler(rec)
    comprobar(any("No reconozco el idioma" in l for l in rec.lineas),
              "con un idioma desconocido, avisa")
    comprobar(not langs(ruta, r"ppt/notesSlides/notesSlide\d+\.xml$"),
              "y no etiqueta las notas con uno equivocado")
    comprobar(ruta.is_file(), "pero la presentación se escribe")

    # d) Sin notas: no se crea el patrón de notas solo para etiquetarlo.
    cfg = app.Config(plantilla=app.Plantilla(), notas=False, idioma="Español",
                     indice=False, cierre=False)
    c = app.ConstructorPptx(cfg)
    c.construir(guion)
    ruta = c.guardar(SALIDAS / "idioma-sin-notas.pptx")
    with zipfile.ZipFile(ruta) as z:
        comprobar(not any("notesMaster" in n or "notesSlide" in n for n in z.namelist()),
                  "sin notas, no aparece ni el patrón de notas ni vistas de notas")
    comprobar(Presentation(str(ruta)).core_properties.language == "es-ES",
              "y aun así el documento queda como es-ES")



def prueba_notas_en_app_de_pyinstaller() -> None:
    """
    El fallo real de la app empaquetada (Python 3.15, PyInstaller).

    Allí el código de `pptx.oxml` va dentro del archivo comprimido: su
    `__file__` es una ruta que NO existe en disco. python-pptx abre
    `<__file__>/../templates/notesMaster.xml`, y el sistema falla al pasar por la
    carpeta `oxml/` inexistente aunque `pptx/templates/notesMaster.xml` esté
    perfectamente en su sitio. Por eso el parche que se saltaba el caso «las
    plantillas existen» nunca llegaba a instalarse.
    """
    print("\n26) Notas con la ruta de python-pptx rota, como en PyInstaller")
    import pptx.oxml as oxml
    import pptx.oxml.slide as oxml_slide
    import pptx.oxml.theme as oxml_tema
    from pptx import Presentation

    originales = {m: m.parse_from_template for m in (oxml, oxml_slide, oxml_tema)}
    file_original = oxml.__file__
    _reiniciar_respaldo()  # como en un arranque limpio de la app
    reales = {m: m.parse_from_template for m in (oxml, oxml_slide, oxml_tema)}
    guion = app.Guion(titulo="PyInstaller", origen="apunte.pdf")
    guion.diapositivas = [
        app.Diapositiva(titulo="Una", puntos=[app.Punto(texto="Algo")], notas="Decir esto"),
    ]
    try:
        # El módulo cree vivir en una carpeta que no existe en disco.
        oxml.__file__ = "/Applications/PDF2PPTXMulti.app/Contents/Frameworks/pptx/oxml/__init__.pyc"
        propia = Path(__import__("pptx").__file__).resolve().parent / "templates"
        comprobar((propia / "notesMaster.xml").is_file(),
                  "las plantillas SÍ están donde python-pptx las deja (el caso que el atajo ignoraba)")
        try:
            reales[oxml]("notesMaster")
            falla = False
        except OSError:
            falla = True
        comprobar(falla, "y aun así python-pptx, solo, no las encuentra (reproduce el fallo)")

        cfg = app.Config(plantilla=app.Plantilla(), notas=True, indice=False, cierre=False)
        comprobar(app.aviso_notas(cfg) == "", "el aviso previo no protesta: va a poder")
        c = app.ConstructorPptx(cfg)
        c.construir(guion)
        salida = c.guardar(SALIDAS / "pyinstaller.pptx")
        comprobar(not c.sin_notas, "la presentación se monta CON notas")
        textos = [s.notes_slide.notes_text_frame.text for s in Presentation(str(salida)).slides]
        comprobar("Decir esto" in textos, f"y las notas están ahí ({textos})")

        # Instalarlo dos veces no apila parches.
        app.instalar_respaldo_pptx()
        app.instalar_respaldo_pptx()
        parche = oxml_slide.parse_from_template
        envuelto = getattr(parche, "__wrapped__", None)
        comprobar(getattr(envuelto, "_respaldo_pptx", False) is False,
                  "instalarlo varias veces no envuelve el parche dentro de otro parche")
    finally:
        oxml.__file__ = file_original
        for modulo, funcion in originales.items():
            modulo.parse_from_template = funcion



def prueba_scripts_de_construccion() -> None:
    """
    Los .sh de la app, a prueba de bash 3.2 (el de macOS).

    En ese bash, `"$VAR…"` o `"«$VAR»"` pegan el carácter no ASCII al nombre de
    la variable («DMG…: unbound variable») y el script se cae a mitad. En
    bash 5 no pasa, así que solo una revisión estática lo detecta.
    """
    import subprocess

    print("\n27) Scripts de construcción: variables seguidas de texto no ASCII")
    carpeta = PROYECTO.parent / "app-macos"
    scripts = sorted(carpeta.glob("*.sh"))
    comprobar({p.name for p in scripts} >= {"construir_app.sh", "crear_dmg.sh", "ejecutar.sh"},
              f"se revisan los scripts ({[p.name for p in scripts]})")
    linux = carpeta.parent / "app-linux"
    nuevos = sorted(linux.glob("*.sh"))
    comprobar({p.name for p in nuevos} >= {"construir_app.sh", "crear_deb.sh", "instalar.sh"},
              f"y los de Linux ({[p.name for p in nuevos]})")
    scripts += nuevos
    patron = re.compile(r"\$[A-Za-z_][A-Za-z0-9_]*(?=[^\x00-\x7F])")
    for ruta in scripts:
        malas = [
            f"línea {n}: {linea.strip()[:60]}"
            for n, linea in enumerate(ruta.read_text(encoding="utf-8").splitlines(), 1)
            if patron.search(linea)
        ]
        comprobar(not malas, f"{ruta.name}: sin «$VAR» pegado a un carácter no ASCII ({malas})")
        sintaxis = subprocess.run(["bash", "-n", str(ruta)], capture_output=True, text=True)
        comprobar(sintaxis.returncode == 0, f"{ruta.name}: la sintaxis es válida ({sintaxis.stderr.strip()})")


def prueba_desde_pptx() -> None:
    """PDF que viene de un PowerPoint: una diapositiva por página, sin API."""
    print("\n33) PDF que viene de un PowerPoint")
    from pptx import Presentation

    destino = SALIDAS / "copia.pptx"
    destino.unlink(missing_ok=True)
    cfg = app.Config(pdf=ENTRADAS / "codigo.pdf", salida=destino)
    hecho = app.convertir_desde_pptx(cfg)
    diapositivas = list(Presentation(str(hecho.salida)).slides)
    comprobar(hecho.diapositivas == len(diapositivas) == 3, "una diapositiva por página")
    textos = ["\n".join(f.text_frame.text for f in d.shapes if f.has_text_frame) for d in diapositivas]
    comprobar("La función acumula el error y satura la integral:" in textos[0], "el texto se conserva")
    comprobar("            integral = 10  # anti-windup" in textos[0], "el código, con su sangría")
    titulo = diapositivas[0].shapes.title
    comprobar(titulo is not None and titulo.text_frame.text == "1. Control PID en Python",
              "el título va como título")
    tablas = [f.table for f in diapositivas[2].shapes if f.has_table]
    comprobar(len(tablas) == 1 and tablas[0].cell(3, 1).text == "1,2 T/L", "la tabla sigue siendo tabla")
    una = app.convertir_desde_pptx(app.Config(pdf=ENTRADAS / "figuras.pdf", salida=destino, paginas=(2, 2)))
    comprobar(una.diapositivas == 1 and una.imagenes >= 1, "las imágenes pasan y se respeta el rango")
    comprobar(una.salida != hecho.salida, "sin sobrescribir")
    codigo = ejecutar([str(ENTRADAS / "apunte.pdf"), "--desde-pptx", "-o", str(SALIDAS / "copia-cli.pptx")])
    comprobar(codigo == 0, "y --desde-pptx funciona en la línea de órdenes")


def prueba_planificar() -> None:
    """Una llamada previa reparte el contenido y cada lote recibe su parte."""
    print("\n34) Planificar antes de redactar")
    argv = [str(ENTRADAS / "apunte.pdf"), "-o", str(SALIDAS / "plan.pptx"), "--planificar",
            "--paginas-por-lote", "2", "--sin-cache", "--sin-historial", "--sin-repesca"]
    comprobar(ejecutar(argv) == 0, "convierte con plan")
    llamadas = ClienteFalso.ultimo.llamadas
    esquemas = [ll["output_config"]["format"]["schema"]["properties"] for ll in llamadas]
    comprobar("plan" in esquemas[0] and sum("plan" in e for e in esquemas) == 1, "primero, y una vez, el plan")
    primero = json.dumps(llamadas[1]["messages"], ensure_ascii=False)
    comprobar("Idea del plan: la figura 1" in primero and "Ya cubierto en otras partes" in primero,
              "el lote recibe lo suyo y lo que cubren otros")
    comprobar(ejecutar([a for a in argv if a != "--planificar"]) == 0
              and "PLAN DE LA" not in json.dumps(ClienteFalso.ultimo.llamadas[0]["messages"], ensure_ascii=False),
              "sin la opción, nada cambia")
    comprobar(ejecutar(argv, libreto=["rechazo"]) == 0, "si el plan falla, se redacta sin él")
    espera, app.ESPERA_LOTE = app.ESPERA_LOTE, 0.0
    try:
        cliente = ClienteFalso()
        cfg = app.Config(planificar=True, modo_lote=True, cache=False, historial=False, paginas_por_lote=2)
        app.generar_guiones_por_lotes(cliente, cfg, [ENTRADAS / "apunte.pdf"])
    finally:
        app.ESPERA_LOTE = espera
    comprobar(len(cliente.envios[0]) == 1 and "Idea del plan" in json.dumps(cliente.envios[1], ensure_ascii=False),
              "en modo lote va una ronda previa para el plan")

    info = app.analizar_pdf(ENTRADAS / "apunte.pdf")
    sin = app.estimar_tokens(app.Config(), info, "texto")
    con = app.estimar_tokens(app.Config(planificar=True), info, "texto")
    comprobar(con.entrada > sin.entrada and con.salida > sin.salida, "la previsión cuenta el plan")


def prueba_codigo_y_tablas() -> None:
    """Código y tablas del PDF: detectar, cotejar, repartir y escribir."""
    print("\n32) Código, tablas y reparto del contenido")
    pdf = ENTRADAS / "codigo.pdf"
    primera = app.extractos_de_pagina(pdf, 1)
    comprobar([e.lenguaje for e in primera] == ["python"], "detecta el listado de Python")
    comprobar("            integral = 10  # anti-windup" in primera[0].codigo, "con su sangría")
    comprobar([e.lenguaje for e in app.extractos_de_pagina(pdf, 2)] == ["c", "matlab"], "y C y MATLAB")
    tabla = app.extractos_de_pagina(pdf, 3)
    comprobar(len(tabla) == 1 and tabla[0].filas[3] == ["PID", "1,2 T/L", "2L", "0,5 L"], "lee la tabla")
    comprobar(not app.extractos_de_pagina(ENTRADAS / "apunte.pdf", 1), "un texto normal no es código ni tabla")
    comprobar("def control_pid" in app.resumen_de_extractos(pdf, 1, 3, None), "y se le pasa al modelo")

    cfg = app.Config(pdf=pdf, plantilla=app.cargar_plantilla(""))
    sin_sangria = "\n".join(x.strip() for x in primera[0].codigo.splitlines() if x)
    diapos = app.convertir_diapositivas(
        [{"tipo": "contenido", "titulo": "PID", "pagina": 1, "codigo": sin_sangria,
          "lenguaje": "python", "puntos": [], "tabla": []}]
    )
    app.ajustar_a_origen(diapos, cfg)
    comprobar("        integral += e" in diapos[0].codigo, "el código sin sangría recupera la del PDF")
    diapos.append(app.Diapositiva(titulo="Final", pagina=3, puntos=[app.Punto("a"), app.Punto("b")]))
    puestas = app.anadir_lo_que_falta(diapos, cfg, [(1, 3)])
    comprobar(puestas == 3, f"lo que el modelo omite se añade ({puestas})")
    comprobar(app.anadir_lo_que_falta(diapos, cfg, [(1, 3)]) == 0, "y no se repite")

    # Cajas con sombra (organigrama): PyMuPDF < 2 las da como tablas de un solo texto.
    def falsa(filas):
        return SimpleNamespace(bbox=(0, 0, 100, 40), rows=[], extract=lambda: filas)

    sombra = falsa([[None, "Orígenes"], ["Orígenes", "Orígenes"]])
    buena = falsa([["A", "B"], ["0", "0"], ["0", "1"]])
    pagina = SimpleNamespace(find_tables=lambda: SimpleNamespace(tables=[sombra, buena]))
    halladas = app._tablas(pagina, 1, [])
    comprobar([e.filas[0] for e in halladas] == [["A", "B"]], "una caja con sombra no es una tabla")
    base = [app.Diapositiva(titulo="Resumen (tabla)", pagina=3)]
    app.anadir_lo_que_falta(base, cfg, [(3, 3)])
    comprobar(base[-1].titulo == "Resumen (tabla)", f"«(tabla)» no se acumula en el título ({base[-1].titulo})")

    # Dos tablas con muchas celdas comunes y ninguna fila igual (rangos públicos y privados).
    publica = [["Clase", "Máscara", "Comienzo"], ["A", "255.0.0.0", "0.0.0.0"], ["B", "255.255.0.0", "128.0.0.0"]]
    privada = [["Clase", "Máscara", "Comienzo"], ["A", "255.0.0.0", "10.0.0.0"], ["B", "255.255.0.0", "172.16.0.0"]]
    puesta = [app.Diapositiva(titulo="Rangos", tabla=[f[:] for f in publica])]
    comprobar(app._tabla_ya_puesta(publica, puesta), "una tabla que ya está no se repite")
    comprobar(
        not app._tabla_ya_puesta([f + [f"x{i}"] for i, f in enumerate(privada)], puesta),
        "dos tablas parecidas no se confunden",
    )

    # Dos diapositivas de una misma página: las figuras, de arriba abajo.
    def figura(y, puntuacion):
        return app.Figura(1, b"", 1, 1, "mixta", puntuacion, 0, caja=(0, y, 10, y + 5))

    por_puntos = [figura(600, 30.1), figura(290, 29.8), figura(400, 7.0)]
    comprobar(
        [f.caja[1] for f in app.ordenar_para_repartir(por_puntos, 2)] == [290, 600, 400],
        "las figuras repartidas siguen el orden de la página",
    )
    comprobar(app.ordenar_para_repartir(por_puntos, 1) == por_puntos, "y con una sola, la mejor")

    largo = "\n".join(f"x{i} = {i};" for i in range(50))
    trozos = app.partir_codigo_y_tablas([app.Diapositiva(titulo="Largo", codigo=largo)])
    comprobar(len(trozos) == 3 and "\n".join(d.codigo for d in trozos) == largo, "un listado largo se reparte entero")
    filas = [["n", "v"]] + [[str(i), str(i)] for i in range(25)]
    partes = app.partir_codigo_y_tablas([app.Diapositiva(titulo="T", tabla=filas)])
    comprobar(len(partes) == 3 and all(d.tabla[0] == ["n", "v"] for d in partes), "y una tabla repite la cabecera")

    pobres = [app.Diapositiva(titulo=f"D{i}", pagina=1, puntos=[app.Punto("x")]) for i in range(2)]
    unidas = app.fusionar_pobres(pobres, 6, False)
    comprobar(len(unidas) == 1 and len(unidas[0].puntos) == 3, "dos diapositivas casi vacías se unen")
    siete = app.Diapositiva(titulo="S", puntos=[app.Punto(str(i)) for i in range(7)])
    comprobar([len(d.puntos) for d in app.dividir_largas([siete], 6)] == [4, 3], "el reparto es equilibrado")

    guion = app.Guion(titulo="Prueba", diapositivas=diapos)
    salida = SALIDAS / "codigo.pptx"
    constructor = app.ConstructorPptx(cfg)
    constructor.construir(guion)
    constructor.guardar(salida)
    from pptx import Presentation

    formas = [f for d in Presentation(str(salida)).slides for f in d.shapes]
    textos = "\n".join(f.text_frame.text for f in formas if f.has_text_frame)
    comprobar("        integral += e" in textos, "el .pptx lleva el código tal cual")
    tablas = [f.table for f in formas if f.has_table]
    comprobar(len(tablas) == 1 and tablas[0].cell(3, 0).text == "PID", "y una tabla de PowerPoint")
    vuelta = app.json_a_guion(app.guion_a_json(guion))
    comprobar([(d.codigo, d.tabla) for d in vuelta.diapositivas] == [(d.codigo, d.tabla) for d in diapos],
              "el guion en JSON conserva código y tablas")
    markdown = app.guion_a_markdown(guion)
    comprobar("```python" in markdown and "| PID |" in markdown, "y el Markdown también")


def prueba_ecuaciones_en_linea() -> None:
    """Desde PowerPoint: el texto con ecuaciones dentro sigue siendo texto; solo la ecuación es imagen."""
    print("\n36) Copia desde PowerPoint: ecuaciones en línea")
    import banco
    import pymupdf
    from pptx import Presentation

    if not banco.FUENTE_MATES.is_file():
        print("  (sin la fuente DejaVuMath: se omite)")
        return
    ruta = SALIDAS / "ecuaciones-en-linea.pdf"
    doc = pymupdf.open()
    pag = doc.new_page(width=960, height=540)
    pag.insert_font(fontname="mates", fontfile=str(banco.FUENTE_MATES))
    fm, fh = pymupdf.Font(fontfile=str(banco.FUENTE_MATES)), pymupdf.Font("helv")

    def linea(y: float, partes: list[tuple[str, bool]], x: float = 60) -> None:
        for texto, mates in partes:
            pag.insert_text((x, y), texto, fontname="mates" if mates else "helv", fontsize=20)
            x += (fm if mates else fh).text_length(texto, fontsize=20)

    linea(120, [("E(z) = R(z) + M(z)", True)], 300)
    linea(170, [("Para que el orden de ", False), ("E(z)", True), (" sea mínimo, el orden de ", False),
                ("M(z)", True), (" deberá ser mínimo", False)])
    linea(200, [("El valor de ", False), ("M(z) = 1", True), (" es suficiente.", False)])
    doc.save(str(ruta))
    doc.close()

    destino = SALIDAS / "ecuaciones-en-linea.pptx"
    destino.unlink(missing_ok=True)
    hecho = app.convertir_desde_pptx(app.Config(pdf=ruta, salida=destino))
    diapositiva = Presentation(str(hecho.salida)).slides[0]
    textos = [f.text_frame.text.strip() for f in diapositiva.shapes if f.has_text_frame]
    imagenes = [f for f in diapositiva.shapes if f.shape_type == 13]
    comprobar(any("Para que el orden de" in t for t in textos), f"el texto de la frase sigue editable ({textos})")
    comprobar(any("deberá ser mínimo" in t for t in textos), "también lo que va tras la ecuación")
    comprobar(any("El valor de" in t for t in textos) and any("es suficiente" in t for t in textos),
              "y la otra línea mixta")
    comprobar(not any("E(z)" in t or "M(z)" in t for t in textos), "las ecuaciones no se cuelan como texto")
    comprobar(len(imagenes) == 4, f"cada ecuación es una imagen: la de exposición y tres en línea ({len(imagenes)})")


def prueba_agrupar_ecuaciones() -> None:
    """Los trozos de una misma ecuación acaban en una sola región; las fórmulas en línea, no."""
    print("\n37 bis) Agrupar los trozos de una ecuación")
    t = 20.0
    # Fracción: numerador y denominador apilados y centrados, con el miembro izquierdo al lado.
    trozos = [
        ((100, 100, 160, 124), t), ((166, 90, 226, 112), t), ((160, 114, 232, 136), t),
    ]
    grupos = app._agrupar_ecuaciones(trozos)
    comprobar(len(grupos) == 1, f"miembro izquierdo + fracción = una región ({len(grupos)})")
    # Sumatorio con su límite superior e inferior, centrados sobre el signo.
    suma = [((300, 100, 330, 130), t), ((305, 80, 325, 98), t), ((303, 132, 327, 150), t)]
    comprobar(len(app._agrupar_ecuaciones(suma)) == 1, "un sumatorio con sus límites es una sola")
    # Dos fórmulas en línea separadas por una palabra: dos regiones.
    palabras = [((200, 100, 260, 124), "entonces")]
    en_linea = [((100, 100, 190, 124), t), ((270, 100, 360, 124), t)]
    comprobar(len(app._agrupar_ecuaciones(en_linea, palabras)) == 2, "una palabra en medio las separa")
    # Un signo suelto entre dos trozos de la misma ecuación no las separa.
    signo = [((200, 100, 210, 124), "·")]
    huecos = [((100, 100, 190, 124), t), ((218, 100, 300, 124), t)]
    comprobar(len(app._agrupar_ecuaciones(huecos, signo)) == 1, "un punto de producto no las separa")
    # Dos renglones de un párrafo que se rozan por una esquina no se mezclan.
    renglones = [((643, 399, 713, 425), t), ((586, 423, 658, 449), t)]
    comprobar(len(app._agrupar_ecuaciones(renglones)) == 2, "dos renglones que apenas se rozan siguen aparte")


def prueba_ecuaciones_editables() -> None:
    """Copia desde PowerPoint con ecuaciones editables: OMML con imagen de reserva, y caída a imagen."""
    print("\n37) Ecuaciones editables (OMML)")
    import banco
    import pymupdf
    import zipfile

    if not banco.FUENTE_MATES.is_file():
        print("  (sin la fuente DejaVuMath: se omite)")
        return
    ruta = SALIDAS / "ecuaciones-editables.pdf"
    doc = pymupdf.open()
    pag = doc.new_page(width=960, height=540)
    pag.insert_font(fontname="mates", fontfile=str(banco.FUENTE_MATES))
    fm, fh = pymupdf.Font(fontfile=str(banco.FUENTE_MATES)), pymupdf.Font("helv")

    def linea(y: float, partes: list[tuple[str, bool]], x: float = 60) -> None:
        for texto, mates in partes:
            pag.insert_text((x, y), texto, fontname="mates" if mates else "helv", fontsize=20)
            x += (fm if mates else fh).text_length(texto, fontsize=20)

    linea(120, [("E(z) = R(z) + M(z)", True)], 300)
    linea(170, [("Para que el orden de ", False), ("E(z)", True), (" sea mínimo.", False)])
    linea(250, [("(1 - M(z)) = M(z)", True)], 300)
    doc.save(str(ruta))
    doc.close()

    # a) Funciones sueltas
    comprobar(app.latex_a_omml("", 12.0) is None, "LaTeX vacío → None")
    omml = app.latex_a_omml(r"\frac{1}{G_P(z^{-1})}", 18.0)
    comprobar(omml is not None and omml.tag.endswith("}oMath"), "una fracción da un m:oMath")
    tramos = omml.findall(f".//{{{app.NS_MATE}}}r") if omml is not None else []
    comprobar(bool(tramos) and all(t.find(f"{{{app.NS_DML}}}rPr") is not None for t in tramos),
              "cada tramo lleva su a:rPr")
    comprobar(omml.find(f".//{{{app.NS_MATE}}}f") is not None, "y la fracción es una m:f de verdad")

    # b) Conversión completa con un modelo de mentira
    llamadas: list[int] = []
    respuestas = [
        {"latex": r"E(z)=R(z)+M(z)", "legible": True},
        {"latex": r"E(z)", "legible": True},
        {"latex": "", "legible": False},  # esta no se lee: se queda como imagen
    ]

    def falso(cliente, cfg, *, sistema, contenido, esquema, etiqueta):  # noqa: ANN001
        imagenes = sum(1 for b in contenido if b.get("type") == "image")
        llamadas.append(imagenes)
        return {"ecuaciones": [{"id": i, **respuestas[i % len(respuestas)]} for i in range(imagenes)]}

    original = (app.llamar_modelo, app.crear_cliente, app._ruta_cache_ecuaciones)
    app.llamar_modelo, app.crear_cliente = falso, lambda clave="", modelo="": object()
    app._ruta_cache_ecuaciones = lambda: SALIDAS / "cache-ecuaciones.json"
    (SALIDAS / "cache-ecuaciones.json").unlink(missing_ok=True)
    try:
        destino = SALIDAS / "ecuaciones-editables.pptx"
        destino.unlink(missing_ok=True)
        hecho = app.convertir_desde_pptx(
            app.Config(pdf=ruta, salida=destino, ecuaciones_editables=True)
        )
        comprobar(len(llamadas) == 1 and llamadas[0] == 3, f"una llamada con las tres ecuaciones ({llamadas})")
        xml = zipfile.ZipFile(hecho.salida).read("ppt/slides/slide1.xml").decode("utf-8")
        comprobar(hecho.ecuaciones == 2 and xml.count("<a14:m") == 2, f"dos salen como ecuación ({hecho.ecuaciones})")
        comprobar("mc:Fallback" in xml and xml.count("<p:pic") >= 3, "cada una con su imagen de reserva, y la ilegible como imagen")
        comprobar('Requires="a14"' in xml and "Cambria Math" in xml, "con el requisito a14 y Cambria Math")
        from pptx import Presentation
        Presentation(str(hecho.salida))
        comprobar(True, "y python-pptx lo vuelve a abrir")

        # c) Con la caché, lo ya leído no se vuelve a pedir
        llamadas.clear()
        hecho = app.convertir_desde_pptx(app.Config(pdf=ruta, salida=destino, ecuaciones_editables=True))
        comprobar(llamadas == [] and hecho.ecuaciones == 2, f"segunda vez sin llamadas ({llamadas})")

        # d) Sin la casilla, todo como antes: imágenes y ni una llamada
        llamadas.clear()
        hecho = app.convertir_desde_pptx(app.Config(pdf=ruta, salida=destino))
        xml = zipfile.ZipFile(hecho.salida).read("ppt/slides/slide1.xml").decode("utf-8")
        comprobar(llamadas == [] and "<a14:m" not in xml and hecho.ecuaciones == 0, "sin la casilla, imágenes como siempre")

        # e) LaTeX que no se convierte → imagen
        respuestas[:] = [{"latex": r"\begin{align} nada", "legible": True}]
        (SALIDAS / "cache-ecuaciones.json").unlink(missing_ok=True)
        hecho = app.convertir_desde_pptx(app.Config(pdf=ruta, salida=destino, ecuaciones_editables=True, cache=False))
        comprobar(hecho.ecuaciones <= 3, "un LaTeX roto no tumba la conversión")
    finally:
        app.llamar_modelo, app.crear_cliente, app._ruta_cache_ecuaciones = original


def prueba_formulas_repetidas_y_separadores() -> None:
    """La fórmula del texto no se repite como figura, y un separador no se queda sin su bloque."""
    print("\n37 quater) Fórmulas repetidas y separadores sin contenido")
    doble = (r"G(s)=\frac{4}{(s-5)}e^{-0.2s} \xrightarrow{T=0.2\ \text{seg.}} "
             r"G_P(z)=\frac{1.375}{z(z-2.718)}")
    continuo = r"Continuo: $G(s)=\frac{4}{s-5}e^{-0.2s}$"
    discreto = r"Discreto: $G_p(z)=\frac{1.375}{z(z-2.718)}$"
    comprobar(app.formula_ya_escrita(doble, [continuo, discreto]), "dos igualdades unidas por una flecha")
    comprobar(not app.formula_ya_escrita(doble, [continuo]), "si falta una, la figura se queda")
    comprobar(not app.formula_ya_escrita(r"G_p(z)=\frac{1.375}{z(z-2.7)}", [discreto]), "otra cifra es otra fórmula")

    d = app.convertir_diapositivas([
        {"titulo": "Objetivos", "tipo": "seccion", "puntos": ["Diseñar", "Comprobar"], "remate": "Fin"},
        {"titulo": "Vacío", "tipo": "seccion"},
        {"titulo": "Con subtítulo", "tipo": "seccion", "subtitulo": "Qué se busca"},
    ])
    abiertas = app.abrir_secciones(d)
    comprobar([x.tipo for x in abiertas] == ["seccion", "contenido", "seccion", "seccion"]
              and [p.texto for p in abiertas[1].puntos] == ["Diseñar", "Comprobar"] and abiertas[1].remate == "Fin",
              "los puntos de un separador pasan a una diapositiva")
    limpias, quitados = app.quitar_separadores_vacios(abiertas)
    comprobar(quitados == ["Vacío"] and [x.titulo for x in limpias] == ["Objetivos", "Objetivos", "Con subtítulo"]
              and limpias[-1].tipo == "contenido" and limpias[-1].puntos[0].texto == "Qué se busca",
              f"el vacío se quita y el que dice algo lo conserva ({quitados})")
    vuelta = app.json_a_guion(app.guion_a_json(app.Guion(titulo="t", diapositivas=d))).diapositivas
    comprobar(len(vuelta) == 4, "al abrir un guion guardado tampoco se pierden")

    ruta = SALIDAS / "ecuaciones-editables.pdf"
    if not ruta.is_file():
        print("  (sin la fuente DejaVuMath: se omite)")
        return
    llamadas: list[int] = []

    def falso(cliente, cfg, *, sistema, contenido, esquema, etiqueta):  # noqa: ANN001
        imagenes = sum(1 for b in contenido if b.get("type") == "image")
        llamadas.append(imagenes)
        return {"ecuaciones": [{"id": i, "latex": "E(z)=R(z)+M(z)", "legible": True} for i in range(imagenes)]}

    original = (app.llamar_modelo, app.crear_cliente)
    app.llamar_modelo, app.crear_cliente = falso, lambda clave="", modelo="": object()
    try:
        for texto, figuras in (("El error es $E(z)=R(z)+M(z)$.", 0), ("La salida es $Y(z)$.", 1)):
            llamadas.clear()
            c = app.ConstructorPptx(app.Config(pdf=ruta, figuras=True, ecuaciones_editables=True, cache=False,
                                               indice=False, cierre=False))
            c.construir(app.Guion(titulo="t", diapositivas=[
                app.Diapositiva(titulo="Error", puntos=[app.Punto(texto=texto)], pagina=1)]))
            comprobar(c.figuras_puestas == figuras and llamadas == [1],
                      f"{figuras} figura(s) y una sola lectura ({c.figuras_puestas}, {llamadas})")
        c = app.ConstructorPptx(app.Config(pdf=ruta, figuras=True, ecuaciones_editables=True, cache=False,
                                           indice=False, cierre=False))
        c.construir(app.Guion(titulo="t", diapositivas=[
            app.Diapositiva(titulo="Objetivos", puntos=[app.Punto(texto="Ver el error")], pagina=1),
            app.Diapositiva(titulo="Error", puntos=[app.Punto(texto="Es $E(z)=R(z)+M(z)$.")], pagina=1)]))
        comprobar(c.figuras_puestas == 0, f"tampoco en otra diapositiva de esa página ({c.figuras_puestas})")
    finally:
        app.llamar_modelo, app.crear_cliente = original


def prueba_figuras_de_formulas_y_rotulos() -> None:
    """Una banda de título no es una figura; una igualdad corta con fracción sí es una ecuación."""
    print("\n37 quinquies) Bandas de título y fórmulas cortas")
    import pymupdf

    documento = pymupdf.open()
    pagina = documento.new_page()
    for y in (100, 122, 144):
        pagina.draw_rect(pymupdf.Rect(80, y, 510, y + 22), color=None, fill=(0.9, 0.9, 0.9))
    pagina.draw_line((80, 167), (510, 167))
    pagina.insert_text((85, 116), "SISTEMAS DE CONTROL", fontsize=14)
    pagina.insert_text((85, 160), "PRACTICA 5: Reguladores", fontsize=14)
    pagina.insert_text((240, 305), "G(s) =", fontsize=12)
    pagina.insert_text((298, 295), "1", fontsize=12)
    pagina.draw_line((280, 300), (322, 300))
    pagina.insert_text((283, 313), "s(s-1)", fontsize=12)
    ruta = SALIDAS / "banda-y-fraccion.pdf"
    documento.save(str(ruta))
    documento.close()
    halladas = app.figuras_de_pagina(ruta, 1, "")
    comprobar([f.tipo for f in halladas] == ["ecuación"], f"solo la fórmula ({[(f.tipo, f.caja) for f in halladas]})")
    comprobar(app.cuerpo_que_cabe(r"y=x", 20, 400) == 20, "una fórmula corta no se encoge")
    comprobar(app.cuerpo_que_cabe("+".join(["a"] * 60), 20, 400) < 12, "una muy larga se encoge para caber")


def prueba_pares_banda_y_recortes() -> None:
    """Banda con logotipo no es figura; un par de gráficas es una sola; el pie queda fuera; el título sale del pie."""
    print("\n37 sexies) Banda con logotipo, par de gráficas y título del pie")
    import pymupdf

    from motor import figuras_regiones as fr

    comprobar(fr.titulo_de_rotulo("Figura 2. La misma gráfica en dos formatos, lado a lado.") == "La misma gráfica en dos formatos, lado a lado", "el título del pie sin prefijo ni frase sobrante")
    comprobar(fr.titulo_de_rotulo("Tabla 1: Valores") == "Valores", "el título de una tabla sin «Tabla 1:»")
    comprobar(fr.titulo_de_rotulo("") == "", "sin pie no hay título")
    comprobar(len(fr.titulo_de_rotulo("Figura 9. " + "palabra " * 30)) <= 70, "un título largo se acorta")

    documento = pymupdf.open()
    pagina = documento.new_page()
    pagina.draw_rect(pymupdf.Rect(80, 77, 522, 145), color=None, fill=(0.85, 0.9, 0.95))
    pagina.insert_text((95, 103), "Sistemas electrónicos de control", fontsize=14)
    pagina.insert_text((95, 125), "Tecnologías de medida", fontsize=10)
    pagina.draw_circle((488, 111), 20, color=(0.1, 0.3, 0.5), width=4)
    ruta = SALIDAS / "banda-con-logo.pdf"
    documento.save(str(ruta))
    documento.close()
    halladas = app.figuras_de_pagina(ruta, 1, "")
    comprobar(not halladas, f"la banda con logotipo no es figura ({[(f.tipo, f.caja) for f in halladas]})")

    documento = pymupdf.open()
    pagina = documento.new_page()
    for x0 in (80, 310):
        pagina.draw_rect(pymupdf.Rect(x0, 250, x0 + 220, 370), color=(0, 0, 0), width=0.8)
        for k in range(1, 5):
            pagina.draw_line((x0 + 10, 250 + 24 * k), (x0 + 210, 250 + 24 * k - 12), color=(0.1, 0.3, 0.6), width=1.5)
    pagina.insert_text((80, 395), "Figura 2. La misma gráfica en dos formatos, lado a lado.", fontsize=9)
    ruta = SALIDAS / "par-de-graficas.pdf"
    documento.save(str(ruta))
    documento.close()
    halladas = app.figuras_de_pagina(ruta, 1, "")
    pares = [f for f in halladas if f.caja[2] - f.caja[0] > 400]
    comprobar(len(pares) == 1, f"el par es una sola figura ({[(f.tipo, f.caja) for f in halladas]})")
    if pares:
        comprobar(pares[0].caja[3] < 390, "el recorte no incluye el pie")
    comprobar(fr._son_mitades_de_par((65, 248, 329, 375), (307, 248, 530, 375), "Figura 2.", "Figura 2."), "dos mitades del mismo pie son un par")
    comprobar(not fr._son_mitades_de_par((65, 248, 329, 375), (307, 248, 530, 375), "Figura 2.", "Figura 3."), "pies distintos no son un par")


def prueba_figuras_por_afinidad() -> None:
    """Una figura sin dueña va a la diapositiva libre de la que trata, no a la primera de la página."""
    print("\n37 septies) Figuras sin dueña: a la diapositiva que habla de ellas")
    pdf = RAIZ / "referencia" / "Referencia_pruebas_tecnologia.pdf"
    if not pdf.exists():
        print("  (sin el PDF de referencia, se omite)")
        return
    cfg = app.Config(pdf=pdf, figuras=True, plantilla=app.cargar_plantilla(""))
    diapositivas = app.convertir_diapositivas([
        {"titulo": "La transformada de Laplace de la delta de Dirac vale 1", "pagina": 3, "puntos": ["La transformada vale 1"]},
        {"titulo": "El PID sobrepasa 1.2 y el lazo abierto tarda más", "pagina": 3, "puntos": ["Regulador PID y lazo abierto frente al escalón"]},
        {"titulo": "Una placa con encapsulados", "pagina": 3, "puntos": ["La placa de la fotografía"]},
    ])
    nuevas = app.colocar_huerfanas(diapositivas, cfg, [(3, 3)])
    laplace, pid, placa = diapositivas[:3]
    catalogo = app.figuras_numeradas(pdf, 3, 3)
    comprobar(nuevas == 0, f"las dos figuras caben en las diapositivas libres ({nuevas})")
    comprobar(pid.figura == catalogo["F3.1"].huella, "la gráfica va con la diapositiva del PID")
    comprobar(placa.figura == catalogo["F3.2"].huella, "la foto va con la de la placa")
    comprobar(laplace.figura == 0, "la de Laplace no se queda con una figura que no es suya")
    ligas = app.convertir_diapositivas([
        {"titulo": "Una", "pagina": 3, "puntos": ["x"]},
        {"titulo": "Otra", "pagina": 3, "puntos": ["y"]},
    ])
    app.colocar_huerfanas(ligas, cfg, [(3, 3)])
    comprobar(ligas[0].figura == catalogo["F3.1"].huella, "sin palabras en común, manda el orden de siempre")


def prueba_figura_tras_la_que_la_comenta() -> None:
    """Si la diapositiva que habla de una figura es de columnas, la figura va detrás, no a otra que habla de otra cosa."""
    print("\n37 decies) Figura cuya diapositiva no admite figura")
    pdf = RAIZ / "referencia" / "Referencia_pruebas_tecnologia.pdf"
    if not pdf.exists():
        print("  (sin el PDF de referencia, se omite)")
        return
    cfg = app.Config(pdf=pdf, figuras=True, plantilla=app.cargar_plantilla(""))
    catalogo = app.figuras_numeradas(pdf, 3, 3)
    diapositivas = app.convertir_diapositivas([
        {"titulo": "La integral impropia de la delta vale 1", "pagina": 3, "puntos": ["La transformada de Laplace vale 1"]},
        {
            "titulo": "La misma respuesta al escalón puede guardarse en dos formatos", "pagina": 3, "tipo": "dos_columnas",
            "subtitulo": "Ráster PNG | Vectorial PDF",
            "puntos": [
                {"texto": "La gráfica de la respuesta al escalón unitario en formato ráster PNG", "columna": 1},
                {"texto": "La misma gráfica del regulador PID y el lazo abierto en formato vectorial PDF", "columna": 2},
            ],
        },
        {"titulo": "Una placa con encapsulados", "pagina": 3, "puntos": ["La placa de la fotografía"]},
    ])
    nuevas = app.colocar_huerfanas(diapositivas, cfg, [(3, 3)])
    titulos = [d.titulo for d in diapositivas]
    comprobar(nuevas == 1, f"la gráfica tiene diapositiva propia ({nuevas})")
    comprobar(diapositivas[0].figura == 0, "la de la integral no se queda con una gráfica que no es suya")
    comprobar(diapositivas[1].tipo == "dos_columnas" and diapositivas[1].figura == 0, "la de columnas sigue sin figura")
    comprobar(diapositivas[2].figura == catalogo["F3.1"].huella, f"la gráfica va justo detrás de la que la comenta ({titulos})")
    comprobar(diapositivas[3].figura == catalogo["F3.2"].huella, "y la foto sigue con la suya")


def prueba_figuras_completas_y_svg() -> None:
    """Las figuras salen enteras, y el SVG (lo que enseñan Keynote y PowerPoint) cubre lo mismo que el PNG."""
    print("\n37 undecies) Figuras completas y SVG igual que el PNG")
    pdf = RAIZ / "referencia" / "Referencia_pruebas_tecnologia.pdf"
    if not pdf.exists():
        print("  (sin el PDF de referencia, se omite)")
        return
    import io
    import pymupdf
    from PIL import Image, ImageChops, ImageStat

    catalogo = {}
    for n in range(1, 8):
        catalogo.update(app.figuras_numeradas(pdf, n, n))
    lazo = catalogo.get("F2.1")
    comprobar(lazo is not None and lazo.rotulo.startswith("Figura 1"), "el lazo de la página 2 es una figura con su «Figura 1», no una ecuación")
    if lazo is not None:
        palabras = pymupdf.open(str(pdf))[1].get_text("words", clip=pymupdf.Rect(150, 310, 445, 340))
        fuera = [w[4] for w in palabras if w[0] < lazo.caja[0] - 1.5 or w[2] > lazo.caja[2] + 1.5]
        comprobar(not fuera, f"y lleva sus etiquetas de los extremos, r(t) e y(k) ({fuera})")
    for clave in ("F3.1", "F4.1", "F6.1"):
        figura = catalogo.get(clave)
        if figura is None:
            comprobar(False, f"{clave} existe")
            continue
        svg = app.svg_de_region(pdf, figura.pagina, figura.caja)
        comprobar(svg is not None, f"{clave} tiene SVG")
        if svg is None:
            continue
        pm = pymupdf.open(stream=svg, filetype="svg")[0].get_pixmap(dpi=150)
        a = Image.open(io.BytesIO(pm.tobytes("png"))).convert("L")
        b = Image.open(io.BytesIO(figura.datos)).convert("L")
        comprobar(abs((a.width / a.height) / (b.width / b.height) - 1) < 0.02, f"{clave}: el SVG tiene la proporción del PNG, o se deformaría")
        dif = ImageStat.Stat(ImageChops.difference(a, b.resize(a.size))).mean[0]
        comprobar(dif < 12, f"{clave}: el SVG se ve como el PNG, sin recortes (diferencia media {dif:.1f})")
        if clave == "F3.1":
            mitad = a.crop((0, 0, a.width // 2, a.height))
            tinta = sum(1 for v in mitad.tobytes() if v < 200) / (mitad.width * mitad.height)
            comprobar(tinta > 0.01, f"la mitad ráster de la figura doble sigue en el SVG ({tinta:.3f})")


def prueba_recortes_de_ecuaciones() -> None:
    """Un recorte de ecuación lleva la ecuación entera y nada de las frases de al lado."""
    print("\n37 octies) Recortes de ecuaciones del PDF de referencia")
    import pymupdf

    from motor import figuras_regiones as fr

    pdf = RAIZ / "referencia" / "Referencia_pruebas_tecnologia.pdf"
    if not pdf.exists():
        print("  (sin el PDF de referencia, se omite)")
        return
    documento = pymupdf.open(str(pdf))
    por_pagina = {}
    for n in (2, 3, 4):
        pagina = documento[n - 1]
        palabras = [(tuple(float(v) for v in w[:4]), str(w[4])) for w in pagina.get_text("words")]
        por_pagina[n] = [(c, palabras) for c, t, _r in fr._candidatas(pagina) if t == "ecuación"]
    cortadas = []
    for n, items in por_pagina.items():
        for caja, palabras in items:
            for b, texto in palabras:
                visto = fr._solapan(caja, b)
                if 0 < visto < 0.98 * fr._area(b):
                    cortadas.append((n, texto, [round(v) for v in caja]))
    comprobar(not cortadas, f"ningún recorte de ecuación corta una palabra por la mitad ({cortadas[:3]})")

    def dentro(n: int, texto: str) -> list[str]:
        return [
            t for c, palabras in por_pagina[n] for b, t in palabras
            if t == texto and fr._solapan(c, b) >= 0.98 * fr._area(b) and texto
        ]

    suma = [c for c, palabras in por_pagina[2] if any(t == "k=0" and fr._solapan(c, b) > 0 for b, t in palabras)]
    comprobar(len(suma) == 1 and any(t.startswith("X(e") for b, t in por_pagina[2][0][1] if fr._solapan(suma[0], b) > 0), "el sumatorio con sus límites es un solo recorte")
    comprobar(bool(dentro(3, "Z")), "la integral lleva su signo")
    frases = [
        t for c, palabras in por_pagina[2] for b, t in palabras
        if fr._solapan(c, b) > 0 and t in ("referencia", "actúa", "discretiza", "transferencia")
    ]
    comprobar(not frases, f"las fracciones dentro de una frase no llevan palabras de la frase ({frases})")


def prueba_titulo_propio_y_figuras_sin_inventar() -> None:
    """El modelo ve el título del documento, y de una figura cuenta solo lo que dice el texto."""
    print("\n37 nonies) Título del documento y figuras sin interpretar")
    pdf = RAIZ / "referencia" / "Referencia_pruebas_tecnologia.pdf"
    if pdf.exists():
        info = app.analizar_pdf(pdf)
        comprobar("Sistemas electrónicos de control" in info.encabezado, f"el encabezado trae el título del documento ({info.encabezado!r})")
        comprobar(len(info.encabezado) <= 300, "y no es largo")
        primera = info.encabezado.split(" / ")[0]
        comprobar(primera.startswith("Sistemas electrónicos de control"), f"y el título va primero, sin la cabecera corrida ({info.encabezado!r})")
        comprobar("Tecnologías de control · documento" not in info.encabezado, "la cabecera que se repite en cada página no cuenta")
        comprobar("letra más grande" in info.encabezado, "se señala la línea de letra mayor como título")
        cfg = app.Config(pdf=pdf, plantilla=app.cargar_plantilla(""))
        peticion = app.prompt_marco(cfg, app.Guion(titulo="t", diapositivas=[app.Diapositiva(titulo="Un título")]), info)
        comprobar("Sistemas electrónicos de control" in peticion and "tal cual" in peticion, "el prompt del marco le pasa el título y le pide usarlo")
    comprobar(app.encabezado_de_pagina("\n\n  Título   uno \n\nSubtítulo\n" + "x\n" * 20, lineas=3) == "Título uno / Subtítulo / x", "el encabezado son las primeras líneas, sin huecos")
    comprobar(app.encabezado_de_pagina("") == "", "una página sin texto no da encabezado")
    comprobar(
        app.encabezado_de_pagina("Cabecera corrida\nTítulo real\nTexto", repetidas=["  cabecera   CORRIDA "]) == "Título real / Texto",
        "sin PyMuPDF se descarta igualmente lo que se repite en otras páginas",
    )
    for figuras in (True, False):
        sistema = app.prompt_sistema(app.Config(figuras=figuras, plantilla=app.cargar_plantilla("")))
        comprobar("no interpretes detalles de la imagen" in sistema, f"la regla de no interpretar la imagen está ({'con' if figuras else 'sin'} figuras)")


def prueba_cambiar_ecuaciones_sin_repetir() -> None:
    """Marcar o desmarcar la casilla reaprovecha el guion guardado y solo toca las fórmulas."""
    print("\n37 sexies) «Ecuaciones editables» sin volver a pedir el guion")
    pdf = ENTRADAS / "apunte.pdf"
    info = app.analizar_pdf(pdf)
    modulo = sys.modules[app.aprovechar_la_otra_forma.__module__]
    base = dict(pdf=pdf, modo="texto", historial=False)
    sin, con = app.Config(**base), app.Config(**base, ecuaciones_editables=True)
    lotes = {"1-2": {"diapositivas": [{"titulo": "T = 1", "codigo": "x = 2", "remate": "Fin",
                                       "puntos": [{"texto": "El periodo es T=0.5 segundos"}]}]}}
    app.vaciar_cache()
    app.escribir_cache(app.clave_de_conversion(sin, info, "texto"), {"lotes": lotes, "marco": {"titulo": "M"}})
    pedidos: list[list[str]] = []
    respuesta = ["El periodo es $T=0.5$ segundos"]

    def falso(cliente, cfg, *, sistema, contenido, esquema, etiqueta):  # noqa: ANN001
        pedidos.append(json.loads(contenido[0]["text"]))
        return {"textos": list(respuesta)}

    original = app.llamar_modelo
    app.llamar_modelo = falso
    try:
        datos = modulo.aprovechar_la_otra_forma(object(), con, info, "texto")
        diapositiva = datos["lotes"]["1-2"]["diapositivas"][0]
        comprobar(pedidos == [["El periodo es T=0.5 segundos"]], f"solo se envía el texto con fórmula ({pedidos})")
        comprobar(diapositiva["puntos"][0]["texto"] == respuesta[0] and diapositiva["codigo"] == "x = 2"
                  and datos["marco"] == {"titulo": "M"}, "y el resto queda como estaba")
        respuesta[0] = "El periodo es $T=0.9$ segundos"
        datos = modulo.aprovechar_la_otra_forma(object(), con, info, "texto")
        comprobar(datos["lotes"]["1-2"]["diapositivas"][0]["puntos"][0]["texto"] == "El periodo es T=0.5 segundos",
                  "una respuesta que cambia una cifra no se acepta")
        app.vaciar_cache()
        lotes["1-2"]["diapositivas"][0]["puntos"][0]["texto"] = r"Ganancia $\frac{1}{s}$ del proceso"
        app.escribir_cache(app.clave_de_conversion(con, info, "texto"), {"lotes": lotes})
        pedidos.clear()
        datos = modulo.aprovechar_la_otra_forma(object(), sin, info, "texto")
        comprobar(not pedidos and datos["lotes"]["1-2"]["diapositivas"][0]["puntos"][0]["texto"]
                  == "Ganancia 1/s del proceso", "al desmarcarla pasa a texto sin llamar")
        app.vaciar_cache()
        comprobar(modulo.aprovechar_la_otra_forma(object(), sin, info, "texto") == {}, "sin nada guardado, nada")
    finally:
        app.llamar_modelo = original
        app.vaciar_cache()


def prueba_notas_que_faltan() -> None:
    """Se piden las notas que faltan, sin tocar las que hay; la de solo figura lleva su imagen."""
    print("\n37 septies) Notas del ponente en todas las diapositivas")
    pdf = ENTRADAS / "referencia.pdf"
    figura = app.figuras_numeradas(pdf, 1, 3)["F1.1"]
    cfg = app.Config(pdf=pdf, figuras=True)

    def guion() -> "app.Guion":
        return app.Guion(titulo="t", diapositivas=[
            app.Diapositiva(titulo="Bloque", tipo="seccion"),
            app.Diapositiva(titulo="Con notas", pagina=1, puntos=[app.Punto("a")], notas="Las mías"),
            app.Diapositiva(titulo="Tabla (cont.)", pagina=1, tabla=[["a"], ["1"]]),
            app.Diapositiva(titulo="Figura", pagina=1, figura=figura.huella),
        ])

    pedidos: list[list[dict]] = []

    def falso(cliente, cfg, *, sistema, contenido, esquema, etiqueta):  # noqa: ANN001
        pedidos.append(contenido)
        return {"notas": [{"id": 0, "texto": "De la tabla"}, {"id": 1, "texto": "De la figura"}]}

    original = app.llamar_modelo
    app.llamar_modelo = falso
    try:
        guardadas: dict[str, str] = {}
        g = guion()
        hechas = app.completar_notas(object(), cfg, g, guardadas)
        comprobar(hechas == 2 and [d.notas for d in g.diapositivas] == ["", "Las mías", "De la tabla", "De la figura"],
                  f"completa las dos que faltaban ({[d.notas for d in g.diapositivas]})")
        textos = " ".join(b.get("text", "") for b in pedidos[0])
        comprobar(len(pedidos) == 1 and sum(b["type"] == "image" for b in pedidos[0]) == 1
                  and "Las mías" in textos and "Texto de la página 1" in textos,
                  "una llamada, con la imagen de la figura, la página y las notas anteriores")
        comprobar(app.completar_notas(object(), cfg, guion(), guardadas) == 2 and len(pedidos) == 1,
                  "lo ya pedido no se vuelve a pagar")
        comprobar(app.completar_notas(object(), app.Config(pdf=pdf, notas=False), guion(), {}) == 0
                  and len(pedidos) == 1, "sin notas activadas no se pide nada")

        def falla(*_a, **_k):  # noqa: ANN002, ANN003
            raise app.ErrorDeUso("sin red")

        app.llamar_modelo = falla
        g = guion()
        vacias: dict[str, str] = {}
        comprobar(app.completar_notas(object(), cfg, g, vacias) == 0 and not vacias,
                  "si falla, hay guion y se reintentará")
    finally:
        app.llamar_modelo = original


def prueba_formulas_en_el_texto() -> None:
    """Las fórmulas «$…$» del guion salen como ecuaciones dentro de la frase."""
    print("\n37 ter) Fórmulas dentro del texto y editor de ecuaciones antiguo")
    import zipfile

    from pptx import Presentation

    fraccion = app.latex_a_texto(r"G(z)=\frac{z+1}{z(z-2)}")
    comprobar(fraccion == "G(z)=(z+1)/(z(z−2))", f"una fracción se lee en una línea ({fraccion})")
    factores = app.latex_a_texto(r"\frac{1}{(z-1)(z-2)}")
    comprobar(factores == "1/((z−1)(z−2))", f"dos factores abajo van entre paréntesis ({factores})")
    for texto in ("Cuesta 5 $ y luego 10 $", "echo $HOME/$USER"):
        comprobar(not app.PATRON_FORMULA.search(texto), f"no es una fórmula: {texto}")

    def montar(nombre: str, editables: bool):
        guion = app.Guion(titulo="Control", diapositivas=[app.Diapositiva(
            titulo="Modelo",
            puntos=[app.Punto(texto=r"El proceso es $G(s)=\frac{1}{s(s-1)}$ en continuo"),
                    app.Punto(texto="Se muestrea con $T=0.5$ segundos")])])
        destino = SALIDAS / f"{nombre}.pptx"
        destino.unlink(missing_ok=True)
        c = app.ConstructorPptx(app.Config(salida=destino, ecuaciones_editables=editables, indice=False,
                                           cierre=False))
        c.construir(guion)
        salida = c.guardar(destino)
        with zipfile.ZipFile(salida) as z:
            xml = z.read("ppt/slides/slide2.xml").decode("utf-8")
        return c, salida, xml

    c, salida, xml = montar("formulas-texto", True)
    comprobar(c.ecuaciones == 2 and xml.count("<m:oMath") == 2 and "m:f>" in xml,
              f"dos ecuaciones, la fracción de verdad ({c.ecuaciones})")
    antes, _, reserva = xml.partition("<mc:Fallback>")
    comprobar("El proceso es " in antes and " en continuo" in antes, "dentro de su frase")
    comprobar("$" not in xml and "1/(s(s" in reserva, "con la fórmula en texto para los demás programas")
    comprobar(len(Presentation(str(salida)).slides) == 2, "y el fichero se vuelve a abrir")
    c, _, xml = montar("formulas-sin-pedirlo", False)
    comprobar(c.ecuaciones == 0 and "oMath" not in xml, "sin la opción no se toca el texto")

    comprobar("signos de dólar" in app.prompt_sistema(app.Config(ecuaciones_editables=True))
              and "signos de dólar" not in app.prompt_sistema(app.Config()),
              "al modelo solo se le piden con la opción")
    comprobar(app.normalizar_texto("$\x0crac{1}{2}$") == r"$\frac{1}{2}$", "se arregla un \\frac mal escapado")

    simbolo = {"font": "Symbol", "text": "="}
    comprobar(app._es_simbolo_de_formula(simbolo), "el «=» en Symbol es de una fórmula")
    comprobar(not app._es_simbolo_de_formula({"font": "Symbol", "text": ""}), "una viñeta no")


def prueba_ecuaciones_en_conversion_normal() -> None:
    """Sin «--desde-pptx», la fórmula que entra como figura sale como ecuación si se pide."""
    print("\n37 bis) Ecuaciones editables en la conversión normal")
    import zipfile

    ruta = SALIDAS / "ecuaciones-editables.pdf"
    if not ruta.is_file():
        print("  (sin la fuente DejaVuMath: se omite)")
        return
    guion = app.Guion(titulo="Control", diapositivas=[
        app.Diapositiva(titulo="Error", puntos=[app.Punto(texto="La señal de error.")], pagina=1),
    ])
    llamadas: list[int] = []
    legible = [True]

    def falso(cliente, cfg, *, sistema, contenido, esquema, etiqueta):  # noqa: ANN001
        imagenes = sum(1 for b in contenido if b.get("type") == "image")
        llamadas.append(imagenes)
        return {"ecuaciones": [
            {"id": i, "latex": "E(z)=R(z)+M(z)" if legible[0] else "", "legible": legible[0]}
            for i in range(imagenes)
        ]}

    def montar(nombre: str, **opciones):  # noqa: ANN003
        destino = SALIDAS / f"{nombre}.pptx"
        destino.unlink(missing_ok=True)
        constructor = app.ConstructorPptx(app.Config(pdf=ruta, salida=destino, cache=False, **opciones))
        constructor.construir(guion)
        salida = constructor.guardar(destino)
        with zipfile.ZipFile(salida) as z:
            xml = "".join(
                z.read(n).decode("utf-8") for n in z.namelist() if n.startswith("ppt/slides/slide")
                and n.endswith(".xml")
            )
        return constructor, xml

    original = (app.llamar_modelo, app.crear_cliente)
    app.llamar_modelo, app.crear_cliente = falso, lambda clave="", modelo="": object()
    try:
        hecho, xml = montar("normal-sin", figuras=True)
        comprobar(not llamadas and "oMath" not in xml and hecho.figuras_puestas == 1,
                  "sin pedirlo, la fórmula entra como imagen y no se llama al modelo")
        hecho, xml = montar("normal-con", figuras=True, ecuaciones_editables=True)
        comprobar(llamadas == [1] and hecho.ecuaciones == 1 and "<m:oMath" in xml,
                  f"pidiéndolo, sale como ecuación de PowerPoint ({llamadas}, {hecho.ecuaciones})")
        comprobar("AlternateContent" in xml and "Fallback" in xml and "<p:pic>" in xml.split("Fallback", 1)[1],
                  "y conserva su imagen para Keynote, Google Slides y LibreOffice")
        legible[0] = False
        hecho, xml = montar("normal-ilegible", figuras=True, ecuaciones_editables=True)
        comprobar(hecho.ecuaciones == 0 and "oMath" not in xml and "<p:pic>" in xml,
                  "la que no se lee se queda como imagen")
        llamadas.clear()
        montar("normal-hueco", figuras=True, figuras_hueco=True, ecuaciones_editables=True)
        comprobar(not llamadas, "con «dejar un hueco» no se lee ninguna")

        def sin_clave(*_a, **_k):  # noqa: ANN002, ANN003
            raise app.ErrorDeUso("No hay ninguna clave de API.")

        app.crear_cliente = sin_clave
        hecho, xml = montar("normal-sin-clave", figuras=True, ecuaciones_editables=True)
        comprobar(hecho.ecuaciones == 0 and "<p:pic>" in xml, "sin clave hay presentación, con la imagen")
    finally:
        app.llamar_modelo, app.crear_cliente = original


def prueba_moodle_y_pdf() -> None:
    """Preguntas en GIFT, exportación a PDF y modelo por defecto."""
    print("\n36) Moodle, PDF y modelo por defecto")
    guion = app.Guion(titulo="Redes/IP", diapositivas=[app.Diapositiva(titulo="A", puntos=[app.Punto("x")])])
    preguntas = [
        app.Pregunta(enunciado="¿{a} = b?", opciones=["sí: claro", "no"], correcta=1, porque="~", bloque="B1"),
        app.Pregunta(enunciado="Explica TCP", bloque="B1"),
    ]
    gift = app.preguntas_a_gift(guion, preguntas)
    comprobar(gift.count("$CATEGORY: $course$/Redes-IP/B1") == 1, "una categoría por bloque")
    comprobar("\\{a\\} \\= b?" in gift and "  ~sí\\: claro" in gift and "  =no" in gift,
              f"escapa los símbolos y marca la correcta ({gift!r})")
    comprobar("::P02::Explica TCP {}" in gift, "la abierta sale como ensayo")
    comprobar(app.MODELO == "claude-sonnet-5-5", "modelo por defecto")
    SALIDAS.mkdir(exist_ok=True)
    constructor = app.ConstructorPptx(app.Config(plantilla=app.cargar_plantilla("")))
    constructor.construir(guion)
    pptx = constructor.guardar(SALIDAS / "a-pdf.pptx")
    if app.buscar_libreoffice():
        pdf = app.exportar_a_pdf(pptx)
        comprobar(pdf.read_bytes().startswith(b"%PDF"), "exporta a PDF con LibreOffice")


def prueba_figuras_del_modelo() -> None:
    """El modelo elige la figura por su número y las huérfanas no se pierden."""
    print("\n38 bis) Figuras elegidas por el modelo")
    pdf = ENTRADAS / "referencia.pdf"
    catalogo = app.figuras_numeradas(pdf, 1, 3)
    comprobar(list(catalogo) == ["F1.1", "F1.2", "F3.1"], f"numeradas en orden de lectura ({list(catalogo)})")
    comprobar("[F1.2] página 1" in app.resumen_de_figuras(pdf, 1, 3, None), "la lista va en el encargo")
    cfg = app.Config(pdf=pdf, figuras=True, plantilla=app.cargar_plantilla(""))
    diapositivas = app.convertir_diapositivas([
        {"titulo": "B", "pagina": 2, "figura_id": "F1.2", "puntos": ["x"]},
        {"titulo": "A", "pagina": 1, "figura_id": "", "puntos": ["y"]},
        {"titulo": "C", "pagina": 1, "figura_id": "F1.2", "puntos": ["z"]},
    ])
    app.asignar_figuras(diapositivas, cfg)
    b, _a, c = diapositivas
    comprobar(b.figura == catalogo["F1.2"].huella and b.pagina == 1, "manda la figura pedida y su página")
    comprobar(c.figura == 0, "la misma no se da dos veces")
    nuevas = app.colocar_huerfanas(diapositivas, cfg, [(1, 3)])
    comprobar(nuevas == 1 and diapositivas[-1].pagina == 3, f"la huérfana tiene diapositiva ({nuevas})")
    constructor = app.ConstructorPptx(cfg)
    constructor.construir(app.Guion(titulo="t", diapositivas=diapositivas))
    comprobar(constructor.figuras_puestas == 3, f"se colocan las tres ({constructor.figuras_puestas})")


    # Dos figuras en una página con una sola diapositiva: ninguna se pierde.
    pocas = app.convertir_diapositivas([
        {"titulo": "Sola", "pagina": 1, "puntos": ["x"]},
        {"titulo": "Otra", "pagina": 3, "puntos": ["y"]},
    ])
    nuevas = app.colocar_huerfanas(pocas, cfg, [(1, 3)])
    comprobar(nuevas == 1 and [d.pagina for d in pocas] == [1, 1, 3], f"la segunda figura tiene sitio ({nuevas})")
    titulos = [d.titulo for d in pocas]
    comprobar(len(set(titulos)) == len(titulos), f"y su título no repite el de otra diapositiva ({titulos})")
    constructor = app.ConstructorPptx(cfg)
    constructor.construir(app.Guion(titulo="t", diapositivas=pocas))
    comprobar(constructor.figuras_puestas == 3, f"y no se queda ninguna fuera ({constructor.figuras_puestas})")

    # Dos huérfanas sin rótulo en la misma página: «(figura)» no se encadena.
    reparto = sys.modules[app.colocar_huerfanas.__module__]
    de_verdad = reparto.figuras_numeradas
    reparto.figuras_numeradas = lambda *a: {
        clave: dataclasses.replace(figura, rotulo="") for clave, figura in de_verdad(*a).items()
    }
    largo = "Un título bastante largo para comprobar que el sufijo cabe entero"
    try:
        for original in ("Sola", largo):
            sin_hueco = app.convertir_diapositivas([{"titulo": original, "pagina": 1, "tipo": "seccion"}])
            app.colocar_huerfanas(sin_hueco, cfg, [(1, 1)])
            titulos = [d.titulo for d in sin_hueco[1:]]
            comprobar(titulos == [f"{original[:58]} (figura)", f"{original[:58]} (figura) 2"],
                      f"cada figura añadida lleva un solo «(figura)» ({titulos})")
    finally:
        reparto.figuras_numeradas = de_verdad


def prueba_tabla_con_texto_encima() -> None:
    """Con puntos encima, la primera parte de la tabla lleva menos filas para no salirse."""
    filas = [["Servicio", "Puerto"], *[[f"s{i}", str(i)] for i in range(23)]]
    entrada = [{"titulo": "Puertos", "subtitulo": "Un extracto", "puntos": ["uno", "dos"], "tabla": filas}]
    diapositivas = app.convertir_diapositivas(entrada)
    partes = app.partir_codigo_y_tablas(diapositivas)
    cuantas = [len(d.tabla) - 1 for d in partes]
    comprobar(cuantas == [5, 10, 8], f"la primera parte deja sitio al texto ({cuantas})")
    comprobar([f for d in partes for f in d.tabla[1:]] == filas[1:], "y no se pierde ninguna fila")
    sola = app.convertir_diapositivas([{"titulo": "Puertos", "tabla": filas[:11]}])
    comprobar(len(app.partir_codigo_y_tablas(sola)) == 1, "sin texto encima caben diez filas")
    # Una fila sola en la continuación se lee mal: se le pasan filas de la parte anterior.
    cinco = [["k", "y"], *[[str(i), str(i)] for i in range(5)]]
    tres_puntos = app.convertir_diapositivas([{"titulo": "Datos", "puntos": ["uno", "dos", "tres"], "tabla": cinco}])
    cuantas = [len(d.tabla) - 1 for d in app.partir_codigo_y_tablas(tres_puntos)]
    comprobar(cuantas == [3, 2], f"cinco filas con tres puntos encima: 3 y 2, no 4 y 1 ({cuantas})")
    comprobar(app.tamanos_de_las_partes(5, 4, 10) == [3, 2], "ayudante: 4 y 1 pasa a 3 y 2")
    comprobar(app.tamanos_de_las_partes(14, 4, 10) == [4, 10], "una última parte grande no se toca")
    comprobar(app.tamanos_de_las_partes(11, 10, 10) == [8, 3], "11 filas con diez de sitio: 8 y 3")
    comprobar(app.tamanos_de_las_partes(3, 3, 10) == [3], "una tabla que cabe no se parte")
    comprobar(sum(app.tamanos_de_las_partes(23, 5, 10)) == 23, "nunca se pierde una fila")


def prueba_varias_figuras() -> None:
    """Una diapositiva puede llevar dos o tres figuras: se piden, se guardan y se colocan."""
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    print("\n38 bis 2) Varias figuras en una diapositiva")

    def cabe(celdas, ancho, alto):
        return all(x >= -1e-9 and y >= -1e-9 and x + w <= ancho + 1e-9 and y + h <= alto + 1e-9
                   for x, y, w, h in celdas)

    _, celdas = app.disposicion_de_figuras([1.0, 1.0], 10, 4)
    comprobar(cabe(celdas, 10, 4) and celdas[0][0] + celdas[0][2] <= celdas[1][0],
              "dos cuadradas en un sitio ancho van en fila")
    _, celdas = app.disposicion_de_figuras([2.0, 2.0], 4, 10)
    comprobar(cabe(celdas, 4, 10) and celdas[0][1] + celdas[0][3] <= celdas[1][1],
              "dos altas en un sitio alto van en columna")
    area, celdas = app.disposicion_de_figuras([0.5], 8, 6)
    comprobar(abs(area - 8 * 4) < 1e-9 and cabe(celdas, 8, 6), "una sola: lo más grande que quepa")
    _, celdas = app.disposicion_de_figuras([0.75, 1.0, 0.5], 9, 5)
    comprobar(len(celdas) == 3 and cabe(celdas, 9, 5), "tres caben en el rectángulo")

    pdf = ENTRADAS / "referencia.pdf"
    catalogo = app.figuras_numeradas(pdf, 1, 3)
    cfg = app.Config(pdf=pdf, figuras=True, plantilla=app.cargar_plantilla(""))
    diapositivas = app.convertir_diapositivas([
        {"titulo": "Antes y después", "pagina": 1, "figura_id": "[F1.1], F1.2, F1.1, F3.1", "puntos": ["x"]},
        {"titulo": "Solo figuras", "pagina": 1, "figura_id": "F1.1, F1.2", "puntos": []},
    ])
    app.asignar_figuras(diapositivas, cfg)
    primera, segunda = diapositivas
    comprobar(primera.figura == catalogo["F1.1"].huella and primera.figuras_extra == [catalogo["F1.2"].huella],
              "pide dos de la misma página, sin repetir ni mezclar páginas")
    comprobar(segunda.figura == 0 and segunda.figuras_extra == [], "y cada figura va a una sola diapositiva")

    guion = app.Guion(titulo="t", diapositivas=[primera])
    vuelta = app.json_a_guion(app.guion_a_json(guion)).diapositivas[0]
    comprobar(vuelta.figuras_extra == primera.figuras_extra, "las extra viajan en el JSON del guion")
    comprobar(app.json_a_guion(app.guion_a_json(app.Guion(titulo="t", diapositivas=[
        app.Diapositiva(titulo="u", figura=5)]))).diapositivas[0].figuras_extra == [],
              "y sin ellas no se escribe nada")

    def imagenes(constructor, titulo):
        for diapositiva in constructor.presentacion.slides:
            if any(f.has_text_frame and titulo in f.text_frame.text for f in diapositiva.shapes):
                return [f for f in diapositiva.shapes if f.shape_type == MSO_SHAPE_TYPE.PICTURE]
        return []

    constructor = app.ConstructorPptx(cfg)
    constructor.construir(app.Guion(titulo="t", diapositivas=[primera]))
    fotos = imagenes(constructor, "Antes y después")
    comprobar(constructor.figuras_puestas == 2 and len(fotos) == 2, f"se colocan las dos ({len(fotos)})")
    a, b = fotos
    separadas = a.left + a.width <= b.left or b.left + b.width <= a.left \
        or a.top + a.height <= b.top or b.top + b.height <= a.top
    ancho_diapositiva = constructor.presentacion.slide_width
    comprobar(separadas and all(f.left >= 0 and f.left + f.width <= ancho_diapositiva for f in fotos),
              "sin pisarse y dentro de la diapositiva")
    sin_texto = app.Diapositiva(titulo="Solo figuras", pagina=1, figura=primera.figura,
                                figuras_extra=list(primera.figuras_extra))
    constructor = app.ConstructorPptx(cfg)
    constructor.construir(app.Guion(titulo="t", diapositivas=[sin_texto]))
    comprobar(len(imagenes(constructor, "Solo figuras")) == 2, "también sin texto")
    hueco = app.Config(pdf=pdf, figuras=True, figuras_hueco=True, plantilla=app.cargar_plantilla(""))
    constructor = app.ConstructorPptx(hueco)
    constructor.construir(app.Guion(titulo="t", diapositivas=[primera]))
    comprobar(constructor.figuras_puestas == 2, "y en modo hueco, dos huecos")


def prueba_marcadores_reales() -> None:
    """Título y cuerpo son marcadores de PowerPoint, no cuadros sueltos; ninguno queda vacío."""
    print("\n38 bis 3) Marcadores de posición reales")
    from pptx.enum.shapes import PP_PLACEHOLDER as TIPO

    guion = app.Guion(titulo="Redes", cierre_titulo="Ideas", cierre_puntos=["Una"], diapositivas=app.convertir_diapositivas([
        {"titulo": "Bloque", "tipo": "seccion"},
        {"titulo": "Contenido", "puntos": ["Primero", "Segundo"]},
        {"titulo": "Código", "codigo": "int x;", "puntos": ["Antes"]},
        {"titulo": "Dos", "tipo": "dos_columnas", "subtitulo": "A|B",
         "puntos": [{"texto": "a", "columna": 0}, {"texto": "b", "columna": 1}]},
    ]))
    cfg = app.Config(plantilla=app.cargar_plantilla(""), cierre=True, indice=True)
    constructor = app.ConstructorPptx(cfg)
    constructor.construir(guion)
    lista = list(constructor.presentacion.slides)
    comprobar(lista[0].shapes.title is not None and "Redes" in lista[0].shapes.title.text_frame.text,
              "la portada tiene su título en el marcador de título")

    contenido = [d for d in lista if d.shapes.title is not None and d.shapes.title.text_frame.text == "Contenido"]
    comprobar(len(contenido) >= 1, "se encuentra la diapositiva de contenido")
    cuerpos = [f for f in contenido[-1].placeholders if f.placeholder_format.type in (TIPO.BODY, TIPO.OBJECT)]
    comprobar(len(cuerpos) == 1 and "Primero" in cuerpos[0].text_frame.text, "el texto va en el marcador de contenido")
    comprobar(not [f for d in lista for f in d.placeholders if not f.text_frame.text.strip()], "ningún marcador queda vacío")
    antes = [d for d in lista if d.shapes.title is not None and d.shapes.title.text_frame.text == "Código"]
    comprobar(len(antes) == 1, "las de código también llevan título de verdad")
    pie = [f for f in contenido[-1].shapes if f.has_text_frame and f.name.startswith("TextBox") and "ISA" in f.text_frame.text
           or f.has_text_frame and "Rafael" in f.text_frame.text]
    comprobar(not any(f.is_placeholder for f in pie), "el pie y el número siguen siendo cuadros sueltos")

    # Con un .pptx propio: se heredan sus diseños, y si no tiene uno válido, se cae a cuadros.
    base = SALIDAS / "base_marcadores.pptx"
    app.Presentation().save(str(base))
    plantilla = app.cargar_plantilla("")
    plantilla.datos["base_pptx"] = str(base)
    constructor = app.ConstructorPptx(app.Config(plantilla=plantilla))
    constructor.construir(app.Guion(titulo="t", diapositivas=app.convertir_diapositivas([
        {"titulo": "Uno", "puntos": ["Primero"]}])))
    titulos = [d.shapes.title.text_frame.text for d in constructor.presentacion.slides if d.shapes.title is not None]
    comprobar("Uno" in titulos, f"con un .pptx base también hay marcadores ({titulos})")
    # Plantilla sin ningún diseño con título: todo en cuadros, sin fallar.
    sin = app.Presentation()
    for diseno in list(sin.slide_layouts):
        for forma in list(diseno.placeholders):
            forma._element.getparent().remove(forma._element)  # noqa: SLF001
    constructor = app.ConstructorPptx(app.Config(plantilla=app.cargar_plantilla("")))
    constructor.presentacion = sin
    constructor._disenos = {}  # noqa: SLF001
    constructor.construir(app.Guion(titulo="t", diapositivas=app.convertir_diapositivas([
        {"titulo": "Uno", "puntos": ["Primero"]}])))
    comprobar(any("Uno" in f.text_frame.text for d in sin.slides for f in d.shapes if f.has_text_frame),
              "sin diseños con título, cae a cuadros de texto sin fallar")


def prueba_claves_en_los_errores() -> None:
    """Un texto con pinta de clave no se repite en el mensaje de error."""
    print("\n38 bis 6) Las claves no salen en los errores")
    os.environ.setdefault("ANTHROPIC_API_KEY", "sk-ant-de-prueba")
    for pasada, se_repite in (("abc123def456ghi789jkl012mno", False), ("DEPARTAMENTO", True)):
        try:
            app.elegir_clave(pasada)
            texto = ""
        except app.ErrorDeUso as exc:
            texto = str(exc)
        comprobar(bool(texto) and (pasada in texto) is se_repite,
                  f"{'un nombre mal escrito sí' if se_repite else 'una clave desconocida no'} se repite")


def prueba_erratas_del_original() -> None:
    """Valores imposibles en el PDF (IP, máscara, fecha, puerto): se avisa, sin corregir."""
    import logging

    print("\n38 bis 5) Erratas del original")

    def hallar(texto: str) -> list[str]:
        return [e.fragmento for e in app.buscar_erratas({1: texto})]

    comprobar(hallar("La dirección IP 10.255.255.2555 es del host") == ["10.255.255.2555"], "un octeto de 2555")
    comprobar(hallar("Red 192.168.1.0/33") == ["192.168.1.0/33"], "un prefijo /33")
    comprobar(hallar("máscara 255.255.255.250") == ["255.255.255.250"], "una máscara imposible")
    comprobar(hallar("máscara 255.255.255.248 y red 10.0.0.1/24") == [], "las válidas no se señalan")
    comprobar(hallar("versión 1.2.3.4567 del programa") == [], "una versión no es una dirección")
    comprobar(hallar("construcción 2024.10.3.12") == [], "ni una fecha de compilación")
    comprobar(hallar("el 31/04/2020") == ["31/04/2020"], "el 31 de abril no existe")
    comprobar(hallar("el 13/13/2020") == ["13/13/2020"], "ni el mes 13")
    comprobar(hallar("el 12/25/2020 y el 25/12/2020") == [], "las dos lecturas de una fecha valen")
    comprobar(hallar("el puerto 70000 y el puerto 8080") == ["puerto 70000"], "un puerto de 70000")
    comprobar(hallar("10.255.255.2555 y otra vez 10.255.255.2555") == ["10.255.255.2555"], "sin repetidos")
    erratas = app.buscar_erratas({3: "nada", 17: "IP 10.255.255.2555"})
    comprobar(erratas[0].pagina == 17, "dice en qué página está")

    registros: list[logging.LogRecord] = []

    class Captura(logging.Handler):
        def emit(self, registro: logging.LogRecord) -> None:
            registros.append(registro)

    captura = Captura(level=logging.WARNING)
    app.log.addHandler(captura)
    try:
        n = app.avisar_de_erratas({17: "IP 10.255.255.2555"})
    finally:
        app.log.removeHandler(captura)
    textos = " ".join(r.getMessage() for r in registros)
    comprobar(n == 1 and "pág. 17" in textos and "10.255.255.2555" in textos, "el aviso lo cuenta y lo localiza")
    comprobar("no se han corregido" in textos, "y dice que no se ha tocado nada")
    comprobar(app.avisar_de_erratas({1: "todo en orden"}) == 0, "sin erratas, sin aviso")


def prueba_lotes_en_paralelo() -> None:
    """Los lotes se redactan a la vez con plan, en orden y sin perder cuentas ni caché."""
    import threading

    print("\n38 bis 4) Lotes en paralelo")
    pdf = ENTRADAS / "apunte.pdf"
    info = app.analizar_pdf(pdf)
    ClienteFalso.libreto_global = []  # pruebas anteriores pueden haber dejado fallos preparados

    def cfg(**cambios):
        base = dict(pdf=pdf, modo="texto", cache=False, historial=False, paginas_por_lote=1,
                    planificar=True, verificar=False, indice=False, cierre=False)
        return app.Config(**{**base, **cambios})

    comprobar(app.lotes_a_la_vez(cfg(), 3, True) == 3, "automático con plan: tres a la vez")
    comprobar(app.lotes_a_la_vez(cfg(), 3, False) == 1, "automático sin plan: uno a uno (no sabrían qué han contado los otros)")
    comprobar(app.lotes_a_la_vez(cfg(), 1, True) == 1, "con un solo lote pendiente, no hay nada que paralelizar")
    comprobar(app.lotes_a_la_vez(cfg(lotes_paralelo=2), 5, False) == 2, "un número fijado a mano manda")
    comprobar(app.lotes_a_la_vez(cfg(lotes_paralelo=99), 9, True) == app.MAX_LOTES_PARALELO, "y no pasa del tope")
    comprobar(app.lotes_a_la_vez(cfg(lotes_paralelo=1), 5, True) == 1, "1 = siempre uno a uno")

    # Cuántas llamadas de lote coinciden en el tiempo, y en qué orden salen las diapositivas.
    original = MensajesFalsos.create
    activas = {"ahora": 0, "maximo": 0}
    cerrojo = threading.Lock()

    def lenta(self, **kwargs):  # noqa: ANN001, ANN003
        esquema = kwargs["output_config"]["format"]["schema"]["properties"]
        es_lote = "diapositivas" in esquema and "titulo" not in esquema
        if es_lote:
            with cerrojo:
                activas["ahora"] += 1
                activas["maximo"] = max(activas["maximo"], activas["ahora"])
            time.sleep(0.25)
        try:
            return original(self, **kwargs)
        finally:
            if es_lote:
                with cerrojo:
                    activas["ahora"] -= 1

    MensajesFalsos.create = lenta
    try:
        def generar(**cambios):
            activas.update(ahora=0, maximo=0)
            cliente = ClienteFalso()
            configuracion = cfg(**cambios)
            inicio = time.monotonic()
            guion = app.generar_guion(cliente, configuracion, info, "texto")
            return guion, cliente, configuracion, time.monotonic() - inicio

        en_serie, _, _, t_serie = generar(lotes_paralelo=1)
        maximo_serie = activas["maximo"]
        a_la_vez, cliente, configuracion, t_paralelo = generar()
        comprobar(maximo_serie == 1, f"uno a uno: nunca dos a la vez ({maximo_serie})")
        comprobar(activas["maximo"] >= 2, f"con plan: varios a la vez ({activas['maximo']})")
        comprobar(t_paralelo < t_serie, f"y se tarda menos ({t_paralelo:.2f} s frente a {t_serie:.2f} s)")
        # El modelo simulado numera «Bloque N» por orden de llegada de las llamadas, y en paralelo
        # ese orden depende de los hilos (en Python 3.14 cambia de una vez a otra): se compara el
        # título sin ese número, y las páginas y los tipos, que son los que marca el PDF.
        def forma(guion):  # noqa: ANN001, ANN202
            return [(re.sub(r"Bloque \d+", "Bloque", d.titulo), d.pagina, d.tipo) for d in guion.diapositivas]

        comprobar(forma(a_la_vez) == forma(en_serie), "el guion sale igual y en el mismo orden")
        lotes_pedidos = sum(1 for ll in cliente.llamadas
                            if "diapositivas" in ll["output_config"]["format"]["schema"]["properties"]
                            and "titulo" not in ll["output_config"]["format"]["schema"]["properties"])
        comprobar(configuracion.contador.llamadas == len(cliente.llamadas),
                  f"el contador suma todas las llamadas ({configuracion.contador.llamadas} de {len(cliente.llamadas)})")
        comprobar(lotes_pedidos == len(app.partir_en_lotes(info.paginas, 1, None)), f"un lote por llamada ({lotes_pedidos})")

        # Con caché: lo pagado a la vez queda guardado y la segunda vez no llama.
        app.vaciar_cache()
        _, primera, _, _ = generar(cache=True)
        _, segunda, _, _ = generar(cache=True)
        de_lote = lambda c: sum(1 for ll in c.llamadas  # noqa: E731
                                if "titulo" not in ll["output_config"]["format"]["schema"]["properties"]
                                and "diapositivas" in ll["output_config"]["format"]["schema"]["properties"])
        comprobar(de_lote(primera) >= 2 and de_lote(segunda) == 0,
                  f"la caché guarda lo redactado a la vez ({de_lote(primera)} lotes y luego {de_lote(segunda)})")

        # Un fallo en un lote: se avisa, y lo que ya llegó no se pierde.
        activas.update(ahora=0, maximo=0)
        cliente = ClienteFalso()
        ClienteFalso.libreto_global = []
        cliente.libreto = ["bien", "rechazo"]  # el plan sale bien («bien» no es un fallo); el primer lote, rechazado
        try:
            app.generar_guion(cliente, cfg(), info, "texto")
            comprobar(False, "un rechazo debería cortar la conversión")
        except app.ErrorDeUso:
            comprobar(True, "un lote rechazado corta la conversión con un error claro")
    finally:
        MensajesFalsos.create = original


def prueba_maximo_y_revision() -> None:
    """Máximo automático, diapositivas repetidas y accesibilidad."""
    print("\n38 ter) Máximo automático, repetidas y accesibilidad")
    pdf = ENTRADAS / "referencia.pdf"
    comprobar(app.tope_de(app.Config(max_diapositivas=7)) == 7, "un máximo fijado manda")
    auto = app.Config(pdf=pdf, max_diapositivas=0)
    comprobar(app.tope_de(auto, 18) == 54 and app.tope_de(auto) >= 12, "el automático sale de las páginas")
    info = app.analizar_pdf(pdf)
    comprobar(not app.prever_diapositivas(auto, info).recortado, "en automático no se avisa de recorte")
    puntos = ["El protocolo orientado a conexión garantiza entrega ordenada mediante acuses"]
    guion = app.Guion(diapositivas=app.convertir_diapositivas([
        {"titulo": "TCP", "puntos": puntos}, {"titulo": "tcp", "puntos": puntos},
        {"titulo": "UDP", "puntos": ["Datagramas sin conexión ni garantías, con cabecera corta y rápida de procesar siempre"]},
    ]))
    comprobar(app.diapositivas_repetidas(guion.diapositivas) == [(1, 2)], "detecta la repetida")
    avisos = app.revisar_accesibilidad(guion, app.cargar_plantilla(""))
    comprobar(len(avisos) == 1 and "1 y 2" in avisos[0], f"avisa de títulos iguales ({avisos})")
    comprobar(round(app.contraste("000000", "FFFFFF")) == 21, "calcula bien el contraste")


def prueba_maximo_orientativo() -> None:
    """Un máximo corto no deja fuera ningún lote ni recorta: solo avisa."""
    print("\n38 ter b) El máximo de diapositivas es orientativo")
    pdf = ENTRADAS / "apunte.pdf"
    info = app.analizar_pdf(pdf)
    ClienteFalso.libreto_global = []
    avisos: list[str] = []
    oyente = logging.Handler()
    oyente.emit = lambda registro: avisos.append(registro.getMessage())
    registro = sys.modules[app.generar_guion.__module__].log
    registro.addHandler(oyente)
    try:
        for lotes_paralelo in (1, 0):
            cliente = ClienteFalso()
            cfg = app.Config(pdf=pdf, modo="texto", cache=False, historial=False, paginas_por_lote=1,
                             planificar=True, verificar=False, indice=False, cierre=False,
                             max_diapositivas=1, lotes_paralelo=lotes_paralelo)
            guion = app.generar_guion(cliente, cfg, info, "texto")
            paginas = {d.pagina for d in guion.diapositivas}
            comprobar(len(guion.diapositivas) > 1 and info.paginas in paginas,
                      f"llega hasta la última página ({len(guion.diapositivas)} diapositivas, {sorted(paginas)})")
    finally:
        registro.removeHandler(oyente)
    comprobar(any("más que el máximo de 1" in a for a in avisos), "y avisa de cuántas salen de más")


def prueba_unir_traducir_comparar() -> None:
    """Unir PDF, traducir un guion y comparar modelos, sin llamar a la API."""
    print("\n38 quater) Unir, traducir y comparar")
    pdf = ENTRADAS / "referencia.pdf"
    paginas = app.analizar_pdf(pdf).paginas
    unido = app.unir_pdfs([pdf, pdf], SALIDAS / "unido.pdf")
    comprobar(app.analizar_pdf(unido).paginas == 2 * paginas, "el unido tiene las páginas de los dos")

    guion = app.Guion(titulo="Redes", indice=["Redes"], diapositivas=app.convertir_diapositivas([
        {"titulo": "Redes", "puntos": ["Puerto"], "codigo": "int x;"},
    ]))
    original, pedidos = app.llamar_modelo, []

    def falso(*_a, contenido, **_k):
        textos = json.loads(contenido[0]["text"])
        pedidos.extend(textos)
        return {"traducciones": [t.upper() for t in textos]}

    app.llamar_modelo = falso
    try:
        cfg = app.Config()
        app.traducir_guion(None, cfg, guion, "inglés")
        d = guion.diapositivas[0]
        comprobar((guion.titulo, d.titulo, d.puntos[0].texto) == ("REDES", "REDES", "PUERTO"), "traduce los textos")
        comprobar(d.codigo == "int x;" and cfg.idioma == "inglés", "deja el código y marca el idioma")
        comprobar(sorted(pedidos) == ["Puerto", "Redes"], f"cada texto se pide una vez ({pedidos})")
        app.llamar_modelo = lambda *_a, **_k: {"traducciones": []}
        try:
            app.traducir_guion(None, cfg, guion, "francés")
            comprobar(False, "rechaza una traducción incompleta")
        except app.ErrorDeUso:
            comprobar(guion.titulo == "REDES", "rechaza una traducción incompleta sin tocar nada")
    finally:
        app.llamar_modelo = original

    anterior, vistos = app.convertir_uno, []

    def convertir(cfg):
        vistos.append((cfg.modelo, cfg.salida.name))
        return app.ResultadoDeFichero(pdf=cfg.pdf, salida=cfg.salida, diapositivas=3, coste=0.1)

    app.convertir_uno = convertir
    try:
        app.comparar_conversion(app.Config(pdf=pdf), ["claude-sonnet-5-5", "claude-opus-5-5"])
    finally:
        app.convertir_uno = anterior
    comprobar([m for m, _ in vistos] == ["claude-sonnet-5-5", "claude-opus-5-5"] and vistos[0][1] != vistos[1][1], f"dos ficheros ({vistos})")


def prueba_texto_y_modificar() -> None:
    """Markdown a PDF y modificar un guion con palabras, sin API."""
    print("\n38 quinquies) Texto como entrada y cambios con palabras")
    md = SALIDAS / "apunte.md"
    md.write_text("# Redes\n\nUn párrafo largo " + "con palabras " * 80 + "\n\n- uno\n- dos\n\n```\nint x;\n```\n", encoding="utf-8")
    pdf = app.texto_a_pdf(md)
    texto = app.texto_de_pagina(app.abrir_pdf(pdf), 0)
    comprobar(pdf.suffix == ".pdf" and "Redes" in texto and "uno" in texto and "int x;" in texto, "el Markdown pasa a PDF")
    comprobar(app.analizar_pdf(pdf).paginas == 1, "con una sola página")
    vacio = SALIDAS / "vacio.txt"
    vacio.write_text("  \n", encoding="utf-8")
    try:
        app.texto_a_pdf(vacio)
        comprobar(False, "rechaza un texto vacío")
    except app.ErrorDeUso:
        comprobar(True, "rechaza un texto vacío")

    guion = app.Guion(diapositivas=app.convertir_diapositivas([
        {"titulo": "Uno", "pagina": 4, "puntos": ["a"]},
        {"titulo": "Código", "puntos": ["b"], "codigo": "x=1", "lenguaje": "python"},
    ]))
    original, ordenes = app.llamar_modelo, []

    def falso(*_a, contenido, **_k):
        ordenes.append(contenido[0]["text"])
        return {"diapositiva": {"tipo": "contenido", "titulo": "¿Uno?", "subtitulo": "", "puntos": [{"texto": "a", "nivel": 0, "columna": 0}],
                                "codigo": "", "lenguaje": "", "tabla": [], "remate": "", "notas": "", "pagina": 0, "figura_id": ""}}

    app.llamar_modelo = falso
    try:
        hechas = app.modificar_guion(None, app.Config(), guion, "títulos como pregunta")
    finally:
        app.llamar_modelo = original
    comprobar(hechas == 1 and len(ordenes) == 1, f"solo toca las de texto ({hechas})")
    comprobar(guion.diapositivas[0].titulo == "¿Uno?" and guion.diapositivas[0].pagina == 4, "cambia el título y conserva la página")
    comprobar(guion.diapositivas[1].codigo == "x=1", "no toca el código")


def prueba_fase_uno() -> None:
    """Caché ligada a las instrucciones, registro en fichero e informe de lo que falta."""
    print("\n35) Caché, registro e informe de lo que queda fuera")
    from dataclasses import replace as cambiar

    pdf = ENTRADAS / "codigo.pdf"
    info = app.analizar_pdf(pdf)
    cfg = app.Config(pdf=pdf, plantilla=app.cargar_plantilla(""))

    antes = app.clave_de_conversion(cfg, info, "texto")
    original = app.prompt_sistema
    app.prompt_sistema = lambda c: original(c) + " regla nueva"
    try:
        comprobar(app.clave_de_conversion(cfg, info, "texto") != antes,
                  "cambiar las instrucciones invalida la caché")
    finally:
        app.prompt_sistema = original
    comprobar(app.clave_de_conversion(cfg, info, "texto") == antes, "y sin cambios, no")

    carpeta, maximo, nivel = app.carpeta_de_registros, app.MAX_REGISTROS, app.log.level
    app.carpeta_de_registros = lambda: SALIDAS / "registros"
    app.MAX_REGISTROS = 2
    app.log.setLevel("INFO")
    try:
        rutas = []
        for i in range(3):
            try:
                with app.RegistroEnFichero(f"mi apunte/{i}") as registro:
                    app.log.info("paso %d", i)
                    rutas.append(registro.ruta)
                    if i == 2:
                        raise ValueError("algo ha fallado")
            except ValueError:
                pass
        texto = rutas[2].read_text(encoding="utf-8")
        comprobar("paso 2" in texto and "algo ha fallado" in texto and "Traceback" in texto,
                  "el registro guarda los pasos y la traza del fallo")
        comprobar("paso 1" not in texto, "cada conversión, su fichero")
        comprobar(len(list((SALIDAS / "registros").glob("*.log"))) == 2, "y solo quedan los últimos")
    finally:
        app.carpeta_de_registros, app.MAX_REGISTROS = carpeta, maximo
        app.log.setLevel(nivel)

    comprobar(app._rangos([5, 3, 4, 17, 3]) == "3-5, 17", "las páginas se escriben por tramos")
    una = [app.Diapositiva(titulo="Solo el listado", pagina=1, puntos=[app.Punto("a")])]
    fuera = "\n".join(app.lo_que_queda_fuera(una, cfg, set()))
    comprobar("Tablas: 1 (pág. 3)" in fuera and "Listados" in fuera, f"dice qué no ha entrado ({fuera!r})")
    comprobar("Figuras" not in fuera, "sin figuras pedidas, no habla de ellas")
    con = cambiar(cfg, pdf=ENTRADAS / "referencia.pdf", figuras=True)
    fuera = "\n".join(app.lo_que_queda_fuera([app.Diapositiva(titulo="A", pagina=1)], con, set()))
    comprobar("Figuras: 3 (pág. 1, 3)" in fuera, f"las figuras sin colocar, con su página ({fuera!r})")
    todo = app.ConstructorPptx(con)
    todo.construir(app.Guion(titulo="t", diapositivas=[
        app.Diapositiva(titulo=t, pagina=p, puntos=[app.Punto("x")]) for t, p in (("A", 1), ("B", 1), ("C", 3))
    ]))
    comprobar(not any(x.startswith("Figuras") for x in todo.fuera), f"y si se colocan, no ({todo.fuera})")

    comprobar(app.es_un_indice([["1", "Introducción", "2"], ["2", "Ecuaciones", "2"], ["3", "Figuras", "3"]]), "un índice con páginas no es una tabla de datos")
    comprobar(not app.es_un_indice([["k", "y(k)", "u(k)"], ["0", "0.000", "1.000"], ["1", "0.632", "0.368"]]), "una tabla de datos no es un índice")
    comprobar(not app.es_un_indice([["Ciudad", "Pais", "Año"], ["1", "Madrid", "9"], ["2", "Roma", "3"]]), "pasar de página hacia atrás no es un índice")
    referencia = RAIZ / "referencia" / "Referencia_pruebas_tecnologia.pdf"
    if referencia.exists():
        sola = cambiar(cfg, pdf=referencia, figuras=True)
        fuera = app.lo_que_queda_fuera([app.Diapositiva(titulo=str(p), pagina=p) for p in range(1, 8)], sola, set())
        figuras_fuera = next((x for x in fuera if x.startswith("Figuras")), "")
        comprobar(figuras_fuera.startswith("Figuras: 5 "), f"las cinco figuras del PDF cuentan y las ecuaciones no ({figuras_fuera!r})")
        tablas_fuera = next((x for x in fuera if x.startswith("Tablas")), "")
        # El número de tablas de la p. 4 depende de la versión de PyMuPDF; lo que importa es la p. 1.
        comprobar("pág. 4" in tablas_fuera and not re.search(r"pág\. (?:\d+, )*1\b", tablas_fuera), f"ni el índice como tabla perdida ({tablas_fuera!r})")

    import referencia

    hallado = referencia.resumen(referencia.SINTETICO)
    comprobar(not referencia.diferencias(referencia.ESPERADO_SINTETICO, hallado),
              f"el documento de referencia sale como se espera ({hallado})")
    orden = app.ordenar_para_repartir(app.figuras_de_pagina(referencia.SINTETICO, 1), 2)
    comprobar(orden[0].caja[1] < orden[1].caja[1], "con sus dos figuras de arriba abajo")


if __name__ == "__main__":
    # Partimos de cero: si quedan ficheros de una ejecución anterior, el script
    # no los sobrescribe (escribe nombre-1.pptx) y las comprobaciones fallarían.
    import shutil

    shutil.rmtree(SALIDAS, ignore_errors=True)
    SALIDAS.mkdir(exist_ok=True)

    prueba_conversion_completa()
    prueba_desde_guion()
    prueba_modo_texto_y_rango()
    prueba_escaneado_y_figuras()
    prueba_extraccion_de_figuras()
    prueba_reintentos_y_truncado()
    prueba_errores()
    prueba_varias_claves()
    prueba_revision_del_guion()
    prueba_coste_limites_y_perfiles()
    prueba_huecos_de_figura()
    prueba_figuras_vectoriales_en_svg()
    prueba_repesca_de_paginas()
    prueba_verificacion_contra_origen()
    prueba_modo_lote()
    prueba_cache()
    prueba_carpeta()
    prueba_figura_propia()
    prueba_salidas_extra()
    prueba_historial()
    prueba_preguntas()
    prueba_bloques()
    prueba_rehacer()
    prueba_estimacion()
    prueba_catalogo_figuras()
    prueba_modelo_antiguo()
    prueba_listar_modelos()
    prueba_plantillas()
    prueba_crear_plantilla()
    prueba_carpeta_de_salidas()
    prueba_esquemas_de_la_api()
    prueba_idioma_de_las_notas()
    prueba_notas_en_app_de_pyinstaller()
    prueba_scripts_de_construccion()
    prueba_notas_que_fallan()
    prueba_fallos_ignorados_dejan_rastro()
    prueba_imagenes_originales()
    prueba_ecuaciones_de_word()
    prueba_codigo_y_tablas()
    prueba_desde_pptx()
    prueba_planificar()
    prueba_fase_uno()
    prueba_moodle_y_pdf()
    prueba_figuras_del_modelo()
    prueba_tabla_con_texto_encima()
    prueba_varias_figuras()
    prueba_marcadores_reales()
    prueba_lotes_en_paralelo()
    prueba_claves_en_los_errores()
    prueba_erratas_del_original()
    prueba_maximo_y_revision()
    prueba_maximo_orientativo()
    prueba_unir_traducir_comparar()
    prueba_texto_y_modificar()
    prueba_ecuaciones_en_linea()
    prueba_agrupar_ecuaciones()
    prueba_ecuaciones_editables()
    prueba_ecuaciones_en_conversion_normal()
    prueba_formulas_en_el_texto()
    prueba_formulas_repetidas_y_separadores()
    prueba_figuras_de_formulas_y_rotulos()
    prueba_pares_banda_y_recortes()
    prueba_figuras_por_afinidad()
    prueba_figura_tras_la_que_la_comenta()
    prueba_figuras_completas_y_svg()
    prueba_recortes_de_ecuaciones()
    prueba_titulo_propio_y_figuras_sin_inventar()
    prueba_cambiar_ecuaciones_sin_repetir()
    prueba_notas_que_faltan()

    print("\n" + "═" * 70)
    if FALLOS:
        print(f"  {len(FALLOS)} COMPROBACIÓN(ES) FALLIDA(S):")
        for f in FALLOS:
            print(f"   · {f}")
        raise SystemExit(1)
    print("  Todas las comprobaciones han pasado.")
