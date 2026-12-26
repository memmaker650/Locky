"""Estimación de lo fácil que es adivinar una contraseña."""

from zxcvbn import zxcvbn

# Intentos que debería aguantar como mínimo. zxcvbn cuenta lo que tardaría quien
# prueba primero contraseñas comunes, nombres, fechas y patrones de teclado.
MIN_GUESSES = 10**10
MAX_LENGTH = 72  # zxcvbn no admite más; con este largo basta para valorarla
EXTRA_WORDS = ["locky", "contraseña", "contrasena", "motdepasse"]


def is_weak(password: str) -> bool:
    return zxcvbn(password[:MAX_LENGTH], EXTRA_WORDS)["guesses"] < MIN_GUESSES
