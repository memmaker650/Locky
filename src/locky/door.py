"""Pantalla de entrada: una puerta que se abre con la clave maestra o la huella."""

import asyncio
import logging
import math
import sys
import time
from dataclasses import replace

import toga
from toga.style.pack import CENTER, COLUMN, ROW

from locky import translations
from locky.access import Access
from locky.app_log import describe
from locky.crypto import LockyError
from locky.translations import t

if sys.platform == "darwin":
    from locky import macos
else:
    macos = None

log = logging.getLogger(__name__)

# Los mismos grises mate del icono (tools/make_icons.py).
OUTLINE = "#17191C"
SEAM = "#24272C"
BAND = "#454A51"
BODY = "#535860"
INNER = "#3D4147"
PLATE = "#868B92"
TEXT = "#E8EAED"
ERROR_TEXT = "#FF8A80"
OPEN_BUTTON = "#6A6F77"

FIELD_WIDTH = 260
TEXT_WIDTH = 400
FLAG_WIDTH = 40
LOCK_RADIUS = 72
TURN_SECONDS = 0.45


class Door:
    def __init__(self, app, path, on_open, changing=False):
        """``changing``: ya se ha entrado y se quiere cambiar la clave o la huella."""
        self.app = app
        self.path = path  # fichero con el acceso guardado
        self.on_open = on_open
        self.busy = False
        self.opened = False
        self.prompt = None  # petición de huella en curso
        self.turn = 0.0  # giro de la cerradura, de 0 a 1
        self.lock_y = 0
        try:
            self.access = Access.load(path)
        except FileNotFoundError:
            self.access = None  # primera vez
        except (OSError, ValueError) as error:
            log.error("No se pudo leer el acceso guardado: %s", describe(error))
            self.access = None
        self.changing = changing and self.access is not None

    # Contenido

    def build(self):
        """Muestra la puerta cerrada con los campos que tocan."""
        first_time = self.access is None
        self.current = self.field("puerta.clave_actual")
        self.master = self.field("puerta.clave_nueva" if self.changing else "puerta.clave")
        self.repeat = self.field("puerta.repetir")
        self.use_biometrics = toga.Switch("", value=True)
        self.message = self.text("", color=ERROR_TEXT)

        if first_time or self.changing:
            if first_time:
                rows = [
                    self.text(t("puerta.bienvenida"), font_weight="bold"),
                    self.text(t("puerta.explicacion")),
                ]
            else:
                self.use_biometrics.value = self.access.biometrics
                rows = [self.text(t("puerta.cambiar"), font_weight="bold")]
                if self.access.has_master:
                    rows += [self.text(t("puerta.sin_cambios")), self.current]
            rows += [self.master, self.repeat]
            if macos and macos.biometrics_available():
                rows.append(
                    self.row(
                        self.use_biometrics,
                        toga.Label(t("puerta.con_huella"), color=TEXT),
                    )
                )
            else:
                self.use_biometrics.value = False
            if first_time:
                rows.append(self.button("puerta.guardar", self.create_access))
            else:
                rows.append(
                    self.row(
                        self.button("puerta.cancelar", self.cancel),
                        self.button("puerta.guardar_cambios", self.change_access),
                    )
                )
            rows.append(self.message)
        else:
            rows = [self.master] if self.access.has_master else []
            buttons = []
            if self.access.has_master:
                buttons.append(self.button("puerta.abrir", self.check_master))
            if self.access.biometrics and macos:
                buttons.append(self.button("puerta.huella", self.ask_biometrics))
            rows += [self.row(*buttons), self.message]

        self.canvas = toga.Canvas(flex=1, on_resize=self.draw_top)
        panel = toga.Box(
            children=[
                toga.Box(
                    children=rows,
                    direction=COLUMN,
                    align_items=CENTER,
                    gap=10,
                    margin=(14, 24),
                )
            ],
            background_color=INNER,
        )
        flag = toga.Button(
            translations.current().flag,
            on_press=self.app.change_language,
            font_size=14,
            width=FLAG_WIDTH,
        )
        self.bottom = toga.Canvas(flex=1, height=70, on_resize=self.draw_bottom)
        self.app.main_window.content = toga.Box(
            children=[
                self.canvas,
                toga.Box(
                    children=[toga.Box(flex=1), panel, toga.Box(flex=1)], direction=ROW
                ),
                toga.Box(
                    children=[
                        toga.Box(
                            children=[toga.Box(flex=1), flag],
                            direction=COLUMN,
                            margin=(0, 0, 20, 20),
                        ),
                        self.bottom,
                        # Compensa la bandera: la junta queda en el centro.
                        toga.Box(width=FLAG_WIDTH + 20),
                    ],
                    direction=ROW,
                ),
            ],
            direction=COLUMN,
            background_color=BODY,
        )
        self.focus()

    @staticmethod
    def text(text, color=TEXT, **style):
        # Con ancho fijo: si no, macOS corta la última palabra al centrar.
        return toga.Label(
            text, width=TEXT_WIDTH, text_align=CENTER, color=color, **style
        )

    def field(self, key):
        return toga.PasswordInput(
            width=FIELD_WIDTH, placeholder=t(key), on_confirm=self.confirm
        )

    def button(self, key, action):
        button = toga.Button(
            on_press=action, width=150, height=32, background_color=OPEN_BUTTON
        )
        self.app.set_button_text(button, t(key))
        return button

    @staticmethod
    def row(*children):
        return toga.Box(
            children=list(children), direction=ROW, align_items=CENTER, gap=10
        )

    def focus(self):
        if self.changing and self.access.has_master:
            self.current.focus()
        elif self.changing or self.access is None or self.access.has_master:
            self.master.focus()

    # Dibujo

    def draw_top(self, canvas, width, height, **kwargs):
        canvas.root_state.drawing_actions.clear()
        self.lock_y = height / 2 + 6
        self.draw_seam(canvas, width, height)
        self.draw_bolts(canvas, width, (28,))
        self.draw_lock(canvas, width / 2, self.lock_y)
        canvas.redraw()

    def draw_bottom(self, canvas, width, height, **kwargs):
        canvas.root_state.drawing_actions.clear()
        self.draw_seam(canvas, width, height)
        canvas.redraw()

    def draw_whole(self, canvas, width, height, **kwargs):
        """La puerta sin campos: así se ve mientras gira la cerradura y se abre."""
        canvas.root_state.drawing_actions.clear()
        canvas.fill_style = BODY
        canvas.begin_path()
        canvas.rect(0, 0, width, height)
        canvas.fill()
        self.draw_seam(canvas, width, height)
        self.draw_bolts(canvas, width, (28, height - 28))
        self.draw_lock(canvas, width / 2, self.lock_y)
        canvas.redraw()

    @staticmethod
    def draw_seam(canvas, width, height):
        canvas.fill_style = SEAM
        canvas.begin_path()
        canvas.rect(width / 2 - 1.5, 0, 3, height)
        canvas.fill()

    @staticmethod
    def draw_bolts(canvas, width, rows):
        canvas.fill_style = BAND
        for y in rows:
            for x in (28, width - 28):
                canvas.begin_path()
                canvas.arc(x, y, 7)
                canvas.fill()

    def draw_lock(self, canvas, x, y):
        # Proporciones de la cerradura del icono, donde la placa mide 100.
        size = LOCK_RADIUS / 100
        with canvas.state():
            canvas.translate(x, y)
            for color, radius in ((BAND, LOCK_RADIUS + 12), (PLATE, LOCK_RADIUS)):
                canvas.fill_style = color
                canvas.begin_path()
                canvas.arc(0, 0, radius)
                canvas.fill()
            canvas.rotate(math.pi / 2 * self.turn)
            canvas.fill_style = OUTLINE
            canvas.begin_path()
            canvas.arc(0, -21.6 * size, 36 * size)
            canvas.fill()
            canvas.begin_path()
            canvas.move_to(-14.4 * size, -10 * size)
            canvas.line_to(14.4 * size, -10 * size)
            canvas.line_to(36 * size, 57.6 * size)
            canvas.line_to(-36 * size, 57.6 * size)
            canvas.close_path()
            canvas.fill()

    # Acceso

    async def confirm(self, widget, **kwargs):
        """Tecla Intro en cualquiera de los campos."""
        if self.access is None:
            await self.create_access()
        elif self.changing:
            await self.change_access()
        else:
            await self.check_master()

    async def create_access(self, widget=None, **kwargs):
        """Primera vez: guarda la clave maestra, la huella o ambas."""
        if self.busy:
            return
        await self.save_access()

    async def change_access(self, widget=None, **kwargs):
        """Guarda los cambios, tras comprobar que los pide quien puede entrar."""
        if self.busy:
            return
        self.busy = True
        self.message.text = ""
        by_biometrics = False
        try:
            if self.current.value or not self.access.biometrics:
                correct = await asyncio.to_thread(
                    self.access.check, self.current.value
                )
                error = "puerta.incorrecta"
            else:
                # Sin escribir la clave actual (o si no hay) vale la huella.
                correct = by_biometrics = await self.authenticate(
                    self.access, "puerta.motivo_cambio"
                )
                error = "puerta.huella_fallida"
        finally:
            self.busy = False
        if not correct:
            log.warning("Cambio de acceso rechazado")
            self.message.text = t(error)
            return
        await self.save_access(confirmed=by_biometrics or self.access.biometrics)

    async def cancel(self, widget=None, **kwargs):
        if not self.busy:
            await self.open()

    async def save_access(self, confirmed=False):
        """Guarda lo elegido y abre. ``confirmed``: ya se sabe que la huella funciona."""
        master, biometrics = self.master.value, self.use_biometrics.value
        if master != self.repeat.value:
            self.message.text = t("puerta.no_coinciden")
            return
        self.busy = True
        self.message.text = ""
        try:
            if self.changing and not master and self.access.has_master:
                access = replace(self.access, biometrics=biometrics)
            else:
                access = await asyncio.to_thread(Access.create, master, biometrics)
            # Antes de confiar en la huella se comprueba que funciona.
            if biometrics and not confirmed and not await self.authenticate(access):
                self.message.text = t("puerta.huella_fallida")
                return
            access.save(self.path)
        except (LockyError, OSError) as error:
            log.warning("No se pudo guardar el acceso: %s", describe(error))
            self.message.text = (
                t(str(error)) if isinstance(error, LockyError) else describe(error)
            )
            return
        finally:
            self.busy = False
        log.info(
            "Acceso guardado (clave maestra: %s, huella: %s)",
            "sí" if access.has_master else "no",
            "sí" if biometrics else "no",
        )
        await self.open()

    async def check_master(self, widget=None, **kwargs):
        if self.busy or not self.master.value:
            return
        self.busy = True
        self.message.text = ""
        try:
            correct = await asyncio.to_thread(self.access.check, self.master.value)
        finally:
            self.busy = False
        if correct:
            await self.open()
        elif not self.opened:
            log.warning("Clave maestra incorrecta")
            self.message.text = t("puerta.incorrecta")
            self.master.value = ""
            self.master.focus()

    async def ask_biometrics(self, widget=None, **kwargs):
        """Pide la huella. Se llama al arrancar y desde su botón."""
        if self.prompt or self.access is None or not self.access.biometrics:
            return
        if await self.authenticate(self.access):
            await self.open()

    async def authenticate(self, access, reason="puerta.motivo"):
        if not macos:
            return False
        self.prompt = macos.BiometricPrompt()
        try:
            # Sin clave maestra, la contraseña del Mac es la única alternativa
            # cuando el lector no está disponible (p. ej. con la tapa cerrada).
            return await self.prompt.ask(
                t(reason), allow_password=not access.has_master
            )
        finally:
            self.prompt = None

    # Apertura

    async def open(self):
        if self.opened:
            return
        self.opened = True
        if self.prompt:
            self.prompt.cancel()
        log.info("Puerta abierta")
        self.current.value = self.master.value = self.repeat.value = ""

        canvas = toga.Canvas(flex=1, on_resize=self.draw_whole)
        self.app.main_window.content = toga.Box(children=[canvas], direction=COLUMN)
        await self.animate_turn(canvas)
        if macos:
            await macos.open_halves(self.app.main_window, canvas, self.on_open)
        else:
            self.on_open()

    async def animate_turn(self, canvas):
        start = time.monotonic()
        while self.turn < 1:
            self.turn = min((time.monotonic() - start) / TURN_SECONDS, 1)
            self.draw_whole(canvas, canvas.layout.content_width, canvas.layout.content_height)
            await asyncio.sleep(1 / 60)
