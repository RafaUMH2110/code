"""
Punto de entrada: argumentos, arranque y bucle de la consola.

`principal()` hace, en orden:

    1. lee los argumentos y carga `.env`;
    2. construye la configuración (valores por defecto → asistente.toml → argumentos);
    3. crea las piezas (contador, registro, herramientas, cliente, agente) y las conecta;
    4. arranca la sesión: nueva, reanudada (--reanudar) o desde un traspaso;
    5. entra en el bucle: lee lo que escribes y lo manda a una orden «/…» o al modelo.

Todo lo que toca el exterior (la API, la consola) se puede inyectar, para probar
este flujo completo sin red.
"""

from __future__ import annotations

# --- Arranque directo --------------------------------------------------------------
# Si se ejecuta este fichero tal cual (botón «Run» de VS Code, `python asistente/aplicacion.py`),
# Python no sabe que pertenece al paquete `asistente` y fallarían los imports relativos.
# Aquí se añade la carpeta del proyecto al path y se declara el paquete, de modo que
# las tres formas de arrancar (`python -m asistente`, F5 y «Run») funcionen igual.
if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))
    __package__ = "asistente"

import argparse
import shutil
from pathlib import Path
from typing import Any

from . import VERSION
from .agente import Agente
from .cliente import ClienteModelo, ErrorDeApi, crear_cliente_api
from .comandos import Comandos
from .config import ESFUERZOS, Config, ErrorDeConfiguracion, cargar_config, cargar_env
from .costes import FECHA_TARIFA, Contador
from .herramientas import Herramientas
from .raices import Raices
from .registro import Registro
from .terminal import Terminal


def parsear(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="python -m asistente",
        description="Asistente de mejoras: analiza un proyecto y un documento de mejoras y propone modificaciones.",
    )
    p.add_argument("--config", help="fichero de configuración (por defecto, asistente.toml)")
    p.add_argument("--modelo", help="modelo a usar (sustituye al de asistente.toml)")
    p.add_argument("--max-tokens", type=int, dest="max_tokens", help="tope de tokens de salida por llamada")
    p.add_argument("--esfuerzo", help="low | medium | high | xhigh | max | ninguno")
    p.add_argument("--objetivo", help="carpeta del código a modificar (sustituye al workspace)")
    p.add_argument("--presupuesto", type=float, dest="presupuesto_usd", help="tope de gasto en dólares (0 = sin tope)")
    p.add_argument("--auto", action="store_true", help="aplicar las ediciones sin pedir confirmación")
    p.add_argument(
        "--carpeta-markdown",
        metavar="RUTA",
        help="carpeta donde se guarda en .md lo que escribe el modelo («no» = no guardar)",
    )
    p.add_argument(
        "--lote",
        nargs="?",
        const="",
        metavar="PETICIÓN",
        help="API por lotes (50 %% más barata, no inmediata): envía un análisis de solo lectura; sin texto, el análisis de mejoras",
    )
    p.add_argument("--esperar", action="store_true", help="con --lote: espera a que termine y muestra el resultado")
    p.add_argument(
        "--lote-resultado",
        nargs="?",
        const="ultimo",
        metavar="ID",
        help="descarga el resultado de un lote (por defecto, el último)",
    )
    p.add_argument("--lote-lista", action="store_true", help="lista los lotes enviados y su estado")
    p.add_argument("--lote-cancelar", metavar="ID", help="cancela un lote en curso")
    p.add_argument(
        "--imagen",
        action="append",
        default=[],
        metavar="RUTA",
        help="adjunta una captura (de la carpeta de capturas) al primer mensaje; se puede repetir",
    )
    p.add_argument("--carpeta-capturas", metavar="RUTA", help="carpeta donde están las capturas de pantalla")
    p.add_argument(
        "--nombre", help="nombre que se muestra en el indicador de entrada (por defecto, el de asistente.toml)"
    )
    p.add_argument(
        "--tema", choices=["claro", "oscuro", "auto"], help="paleta de colores según el fondo de tu terminal"
    )
    p.add_argument("--sin-color", action="store_true", help="salida sin colores")
    p.add_argument("--reanudar", metavar="ID", help="reanuda una sesión guardada («ultima» = la más reciente)")
    p.add_argument(
        "--desde-traspaso", metavar="FICHERO", dest="traspaso", help="empieza una sesión nueva con un traspaso"
    )
    p.add_argument("--analizar", action="store_true", help="empieza analizando los documentos de mejoras")
    p.add_argument("--prompt", help="envía este mensaje, muestra la respuesta y sale (sin modo interactivo)")
    p.add_argument(
        "--listar-modelos", action="store_true", dest="listar", help="muestra los modelos de tu cuenta y sale"
    )
    p.add_argument("--version", action="version", version=f"asistente-mejoras {VERSION}")
    return p.parse_args(argv)


def _banner(terminal: Terminal, cfg: Config, registro: Registro, agente: Agente) -> None:
    terminal.titulo(f"Asistente de mejoras {VERSION}")
    terminal.info(f"Código:     {cfg.objetivo}")
    docs = agente.documentos()
    terminal.info(
        f"Documentos: {', '.join(docs) if docs else '(ninguno: deja ficheros en ' + str(cfg.documentos) + ')'}"
    )
    terminal.info(f"Modelo:     {cfg.modelo} · max_tokens {cfg.max_tokens:,}")
    # El esfuerzo va en línea propia: es el ajuste que más cambia el coste y la calidad.
    terminal.info(
        f"Markdown:   {cfg.carpeta_markdown or '(no se guarda)'}  (lo que escribe el modelo; /markdown RUTA para cambiarlo)"
    )
    terminal.info(
        f"Python:     {cfg.python_efectivo() or 'del PATH (' + (shutil.which('python3') or '¿?') + ')'}  (órdenes; /python RUTA para cambiarlo)"
    )
    terminal.info(f"Capturas:   {cfg.carpeta_capturas}  ({len(agente.capturas())} imágenes; /imagen nombre.png)")
    terminal.info(f"Esfuerzo:   {cfg.esfuerzo or 'ninguno'}  (cámbialo con /esfuerzo {'|'.join(ESFUERZOS)}|ninguno)")
    tope = f"${cfg.presupuesto_usd:.2f}" if cfg.presupuesto_usd else "sin tope"
    terminal.info(f"Gasto:      tope {tope} · tarifas de {FECHA_TARIFA}")
    terminal.info(f"Sesión:     {registro.id}  →  {registro.carpeta}")
    terminal.tenue(
        "Escribe /ayuda para ver las órdenes, /analizar para empezar o un mensaje para hablar con el modelo."
    )


def principal(
    argv: list[str] | None = None,
    api: Any = None,
    terminal: Terminal | None = None,
) -> int:
    """Arranca el asistente. `api` y `terminal` se inyectan en las pruebas."""
    args = parsear(argv)
    cargar_env()
    terminal = terminal or Terminal(color=False if args.sin_color else None)

    # ── 1. Configuración ─────────────────────────────────────────────────────
    try:
        cfg = cargar_config(
            Path(args.config) if args.config else None,
            cambios={
                "modelo": args.modelo,
                "max_tokens": args.max_tokens,
                "esfuerzo": args.esfuerzo,
                "objetivo": args.objetivo,
                "presupuesto_usd": args.presupuesto_usd,
                "confirmar_ediciones": False if args.auto else None,
                "nombre_usuario": args.nombre,
                "carpeta_capturas": args.carpeta_capturas,
                "tema": args.tema,
                "carpeta_markdown": args.carpeta_markdown,
            },
        )
    except ErrorDeConfiguracion as exc:
        terminal.error(str(exc))
        return 2

    terminal.tema = cfg.tema  # la paleta definitiva (el toml y --tema mandan sobre el valor inicial)

    # ── 2. Piezas ────────────────────────────────────────────────────────────
    contador = Contador(cambio_eur=cfg.cambio_eur)
    try:
        api = api or crear_cliente_api()
        mensajes: list[dict[str, Any]] = []
        if args.reanudar:
            registro, mensajes = Registro.reanudar(cfg, args.reanudar, contador)
        else:
            registro = Registro(cfg)
    except (ErrorDeApi, FileNotFoundError) as exc:
        terminal.error(str(exc))
        return 2

    raices = Raices(cfg)
    cliente = ClienteModelo(api, cfg, contador, registro, terminal)
    herramientas = Herramientas(cfg, raices, registro, terminal)
    agente = Agente(cfg, cliente, herramientas, raices, registro, terminal, contador)
    agente.mensajes = mensajes
    comandos = Comandos(agente, cfg)
    registro.evento("inicio", version=VERSION, ajustes=cfg.resumen(), argv=argv or [], reanudada=bool(args.reanudar))

    if args.listar:
        comandos.ejecutar("/modelos")
        return 0

    _banner(terminal, cfg, registro, agente)
    if args.reanudar:
        terminal.exito(f"Sesión reanudada: {len(mensajes)} mensajes y {contador.llamadas} llamadas previas.")

    # ── 3. Arranque ──────────────────────────────────────────────────────────
    try:
        if args.traspaso:
            texto = Path(args.traspaso).read_text(encoding="utf-8")
            agente.turno(
                "Retomamos un trabajo anterior. Este es su traspaso; léelo, comprueba en el código lo que haga "
                "falta y dime en pocas líneas dónde estamos y cuál es el siguiente paso:\n\n" + texto
            )
        # Las imágenes de --imagen viajan con el primer mensaje (--prompt, --analizar o el primero que escribas).
        for ruta_imagen in args.imagen:
            if not comandos.preparar_adjunto(ruta_imagen):
                return _terminar(terminal, agente)

        # API por lotes: cada opción hace una cosa y termina (no entra en el diálogo).
        if args.lote_lista:
            comandos.ejecutar("/lotes")
            return _terminar(terminal, agente)
        if args.lote_cancelar:
            comandos.ejecutar(f"/cancelarlote {args.lote_cancelar}")
            return _terminar(terminal, agente)
        if args.lote_resultado is not None:
            comandos.ejecutar(f"/recoger {args.lote_resultado}")
            return _terminar(terminal, agente)
        if args.lote is not None:
            id_lote = comandos.lotes.enviar(args.lote, confirmar=cfg.confirmar_ediciones)
            if id_lote and args.esperar:
                comandos.esperar_y_recoger(id_lote)
            return _terminar(terminal, agente)
        if args.analizar:
            comandos.ejecutar("/analizar")
        if args.prompt:
            agente.turno(args.prompt)
            return _terminar(terminal, agente)
        _bucle(terminal, comandos, agente)
    except ErrorDeApi as exc:
        terminal.error(str(exc))
    except OSError as exc:
        terminal.error(f"No puedo leer el fichero: {exc}")
    return _terminar(terminal, agente)


def _bucle(terminal: Terminal, comandos: Comandos, agente: Agente) -> None:
    """Lee lo que escribe el usuario hasta /salir o Ctrl+D."""
    while True:
        try:
            orden = terminal.leer_orden(f"{agente.cfg.nombre_usuario}> ")
        except EOFError:  # Ctrl+D
            terminal.escribir()
            return
        except KeyboardInterrupt:  # Ctrl+C en el indicador: no sale, avisa
            terminal.escribir()
            terminal.tenue("(Escribe /salir o pulsa Ctrl+D para terminar.)")
            continue
        if not orden:
            continue
        if orden.startswith("/"):
            if not comandos.ejecutar(orden):
                return
            continue
        try:
            agente.turno(orden)
        except ErrorDeApi as exc:  # un fallo de la API no cierra la sesión
            terminal.error(str(exc))


def _terminar(terminal: Terminal, agente: Agente) -> int:
    """Guarda el estado y enseña el resumen final: gasto y dónde está el traspaso."""
    agente.registro.evento("fin", llamadas=agente.contador.llamadas, coste_usd=agente.contador.coste_total())
    agente.guardar()
    contador = agente.contador
    terminal.titulo("Sesión terminada")
    terminal.info(f"Llamadas: {contador.llamadas} · coste: {contador.formatear(contador.coste_total())}")
    for linea in contador.desglose():
        terminal.tenue(f"  {linea}")
    terminal.info(f"Traspaso:   {agente.registro.carpeta / 'traspaso.md'}")
    terminal.info(f"Reanudar:   python -m asistente --reanudar {agente.registro.id}")
    return 0


if __name__ == "__main__":
    import sys

    sys.exit(principal())
