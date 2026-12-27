import json
import os

import pytest

from locky import crypto
from locky.access import Access
from locky.crypto import LockyError


@pytest.fixture(autouse=True)
def fast_argon2(monkeypatch):
    monkeypatch.setattr(crypto, "ARGON2_MEMORY_KIB", 64)
    monkeypatch.setattr(crypto, "ARGON2_ITERATIONS", 1)


@pytest.fixture
def path(tmp_path):
    return tmp_path / "access.json"


@pytest.mark.parametrize("biometrics", [True, False])
def test_master_key_survives_saving(path, biometrics):
    Access.create("clave maestra", biometrics).save(path)
    access = Access.load(path)
    assert access.has_master
    assert access.biometrics is biometrics
    assert access.check("clave maestra")
    assert not access.check("otra")
    assert not access.check("")


def test_only_biometrics_never_accepts_a_key(path):
    Access.create("", True).save(path)
    access = Access.load(path)
    assert access.biometrics
    assert not access.has_master
    assert not access.check("")
    assert not access.check("algo")


def test_needs_some_method():
    with pytest.raises(LockyError, match="acceso_vacio"):
        Access.create("", False)


def test_file_is_private_and_does_not_contain_the_key(path):
    Access.create("secreto", False).save(path)
    assert "secreto" not in path.read_text()
    if os.name == "posix":
        assert path.stat().st_mode & 0o777 == 0o600
    assert list(path.parent.iterdir()) == [path]


@pytest.mark.parametrize(
    "content",
    [
        "",
        "[]",
        "{}",
        json.dumps({"salt": "", "digest": "", "biometrics": False}),
        json.dumps({"salt": "zz", "digest": "", "biometrics": True}),
        json.dumps({"salt": "00", "digest": "00", "biometrics": True}),
    ],
)
def test_rejects_damaged_files(path, content):
    path.write_text(content)
    with pytest.raises(ValueError):
        Access.load(path)
