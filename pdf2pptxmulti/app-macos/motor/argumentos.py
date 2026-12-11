"""
Módulo `argumentos` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import argparse
import re
from datetime import datetime
from pathlib import Path
from collections.abc import Sequence

from . import cliente as _cliente
from . import configuracion as _configuracion
from . import historial as _historial
from . import utiles as _utiles
from .claves import (
    ajustar_max_tokens,
)
from .catalogo import (
    esfuerzo_defecto,
    max_tokens_defecto,
)
from .configuracion import (
    IDIOMA,
    PUBLICO,
    TONO,
    log,
)
from .datos import (
    Config,
    ErrorDeUso,
)
from .figuras_busqueda import (
    catalogo_de_figuras,
)
from .figuras_propias import (
    cargar_figura_propia,
)
from .guion import (
    rehacer_diapositiva,
)
from .guion_json import (
    cargar_guion,
    guardar_guion,
)
from .historial import (
    borrar_historial,
    leer_historial,
    resumen_de_mes,
)
from .pdf_origen import (
    analizar_pdf,
    bloques_del_pdf,
    decidir_modo,
)
from .perfiles import (
    cargar_perfil,
)
from .plantillas import (
    cargar_plantilla,
)
from .previsiones import (
    comparar_modelos,
    estimar_tokens,
    prever_diapositivas,
)
from .terminal import (
    _opciones_de_contenido,
    _opciones_de_diseno_y_salida,
    _opciones_de_encargo,
    _opciones_de_extras,
    _opciones_de_historial,
    _opciones_de_lectura,
    _opciones_de_lote_y_cache,
    _opciones_de_modelo,
)

def construir_parser() -> argparse.ArgumentParser:
    """Define la interfaz de línea de órdenes, agrupada por temas."""
    parser = argparse.ArgumentParser(
        prog="pdf_a_pptx.py",
        description="Convierte un PDF en una presentación .pptx con Claude, GPT o Gemini.",
        epilog=(
            "Ejemplos:\n"
            "  python pdf_a_pptx.py                              (modo interactivo)\n"
            "  python pdf_a_pptx.py apunte.pdf\n"
            "  python pdf_a_pptx.py apunte.pdf -o tema3.pptx --max-diapositivas 18\n"
            "  python pdf_a_pptx.py apunte.pdf --modelo claude-opus-5-5 --effort xhigh\n"
            "  python pdf_a_pptx.py apunte.pdf --modelo gpt-6.2-sol --detalle-pdf low\n"
            "  python pdf_a_pptx.py apunte.pdf --modelo gemini-4-hydrogen --servicio flex\n"
            "  python pdf_a_pptx.py apunte.pdf --comparar claude-sonnet-5-5 gemini-4-hydrogen\n"
            "  python pdf_a_pptx.py apunte.pdf --paginas 10-25 --modo documento --figuras\n"
            "  python pdf_a_pptx.py apunte.pdf --plantilla umh-azul\n"
            "  python pdf_a_pptx.py --listar-plantillas\n"
            "  python pdf_a_pptx.py --crear-plantilla mi_presentacion.pptx\n"
            "  python pdf_a_pptx.py apunte.pdf --guion-salida guion.json\n"
            "  python pdf_a_pptx.py --desde-guion guion.json -o tema3.pptx\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("pdf", nargs="?", type=Path, help="PDF de entrada")
    parser.add_argument("-o", "--salida", type=Path, help="fichero .pptx de salida")

    _opciones_de_modelo(parser)
    _opciones_de_lectura(parser)
    g = parser.add_argument_group("contenido")
    _opciones_de_contenido(g)
    _opciones_de_lote_y_cache(g)
    _opciones_de_extras(g)
    _opciones_de_historial(g)
    _opciones_de_encargo(g)
    _opciones_de_diseno_y_salida(parser)
    return parser


def _esfuerzo_pedido(args: argparse.Namespace) -> str | None:
    if args.effort == "modelo":
        return None
    return esfuerzo_defecto(args.modelo) if args.effort == "auto" else args.effort


def configurar(args: argparse.Namespace) -> Config:
    """Traduce los argumentos a una Config validada."""
    cfg = Config(
        pdf=args.pdf,
        salida=args.salida,
        modelo=args.modelo,
        effort=_esfuerzo_pedido(args),
        max_tokens=args.max_tokens or max_tokens_defecto(args.modelo),
        detalle_pdf=args.detalle_pdf,
        verbosidad=args.verbosidad,
        servicio=args.servicio,
        modo_pro=args.modo_pro,
        modo=args.modo,
        paginas_por_lote=args.paginas_por_lote,
        max_diapositivas=args.max_diapositivas,
        idioma=args.idioma,
        publico=args.publico,
        tono=args.tono,
        notas=not args.sin_notas,
        indice=not args.sin_indice,
        cierre=not args.sin_cierre,
        figuras=args.figuras or args.figuras_hueco or args.figuras_vectoriales,
        figuras_hueco=args.figuras_hueco,
        figuras_vectoriales=args.figuras_vectoriales,
        repesca=not args.sin_repesca,
        planificar=args.planificar,
        lotes_paralelo=args.lotes_a_la_vez,
        ecuaciones_editables=args.ecuaciones_editables,
        verificar=not args.sin_verificar,
        instrucciones=args.instrucciones,
        bloques=[b.strip() for b in args.bloques.split("|") if b.strip()],
        historial=not args.sin_historial,
        cache=not args.sin_cache,
        modo_lote=args.modo_lote,
        tope_coste=max(0.0, args.tope_coste),
        preguntas=max(0, args.preguntas),
        preguntas_destino=args.preguntas_destino,
        extras=[
            *(["guion-clase"] if args.guion_de_clase else []),
            *(["resumen"] if args.resumen else []),
            *(["pdf"] if args.exportar_pdf else []),
        ],
        figuras_propias=_figuras_propias(args.figura),
        plantilla=cargar_plantilla(args.plantilla),
        color=args.color,
        guion_salida=args.guion_salida,
        contrasena=args.contrasena,
        clave=args.clave,
    )

    # El perfil rellena lo que no se haya pedido explícitamente: lo que se
    # escribe en la orden manda sobre lo guardado.
    if args.perfil:
        perfil = cargar_perfil(args.perfil)
        if args.idioma == IDIOMA:
            cfg.idioma = perfil.idioma or cfg.idioma
        if args.publico == PUBLICO:
            cfg.publico = perfil.publico or cfg.publico
        if args.tono == TONO:
            cfg.tono = perfil.tono or cfg.tono
        if not args.instrucciones:
            cfg.instrucciones = perfil.instrucciones
        log.info("Perfil «%s»: %s", perfil.nombre, perfil.descripcion or "sin descripción")

    if cfg.max_tokens < 1000:
        raise ErrorDeUso("--max-tokens debe ser al menos 1000.")
    if cfg.paginas_por_lote < 1:
        raise ErrorDeUso("--paginas-por-lote debe ser 1 o más.")
    if cfg.max_diapositivas < 0:
        raise ErrorDeUso("--max-diapositivas debe ser 1 o más, o 0 para automático.")
    if cfg.color and not re.fullmatch(r"#?[0-9A-Fa-f]{6}", cfg.color):
        raise ErrorDeUso(f"--color debe ser un hexadecimal de 6 dígitos, no {cfg.color!r}.")

    if args.paginas:
        coincidencia = re.fullmatch(r"\s*(\d+)\s*(?:[-:]\s*(\d+))?\s*", args.paginas)
        if not coincidencia:
            raise ErrorDeUso(f"--paginas no se entiende: {args.paginas!r}. Usa «5-30» o «7».")
        primera = int(coincidencia.group(1))
        ultima = int(coincidencia.group(2) or primera)
        if primera < 1 or ultima < primera:
            raise ErrorDeUso(f"Rango de páginas inválido: {args.paginas!r}.")
        cfg.paginas = (primera, ultima)
    return cfg


def resolver_salida(indicada: Path | None, por_defecto: Path) -> Path:
    """
    Decide dónde se escribe el .pptx.

    Una ruta con carpeta se respeta tal cual. Un nombre suelto va a DIR_SALIDAS
    si se ha puesto una y se puede escribir en ella; si no, junto al PDF de
    origen, que es donde se espera encontrar lo que sale de él.
    """
    nombre = (indicada or por_defecto).name
    if indicada is not None and (indicada.is_absolute() or len(indicada.parts) > 1):
        return indicada.expanduser()

    if _configuracion.DIR_SALIDAS:
        carpeta = _configuracion.DIR_SALIDAS.expanduser()
        try:
            carpeta.mkdir(parents=True, exist_ok=True)
            return carpeta / nombre
        except OSError as exc:
            log.debug("No puedo usar la carpeta de salidas %s: %s", carpeta, exc)
    return por_defecto.parent / nombre


def listar_historial() -> int:
    """Enseña las conversiones anotadas y lo que llevas gastado este mes."""
    apuntes = leer_historial()
    if not apuntes:
        print(
            f"\nEl historial está vacío ({_historial.ruta_historial()}).\n"
            "Se anota una línea por conversión; con --sin-historial no se anota.\n"
        )
        return 0

    print(f"\n{len(apuntes)} conversión(es) anotadas en {_historial.ruta_historial()}:\n")
    print(f"  {'Fecha':<17}{'PDF':<30}{'Modelo':<20}{'Diap.':>6}{'Coste':>10}")
    for apunte in apuntes[:40]:
        fecha = apunte.fecha[:16].replace("T", " ")
        pdf = apunte.pdf if len(apunte.pdf) <= 28 else apunte.pdf[:27] + "…"
        modelo = apunte.modelo.removeprefix("claude-")[:19]
        print(
            f"  {fecha:<17}{pdf:<30}{modelo:<20}"
            f"{apunte.diapositivas:>6}{apunte.coste_escrito():>10}"
        )
    if len(apuntes) > 40:
        print(f"  … y {len(apuntes) - 40} más.")

    cuantas, total, incompleto = resumen_de_mes(apuntes)
    mes = datetime.now().strftime("%Y-%m")
    cifra = f"{total:.2f} $".replace(".", ",")
    coletilla = " (alguna sin tarifa conocida)" if incompleto else ""
    print(f"\nEste mes ({mes}): {cuantas} conversión(es), {cifra}{coletilla}.")
    print("Los costes son aproximados, con la tarifa del día de cada conversión.\n")
    return 0


def vaciar_historial() -> int:
    """Borra el historial de conversiones."""
    if borrar_historial():
        print(f"\nHistorial vaciado ({_historial.ruta_historial()}).\n")
    else:
        print("\nNo había historial que vaciar.\n")
    return 0


def listar_bloques(cfg: Config) -> int:
    """Enseña los bloques que trae el índice del PDF, listos para copiar."""
    if cfg.pdf is None:
        raise ErrorDeUso("Falta el PDF del que listar los bloques.")
    bloques = bloques_del_pdf(cfg.pdf, cfg.contrasena)
    if not bloques:
        print(
            f"\n«{cfg.pdf.name}» no trae marcadores (el índice lateral del lector de PDF).\n"
            "Puedes escribir los bloques a mano:\n"
            '  --bloques "Transporte neumático | Transporte mecánico | Trazabilidad"\n'
        )
        return 0
    print(f"\n{len(bloques)} bloque(s) en el índice de «{cfg.pdf.name}»:\n")
    for titulo, pagina in bloques:
        print(f"  pág. {pagina:>4}  {titulo}")
    print("\nPara usarlos tal cual:\n  --bloques \"" + " | ".join(t for t, _ in bloques) + '"\n')
    return 0


def rehacer_desde_argumentos(cfg: Config, args: argparse.Namespace) -> int:
    """Rehace una diapositiva de un guion guardado y lo vuelve a escribir."""
    if not args.desde_guion:
        raise ErrorDeUso("--rehacer trabaja sobre un guion ya generado: añade --desde-guion GUION.json")
    guion = cargar_guion(args.desde_guion)
    numero = args.rehacer
    if not 1 <= numero <= len(guion.diapositivas):
        raise ErrorDeUso(
            f"La diapositiva {numero} no existe: el guion tiene {len(guion.diapositivas)}."
        )
    if cfg.pdf is None:
        raise ErrorDeUso("Falta el PDF de origen: --rehacer necesita volver a mirar su página.")

    posicion = numero - 1
    vieja = guion.diapositivas[posicion]
    vecinas = [d.titulo for d in guion.diapositivas[max(0, posicion - 2) : posicion + 3] if d is not vieja]
    info = analizar_pdf(cfg.pdf, cfg.contrasena)
    modo = decidir_modo(info, cfg.modo)
    ajustar_max_tokens(cfg)

    log.info("Rehaciendo la diapositiva %d: «%s»", numero, vieja.titulo)
    cliente = _cliente.crear_cliente(cfg.clave, cfg.modelo)
    nueva = rehacer_diapositiva(cliente, cfg, vieja, args.matiz, vecinas, modo)
    guion.diapositivas[posicion] = nueva

    destino = guardar_guion(guion, args.desde_guion, sobrescribir=True)
    log.info("✓ «%s»\n  Guion actualizado en %s\n  %s", nueva.titulo, destino, cfg.contador.resumen())
    coste = cfg.contador.coste_escrito(cfg.modelo)
    if coste:
        log.info("  %s", coste)
    return 0


def _figuras_propias(crudos: Sequence[str]) -> dict[int, str]:
    """
    Traduce los «--figura 7=mapa.png» a {página: ruta}.

    Se comprueba aquí que el fichero existe y se puede leer, para fallar al
    arrancar y no a mitad del montaje, con la conversión ya pagada.
    """
    propias: dict[int, str] = {}
    for crudo in crudos or ():
        if "=" not in crudo:
            raise ErrorDeUso(f"«--figura {crudo}» se escribe así: --figura 7=ruta/imagen.png")
        pagina, _, ruta = crudo.partition("=")
        try:
            numero = int(pagina.strip())
        except ValueError as exc:
            raise ErrorDeUso(f"«{pagina.strip()}» no es un número de página.") from exc
        if numero < 1:
            raise ErrorDeUso("Las páginas se cuentan desde 1.")
        cargar_figura_propia(ruta.strip())  # si no vale, que se sepa ahora
        propias[numero] = str(Path(ruta.strip()).expanduser())
    return propias


def estimar_desde_argumentos(cfg: Config) -> int:
    """Enseña lo que costaría la conversión, y con qué otros modelos, sin gastar nada."""
    if cfg.pdf is None:
        raise ErrorDeUso("Falta el PDF que estimar.")
    info = analizar_pdf(cfg.pdf, cfg.contrasena)
    modo = decidir_modo(info, cfg.modo)
    estimacion = estimar_tokens(cfg, info, modo)

    print(f"\n{cfg.pdf.name}: {estimacion.resumen(cfg.modelo)}")
    previstas = prever_diapositivas(cfg, info, leer_historial())
    print(f"Diapositivas: {previstas.escrito()} · según {previstas.origen}")
    if previstas.recortado:
        print(f"  El máximo ({cfg.max_diapositivas}) es bajo para este PDF: el modelo condensará. Con {previstas.sugerido} no haría falta.")
    costes = comparar_modelos(estimacion, cfg.modelo)
    if costes:
        print("\nCon cada modelo:")
        for nombre, dolares in costes:
            marca = "→" if nombre == cfg.modelo else " "
            cifra = f"{dolares:.2f} $".replace(".", ",") if dolares >= 0.01 else "<0,01 $"
            print(f"  {marca} {nombre:<22} ~{cifra}")
    print(
        "\nEs una estimación, no un presupuesto: depende de cuánto texto tenga cada\n"
        "página de verdad y de lo que el modelo decida escribir. Los reintentos no\n"
        "se cuentan. El coste real se enseña al terminar la conversión.\n"
    )
    return 0


def listar_figuras(cfg: Config, exportar: Path | None = None) -> int:
    """Enseña las figuras que se detectan en el PDF, y opcionalmente las guarda."""
    if cfg.pdf is None:
        raise ErrorDeUso("Falta el PDF del que listar las figuras.")
    figuras = catalogo_de_figuras(cfg.pdf, cfg.contrasena, cfg.paginas)
    if not figuras:
        print("\nNo se ha detectado ninguna figura aprovechable.")
        if _utiles._pymupdf() is None:
            print("Instala PyMuPDF (pip install pymupdf) para reconocer los esquemas vectoriales.")
        return 0

    print(f"\n{len(figuras)} figura(s) en «{cfg.pdf.name}»:\n")
    print(f"  {'Pág.':>5}  {'Tipo':<10} {'Tamaño':>12}  {'Punt.':>6}  Rótulo")
    for figura in figuras:
        print(
            f"  {figura.pagina:>5}  {figura.tipo:<10} "
            f"{f'{figura.ancho}×{figura.alto}':>12}  {figura.puntuacion:>6.2f}  "
            f"{(figura.rotulo or '')[:48]}"
        )

    if exportar is not None:
        exportar.mkdir(parents=True, exist_ok=True)
        for numero, figura in enumerate(figuras, 1):
            extension = "jpg" if figura.datos.startswith(b"\xff\xd8") else "png"
            destino = exportar / f"p{figura.pagina:03d}-{numero:02d}-{figura.tipo}.{extension}"
            destino.write_bytes(figura.datos)
        print(f"\n{len(figuras)} imagen(es) en {exportar}")
    print()
    return 0
