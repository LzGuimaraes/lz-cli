"""Aparência opcional do GNOME Terminal e prompt Zsh por conta."""

import re
from importlib.resources import files
from types import SimpleNamespace

from .core import CONFIG, HOME, STATE, LzError, audit, read, run, write
from .install import owned_write, remove_owned
from .windows import DROPDOWN_PROFILE


BACKUP = STATE / "terminal-style.json"
SCHEMA = "org.gnome.Terminal.Legacy.Profile"
NERD_FONT = "JetBrainsMono Nerd Font Mono"
PALETTE = [
    "#0D1521", "#E88F9F", "#76E0D1", "#E9BE89", "#84B5E5", "#BCABEB", "#76E0D1", "#C5D0DF",
    "#667E99", "#F4A8B4", "#A3EBD7", "#F2D4A1", "#A6CDF5", "#D8C9F6", "#A4F4EB", "#EDF4FC",
]
COLORS = {
    "use-theme-colors": False,
    "use-system-font": False,
    "font": "Ubuntu Sans Mono 12",
    "foreground-color": "#C5D0DF",
    "background-color": "#0D1521",
    "cursor-colors-set": True,
    "cursor-background-color": "#76E0D1",
    "cursor-foreground-color": "#0D1521",
    "highlight-colors-set": True,
    "highlight-background-color": "#294363",
    "highlight-foreground-color": "#F2F7FF",
    "palette": PALETTE,
}
SIZE = {"default-size-columns": 102, "default-size-rows": 38}
TRANSPARENCY = {
    "use-theme-transparency": False,
    "use-transparent-background": True,
    "background-transparency-percent": 4,
}


def has_nerd_font():
    try:
        matched = run("fc-match", "--format=%{family}", NERD_FONT, timeout=4).stdout
    except LzError:
        return False
    return NERD_FONT in matched.split(",")


def targets(nerd=False):
    data = files("lz")
    css = data.joinpath("terminal-look.css").read_text().rstrip()
    zsh = data.joinpath("terminal-prompt.zsh").read_text().rstrip()
    left, right = ("", "") if nerd else ("▐", "▌")
    zsh = zsh.replace("@CAP_LEFT@", left).replace("@CAP_RIGHT@", right)
    return {
        CONFIG.parent / "gtk-3.0/gtk.css": f"\n/* Início do visual lz */\n{css}\n/* Fim do visual lz */\n",
        HOME / ".zshrc": f"\n# Início do visual lz\n{zsh}\n# Fim do visual lz\n",
    }


def selected_profiles(nerd):
    from gi.repository import Gio
    settings = Gio.Settings.new("org.gnome.Terminal.ProfilesList")
    default = settings.get_string("default")
    listed = settings.get_strv("list")
    palette = {**COLORS, "font": f"{NERD_FONT} 12"} if nerd else COLORS
    profiles = {profile: dict(palette) for profile in (default, DROPDOWN_PROFILE) if profile in listed and profile}
    if default in profiles:
        profiles[default].update(SIZE)
        profile = settings_for(default)
        keys = profile.props.settings_schema
        if all(keys.has_key(key) and profile.is_writable(key) for key in TRANSPARENCY):
            profiles[default].update(TRANSPARENCY)
    return profiles


def settings_for(profile):
    from gi.repository import Gio
    if not re.fullmatch(r"[a-f0-9-]{36}", profile):
        raise LzError("Identificador de perfil do Terminal inválido.")
    path = f"/org/gnome/terminal/legacy/profiles:/:{profile}/"
    return Gio.Settings.new_with_path(SCHEMA, path)


def apply_profile_settings(profiles):
    from gi.repository import Gio, GLib
    for profile, keys in profiles.items():
        settings = settings_for(profile)
        for key, value in keys.items():
            variant = GLib.Variant(settings.get_value(key).get_type_string(), value)
            if not settings.set_value(key, variant):
                raise LzError(f"Não foi possível aplicar {key} ao perfil do Terminal.")
    Gio.Settings.sync()


def recover_profile_settings(profiles):
    from gi.repository import Gio, GLib
    for profile, keys in profiles.items():
        settings = settings_for(profile)
        for key, value in keys.items():
            if key not in COLORS and key not in SIZE and key not in TRANSPARENCY:
                raise LzError("O registro contém uma preferência fora do visual lz.")
            if value is None:
                settings.reset(key)
                continue
            current = settings.get_value(key)
            restored = GLib.Variant.parse(current.get_type(), value, None, None)
            if not settings.set_value(key, restored):
                raise LzError(f"Não foi possível restaurar {key} no Terminal.")
    Gio.Settings.sync()


def file_info(path):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise LzError(f"Destino não regular: {path}")
    return SimpleNamespace(existed=path.exists(), text=path.read_text() if path.exists() else "",
                           mode=path.stat().st_mode & 0o777 if path.exists() else 0o644)


def managed_block(text, template):
    lines = template.strip("\n").splitlines()
    start, end = f"\n{lines[0]}\n", f"\n{lines[-1]}\n"
    index = text.find(start)
    if index < 0 and end not in text:
        return None
    if index < 0 or text.count(start) != 1 or text.count(end) != 1:
        raise LzError("Os delimitadores do visual lz foram editados.")
    last = text.find(end, index)
    if last < 0:
        raise LzError("O bloco do visual lz está incompleto.")
    return text[index:last + len(end)]


def existing_blocks(originals, templates, record):
    blocks = {path: managed_block(info.text, templates[path]) for path, info in originals.items()}
    saved = record.get("files", {}) if record else {}
    for path, block in blocks.items():
        if (bool(record) != bool(block)) or (saved and saved[path.name]["applied"] != block):
            raise LzError("O bloco do visual lz foi editado. Confira a configuração antes de alterar o tema.")
    return blocks


def apply_style():
    nerd = has_nerd_font()
    blocks = targets(nerd)
    record = read(BACKUP, {})
    originals = {path: file_info(path) for path in blocks}
    active = existing_blocks(originals, blocks, record)
    if active == blocks and record.get("files"):
        print("O visual lz já está aplicado ao Terminal.")
        return
    profiles = selected_profiles(nerd)
    if not profiles:
        raise LzError("Nenhum perfil ativo do GNOME Terminal foi encontrado.")
    previous = {}
    for profile, keys in profiles.items():
        settings = settings_for(profile)
        previous[profile] = {}
        for key in keys:
            if not settings.is_writable(key):
                raise LzError(f"O GNOME bloqueou a preferência {key}.")
            value = settings.get_user_value(key)
            previous[profile][key] = value.print_(True) if value is not None else None
    written = {}
    try:
        for path, block in blocks.items():
            info = originals[path]
            content = info.text.replace(active[path], block, 1) if active[path] else info.text + block
            owned_write(path, content, old=info.text, mode=info.mode)
            written[path] = content
        apply_profile_settings(profiles)
        write(BACKUP, {"profiles": previous, "previous_record": record, "files": {
            path.name: {"existed": info.existed, "previous": active[path], "applied": blocks[path]}
            for path, info in originals.items()
        }})
    except Exception:
        recover_profile_settings(previous)
        for path in reversed(written):
            info = originals[path]
            applied = written[path]
            if info.existed:
                owned_write(path, info.text, old=applied, mode=info.mode)
            else:
                remove_owned(path, applied)
        raise
    audit("visual lz aplicado ao terminal")
    print("Visual lz aplicado. Abra uma nova janela do GNOME Terminal para ver o resultado.")


def restore_style():
    record = read(BACKUP, {})
    if not record:
        raise LzError("O visual lz ainda não está registrado.")
    blocks = targets()
    originals = {path: file_info(path) for path in blocks}
    active = existing_blocks(originals, blocks, record)
    recover_profile_settings(record["profiles"])
    for path, block in active.items():
        info = originals[path]
        saved = record.get("files", {}).get(path.name, {})
        remainder = info.text.replace(block, saved.get("previous") or "", 1)
        if remainder or saved.get("existed", record.get("existed", {}).get(path.name)):
            owned_write(path, remainder, old=info.text, mode=info.mode)
        else:
            remove_owned(path, info.text)
    if record.get("previous_record"):
        write(BACKUP, record["previous_record"])
    else:
        BACKUP.unlink()
    audit("visual anterior do terminal restaurado")
    print("Aparência anterior do Terminal restaurada.")
