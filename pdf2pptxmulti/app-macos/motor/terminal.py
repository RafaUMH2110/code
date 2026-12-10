"""
Módulo `terminal` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence

from .claves import (
    claves_disponibles,
    elegir_clave,
    comprobar_clave,
)
from .catalogo import (
    CATALOGO,
    PROVEEDORES,
    SERVICIOS,
    VERBOSIDADES,
    esfuerzo_defecto,
    esfuerzos_de,
    max_tokens_defecto,
    modelos_de,
    nombre_proveedor,
    proveedor_de,
)
from .configuracion import (
    FECHA_TARIFA,
    IDIOMA,
    MAX_DIAPOSITIVAS,
    MAX_TOKENS,
    MODELO,
    MODELOS,
    MODO_LECTURA,
    PAGINAS_POR_LOTE,
    PLANTILLA,
    PUBLICO,
    TONO,
)
from .proveedores import (
    ADAPTADORES,
)
from .datos import (
    Config,
    ErrorDeUso,
)
from .perfiles import (
    Perfil,
    cargar_perfil,
    carpeta_perfiles,
    guardar_perfil,
    perfiles_disponibles,
)
from .plantillas import (
    cargar_plantilla,
    plantillas_disponibles,
)
from .utiles import (
    preguntar,
)

# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 9. MODELOS DISPONIBLES                                                   ║
# ╚═══════════════════════════════════════════════════════════════════════════╝


def listar_claves() -> int:
    """Muestra las claves de API disponibles por proveedor, sin enseñar ninguna entera."""
    disponibles = claves_disponibles()
    if not disponibles:
        print("\nNo hay ninguna clave de API. Define en el entorno la del proveedor que uses:\n")
        for ficha in PROVEEDORES.values():
            print(f"  {ficha.nombre:10} {ficha.variable:20} {ficha.url_claves}")
        print(
            "\nSe pueden tener varias de cada uno (OPENAI_API_KEY_UMH, OPENAI_API_KEY_PERSONAL…)\n"
            "y elegir con --clave.\n"
        )
        return 1
    print("\nClaves de API disponibles (--clave <nombre o sufijo>):")
    for ficha in PROVEEDORES.values():
        suyas = [c for c in disponibles if c.proveedor == ficha.id]
        print(f"\n  {ficha.nombre}")
        if not suyas:
            print(f"    (ninguna: define {ficha.variable})")
        for posicion, clave in enumerate(suyas):
            marca = " ← la que se usa si no eliges" if posicion == 0 else ""
            print(f"    {clave.nombre:34} {clave.origen}{marca}")
    print(
        "\nEjemplos:\n"
        "  python pdf_a_pptx.py apunte.pdf --clave UMH\n"
        "  python pdf_a_pptx.py --clave OPENAI_API_KEY --comprobar-clave\n"
    )
    return 0


def listar_perfiles() -> int:
    """Muestra los perfiles de redacción guardados."""
    disponibles = perfiles_disponibles()
    if not disponibles:
        print(
            "\nNo hay ningún perfil guardado todavía. Para crear uno:\n"
            '  python pdf_a_pptx.py --guardar-perfil primero \\\n'
            '      --publico "alumnos de primero, sin base previa" \\\n'
            '      --tono "divulgativo, con ejemplos cotidianos"\n'
        )
        return 0
    print("\nPerfiles de redacción (--perfil <nombre>):\n")
    for nombre in disponibles:
        perfil = cargar_perfil(nombre)
        print(f"  {nombre}")
        if perfil.descripcion:
            print(f"      {perfil.descripcion}")
        for etiqueta, valor in (
            ("público", perfil.publico),
            ("tono", perfil.tono),
            ("idioma", perfil.idioma),
            ("instrucciones", perfil.instrucciones),
        ):
            if valor:
                recorte = valor if len(valor) <= 90 else valor[:87] + "…"
                print(f"      {etiqueta}: {recorte}")
    print(f"\n  Se guardan en {carpeta_perfiles()}\n")
    return 0


def guardar_perfil_desde_argumentos(args: argparse.Namespace) -> int:
    """Crea un perfil con el público, el tono y las instrucciones adicionales de la orden."""
    perfil = Perfil(
        nombre=args.guardar_perfil,
        descripcion=args.instrucciones[:80] if args.instrucciones else "",
        idioma=args.idioma,
        publico=args.publico,
        tono=args.tono,
        instrucciones=args.instrucciones,
    )
    ruta = guardar_perfil(perfil)
    print(f"\nPerfil «{perfil.nombre}» guardado en {ruta}")
    print(f"Úsalo con:  python pdf_a_pptx.py apunte.pdf --perfil {ruta.stem}\n")
    return 0


def comprobar_clave_elegida(nombre: str) -> int:
    """Comprueba contra la API que la clave elegida sirve. No gasta tokens."""
    print(f"\nComprobando {nombre or 'la clave preferida'}…")
    sirve, mensaje = comprobar_clave(nombre)
    print(("  ✓ " if sirve else "  ✖ ") + mensaje + "\n")
    return 0 if sirve else 1


def listar_modelos(clave: str = "") -> int:
    """Muestra el catálogo local y, con las claves que haya, los modelos reales de cada cuenta."""
    print("\nCatálogo del programa (--modelo <identificador>):")
    for ficha in PROVEEDORES.values():
        print(f"\n  {ficha.nombre}")
        print(f"  {'modelo':22} {'$/M entrada':>11} {'$/M salida':>10}  {'esfuerzo':<38} flex")
        for nombre in modelos_de(ficha.id):
            modelo = CATALOGO[nombre]
            marca = " ← por defecto" if nombre == MODELO else ""
            esfuerzos = " ".join(f"[{e}]" if e == modelo.esfuerzo_defecto else e for e in modelo.esfuerzos)
            flex = "sí" if modelo.flex else "—"
            print(f"  {nombre:22} {modelo.precio[0]:>11.2f} {modelo.precio[1]:>10.2f}  {esfuerzos:<38} {flex}")
            print(f"  {'':22} {modelo.descripcion}{marca}")
    print(
        f"\n  Tarifa de {FECHA_TARIFA}, en dólares por millón de tokens, según cada proveedor.\n"
        "  Entre corchetes, el esfuerzo que se usa si no se pide otro."
    )

    pedida = (clave or "").strip()
    for ficha in PROVEEDORES.values():
        if not claves_disponibles(ficha.id):
            continue
        print(f"\nModelos activos en tu cuenta de {ficha.nombre}:\n")
        try:
            try:
                elegida = elegir_clave(pedida, ficha.id)
            except ErrorDeUso:
                elegida = elegir_clave("", ficha.id)  # la pedida es de otro proveedor
            adaptador = ADAPTADORES[ficha.id]
            sdk = adaptador.crear_sdk(elegida.valor, espera=30.0, reintentos=1)
            for identificador, nombre_visible, _tope in adaptador.listar_modelos(sdk):
                print(f"  {identificador:34} {nombre_visible}")
        except ErrorDeUso as exc:
            print(f"  (no consultado: {exc.args[0].splitlines()[0]})")
        except Exception as exc:  # noqa: BLE001 - informativo, no debe abortar
            print(f"  (no se ha podido consultar: {ADAPTADORES[ficha.id].explicar(exc, Config())})")
    print()
    return 0


def preguntar_si_no(texto: str, por_defecto: bool) -> bool:
    """Pregunta de sí/no."""
    respuesta = preguntar(f"{texto} (s/n)", "s" if por_defecto else "n").lower()
    return respuesta.startswith(("s", "y"))


def elegir_de_lista(texto: str, opciones: Sequence[str], por_defecto: int = 0) -> str:
    """Elige una opción por número (o escribiendo otro valor)."""
    print(f"\n{texto}")
    for i, opcion in enumerate(opciones, 1):
        marca = " ←" if i - 1 == por_defecto else ""
        print(f"  {i}. {opcion}{marca}")
    elegido = preguntar("Número u otro valor", str(por_defecto + 1))
    if elegido.isdigit() and 1 <= int(elegido) <= len(opciones):
        return opciones[int(elegido) - 1]
    return elegido


def menu_interactivo(cfg: Config) -> Config:
    """Pide por consola lo imprescindible cuando se ejecuta sin argumentos."""
    print("\n" + "═" * 70)
    print("  PDF → PowerPoint con Claude, GPT o Gemini")
    print("═" * 70)

    while True:
        ruta = Path(preguntar("\nRuta del PDF").strip().strip("'\"")).expanduser()
        if ruta.is_file():
            cfg.pdf = ruta
            break
        print(f"  No encuentro «{ruta}». Arrastra el fichero a la terminal para pegar su ruta.")

    cfg.salida = Path(preguntar("Fichero .pptx de salida", cfg.pdf.with_suffix(".pptx").name))

    disponibles = list(plantillas_disponibles())
    if disponibles:
        elegida = elegir_de_lista(
            "Plantilla de diseño:", ["(la incorporada)"] + disponibles, 0
        )
        if elegida != "(la incorporada)":
            cfg.plantilla = cargar_plantilla(elegida)

    cfg.modelo = elegir_de_lista(
        "Modelo:",
        [f"{n}  — {nombre_proveedor(CATALOGO[n].proveedor)}: {d}" for n, d in MODELOS.items()],
        list(MODELOS).index(MODELO),
    ).split("  —")[0].strip()
    cfg.max_tokens = max_tokens_defecto(cfg.modelo)

    # La clave solo se pregunta si hay entre qué elegir para ese proveedor.
    claves = claves_disponibles(proveedor_de(cfg.modelo))
    if len(claves) > 1:
        cfg.clave = elegir_de_lista(
            "Clave de API (qué cuenta paga esta conversión):",
            [f"{c.nombre}  — {c.origen}" for c in claves],
            0,
        ).split("  —")[0].strip()

    esfuerzos = list(esfuerzos_de(cfg.modelo))
    cfg.effort = elegir_de_lista(
        "Esfuerzo del modelo (más esfuerzo = mejor síntesis, más lento y caro):",
        esfuerzos,
        esfuerzos.index(esfuerzo_defecto(cfg.modelo)),
    )
    cfg.modo = elegir_de_lista(
        "Cómo leer el PDF:",
        ["auto", "documento  (el modelo ve texto y figuras)", "texto  (solo texto, más barato)"],
        0,
    ).split("  ")[0]

    maximo = preguntar("Número máximo de diapositivas", str(cfg.max_diapositivas))
    if maximo.isdigit() and int(maximo) > 0:
        cfg.max_diapositivas = int(maximo)

    cfg.notas = preguntar_si_no("¿Incluir notas del ponente?", cfg.notas)
    cfg.figuras = preguntar_si_no("¿Intentar llevar las figuras del PDF a las diapositivas?", cfg.figuras)
    print()
    return cfg


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 11. LÍNEA DE ÓRDENES Y PUNTO DE ENTRADA                                  ║
# ╚═══════════════════════════════════════════════════════════════════════════╝


def _opciones_de_modelo(parser: argparse.ArgumentParser) -> None:
    """Modelo, esfuerzo, tope de salida y claves de API."""
    g = parser.add_argument_group("modelo")
    g.add_argument(
        "--modelo",
        default=MODELO,
        help=f"identificador del modelo (por defecto {MODELO}); claude-…, gpt-… o gemini-…",
    )
    g.add_argument(
        "--effort",
        choices=["auto", "none", "minimal", "low", "medium", "high", "xhigh", "max", "modelo"],
        default="auto",
        help="cuánto razona; «auto» usa el nivel recomendado para el modelo y «modelo» no envía nada",
    )
    g.add_argument(
        "--max-tokens",
        type=int,
        default=None,
        help=f"tope de salida por llamada (por defecto {MAX_TOKENS} en Claude y 32000 en GPT y Gemini)",
    )
    g.add_argument(
        "--detalle-pdf",
        choices=["auto", "low", "medium", "high"],
        default="auto",
        help="OpenAI y Google: resolución con que se leen las páginas (medium solo en Google)",
    )
    g.add_argument(
        "--verbosidad", choices=list(VERBOSIDADES), default="auto", help="solo OpenAI: extensión de la respuesta"
    )
    g.add_argument(
        "--servicio",
        choices=list(SERVICIOS),
        default="estandar",
        help="«flex»: mitad de precio y más lento (Gemini, gpt-6.1-terra y gpt-6-luna)",
    )
    g.add_argument("--modo-pro", action="store_true", help="solo OpenAI: reasoning.mode=pro (más lento y caro)")
    g.add_argument("--listar-modelos", action="store_true", help="muestra los modelos y termina")
    g.add_argument(
        "--clave",
        default="",
        metavar="NOMBRE",
        help="qué clave de API usar cuando hay varias (nombre completo o sufijo, p. ej. UMH)",
    )
    g.add_argument("--listar-claves", action="store_true", help="muestra las claves disponibles y termina")
    g.add_argument(
        "--comprobar-clave",
        action="store_true",
        help="pregunta a la API si la clave elegida sirve (no gasta tokens) y termina",
    )


def _opciones_de_lectura(parser: argparse.ArgumentParser) -> None:
    """Cómo se lee el PDF: modo, páginas, lotes y contraseña."""
    g = parser.add_argument_group("lectura del PDF")
    g.add_argument("--modo", choices=["auto", "documento", "texto"], default=MODO_LECTURA, help="cómo leer el PDF")
    g.add_argument("--paginas", help="rango de páginas a convertir, p. ej. 5-30")
    g.add_argument(
        "--paginas-por-lote", type=int, default=PAGINAS_POR_LOTE, help=f"páginas por llamada ({PAGINAS_POR_LOTE})"
    )
    g.add_argument("--contrasena", help="contraseña del PDF, si está protegido")


def _opciones_de_contenido(g: argparse._ArgumentGroup) -> None:
    """Qué lleva la presentación: idioma, público, tono, partes y figuras."""
    g.add_argument(
        "--max-diapositivas", type=int, default=MAX_DIAPOSITIVAS, help=f"orientativo, sin portada ni cierre; 0 = automático ({MAX_DIAPOSITIVAS})"
    )
    g.add_argument("--idioma", default=IDIOMA, help=f"idioma de la presentación ({IDIOMA})")
    g.add_argument("--publico", default=PUBLICO, help=f"a quién va dirigida ({PUBLICO})")
    g.add_argument("--tono", default=TONO, help=f"tono de la redacción ({TONO})")
    g.add_argument("--sin-notas", action="store_true", help="no generar notas del ponente")
    g.add_argument("--sin-indice", action="store_true", help="no incluir diapositiva de índice")
    g.add_argument("--sin-cierre", action="store_true", help="no incluir diapositiva final")
    g.add_argument("--figuras", action="store_true", help="llevar imágenes del PDF a las diapositivas")
    g.add_argument(
        "--sin-verificar",
        action="store_true",
        help="no contrastar las cifras y siglas de las diapositivas con el PDF",
    )
    g.add_argument(
        "--lotes-a-la-vez",
        type=int,
        default=0,
        metavar="N",
        help="lotes que se redactan a la vez (0 = automático: 3 con --planificar, si no, uno a uno; máx. 4)",
    )
    g.add_argument(
        "--planificar",
        action="store_true",
        help="antes de redactar, una llamada más lee el documento y reparte el contenido",
    )
    g.add_argument(
        "--sin-repesca",
        action="store_true",
        help="no reintentar las páginas que no hayan dado ninguna diapositiva",
    )
    g.add_argument(
        "--figuras-hueco",
        action="store_true",
        help="en vez de la imagen, deja un marco vacío con su forma para pegarla a mano",
    )
    g.add_argument(
        "--figuras-vectoriales",
        action="store_true",
        help="las figuras que son dibujos vectoriales (GRAFCET, diagramas, gráficas) van además "
        "como SVG editable en PowerPoint, con el PNG como alternativa; implica --figuras",
    )


def _opciones_de_lote_y_cache(g: argparse._ArgumentGroup) -> None:
    """Batch API, carpetas enteras y caché de lo ya generado."""
    g.add_argument(
        "--modo-lote",
        action="store_true",
        help="manda el trabajo por la Batch API: la mitad de precio, pero sin respuesta inmediata",
    )
    g.add_argument(
        "--recursivo",
        action="store_true",
        help="al convertir una carpeta, baja también a sus subcarpetas",
    )
    g.add_argument(
        "--sin-cache",
        action="store_true",
        help="no reutiliza ni guarda lo ya generado: pide todos los lotes otra vez",
    )
    g.add_argument(
        "--limpiar-cache",
        action="store_true",
        help="vacía la caché de conversiones y termina",
    )


def _opciones_de_extras(g: argparse._ArgumentGroup) -> None:
    """Guion de clase, resumen, figura elegida y preguntas de repaso."""
    g.add_argument(
        "--guion-de-clase",
        action="store_true",
        help="escribe además un guion de clase en Markdown, con las notas del ponente",
    )
    g.add_argument(
        "--exportar-pdf",
        action="store_true",
        help="exporta además la presentación a PDF (necesita LibreOffice)",
    )
    g.add_argument(
        "--resumen",
        action="store_true",
        help="escribe además un resumen en Markdown de lo expuesto, para publicarlo",
    )
    g.add_argument(
        "--figura",
        action="append",
        metavar="PAGINA=RUTA",
        default=[],
        help="sustituye la figura de esa página por una imagen tuya (repetible)",
    )
    g.add_argument(
        "--preguntas",
        metavar="N",
        type=int,
        default=0,
        help="añade N preguntas de repaso por bloque al final (0 = ninguna)",
    )
    g.add_argument(
        "--preguntas-destino",
        choices=("diapositivas", "documento", "ambos"),
        default="diapositivas",
        help="dónde van las preguntas: al final del .pptx, en un .md aparte, o las dos cosas",
    )


def _opciones_de_historial(g: argparse._ArgumentGroup) -> None:
    """Historial de conversiones."""
    g.add_argument(
        "--historial",
        action="store_true",
        help="muestra el historial de conversiones con el total del mes, y termina",
    )
    g.add_argument(
        "--borrar-historial",
        action="store_true",
        help="vacía el historial de conversiones y termina",
    )
    g.add_argument(
        "--sin-historial",
        action="store_true",
        help="no anota esta conversión en el historial",
    )


def _opciones_de_encargo(g: argparse._ArgumentGroup) -> None:
    """Bloques, rehacer, estimar, figuras sueltas, perfiles e instrucciones."""
    g.add_argument(
        "--bloques",
        default="",
        metavar="\"A | B | C\"",
        help="bloques temáticos de la presentación, separados por «|»; el modelo reparte el contenido entre ellos",
    )
    g.add_argument(
        "--listar-bloques",
        action="store_true",
        help="muestra los bloques que trae el índice del PDF y termina",
    )
    g.add_argument(
        "--rehacer",
        metavar="N",
        type=int,
        default=0,
        help="rehace la diapositiva N de un guion (--desde-guion) y vuelve a guardarlo",
    )
    g.add_argument(
        "--matiz",
        default="",
        help="qué cambiar al rehacer: un atajo (concreta, breve, simple, profunda, titular, dividir) o una frase",
    )
    g.add_argument(
        "--estimar",
        action="store_true",
        help="calcula lo que costaría la conversión (sin llamar a la API) y termina",
    )
    g.add_argument(
        "--listar-figuras",
        action="store_true",
        help="muestra las figuras que se detectan en el PDF, con su página y puntuación, y termina",
    )
    g.add_argument(
        "--exportar-figuras",
        metavar="CARPETA",
        type=Path,
        default=None,
        help="además de listarlas, guarda las figuras como PNG en esa carpeta",
    )
    g.add_argument(
        "--tope-coste",
        type=float,
        default=0.0,
        metavar="DÓLARES",
        help="para la conversión si el coste llega a esta cantidad (0 = sin tope)",
    )
    g.add_argument("--perfil", default="", help="perfil de redacción guardado (público, tono, instrucciones adicionales)")
    g.add_argument("--listar-perfiles", action="store_true", help="muestra los perfiles guardados y termina")
    g.add_argument(
        "--guardar-perfil",
        metavar="NOMBRE",
        default="",
        help="guarda --idioma/--publico/--tono/--instrucciones como perfil con ese nombre y termina",
    )
    g.add_argument("--instrucciones", default="", help="instrucciones adicionales libres, que se añaden al prompt")


def _opciones_de_diseno_y_salida(parser: argparse.ArgumentParser) -> None:
    """Plantillas, color, guion JSON y registro."""
    g = parser.add_argument_group("diseño y salida")
    g.add_argument(
        "--desde-pptx",
        action="store_true",
        help="el PDF viene de un PowerPoint: copiar cada página como diapositiva, sin usar la API",
    )
    g.add_argument(
        "--ecuaciones-editables",
        action="store_true",
        help="las ecuaciones salen como ecuaciones de PowerPoint, no como imagen (sin --desde-pptx, junto con --figuras) "
        "(el modelo las lee y las escribe en LaTeX; usa la API y necesita latex2mathml y mathml2omml)",
    )
    g.add_argument(
        "--plantilla",
        default=PLANTILLA,
        help="nombre (o ruta) de la plantilla de diseño; sin ella se usa la incorporada",
    )
    g.add_argument("--listar-plantillas", action="store_true", help="muestra las plantillas y termina")
    g.add_argument(
        "--crear-plantilla",
        type=Path,
        metavar="PPTX",
        help="deduce una plantilla a partir de una presentación existente y termina",
    )
    g.add_argument("--nombre-plantilla", help="nombre de la plantilla creada con --crear-plantilla")
    g.add_argument("--color", default="", help="color principal en hexadecimal; manda sobre la plantilla")
    g.add_argument("--guion-salida", type=Path, help="guarda además el guion en JSON")
    g.add_argument("--desde-guion", type=Path, help="construye el .pptx desde un guion JSON (sin llamar a la API)")
    g.add_argument("--unir", type=Path, nargs="+", metavar="PDF", help="une estos PDF al de entrada y convierte el resultado")
    g.add_argument("--modificar", metavar="ORDEN", help="aplica un cambio en lenguaje natural al guion de --desde-guion")
    g.add_argument("--traducir", metavar="IDIOMA", help="traduce el guion de --desde-guion y monta la presentación")
    g.add_argument("--comparar", nargs="+", metavar="MODELO", help="convierte con cada uno de estos modelos y compara")
    g.add_argument("-v", "--verbose", action="store_true", help="registro detallado")
