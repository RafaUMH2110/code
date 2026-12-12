"""
Módulo `ejecucion` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from collections.abc import Callable
from collections.abc import Sequence

from . import cache as _cache
from . import carpeta as _carpeta
from . import cliente as _cliente
from .argumentos import (
    configurar,
    construir_parser,
    estimar_desde_argumentos,
    listar_bloques,
    listar_figuras,
    listar_historial,
    rehacer_desde_argumentos,
    resolver_salida,
    vaciar_historial,
)
from .cache import (
    _ruta_de_guion_nuevo,
    vaciar_cache,
)
from .carpeta import (
    CARPETA_PPTX,
    ResultadoDeFichero,
    pdfs_de_carpeta,
)
from .claves import (
    ajustar_max_tokens,
)
from .configuracion import (
    log,
)
from .constructor import (
    ConstructorPptx,
)
from .copia_pptx import (
    convertir_desde_pptx,
)
from .datos import (
    Cancelado,
    Config,
    Contador,
    ErrorDeUso,
    _comprobar_tope,
    comprobar_cancelacion,
)
from .guion import (
    generar_guion,
)
from .guion_json import (
    cargar_guion,
    guardar_guion,
)
from .historial import (
    anotar_conversion,
)
from .lotes import (
    generar_guiones_por_lotes,
)
from .pdf_origen import (
    analizar_pdf,
    decidir_modo,
)
from .plantillas import (
    crear_plantilla_desde_pptx,
    listar_plantillas,
)
from .previsiones import (
    estimar_tokens,
)
from .salidas import (
    guardar_extras,
    guardar_preguntas,
)
from .terminal import (
    comprobar_clave_elegida,
    guardar_perfil_desde_argumentos,
    listar_claves,
    listar_modelos,
    listar_perfiles,
    menu_interactivo,
)
from .unir_traducir import (
    FigurasPorPdf,
    SUFIJOS_DE_TEXTO,
    _con_figuras_de,
    comparar_conversion,
    modificar_guion,
    texto_a_pdf,
    traducir_guion,
    unir_pdfs,
)
from .utiles import (
    RegistroEnFichero,
    cargar_env,
    configurar_registro,
)

def carpeta_de_presentaciones(carpeta: Path) -> Path:
    """`carpeta/pptx`, creándola si no existe: ahí van los .pptx de una carpeta entera."""
    destino = carpeta.expanduser() / CARPETA_PPTX
    try:
        destino.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ErrorDeUso(f"No puedo crear la carpeta «{destino}»: {exc}") from exc
    return destino


def convertir_carpeta(
    cfg: Config,
    rutas: Sequence[Path],
    progreso: Callable[[int, int, Path], None] | None = None,
    al_acabar: Callable[[ResultadoDeFichero], None] | None = None,
    carpeta: Path | None = None,
    figuras_por_pdf: FigurasPorPdf | None = None,
) -> list[ResultadoDeFichero]:
    """
    Convierte varios PDF seguidos, sin que uno malo se lleve a los demás.

    Cada fichero va con su propia Config —su PDF, su salida y su contador—, de
    modo que el coste y los avisos no se mezclan entre uno y otro. Un fallo se
    anota y se sigue: en una cola de diez, pararse en el tercero sería lo peor
    que podría pasar.

    Si se da la `carpeta` elegida, todos los .pptx se escriben en `carpeta/pptx`
    (que se crea si falta), también con subcarpetas. Sin ella, rige
    `resolver_salida`.

    `figuras_por_pdf` lleva, por PDF, las figuras descartadas y las elegidas
    (huellas, como en la galería); los PDF que no estén usan las de `cfg`.
    """
    destino = carpeta_de_presentaciones(carpeta) if carpeta is not None else None
    if cfg.modo_lote:
        return _convertir_carpeta_por_lotes(cfg, rutas, progreso, al_acabar, destino, figuras_por_pdf)

    resultados: list[ResultadoDeFichero] = []
    gastado_cola = 0.0  # dólares de los PDF ya convertidos, para el tope de coste
    for numero, ruta in enumerate(rutas, 1):
        comprobar_cancelacion(cfg)
        _comprobar_tope(cfg.tope_coste, gastado_cola)
        if progreso is not None:
            progreso(numero, len(rutas), ruta)
        log.info("\n[%d/%d] %s", numero, len(rutas), ruta.name)

        suyo = _con_figuras_de(
            cfg,
            ruta,
            figuras_por_pdf,
            # Cada uno con su nombre; si se fijó uno a mano, se ignora: no se
            # pueden escribir diez presentaciones sobre el mismo fichero.
            salida=destino / f"{ruta.stem}.pptx" if destino is not None else None,
            guion_salida=cfg.guion_salida.parent / f"{ruta.stem}.json" if cfg.guion_salida else None,
            contador=Contador(),
            coste_previo=gastado_cola,
        )
        try:
            resultado = _carpeta.convertir_uno(suyo)
        except Cancelado:
            raise
        except (ErrorDeUso, Exception) as exc:  # noqa: BLE001 - un PDF roto no para la cola
            log.warning("   ⚠ %s: %s", ruta.name, exc)
            resultado = ResultadoDeFichero(pdf=ruta, error=str(exc))
        else:
            log.info(
                "   ✓ %s · %d diapositivas · %.0f s",
                resultado.salida.name if resultado.salida else "",
                resultado.diapositivas,
                resultado.segundos,
            )
        resultados.append(resultado)
        gastado_cola += resultado.coste or 0.0
        if al_acabar is not None:
            al_acabar(resultado)
    return resultados


def _convertir_carpeta_por_lotes(
    cfg: Config,
    rutas: Sequence[Path],
    progreso: Callable[[int, int, Path], None] | None,
    al_acabar: Callable[[ResultadoDeFichero], None] | None,
    destino: Path | None = None,
    figuras_por_pdf: FigurasPorPdf | None = None,
) -> list[ResultadoDeFichero]:
    """El modo lote de una carpeta, con su fichero de registro."""
    with RegistroEnFichero("lote-carpeta"):
        return _por_lotes(cfg, rutas, progreso, al_acabar, destino, figuras_por_pdf)


def _por_lotes(
    cfg: Config,
    rutas: Sequence[Path],
    progreso: Callable[[int, int, Path], None] | None,
    al_acabar: Callable[[ResultadoDeFichero], None] | None,
    destino: Path | None = None,
    figuras_por_pdf: FigurasPorPdf | None = None,
) -> list[ResultadoDeFichero]:
    """
    Lo mismo que `convertir_carpeta`, pero con la Batch API: mitad de precio.

    El reparto del trabajo cambia por completo: primero se generan TODOS los
    guiones por rondas de envío, y solo después se montan las presentaciones.
    Montar no cuesta nada y es rápido, así que no merece la pena intercalarlo.
    """
    inicio = time.monotonic()
    cliente = _cliente.crear_cliente(cfg.clave, cfg.modelo)
    guiones = generar_guiones_por_lotes(
        cliente,
        cfg,
        rutas,
        progreso=lambda texto: log.info("   %s", texto),
    )

    resultados: list[ResultadoDeFichero] = []
    reparto = (time.monotonic() - inicio) / max(1, len(guiones))
    # El contador es uno solo para todo el envío; se reparte a partes iguales
    # para que cada fichero tenga una cifra orientativa en el historial.
    coste_total = cfg.contador.coste(cfg.modelo, por_lotes=True)
    por_fichero = (coste_total / len(guiones)) if (coste_total and guiones) else None

    for numero, ruta in enumerate(rutas, 1):
        if progreso is not None:
            progreso(numero, len(rutas), ruta)
        guion = guiones.get(ruta)
        if guion is None:
            resultado = ResultadoDeFichero(pdf=ruta, error="No he podido generar su guion.")
        else:
            suyo = _con_figuras_de(
                cfg,
                ruta,
                figuras_por_pdf,
                salida=destino / f"{ruta.stem}.pptx" if destino is not None else None,
                contador=Contador(),
            )
            try:
                constructor = ConstructorPptx(suyo)
                constructor.construir(guion)
                salida = constructor.guardar(
                    resolver_salida(suyo.salida, ruta.with_suffix(".pptx"))
                )
                if guion.preguntas and cfg.preguntas_destino in ("documento", "ambos"):
                    guardar_preguntas(guion, guion.preguntas, salida)
                guardar_extras(suyo, guion, salida)
                anotar_conversion(suyo, guion, salida, reparto, 0)
                resultado = ResultadoDeFichero(
                    pdf=ruta,
                    salida=salida,
                    diapositivas=len(constructor.presentacion.slides),
                    coste=por_fichero,
                    segundos=reparto,
                )
                log.info("   ✓ %s · %d diapositivas", salida.name, resultado.diapositivas)
            except Exception as exc:  # noqa: BLE001 - un montaje fallido no para el resto
                log.warning("   ⚠ %s: %s", ruta.name, exc)
                resultado = ResultadoDeFichero(pdf=ruta, error=str(exc))
        resultados.append(resultado)
        if al_acabar is not None:
            al_acabar(resultado)
    return resultados


def resumen_de_carpeta(resultados: Sequence[ResultadoDeFichero]) -> str:
    """Una línea con cómo ha ido la cola entera."""
    bien = [r for r in resultados if r.bien]
    mal = [r for r in resultados if not r.bien]
    total = sum(r.coste or 0.0 for r in bien)
    cifra = f"{total:.2f} $".replace(".", ",") if total >= 0.01 else "menos de 0,01 $"
    partes = [f"{len(bien)} de {len(resultados)} convertidos", cifra]
    if mal:
        partes.append(f"{len(mal)} con problemas: " + ", ".join(r.pdf.name for r in mal[:3]))
    return " · ".join(partes)


def ejecutar_carpeta(cfg: Config, args: argparse.Namespace) -> int:
    """Convierte todos los PDF de una carpeta, uno detrás de otro."""
    assert cfg.pdf is not None
    rutas = pdfs_de_carpeta(cfg.pdf, args.recursivo)
    if not rutas:
        donde = "ni en sus subcarpetas" if args.recursivo else "(prueba con --recursivo)"
        print(f"\nNo hay ningún PDF en «{cfg.pdf}» {donde}.\n")
        return 0

    if cfg.modo_lote:
        print(
            "\nModo lote: se manda todo junto a la Batch API y se recoge cuando esté.\n"
            "Cuesta la mitad; casi siempre tarda menos de una hora, y el tope son 24.\n"
            "En modo lote no se repescan las páginas que se queden sin diapositiva."
        )
    print(f"\n{len(rutas)} PDF por convertir en «{cfg.pdf.name}»:\n")
    for ruta in rutas:
        print(f"  · {ruta.name}")
    print()

    inicio = time.monotonic()
    resultados = convertir_carpeta(cfg, rutas, carpeta=cfg.pdf)
    log.info(
        "\n%s · %.0f s",
        resumen_de_carpeta(resultados),
        time.monotonic() - inicio,
    )
    fallidos = [r for r in resultados if not r.bien]
    if fallidos:
        log.warning("Han quedado sin convertir:")
        for resultado in fallidos:
            log.warning("  · %s: %s", resultado.pdf.name, resultado.error)
        log.warning(
            "Lo ya generado de los demás está en la caché: al repetir, solo se pagan estos."
        )
    log.info("Revisa los resultados antes de usarlos: los ha redactado un modelo de lenguaje.")
    return 1 if fallidos else 0


def ejecutar(cfg: Config) -> int:
    """El flujo principal, dejando además el registro en un fichero."""
    with RegistroEnFichero(cfg.pdf.stem if cfg.pdf else "conversion") as registro:
        codigo = _ejecutar(cfg)
    if registro.ruta:
        log.info("  Registro: %s", registro.ruta)
    return codigo


def _ejecutar(cfg: Config) -> int:
    """Flujo principal: guion (del PDF o de un JSON) → .pptx."""
    if cfg.pdf is None:
        raise ErrorDeUso("Falta el PDF de entrada.")

    info = analizar_pdf(cfg.pdf, cfg.contrasena)
    log.info(
        "PDF: %d páginas, %.1f MB, ~%.0f caracteres por página%s",
        info.paginas,
        info.megabytes,
        info.caracteres_por_pagina,
        " (parece escaneado)" if info.parece_escaneado else "",
    )
    modo = decidir_modo(info, cfg.modo)
    ajustar_max_tokens(cfg)
    log.info("Previsión: %s", estimar_tokens(cfg, info, modo).resumen(cfg.modelo))

    inicio = time.monotonic()
    cliente = _cliente.crear_cliente(cfg.clave, cfg.modelo)
    guion = generar_guion(cliente, cfg, info, modo)

    if cfg.guion_salida:
        destino = guardar_guion(guion, _ruta_de_guion_nuevo(cfg.guion_salida))
        log.info("Guion guardado en %s", destino)

    constructor = ConstructorPptx(cfg)
    constructor.construir(guion)
    salida = constructor.guardar(resolver_salida(cfg.salida, cfg.pdf.with_suffix(".pptx")))

    log.info(
        "\n✓ %s · %d diapositivas · plantilla «%s» · %.0f s\n  %s\n  %s",
        salida.name,
        len(constructor.presentacion.slides),
        cfg.plantilla.nombre,
        time.monotonic() - inicio,
        salida.parent,
        cfg.contador.resumen(),
    )
    if cfg.contador.llamadas == 0:
        log.info("  Todo estaba en la caché: esta conversión no ha costado nada.")
    else:
        coste = cfg.contador.coste_escrito(cfg.modelo)
        if coste:
            log.info("  %s", coste)

    if guion.preguntas and cfg.preguntas_destino in ("documento", "ambos"):
        documento = guardar_preguntas(guion, guion.preguntas, salida)
        log.info("  %d preguntas de repaso en %s", len(guion.preguntas), documento.name)

    for extra in guardar_extras(cfg, guion, salida):
        log.info("  %s", extra.name)

    anotar_conversion(cfg, guion, salida, time.monotonic() - inicio, info.paginas)
    log.info("  Revisa el resultado antes de usarlo: lo ha redactado un modelo de lenguaje.")
    return 0


def _orden_que_no_necesita_pdf(args: argparse.Namespace) -> int | None:
    """Las órdenes que se resuelven solas (listar, comprobar, crear plantilla); None si no es una."""
    if args.listar_claves:
        return listar_claves()
    if args.listar_perfiles:
        return listar_perfiles()
    if args.guardar_perfil:
        return guardar_perfil_desde_argumentos(args)
    if args.comprobar_clave:
        return comprobar_clave_elegida(args.clave)
    if args.listar_modelos:
        return listar_modelos(args.clave)
    if args.listar_plantillas:
        return listar_plantillas()
    if args.crear_plantilla:
        return crear_plantilla_desde_pptx(args.crear_plantilla, args.nombre_plantilla, None)
    return None


def _preparar_el_pdf(cfg: Config, args: argparse.Namespace) -> None:
    """Une los PDF que se pidan y convierte en PDF el texto que se haya dado como entrada."""
    if args.unir:
        if cfg.pdf is None:
            raise ErrorDeUso("--unir necesita además el primer PDF.")
        cfg.pdf = unir_pdfs([cfg.pdf, *args.unir], cfg.pdf.with_name(f"{cfg.pdf.stem}-unido.pdf"))
        log.info("PDF unido: %s", cfg.pdf)
    if cfg.pdf is not None and cfg.pdf.is_file() and cfg.pdf.suffix.lower() in SUFIJOS_DE_TEXTO:
        cfg.pdf = texto_a_pdf(cfg.pdf)
        log.info("Texto convertido a PDF: %s", cfg.pdf)


def _orden_sobre_el_pdf(cfg: Config, args: argparse.Namespace) -> int | None:
    """Las órdenes que trabajan sobre el PDF sin convertirlo; None si no es ninguna."""
    if args.comparar:
        if cfg.pdf is None:
            raise ErrorDeUso("--comparar necesita un PDF.")
        comparar_conversion(cfg, args.comparar)
        return 0
    if args.listar_bloques:
        return listar_bloques(cfg)
    if args.historial:
        return listar_historial()
    if args.borrar_historial:
        return vaciar_historial()
    if cfg.pdf is not None and cfg.pdf.is_dir():
        return ejecutar_carpeta(cfg, args)
    if args.limpiar_cache:
        cuantas = vaciar_cache()
        print(
            f"\nCaché vaciada: {cuantas} conversión(es) guardadas en {_cache.carpeta_cache()}.\n"
            if cuantas
            else "\nLa caché ya estaba vacía.\n"
        )
        return 0
    if args.rehacer:
        return rehacer_desde_argumentos(cfg, args)
    if args.estimar:
        return estimar_desde_argumentos(cfg)
    if args.listar_figuras or args.exportar_figuras:
        return listar_figuras(cfg, args.exportar_figuras)
    return None


def _reconstruir_desde_guion(cfg: Config, args: argparse.Namespace) -> int:
    """Reconstruye la presentación desde un guion ya revisado: no se llama a la API."""
    guion = cargar_guion(args.desde_guion)
    origen = args.desde_guion
    if args.modificar:
        hechas = modificar_guion(_cliente.crear_cliente(cfg.clave, cfg.modelo), cfg, guion, args.modificar)
        origen = guardar_guion(guion, origen.with_name(f"{origen.stem}-mod.json"))
        log.info("Guion modificado (%d diapositivas): %s", hechas, origen)
    if args.traducir:
        traducir_guion(_cliente.crear_cliente(cfg.clave, cfg.modelo), cfg, guion, args.traducir)
        origen = guardar_guion(guion, origen.with_name(f"{origen.stem}-{args.traducir}.json"))
        log.info("Guion traducido: %s", origen)
    constructor = ConstructorPptx(cfg)
    constructor.construir(guion)
    salida = constructor.guardar(resolver_salida(cfg.salida, origen.with_suffix(".pptx")))
    log.info(
        "✓ %s · plantilla «%s» (desde %s)\n  %s",
        salida.name,
        cfg.plantilla.nombre,
        args.desde_guion.name,
        salida.parent,
    )
    return 0


def _copiar_desde_pptx(cfg: Config) -> int:
    """Copia las páginas de un PDF que venía de un PowerPoint, sin usar la API."""
    if cfg.pdf is None:
        raise ErrorDeUso("--desde-pptx necesita un PDF.")
    hecho = convertir_desde_pptx(cfg)
    log.info(
        "✓ %s · %d diapositivas · %d imágenes · sin usar la API\n  %s",
        hecho.salida.name, hecho.diapositivas, hecho.imagenes, hecho.salida.parent,
    )
    return 0


def _ejecutar_orden(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """Resuelve la orden pedida: de las que se resuelven solas a la conversión completa."""
    resultado = _orden_que_no_necesita_pdf(args)
    if resultado is not None:
        return resultado

    cfg = configurar(args)
    _preparar_el_pdf(cfg, args)
    if (args.traducir or args.modificar) and not args.desde_guion:
        raise ErrorDeUso("--traducir y --modificar trabajan sobre un guion: añade --desde-guion GUION.json")
    resultado = _orden_sobre_el_pdf(cfg, args)
    if resultado is not None:
        return resultado
    if args.desde_guion:
        return _reconstruir_desde_guion(cfg, args)
    if args.desde_pptx:
        return _copiar_desde_pptx(cfg)

    # Sin argumentos (caso típico del botón ▶ de VS Code): preguntamos.
    if cfg.pdf is None:
        if not sys.stdin or not sys.stdin.isatty():
            parser.print_help()
            return 2
        cfg = menu_interactivo(cfg)
    return ejecutar(cfg)


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada: argumentos, modo interactivo y gestión de errores."""
    # El `.env` va junto al script que se lanzó (cli/pdf_a_pptx.py), no junto a este módulo.
    cargar_env(Path(sys.argv[0]).resolve().parent)
    parser = construir_parser()
    args = parser.parse_args(argv)
    configurar_registro(args.verbose)

    try:
        return _ejecutar_orden(parser, args)
    except Cancelado as exc:
        log.warning("\n■ %s", exc)
        return 130
    except ErrorDeUso as exc:
        log.error("\n✖ %s", exc)
        return 1
    except KeyboardInterrupt:
        log.error("\nInterrumpido.")
        return 130
