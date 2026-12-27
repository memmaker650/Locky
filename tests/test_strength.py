import pytest

from locky.app import STRENGTH_COLORS
from locky.strength import MEDIUM, STRONG, VERY_STRONG, WEAK, password_strength
from locky.translations import languages


@pytest.mark.parametrize(
    ("password", "level"),
    [
        ("123456", WEAK),
        ("Barcelona2024", WEAK),
        ("contraseña123", WEAK),
        ("a" * 100, WEAK),
        ("kdjwqpzmxv", MEDIUM),
        ("kdjwqpzmxvbt", STRONG),
        ("caballo lunar tejado vino roca", STRONG),
        ("T7#kq9!vLp2z", VERY_STRONG),
        ("k7#q!z92mp", VERY_STRONG),  # justo 10 caracteres
    ],
)
def test_levels(password, level):
    assert password_strength(password) == level


@pytest.mark.parametrize(
    "password",
    [
        "k7#q!z92m",  # 9 caracteres
        "T7#kq9vLp2zwx",  # un solo carácter especial
        "Tx#kqw!vLpgzr",  # sin números
        "T7#kq9!vLp2z-ventana",  # con palabras legibles
        "T7#kq9!vLp2z-MONTAÑA",
        "T7#kq9!vLp2z-fenêtre",
        "T7#kq9!vLp2z-football",
        "T7#kq9!vLp2z-gato",
    ],
)
def test_very_strong_needs_every_condition(password):
    assert password_strength(password) != VERY_STRONG


def test_every_level_has_color_and_text():
    for level in (WEAK, MEDIUM, STRONG, VERY_STRONG):
        assert level in STRENGTH_COLORS
        for language in languages():
            assert language.texts[f"fortaleza.{level}"]
