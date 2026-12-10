"""Captura de região em X11, anotações e OCR local opcional."""

import io
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from .core import BasaltoError, DATA
from . import providers


OCR_HOME = DATA / "basalto/ocr"


def ocr_command():
    native = shutil.which("tesseract")
    if native:
        return [native], None
    local = OCR_HOME / "usr/bin/tesseract"
    if local.is_file() and os.access(local, os.X_OK):
        root = OCR_HOME / "usr"
        env = {
            **os.environ,
            "LD_LIBRARY_PATH": str(root / "lib/x86_64-linux-gnu"),
            "TESSDATA_PREFIX": str(root / "share/tesseract-ocr/5/tessdata"),
        }
        return [str(local)], env
    raise BasaltoError("O motor local Tesseract ainda não está disponível. Consulte INSTALL.md.")


def ocr(image):
    argv, env = ocr_command()
    try:
        languages = subprocess.run([*argv, "--list-langs"], env=env, capture_output=True,
                                   timeout=4, text=True, check=True).stdout.splitlines()
        selected = "+".join(lang for lang in ("por", "eng") if lang in languages)
        if not selected:
            raise BasaltoError("O OCR precisa dos modelos locais por ou eng.")
        with TemporaryDirectory(prefix="basalto-ocr-") as directory:
            path = Path(directory) / "recorte.png"
            image.save(path)
            return subprocess.run([*argv, str(path), "stdout", "-l", selected],
                                  env=env, capture_output=True, timeout=35,
                                  text=True, check=True).stdout.strip()
    except (subprocess.SubprocessError, OSError) as exc:
        raise BasaltoError("Não foi possível ler a região com o Tesseract.") from exc


def translate_explicitly(text, approved=False):
    return providers.request("translation", text, approved=approved)


def capture():
    if os.environ.get("XDG_SESSION_TYPE") != "x11":
        raise BasaltoError("A ferramenta nativa do GNOME abre com Print. O recorte Basalto está disponível em X11.")
    from .ui_base import Gdk, Gtk, attach_style
    from PIL import Image
    attach_style()
    display = Gdk.Display.get_default()
    pointer = display.get_default_seat().get_pointer()
    _, x, y = pointer.get_position()
    monitor = display.get_monitor_at_point(x, y)
    geom = monitor.get_geometry()
    root = Gdk.get_default_root_window()
    image = Gdk.pixbuf_get_from_window(root, geom.x, geom.y, geom.width, geom.height)
    if not image:
        raise BasaltoError("Não foi possível capturar o monitor.")
    window = Gtk.Window(title="Selecionar região")
    window.set_decorated(False)
    window.move(geom.x, geom.y)
    window.resize(geom.width, geom.height)
    window.set_keep_above(True)
    drawing = Gtk.EventBox(visible_window=False, above_child=True)
    drawing.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                       Gdk.EventMask.POINTER_MOTION_MASK)
    surface = Gtk.Fixed()
    surface.set_size_request(geom.width, geom.height)
    surface.put(Gtk.Image.new_from_pixbuf(image), 0, 0)
    drawing.add(surface)
    window.add(drawing)
    point = []
    accepted = False

    shades = []
    for _ in range(4):
        shade = Gtk.EventBox()
        shade.get_style_context().add_class("basalto-shade")
        surface.put(shade, 0, 0)
        shades.append(shade)
    border = Gtk.EventBox(visible_window=True)
    border.get_style_context().add_class("basalto-selection")
    surface.put(border, 0, 0)

    def place(widget, x, y, width, height):
        if width <= 0 or height <= 0:
            widget.hide()
            return
        surface.move(widget, x, y)
        widget.set_size_request(width, height)
        widget.show()

    def update_geometry():
        if len(point) == 2:
            x1, y1, x2, y2 = rectangle(point)
            x1, x2 = max(0, x1), min(geom.width, x2)
            y1, y2 = max(0, y1), min(geom.height, y2)
        else:
            x1 = x2 = y1 = y2 = 0
        for shade, area in zip(shades, (
            (0, 0, geom.width, y1), (0, y2, geom.width, geom.height - y2),
            (0, y1, x1, y2 - y1), (x2, y1, geom.width - x2, y2 - y1),
        )):
            place(shade, *area)
        place(border, x1, y1, x2 - x1, y2 - y1)

    def pressed(widget, event):
        if event.button == 1:
            point[:] = [(event.x, event.y), (event.x, event.y)]
            update_geometry()

    def motion(widget, event):
        if len(point) == 2:
            point[1] = (event.x, event.y)
            update_geometry()

    def released(widget, event):
        nonlocal accepted
        if event.button != 1 or len(point) != 2:
            return
        point[1] = (event.x, event.y)
        x1, y1, x2, y2 = rectangle(point)
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(geom.width, x2), min(geom.height, y2)
        if x2 - x1 < 4 or y2 - y1 < 4:
            point.clear()
            update_geometry()
            return
        cropped = image.new_subpixbuf(x1, y1, x2 - x1, y2 - y1)
        saved, encoded = cropped.save_to_bufferv("png", [], [])
        if saved:
            accepted = True
            window.hide()
            show_image(Image.open(io.BytesIO(encoded)).convert("RGB"))
            window.destroy()

    drawing.connect("button-press-event", pressed)
    drawing.connect("motion-notify-event", motion)
    drawing.connect("button-release-event", released)
    window.connect("key-press-event", lambda _, event: window.destroy() if event.keyval == Gdk.KEY_Escape else False)
    window.connect("destroy", lambda *_: Gtk.main_quit() if not accepted and Gtk.main_level() else None)
    window.show_all()
    update_geometry()
    if window.get_window():
        window.get_window().set_cursor(Gdk.Cursor.new_from_name(display, "crosshair"))
    return window


def rectangle(points):
    (x1, y1), (x2, y2) = points
    return int(min(x1, x2)), int(min(y1, y2)), int(max(x1, x2)), int(max(y1, y2))


def show_image(image):
    from PIL import ImageDraw
    from .clipboard import clipboard_object
    from .ui_base import Gdk, GdkPixbuf, GLib, Gtk, action, in_background, label
    window = Gtk.Window(title="Captura Basalto")
    window.set_default_size(min(900, image.width + 30), min(700, image.height + 115))
    window.get_style_context().add_class("basalto")
    area = Gtk.EventBox(visible_window=False, above_child=True)
    area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                    Gdk.EventMask.POINTER_MOTION_MASK)
    scrolled = Gtk.ScrolledWindow()
    scrolled.add(area)
    note = label("Arraste sobre a imagem para anotar.")
    controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, margin=12)
    painted = image.copy()
    last = None

    def pixbuf():
        return GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(painted.tobytes()),
                                              GdkPixbuf.Colorspace.RGB, False, 8,
                                              painted.width, painted.height, painted.width * 3)

    current = pixbuf()
    canvas = Gtk.Image.new_from_pixbuf(current)
    area.add(canvas)

    def mark(widget, event):
        nonlocal last, current
        if event.type == Gdk.EventType.BUTTON_RELEASE:
            last = None
        elif event.type == Gdk.EventType.BUTTON_PRESS:
            if event.button == 1:
                last = (event.x, event.y)
        elif last is not None:
            ImageDraw.Draw(painted).line((last, (event.x, event.y)), fill="#66dfd5", width=4)
            last = (event.x, event.y)
            current = pixbuf()
            canvas.set_from_pixbuf(current)

    def copy_image():
        clip = clipboard_object()
        clip.set_image(current)
        clip.store()
        note.set_text("Imagem copiada.")

    def read_text():
        note.set_text("Extraindo texto localmente…")
        finished = lambda result: show_text(window, result)
        in_background(window, lambda: ocr(painted.copy()), finished)

    def undo():
        nonlocal painted, current
        painted = image.copy()
        current = pixbuf()
        canvas.set_from_pixbuf(current)

    for name in ("button-press-event", "button-release-event", "motion-notify-event"):
        area.connect(name, mark)
    for title, fn in (("Copiar imagem", copy_image), ("Extrair texto", read_text), ("Limpar anotações", undo)):
        controls.pack_start(action(title, fn, window), False, False, 0)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    box.pack_start(controls, False, False, 0)
    box.pack_start(scrolled, True, True, 0)
    box.pack_start(note, False, False, 6)
    window.add(box)
    window.connect("destroy", lambda *_: Gtk.main_quit() if Gtk.main_level() else None)
    window.show_all()


def show_text(parent, value):
    from .clipboard import copy_text
    from .ui_base import Gtk, action, confirm, in_background
    dialog = Gtk.Dialog(title="Texto extraído", transient_for=parent, modal=True)
    dialog.set_default_size(550, 330)
    dialog.add_button("Fechar", Gtk.ResponseType.CLOSE)
    box = dialog.get_content_area()
    view = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, monospace=True)
    view.get_buffer().set_text(value)
    scroll = Gtk.ScrolledWindow()
    scroll.add(view)
    box.pack_start(scroll, True, True, 8)
    def content():
        buffer = view.get_buffer()
        return buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), True)
    def translate():
        if not providers.configured("translation"):
            raise BasaltoError("Configure provider.translation antes de traduzir.")
        if confirm(dialog, "Enviar este texto ao provedor de tradução configurado?"):
            source = content()
            in_background(dialog, lambda: translate_explicitly(source, True),
                          lambda reply: view.get_buffer().set_text(reply))
    buttons = Gtk.Box(spacing=8, margin=8)
    buttons.pack_start(action("Copiar texto", lambda: copy_text(content()), dialog), False, False, 0)
    buttons.pack_start(action("Traduzir…", translate, dialog), False, False, 0)
    box.pack_start(buttons, False, False, 0)
    dialog.show_all()
    dialog.run()
    dialog.destroy()
