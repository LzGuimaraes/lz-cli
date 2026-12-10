"""Ações agendadas e cantos da sessão gráfica."""

import os
import subprocess
import time
from datetime import datetime

from .core import BasaltoError, config, launch, read
from .system import PROFILE_STATE, activate_profile, move_downloads, profile_off


CORNER_ACTIONS = {
    "desktop": "Mostrar desktop",
    "overview": "Janelas abertas",
    "terminal": "Terminal flutuante",
    "workspace-next": "Próximo espaço",
    "workspace-previous": "Espaço anterior",
    "notifications": "Notificações",
    "launcher": "Central de comandos",
}
CORNERS = ("top-left", "top-right", "bottom-left", "bottom-right")


def corner_at(x, y, area, size=28, inset=12):
    left, top, width, height = area
    horizontal, vertical = x - left, y - top
    side = ("left" if inset <= horizontal < size else
            "right" if width - size <= horizontal < width - inset else None)
    edge = ("top" if inset <= vertical < size else
            "bottom" if height - size <= vertical < height - inset else None)
    return f"{edge}-{side}" if side and edge else None


def corner_action(name):
    from .cli import executable
    if name in {"terminal", "launcher"}:
        launch([executable(), name])
        return
    from .windows import Desktop
    desktop = Desktop()
    if name == "desktop":
        desktop.screen.toggle_showing_desktop(not desktop.screen.get_showing_desktop())
    elif name in {"workspace-next", "workspace-previous"}:
        workspace = desktop.screen.get_active_workspace()
        direction = desktop.Wnck.MotionDirection.RIGHT if name.endswith("next") else desktop.Wnck.MotionDirection.LEFT
        target = workspace.get_neighbor(direction)
        if target:
            target.activate(0)
    elif name in {"overview", "notifications"}:
        shell_key("Super_L" if name == "overview" else "Super_L+n")


def shell_key(key):
    """Usa XTEST para o atalho do GNOME após um gesto configurado."""
    import ctypes as c
    x11 = c.CDLL("libX11.so.6")
    xtest = c.CDLL("libXtst.so.6")
    x11.XOpenDisplay.argtypes, x11.XOpenDisplay.restype = [c.c_char_p], c.c_void_p
    x11.XStringToKeysym.argtypes, x11.XStringToKeysym.restype = [c.c_char_p], c.c_ulong
    x11.XKeysymToKeycode.argtypes, x11.XKeysymToKeycode.restype = [c.c_void_p, c.c_ulong], c.c_ubyte
    x11.XCloseDisplay.argtypes = [c.c_void_p]
    xtest.XTestFakeKeyEvent.argtypes = [c.c_void_p, c.c_uint, c.c_int, c.c_ulong]
    session = x11.XOpenDisplay(None)
    if not session:
        raise BasaltoError("Atalho disponível apenas na sessão X11.")
    try:
        codes = [x11.XKeysymToKeycode(session, x11.XStringToKeysym(name.encode())) for name in key.split("+")]
        if not all(codes):
            raise BasaltoError("O GNOME não expõe o atalho neste teclado.")
        for code in codes:
            xtest.XTestFakeKeyEvent(session, code, 1, 0)
        for code in reversed(codes):
            xtest.XTestFakeKeyEvent(session, code, 0, 0)
    finally:
        x11.XCloseDisplay(session)


def night_hours(hour, start, end):
    return start <= hour < end if start <= end else hour >= start or hour < end


def serve():
    from .cli import executable
    from .ui_base import GLib
    desktop = None
    if os.environ.get("XDG_SESSION_TYPE") == "x11":
        try:
            from .windows import Desktop
            desktop = Desktop()
        except BasaltoError:
            pass
    preferences = config()
    chosen, began, triggered = None, 0, False
    night_owned = bool(read(PROFILE_STATE, {}).get("scheduled_by_daemon"))

    def reload():
        nonlocal preferences
        try:
            preferences = config()
        except BasaltoError as exc:
            print(str(exc), flush=True)
        return True

    def pointer():
        nonlocal chosen, began, triggered
        selectors = preferences["corners"]
        if not desktop or not any(selectors.get(corner) for corner in CORNERS):
            return True
        x, y = desktop.pointer()
        monitor = desktop.monitor_at(x, y).get_geometry()
        corner = corner_at(x, y, (monitor.x, monitor.y, monitor.width, monitor.height))
        current = (monitor.x, monitor.y, corner) if corner else None
        now = time.monotonic()
        if current != chosen:
            chosen, began, triggered = current, now, False
        if chosen and not triggered and now - began >= .48:
            triggered = True
            command = selectors.get(corner)
            if command in CORNER_ACTIONS:
                try:
                    corner_action(command)
                except BasaltoError as exc:
                    print(str(exc), flush=True)
        return True

    def every_minute():
        nonlocal night_owned
        prefs = preferences
        try:
            from .clipboard import prune_expired
            prune_expired()
            night = prefs["profiles"]["night"]
            schedule = night.get("schedule", [])
            if night.get("scheduled") and len(schedule) == 2:
                desired = night_hours(datetime.now().hour, *(max(0, min(23, int(hour))) for hour in schedule))
                current = read(PROFILE_STATE, {})
                if desired and not current:
                    from .core import write
                    activate_profile("night", launch_apps=False)
                    write(PROFILE_STATE, {**read(PROFILE_STATE, {}), "scheduled_by_daemon": True})
                    night_owned = True
                if not desired and night_owned and current.get("name") == "night":
                    profile_off()
                    night_owned = False
            elif night_owned and read(PROFILE_STATE, {}).get("scheduled_by_daemon"):
                profile_off()
                night_owned = False
            if prefs["features"]["downloads"] and prefs["downloads"].get("automatic"):
                move_downloads()
            if desktop and prefs["session"].get("automatic_snapshot"):
                launch([executable(), "session", "save", "automatica"])
        except (BasaltoError, OSError, ValueError) as exc:
            print(str(exc), flush=True)
        return True

    GLib.timeout_add_seconds(3, reload)
    GLib.timeout_add(100, pointer)
    GLib.timeout_add_seconds(60, every_minute)
    if desktop:
        def window_opened(_, window):
            count = preferences["windows"].get("auto_layout")
            if count not in {2, 3, 4} or not preferences["features"]["windows"]:
                return
            def arrange():
                if window.get_window_type() != desktop.Wnck.WindowType.NORMAL or window.is_skip_tasklist():
                    return False
                if (window.get_class_instance_name() or "").lower().startswith("basalto"):
                    return False
                x, y, width, height = window.get_geometry()
                try:
                    desktop.tile(count, monitor=desktop.monitor_at(x + width // 2, y + height // 2))
                except BasaltoError:
                    pass
                return False
            GLib.timeout_add(400, arrange)
        desktop.screen.connect("window-opened", window_opened)
    if desktop and preferences["session"].get("automatic_restore"):
        def restore():
            launch([executable(), "session", "restore", "automatica"])
            return False
        GLib.timeout_add_seconds(12, restore)
    every_minute()
    GLib.MainLoop().run()
