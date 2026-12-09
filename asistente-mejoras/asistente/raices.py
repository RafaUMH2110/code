"""
Las «raíces»: qué carpetas puede ver el modelo y cuáles puede modificar.

El modelo nunca maneja rutas del disco: usa rutas con un prefijo que dice a qué
raíz se refiere.

    codigo/app-macos/motor/guion.py → dentro del proyecto a modificar   (lectura y escritura)
    docs/analisis_de_mejoras.md   → en la carpeta de documentos        (solo lectura)
    capturas/pantalla.png         → en la carpeta de capturas          (solo lectura; aquí SÍ se ven las imágenes)

Todo acceso pasa por `Raices.resolver`, que impide salirse de la raíz (por
ejemplo con «..» o con enlaces simbólicos) y esconde lo ignorado (.git, .env,
binarios…). Así, aunque el modelo se equivoque, no puede tocar nada fuera.
"""

from __future__ import annotations

from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import Path

from .config import Config
from .imagenes import PATRONES_IMAGEN

CODIGO = "codigo"
DOCS = "docs"
CAPTURAS = "capturas"


class ErrorDeRuta(Exception):
    """Una ruta no permitida o inexistente; el mensaje se le devuelve al modelo."""


@dataclass(frozen=True)
class RutaResuelta:
    raiz: str  # «codigo» o «docs»
    absoluta: Path
    relativa: str  # respecto a su raíz, con «/»

    @property
    def para_el_modelo(self) -> str:
        """La ruta tal y como se la presentamos al modelo: «codigo/cli/x.py»."""
        return f"{self.raiz}/{self.relativa}" if self.relativa != "." else self.raiz


class Raices:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg

    @property
    def carpetas(self) -> dict[str, Path]:
        """Raíz → carpeta real, ya resuelta. Se calcula cada vez: /capturas puede cambiar la carpeta."""
        return {
            CODIGO: self.cfg.objetivo.resolve(),
            DOCS: self.cfg.documentos.resolve(),
            CAPTURAS: self.cfg.carpeta_capturas.resolve(),
        }

    # ── Ignorados ────────────────────────────────────────────────────────────
    def esta_ignorada(self, ruta_relativa: str, raiz: str = CODIGO) -> bool:
        """
        True si algún componente de la ruta coincide con un patrón ignorado.
        En la raíz de capturas las imágenes no se ignoran (para eso existe).
        """
        patrones = self.cfg.ignorados
        if raiz == CAPTURAS:
            patrones = tuple(p for p in patrones if p not in PATRONES_IMAGEN)
        return any(fnmatch(parte, patron) for parte in Path(ruta_relativa).parts for patron in patrones)

    # ── Resolución segura ────────────────────────────────────────────────────
    def resolver(self, texto: str, escritura: bool = False, permitir_ignorada: bool = False) -> RutaResuelta:
        """
        Convierte «codigo/…», «docs/…» o «capturas/…» en una ruta absoluta comprobada.
        Una ruta sin prefijo se entiende dentro de «codigo».
        """
        texto = texto.strip().replace("\\", "/").lstrip("/")
        primera, _, resto = texto.partition("/")
        if primera in self.carpetas:
            raiz, relativa = primera, resto or "."
        else:
            raiz, relativa = CODIGO, texto or "."
        if escritura and raiz != CODIGO:
            raise ErrorDeRuta(f"«{raiz}» es de solo lectura: solo se puede escribir dentro de «{CODIGO}».")

        base = self.carpetas[raiz]
        absoluta = (base / relativa).resolve()
        if absoluta != base and not absoluta.is_relative_to(base):
            raise ErrorDeRuta(f"La ruta «{texto}» se sale de «{raiz}».")
        relativa_norm = "." if absoluta == base else absoluta.relative_to(base).as_posix()
        if not permitir_ignorada and relativa_norm != "." and self.esta_ignorada(relativa_norm, raiz):
            raise ErrorDeRuta(f"«{texto}» está en la lista de ficheros ignorados (ajuste «ignorar»).")
        return RutaResuelta(raiz, absoluta, relativa_norm)

    # ── Recorridos ───────────────────────────────────────────────────────────
    def ficheros(self, inicio: RutaResuelta) -> list[RutaResuelta]:
        """Todos los ficheros bajo `inicio`, ordenados, sin los ignorados."""
        encontrados: list[RutaResuelta] = []
        if inicio.absoluta.is_file():
            return [inicio]
        for ruta in sorted(inicio.absoluta.rglob("*")):
            if not ruta.is_file():
                continue
            relativa = ruta.relative_to(self.carpetas[inicio.raiz]).as_posix()
            if not self.esta_ignorada(relativa, inicio.raiz):
                encontrados.append(RutaResuelta(inicio.raiz, ruta, relativa))
        return encontrados

    def arbol(self, inicio: RutaResuelta, profundidad: int = 2) -> str:
        """El árbol de carpetas hasta `profundidad` niveles; las carpetas primero."""
        lineas = [f"{inicio.para_el_modelo}/"]

        def recorrer(carpeta: Path, nivel: int, sangria: str) -> None:
            entradas = sorted(carpeta.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
            visibles = [
                p
                for p in entradas
                if not self.esta_ignorada(p.relative_to(self.carpetas[inicio.raiz]).as_posix(), inicio.raiz)
            ]
            for ruta in visibles:
                if ruta.is_dir():
                    lineas.append(f"{sangria}{ruta.name}/")
                    if nivel < profundidad:
                        recorrer(ruta, nivel + 1, sangria + "  ")
                else:
                    lineas.append(f"{sangria}{ruta.name}")

        if inicio.absoluta.is_dir():
            recorrer(inicio.absoluta, 1, "  ")
        return "\n".join(lineas)
