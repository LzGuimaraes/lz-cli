"""Captura de região em X11, anotações e OCR local opcional."""

import io
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from .core import BasaltoError, DATA, config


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
    if not approved:
        raise BasaltoError("Confirme o envio do texto ao provedor configurado.")
    argv = config()["provider"].get("translation")
    if not isinstance(argv, list) or not argv or not all(isinstance(item, str) for item in argv):
        raise BasaltoError("Configure provider.translation com o comando do tradutor local ou remoto.")
    try:
        result = subprocess.run(argv, input=text, capture_output=True, text=True, timeout=45, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise BasaltoError("O provedor configurado não respondeu.") from exc
    return result.stdout.strip()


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
    drawing = Gtk.DrawingArea()
    drawing.set_size_request(geom.width, geom.height)
    drawing.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                       Gdk.EventMask.POINTER_MOTION_MASK)
    window.add(drawing)
    point = []
    accepted = False

    def draw(_widget, cr):
        Gdk.cairo_set_source_pixbuf(cr, image, 0, 0)
        cr.paint()
        cr.set_source_rgba(0, 0, 0, .48)
        cr.rectangle(0, 0, geom.width, geom.height)
        if len(point) == 2:
            x1, y1, x2, y2 = rectangle(point)
            cr.rectangle(x1, y1, x2 - x1, y2 - y1)
            import cairo
            cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
        cr.fill()
        if len(point) == 2:
            cr.set_source_rgb(.47, .83, .81)
            cr.set_line_width(2)
            cr.rectangle(x1, y1, x2 - x1, y2 - y1)
            cr.stroke()

    def pressed(widget, event):
        if event.button == 1:
            point[:] = [(event.x, event.y), (event.x, event.y)]
            widget.queue_draw()

    def motion(widget, event):
        if len(point) == 2:
            point[1] = (event.x, event.y)
            widget.queue_draw()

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
            return
        cropped = image.new_subpixbuf(x1, y1, x2 - x1, y2 - y1)
        saved, encoded = cropped.save_to_bufferv("png", [], [])
        if saved:
            accepted = True
            window.hide()
            show_image(Image.open(io.BytesIO(encoded)).convert("RGB"))
            window.destroy()

    drawing.connect("draw", draw)
    drawing.connect("button-press-event", pressed)
    drawing.connect("motion-notify-event", motion)
    drawing.connect("button-release-event", released)
    window.connect("key-press-event", lambda _, event: window.destroy() if event.keyval == Gdk.KEY_Escape else False)
    window.connect("destroy", lambda *_: Gtk.main_quit() if not accepted else None)
    window.show_all()
    if window.get_window():
        window.get_window().set_cursor(Gdk.Cursor.new_from_name(display, "crosshair"))
    return window


def rectangle(points):
    (x1, y1), (x2, y2) = points
    return int(min(x1, x2)), int(min(y1, y2)), int(max(x1, x2)), int(max(y1, y2))


def show_image(image):
    from PIL import ImageDraw
    from .clipboard import clipboard_object
    from .ui_base import Gdk, GdkPixbuf, Gtk, action, in_background, label
    window = Gtk.Window(title="Captura Basalto")
    window.set_default_size(min(900, image.width + 30), min(700, image.height + 115))
    window.get_style_context().add_class("basalto")
    area = Gtk.DrawingArea()
    area.set_size_request(image.width, image.height)
    area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                    Gdk.EventMask.POINTER_MOTION_MASK)
    scrolled = Gtk.ScrolledWindow()
    scrolled.add(area)
    note = label("Arraste sobre a imagem para anotar.")
    controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, margin=12)
    painted = image.copy()
    last = None

    def pixbuf():
        stream = io.BytesIO()
        painted.save(stream, "PNG")
        loader = GdkPixbuf.PixbufLoader.new_with_type("png")
        loader.write(stream.getvalue())
        loader.close()
        return loader.get_pixbuf()

    current = pixbuf()

    def draw(_widget, ctx):
        Gdk.cairo_set_source_pixbuf(ctx, current, 0, 0)
        ctx.paint()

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
            widget.queue_draw()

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
        area.queue_draw()

    area.connect("draw", draw)
    for name in ("button-press-event", "button-release-event", "motion-notify-event"):
        area.connect(name, mark)
    for title, fn in (("Copiar imagem", copy_image), ("Extrair texto", read_text), ("Limpar anotações", undo)):
        controls.pack_start(action(title, fn, window), False, False, 0)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    box.pack_start(controls, False, False, 0)
    box.pack_start(scrolled, True, True, 0)
    box.pack_start(note, False, False, 6)
    window.add(box)
    window.connect("destroy", lambda *_: Gtk.main_quit())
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
        if not config()["provider"].get("translation"):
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
