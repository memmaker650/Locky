import logging
import os
import time

import pytest

from locky import app_log
from locky.app import encrypt_all
from locky.crypto import LockyError

DAY = 24 * 60 * 60


def write(folder, message):
    """Como una ejecución de la aplicación que anota un mensaje."""
    handler = app_log.create_handler(folder)
    handler.emit(logging.LogRecord("locky", logging.INFO, "", 1, message, None, None))
    handler.close()


def test_same_day_appends(tmp_path):
    write(tmp_path, "uno")
    write(tmp_path, "dos")
    assert [path.name for path in tmp_path.iterdir()] == ["Locky.log"]
    assert (tmp_path / "Locky.log").read_text() == "uno\ndos\n"


def test_yesterdays_file_is_renamed_with_its_date(tmp_path):
    write(tmp_path, "ayer")
    yesterday = time.time() - DAY
    os.utime(tmp_path / "Locky.log", (yesterday, yesterday))
    write(tmp_path, "hoy")
    dated = time.strftime("Locky_%Y%m%d.log", time.localtime(yesterday))
    assert (tmp_path / dated).read_text() == "ayer\n"
    assert (tmp_path / "Locky.log").read_text() == "hoy\n"


def test_rotates_while_the_app_is_open(tmp_path):
    handler = app_log.create_handler(tmp_path)
    logger = logging.Logger("locky")
    logger.addHandler(handler)
    logger.info("antes")
    handler.rolloverAt = int(time.time()) - 1  # como si acabara de pasar medianoche
    logger.info("después")
    handler.close()
    assert len(list(tmp_path.glob("Locky_*.log"))) == 1
    assert (tmp_path / "Locky.log").read_text() == "después\n"


def test_keeps_only_ten_files(tmp_path):
    (tmp_path / "otro.txt").touch()
    for day in range(1, 16):
        (tmp_path / f"Locky_202001{day:02d}.log").touch()
    write(tmp_path, "ayer")
    yesterday = time.time() - DAY
    os.utime(tmp_path / "Locky.log", (yesterday, yesterday))
    write(tmp_path, "hoy")

    logs = sorted(path.name for path in tmp_path.glob("Locky*.log"))
    assert len(logs) == app_log.KEEP_FILES
    assert "Locky_20200107.log" not in logs
    assert "Locky_20200108.log" in logs
    assert (tmp_path / "otro.txt").exists()


def test_errors_do_not_reveal_paths(tmp_path):
    secret = tmp_path / "secreto.txt"
    _, failed = encrypt_all([secret], "clave")
    assert app_log.describe(failed[secret]) == (
        "FileNotFoundError: No such file or directory"
    )
    with pytest.raises(ValueError) as caught:
        raise ValueError(secret)
    assert app_log.describe(caught.value) == "ValueError"
    assert "secreto" not in app_log.trace(caught.value)
    assert app_log.describe(LockyError("error.no_es_locky")) == "error.no_es_locky"


def test_app_works_without_a_writable_folder(tmp_path):
    logger = logging.getLogger("locky")
    try:
        app_log.setup_logging(tmp_path / "no-existe")
        assert len(logger.handlers) == 1
    finally:
        logger.handlers.clear()
        logger.setLevel(logging.NOTSET)
