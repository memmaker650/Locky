import re
from pathlib import Path
from string import Formatter

import pytest

from locky import translations
from locky.translations import t

SOURCE = Path(translations.__file__).parent


@pytest.fixture(autouse=True)
def restore_language():
    yield
    translations.set_language("es")


def placeholders(text):
    return {name for _, name, _, _ in Formatter().parse(text) if name}


def test_every_language_has_the_same_texts():
    spanish, *others = translations.languages()
    assert [lang.code for lang in translations.languages()] == ["es", "en", "fr"]
    for lang in others:
        assert lang.texts.keys() == spanish.texts.keys()
        for key, text in lang.texts.items():
            assert text, key
            assert placeholders(text) == placeholders(spanish.texts[key]), key


def test_keys_used_in_the_code_exist():
    code = "".join(path.read_text("utf-8") for path in SOURCE.glob("*.py"))
    prefixes = "zona|lista|boton|menu|dialogo|fin|error|llave|debil|puerta"
    used = set(re.findall(rf'(?<!f)"((?:{prefixes})\.[a-z_.]+)"', code))
    assert len(used) > 15
    assert used <= translations.current().texts.keys()


def test_language_cycle_and_unknown_language():
    seen = []
    for _ in range(3):
        translations.set_language(translations.next_language().code)
        seen.append(t("boton.cifrar"))
    assert seen == ["Encrypt", "Chiffrer", "Cifrar"]
    translations.set_language("xx")
    assert translations.current().code == "es"
