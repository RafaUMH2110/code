"""
Módulo `erratas` del motor de PDF2PPTXMulti: valores imposibles en el PDF original.

Un apunte puede traer una errata (una dirección `10.255.255.2555`, una fecha del 31 de
abril…). El modelo tiende a copiarla tal cual o a corregirla sin decirlo. Aquí solo se
**avisa**: no se corrige nada, porque decidir qué quiso decir el autor no toca al programa.

La búsqueda es por reglas, no por el modelo: no cuesta nada, no inventa y es la misma
cada vez. Es prudente a propósito: prefiere callar a dar falsas alarmas.
"""

from __future__ import annotations

import re
from typing import NamedTuple
from collections.abc import Mapping

# Una dirección IPv4 (con grupos de hasta 4 cifras, para pillar `2555`).
_IPV4 = re.compile(r"(?<![\d.])(\d{1,4})\.(\d{1,4})\.(\d{1,4})\.(\d{1,4})(?:/(\d{1,3}))?(?![\d.]*\d)")
# Palabras que indican que una serie de cuatro números es una dirección y no, por
# ejemplo, la versión de un programa (1.2.3.4567).
_CONTEXTO_DE_RED = re.compile(
    r"\b(ip|ipv4|direcci[oó]n|host|red|subred|m[aá]scara|mask|gateway|router|puerta de enlace|"
    r"dns|broadcast|address|netmask|prefijo|cidr)\b",
    re.IGNORECASE,
)
_MASCARA_VALIDA = {0, 128, 192, 224, 240, 248, 252, 254, 255}

_FECHA = re.compile(r"(?<![\d/.-])(\d{1,2})[/-](\d{1,2})[/-](\d{4})(?![\d/-])")
_DIAS_DEL_MES = (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)  # febrero: el máximo posible
_PUERTO = re.compile(r"\bpuertos?\s+(?:n[uú]mero\s+)?(\d{5,})\b", re.IGNORECASE)


class Errata(NamedTuple):
    """Una errata posible: dónde está, el fragmento tal cual y por qué no puede ser."""

    pagina: int
    fragmento: str
    motivo: str


def _linea_de(texto: str, posicion: int) -> str:
    inicio = texto.rfind("\n", 0, posicion) + 1
    fin = texto.find("\n", posicion)
    return texto[inicio : fin if fin != -1 else len(texto)]


def _direccion(texto: str, hallazgo: re.Match[str]) -> tuple[str, str] | None:
    """(fragmento, motivo) si la serie de cuatro números es una dirección imposible."""
    octetos = [int(g) for g in hallazgo.group(1, 2, 3, 4)]
    prefijo = hallazgo.group(5)
    fragmento = hallazgo.group(0)
    contexto = bool(_CONTEXTO_DE_RED.search(_linea_de(texto, hallazgo.start())))
    fuera = [o for o in octetos if o > 255]
    if fuera:
        # Sin contexto de red una serie como «1.2.3.4567» es casi seguro una versión. Solo
        # se avisa si hay contexto o si empieza por un rango privado de los que se
        # usan en los ejemplos (10.x, 172.16-31.x, 192.168.x).
        privada = (
            octetos[0] == 10
            or (octetos[0] == 172 and 16 <= octetos[1] <= 31)
            or (octetos[0] == 192 and octetos[1] == 168)
        )
        if contexto or privada:
            return fragmento, "un octeto pasa de 255"
        return None
    if prefijo is not None and int(prefijo) > 32:
        return fragmento, f"el prefijo /{prefijo} pasa de /32"
    if octetos[0] == 255 and octetos[1] == 255 and octetos[2] in _MASCARA_VALIDA | {255}:
        # Parece una máscara de subred: sus octetos solo pueden valer unos pocos valores.
        if octetos[3] not in _MASCARA_VALIDA:
            return fragmento, "no es una máscara de subred válida"
    return None


def buscar_erratas(paginas: Mapping[int, str]) -> list[Errata]:
    """Posibles erratas del PDF, de la primera página a la última, sin repetir fragmentos."""
    encontradas: list[Errata] = []
    vistas: set[tuple[int, str]] = set()

    def anotar(pagina: int, fragmento: str, motivo: str) -> None:
        if (pagina, fragmento) not in vistas:
            vistas.add((pagina, fragmento))
            encontradas.append(Errata(pagina, fragmento, motivo))

    for pagina in sorted(paginas):
        texto = paginas[pagina]
        for h in _IPV4.finditer(texto):
            resultado = _direccion(texto, h)
            if resultado:
                anotar(pagina, *resultado)
        for h in _FECHA.finditer(texto):
            dia, mes = int(h.group(1)), int(h.group(2))
            # Se descartan las dos lecturas (día/mes y mes/día) para no dar falsas alarmas.
            como_dia_mes = 1 <= mes <= 12 and 1 <= dia <= _DIAS_DEL_MES[mes - 1]
            como_mes_dia = 1 <= dia <= 12 and 1 <= mes <= _DIAS_DEL_MES[dia - 1]
            if not como_dia_mes and not como_mes_dia:
                anotar(pagina, h.group(0), "no es una fecha posible")
        for h in _PUERTO.finditer(texto):
            if int(h.group(1)) > 65535:
                anotar(pagina, h.group(0), "un puerto no pasa de 65535")
    return encontradas
