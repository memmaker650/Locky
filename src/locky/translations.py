"""Traducciones de la interfaz, cargadas desde ``resources/translations_data.xml``.

Uso: ``t("boton.cifrar")`` o ``t("error.inesperado", error=e)``. El idioma activo es
global a la aplicación. Si falta un texto se usa el del idioma por defecto y, si
tampoco existe, se muestra la propia clave para que el fallo sea visible.
"""

import logging
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

XML_PATH = Path(__file__).parent / "resources" / "translations_data.xml"


@dataclass(frozen=True)
class Language:
    code: str
    name: str
    flag: str
    texts: dict[str, str]


def _load(path):
    root = ET.parse(path).getroot()
    languages = {
        node.get("code"): Language(
            node.get("code"),
            node.get("name"),
            node.get("flag"),
            {text.get("key"): text.text or "" for text in node.findall("text")},
        )
        for node in root.findall("language")
    }
    return languages, root.get("default")


_languages, _default = _load(XML_PATH)  # en el orden del XML
_current = _default


def languages() -> list[Language]:
    return list(_languages.values())


def current() -> Language:
    return _languages[_current]


def set_language(code: str) -> None:
    global _current
    if code in _languages:
        _current = code
    else:
        log.warning("Idioma desconocido %r; se mantiene %s", code, _current)


def next_language() -> Language:
    """Idioma siguiente en el orden del XML (tras el último vuelve al primero)."""
    codes = list(_languages)
    return _languages[codes[(codes.index(_current) + 1) % len(codes)]]


def t(key: str, **params) -> str:
    text = current().texts.get(key) or _languages[_default].texts.get(key)
    if text is None:
        log.error("Texto %r no definido", key)
        return key
    return text.format(**params) if params else text
