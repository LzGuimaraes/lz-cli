"""Preferências GNOME tipadas para perfis portáteis, sem comandos ou caminhos."""

import shutil

from .backends import gnome
from .core import LzError

FIELDS = {
    "org.gnome.desktop.interface": {
        "color-scheme": ("default", "prefer-dark", "prefer-light"),
        "accent-color": ("blue", "teal", "green", "yellow", "orange", "red", "pink", "purple", "slate"),
        "gtk-theme": ("Yaru", "Yaru-dark", "Yaru-prussiangreen", "Yaru-prussiangreen-dark",
                      "Adwaita", "Adwaita-dark"),
        "icon-theme": ("Yaru", "Yaru-dark", "Yaru-prussiangreen", "Yaru-prussiangreen-dark", "Adwaita"),
    },
    "org.gnome.shell.extensions.dash-to-dock": {
        "dock-position": ("TOP", "RIGHT", "BOTTOM", "LEFT"),
        "autohide": bool, "intellihide": bool, "multi-monitor": bool, "dock-fixed": bool,
        "extend-height": bool, "custom-theme-shrink": bool, "always-center-icons": bool,
        "dash-max-icon-size": (16, 128), "background-opacity": float,
    },
    "org.gnome.desktop.wm.preferences": {"num-workspaces": (1, 36)},
}


def valid(value, rule):
    if rule is bool:
        return type(value) is bool
    if rule is float:
        return type(value) in {int, float} and 0 <= value <= 1
    if type(rule[0]) is int:
        return type(value) is int and rule[0] <= value <= rule[1]
    return isinstance(value, str) and value in rule


def settings_handles():
    try:
        from gi.repository import Gio
    except ImportError:
        return {}
    source = Gio.SettingsSchemaSource.get_default()
    handles = {}
    if source is None:
        return handles
    for group, keys in FIELDS.items():
        schema = source.lookup(group, True)
        if schema is not None and schema.get_path():
            handles[group] = (Gio.Settings.new(group), schema)
    return handles


def export_values():
    output = {}
    for group, (view, schema) in settings_handles().items():
        for key, rule in FIELDS[group].items():
            if not schema.has_key(key):
                continue
            saved = view.get_user_value(key)
            if saved is not None and valid(saved.unpack(), rule):
                output.setdefault(group, {})[key] = saved.unpack()
    return output


def validate(data):
    if not isinstance(data, dict) or data.keys() - FIELDS.keys():
        raise LzError("A seção de aparência contém configurações fora do perfil portátil.")
    for group, keys in data.items():
        if (not isinstance(keys, dict) or keys.keys() - FIELDS[group].keys()
                or any(not valid(value, FIELDS[group][key]) for key, value in keys.items())):
            raise LzError("A seção de aparência contém uma preferência inválida.")
    return data


def available(data):
    if not data:
        return
    handles = settings_handles() if gnome() and shutil.which("dconf") else {}
    from gi.repository import GLib
    for group, keys in data.items():
        registered = handles.get(group)
        for key, after in keys.items():
            if registered is None or not registered[1].has_key(key):
                yield group, key, None, None, None, None
                continue
            view, schema = registered
            before = view.get_value(key)
            value = GLib.Variant(before.get_type_string(), after)
            if view.is_writable(key) and schema.get_key(key).range_check(value):
                yield group, key, view, before, view.get_user_value(key), value
            else:
                yield group, key, None, None, None, None


def preview(data):
    changes, warnings = [], []
    # In a minimal account, every appearance entry can still be reviewed as unavailable.
    try:
        items = list(available(data))
    except ImportError:
        items = [(group, key, None, None, None, None) for group, values in data.items() for key in values]
    for group, key, view, before, _, after in items:
        path = ("desktop", group, key)
        if view is None:
            warnings.append("Aparência indisponível nesta sessão · " + group + "/" + key)
        elif before != after:
            changes.append((path, before.unpack(), after.unpack()))
    return changes, warnings


def apply(changes):
    if not changes:
        return
    data = {}
    expected = {}
    for (_, group, key), before, after in changes:
        data.setdefault(group, {})[key] = after
        expected[group, key] = before
    items = list(available(data))
    if any(view is None or before.unpack() != expected[group, key]
           for group, key, view, before, _, _ in items):
        raise LzError("O ambiente gráfico mudou desde a prévia. Revise o perfil novamente.")
    applied = []
    from gi.repository import Gio
    try:
        for _, key, view, _, user_value, value in items:
            if not view.set_value(key, value):
                raise LzError("O GNOME recusou uma preferência de aparência.")
            applied.append((key, view, user_value))
    except BaseException:
        for key, view, user_value in reversed(applied):
            if user_value is None:
                view.reset(key)
            else:
                view.set_value(key, user_value)
        raise
    finally:
        Gio.Settings.sync()
