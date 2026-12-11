"""Gerenciamento de janelas pela interface EWMH do GNOME no X11."""

import re
import time
from pathlib import Path

from .backends import x11
from .core import LzError, STATE, audit, config, launch, read, run, write


DROPDOWN_ROLE = "lz-dropdown"
DROPDOWN_PROFILE = "f099db03-a944-44ad-8d59-c6b40441f901"


def geometry_for(region, area):
    if not isinstance(region, (list, tuple)) or len(region) != 4:
        raise LzError("Uma região requer x, y, largura e altura.")
    try:
        x, y, width, height = (float(value) for value in region)
    except (TypeError, ValueError) as exc:
        raise LzError("Use coordenadas numéricas para a região.") from exc
    if not (0 <= x < 1 and 0 <= y < 1 and 0 < width <= 1 - x + 1e-9 and 0 < height <= 1 - y + 1e-9):
        raise LzError("As regiões precisam caber no monitor.")
    left, top, sw, sh = area
    gap = min(8, round(width * sw / 20), round(height * sh / 20))
    return (left + round(x * sw) + gap, top + round(y * sh) + gap,
            round((x + width) * sw) - round(x * sw) - 2 * gap,
            round((y + height) * sh) - round(y * sh) - 2 * gap)


def restored_geometry(geometry, previous, area):
    x, y, width, height = geometry
    old_x, old_y, old_width, old_height = previous
    left, top, sw, sh = area
    if old_width > 0 and old_height > 0:
        x = left + round((x - old_x) * sw / old_width)
        y = top + round((y - old_y) * sh / old_height)
        width = round(width * sw / old_width)
        height = round(height * sh / old_height)
    width, height = min(max(40, width), sw), min(max(40, height), sh)
    return max(left, min(x, left + sw - width)), max(top, min(y, top + sh - height)), width, height


class Desktop:
    def __init__(self):
        if not x11():
            raise LzError("O controle global de janelas do Lz requer uma sessão GNOME X11.")
        import gi
        gi.require_version("Gtk", "3.0")
        gi.require_version("Gdk", "3.0")
        gi.require_version("Wnck", "3.0")
        gi.require_version("GdkX11", "3.0")
        from gi.repository import Gdk, GdkX11, Gio, Gtk, Wnck
        if not Gtk.init_check()[0]:
            raise LzError("Sessão gráfica indisponível.")
        self.Gdk, self.GdkX11, self.Gio, self.Wnck = Gdk, GdkX11, Gio, Wnck
        self.screen = Wnck.Screen.get_default()
        self.screen.force_update()
        self.display = Gdk.Display.get_default()

    def monitor_at(self, x, y):
        return self.display.get_monitor_at_point(x, y)

    def pointer(self):
        pointer = self.display.get_default_seat().get_pointer()
        _, x, y = pointer.get_position()
        return x, y

    def timestamp(self):
        return self.GdkX11.x11_get_server_time(self.Gdk.get_default_root_window())

    def area(self, monitor=None):
        if monitor is None:
            monitor = self.monitor_at(*self.pointer())
        area = monitor.get_workarea()
        return area.x, area.y, area.width, area.height

    def monitors(self):
        screens = [self.display.get_monitor(index) for index in range(self.display.get_n_monitors())]
        return sorted(screens, key=lambda screen: self.area(screen)[:2])

    def active(self, xid=None):
        window = self.Wnck.Window.get(int(xid)) if xid else self.screen.get_active_window()
        if window is None or window.get_window_type() != self.Wnck.WindowType.NORMAL:
            raise LzError("Selecione primeiro uma janela normal.")
        return window

    def role(self, window):
        result = run("xprop", "-id", str(window.get_xid()), "WM_WINDOW_ROLE", timeout=2, check=False)
        match = re.search(r'= "([^"]+)"', result.stdout)
        return match.group(1) if match else ""

    def arrangeable(self, include_inactive=False):
        workspace = self.screen.get_active_workspace()
        return [
            window for window in reversed(self.screen.get_windows_stacked())
            if window.get_window_type() == self.Wnck.WindowType.NORMAL
            and not window.is_skip_tasklist()
            and (include_inactive or (not window.is_minimized() and not window.is_fullscreen()
                                     and workspace is not None and window.is_on_workspace(workspace)))
            and (window.get_class_instance_name() or "").lower() != "lz-control"
        ]

    def set_geometry(self, window, coords):
        _, _, width, height = coords
        if width < 40 or height < 40:
            raise LzError("Região pequena demais para posicionar a janela.")
        if window.is_fullscreen():
            window.set_fullscreen(False)
        if window.is_maximized():
            window.unmaximize()
            self.screen.force_update()
        mask = (self.Wnck.WindowMoveResizeMask.X | self.Wnck.WindowMoveResizeMask.Y |
                self.Wnck.WindowMoveResizeMask.WIDTH | self.Wnck.WindowMoveResizeMask.HEIGHT)
        window.set_geometry(self.Wnck.WindowGravity.CURRENT, mask, *coords)
        self.display.flush()

    def tile(self, count, region=None, xid=None, monitor=None):
        regions = config()["window_regions"].get(str(count))
        if not isinstance(regions, list) or len(regions) != count:
            raise LzError(f"Configure {count} regiões para este layout.")
        area = self.area(monitor)
        geometry = [geometry_for(item, area) for item in regions]
        if region is not None:
            if not 1 <= region <= count:
                raise LzError("Região fora do layout.")
            self.set_geometry(self.active(xid), geometry[region - 1])
            return 1
        windows = self.arrangeable()
        if not windows:
            raise LzError("Nenhuma janela disponível neste espaço de trabalho.")
        x, y, sw, sh = area
        candidates = []
        for window in windows:
            wx, wy, ww, wh = window.get_geometry()
            if x <= wx + ww / 2 < x + sw and y <= wy + wh / 2 < y + sh:
                candidates.append(window)
        if not candidates:
            raise LzError("Nenhuma janela no monitor do ponteiro.")
        for window, coords in zip(candidates, geometry):
            self.set_geometry(window, coords)
        return min(count, len(candidates))

    def center(self, xid=None):
        window = self.active(xid)
        x, y, total_width, total_height = self.area()
        _, _, width, height = window.get_geometry()
        width, height = min(total_width, width), min(total_height, height)
        self.set_geometry(window, (x + (total_width - width) // 2, y + (total_height - height) // 2,
                                   width, height))

    def move_monitor(self, direction, xid=None):
        monitors = self.monitors()
        if len(monitors) < 2:
            raise LzError("Há somente um monitor disponível.")
        window = self.active(xid)
        x, y, width, height = window.get_geometry()
        current = self.monitor_at(x + width // 2, y + height // 2)
        original = self.area(current)
        index = next(i for i, monitor in enumerate(monitors) if self.area(monitor) == original)
        area = self.area(monitors[(index + direction) % len(monitors)])
        old_x, old_y, old_width, old_height = original
        new_x, new_y, new_width, new_height = area
        width = min(width, new_width)
        height = min(height, new_height)
        offset_x = min(new_width - width, max(0, round((x - old_x) * new_width / old_width)))
        offset_y = min(new_height - height, max(0, round((y - old_y) * new_height / old_height)))
        was_maximized = window.is_maximized()
        self.set_geometry(window, (new_x + offset_x, new_y + offset_y, width, height))
        if was_maximized:
            window.maximize()

    def above(self, xid=None):
        window = self.active(xid)
        if window.is_above():
            window.unmake_above()
        else:
            window.make_above()

    def pip(self, corner="bottom-right", xid=None):
        if corner not in {"bottom-right", "bottom-left", "top-right", "top-left"}:
            raise LzError("Canto inválido.")
        window = self.active(xid)
        file = STATE / "janelas-flutuantes.json"
        saved = read(file, {})
        key = str(window.get_xid())
        name = window.get_class_group_name()
        if key in saved and saved[key]["class"] == name and saved[key]["pid"] == window.get_pid():
            initial = saved.pop(key)
            self.set_geometry(window, initial["geometry"])
            if not initial["above"]:
                window.unmake_above()
            if initial["maximized"]:
                window.maximize()
            if initial["fullscreen"]:
                window.set_fullscreen(True)
        else:
            x, y, total_width, total_height = self.area()
            width, height = max(240, total_width // 3), max(150, total_height // 3)
            saved[key] = {
                "geometry": list(window.get_geometry()), "class": name, "pid": window.get_pid(),
                "above": window.is_above(), "maximized": window.is_maximized(), "fullscreen": window.is_fullscreen(),
            }
            self.set_geometry(window, (
                x + (total_width - width - 16 if corner.endswith("right") else 16),
                y + (total_height - height - 16 if corner.startswith("bottom") else 16), width, height,
            ))
            window.make_above()
        write(file, saved)

    def session_save(self, name="sessao"):
        path = layout_file(name)
        apps = app_map(self.Gio)
        profiles = []
        for window in self.arrangeable(include_inactive=True):
            key = (window.get_class_group_name() or "").lower()
            app = apps.get(key) or apps.get((window.get_class_instance_name() or "").lower())
            if not app or self.role(window) == DROPDOWN_ROLE:
                continue
            x, y, width, height = window.get_geometry()
            monitor = self.monitor_at(x + width // 2, y + height // 2)
            workspace = window.get_workspace()
            profiles.append({"app": app, "class": key, "geometry": [x, y, width, height],
                             "monitor": list(self.area(monitor)), "maximized": window.is_maximized(),
                             "monitor_model": monitor.get_model() if monitor else None,
                             "minimized": window.is_minimized(), "fullscreen": window.is_fullscreen(),
                             "workspace": workspace.get_number() if workspace else None})
        write(path, profiles)
        audit("layout salvo", count=len(profiles))
        return len(profiles)

    def session_restore(self, name="sessao", open_apps=True):
        entries = read(layout_file(name), [])
        if not entries:
            raise LzError("Nenhuma janela salva para este layout.")
        if not isinstance(entries, list) or len(entries) > 100:
            raise LzError("Layout inválido.")
        pending = []
        for entry in entries:
            expected = {"app", "class", "geometry", "monitor", "maximized"}
            optional = {"minimized", "fullscreen", "workspace", "monitor_model"}
            if not isinstance(entry, dict) or not expected <= entry.keys() <= expected | optional or not all(
                isinstance(entry[key], list) and len(entry[key]) == 4
                and all(isinstance(value, int) and abs(value) < 100000 for value in entry[key])
                for key in ("geometry", "monitor")
            ) or not isinstance(entry["app"], str) or not isinstance(entry["class"], str):
                raise LzError("Entrada de janela inválida no layout.")
            pending.append(entry)
        moved, launched = set(), set()
        deadline = time.monotonic() + (8 if open_apps else 0)
        while pending:
            self.screen.force_update()
            windows = self.arrangeable(include_inactive=True)
            for entry in pending[:]:
                window = next((item for item in windows
                               if item.get_xid() not in moved
                               and (item.get_class_group_name() or "").lower() == entry["class"]), None)
                if window is None:
                    app = self.Gio.DesktopAppInfo.new(entry["app"])
                    if open_apps and app and entry["app"] not in launched:
                        app.launch([], None)
                        launched.add(entry["app"])
                    continue
                monitors = [(item.get_model(), self.area(item)) for item in self.monitors()]
                original = tuple(entry["monitor"])
                model = entry.get("monitor_model")
                same_model = [area for name, area in monitors if model and name == model]
                areas = [area for _, area in monitors]
                if original in areas:
                    area = original
                elif len(same_model) == 1:
                    area = same_model[0]
                else:
                    area = min(areas, key=lambda bounds: (bounds[0] - original[0]) ** 2 +
                               (bounds[1] - original[1]) ** 2, default=self.area())
                workspace_id = entry.get("workspace")
                if isinstance(workspace_id, int) and 0 <= workspace_id < self.screen.get_workspace_count():
                    window.move_to_workspace(self.screen.get_workspace(workspace_id))
                self.set_geometry(window, restored_geometry(entry["geometry"], original, area))
                if entry["maximized"]:
                    window.maximize()
                if entry.get("fullscreen"):
                    window.set_fullscreen(True)
                if entry.get("minimized"):
                    window.minimize()
                moved.add(window.get_xid())
                pending.remove(entry)
            if time.monotonic() >= deadline:
                break
            if pending:
                time.sleep(.3)
        audit("layout restaurado", count=len(moved), missing=len(pending))
        return len(moved), len(pending)

    def terminal(self):
        windows = self.screen.get_windows()
        window = next((win for win in windows if "terminal" in (win.get_class_group_name() or "").lower()
                       and self.role(win) == DROPDOWN_ROLE), None)
        if window is not None and self.screen.get_active_window() == window and not window.is_minimized():
            window.minimize()
            return
        x, y, width, height = self.area()
        ratio = bounded(config()["terminal"]["height"], 20, 90) / 100
        if window is not None:
            window.unminimize(self.timestamp())
            window.move_to_workspace(self.screen.get_active_workspace())
            self.set_geometry(window, (x + width // 12, y + 12, width * 5 // 6, round(height * ratio)))
            window.make_above()
            window.activate(self.timestamp())
            return
        transparency = bounded(config()["terminal"]["transparency"], 0, 65)
        name = dropdown_profile(transparency)
        launch(["gnome-terminal", f"--role={DROPDOWN_ROLE}", f"--profile={name}",
                f"--geometry={max(60, width // 11)}x{max(8, round(height * ratio) // 23)}+{x + width // 12}+{y + 12}"])
        for _ in range(10):
            time.sleep(.10)
            self.screen.force_update()
            created = next((win for win in self.screen.get_windows()
                            if "terminal" in (win.get_class_group_name() or "").lower()
                            and self.role(win) == DROPDOWN_ROLE), None)
            if created is not None:
                self.set_geometry(created, (x + width // 12, y + 12, width * 5 // 6, round(height * ratio)))
                created.make_above()
                return


def bounded(value, low, high):
    try:
        result = int(value)
    except (ValueError, TypeError) as exc:
        raise LzError("Use um valor numérico.") from exc
    return max(low, min(high, result))


def dropdown_profile(transparency):
    from gi.repository import Gio
    profile_list = Gio.Settings.new("org.gnome.Terminal.ProfilesList")
    schema = "org.gnome.Terminal.Legacy.Profile"
    root = "/org/gnome/terminal/legacy/profiles:/:"
    prefs = Gio.Settings.new_with_path(schema, f"{root}{DROPDOWN_PROFILE}/")
    ids = profile_list.get_strv("list")
    if DROPDOWN_PROFILE not in ids:
        current = Gio.Settings.new_with_path(schema, f"{root}{profile_list.get_string('default')}/")
        for key in current.props.settings_schema.list_keys():
            prefs.set_value(key, current.get_value(key))
        prefs.set_string("visible-name", "Lz flutuante")
        profile_list.set_strv("list", [*ids, DROPDOWN_PROFILE])
    prefs.set_boolean("use-theme-transparency", False)
    prefs.set_boolean("use-transparent-background", transparency > 0)
    prefs.set_int("background-transparency-percent", transparency)
    Gio.Settings.sync()
    return prefs.get_string("visible-name")


def app_map(gio):
    mapping = {}
    for app in gio.AppInfo.get_all():
        if not app.should_show() or not app.get_id():
            continue
        app_id = app.get_id()
        desktop = gio.DesktopAppInfo.new(app_id)
        if desktop:
            names = [desktop.get_startup_wm_class(), app.get_executable(), Path(app_id).stem, app.get_name()]
            for name in names:
                if name:
                    mapping.setdefault(Path(name).name.lower(), app_id)
    return mapping


def layout_file(name):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", name):
        raise LzError("Use um nome de layout com letras, números, hífen ou sublinhado.")
    return STATE / "layouts" / (name + ".json")
