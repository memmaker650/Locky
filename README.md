# Locky

Cifra ficheros y carpetas propios con una contraseña (AES-256-GCM y Argon2id).
Interfaz con [Toga](https://toga.beeware.org/) y empaquetado con
[Briefcase](https://briefcase.beeware.org/).

## Desarrollo

```bash
python3 -m venv .venv
.venv/bin/pip install briefcase
.venv/bin/briefcase dev          # abre la aplicación
.venv/bin/briefcase dev --test   # pasa los tests
```

## Descifrar

La ventana todavía solo cifra. Para recuperar un fichero, con las dependencias
(`cryptography`) instaladas en el entorno:

```bash
PYTHONPATH=src .venv/bin/python -m locky.decrypt fichero.locky carpeta_destino
```

Sin la contraseña no hay forma de recuperar los datos.
