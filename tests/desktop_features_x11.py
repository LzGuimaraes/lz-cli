"""Teste com seleção de clipboard isolada e janela de terminal dedicada."""

import os
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from basalto import clipboard
from basalto.cli import executable
from basalto.core import run, write
from basalto.ui_base import GdkPixbuf, Gtk, attach_style
from basalto.windows import DROPDOWN_ROLE, Desktop
from basalto.daemon import shell_key
from basalto import system
from basalto.core import read


def until(callback, seconds=4):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        result = callback()
        if result:
            return result
        time.sleep(.05)
    return None


def clipboard_check():
    with TemporaryDirectory(prefix="basalto-clipboard-teste-") as directory:
        root = Path(directory)
        write(root / "config/basalto/config.json", {"clipboard": {"enabled": True}})
        environment = {**os.environ, "XDG_STATE_HOME": str(root / "state"),
                       "XDG_CONFIG_HOME": str(root / "config")}
        selection = f"BASALTO_CLIPBOARD_TEST_{os.getpid()}"
        owner = clipboard.clipboard_object(selection)
        watcher = subprocess.Popen(["/usr/bin/python3", "-c",
                                    "from basalto.clipboard import watch; import sys; watch(sys.argv[1])",
                                    selection], env=environment)
        old_state = clipboard.STATE
        try:
            time.sleep(.35)
            assert watcher.poll() is None
            clipboard.STATE = root / "state/basalto"
            owner.set_text("Basalto: texto de integração", -1)
            assert until(lambda: clipboard.search("texto de integração")), "texto não capturado"
            owner.clear()
            owner.set_text("password: fixture-nao-real", -1)
            until(lambda: False, .35)
            assert not clipboard.search("fixture-nao-real"), "segredo capturado"
            owner.clear()
            image = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 32, 24)
            image.fill(0x66D4C9FF)
            owner.set_image(image)
            assert until(lambda: any(row["kind"] == "image" for row in clipboard.search())), "imagem não capturada"
        finally:
            clipboard.STATE = old_state
            owner.clear()
            watcher.terminate()
            watcher.wait(timeout=3)
    print("Clipboard X11 isolado: captura de texto e imagem, proteção de segredo e busca OK.")


def terminal_check():
    desktop = Desktop()
    def lookup():
        desktop.screen.force_update()
        return next((window for window in desktop.screen.get_windows()
                     if "terminal" in (window.get_class_group_name() or "").lower()
                     and desktop.role(window) == DROPDOWN_ROLE), None)
    if lookup() is not None:
        print("Terminal de uso já aberto. O teste descartável não o altera.")
        return
    shell_key("F12")
    new = until(lookup)
    assert new is not None, "terminal flutuante não abriu"
    try:
        new.activate(desktop.timestamp())
        assert until(lambda: desktop.screen.get_active_window() == new), "terminal não ganhou foco"
        run(executable(), "terminal")
        assert until(new.is_minimized), "terminal não minimizou"
        run(executable(), "terminal")
        assert until(lambda: not new.is_minimized()), "terminal não voltou"
        assert lookup().get_xid() == new.get_xid(), "o terminal abriu nova sessão"
    finally:
        new.close(desktop.timestamp())
    print("Terminal flutuante: mesma janela ao ocultar e voltar, sessão preservada.")


def launcher_check():
    desktop = Desktop()
    def lookup():
        desktop.screen.force_update()
        return next((window for window in desktop.screen.get_windows()
                     if window.get_name() == "Central de comandos Basalto"), None)
    if lookup():
        print("Central de uso já aberta. O teste descartável não a altera.")
        return
    shell_key("Alt_L+space")
    window = until(lookup)
    assert window is not None, "Alt+Espaço não abriu a central"
    window.close(desktop.timestamp())
    print("Alt+Espaço: central aberta pelo atalho real do GNOME.")


def shortcut_toggle_check():
    from gi.repository import Gio
    settings = Gio.Settings.new("org.gnome.settings-daemon.plugins.media-keys")
    binding = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/basalto-terminal/"
    if binding not in settings.get_strv("custom-keybindings"):
        return
    try:
        run(executable(), "disable", "terminal")
        assert binding not in settings.get_strv("custom-keybindings")
    finally:
        run(executable(), "enable", "terminal")
    assert binding in settings.get_strv("custom-keybindings")
    print("Desativação individual devolve F12 aos aplicativos e permite reativá-lo.")


def profile_check():
    if read(system.PROFILE_STATE, {}):
        return
    from gi.repository import Gio
    notifications = Gio.Settings.new(system.NOTIFY_SCHEMA)
    initial = notifications.get_boolean("show-banners")
    try:
        system.activate_profile("study", launch_apps=False)
        assert not notifications.get_boolean("show-banners")
    finally:
        assert system.profile_off() == []
    assert notifications.get_boolean("show-banners") == initial
    print("Perfil de estudo aplica e restaura notificações da sessão.")


if __name__ == "__main__":
    attach_style()
    clipboard_check()
    launcher_check()
    terminal_check()
    shortcut_toggle_check()
    profile_check()
