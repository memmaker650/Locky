"""Ventana principal de Locky."""

import asyncio
import sys
from pathlib import Path

import toga
from toga.fonts import SYSTEM
from toga.style.pack import CENTER, COLUMN, ROW

from locky.crypto import Encryptor, LockyError

if sys.platform == "darwin":
    from locky import macos
else:
    macos = None

RED = "#D32F2F"
WHITE = "#FFFFFF"
GREY = "#8E8E93"
BLUE = "#0A84FF"

DROP_TEXT = (
    "Arrastra aquí ficheros o carpetas",
    "o haz clic para seleccionarlos",
)


class Locky(toga.App):
    def startup(self):
        self.selection: list[Path] = []
        self.busy = False
        self.hovering = False

        self.drop_zone = toga.Canvas(
            flex=1, on_press=self.on_zone_press, on_resize=self.draw_zone
        )
        self.file_list = toga.Table(
            columns=["Nombre", "Tipo", "Ubicación"], flex=1
        )
        # Contiene la zona de arrastre o, si hay selección, la lista.
        self.main_area = toga.Box(
            children=[self.drop_zone], direction=COLUMN, flex=1
        )

        self.password = toga.PasswordInput(width=260)
        password_row = toga.Box(
            children=[toga.Label("Contraseña"), self.password],
            direction=ROW,
            align_items=CENTER,
            gap=10,
        )
        self.encrypt_button = toga.Button(
            "Encriptar",
            on_press=self.encrypt_selection,
            width=220,
            height=44,
            background_color=RED,
            color=WHITE,
        )
        self.set_button_text("Encriptar")

        self.main_window = toga.MainWindow(title=self.formal_name, size=(640, 520))
        self.main_window.content = toga.Box(
            children=[
                self.main_area,
                toga.Box(
                    children=[password_row, self.encrypt_button],
                    direction=COLUMN,
                    align_items=CENTER,
                    gap=16,
                ),
            ],
            direction=COLUMN,
            margin=20,
            gap=20,
        )

        self.commands.add(
            toga.Command(
                self.choose_files,
                "Añadir ficheros o carpetas…" if macos else "Añadir ficheros…",
                shortcut=toga.Key.MOD_1 + "o",
                group=toga.Group.FILE,
                order=1,
            ),
            toga.Command(
                self.clear_selection,
                "Vaciar la lista",
                group=toga.Group.FILE,
                order=3,
            ),
        )
        if macos:
            macos.enable_file_drop(self.main_window, self.add_paths, self.set_hover)
        else:
            # Fuera de macOS, el diálogo de ficheros no admite carpetas.
            self.commands.add(
                toga.Command(
                    self.choose_folders,
                    "Añadir carpetas…",
                    group=toga.Group.FILE,
                    order=2,
                )
            )
        self.main_window.show()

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
            DROP_TEXT, (title_font, text_font), (-6, 20), strict=True
        ):
            text_width, _ = canvas.measure_text(text, font)
            canvas.fill_text(
                text, (width - text_width) / 2, height / 2 + offset, font=font
            )
        canvas.redraw()

    def set_hover(self, hovering):
        self.hovering = hovering and not self.busy
        if not self.selection:
            self.draw_zone()

    async def on_zone_press(self, widget, x, y, **kwargs):
        await self.choose_files()

    # Selección

    async def choose_files(self, command=None, **kwargs):
        dialog = toga.OpenFileDialog("Selecciona qué cifrar", multiple_select=True)
        if macos:
            macos.allow_folders(dialog)
        self.add_paths(await self.main_window.dialog(dialog) or [])

    async def choose_folders(self, command=None, **kwargs):
        dialog = toga.SelectFolderDialog("Selecciona qué cifrar", multiple_select=True)
        self.add_paths(await self.main_window.dialog(dialog) or [])

    def add_paths(self, paths):
        if not self.busy:
            self.set_paths(list(dict.fromkeys([*self.selection, *paths])))

    def clear_selection(self, command=None, **kwargs):
        if not self.busy:
            self.set_paths([])

    def set_paths(self, paths):
        self.selection = paths
        self.file_list.data = [
            (path.name, "Carpeta" if path.is_dir() else "Fichero", str(path.parent))
            for path in paths
        ]
        wanted = self.file_list if paths else self.drop_zone
        if wanted not in self.main_area.children:
            self.main_area.clear()
            self.main_area.add(wanted)

    # Cifrado

    def set_button_text(self, text):
        self.encrypt_button.text = text
        if macos:
            macos.style_button(self.encrypt_button, self.encrypt_button.style.background_color)

    async def encrypt_selection(self, widget, **kwargs):
        if self.busy:
            return
        if not self.selection:
            await self.show_error("Selecciona antes algún fichero o carpeta.")
            return
        if not self.password.value:
            await self.show_error("Escribe una contraseña.")
            return

        self.busy = True
        self.password.enabled = False
        self.set_button_text("Encriptando…")
        try:
            created, failed = await asyncio.to_thread(
                encrypt_all, list(self.selection), self.password.value
            )
        except Exception as error:
            await self.show_error(f"No se ha podido cifrar: {error}")
            return
        finally:
            self.busy = False
            self.password.enabled = True
            self.set_button_text("Encriptar")

        # Lo que haya fallado se queda en la lista para poder reintentarlo.
        self.set_paths(list(failed))
        if failed:
            details = "\n".join(f"{p.name}: {error}" for p, error in failed.items())
            await self.show_error(
                f"Cifrados: {len(created)}. No se han podido cifrar:\n{details}"
            )
        else:
            self.password.value = ""
            names = "\n".join(path.name for path in created)
            await self.main_window.dialog(
                toga.InfoDialog(
                    "Cifrado terminado",
                    f"{names}\n\nLos originales siguen en su sitio, sin cifrar.",
                )
            )

    async def show_error(self, message):
        await self.main_window.dialog(toga.ErrorDialog("Locky", message))


def encrypt_all(paths, password):
    """Cifra cada ruta; devuelve las creadas y los errores por ruta."""
    encryptor = Encryptor(password)
    created, failed = [], {}
    for path in paths:
        try:
            created.append(encryptor.encrypt(path))
        except (LockyError, OSError) as error:
            failed[path] = error
    return created, failed


def main():
    return Locky()
