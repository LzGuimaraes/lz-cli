"""Componentes GTK compartilhados pela central e pelo painel."""

from importlib.resources import files
from threading import Thread

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango

from .core import BasaltoError


def attach_style():
    ready, _ = Gtk.init_check()
    if not ready:
        raise BasaltoError("Abra a interface a partir da sessão gráfica.")
    provider = Gtk.CssProvider()
    provider.load_from_data(files("basalto").joinpath("style.css").read_bytes())
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                             Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def label(text="", css=None, wrap=False):
    result = Gtk.Label(label=text, xalign=0, wrap=wrap)
    if wrap:
        result.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    else:
        result.set_ellipsize(Pango.EllipsizeMode.END)
    if css:
        result.get_style_context().add_class(css)
    return result


def vertical(spacing=12, margin=0):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing, margin=margin)


def message(parent, title, detail=None, question=False):
    dialog = Gtk.MessageDialog(transient_for=parent, modal=True,
                               message_type=Gtk.MessageType.QUESTION if question else Gtk.MessageType.INFO,
                               buttons=Gtk.ButtonsType.YES_NO if question else Gtk.ButtonsType.CLOSE,
                               text=title)
    if detail:
        dialog.format_secondary_text(str(detail))
    if question:
        dialog.set_default_response(Gtk.ResponseType.NO)
    result = dialog.run()
    dialog.destroy()
    return result


def error(parent, exc):
    message(parent, "Não foi possível concluir", str(exc))


def confirm(parent, title, detail=None):
    return message(parent, title, detail, question=True) == Gtk.ResponseType.YES


def guard(parent, fn):
    try:
        return fn()
    except (BasaltoError, OSError, ValueError, GLib.Error) as exc:
        error(parent, exc)
    return None


def action(title, fn, owner=None, suggested=False):
    button = Gtk.Button(label=title)
    if suggested:
        button.get_style_context().add_class("suggested-action")
    button.connect("clicked", lambda *_: guard(owner, fn))
    return button


def in_background(owner, fn, done):
    def work():
        try:
            result = fn()
        except Exception as exc:
            GLib.idle_add(error, owner, exc)
        else:
            GLib.idle_add(done, result)
    Thread(target=work, daemon=True).start()


def textview(content="", editable=False):
    view = Gtk.TextView(editable=editable, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                       monospace=True, left_margin=10, right_margin=10,
                       top_margin=8, bottom_margin=8, cursor_visible=editable)
    view.get_buffer().set_text(content)
    scrolled = Gtk.ScrolledWindow()
    scrolled.add(view)
    return scrolled, view.get_buffer()


def prompt(parent, title, default=""):
    dialog = Gtk.Dialog(title=title, transient_for=parent, modal=True)
    dialog.add_button("Cancelar", Gtk.ResponseType.CANCEL)
    dialog.add_button("Confirmar", Gtk.ResponseType.OK)
    entry = Gtk.Entry(text=default, activates_default=True, margin=12)
    dialog.get_content_area().add(entry)
    dialog.set_default_response(Gtk.ResponseType.OK)
    dialog.show_all()
    result = entry.get_text() if dialog.run() == Gtk.ResponseType.OK else None
    dialog.destroy()
    return result
