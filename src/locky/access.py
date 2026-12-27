"""Acceso a la aplicación: clave maestra, huella o ambas.

Es una barrera para quien se siente ante el ordenador, no parte del cifrado: los
ficheros ``.locky`` dependen solo de su contraseña y su llave. Quien pueda borrar
o cambiar ``access.json`` se salta esta pantalla, pero no puede abrir ficheros.
"""

import hmac
import json
import os
from dataclasses import dataclass
from pathlib import Path

from locky.crypto import SALT_SIZE, LockyError, derive_master_key


@dataclass(frozen=True)
class Access:
    salt: bytes  # vacía si no hay clave maestra
    digest: bytes  # Argon2id de la clave maestra; la clave no se guarda
    biometrics: bool

    @classmethod
    def create(cls, master: str, biometrics: bool):
        """Operación lenta: ver ``derive_master_key``."""
        if not master and not biometrics:
            raise LockyError("error.acceso_vacio")
        if not master:
            return cls(b"", b"", True)
        salt = os.urandom(SALT_SIZE)
        return cls(salt, derive_master_key(master, salt), biometrics)

    @classmethod
    def load(cls, path: Path):
        """Lee el acceso guardado; ``ValueError`` si el fichero no es válido."""
        data = json.loads(path.read_text("utf-8"))
        try:
            access = cls(
                bytes.fromhex(data["salt"]),
                bytes.fromhex(data["digest"]),
                data["biometrics"] is True,
            )
        except (KeyError, TypeError) as error:
            raise ValueError("Acceso no válido") from error
        sizes = (len(access.salt), len(access.digest))
        if sizes != (SALT_SIZE, 32) and not (sizes == (0, 0) and access.biometrics):
            raise ValueError("Acceso no válido")
        return access

    def save(self, path: Path):
        data = {
            "salt": self.salt.hex(),
            "digest": self.digest.hex(),
            "biometrics": self.biometrics,
        }
        # Solo puede leerlo el usuario. Se escribe aparte para no dejarlo a medias.
        temp = path.with_suffix(".tmp")
        temp.unlink(missing_ok=True)
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(data, file)
        temp.replace(path)

    @property
    def has_master(self) -> bool:
        return bool(self.digest)

    def check(self, master: str) -> bool:
        """Comprueba la clave maestra. Es lenta a propósito."""
        if not self.has_master or not master:
            return False
        return hmac.compare_digest(derive_master_key(master, self.salt), self.digest)
