"""
Módulo `claves` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

from . import respaldo_pptx as _respaldo_pptx
from .catalogo import (
    ANTHROPIC,
    PROVEEDORES,
    nombre_proveedor,
    proveedor_de,
    proveedor_de_clave,
)
from .configuracion import (
    MAX_TOKENS_MODELO,
    MAX_TOKENS_RESPALDO,
    PRECIOS,
    _ENV_CARGADOS,
    log,
)
from .datos import (
    Config,
    ErrorDeUso,
)
from .respaldo_pptx import (
    _carpeta_de_plantillas_pptx,
    _carpetas_con_plantillas_pptx,
    instalar_respaldo_pptx,
)

# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 3 bis. CLAVES DE API                                                     ║
# ╚═══════════════════════════════════════════════════════════════════════════╝
#
# Cada proveedor tiene sus claves, y se puede tener más de una de cada —la del
# departamento y la personal, una por proyecto— y elegir cuál se usa en cada
# conversión, sin tocar el entorno ni editar ficheros.
#
# Se reconocen las variables de entorno que se llamen como las de cada proveedor
# (ANTHROPIC_API_KEY, OPENAI_API_KEY, GEMINI_API_KEY o GOOGLE_API_KEY y sus
# variantes: OPENAI_API_KEY_UMH…). Además, cualquier variable con «KEY» en el
# nombre cuyo valor empiece por «sk-ant-» o «sk-proj-». Las del fichero .env
# entran igual, y la app de escritorio añade las que haya guardado en el llavero.
#
# La clave de un proveedor nunca se usa con otro, y nunca se escribe entera en
# el registro ni en pantalla.

# Prefijos tan característicos que bastan aunque la variable se llame de otra forma.
_PREFIJOS_INEQUIVOCOS = (("sk-ant-", ANTHROPIC), ("sk-proj-", "openai"))


@dataclass(frozen=True, slots=True)
class ClaveApi:
    """Una clave de API disponible, con su nombre y de dónde sale."""

    nombre: str  # ANTHROPIC_API_KEY_UMH, «llavero: personal»…
    valor: str
    origen: str  # "el entorno", "el fichero .env", "el llavero de macOS"
    proveedor: str = ANTHROPIC

    @property
    def pista(self) -> str:
        """Los cuatro últimos caracteres. Ya no se enseña en ninguna parte; queda para quien lo use."""
        return f"…{self.valor[-4:]}" if len(self.valor) >= 4 else "…"

    @property
    def etiqueta(self) -> str:
        """
        Solo el nombre de la clave, sin de dónde sale.

        Las del llavero se registran como «llavero: ANTHROPIC_API_KEY_ARP»
        para que no choquen con una variable de entorno que se llame igual.
        Ese prefijo sirve para elegirla, no para enseñarla.
        """
        return self.nombre.split(": ", 1)[-1].strip() or self.nombre

    @property
    def descripcion(self) -> str:
        return f"{self.nombre} ({self.origen})"


# Claves que añade quien use el módulo (la app de escritorio, con el llavero).
_claves_externas: list[ClaveApi] = []


def registrar_clave(nombre: str, valor: str, origen: str, proveedor: str = "") -> None:
    """Añade una clave a la lista de disponibles (la usa la app con el llavero)."""
    valor = (valor or "").strip()
    if not valor:
        return
    proveedor = proveedor or proveedor_de_clave(valor) or ANTHROPIC
    _claves_externas[:] = [c for c in _claves_externas if c.nombre != nombre]
    _claves_externas.append(ClaveApi(nombre=nombre, valor=valor, origen=origen, proveedor=proveedor))


def olvidar_claves_externas() -> None:
    """Vacía las claves añadidas con `registrar_clave`."""
    _claves_externas.clear()


def _proveedor_de_variable(nombre: str, valor: str) -> str | None:
    """De qué proveedor es la clave de esa variable de entorno; None si no es una clave."""
    for ficha in PROVEEDORES.values():
        if ficha.patron_variable.match(nombre):
            return ficha.id
    if "KEY" in nombre.upper():
        for prefijo, proveedor in _PREFIJOS_INEQUIVOCOS:
            if valor.startswith(prefijo):
                return proveedor
    return None


def claves_disponibles(proveedor: str | None = None) -> list[ClaveApi]:
    """
    Las claves a las que se puede echar mano (de un proveedor o de todos), la preferida primero.

    Por proveedor: la canónica (ANTHROPIC_API_KEY, OPENAI_API_KEY,
    GEMINI_API_KEY), después el resto del entorno por orden alfabético y al
    final las que haya registrado la app.
    """
    encontradas: list[ClaveApi] = []
    for nombre, valor in sorted(os.environ.items()):
        valor = (valor or "").strip()
        if not valor:
            continue
        de_quien = _proveedor_de_variable(nombre, valor)
        if de_quien is None:
            continue
        origen = "el fichero .env" if nombre in _ENV_CARGADOS else "el entorno"
        encontradas.append(ClaveApi(nombre=nombre, valor=valor, origen=origen, proveedor=de_quien))

    orden = list(PROVEEDORES)
    # La canónica va primero; así, sin elegir nada, se usa la de siempre.
    encontradas.sort(
        key=lambda c: (orden.index(c.proveedor), c.nombre != PROVEEDORES[c.proveedor].variable, c.nombre)
    )
    # Sin duplicar por valor: la misma clave en dos variables es una sola.
    vistas, unicas = set(), []
    for clave in [*encontradas, *_claves_externas]:
        if proveedor not in (None, clave.proveedor):
            continue
        if clave.valor not in vistas:
            vistas.add(clave.valor)
            unicas.append(clave)
    return unicas


def parece_clave(texto: str) -> bool:
    """¿Es esto una clave (de quien sea) y no el nombre de una? Para no repetirla en un mensaje."""
    if texto.startswith(("sk-", "AIza", "AQ.")):
        return True
    return (
        len(texto) >= 24
        and " " not in texto
        and any(c.islower() for c in texto)
        and any(c.isdigit() for c in texto)
    )


def elegir_clave(nombre: str = "", proveedor: str = ANTHROPIC) -> ClaveApi:
    """
    Busca una clave de ese proveedor por nombre; sin nombre, devuelve la preferida.

    El nombre puede ser el completo (`OPENAI_API_KEY_UMH`), un sufijo cómodo de
    escribir (`UMH`) o la clave entera (útil para la app, que la saca del llavero).
    """
    ficha = PROVEEDORES[proveedor]
    disponibles = claves_disponibles(proveedor)
    nombre = (nombre or "").strip()

    if nombre:  # ¿han pasado la clave entera?
        conocida = next((c for c in claves_disponibles() if c.valor == nombre), None)
        de_quien = conocida.proveedor if conocida else proveedor_de_clave(nombre)
        if conocida or (de_quien and len(nombre) >= 12):
            if de_quien != proveedor:
                raise ErrorDeUso(
                    f"Esa clave es de {nombre_proveedor(de_quien)} y el modelo elegido es de {ficha.nombre}."
                )
            return conocida or ClaveApi("clave indicada", nombre, "quien llama", proveedor)

    if not disponibles:
        raise ErrorDeUso(
            f"Falta la clave de API de {ficha.nombre}. Define {ficha.variable} en el entorno o en un\n"
            "fichero .env junto al script (copia .env.example). Se obtiene en\n"
            f"{ficha.url_claves}."
        )
    if not nombre:
        return disponibles[0]

    buscado = nombre.upper()
    for comparar in (
        lambda c: c.nombre.upper() == buscado,  # nombre exacto
        lambda c: c.nombre.upper().endswith("_" + buscado),  # sufijo: «UMH»
        lambda c: buscado in c.nombre.upper(),  # cualquier trozo
    ):
        elegida = next((c for c in disponibles if comparar(c)), None)
        if elegida is not None:
            return elegida

    lista = "\n".join(f"   · {c.nombre}  ({c.origen})" for c in disponibles)
    buscada = "como la indicada" if parece_clave(nombre) else f"que se llame «{nombre}»"
    raise ErrorDeUso(f"No encuentro ninguna clave de {ficha.nombre} {buscada}.\nDisponibles:\n{lista}")


_limites: dict[str, int] = {}


# Modelos cuyo tope sale del respaldo porque ni están en la tabla ni los ha
# dicho la API. Va aparte de `_limites` para que la interfaz pueda decir que
# el número es orientativo aunque ya esté en la caché.
_estimados: set[str] = set()


def max_tokens_del_modelo(modelo: str, clave: str = "", preguntar: bool = True) -> int:
    """
    Tope de tokens de salida que admite el modelo.

    Anthropic y Google lo dicen en su lista de modelos: se consulta una vez por
    sesión (no gasta tokens) y se guarda. OpenAI no lo publica. Si no hay clave
    o la consulta falla, se usa la tabla local.
    """
    if modelo in _limites:
        return _limites[modelo]

    proveedor = proveedor_de(modelo)
    if preguntar and proveedor and proveedor != "openai":
        try:
            elegida = elegir_clave(clave, proveedor)
            adaptador = _adaptador(proveedor)
            sdk = adaptador.crear_sdk(elegida.valor, espera=20.0, reintentos=1)
            for identificador, _nombre, tope in adaptador.listar_modelos(sdk):
                if tope:
                    _limites[identificador] = int(tope)
                    _estimados.discard(identificador)
            if modelo in _limites:
                log.debug("Tope de %s según la API: %d tokens", modelo, _limites[modelo])
                return _limites[modelo]
        except Exception as exc:  # noqa: BLE001 - sin red o sin clave: tabla local
            log.debug("No he podido preguntar los límites a la API: %s", exc, exc_info=True)

    tope = MAX_TOKENS_MODELO.get(modelo, MAX_TOKENS_RESPALDO)
    if modelo not in MAX_TOKENS_MODELO:
        _estimados.add(modelo)
    _limites[modelo] = tope
    return tope


def _adaptador(proveedor: str) -> Any:
    # Se importa al usarlo: `proveedores` necesita este módulo para las claves.
    from .proveedores import ADAPTADORES

    return ADAPTADORES[proveedor]


def describir_modelo(modelo: str, clave: str = "", preguntar: bool = True) -> tuple[int, str]:
    """
    Tope de salida del modelo y una frase lista para enseñar en la interfaz.

    Devuelve `(tope, frase)`. Vive en el motor para que la ventana principal y
    las preferencias digan exactamente lo mismo, y para que baste con tocar
    MAX_TOKENS_MODELO y PRECIOS cuando cambien.
    """
    tope = max_tokens_del_modelo(modelo, clave, preguntar=preguntar)

    # Cada número se formatea por separado: un replace sobre la frase entera
    # cambiaría también la coma que separa los dos precios.
    miles = f"{tope:,}".replace(",", ".")
    tarifa = PRECIOS.get(modelo)
    precio = ""
    if tarifa:
        entrada = f"{tarifa[0]:.2f}".replace(".", ",")
        salida = f"{tarifa[1]:.2f}".replace(".", ",")
        precio = f" · {entrada} $/M de entrada y {salida} $/M de salida"

    frase = (
        f"{modelo or 'Este modelo'} admite hasta {miles} tokens de salida "
        f"por llamada{precio}"
    )
    if modelo in _estimados:
        # Ni está en la tabla ni lo ha dicho la API: no prometas un tope que no
        # sabemos. El motor consulta el de verdad al convertir.
        frase += " (estimado: este modelo no está en la tabla)"
    return tope, frase


def aviso_notas(cfg: Config) -> str:
    """
    Avisa si las notas del ponente no se van a poder escribir.

    python-pptx crea la vista de notas a partir de una plantilla suya
    (`templates/notesMaster.xml`). Es un dato del paquete, no código, así que
    un empaquetador que solo copie los `.py` deja la app sin ella y la
    conversión se cae **al final**, con la API ya pagada. Esto se mira antes de
    empezar; devuelve "" si está todo en su sitio.
    """
    if not cfg.notas:
        return ""
    try:
        instalar_respaldo_pptx()
        if _carpeta_de_plantillas_pptx() is not None or _respaldo_pptx._plantillas_incrustadas():
            return ""
    except Exception as exc:  # noqa: BLE001 - informativo, nunca debe abortar
        log.debug("No he podido comprobar la plantilla de notas: %s", exc, exc_info=True)
        return ""
    miradas = "\n".join(f"     · {c}" for c in _carpetas_con_plantillas_pptx())
    return (
        "⚠ No encuentro «notesMaster.xml» en ninguna parte, así que la "
        "presentación se montará SIN notas del ponente.\n"
        "  He mirado en:\n" + miradas + "\n"
        "  Si usas la app empaquetada, reconstrúyela; si no, reinstala python-pptx."
    )


def ajustar_max_tokens(cfg: Config) -> None:
    """Baja `max_tokens` si se pasa del tope del modelo, avisando una vez."""
    tope = max_tokens_del_modelo(cfg.modelo, cfg.clave)
    if cfg.max_tokens > tope:
        log.warning(
            "⚠ %s admite como mucho %s tokens de salida por llamada; bajo el tope de %s a ese valor.",
            cfg.modelo,
            f"{tope:,}".replace(",", "."),
            f"{cfg.max_tokens:,}".replace(",", "."),
        )
        cfg.max_tokens = tope


def comprobar_clave(clave: str, proveedor: str = "") -> tuple[bool, str]:
    """
    Pregunta a la API si la clave sirve, sin gastar tokens.

    Se pide la lista de modelos, que no consume nada. Sin `proveedor`, se deduce
    de la clave pedida. Devuelve (sirve, mensaje).
    """
    try:
        if not proveedor:
            proveedor = _proveedor_de_la_pedida(clave)
        elegida = elegir_clave(clave, proveedor)
    except ErrorDeUso as exc:
        return False, str(exc)
    nombre = f"{elegida.nombre} ({nombre_proveedor(proveedor)})"
    try:
        adaptador = _adaptador(proveedor)
        cuantos = adaptador.comprobar(adaptador.crear_sdk(elegida.valor, espera=30.0, reintentos=1))
    except ErrorDeUso as exc:
        return False, str(exc)
    except Exception as exc:  # noqa: BLE001 - cualquier fallo, explicado por su proveedor
        log.debug("La clave no ha pasado la comprobación", exc_info=True)
        return False, f"{nombre}: {adaptador.explicar(exc, Config())}"
    detalle = "y ve modelos disponibles" if cuantos else "aunque no ha devuelto modelos"
    return True, f"{nombre} funciona {detalle}."


def _proveedor_de_la_pedida(clave: str) -> str:
    """De qué proveedor es la clave que se pide por nombre, sufijo o entera."""
    buscado = (clave or "").strip()
    todas = claves_disponibles()
    if not buscado:
        return todas[0].proveedor if todas else ANTHROPIC
    for comparar in (
        lambda c: c.valor == buscado,
        lambda c: c.nombre.upper() == buscado.upper(),
        lambda c: c.nombre.upper().endswith("_" + buscado.upper()),
        lambda c: buscado.upper() in c.nombre.upper(),
    ):
        elegida = next((c for c in todas if comparar(c)), None)
        if elegida is not None:
            return elegida.proveedor
    return proveedor_de_clave(buscado) or ANTHROPIC
