"""Integración con macOS para lo que Toga no ofrece todavía."""

from ctypes import c_bool, c_ulong
from pathlib import Path

from rubicon.objc import ObjCClass, ObjCInstance
from rubicon.objc.runtime import SEL, add_method, objc_id, send_message
from toga_cocoa.colors import native_color
from toga_cocoa.libs import NSColor
from toga_cocoa.window import TogaWindow

NSURL = ObjCClass("NSURL")
NSMutableAttributedString = ObjCClass("NSMutableAttributedString")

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
