"""
Módulo `carpeta` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from . import cliente as _cliente
from .argumentos import (
    resolver_salida,
)
from .cache import (
    _ruta_de_guion_nuevo,
)
from .claves import (
    ajustar_max_tokens,
    aviso_notas,
)
from .configuracion import (
    log,
)
from .constructor import (
    ConstructorPptx,
)
from .datos import (
    Config,
    ErrorDeUso,
)
from .guion import (
    generar_guion,
)
from .guion_json import (
    guardar_guion,
)
from .historial import (
    anotar_conversion,
)
from .pdf_origen import (
    analizar_pdf,
    decidir_modo,
)
from .salidas import (
    guardar_extras,
    guardar_preguntas,
)
from .utiles import (
    RegistroEnFichero,
)

@dataclass(slots=True)
class ResultadoDeFichero:
    """Cómo ha acabado la conversión de un PDF, dentro de una cola."""

    pdf: Path
    salida: Path | None = None
    diapositivas: int = 0
    coste: float | None = None
    segundos: float = 0.0
    error: str = ""

    @property
    def bien(self) -> bool:
        return self.salida is not None and not self.error


def pdfs_de_carpeta(carpeta: Path, recursivo: bool = False) -> list[Path]:
    """
    Los PDF de una carpeta, en orden alfabético.

    Se saltan los ocultos y los que empiezan por «~» (los temporales que deja
    Word y compañía). Sin `recursivo`, solo el primer nivel: una carpeta de
    asignatura suele tener los PDF arriba y los recursos en subcarpetas.
    """
    if not carpeta.is_dir():
        raise ErrorDeUso(f"«{carpeta}» no es una carpeta.")
    patron = "**/*.pdf" if recursivo else "*.pdf"
    encontrados = [
        ruta
        for ruta in carpeta.glob(patron)
        if ruta.is_file() and not ruta.name.startswith((".", "~"))
    ]
    return sorted(encontrados, key=lambda p: str(p).lower())


def convertir_uno(cfg: Config) -> ResultadoDeFichero:
    """Un PDF de una cola, con su propio fichero de registro (ver `_convertir_uno`)."""
    assert cfg.pdf is not None
    with RegistroEnFichero(cfg.pdf.stem):
        return _convertir_uno(cfg)


def _convertir_uno(cfg: Config) -> ResultadoDeFichero:
    """
    Convierte un PDF y devuelve cómo ha ido, sin escribir en el registro final.

    Es el cuerpo que comparten la conversión suelta y la de una carpeta entera:
    así una cola de diez ficheros hace exactamente lo mismo que diez
    conversiones sueltas, sin una segunda versión del flujo que se desincronice.
    """
    assert cfg.pdf is not None
    inicio = time.monotonic()
    info = analizar_pdf(cfg.pdf, cfg.contrasena)
    modo = decidir_modo(info, cfg.modo)
    ajustar_max_tokens(cfg)
    if aviso := aviso_notas(cfg):
        log.warning(aviso)

    cliente = _cliente.crear_cliente(cfg.clave, cfg.modelo)
    guion = generar_guion(cliente, cfg, info, modo)

    if cfg.guion_salida:
        destino = guardar_guion(guion, _ruta_de_guion_nuevo(cfg.guion_salida))
        log.info("Guion guardado en %s", destino)

    constructor = ConstructorPptx(cfg)
    constructor.construir(guion)
    salida = constructor.guardar(resolver_salida(cfg.salida, cfg.pdf.with_suffix(".pptx")))

    if guion.preguntas and cfg.preguntas_destino in ("documento", "ambos"):
        documento = guardar_preguntas(guion, guion.preguntas, salida)
        log.info("  %d preguntas de repaso en %s", len(guion.preguntas), documento.name)
    for extra in guardar_extras(cfg, guion, salida):
        log.info("  %s", extra.name)

    segundos = time.monotonic() - inicio
    anotar_conversion(cfg, guion, salida, segundos, info.paginas)
    return ResultadoDeFichero(
        pdf=cfg.pdf,
        salida=salida,
        diapositivas=len(constructor.presentacion.slides),
        coste=cfg.contador.coste(cfg.modelo),
        segundos=segundos,
    )


CARPETA_PPTX: Final[str] = "pptx"
