"""Descifrado desde la terminal: python -m locky.decrypt FICHERO [CARPETA]"""

import argparse
import getpass
from pathlib import Path

from locky.crypto import LockyError, decrypt
from locky.translations import t


def main():
    parser = argparse.ArgumentParser(
        prog="locky.decrypt", description="Descifra un fichero .locky"
    )
    parser.add_argument("fichero", type=Path)
    parser.add_argument("carpeta", type=Path, nargs="?", default=Path.cwd())
    args = parser.parse_args()
    try:
        result = decrypt(args.fichero, getpass.getpass("Contraseña: "), args.carpeta)
    except LockyError as error:
        parser.exit(1, f"Error: {t(str(error))}\n")
    except OSError as error:
        parser.exit(1, f"Error: {error}\n")
    print(f"Descifrado en {result}")


if __name__ == "__main__":
    main()
