"""Integración con macOS para lo que Toga no ofrece todavía."""

import asyncio
import time
from ctypes import c_bool, c_ulong
from pathlib import Path

from rubicon.objc import Block, NSMakeRect, ObjCClass, ObjCInstance
from rubicon.objc.runtime import (
    SEL,
    add_method,
    load_library,
    objc_id,
    send_message,
)
from toga_cocoa.colors import native_color
from toga_cocoa.libs import NSColor
from toga_cocoa.window import TogaWindow

NSURL = ObjCClass("NSURL")
NSMutableAttributedString = ObjCClass("NSMutableAttributedString")

load_library("LocalAuthentication")
LAContext = ObjCClass("LAContext")
NSView = ObjCClass("NSView")

POLICY_BIOMETRICS = 1
POLICY_BIOMETRICS_OR_PASSWORD = 2
OPEN_SECONDS = 1.1

FILE_URL_TYPE = "public.file-url"
DRAG_NONE = 0
DRAG_COPY = 1


def _pasteboard(sender):
    # El objeto que envía macOS es de una clase privada: se le manda el mensaje
    # directamente, sin depender de cómo declare sus propiedades.
    return ObjCInstance(
        send_message(sender, "draggingPasteboard", restype=objc_id, argtypes=[])
    )


def enable_file_drop(window, on_drop, on_hover):
    """Permite soltar ficheros y carpetas en cualquier punto de la ventana.

    ``on_drop`` recibe la lista de rutas y ``on_hover`` si hay ficheros encima.
    """

    def updated(_self, _cmd, sender):
        has_files = _pasteboard(sender).availableTypeFromArray([FILE_URL_TYPE])
        return DRAG_COPY if has_files else DRAG_NONE

    def entered(_self, _cmd, sender):
        operation = updated(_self, _cmd, sender)
        on_hover(operation != DRAG_NONE)
        return operation

    def prepare(_self, _cmd, _sender):
        return True

    def exited(_self, _cmd, _sender):
        on_hover(False)

    def perform(_self, _cmd, sender):
        on_hover(False)
        pasteboard = _pasteboard(sender)
        urls = pasteboard.readObjectsForClasses([NSURL], options=None) or []
        paths = [Path(str(url.path)) for url in urls if url.isFileURL()]
        if paths:
            on_drop(paths)
        return bool(paths)

    # NSWindow recibe los mensajes de arrastre que ninguna vista atiende.
    for selector, method, result in (
        ("draggingEntered:", entered, c_ulong),
        ("draggingUpdated:", updated, c_ulong),
        ("draggingExited:", exited, None),
        ("prepareForDragOperation:", prepare, c_bool),
        ("performDragOperation:", perform, c_bool),
    ):
        add_method(
            TogaWindow, selector, method, [result, objc_id, SEL, objc_id], replace=True
        )
    window._impl.native.registerForDraggedTypes([FILE_URL_TYPE])


def allow_folders(dialog):
    """Hace que un OpenFileDialog acepte también carpetas."""
    dialog._impl.native.canChooseDirectories = True


def style_button(button, background):
    """Pinta un botón de un color fijo con el texto en blanco.

    Toga ignora ``color`` en macOS, y el sistema solo aplica el color de fondo de
    un botón cuando su ventana está activa. Por eso se dibuja sin borde nativo y
    con el color en la capa.
    """
    native = button._impl.native
    native.setBordered(False)
    native.setWantsLayer(True)
    native.layer.backgroundColor = native_color(background).CGColor
    native.layer.cornerRadius = 6
    title = NSMutableAttributedString.alloc().initWithAttributedString(
        native.attributedTitle
    )
    title.addAttribute(
        "NSColor", value=NSColor.whiteColor, range=(0, len(str(title.string)))
    )
    native.attributedTitle = title


def biometrics_available():
    """Indica si hay lector de huella y alguna huella registrada en el Mac."""
    context = LAContext.alloc().init()
    return bool(context.canEvaluatePolicy(POLICY_BIOMETRICS, error=None))


class BiometricPrompt:
    """Ventana del sistema que pide la huella. macOS solo devuelve sí o no."""

    def __init__(self):
        self.context = LAContext.alloc().init()

    async def ask(self, reason, allow_password=False):
        """``allow_password`` admite también la contraseña de la sesión del Mac."""
        loop = asyncio.get_running_loop()
        answer = loop.create_future()

        def finish(success):
            if not answer.done():
                answer.set_result(success)

        def reply(success, _error):
            # macOS responde desde otro hilo.
            loop.call_soon_threadsafe(finish, bool(success))

        policy = POLICY_BIOMETRICS
        if allow_password:
            policy = POLICY_BIOMETRICS_OR_PASSWORD
        else:
            self.context.localizedFallbackTitle = ""  # quita "Usar contraseña…"
        # La variable mantiene vivo el bloque hasta que llega la respuesta.
        block = Block(reply, None, c_bool, objc_id)
        self.context.evaluatePolicy(policy, localizedReason=reason, reply=block)
        return await answer

    def cancel(self):
        self.context.invalidate()


async def open_halves(window, canvas, show_content):
    """Separa en dos mitades lo dibujado en ``canvas`` y descubre el contenido nuevo.

    ``show_content`` cambia el contenido de la ventana; las dos mitades se colocan
    encima en ese mismo instante y se deslizan hacia los lados.
    """
    image = canvas.as_image()._impl.native
    show_content()
    area = window._impl.container.native
    width, height = area.bounds.size.width, area.bounds.size.height
    half = width / 2
    views = []
    for side in (0, 1):
        view = NSView.alloc().initWithFrame(NSMakeRect(side * half, 0, half, height))
        view.setWantsLayer(True)
        view.layer.contents = image
        view.layer.contentsRect = NSMakeRect(side / 2, 0, 0.5, 1)
        area.addSubview(view)
        views.append(view)
    try:
        start, moved = time.monotonic(), 0
        while moved < 1:
            await asyncio.sleep(1 / 60)
            moved = min((time.monotonic() - start) / OPEN_SECONDS, 1)
            offset = half * moved * moved * (3 - 2 * moved)  # arranca y frena suave
            views[0].frame = NSMakeRect(-offset, 0, half, height)
            views[1].frame = NSMakeRect(half + offset, 0, half, height)
    finally:
        for view in views:
            view.removeFromSuperview()
