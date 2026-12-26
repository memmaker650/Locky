"""Descifrado desde la terminal: python -m locky.decrypt FICHERO [CARPETA] [--llave LLAVE]"""

import argparse
import getpass
from pathlib import Path

from locky.crypto import LockyError, decrypt, read_key_file
from locky.translations import t


def main():
    parser = argparse.ArgumentParser(
        prog="locky.decrypt", description="Descifra un fichero .locky"
    )
    parser.add_argument("fichero", type=Path)
    parser.add_argument("carpeta", type=Path, nargs="?", default=Path.cwd())
    parser.add_argument("--llave", type=Path, help="fichero llave, si se usó al cifrar")
    args = parser.parse_args()
    try:
        key = read_key_file(args.llave) if args.llave else b""
        password = getpass.getpass("Contraseña: ")
        result = decrypt(args.fichero, password, args.carpeta, key)
    except LockyError as error:
        parser.exit(1, f"Error: {t(str(error))}\n")
    except OSError as error:
        parser.exit(1, f"Error: {error}\n")
    print(f"Descifrado en {result}")


if __name__ == "__main__":
    main()
