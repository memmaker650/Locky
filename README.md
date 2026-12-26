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

Selecciona los ficheros `.locky`, escribe la contraseña y pulsa *Descifrar*: el
resultado aparece junto a cada uno, sin sobrescribir nada. También se puede desde
la terminal, con `cryptography` instalado en el entorno:

```bash
PYTHONPATH=src .venv/bin/python -m locky.decrypt fichero.locky carpeta_destino
```

Sin la contraseña no hay forma de recuperar los datos.

## Idiomas

Los textos en castellano, inglés y francés están en
`src/locky/resources/translations_data.xml`.
