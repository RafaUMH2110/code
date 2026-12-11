"""
Módulo `guion_json` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .datos import (
    ErrorDeUso,
    Guion,
    Pregunta,
)
from .previsiones import (
    convertir_diapositivas,
    abrir_secciones,
    marcar_secciones,
)
from .utiles import (
    normalizar_texto,
    ruta_libre,
)

# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 8. GUION EN JSON (para revisar o reconstruir sin gastar tokens)          ║
# ╚═══════════════════════════════════════════════════════════════════════════╝


def guion_a_json(guion: Guion) -> dict[str, Any]:
    """Serializa el guion a un diccionario legible y editable a mano."""
    return {
        "titulo": guion.titulo,
        "subtitulo": guion.subtitulo,
        "origen": guion.origen,
        "indice": guion.indice,
        "cierre_titulo": guion.cierre_titulo,
        "cierre_puntos": guion.cierre_puntos,
        **(
            {
                "preguntas": [
                    {
                        "enunciado": p.enunciado,
                        "opciones": p.opciones,
                        "correcta": p.correcta,
                        "porque": p.porque,
                        "bloque": p.bloque,
                        "pagina": p.pagina,
                    }
                    for p in guion.preguntas
                ]
            }
            if guion.preguntas
            else {}
        ),
        "diapositivas": [
            {
                "tipo": d.tipo,
                "titulo": d.titulo,
                "subtitulo": d.subtitulo,
                "puntos": [{"texto": p.texto, "nivel": p.nivel, "columna": p.columna} for p in d.puntos],
                "remate": d.remate,
                "notas": d.notas,
                "pagina": d.pagina,
                "seccion": d.seccion,
                **({"sin_figura": True} if d.sin_figura else {}),
                **({"figura": d.figura} if d.figura else {}),
                **({"figuras_extra": list(d.figuras_extra)} if d.figuras_extra else {}),
                **({"figura_propia": d.figura_propia} if d.figura_propia else {}),
                **({"recorte": [round(v, 4) for v in d.recorte]} if d.recorte else {}),
                **({"codigo": d.codigo, "lenguaje": d.lenguaje} if d.codigo else {}),
                **({"tabla": d.tabla} if d.tabla else {}),
            }
            for d in guion.diapositivas
        ],
    }


def json_a_guion(datos: dict[str, Any]) -> Guion:
    """Reconstruye un Guion desde el JSON (admite ediciones manuales)."""
    guion = Guion(
        titulo=normalizar_texto(datos.get("titulo")) or "Presentación",
        subtitulo=normalizar_texto(datos.get("subtitulo")),
        indice=[normalizar_texto(x) for x in datos.get("indice") or [] if normalizar_texto(x)],
        diapositivas=convertir_diapositivas(datos.get("diapositivas")),
        cierre_titulo=normalizar_texto(datos.get("cierre_titulo")),
        cierre_puntos=[
            normalizar_texto(x) for x in datos.get("cierre_puntos") or [] if normalizar_texto(x)
        ],
        origen=normalizar_texto(datos.get("origen")),
        preguntas=convertir_preguntas(datos.get("preguntas")),
    )
    guion.diapositivas = abrir_secciones(guion.diapositivas)
    marcar_secciones(guion.diapositivas)
    return guion


def convertir_preguntas(crudas: Any) -> list[Pregunta]:
    """Preguntas del JSON (del modelo o editadas a mano) a objetos."""
    preguntas: list[Pregunta] = []
    for item in crudas or []:
        if not isinstance(item, dict):
            continue
        enunciado = normalizar_texto(item.get("enunciado"))
        if not enunciado:
            continue
        opciones = [normalizar_texto(o) for o in item.get("opciones") or [] if normalizar_texto(o)][:4]
        correcta = int(item.get("correcta") or 0)
        if not 0 <= correcta < max(1, len(opciones)):
            correcta = 0
        preguntas.append(
            Pregunta(
                enunciado=enunciado,
                opciones=opciones,
                correcta=correcta,
                porque=normalizar_texto(item.get("porque")),
                bloque=normalizar_texto(item.get("bloque")),
                pagina=max(0, int(item.get("pagina") or 0)),
            )
        )
    return preguntas


def guardar_guion(guion: Guion, ruta: Path, sobrescribir: bool = False) -> Path:
    """
    Escribe el guion en JSON (UTF-8, indentado).

    Por norma nunca se pisa un fichero existente: si el nombre está cogido, se
    añade «-1». Al rehacer una diapositiva sí se sobrescribe, porque la gracia
    es que el guion corregido siga llamándose igual.
    """
    destino = ruta if sobrescribir else ruta_libre(ruta)
    destino.write_text(
        json.dumps(guion_a_json(guion), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return destino


def cargar_guion(ruta: Path) -> Guion:
    """Lee un guion en JSON con errores explicados."""
    if not ruta.is_file():
        raise ErrorDeUso(f"No encuentro el guion: {ruta}")
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ErrorDeUso(f"«{ruta.name}» no es un JSON válido: {exc}") from exc
    guion = json_a_guion(datos)
    if not guion.diapositivas:
        raise ErrorDeUso(f"«{ruta.name}» no contiene diapositivas.")
    return guion
