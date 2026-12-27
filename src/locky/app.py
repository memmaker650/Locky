"""Ventana principal de Locky."""

import asyncio
import logging
import platform
import sys
import tarfile
import time
from pathlib import Path

import toga
from toga.colors import TRANSPARENT
from toga.fonts import SYSTEM
from toga.style.pack import CENTER, COLUMN, RIGHT, ROW

from locky import translations
from locky.app_log import describe, setup_logging, trace
from locky.crypto import (
    Encryptor,
    LockyError,
    create_key_file,
    decrypt,
    read_key_file,
)
from locky.door import Door
from locky.storage import prepare_folder
from locky.strength import (
    MEDIUM,
    STRONG,
    VERY_STRONG,
    WEAK,
    password_strength,
)
from locky.translations import t

if sys.platform == "darwin":
    from locky import macos
else:
    macos = None

log = logging.getLogger(__name__)

RED = "#D32F2F"
DARK_GREY = "#636366"
WHITE = "#FFFFFF"
GREY = "#8E8E93"
BLUE = "#0A84FF"
FLAG_WIDTH = 40
# Menús que solo valen con la ventana principal a la vista.
WINDOW_COMMANDS = {"add_files", "add_folders", "clear_list", "change_access"}
# Ancho de la etiqueta y del indicador: iguales, para que la contraseña quede centrada.
PASSWORD_SIDE_WIDTH = 100
STRENGTH_TEXT = "#1C1C1E"
STRENGTH_COLORS = {
    WEAK: "#FF5A52",  # rojo
    MEDIUM: "#FF9F0A",  # naranja
    STRONG: "#FFD60A",  # amarillo
    VERY_STRONG: "#32D74B",  # verde
}


class Locky(toga.App):
    def startup(self):
        setup_logging(self.paths.logs)
        log.info(
            "Locky %s arrancado (Python %s, %s)",
            self.version,
            platform.python_version(),
            platform.platform(),
        )
        self.selection: list[Path] = []
        self.key = b""  # clave del fichero llave; vacía si no se usa
        self.key_path = None
        self.busy = False
        self.hovering = False
        self.zone_size = (0, 0)
        if macos:
            support = Path.home() / "Library/Application Support"
            self.folder = prepare_folder(support)
        else:
            self.folder = self.paths.config
        self.load_language()

        self.main_window = toga.MainWindow(title=self.formal_name, size=(640, 560))
        # Hasta que se abre la puerta no existen ni el contenido ni sus menús.
        self.show_door()
        self.main_window.show()
        self.door.focus()

    def show_door(self, changing=False):
        self.door = Door(
            self, self.folder / "access.json", self.unlock, changing
        )
        self.door.build()

    def change_access(self, command=None, **kwargs):
        """Menú: vuelve a la puerta para cambiar la clave maestra o la huella."""
        if self.busy or self.door:
            return
        # Se activan de nuevo al reconstruir la ventana principal.
        for command in self.commands:
            if getattr(command, "id", None) in WINDOW_COMMANDS:
                command.enabled = False
        self.show_door(changing=True)

    async def on_running(self):
        await self.door.ask_biometrics()

    def unlock(self):
        """La puerta se ha abierto: muestra la ventana principal."""
        self.door = None
        self.build_window()
        if macos:
            macos.enable_file_drop(self.main_window, self.add_paths, self.set_hover)
        self.password.focus()

    def on_exit(self):
        log.info("Locky cerrado")
        return True

    def build_window(self):
        """Crea el contenido y los menús en el idioma activo."""
        self.language_button = toga.Button(
            translations.current().flag,
            on_press=self.change_language,
            font_size=14,
            width=FLAG_WIDTH,
        )
        self.drop_zone = toga.Canvas(
            flex=1, on_press=self.on_zone_press, on_resize=self.draw_zone
        )
        self.file_list = toga.Table(
            columns=[t("lista.nombre"), t("lista.tipo"), t("lista.ubicacion")], flex=1
        )
        # Contiene la zona de arrastre o, si hay selección, la lista.
        self.main_area = toga.Box(
            children=[self.drop_zone], direction=COLUMN, flex=1
        )
        self.password = toga.PasswordInput(width=260, on_change=self.show_strength)
        # Al cifrar se borra el original: una errata lo haría irrecuperable.
        self.repeat = toga.PasswordInput(width=260, placeholder=t("contrasena.repetir"))
        self.strength_label = toga.Label(
            "",
            width=PASSWORD_SIDE_WIDTH,
            text_align=CENTER,
            font_weight="bold",
            color=STRENGTH_TEXT,
        )
        self.key_label = toga.Label("")
        self.key_button = toga.Button("", on_press=self.toggle_key)
        self.new_key_button = toga.Button(t("llave.crear"), on_press=self.create_key)
        self.show_key()
        self.decrypt_button = self.action_button(self.decrypt_selection, DARK_GREY)
        self.encrypt_button = self.action_button(self.encrypt_selection, RED)
        self.set_button_text(self.decrypt_button, t("boton.descifrar"))
        self.set_button_text(self.encrypt_button, t("boton.cifrar"))

        self.main_window.content = toga.Box(
            children=[
                self.main_area,
                toga.Box(
                    children=[
                        toga.Box(
                            children=[
                                toga.Label(
                                    t("contrasena"),
                                    width=PASSWORD_SIDE_WIDTH,
                                    text_align=RIGHT,
                                ),
                                self.password,
                                self.strength_label,
                            ],
                            direction=ROW,
                            align_items=CENTER,
                            gap=10,
                        ),
                        self.repeat,
                        toga.Box(
                            children=[
                                self.key_label,
                                self.key_button,
                                self.new_key_button,
                            ],
                            direction=ROW,
                            align_items=CENTER,
                            gap=10,
                        ),
                    ],
                    direction=COLUMN,
                    align_items=CENTER,
                    gap=16,
                ),
                toga.Box(
                    children=[
                        self.language_button,
                        toga.Box(flex=1),
                        self.decrypt_button,
                        self.encrypt_button,
                        toga.Box(flex=1),
                        # Compensa la bandera para que los botones queden centrados.
                        toga.Box(width=FLAG_WIDTH),
                    ],
                    direction=ROW,
                    align_items=CENTER,
                    gap=16,
                ),
            ],
            direction=COLUMN,
            margin=20,
            gap=12,
        )
        self.set_paths(self.selection)
        self.add_commands()

    @staticmethod
    def action_button(action, color):
        return toga.Button(
            on_press=action, width=180, height=44, background_color=color, color=WHITE
        )

    def add_commands(self):
        # Al repetir los identificadores, los menús se sustituyen al cambiar de idioma.
        self.commands.add(
            toga.Command(
                self.choose_files,
                t("menu.anadir" if macos else "menu.anadir_ficheros"),
                shortcut=toga.Key.MOD_1 + "o",
                group=toga.Group.FILE,
                order=1,
                id="add_files",
            ),
            # Fuera de macOS, el diálogo de ficheros no admite carpetas.
            None
            if macos
            else toga.Command(
                self.choose_folders,
                t("menu.anadir_carpetas"),
                group=toga.Group.FILE,
                order=2,
                id="add_folders",
            ),
            toga.Command(
                self.clear_selection,
                t("menu.vaciar"),
                group=toga.Group.FILE,
                order=3,
                id="clear_list",
            ),
            toga.Command(
                self.change_access,
                t("menu.acceso"),
                group=toga.Group.FILE,
                section=1,
                id="change_access",
            ),
        )

    # Idioma

    @property
    def language_file(self):
        return self.folder / "language.txt"

    def load_language(self):
        """Aplica el idioma guardado, o castellano si no hay ninguno."""
        try:
            translations.set_language(self.language_file.read_text("utf-8").strip())
        except FileNotFoundError:
            pass
        except (OSError, UnicodeDecodeError) as error:
            log.error("No se pudo leer el idioma guardado: %s", describe(error))

    def change_language(self, widget=None, **kwargs):
        """Botón de la bandera: pasa al siguiente idioma, lo guarda y redibuja."""
        if self.busy or (self.door and (self.door.busy or self.door.opened)):
            return
        language = translations.next_language()
        translations.set_language(language.code)
        try:
            self.language_file.write_text(language.code, "utf-8")
        except OSError as error:
            log.error("No se pudo guardar el idioma: %s", describe(error))
        log.info("Idioma: %s", language.code)
        if self.door:
            self.door.build()
            return
        password, repeat = self.password.value, self.repeat.value
        self.build_window()
        self.password.value, self.repeat.value = password, repeat
        self.password.focus()

    # Zona de arrastre

    def draw_zone(self, widget=None, width=None, height=None, **kwargs):
        if width is None:
            width, height = self.zone_size
        self.zone_size = (width, height)
        canvas = self.drop_zone
        color = BLUE if self.hovering else GREY
        title_font = toga.Font(SYSTEM, 18)
        text_font = toga.Font(SYSTEM, 13)

        canvas.root_state.drawing_actions.clear()
        canvas.line_width = 2
        canvas.line_dash = [8, 6]
        canvas.stroke_style = color
        canvas.begin_path()
        canvas.round_rect(2, 2, max(width - 4, 1), max(height - 4, 1), 12)
        canvas.stroke()
        canvas.fill_style = color
        for text, font, offset in zip(
            (t("zona.titulo"), t("zona.ayuda")), (title_font, text_font), (-6, 20), strict=True
        ):
            text_width, _ = canvas.measure_text(text, font)
            canvas.fill_text(
                text, (width - text_width) / 2, height / 2 + offset, font=font
            )
        canvas.redraw()

    def set_hover(self, hovering):
        if self.door:
            return
        self.hovering = hovering and not self.busy
        if not self.selection:
            self.draw_zone()

    async def on_zone_press(self, widget, x, y, **kwargs):
        await self.choose_files()

    # Selección

    async def choose_files(self, command=None, **kwargs):
        dialog = toga.OpenFileDialog(t("dialogo.seleccionar"), multiple_select=True)
        if macos:
            macos.allow_folders(dialog)
        self.add_paths(await self.main_window.dialog(dialog) or [])

    async def choose_folders(self, command=None, **kwargs):
        dialog = toga.SelectFolderDialog(t("dialogo.seleccionar"), multiple_select=True)
        self.add_paths(await self.main_window.dialog(dialog) or [])

    def add_paths(self, paths):
        if not self.busy and not self.door:
            self.set_paths(list(dict.fromkeys([*self.selection, *paths])))

    def clear_selection(self, command=None, **kwargs):
        if not self.busy:
            self.set_paths([])

    def set_paths(self, paths):
        self.selection = paths
        self.file_list.data = [
            (
                path.name,
                t("lista.carpeta" if path.is_dir() else "lista.fichero"),
                str(path.parent),
            )
            for path in paths
        ]
        wanted = self.file_list if paths else self.drop_zone
        if wanted not in self.main_area.children:
            self.main_area.clear()
            self.main_area.add(wanted)

    def show_strength(self, widget=None, **kwargs):
        """Actualiza el indicador de fortaleza mientras se escribe la contraseña."""
        password = self.password.value
        if password:
            level = password_strength(password)
            self.strength_label.text = t(f"fortaleza.{level}")
            self.strength_label.style.background_color = STRENGTH_COLORS[level]
        else:
            self.strength_label.text = ""
            self.strength_label.style.background_color = TRANSPARENT

    # Fichero llave

    def show_key(self):
        name = self.key_path.name if self.key_path else "   "
        self.key_label.text = t("llave.estado", nombre=name)
        self.key_button.text = t("llave.quitar" if self.key else "llave.elegir")

    def set_key(self, path=None, key=b""):
        self.key_path, self.key = path, key
        self.show_key()

    async def toggle_key(self, widget, **kwargs):
        """Quita la llave en uso o, si no hay ninguna, pide que se elija."""
        if self.busy:
            return
        if self.key:
            self.set_key()
            return
        path = await self.main_window.dialog(toga.OpenFileDialog(t("llave.elegir")))
        if path:
            await self.load_key(path, read_key_file)

    async def create_key(self, widget, **kwargs):
        if self.busy:
            return
        path = await self.main_window.dialog(
            toga.SaveFileDialog(t("llave.crear"), "Locky.key", file_types=["key"])
        )
        if path and await self.load_key(path, create_key_file):
            log.info("Fichero llave creado")
            await self.main_window.dialog(
                toga.InfoDialog(t("llave.creada.titulo"), t("llave.creada.texto"))
            )

    async def load_key(self, path, function):
        """Lee o crea la llave y la deja en uso. Devuelve si se ha podido."""
        try:
            key = function(path)
        except (LockyError, OSError) as error:
            log.warning("Fallo con el fichero llave: %s", describe(error))
            await self.show_error(error_text(error))
            return False
        self.set_key(path, key)
        return True

    # Cifrado y descifrado

    @staticmethod
    def set_button_text(button, text):
        button.text = text
        if macos:
            macos.style_button(button, button.style.background_color)

    async def encrypt_selection(self, widget, **kwargs):
        if self.busy:
            return
        if self.key and contains(self.selection, self.key_path):
            await self.show_error(t("error.llave_en_seleccion"))
            return
        password = self.password.value
        if self.selection and password and password != self.repeat.value:
            await self.show_error(t("error.no_coinciden"))
            self.repeat.focus()
            return
        if self.selection and password and password_strength(password) == WEAK:
            log.info("Aviso de contraseña débil")
            if not await self.main_window.dialog(
                toga.ConfirmDialog(t("debil.titulo"), t("debil.texto"))
            ):
                self.password.focus()
                return
        await self.process_selection(self.encrypt_button, "cifrar", encrypt_all)

    async def decrypt_selection(self, widget, **kwargs):
        await self.process_selection(self.decrypt_button, "descifrar", decrypt_all)

    async def process_selection(self, button, action, function):
        if self.busy:
            return
        if not self.selection:
            await self.show_error(t("error.sin_seleccion"))
            return
        if not self.password.value:
            await self.show_error(t("error.sin_contrasena"))
            return

        self.busy = True
        self.password.enabled = self.repeat.enabled = False
        self.set_button_text(
            button, t("boton.cifrando" if action == "cifrar" else "boton.descifrando")
        )
        log.info(
            "Inicio de %s: %d elementos, %s fichero llave",
            action,
            len(self.selection),
            "con" if self.key else "sin",
        )
        start = time.monotonic()
        try:
            created, failed = await asyncio.to_thread(
                function, list(self.selection), self.password.value, self.key
            )
        except Exception as error:
            log.error(
                "Error inesperado al %s: %s\n%s", action, describe(error), trace(error)
            )
            await self.show_error(t("error.inesperado", error=error))
            return
        finally:
            self.busy = False
            self.password.enabled = self.repeat.enabled = True
            self.set_button_text(button, t(f"boton.{action}"))

        for error in failed.values():
            log.warning("Fallo al %s un elemento: %s", action, describe(error))
        log.info(
            "Fin de %s: %d correctos, %d fallidos, %.1f s",
            action,
            len(created),
            len(failed),
            time.monotonic() - start,
        )

        # Lo que haya fallado se queda en la lista para poder reintentarlo.
        self.set_paths(list(failed))
        if failed:
            details = "\n".join(
                f"{path.name}: {error_text(error)}" for path, error in failed.items()
            )
            await self.show_error(
                t("error.parcial", hechos=len(created), detalles=details)
            )
        else:
            self.password.value = self.repeat.value = ""
            names = "\n".join(path.name for path in created)
            await self.main_window.dialog(
                toga.InfoDialog(
                    t(f"fin.{action}.titulo"), t(f"fin.{action}.texto", nombres=names)
                )
            )

    async def show_error(self, message):
        await self.main_window.dialog(toga.ErrorDialog("Locky", message))


def error_text(error):
    return t(str(error)) if isinstance(error, LockyError) else str(error)


def contains(paths, target):
    """Indica si ``target`` es una de las rutas o está dentro de alguna."""
    target = target.resolve()
    return any(target.is_relative_to(path.resolve()) for path in paths)


def process_all(paths, function):
    """Aplica la función a cada ruta; devuelve lo creado y los errores por ruta."""
    created, failed = [], {}
    for path in paths:
        try:
            created.append(function(path))
        except (LockyError, OSError, tarfile.TarError) as error:
            failed[path] = error
    return created, failed


def outermost(paths):
    """Quita lo que ya está dentro de otra ruta de la lista."""
    kept = []
    for path in sorted(paths, key=lambda path: len(path.resolve().parts)):
        if not any(path.resolve().is_relative_to(other.resolve()) for other in kept):
            kept.append(path)
    return [path for path in paths if path in kept]


def encrypt_all(paths, password, key=b""):
    """Cifra cada elemento y borra el original."""
    # Un fichero cuya carpeta también se cifra se borraría con ella.
    return process_all(outermost(paths), Encryptor(password, key).encrypt_and_delete)


def decrypt_all(paths, password, key=b""):
    """Descifra cada ``.locky`` en su propia carpeta, sin sobrescribir nada."""
    return process_all(paths, lambda path: decrypt(path, password, path.parent, key))


def main():
    return Locky(icon="resources/icon")
