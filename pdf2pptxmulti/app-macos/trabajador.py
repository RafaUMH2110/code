"""
El trabajo pesado, fuera del hilo de la interfaz.

La conversión tarda minutos y hace llamadas de red: si se ejecutara en el hilo
de la interfaz, la ventana se quedaría congelada y macOS mostraría la rueda de
colores. Aquí va en un `QThread`; la comunicación con la ventana es solo por
señales, que Qt entrega al hilo de la interfaz de forma segura.
"""

from __future__ import annotations

import contextlib
import io
import logging
import re
import sys
import threading
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Signal, Slot

import diagnostico
from motor import pdf_a_pptx as nucleo

# Líneas del registro que marcan un paso: «→ lote 2/5 (págs. 13-24)»
PATRON_PASO = re.compile(r"^→\s*(.+)$")


@dataclass(slots=True)
class Peticion:
    """Todo lo que hace falta para una conversión. Lo rellena la ventana."""

    # convertir | guion | desde_guion | crear_plantilla | montar | copiar (PDF de un PowerPoint)
    tarea: str = "convertir"
    guion_objeto: Any = None  # guion ya en memoria, para «montar» tras repasarlo
    parar_en_guion: bool = False  # devolver el guion para repasarlo antes de montar
    pdf: Path | None = None
    guion: Path | None = None  # para desde_guion
    origen_plantilla: Path | None = None  # para crear_plantilla
    nombre_plantilla: str = ""
    salida: Path | None = None
    guardar_guion: bool = False
    # Parámetros del motor
    modelo: str = ""
    orden: str = ""  # el cambio en lenguaje natural, para la tarea «modificar»
    comparar_con: str = ""  # el segundo modelo, para la tarea «comparar»
    effort: str = "high"
    max_tokens: int = 16_000
    # Propios de OpenAI y Google; en su valor neutro no se envían.
    detalle_pdf: str = "auto"
    verbosidad: str = "auto"
    servicio: str = "estandar"
    modo_pro: bool = False
    modo: str = "auto"
    paginas: tuple[int, int] | None = None
    paginas_por_lote: int = 12
    max_diapositivas: int = 30
    idioma: str = "español"
    publico: str = ""
    tono: str = ""
    notas: bool = True
    indice: bool = True
    cierre: bool = True
    figuras: bool = False
    figuras_hueco: bool = False
    figuras_vectoriales: bool = False
    extras: list[str] = field(default_factory=list)  # ver nucleo.EXTRAS
    planificar: bool = False  # una llamada previa que reparte el contenido
    verificar: bool = True  # contrastar cifras y siglas con el PDF y avisar de erratas
    lotes_paralelo: int = 0  # lotes a la vez; 0 = automático
    ecuaciones_editables: bool = False  # las fórmulas, como ecuaciones de PowerPoint
    preguntas: int = 0  # preguntas de repaso por bloque
    preguntas_destino: str = "diapositivas"  # diapositivas | documento | ambos
    historial: bool = True
    cache: bool = True  # reutilizar y guardar lo ya generado
    regenerar: bool = False  # empezar de cero: olvida lo guardado de esta conversión
    modo_lote: bool = False  # mandar por la Batch API: mitad de precio, sin prisa
    tope_coste: float = 0.0  # parar si el gasto llega a X $ (0 = sin tope)
    # Segundos ya gastados en consultas antes de montar: al repasar el guion la
    # conversión se parte en dos, y el tiempo del repaso no cuenta.
    segundos_previos: float = 0.0
    # Bloques temáticos decididos antes de generar (ver DialogoBloques).
    bloques: list[str] = field(default_factory=list)
    # Decisiones de la galería de figuras, por huella (ver galeria.py).
    figuras_excluidas: set[int] = field(default_factory=set)
    figuras_elegidas: dict[int, int] = field(default_factory=dict)
    instrucciones: str = ""
    plantilla: str = ""
    color: str = ""
    contrasena: str = ""
    # Entorno
    clave_api: str = ""
    autoria: dict[str, str] = field(default_factory=dict)
    carpeta_plantillas: Path | None = None
    carpeta_salidas: Path | None = None


class RecogeAvisos:
    """
    Reúne los avisos que el motor deja en el registro, agrupados.

    El motor avisa con `log.warning`, una línea por llamada: «⚠ título» y, debajo,
    líneas con sangría que lo detallan. Aquí se juntan en `{"titulo", "detalles"}`
    para que la ventana los enseñe en una tarjeta y no solo perdidos en el registro.
    """

    def __init__(self) -> None:
        self.avisos: list[dict[str, Any]] = []
        self._abierto = False

    def anotar(self, nivel: int, linea: str) -> None:
        if nivel < logging.WARNING:
            self._abierto = False
            return
        if not linea.strip():
            return
        if linea.startswith("⚠"):
            self.avisos.append({"titulo": linea.lstrip("⚠ ").strip(), "detalles": []})
            self._abierto = True
        elif linea.startswith(" ") and self._abierto:
            sangria = len(linea) - len(linea.lstrip())
            self.avisos[-1]["detalles"].append(linea.rstrip()[min(sangria, 3):])
        else:
            self.avisos.append({"titulo": linea.strip(), "detalles": []})
            self._abierto = False


class PuenteRegistro(logging.Handler):
    """Lleva lo que el motor escribe en el registro hasta la interfaz."""

    def __init__(self, trabajador: Trabajador) -> None:
        super().__init__(level=logging.INFO)
        self.trabajador = trabajador

    def emit(self, registro: logging.LogRecord) -> None:
        try:
            texto = self.format(registro)
        except Exception:  # noqa: BLE001 - un fallo al formatear no debe parar nada
            self.handleError(registro)  # lo anota en stderr, como hace `logging`; no relanza
            return
        for linea in texto.splitlines():
            self.trabajador.registro.emit(linea)
            self.trabajador.recogedor.anotar(registro.levelno, linea)
            if PATRON_PASO.match(linea.strip()):
                self.trabajador.hechos += 1
                self.trabajador.paso.emit(
                    linea.strip()[1:].strip(), self.trabajador.hechos, self.trabajador.total
                )


class ComprobadorClave(QObject):
    """
    Pregunta a la API si una clave sirve, sin bloquear la ventana.

    Es una llamada corta, pero con la red de por medio puede tardar lo suyo,
    y una ventana congelada parece una ventana rota.
    """

    terminado = Signal(bool, str)  # (sirve, mensaje)

    def __init__(self, clave: str, proveedor: str = "") -> None:
        super().__init__()
        self.clave = clave
        self.proveedor = proveedor

    def ejecutar(self) -> None:
        try:
            sirve, mensaje = nucleo.comprobar_clave(self.clave, self.proveedor)
        except Exception as exc:  # noqa: BLE001 - comprobar nunca debe tumbar la app
            sirve, mensaje = False, f"No he podido comprobarla: {exc}"
        self.terminado.emit(sirve, mensaje)


def configuracion_de(p: Peticion) -> nucleo.Config:
    """
    Traduce una petición a la Config que entiende el motor.

    Está fuera de `Trabajador` porque el `Rehacedor` necesita exactamente la
    misma traducción: si se duplicara, una diapositiva rehecha podría salir
    con otra plantilla, otro público o otro idioma que el resto.
    """
    cfg = nucleo.Config(
        pdf=p.pdf,
        salida=p.salida,
        modelo=p.modelo or nucleo.MODELO,
        effort=p.effort or None,
        max_tokens=p.max_tokens,
        detalle_pdf=p.detalle_pdf,
        verbosidad=p.verbosidad,
        servicio=p.servicio,
        modo_pro=p.modo_pro,
        modo=p.modo,
        paginas=p.paginas,
        paginas_por_lote=p.paginas_por_lote,
        max_diapositivas=p.max_diapositivas,
        idioma=p.idioma,
        publico=p.publico,
        tono=p.tono,
        notas=p.notas,
        indice=p.indice,
        cierre=p.cierre,
        figuras=p.figuras,
        planificar=p.planificar,
        verificar=p.verificar,
        lotes_paralelo=p.lotes_paralelo,
        ecuaciones_editables=p.ecuaciones_editables,
        figuras_hueco=p.figuras_hueco,
        figuras_vectoriales=p.figuras_vectoriales,
        figuras_excluidas=set(p.figuras_excluidas),
        figuras_elegidas=dict(p.figuras_elegidas),
        instrucciones=p.instrucciones,
        bloques=list(p.bloques),
        extras=list(p.extras),
        preguntas=max(0, p.preguntas),
        preguntas_destino=p.preguntas_destino,
        historial=p.historial,
        cache=p.cache,
        modo_lote=p.modo_lote,
        tope_coste=p.tope_coste,
        plantilla=nucleo.cargar_plantilla(p.plantilla),
        color=p.color,
        contrasena=p.contrasena or None,
        clave=p.clave_api,
    )
    return cfg


def preparar_entorno(p: Peticion) -> None:
    """
    Aplica a los ajustes globales del motor lo que diga la petición.

    La comparten `Trabajador` y la cola de una carpeta (`cola.TrabajadorCola`):
    sin esto último, una cola ignoraba la autoría y las carpetas de plantillas y
    de salidas de las preferencias hasta que hubiera una conversión suelta antes.
    """
    # La clave NO se escribe en el entorno: pisar ANTHROPIC_API_KEY haría
    # que la lista de claves disponibles mostrara dos nombres con el mismo
    # valor. Va en Config.clave, que el motor acepta tal cual.
    if p.autoria:
        nucleo.AUTORIA.update(p.autoria)
    if p.carpeta_plantillas:
        nucleo.DIR_PLANTILLAS = p.carpeta_plantillas
    if p.carpeta_salidas:
        nucleo.DIR_SALIDAS = p.carpeta_salidas


class Rehacedor(QObject):
    """
    Pide otra versión de una diapositiva concreta, sin bloquear la ventana.

    Rehacer es una llamada corta —solo viaja la página de la que salió la
    diapositiva, no el documento entero—, pero sigue siendo la red, y el panel
    de repaso está abierto esperando: va en su propio hilo, como todo lo demás.
    """

    terminado = Signal(object)  # la Diapositiva rehecha
    fallo = Signal(str)

    def __init__(self, peticion: Peticion, diapositiva: Any, matiz: str, vecinas: list[str]) -> None:
        super().__init__()
        self.peticion = peticion
        self.diapositiva = diapositiva
        self.matiz = matiz
        self.vecinas = vecinas

    @Slot()
    def ejecutar(self) -> None:
        try:
            cfg = configuracion_de(self.peticion)
            if cfg.pdf is None:
                raise nucleo.ErrorDeUso("Hace falta el PDF de origen para rehacer una diapositiva.")
            info = nucleo.analizar_pdf(cfg.pdf, cfg.contrasena)
            modo = nucleo.decidir_modo(info, cfg.modo)
            nucleo.ajustar_max_tokens(cfg)
            cliente = nucleo.crear_cliente(cfg.clave, cfg.modelo)
            rehecha = nucleo.rehacer_diapositiva(
                cliente, cfg, self.diapositiva, self.matiz, self.vecinas, modo
            )
        except nucleo.ErrorDeUso as exc:
            self.fallo.emit(str(exc))
        except Exception as exc:  # noqa: BLE001 - rehacer nunca debe tumbar la app
            self.fallo.emit(f"No he podido rehacerla: {exc}")
        else:
            self.terminado.emit(rehecha)


class Trabajador(QObject):
    """Ejecuta una petición y va contando lo que pasa."""

    registro = Signal(str)  # una línea para el panel de registro
    paso = Signal(str, int, int)  # descripción, hechos, total
    terminado = Signal(dict)  # {"salida": Path, "diapositivas": int, ...}
    fallo = Signal(str)  # mensaje ya explicado
    detenido = Signal()  # cancelado por el usuario
    parado_por_coste = Signal(str)  # parado por el tope de coste, con el motivo

    def __init__(self, peticion: Peticion) -> None:
        super().__init__()
        self.peticion = peticion
        self._parar = threading.Event()
        self.total = 1
        self.hechos = 0
        self._cuenta = 0  # diapositivas del .pptx recién montado
        self._figuras = 0  # figuras del PDF puestas en él
        self._figuras_svg = 0  # y cuántas de ellas también como SVG
        self._vista: tuple[Any, Any] | None = None  # (guion, plantilla) montados
        self.recogedor = RecogeAvisos()
        self._inicio = 0.0  # cuándo empezó, para anotar la duración
        self._paginas = 0  # páginas del PDF, para el apunte del historial

    # ── Control ─────────────────────────────────────────────────────────────

    def cancelar(self) -> None:
        """Pide al motor que se detenga en el próximo punto de control."""
        self._parar.set()

    @property
    def cancelado(self) -> bool:
        return self._parar.is_set()

    # ── Ejecución ───────────────────────────────────────────────────────────

    def ejecutar(self) -> None:
        """Punto de entrada en el hilo de trabajo."""
        puente = PuenteRegistro(self)
        puente.setFormatter(logging.Formatter("%(message)s"))
        registro_motor = logging.getLogger("pdf_a_pptx")
        nivel_previo = registro_motor.level
        registro_motor.addHandler(puente)
        registro_motor.setLevel(logging.INFO)
        comienzo = time.monotonic()
        pdf = self.peticion.pdf
        fichero = nucleo.RegistroEnFichero(pdf.stem if pdf else self.peticion.tarea)
        fichero.__enter__()
        try:
            self._preparar_entorno()
            if self.peticion.tarea == "crear_plantilla":
                resultado = self._crear_plantilla()
            elif self.peticion.tarea == "desde_guion":
                resultado = self._desde_guion()
            elif self.peticion.tarea == "traducir":
                resultado = self._traducir()
            elif self.peticion.tarea == "modificar":
                resultado = self._modificar()
            elif self.peticion.tarea == "comparar":
                resultado = self._comparar()
            elif self.peticion.tarea == "copiar":
                resultado = self._copiar()
            elif self.peticion.tarea == "montar":
                resultado = self._montar_repasado()
            else:
                resultado = self._convertir()
            resultado["segundos"] = round(
                time.monotonic() - comienzo + self.peticion.segundos_previos
            )
            resultado["avisos"] = self.recogedor.avisos
            resultado["figuras"] = self._figuras
            resultado["figuras_svg"] = self._figuras_svg
            if self._vista is not None and resultado.get("salida") is not None:
                resultado["vista"] = self._vista
            self.terminado.emit(resultado)
        except nucleo.TopeDeCoste as exc:
            # Parada por el tope: no es un fallo ni una cancelación del usuario.
            self.parado_por_coste.emit(str(exc))
        except nucleo.Cancelado:
            self.detenido.emit()
        except nucleo.ErrorDeUso as exc:
            fichero.anotar("La conversión no ha terminado", exc)
            self.fallo.emit(str(exc))
        except Exception as exc:  # noqa: BLE001 - la app no debe cerrarse por esto
            fichero.anotar("Fallo inesperado", exc)
            logging.getLogger(__name__).exception("Fallo inesperado")
            self.fallo.emit(f"Fallo inesperado ({type(exc).__name__}): {exc}")
        finally:
            fichero.__exit__(None, None, None)
            registro_motor.removeHandler(puente)
            registro_motor.setLevel(nivel_previo)

    # ── Pasos ───────────────────────────────────────────────────────────────

    def _preparar_entorno(self) -> None:
        """Aplica a los ajustes globales del motor lo que diga la petición."""
        preparar_entorno(self.peticion)

    def _configuracion(self) -> nucleo.Config:
        """La Config de esta petición, con el botón de cancelar enchufado."""
        cfg = configuracion_de(self.peticion)
        cfg.cancelado = self._parar.is_set
        return cfg

    def _convertir(self) -> dict[str, Any]:
        """PDF → guion → .pptx (o solo el guion, si así se ha pedido)."""
        p = self.peticion
        if p.pdf is None:
            raise nucleo.ErrorDeUso("No has elegido ningún PDF.")
        cfg = self._configuracion()
        if cfg.pdf is None:  # ya se comprobó con p.pdf; esto tranquiliza al comprobador de tipos
            raise nucleo.ErrorDeUso("No has elegido ningún PDF.")

        info = nucleo.analizar_pdf(cfg.pdf, cfg.contrasena)
        modo = nucleo.decidir_modo(info, cfg.modo)
        lotes = nucleo.partir_en_lotes(info.paginas, cfg.paginas_por_lote, cfg.paginas)
        self._inicio = time.monotonic()
        self._paginas = info.paginas
        # Un paso por lote, uno para el marco y otro para el montaje.
        self.total = len(lotes) + 2
        self.registro.emit(
            f"PDF2PPTXMulti {nucleo.VERSION}"
            + ("  (empaquetada)" if getattr(sys, "frozen", False) else "")
        )
        self.registro.emit(self._entorno())
        self.registro.emit(
            f"PDF: {info.paginas} páginas, {info.megabytes:.1f} MB, "
            f"~{info.caracteres_por_pagina:.0f} caracteres por página"
        )

        if aviso := nucleo.aviso_notas(cfg):
            self.registro.emit(aviso)

        if p.regenerar:
            # Regeneración limpia: se borra lo guardado de esta misma conversión
            # (con estas opciones) y se pide todo a la API. Lo nuevo sí se guarda.
            # También lo guardado con «Ecuaciones editables» al revés: si no, se reaprovecharía.
            borrados = [
                nucleo.olvidar_conversion(
                    nucleo.clave_de_conversion(replace(cfg, ecuaciones_editables=marcada), info, modo)
                )
                for marcada in (False, True) if cfg.cache
            ]
            borrado = any(borrados)
            self.registro.emit(
                "↻ Regenerar: " + ("caché de esta conversión descartada; " if borrado else "")
                + "no se reutiliza nada de lo anterior."
            )

        cliente = nucleo.crear_cliente(cfg.clave, cfg.modelo)
        guion = nucleo.generar_guion(cliente, cfg, info, modo)

        ruta_guion = None
        if p.guardar_guion or p.tarea == "guion":
            # El guion acompaña a la presentación. Si no se ha indicado nombre,
            # se pasa solo el nombre del fichero (sin carpeta) para que
            # `resolver_salida` lo lleve a la carpeta de salidas, igual que al
            # .pptx; con la ruta completa del PDF se quedaría junto al PDF.
            destino = p.salida.with_suffix(".json") if p.salida else Path(cfg.pdf.with_suffix(".json").name)
            ruta_guion = nucleo.guardar_guion(
                guion, nucleo.en_carpeta_json(nucleo.resolver_salida(destino, cfg.pdf.with_suffix(".json")))
            )
            self.registro.emit(f"Guion guardado en {ruta_guion}")

        if p.parar_en_guion and p.tarea != "guion":
            # El guion se devuelve tal cual, con sus avisos de verificación:
            # lo monta después la ventana, cuando quien revisa dé el visto bueno.
            return {
                "tarea": "para_repasar",
                "guion_objeto": guion,
                "diapositivas": len(guion.diapositivas),
                "senaladas": sum(1 for d in guion.diapositivas if d.avisos),
                "guion": ruta_guion,
                "uso": cfg.contador.resumen(),
                "coste": cfg.contador.coste_escrito(cfg.modelo),
            }

        if p.tarea == "guion":
            return {
                "tarea": "guion",
                "guion": ruta_guion,
                "guion_objeto": guion,  # para repasarlo después sin volver a pedirlo
                "diapositivas": len(guion.diapositivas),
                "uso": cfg.contador.resumen(),
                "coste": cfg.contador.coste_escrito(cfg.modelo),
            }

        self.paso.emit("montando la presentación", self.total - 1, self.total)
        salida = self._montar(cfg, guion, cfg.pdf.with_suffix(".pptx"))
        return {
            "tarea": "convertir",
            "salida": salida,
            "guion": ruta_guion,
            "diapositivas": self._cuenta,
            "plantilla": cfg.plantilla.nombre,
            "uso": cfg.contador.resumen(),
            "coste": cfg.contador.coste_escrito(cfg.modelo),
        }

    def _copiar(self) -> dict[str, Any]:
        """PDF que viene de un PowerPoint → una diapositiva por página, sin API."""
        cfg = self._configuracion()
        if cfg.pdf is None:
            raise nucleo.ErrorDeUso("No has elegido ningún PDF.")
        info = nucleo.analizar_pdf(cfg.pdf, cfg.contrasena)
        desde, hasta = cfg.paginas or (1, info.paginas)
        self.total = max(1, min(hasta, info.paginas) - desde + 1) + 1
        self.registro.emit(f"PDF2PPTXMulti {nucleo.VERSION}")
        con_ecuaciones = cfg.ecuaciones_editables
        if self.peticion.regenerar:
            cfg.cache = False
            self.registro.emit("↻ Regenerar: no se reutiliza lo que el modelo ya leyó de las ecuaciones.")
        self.registro.emit(
            f"Copiando «{cfg.pdf.name}» diapositiva a diapositiva, "
            + ("leyendo las ecuaciones con el modelo" if con_ecuaciones else "sin usar la API")
        )
        hecho = nucleo.convertir_desde_pptx(cfg)
        return {
            "tarea": "copiar",
            "salida": hecho.salida,
            "diapositivas": hecho.diapositivas,
            "uso": cfg.contador.resumen() if con_ecuaciones and cfg.contador.llamadas else "sin llamadas a la API",
            "coste": cfg.contador.coste_escrito(cfg.modelo) if con_ecuaciones and cfg.contador.llamadas else "",
        }

    def _montar_repasado(self) -> dict[str, Any]:
        """
        Monta el .pptx de un guion que ya se ha repasado en la ventana.

        No vuelve a llamar a la API: el guion viene entero en memoria, con las
        correcciones hechas a mano, así que esto no cuesta nada.
        """
        p = self.peticion
        if p.guion_objeto is None:
            raise nucleo.ErrorDeUso("No hay ningún guion que montar.")
        self.total = 1
        cfg = self._configuracion()
        guion = p.guion_objeto
        self.registro.emit(f"Montando el guion repasado: {len(guion.diapositivas)} diapositivas")
        por_defecto = (cfg.pdf or Path("presentacion.pdf")).with_suffix(".pptx")
        salida = self._montar(cfg, guion, por_defecto)
        return {
            "tarea": "convertir",
            "salida": salida,
            "diapositivas": self._cuenta,
            "plantilla": cfg.plantilla.nombre,
            # El guion ya estaba pagado: solo pueden quedar las ecuaciones.
            "uso": cfg.contador.resumen() if cfg.contador.llamadas else "sin llamadas a la API (guion ya generado)",
            "coste": cfg.contador.coste_escrito(cfg.modelo) if cfg.contador.llamadas else "",
        }

    def _desde_guion(self) -> dict[str, Any]:
        """Guion JSON → .pptx, sin llamar a la API."""
        p = self.peticion
        if p.guion is None:
            raise nucleo.ErrorDeUso("No has elegido ningún guion.")
        self.total = 1
        cfg = self._configuracion()
        guion = nucleo.cargar_guion(p.guion)
        self.registro.emit(f"Guion «{p.guion.name}»: {len(guion.diapositivas)} diapositivas")
        salida = self._montar(cfg, guion, p.guion.with_suffix(".pptx"))
        return {
            "tarea": "desde_guion",
            "salida": salida,
            "diapositivas": self._cuenta,
            "plantilla": cfg.plantilla.nombre,
            "uso": cfg.contador.resumen() if cfg.contador.llamadas else "sin llamadas a la API",
            "coste": cfg.contador.coste_escrito(cfg.modelo) if cfg.contador.llamadas else "",
        }

    def _traducir(self) -> dict[str, Any]:
        """Guion JSON → el mismo en otro idioma (y su .pptx)."""
        p = self.peticion
        if p.guion is None:
            raise nucleo.ErrorDeUso("No has elegido ningún guion.")
        self.total = 1
        cfg = self._configuracion()
        guion = nucleo.cargar_guion(p.guion)
        nucleo.traducir_guion(nucleo.crear_cliente(cfg.clave, cfg.modelo), cfg, guion, p.idioma)
        nuevo = nucleo.guardar_guion(guion, p.guion.with_name(f"{p.guion.stem}-{p.idioma}.json"))
        self.registro.emit(f"Guion traducido: {nuevo.name}")
        salida = self._montar(cfg, guion, nuevo.with_suffix(".pptx"))
        return {
            "tarea": "convertir",
            "salida": salida,
            "diapositivas": self._cuenta,
            "plantilla": cfg.plantilla.nombre,
            "uso": cfg.contador.resumen(),
            "coste": cfg.contador.coste_escrito(cfg.modelo),
        }

    def _modificar(self) -> dict[str, Any]:
        """Aplica una orden en lenguaje natural a un guion y monta la presentación."""
        p = self.peticion
        if p.guion is None:
            raise nucleo.ErrorDeUso("No has elegido ningún guion.")
        self.total = 1
        cfg = self._configuracion()
        guion = nucleo.cargar_guion(p.guion)
        hechas = nucleo.modificar_guion(nucleo.crear_cliente(cfg.clave, cfg.modelo), cfg, guion, p.orden)
        nuevo = nucleo.guardar_guion(guion, p.guion.with_name(f"{p.guion.stem}-mod.json"))
        self.registro.emit(f"Guion modificado ({hechas} diapositivas): {nuevo.name}")
        salida = self._montar(cfg, guion, nuevo.with_suffix(".pptx"))
        return {
            "tarea": "convertir",
            "salida": salida,
            "diapositivas": self._cuenta,
            "plantilla": cfg.plantilla.nombre,
            "uso": cfg.contador.resumen(),
            "coste": cfg.contador.coste_escrito(cfg.modelo),
        }

    def _comparar(self) -> dict[str, Any]:
        """El mismo PDF con dos modelos, a dos ficheros."""
        cfg = self._configuracion()
        if cfg.pdf is None:
            raise nucleo.ErrorDeUso("No has elegido ningún PDF.")
        self.total = 2
        hechos = nucleo.comparar_conversion(cfg, [cfg.modelo, self.peticion.comparar_con])
        ultimo = hechos[-1][1]
        total = sum(r.coste or 0.0 for _, r in hechos)
        return {
            "tarea": "convertir",
            "salida": ultimo.salida,
            "diapositivas": ultimo.diapositivas,
            "plantilla": cfg.plantilla.nombre,
            "uso": "dos conversiones: " + " y ".join(m for m, _ in hechos),
            "coste": f"Coste aproximado de las dos: {total:.2f} $".replace(".", ","),
        }

    def _montar(self, cfg: nucleo.Config, guion: Any, por_defecto: Path) -> Path:
        """
        Construye y guarda el .pptx; deja el número de diapositivas a mano.

        Aquí se hace también el cierre —documento de preguntas y apunte en el
        historial— porque por aquí pasan los tres caminos que acaban en un
        .pptx: la conversión entera, el guion repasado y la reconstrucción
        desde un JSON. Puesto en cada uno, alguno se quedaría sin anotar.
        """
        self._vista = (guion, cfg.plantilla)  # para el visor de diapositivas
        constructor = nucleo.ConstructorPptx(cfg)
        constructor.construir(guion)
        self._cuenta = len(constructor.presentacion.slides)
        self._figuras = constructor.figuras_puestas
        self._figuras_svg = constructor.figuras_svg
        salida = constructor.guardar(nucleo.resolver_salida(cfg.salida, por_defecto))

        preguntas = getattr(guion, "preguntas", [])
        if preguntas and cfg.preguntas_destino in ("documento", "ambos"):
            documento = nucleo.guardar_preguntas(guion, preguntas, salida)
            self.registro.emit(f"{len(preguntas)} preguntas de repaso en {documento.name}")

        for extra in nucleo.guardar_extras(cfg, guion, salida):
            self.registro.emit(f"También: {extra.name}")

        nucleo.anotar_conversion(cfg, guion, salida, self._segundos(), self._paginas)
        return salida

    @staticmethod
    def _entorno() -> str:
        """«Python 3.13.1 · .venv · python-pptx 1.0.2»: con qué se está ejecutando."""
        return diagnostico.entorno_breve()

    def _segundos(self) -> float:
        """Lo que ha durado el trabajo, si alguien apuntó cuándo empezó."""
        if not self._inicio:
            return 0.0
        return time.monotonic() - self._inicio + self.peticion.segundos_previos

    def _crear_plantilla(self) -> dict[str, Any]:
        """Deduce una plantilla a partir de una presentación existente."""
        p = self.peticion
        if p.origen_plantilla is None:
            raise nucleo.ErrorDeUso("No has elegido ninguna presentación.")
        self.total = 1
        destino = p.carpeta_plantillas or nucleo.carpeta_para_plantillas_nuevas()
        if destino is None:
            raise nucleo.ErrorDeUso(
                "No hay carpeta de plantillas. Las que vienen con el programa no "
                "se tocan: elige una carpeta tuya en Archivo → Preferencias → "
                "Carpetas y vuelve a intentarlo."
            )
        try:
            destino.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise nucleo.ErrorDeUso(
                f"No puedo escribir en la carpeta de plantillas:\n{destino}\n{exc}"
            ) from exc

        # El motor cuenta lo que ha deducido por la salida estándar; la
        # recogemos para enseñarla en el registro de la app.
        salida_texto = io.StringIO()
        with contextlib.redirect_stdout(salida_texto):
            nucleo.crear_plantilla_desde_pptx(p.origen_plantilla, p.nombre_plantilla or None, destino)
        for linea in salida_texto.getvalue().splitlines():
            if linea.strip():
                self.registro.emit(linea.rstrip())

        nombre = p.nombre_plantilla or re.sub(
            r"[^a-z0-9]+", "-", p.origen_plantilla.stem.lower()
        ).strip("-")
        return {"tarea": "crear_plantilla", "plantilla": nombre, "carpeta": destino}
