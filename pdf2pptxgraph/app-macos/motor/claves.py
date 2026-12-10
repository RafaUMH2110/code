"""
Módulo `claves` del motor de PDF2PPTXGraph.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from .terceros import (  # noqa: F401
    anthropic,
)

from . import respaldo_pptx as _respaldo_pptx
from .configuracion import (
    MAX_TOKENS_MODELO,
    MAX_TOKENS_RESPALDO,
    PATRON_VARIABLE_CLAVE,
    PRECIOS,
    PREFIJO_CLAVE,
    VARIABLE_CLAVE,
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
# Se puede tener más de una clave a mano —la del departamento y la personal,
# una por proyecto, una de prueba con poco saldo— y elegir cuál se usa en cada
# conversión, sin tocar el entorno ni editar ficheros.
#
# Se reconocen como claves las variables de entorno que se llamen
# ANTHROPIC_API_KEY o alguna variante suya (ANTHROPIC_API_KEY_UMH,
# ANTHROPIC_PERSONAL_API_KEY…), y también cualquier variable cuyo valor
# empiece por «sk-ant-». Las del fichero .env entran igual, y la app de
# escritorio añade a la lista las que haya guardado en el llavero de macOS.
#
# Una clave nunca se escribe entera en el registro ni en pantalla: se muestra
# su nombre y los cuatro últimos caracteres, que es lo que hace falta para
# distinguir dos claves sin enseñar ninguna.


@dataclass(frozen=True, slots=True)
class ClaveApi:
    """Una clave de API disponible, con su nombre y de dónde sale."""

    nombre: str  # ANTHROPIC_API_KEY_UMH, «llavero: personal»…
    valor: str
    origen: str  # "el entorno", "el fichero .env", "el llavero de macOS"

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


def registrar_clave(nombre: str, valor: str, origen: str) -> None:
    """Añade una clave a la lista de disponibles (la usa la app con el llavero)."""
    valor = (valor or "").strip()
    if not valor:
        return
    _claves_externas[:] = [c for c in _claves_externas if c.nombre != nombre]
    _claves_externas.append(ClaveApi(nombre=nombre, valor=valor, origen=origen))


def olvidar_claves_externas() -> None:
    """Vacía las claves añadidas con `registrar_clave`."""
    _claves_externas.clear()


def claves_disponibles() -> list[ClaveApi]:
    """
    Todas las claves a las que se puede echar mano, la preferida primero.

    Orden: la canónica ANTHROPIC_API_KEY, después el resto del entorno por
    orden alfabético, y al final las que haya registrado la app.
    """
    encontradas: list[ClaveApi] = []
    for nombre, valor in sorted(os.environ.items()):
        valor = (valor or "").strip()
        if not valor:
            continue
        es_clave = PATRON_VARIABLE_CLAVE.match(nombre) or (
            valor.startswith(PREFIJO_CLAVE) and "KEY" in nombre.upper()
        )
        if not es_clave:
            continue
        origen = "el fichero .env" if nombre in _ENV_CARGADOS else "el entorno"
        encontradas.append(ClaveApi(nombre=nombre, valor=valor, origen=origen))

    # La de siempre va primero; así, sin elegir nada, no cambia el comportamiento.
    encontradas.sort(key=lambda c: (c.nombre != VARIABLE_CLAVE, c.nombre))
    # Sin duplicar por valor: la misma clave en dos variables es una sola.
    vistas, unicas = set(), []
    for clave in [*encontradas, *_claves_externas]:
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


def elegir_clave(nombre: str = "") -> ClaveApi:
    """
    Busca una clave por nombre; sin nombre, devuelve la preferida.

    El nombre puede ser el completo (`ANTHROPIC_API_KEY_UMH`), un sufijo
    cómodo de escribir (`UMH`) o la clave entera (útil para la app, que la
    saca del llavero).
    """
    disponibles = claves_disponibles()
    nombre = (nombre or "").strip()

    # Han pasado la clave entera: puede ser una conocida (aunque no empiece como
    # las de Anthropic) o una nueva.
    conocida = next((c for c in disponibles if nombre and c.valor == nombre), None)
    if conocida is not None:
        return conocida
    if nombre.startswith(PREFIJO_CLAVE):
        return ClaveApi(nombre="clave indicada", valor=nombre, origen="quien llama")

    if not disponibles:
        raise ErrorDeUso(
            f"Falta la clave de API. Define {VARIABLE_CLAVE} en el entorno o en un\n"
            "fichero .env junto al script (copia .env.example). Se obtiene en\n"
            "https://console.anthropic.com → API Keys."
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
    raise ErrorDeUso(f"No encuentro ninguna clave {buscada}.\nDisponibles:\n{lista}")


_limites: dict[str, int] = {}


# Modelos cuyo tope sale del respaldo porque ni están en la tabla ni los ha
# dicho la API. Va aparte de `_limites` para que la interfaz pueda decir que
# el número es orientativo aunque ya esté en la caché.
_estimados: set[str] = set()


def max_tokens_del_modelo(modelo: str, clave: str = "", preguntar: bool = True) -> int:
    """
    Tope de tokens de salida que admite el modelo.

    Lo sabe la propia API: `/v1/models` devuelve «max_tokens» de cada modelo.
    Se consulta una vez por sesión (no gasta tokens) y se guarda en caché; si
    no hay clave o la consulta falla, se usa la tabla local, que puede
    quedarse corta cuando salga un modelo nuevo.
    """
    if modelo in _limites:
        return _limites[modelo]

    if preguntar:
        try:
            elegida = elegir_clave(clave)
            cliente = anthropic.Anthropic(api_key=elegida.valor, timeout=20.0, max_retries=1)
            for ficha in cliente.models.list(limit=100).data:
                tope = getattr(ficha, "max_tokens", None)
                if tope:
                    _limites[str(ficha.id)] = int(tope)
                    _estimados.discard(str(ficha.id))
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


def comprobar_clave(clave: str) -> tuple[bool, str]:
    """
    Pregunta a la API si la clave sirve, sin gastar tokens.

    Se pide la lista de modelos, que no consume nada, y se traduce el fallo a
    un motivo entendible. Devuelve (sirve, mensaje).
    """
    try:
        elegida = elegir_clave(clave)
    except ErrorDeUso as exc:
        return False, str(exc)
    try:
        cliente = anthropic.Anthropic(api_key=elegida.valor, timeout=30.0, max_retries=1)
        modelos = cliente.models.list(limit=1)
    except anthropic.AuthenticationError:
        return False, f"{elegida.nombre}: la clave no es válida o ha sido revocada."
    except anthropic.PermissionDeniedError:
        return False, f"{elegida.nombre}: la clave es válida pero no tiene permiso para esto."
    except anthropic.APIConnectionError:
        return False, f"{elegida.nombre}: no he podido conectar con la API (¿sin red?)."
    except Exception as exc:  # noqa: BLE001 - cualquier otro fallo, explicado
        log.debug("Se ignora un fallo (cualquier otro fallo, explicado)", exc_info=True)
        return False, f"{elegida.nombre}: {type(exc).__name__}: {exc}"
    cuantos = len(getattr(modelos, "data", []) or [])
    detalle = "y ve modelos disponibles" if cuantos else "aunque no ha devuelto modelos"
    return True, f"{elegida.nombre} funciona {detalle}."
