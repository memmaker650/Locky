import os
from pathlib import Path

import pytest

from locky import crypto
from locky.app import contains, decrypt_all, encrypt_all
from locky.crypto import CHUNK_SIZE, HEADER_SIZE, TAG_SIZE, Encryptor, LockyError
from locky.strength import is_weak


@pytest.fixture(autouse=True)
def fast_argon2(monkeypatch):
    monkeypatch.setattr(crypto, "ARGON2_MEMORY_KIB", 64)
    monkeypatch.setattr(crypto, "ARGON2_ITERATIONS", 1)


@pytest.fixture
def out(tmp_path):
    folder = tmp_path / "out"
    folder.mkdir()
    return folder


@pytest.mark.parametrize(
    "size", [0, 1, CHUNK_SIZE - 1, CHUNK_SIZE, CHUNK_SIZE + 1, 3 * CHUNK_SIZE]
)
def test_file_round_trip(tmp_path, out, size):
    source = tmp_path / "foto ñ.jpg"
    content = os.urandom(size)
    source.write_bytes(content)

    encrypted = Encryptor("clave").encrypt(source)

    assert encrypted == tmp_path / "foto ñ.jpg.locky"
    assert source.read_bytes() == content
    result = crypto.decrypt(encrypted, "clave", out)
    assert result.name == "foto ñ.jpg"
    assert result.read_bytes() == content


def test_folder_round_trip_hides_names(tmp_path, out):
    source = tmp_path / "docs"
    (source / "sub" / "vacia").mkdir(parents=True)
    (source / "sub" / "nombre-secreto.txt").write_text("contenido-secreto")

    encrypted = Encryptor("clave").encrypt(source)

    data = encrypted.read_bytes()
    assert b"nombre-secreto" not in data
    assert b"contenido-secreto" not in data
    result = crypto.decrypt(encrypted, "clave", out)
    assert (result / "sub" / "vacia").is_dir()
    assert (result / "sub" / "nombre-secreto.txt").read_text() == "contenido-secreto"


def test_wrong_password_leaves_nothing(tmp_path, out):
    source = tmp_path / "a.txt"
    source.write_text("hola")
    encrypted = Encryptor("clave").encrypt(source)
    with pytest.raises(LockyError, match="contrasena_o_danado"):
        crypto.decrypt(encrypted, "otra", out)
    assert list(out.iterdir()) == []


def test_tampering_is_detected(tmp_path, out):
    source = tmp_path / "a.bin"
    source.write_bytes(os.urandom(3 * CHUNK_SIZE))
    encrypted = Encryptor("clave").encrypt(source)
    data = encrypted.read_bytes()
    block = CHUNK_SIZE + TAG_SIZE
    first, second = HEADER_SIZE, HEADER_SIZE + block

    flipped = bytearray(data)
    flipped[-1] ^= 1
    variants = {
        "cambiado": bytes(flipped),
        "recortado": data[: HEADER_SIZE + 3 * block],
        "sin cuerpo": data[:HEADER_SIZE],
        "ampliado": data + b"x",
        "reordenado": data[:first]
        + data[second : second + block]
        + data[first:second]
        + data[second + block :],
    }
    for name, variant in variants.items():
        encrypted.write_bytes(variant)
        with pytest.raises(LockyError):
            crypto.decrypt(encrypted, "clave", out)
        assert list(out.iterdir()) == [], name


def test_existing_files_are_not_overwritten(tmp_path, out):
    source = tmp_path / "a.txt"
    source.write_text("hola")
    encryptor = Encryptor("clave")
    first, second = encryptor.encrypt(source), encryptor.encrypt(source)
    assert first != second
    assert first.read_bytes() != second.read_bytes()
    (out / "a.txt").write_text("previo")
    result = crypto.decrypt(first, "clave", out)
    assert result.read_text() == "hola"
    assert (out / "a.txt").read_text() == "previo"


def test_symlink_encrypts_its_target(tmp_path, out):
    target = tmp_path / "real.txt"
    target.write_text("hola")
    link = tmp_path / "enlace"
    link.symlink_to(target)
    result = crypto.decrypt(Encryptor("clave").encrypt(link), "clave", out)
    assert not result.is_symlink()
    assert result.read_text() == "hola"


def test_password_unicode_forms_are_equivalent(tmp_path, out):
    source = tmp_path / "a.txt"
    source.write_text("hola")
    encrypted = Encryptor("contrase\u00f1a").encrypt(source)
    assert crypto.decrypt(encrypted, "contrasen\u0303a", out).read_text() == "hola"


def test_rejects_empty_password_and_foreign_files(tmp_path, out):
    with pytest.raises(LockyError):
        Encryptor("")
    other = tmp_path / "otro.locky"
    other.write_text("no es de Locky")
    with pytest.raises(LockyError, match="no_es_locky"):
        crypto.decrypt(other, "clave", out)


def test_one_failure_does_not_stop_the_rest(tmp_path):
    good, missing = tmp_path / "a.txt", tmp_path / "no-existe"
    good.write_text("hola")
    created, failed = encrypt_all([missing, good], "clave")
    assert created == [tmp_path / "a.txt.locky"]
    assert list(failed) == [missing]
    assert not list(tmp_path.glob(".locky-*"))


def test_decrypt_all_writes_next_to_the_source(tmp_path):
    original = tmp_path / "a.txt"
    original.write_text("hola")
    (encrypted,), _ = encrypt_all([original], "clave")
    folder = tmp_path / "carpeta"
    folder.mkdir()

    created, failed = decrypt_all([encrypted, original, folder], "clave")

    assert created == [tmp_path / "a (2).txt"]
    assert created[0].read_text() == "hola"
    assert original.read_text() == "hola"
    assert {str(error) for error in failed.values()} == {"error.no_es_locky"}
    assert list(failed) == [original, folder]


# Fichero llave


def test_key_file_is_required_and_must_match(tmp_path, out):
    key = crypto.create_key_file(tmp_path / "Locky.key")
    other = crypto.create_key_file(tmp_path / "otra.key")
    source = tmp_path / "a.txt"
    source.write_text("hola")
    encrypted = Encryptor("clave", key).encrypt(source)

    with pytest.raises(LockyError, match="falta_llave"):
        crypto.decrypt(encrypted, "clave", out)
    for password, wrong in (("clave", other), ("mala", key)):
        with pytest.raises(LockyError, match="contrasena_o_danado"):
            crypto.decrypt(encrypted, password, out, wrong)
    assert not list(out.iterdir())

    key = crypto.read_key_file(tmp_path / "Locky.key")
    assert crypto.decrypt(encrypted, "clave", out, key).read_text() == "hola"


def test_key_marker_cannot_be_removed(tmp_path, out):
    source = tmp_path / "a.txt"
    source.write_text("hola")
    encrypted = Encryptor("clave", b"k" * crypto.KEY_SIZE).encrypt(source)
    encrypted.write_bytes(crypto.MAGIC + encrypted.read_bytes()[len(crypto.MAGIC) :])
    with pytest.raises(LockyError, match="contrasena_o_danado"):
        crypto.decrypt(encrypted, "clave", out)


def test_key_is_ignored_for_files_encrypted_without_it(tmp_path, out):
    source = tmp_path / "a.txt"
    source.write_text("hola")
    encrypted = Encryptor("clave").encrypt(source)
    assert encrypted.read_bytes().startswith(crypto.MAGIC)
    key = b"k" * crypto.KEY_SIZE
    assert crypto.decrypt(encrypted, "clave", out, key).read_text() == "hola"


def test_files_from_the_previous_version_still_open(tmp_path, monkeypatch):
    monkeypatch.undo()  # con los parámetros reales de Argon2
    old = Path(__file__).parent / "data" / "version1.locky"
    result = crypto.decrypt(old, "clave de prueba", tmp_path)
    assert result.read_text() == "cifrado antes de los ficheros llave"


def test_key_file_is_private_and_never_replaced(tmp_path):
    path = tmp_path / "Locky.key"
    key = crypto.create_key_file(path)
    if os.name == "posix":
        assert path.stat().st_mode & 0o777 == 0o600
    with pytest.raises(LockyError, match="llave_ya_existe"):
        crypto.create_key_file(path)
    assert crypto.read_key_file(path) == key


@pytest.mark.parametrize(
    "content",
    [b"", b"\xff\xd8\xff", b"hola", b"LOCKY-KEY-1\nabcd", b"OTRA\n" + b"00" * 32],
)
def test_rejects_other_files_as_key(tmp_path, content):
    path = tmp_path / "foto.jpg"
    path.write_bytes(content)
    with pytest.raises(LockyError, match="llave_no_valida"):
        crypto.read_key_file(path)


def test_finds_the_key_inside_the_selection(tmp_path):
    key = tmp_path / "carpeta" / "Locky.key"
    assert contains([tmp_path / "a.txt", tmp_path / "carpeta"], key)
    assert contains([key], key)
    assert not contains([tmp_path / "carp", tmp_path / "carpeta" / "b"], key)


# Contraseñas débiles


@pytest.mark.parametrize(
    "password", ["123456", "contraseña123", "qwertyuiop", "Barcelona2024", "a" * 100]
)
def test_weak_passwords(password):
    assert is_weak(password)


@pytest.mark.parametrize(
    "password", ["caballo lunar tejado vino roca", "T7#kq9!vLp2z", "kdjwqpzmxvbt" * 10]
)
def test_strong_passwords(password):
    assert not is_weak(password)
