"""Estimación de lo fácil que es adivinar una contraseña."""

import unicodedata
from pathlib import Path

from zxcvbn import zxcvbn
from zxcvbn.matching import build_ranked_dict, dictionary_match

WEAK, MEDIUM, STRONG, VERY_STRONG = "debil", "media", "fuerte", "muy_fuerte"

# Intentos que debe aguantar cada nivel. zxcvbn cuenta lo que tardaría quien
# prueba primero contraseñas comunes, nombres, fechas y patrones de teclado.
MEDIUM_GUESSES = 10**10
STRONG_GUESSES = 10**12
MAX_LENGTH = 72  # zxcvbn no admite más; con este largo basta para valorarla

_WORDS_FILE = Path(__file__).parent / "resources" / "common_words.txt"
COMMON_WORDS = [
    word
    for line in _WORDS_FILE.read_text("utf-8").splitlines()
    if not line.startswith("#")
    for word in line.split()
]
_COMMON_RANKED = {"comunes": build_ranked_dict(COMMON_WORDS)}


def password_strength(password: str) -> str:
    """Devuelve WEAK, MEDIUM, STRONG o VERY_STRONG."""
    plain = _without_accents(password)[:MAX_LENGTH]
    if not plain:
        return WEAK
    result = zxcvbn(plain, COMMON_WORDS)
    if result["guesses"] < MEDIUM_GUESSES:
        return WEAK
    specials = sum(not (char.isalnum() or char.isspace()) for char in password)
    if (
        len(password) >= 10
        and specials > 1
        and any(char.isdigit() for char in password)
        and not _has_word(plain, result)
    ):
        return VERY_STRONG
    return STRONG if result["guesses"] >= STRONG_GUESSES else MEDIUM


def _without_accents(text):
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _has_word(plain, result):
    # Las listas de zxcvbn incluyen muchas combinaciones cortas que no son
    # palabras y saldrían por azar, así que ahí se exigen 5 letras; en la propia,
    # bastan 4.
    found = [
        match
        for match in result["sequence"]
        if match["pattern"] == "dictionary" and len(match["matched_word"]) > 4
    ]
    found += dictionary_match(plain, _COMMON_RANKED)
    return any(
        match["matched_word"].isalpha() and len(match["matched_word"]) >= 4
        for match in found
    )
