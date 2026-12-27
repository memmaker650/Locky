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

## Generar la aplicación para Mac (DMG)

A mano:

```bash
./build_dmg.sh v1.0.0
```

Crea `dist/Locky-v1.0.0.dmg`. Si no indicas versión, usa el tag del commit actual
o, si no tiene, `dev`.

Automáticamente, al crear un tag que empiece por `v`:

```bash
git tag v1.0.0
git push origin v1.0.0
```

- **En este Mac:** el dashboard detecta el tag en unos segundos, aunque no se haya
  subido, pasa los tests y deja `dist/Locky-v1.0.0.dmg`. También compila cada
  commit y guarda esos DMG de prueba en `dist/dev`.
- **En GitHub:** al subir el tag se pasan los tests y el DMG se publica en
  «Releases».

El DMG es para Apple Silicon y no está firmado con una cuenta de desarrollador de
Apple: si macOS lo bloquea tras descargarlo, se permite en Ajustes del Sistema →
Privacidad y seguridad → «Abrir igualmente».

## Entrar en la aplicación

Locky se abre con una puerta cerrada. La primera vez se crea el acceso: una clave
maestra, la huella (si el Mac tiene Touch ID) o ambas. Si solo se usa la huella, macOS
acepta también la contraseña de la sesión cuando el lector no está disponible.

La puerta evita que alguien use Locky en tu ordenador, pero no forma parte del
cifrado: cada `.locky` lo protegen su contraseña y su fichero llave. Por eso, olvidar
la clave maestra no pierde ningún dato.

*Archivo → Cambiar el acceso…* permite cambiar la clave maestra y activar o quitar la
huella; pide antes la clave actual o la huella. Si no puedes entrar, cierra Locky y borra `~/Library/Application Support/com.SkullWithGasMask/Locky/access.json`.

## Cifrar

Añade ficheros o carpetas, escribe la contraseña dos veces y pulsa *Cifrar*. Junto a
cada original aparece un `.locky` y **el original se borra**, sin pasar por la papelera.
Antes de borrarlo, Locky descifra el `.locky` y lo compara con el original: si algo no
coincide, el original se queda y el `.locky` se descarta.

- Sin la contraseña (y la llave, si la usas) no hay forma de recuperar los datos.
- Se guardan los nombres, el contenido, las fechas y los permisos, pero no las etiquetas
  ni los comentarios del Finder.
- El borrado no alcanza a otras copias, como las de Time Machine o iCloud, y un programa
  de recuperación podría encontrar restos en el disco. FileVault evita esto último.

## Descifrar

Selecciona los ficheros `.locky`, escribe la contraseña y pulsa *Descifrar*
(si se cifraron con un fichero llave, elígelo antes): el resultado aparece junto a cada uno, sin sobrescribir nada. También se puede desde
la terminal, con `cryptography` instalado en el entorno:

```bash
PYTHONPATH=src .venv/bin/python -m locky.decrypt fichero.locky carpeta_destino
```

Si se cifró con un fichero llave, se añade `--llave Locky.key`.

Sin la contraseña (y la llave, si se usó) no hay forma de recuperar los datos.

## Fichero llave y contraseñas débiles

El fichero llave es opcional: una clave aleatoria de 256 bits que se combina con la
contraseña. Se crea con *Crear llave…* y, mientras esté elegido, lo que se cifre solo
se podrá abrir con las dos cosas. Quien consiga solo el `.locky` no podrá abrirlo ni
adivinando la contraseña.

- Guárdalo separado de los ficheros cifrados, por ejemplo en una memoria USB.
- Haz una copia: **si se pierde, los datos son irrecuperables**. Es texto, así que
  también se puede imprimir.
- Locky nunca sustituye un fichero llave que ya exista ni recuerda cuál se usó.

Mientras se escribe la contraseña, un indicador muestra su fortaleza: débil (rojo),
media (naranja), fuerte (amarillo) o muy fuerte (verde). Para ser muy fuerte necesita
10 caracteres o más, números, al menos dos caracteres especiales y ninguna palabra
legible. Al cifrar con una débil, Locky pide confirmación. La comprobación se hace en
el propio ordenador con [zxcvbn](https://github.com/dwolfhub/zxcvbn-python) y la lista
de palabras de `src/locky/resources/common_words.txt`.

## Ficheros de log

En macOS están en `~/Library/Logs/com.skullwithgasmask.locky`, con un fichero por día. El de
hoy es `Locky.log`; al cambiar de día se renombra con su fecha,
`Locky_AAAAMMDD.log`. Se conservan 10 en total y los más antiguos se borran solos.

Se anotan el arranque y el cierre, los cambios de idioma y, de cada operación,
cuántos elementos había, el resultado, los errores y la duración. Nunca se anotan
contraseñas ni nombres o rutas de ficheros.

## Idiomas

Los textos en castellano, inglés y francés están en
`src/locky/resources/translations_data.xml`.
