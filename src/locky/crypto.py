"""Cifrado y descifrado de ficheros y carpetas con contraseña.

Cada fichero o carpeta se empaqueta como un flujo tar, de modo que los nombres,
fechas y la estructura quedan cifrados, y se guarda en un único fichero ``.locky``:

    cabecera = MAGIC (6) | sal de la contraseña (16) | sal del fichero (16)
    cuerpo   = bloques AES-256-GCM de 1 MiB, cada uno con su etiqueta de 16 bytes

La contraseña pasa por Argon2id para obtener una clave maestra y HKDF deriva de
ella una clave distinta por fichero. El nonce de cada bloque lleva su número de
orden y una marca de "último bloque", así que cambiar, reordenar o recortar el
fichero hace que el descifrado falle.

Opcionalmente se usa también un fichero llave: 32 bytes aleatorios que se añaden a
la clave maestra antes de HKDF, de modo que hacen falta la contraseña y la llave.
Esos ficheros llevan otro MAGIC, para poder avisar de que falta la llave.

Los enlaces simbólicos que haya dentro de una carpeta se guardan como enlaces:
no se cifra el contenido al que apuntan.
"""

import contextlib
import io
import os
import shutil
import stat
import tarfile
import tempfile
import unicodedata
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

try:
    from fcntl import F_FULLFSYNC, fcntl
except ImportError:  # solo existe en macOS
    F_FULLFSYNC = None

EXTENSION = ".locky"
MAGIC = b"LOCKY\x01"
MAGIC_WITH_KEY = b"LOCKY\x02"
SALT_SIZE = 16
HEADER_SIZE = len(MAGIC) + 2 * SALT_SIZE
CHUNK_SIZE = 1024 * 1024
TAG_SIZE = 16

# Parámetros del formato. Si cambian, hay que cambiar los dos MAGIC.
ARGON2_MEMORY_KIB = 256 * 1024
ARGON2_ITERATIONS = 3
ARGON2_LANES = 4

KEY_FILE_TITLE = "LOCKY-KEY-1"
KEY_SIZE = 32


class LockyError(Exception):
    """Error que se enseña al usuario; su texto es una clave de traducción."""


def derive_master_key(password: str, salt: bytes) -> bytes:
    """Obtiene la clave maestra. Es una operación lenta a propósito."""
    if not password:
        raise LockyError("error.sin_contrasena")
    # Una misma letra acentuada puede llegar codificada de dos formas.
    normalized = unicodedata.normalize("NFC", password).encode("utf-8")
    return Argon2id(
        salt=salt,
        length=32,
        iterations=ARGON2_ITERATIONS,
        lanes=ARGON2_LANES,
        memory_cost=ARGON2_MEMORY_KIB,
    ).derive(normalized)


def create_key_file(path: Path) -> bytes:
    """Crea un fichero llave y devuelve su clave. Nunca sustituye uno existente."""
    key = os.urandom(KEY_SIZE)
    try:
        # Solo puede leerlo el usuario. Es texto para que se pueda imprimir.
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise LockyError("error.llave_ya_existe") from None
    with os.fdopen(fd, "w", encoding="ascii") as file:
        file.write(f"{KEY_FILE_TITLE}\n{key.hex()}\n")
        file.flush()
        os.fsync(file.fileno())
    return key


def read_key_file(path: Path) -> bytes:
    with open(path, "rb") as file:
        content = file.read(1024)
    try:
        title, digits = content.decode("ascii").split()
        key = bytes.fromhex(digits)
    except ValueError:
        raise LockyError("error.llave_no_valida") from None
    if title != KEY_FILE_TITLE or len(key) != KEY_SIZE:
        raise LockyError("error.llave_no_valida")
    return key


def _file_cipher(master_key: bytes, header: bytes) -> AESGCM:
    key = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=header[-SALT_SIZE:],
        info=b"locky file key" + header,
    ).derive(master_key)
    return AESGCM(key)


def _nonce(index: int, last: bool) -> bytes:
    return index.to_bytes(11, "big") + (b"\x01" if last else b"\x00")


class _EncryptWriter(io.RawIOBase):
    """Destino de escritura que cifra por bloques."""

    def __init__(self, target, cipher: AESGCM, header: bytes):
        self._target = target
        self._cipher = cipher
        self._header = header
        self._buffer = bytearray()
        self._index = 0

    def writable(self):
        return True

    def write(self, data):
        self._buffer += data
        # Siempre queda algo pendiente: el último bloque lo emite finish().
        while len(self._buffer) > CHUNK_SIZE:
            self._emit(bytes(self._buffer[:CHUNK_SIZE]), last=False)
            del self._buffer[:CHUNK_SIZE]
        return len(data)

    def finish(self):
        self._emit(bytes(self._buffer), last=True)
        self._buffer.clear()

    def _emit(self, chunk: bytes, last: bool):
        nonce = _nonce(self._index, last)
        self._target.write(self._cipher.encrypt(nonce, chunk, self._header))
        self._index += 1


class _DecryptReader(io.RawIOBase):
    """Origen de lectura que descifra y verifica por bloques."""

    def __init__(self, source, cipher: AESGCM, header: bytes):
        self._source = source
        self._cipher = cipher
        self._header = header
        self._buffer = b""
        self._index = 0
        self._next = source.read(CHUNK_SIZE + TAG_SIZE)
        self._finished = False

    def readable(self):
        return True

    def readinto(self, target):
        while not self._buffer and not self._finished:
            self._load_chunk()
        size = min(len(target), len(self._buffer))
        target[:size] = self._buffer[:size]
        self._buffer = self._buffer[size:]
        return size

    def _load_chunk(self):
        chunk, self._next = self._next, self._source.read(CHUNK_SIZE + TAG_SIZE)
        last = not self._next
        try:
            self._buffer = self._cipher.decrypt(
                _nonce(self._index, last), chunk, self._header
            )
        except InvalidTag:
            raise LockyError("error.contrasena_o_danado") from None
        self._index += 1
        self._finished = last


def _available_path(path: Path) -> Path:
    """Devuelve la ruta, o una variante numerada si ya existe."""
    candidate, number = path, 2
    while os.path.lexists(candidate):
        candidate = path.with_name(f"{path.stem} ({number}){path.suffix}")
        number += 1
    return candidate


def _flush(fd: int):
    """Espera a que los datos estén en el disco y no solo en su memoria."""
    if F_FULLFSYNC is not None:
        with contextlib.suppress(OSError):  # no todos los discos lo admiten
            fcntl(fd, F_FULLFSYNC)
            return
    os.fsync(fd)


def _flush_folder(folder: Path):
    """Asegura en el disco los nombres de una carpeta, donde el sistema lo permite."""
    if os.name == "posix":
        with contextlib.suppress(OSError):
            fd = os.open(folder, os.O_RDONLY)
            try:
                _flush(fd)
            finally:
                os.close(fd)


def _signature(path: Path) -> tuple:
    info = path.lstat()
    # La fecha de una carpeta cambia al borrar lo que contiene.
    changed = None if stat.S_ISDIR(info.st_mode) else (info.st_size, info.st_mtime_ns)
    return info.st_ino, stat.S_IFMT(info.st_mode), changed


def _same_content(archive, member, path: Path) -> bool:
    """Compara un elemento cifrado con el que hay en el disco."""
    mode = path.lstat().st_mode
    if member.isdir():
        return stat.S_ISDIR(mode)
    if member.issym():
        return stat.S_ISLNK(mode) and os.readlink(path) == member.linkname
    if not stat.S_ISREG(mode):
        return False
    if member.islnk():  # otro nombre de un fichero que ya se ha comparado
        first = path.parents[len(Path(member.name).parts) - 1] / member.linkname
        return first.samefile(path)
    if not member.isreg():
        return False
    copy = archive.extractfile(member)
    with open(path, "rb") as original:
        while chunk := original.read(CHUNK_SIZE):
            if copy.read(len(chunk)) != chunk:
                return False
    return not copy.read(1)


def _contents(source: Path) -> set[Path]:
    """Todo lo que hay en ``source``, incluida ella misma, sin seguir enlaces."""

    def fail(error):
        raise error

    found = {source}
    if source.is_dir():
        for folder, folders, files in os.walk(source, onerror=fail):
            found.update(Path(folder) / name for name in folders + files)
    return found


class Encryptor:
    """Cifra varios elementos con una contraseña que solo se deriva una vez."""

    def __init__(self, password: str, key: bytes = b""):
        self._magic = MAGIC_WITH_KEY if key else MAGIC
        self._salt = os.urandom(SALT_SIZE)
        self._master_key = derive_master_key(password, self._salt) + key

    def encrypt(self, source: Path) -> Path:
        """Cifra un fichero o carpeta junto al original, que no se toca."""
        # Si es un enlace, se cifra aquello a lo que apunta y no el enlace.
        source = Path(source).resolve(strict=True)
        if not (source.is_file() or source.is_dir()) or not source.name:
            raise LockyError("error.tipo_no_valido")

        header = self._magic + self._salt + os.urandom(SALT_SIZE)
        # Se escribe en un temporal para no dejar nunca un .locky a medias.
        fd, temp_name = tempfile.mkstemp(prefix=".locky-", dir=source.parent)
        temp = Path(temp_name)
        try:
            with os.fdopen(fd, "wb") as target:
                target.write(header)
                writer = _EncryptWriter(
                    target, _file_cipher(self._master_key, header), header
                )
                with tarfile.open(fileobj=writer, mode="w|") as archive:
                    archive.add(source, arcname=source.name)
                writer.finish()
                target.flush()
                _flush(target.fileno())
            destination = _available_path(
                source.with_name(source.name + EXTENSION)
            )
            temp.rename(destination)
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
        return destination

    def encrypt_and_delete(self, source: Path) -> Path:
        """Cifra y borra el original, tras comprobar que el ``.locky`` lo contiene.

        El borrado es definitivo: no pasa por la papelera, donde seguiría sin cifrar.
        """
        selected = Path(source)
        source = selected.resolve(strict=True)
        encrypted = self.encrypt(source)
        try:
            verified = self._verify(encrypted, source)
        except BaseException as error:
            # El original sigue intacto; un .locky que no sirve solo confundiría.
            encrypted.unlink(missing_ok=True)
            if isinstance(error, (LockyError, OSError, tarfile.TarError)):
                raise LockyError("error.no_verificado") from error
            raise
        _flush_folder(encrypted.parent)
        try:
            # Solo se borra lo comprobado: si aparece algo nuevo, se queda.
            for path, signature in reversed(verified.items()):
                if _signature(path) != signature:
                    raise LockyError("error.no_borrado")
                if stat.S_ISDIR(signature[1]):
                    path.rmdir()
                else:
                    path.unlink()
            if selected.is_symlink():
                selected.unlink()  # apuntaba a lo que se acaba de borrar
        except OSError as error:
            raise LockyError("error.no_borrado") from error
        return encrypted

    def _verify(self, encrypted: Path, source: Path) -> dict[Path, tuple]:
        """Descifra el ``.locky`` en memoria y lo compara con el original.

        Devuelve lo comprobado, cada carpeta antes que su contenido.
        """
        verified = {}
        with open(encrypted, "rb") as file:
            header = file.read(HEADER_SIZE)
            cipher = _file_cipher(self._master_key, header)
            reader = _DecryptReader(file, cipher, header)
            with tarfile.open(fileobj=reader, mode="r|") as archive:
                for member in archive:
                    path = source.parent / member.name
                    # Se anota antes de comparar, para notar cambios posteriores.
                    signature = _signature(path)
                    if not _same_content(archive, member, path):
                        raise LockyError("error.no_verificado")
                    verified[path] = signature
            while reader.read(CHUNK_SIZE):
                pass
        if verified.keys() != _contents(source):
            raise LockyError("error.no_verificado")
        return verified


def decrypt(source: Path, password: str, folder: Path, key: bytes = b"") -> Path:
    """Descifra un ``.locky`` dentro de ``folder`` y devuelve la ruta creada.

    La llave se ignora si el fichero se cifró sin ella.
    """
    folder = Path(folder)
    if Path(source).is_dir():
        raise LockyError("error.no_es_locky")
    with open(source, "rb") as encrypted:
        header = encrypted.read(HEADER_SIZE)
        magic = header[: len(MAGIC)]
        if len(header) != HEADER_SIZE or magic not in (MAGIC, MAGIC_WITH_KEY):
            raise LockyError("error.no_es_locky")
        if magic == MAGIC:
            key = b""
        elif not key:
            raise LockyError("error.falta_llave")
        salt = header[len(MAGIC) : len(MAGIC) + SALT_SIZE]
        cipher = _file_cipher(derive_master_key(password, salt) + key, header)

        # Nada aparece en su sitio definitivo hasta verificar todo el fichero.
        temp = Path(tempfile.mkdtemp(prefix=".locky-", dir=folder))
        try:
            reader = _DecryptReader(encrypted, cipher, header)
            with tarfile.open(fileobj=reader, mode="r|") as archive:
                archive.extractall(temp, filter="tar")
            while reader.read(CHUNK_SIZE):
                pass
            (item,) = temp.iterdir()
            destination = _available_path(folder / item.name)
            mode = item.lstat().st_mode
            if stat.S_ISDIR(mode):
                # Una carpeta de solo lectura no se puede mover.
                item.chmod(stat.S_IMODE(mode) | stat.S_IRWXU)
            item.rename(destination)
            if stat.S_ISDIR(mode):
                destination.chmod(stat.S_IMODE(mode))
        finally:
            shutil.rmtree(temp, ignore_errors=True)
    return destination
