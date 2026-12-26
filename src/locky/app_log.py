"""Ficheros de log: uno por día, conservando solo los 10 últimos.

El de hoy es ``Locky.log``. Al cambiar de día se renombra con su fecha:
``Locky_AAAAMMDD.log``. Cada módulo escribe con ``logging.getLogger(__name__)``.

Locky sirve para ocultar ficheros, así que en el log no deben aparecer nombres,
rutas ni contraseñas. Los mensajes de las excepciones suelen llevar rutas: para
anotarlas hay que usar ``describe`` y ``trace``, nunca ``log.exception``.
"""

import logging
import re
import traceback
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

from locky.crypto import LockyError

FORMAT = "%(asctime)s %(levelname)-8s %(name)s: %(message)s"
KEEP_FILES = 10  # el de hoy y los 9 anteriores


def dated_name(name):
    # Python propone Locky.log.20261226
    path, date = name.rsplit(".", 1)
    return f"{path.removesuffix('.log')}_{date}.log"


def create_handler(folder):
    # También rota si la aplicación estaba cerrada a medianoche: al abrir mira
    # cuándo se escribió el fichero por última vez.
    handler = TimedRotatingFileHandler(
        Path(folder) / "Locky.log",
        when="midnight",
        backupCount=KEEP_FILES - 1,
        encoding="utf-8",
    )
    handler.suffix = "%Y%m%d"
    handler.extMatch = re.compile(r"(?<!\d)\d{8}(?!\d)")  # para hallar los antiguos
    handler.namer = dated_name
    return handler


def setup_logging(folder):
    """Configura el log de Locky. Se llama una vez, al arrancar la aplicación."""
    logger = logging.getLogger("locky")
    if logger.handlers:
        return
    logger.setLevel(logging.INFO)
    handlers = [logging.StreamHandler()]
    try:
        handlers.append(create_handler(folder))
    except OSError as error:
        # Sin fichero de log la aplicación funciona igual.
        logger.warning("No se puede escribir el fichero de log: %s", describe(error))
    for handler in handlers:
        handler.setFormatter(logging.Formatter(FORMAT))
        logger.addHandler(handler)


def describe(error):
    """Motivo de un error, sin el mensaje si este puede contener rutas."""
    if isinstance(error, LockyError):
        return str(error)
    name = type(error).__name__
    if isinstance(error, OSError) and error.strerror:
        return f"{name}: {error.strerror}"
    return name


def trace(error):
    """Líneas de código por las que pasó el error, sin su mensaje."""
    return "".join(traceback.format_tb(error.__traceback__)).rstrip()
