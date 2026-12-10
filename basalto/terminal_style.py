"""Aparência opcional do GNOME Terminal e prompt Zsh por conta."""

import re
from importlib.resources import files
from types import SimpleNamespace

from .core import CONFIG, HOME, STATE, BasaltoError, audit, read, write
from .install import owned_write, remove_owned
from .windows import DROPDOWN_PROFILE


BACKUP = STATE / "terminal-style.json"
SCHEMA = "org.gnome.Terminal.Legacy.Profile"
PALETTE = [
    "#19263A", "#F18998", "#75D9A2", "#F6C98C", "#83B8F0", "#CBB0F8", "#74DFEC", "#D8E7F8",
    "#6E85A5", "#FFADB8", "#A8F1BE", "#FFE1AA", "#ADCEFF", "#E2C9FF", "#A4F4FB", "#F2F7FF",
]
COLORS = {
    "use-theme-colors": False,
    "use-system-font": False,
    "font": "Ubuntu Sans Mono 11",
    "foreground-color": "#EAF3FF",
    "background-color": "#0B1424",
    "cursor-colors-set": True,
    "cursor-background-color": "#DBEAFE",
    "cursor-foreground-color": "#0B1424",
    "highlight-colors-set": True,
    "highlight-background-color": "#294363",
    "highlight-foreground-color": "#F2F7FF",
    "palette": PALETTE,
}
SIZE = {"default-size-columns": 102, "default-size-rows": 38}


def targets():
    data = files("basalto")
    css = data.joinpath("terminal-look.css").read_text().rstrip()
    zsh = data.joinpath("terminal-prompt.zsh").read_text().rstrip()
    return {
        CONFIG.parent / "gtk-3.0/gtk.css": f"\n/* Início do visual lz */\n{css}\n/* Fim do visual lz */\n",
        HOME / ".zshrc": f"\n# Início do visual lz\n{zsh}\n# Fim do visual lz\n",
    }


def selected_profiles():
    from gi.repository import Gio
    settings = Gio.Settings.new("org.gnome.Terminal.ProfilesList")
    default = settings.get_string("default")
    listed = settings.get_strv("list")
    return {profile: {**COLORS, **(SIZE if profile == default else {})}
            for profile in (default, DROPDOWN_PROFILE) if profile in listed and profile}


def settings_for(profile):
    from gi.repository import Gio
    if not re.fullmatch(r"[a-f0-9-]{36}", profile):
        raise BasaltoError("Identificador de perfil do Terminal inválido.")
    path = f"/org/gnome/terminal/legacy/profiles:/:{profile}/"
    return Gio.Settings.new_with_path(SCHEMA, path)


def apply_profile_settings(profiles):
    from gi.repository import Gio, GLib
    for profile, keys in profiles.items():
        settings = settings_for(profile)
        for key, value in keys.items():
            variant = GLib.Variant(settings.get_value(key).get_type_string(), value)
            if not settings.set_value(key, variant):
                raise BasaltoError(f"Não foi possível aplicar {key} ao perfil do Terminal.")
    Gio.Settings.sync()


def recover_profile_settings(profiles):
    from gi.repository import Gio, GLib
    for profile, keys in profiles.items():
        settings = settings_for(profile)
        for key, value in keys.items():
            if key not in COLORS and key not in SIZE:
                raise BasaltoError("O registro contém uma preferência fora do visual lz.")
            if value is None:
                settings.reset(key)
                continue
            current = settings.get_value(key)
            restored = GLib.Variant.parse(current.get_type(), value, None, None)
            if not settings.set_value(key, restored):
                raise BasaltoError(f"Não foi possível restaurar {key} no Terminal.")
    Gio.Settings.sync()


def file_info(path):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise BasaltoError(f"Destino não regular: {path}")
    return SimpleNamespace(existed=path.exists(), text=path.read_text() if path.exists() else "",
                           mode=path.stat().st_mode & 0o777 if path.exists() else 0o644)


def apply_style():
    blocks = targets()
    if BACKUP.exists():
        if any(block not in file_info(path).text for path, block in blocks.items()):
            raise BasaltoError("O bloco do visual lz foi editado. Confira a configuração antes de reaplicar.")
        print("O visual lz já está aplicado ao Terminal.")
        return
    originals = {path: file_info(path) for path in blocks}
    if any(block in originals[path].text for path, block in blocks.items()):
        raise BasaltoError("Já existe um bloco do visual lz sem registro de instalação.")
    profiles = selected_profiles()
    if not profiles:
        raise BasaltoError("Nenhum perfil ativo do GNOME Terminal foi encontrado.")
    previous = {}
    for profile, keys in profiles.items():
        settings = settings_for(profile)
        previous[profile] = {}
        for key in keys:
            if not settings.is_writable(key):
                raise BasaltoError(f"O GNOME bloqueou a preferência {key}.")
            value = settings.get_user_value(key)
            previous[profile][key] = value.print_(True) if value is not None else None
    written = []
    try:
        for path, block in blocks.items():
            info = originals[path]
            owned_write(path, info.text + block, old=info.text, mode=info.mode)
            written.append(path)
        apply_profile_settings(profiles)
        write(BACKUP, {"profiles": previous, "existed": {path.name: info.existed for path, info in originals.items()}})
    except Exception:
        recover_profile_settings(previous)
        for path in reversed(written):
            info = originals[path]
            applied = info.text + blocks[path]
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
        raise BasaltoError("O visual lz ainda não está registrado.")
    blocks = targets()
    originals = {path: file_info(path) for path in blocks}
    if any(block not in originals[path].text for path, block in blocks.items()):
        raise BasaltoError("O bloco do visual lz foi editado. Confira a configuração antes de restaurar.")
    recover_profile_settings(record["profiles"])
    for path, block in blocks.items():
        info = originals[path]
        remainder = info.text.replace(block, "", 1)
        if remainder or record["existed"][path.name]:
            owned_write(path, remainder, old=info.text, mode=info.mode)
        else:
            remove_owned(path, info.text)
    BACKUP.unlink()
    audit("visual anterior do terminal restaurado")
    print("Aparência anterior do Terminal restaurada.")
