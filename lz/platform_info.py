"""Sondagem local das capacidades do desktop, sem modificar a sessão."""

import os
import platform
import shutil

from .core import LzError, run

COMMANDS = ("gnome-shell", "plasmashell", "cinnamon", "xfce4-session", "Hyprland",
            "systemctl", "dconf", "gsettings", "xrandr", "gnome-terminal", "gnome-extensions",
            "wpctl", "tesseract", "secret-tool", "codex", "ollama")
DESKTOPS = {"gnome": "gnome-shell", "kde": "plasmashell", "cinnamon": "cinnamon",
            "xfce": "xfce4-session", "hyprland": "Hyprland"}


def backend():
    session = os.environ.get("XDG_SESSION_TYPE", "").lower()
    if session in {"x11", "wayland"}:
        return session
    if session and session not in {"unspecified", "tty"}:
        return "desconhecido"
    if os.environ.get("WAYLAND_DISPLAY"):
        return "wayland"
    return "x11" if os.environ.get("DISPLAY") else "desconhecido"


def dependencies():
    commands = dict.fromkeys((name for name in COMMANDS if shutil.which(name)), True)
    try:
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk
        commands["gtk3"] = Gtk.get_major_version() == 3
    except (ImportError, ValueError):
        pass
    try:
        import psutil
        commands["psutil"] = True
    except ImportError:
        pass
    try:
        import PIL
        commands["pillow"] = True
    except ImportError:
        pass
    return commands


def probe():
    try:
        os_release = platform.freedesktop_os_release()
    except OSError:
        os_release = {}
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "")
    versions = {}
    available = dependencies()
    for name in desktop.lower().split(":"):
        command = DESKTOPS.get(name)
        if command in available:
            try:
                result = run(command, "--version", timeout=2, check=False)
                if result.returncode == 0 and result.stdout.strip():
                    versions[name] = result.stdout.strip().splitlines()[0]
            except LzError:
                pass
    session = backend()
    x11 = session == "x11"
    gtk = bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")) and "gtk3" in available
    schemas = False
    if gtk:
        from gi.repository import Gio
        source = Gio.SettingsSchemaSource.get_default()
        schemas = bool(source and source.lookup("org.gnome.settings-daemon.plugins.media-keys", True))
    return {
        "distribution": {key.lower(): os_release.get(key) for key in ("ID", "VERSION_ID", "PRETTY_NAME")},
        "desktop": desktop or None, "desktop_versions": versions, "session": session,
        "dependencies": available, "capabilities": {
            "gtk": gtk, "gnome_shortcuts": schemas and "gnome" in desktop.lower().split(":"),
            "windows": x11 and gtk, "window_session": x11 and gtk, "capture": x11 and gtk,
            "clipboard_history": x11 and gtk, "corners": x11 and gtk,
            "dropdown": x11 and gtk and "gnome-terminal" in available,
            "circular": x11 and "xrandr" in available,
        },
    }


def install_check(mode):
    report = probe()
    required = {"psutil"}
    if mode == "full":
        required.update({"gtk3", "pillow", "systemctl", "dconf"})
    missing = sorted(required - report["dependencies"].keys())
    if mode == "full":
        if not report["capabilities"]["gnome_shortcuts"]:
            missing.append("sessão do GNOME com atalhos")
        else:
            try:
                run("systemctl", "--user", "show-environment", timeout=3)
            except LzError:
                missing.append("barramento systemd de usuário acessível")
    return {**report, "mode": mode, "missing": missing}
