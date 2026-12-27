"""Carpeta donde Locky guarda el acceso y el idioma."""

import logging
from pathlib import Path

from locky.app_log import describe

log = logging.getLogger(__name__)

# Se escribe aquí porque Briefcase pasa a minúsculas el ``bundle`` de pyproject.toml.
COMPANY = "com.SkullWithGasMask"
OLD_ID = "com.example.locky"  # identificador hasta la versión 0.2
FILES = ("access.json", "language.txt")


def prepare_folder(support: Path) -> Path:
    """Crea la carpeta de Locky y trae lo que guardaron las versiones antiguas.

    ``support`` es ``~/Library/Application Support``.
    """
    folder = support / COMPANY / "Locky"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for name in FILES:
            old = support / OLD_ID / "Config" / name
            if old.is_file() and not (folder / name).exists():
                old.rename(folder / name)
                log.info("Trasladado a la carpeta nueva: %s", name)
    except OSError as error:
        log.error("No se pudo preparar la carpeta de datos: %s", describe(error))
    return folder
