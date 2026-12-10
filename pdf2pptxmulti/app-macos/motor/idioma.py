"""
Módulo `idioma` del motor de PDF2PPTXMulti.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Final

# ── Idioma de los textos ─────────────────────────────────────────────────────
#
# PowerPoint decide con qué diccionario corrige un texto, y qué idioma enseña
# en «Revisar → Idioma», por el atributo `lang` de cada tramo (`<a:rPr
# lang="es-ES">`). python-pptx no lo escribe: un texto asignado con `.text = …`
# sale como `<a:r><a:t>…</a:t></a:r>`, sin idioma, y PowerPoint le aplica el de
# la instalación o el del patrón —casi siempre inglés (en-US)—. Eso se veía sobre
# todo en las notas del ponente, que es donde más se mira la corrección.
#
# `etiqueta_de_idioma` traduce lo que el usuario escribe («Español», «french»,
# «pt-BR», «Inglés británico») a la etiqueta que entiende PowerPoint, y
# `ConstructorPptx._aplicar_idioma` la escribe en todos los textos al guardar.

# Etiqueta por defecto de cada idioma cuando solo se da el código («fr» → fr-FR).
_ETIQUETA_POR_DEFECTO: Final[dict[str, str]] = {
    "es": "es-ES", "en": "en-US", "fr": "fr-FR", "de": "de-DE", "it": "it-IT",
    "pt": "pt-PT", "ca": "ca-ES", "gl": "gl-ES", "eu": "eu-ES", "nl": "nl-NL",
    "sv": "sv-SE", "da": "da-DK", "nb": "nb-NO", "no": "nb-NO", "fi": "fi-FI",
    "pl": "pl-PL", "cs": "cs-CZ", "sk": "sk-SK", "hu": "hu-HU", "ro": "ro-RO",
    "bg": "bg-BG", "el": "el-GR", "tr": "tr-TR", "ru": "ru-RU", "uk": "uk-UA",
    "hr": "hr-HR", "sl": "sl-SI", "lt": "lt-LT", "lv": "lv-LV", "et": "et-EE",
    "ar": "ar-SA", "he": "he-IL", "fa": "fa-IR", "hi": "hi-IN", "bn": "bn-IN",
    "ur": "ur-PK", "zh": "zh-CN", "ja": "ja-JP", "ko": "ko-KR", "th": "th-TH",
    "vi": "vi-VN", "id": "id-ID", "ms": "ms-MY", "ga": "ga-IE", "cy": "cy-GB",
    "sq": "sq-AL", "mk": "mk-MK", "is": "is-IS", "mt": "mt-MT",
}


# Cómo lo escribiría alguien: en español, en inglés o en el propio idioma. Cada
# nombre lleva la etiqueta completa, porque el valenciano no es «ca-ES».
_NOMBRES_DE_IDIOMA: Final[tuple[tuple[str, tuple[str, ...]], ...]] = (
    ("es-ES", ("español", "castellano", "spanish", "castilian", "espanol")),
    ("en-US", ("inglés", "english", "ingles")),
    ("fr-FR", ("francés", "french", "français", "frances", "francais")),
    ("de-DE", ("alemán", "german", "deutsch", "aleman")),
    ("it-IT", ("italiano", "italian")),
    ("pt-PT", ("portugués", "portuguese", "português", "portugues", "portugues")),
    ("ca-ES", ("catalán", "catalan", "català", "catala")),
    ("ca-ES-valencia", ("valenciano", "valencià", "valencia")),
    ("gl-ES", ("gallego", "galego", "galician")),
    ("eu-ES", ("euskera", "vasco", "basque", "euskara")),
    ("nl-NL", ("neerlandés", "neerlandes", "holandés", "holandes", "dutch", "nederlands")),
    ("sv-SE", ("sueco", "swedish", "svenska")),
    ("da-DK", ("danés", "danes", "danish", "dansk")),
    ("nb-NO", ("noruego", "norwegian", "norsk")),
    ("fi-FI", ("finlandés", "finlandes", "finnish", "suomi")),
    ("pl-PL", ("polaco", "polish", "polski")),
    ("cs-CZ", ("checo", "czech", "čeština", "cestina")),
    ("sk-SK", ("eslovaco", "slovak", "slovenčina")),
    ("hu-HU", ("húngaro", "hungaro", "hungarian", "magyar")),
    ("ro-RO", ("rumano", "rumano", "romanian", "română", "romana")),
    ("bg-BG", ("búlgaro", "bulgaro", "bulgarian", "български")),
    ("el-GR", ("griego", "greek", "ελληνικά")),
    ("tr-TR", ("turco", "turkish", "türkçe", "turkce")),
    ("ru-RU", ("ruso", "russian", "русский")),
    ("uk-UA", ("ucraniano", "ukrainian", "українська")),
    ("hr-HR", ("croata", "croatian", "hrvatski")),
    ("sl-SI", ("esloveno", "slovenian", "slovene", "slovenščina")),
    ("lt-LT", ("lituano", "lithuanian", "lietuvių")),
    ("lv-LV", ("letón", "leton", "latvian", "latviešu")),
    ("et-EE", ("estonio", "estonian", "eesti")),
    ("ar-SA", ("árabe", "arabe", "arabic", "العربية")),
    ("he-IL", ("hebreo", "hebrew", "עברית")),
    ("fa-IR", ("persa", "farsi", "persian", "فارسی")),
    ("hi-IN", ("hindi", "हिन्दी")),
    ("bn-IN", ("bengalí", "bengali", "bangla")),
    ("ur-PK", ("urdu", "اردو")),
    ("zh-CN", ("chino", "chinese", "mandarín", "mandarin", "中文")),
    ("ja-JP", ("japonés", "japones", "japanese", "日本語")),
    ("ko-KR", ("coreano", "korean", "한국어")),
    ("th-TH", ("tailandés", "tailandes", "thai", "ไทย")),
    ("vi-VN", ("vietnamita", "vietnamese")),
    ("id-ID", ("indonesio", "indonesian")),
    ("ms-MY", ("malayo", "malay")),
    ("ga-IE", ("irlandés", "irlandes", "irish", "gaeilge")),
    ("cy-GB", ("galés", "gales", "welsh", "cymraeg")),
    ("sq-AL", ("albanés", "albanes", "albanian", "shqip")),
    ("mk-MK", ("macedonio", "macedonian")),
    ("is-IS", ("islandés", "islandes", "icelandic")),
    ("mt-MT", ("maltés", "maltes", "maltese")),
)


# Variantes regionales por palabra suelta: «Español (México)», «English UK».
_REGIONES_DE_IDIOMA: Final[dict[str, dict[str, str]]] = {
    "es": {"mexico": "MX", "argentina": "AR", "colombia": "CO", "chile": "CL",
           "peru": "PE", "venezuela": "VE", "uruguay": "UY", "espana": "ES"},
    "en": {"uk": "GB", "britanico": "GB", "british": "GB", "gb": "GB",
           "australia": "AU", "australiano": "AU", "canada": "CA", "us": "US",
           "americano": "US", "american": "US", "irlanda": "IE", "ireland": "IE"},
    "pt": {"brasil": "BR", "brasileno": "BR", "brazil": "BR", "brazilian": "BR",
           "portugal": "PT"},
    "fr": {"canada": "CA", "canadiense": "CA", "belgica": "BE", "belgium": "BE",
           "suiza": "CH", "switzerland": "CH", "francia": "FR", "france": "FR"},
    "de": {"austria": "AT", "suiza": "CH", "switzerland": "CH", "alemania": "DE"},
    "zh": {"tradicional": "TW", "traditional": "TW", "taiwan": "TW",
           "simplificado": "CN", "simplified": "CN"},
}


def _clave_de_idioma(texto: str) -> str:
    """Minúsculas y sin tildes, para comparar «Inglés» con «ingles»."""
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)
    )
    return sin_tildes.casefold().strip()


_TABLA_DE_NOMBRES: Final[dict[str, str]] = {
    _clave_de_idioma(nombre): etiqueta
    for etiqueta, nombres in _NOMBRES_DE_IDIOMA
    for nombre in nombres
}


def etiqueta_de_idioma(idioma: str) -> str:
    """
    Etiqueta de idioma de PowerPoint para lo que el usuario ha escrito.

    Acepta el nombre («Español», «French», «Català»), el código («fr», «pt-BR»,
    «es_MX») o el nombre con una región («Español (México)», «English UK»).
    Devuelve `""` si no reconoce el idioma: es preferible no etiquetar un texto
    a etiquetarlo con un idioma equivocado, que es justo lo que se corrige aquí.
    """
    bruto = (idioma or "").strip()
    if not bruto:
        return ""

    # Un código: «fr», «pt-BR», «es_MX», «zh-Hant-TW».
    codigo = re.fullmatch(
        r"([A-Za-z]{2,3})(?:[-_]([A-Za-z]{4}))?(?:[-_]([A-Za-z]{2}|\d{3}))?", bruto
    )
    if codigo:
        lengua = codigo.group(1).lower()
        if lengua in _ETIQUETA_POR_DEFECTO:
            escritura, region = codigo.group(2), codigo.group(3)
            if not (escritura or region):
                return _ETIQUETA_POR_DEFECTO[lengua]
            partes = [lengua]
            if escritura:
                partes.append(escritura.title())
            partes.append(region.upper() if region else _ETIQUETA_POR_DEFECTO[lengua][3:5])
            return "-".join(partes)

    # Un nombre, con o sin región: se busca el primer idioma conocido.
    palabras = [w for w in re.split(r"[\s()\[\],;:·/|.-]+", _clave_de_idioma(bruto)) if w]
    for i, palabra in enumerate(palabras):
        etiqueta = _TABLA_DE_NOMBRES.get(palabra)
        if etiqueta is None:
            continue
        resto = palabras[:i] + palabras[i + 1 :]
        regiones = _REGIONES_DE_IDIOMA.get(etiqueta[:2], {})
        for otra in resto:
            if otra in regiones:
                return f"{etiqueta[:2]}-{regiones[otra]}"
        return etiqueta
    return ""


# ╔═══════════════════════════════════════════════════════════════════════════╗
# ║ 7. CONSTRUCCIÓN DEL .PPTX                                                ║
# ╚═══════════════════════════════════════════════════════════════════════════╝


_CLAVES_DE: Final[dict[str, str]] = {
    "python": "False None True and as assert async await break class continue def del elif else except "
    "finally for from global if import in is lambda nonlocal not or pass raise return try while with yield self",
    "c": "auto bool break case char const continue default do double else enum extern false float for "
    "goto if inline int long return short signed sizeof static struct switch true typedef union unsigned "
    "void volatile while uint8_t uint16_t uint32_t int8_t int16_t int32_t size_t include define",
    "matlab": "break case catch classdef continue else elseif end for function global if otherwise "
    "parfor persistent return spmd switch try while",
}


_COMENTARIO_DE: Final[dict[str, str]] = {"python": r"#.*", "c": r"//.*|/\*.*?(\*/|$)", "matlab": r"%.*"}


def colorear(linea: str, lenguaje: str) -> list[tuple[str, str]]:
    """Parte una línea de código en tramos (texto, clase) para colorearla."""
    if lenguaje not in _CLAVES_DE:
        return [(linea, "")] if linea else []
    # En MATLAB un apóstrofo tras un nombre es la traspuesta, no una cadena.
    comilla = r"(?<![\w\)\]\.])'(?:[^'])*'" if lenguaje == "matlab" else r"'(?:\\.|[^'\\])*'"
    patron = (
        rf'(?P<cadena>"(?:\\.|[^"\\])*"|{comilla})|(?P<comentario>{_COMENTARIO_DE[lenguaje]})'
        r"|(?P<numero>\b\d+(?:\.\d+)?\b)|(?P<palabra>[A-Za-z_]\w*)"
    )
    claves = set(_CLAVES_DE[lenguaje].split())
    tramos: list[tuple[str, str]] = []

    def anadir(texto: str, clase: str) -> None:
        if tramos and tramos[-1][1] == clase:
            tramos[-1] = (tramos[-1][0] + texto, clase)
        elif texto:
            tramos.append((texto, clase))

    hecho = 0
    for m in re.finditer(patron, linea):
        anadir(linea[hecho : m.start()], "")
        clase = str(m.lastgroup)
        if clase == "palabra":
            clase = "clave" if m.group() in claves else ""
        anadir(m.group(), clase)
        hecho = m.end()
    anadir(linea[hecho:], "")
    return tramos
