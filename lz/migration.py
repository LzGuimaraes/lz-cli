"""Migra uma instalação com a marca anterior para Lz, sem duplicar dados privados."""

import json
import os
import tarfile
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from .core import CONFIG, DATA, HOME, STATE, LzError, audit, private_dir, read, run
from .install import APPLICATIONS, BIN, CUSTOM, CUSTOM_ROOT, MEDIA, SERVICE_NAMES, UNITS, WRAPPER


OLD_NAME = "Basalto"
OLD_ID = "basalto"
OLD_CONFIG = CONFIG.with_name(OLD_ID)
OLD_STATE = STATE.with_name(OLD_ID)
OLD_DATA = DATA / OLD_ID
OLD_DESKTOP = DATA / f"{OLD_ID}-desktop"
OLD_APP = APPLICATIONS / f"{OLD_ID}-control.desktop"
NEW_APP = APPLICATIONS / "lz-control.desktop"
OLD_THEME = DATA / "themes" / OLD_NAME
NEW_THEME = OLD_THEME.with_name("Lz")
OLD_WALLPAPER = DATA / "backgrounds" / f"{OLD_NAME}.png"
NEW_WALLPAPER = OLD_WALLPAPER.with_name("Lz.png")
OLD_SHORTCUT_PREFIX = CUSTOM_ROOT + OLD_ID + "-"
NEW_SHORTCUT_PREFIX = CUSTOM_ROOT + "lz-"


def rebrand(value):
    return value.replace(OLD_NAME, "Lz").replace(OLD_ID, "lz")


def new_shortcut(path):
    return NEW_SHORTCUT_PREFIX + path.removeprefix(OLD_SHORTCUT_PREFIX) if path.startswith(OLD_SHORTCUT_PREFIX) else path


def atomic_text(path, value, mode):
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as stream:
        stream.write(value)
        temp = Path(stream.name)
    try:
        temp.chmod(mode)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


class Journal:
    def __init__(self):
        self.undo = []

    def move(self, old, new):
        if not old.exists() and not old.is_symlink():
            return False
        if new.exists() or new.is_symlink():
            raise LzError(f"O caminho de destino já existe: {new}")
        new.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        old.rename(new)
        self.undo.append(lambda: new.rename(old))
        return True

    def text(self, path, value):
        if not path.is_file() or path.is_symlink():
            raise LzError(f"Arquivo de migração incompatível: {path}")
        previous = path.read_text()
        if value != previous:
            mode = path.stat().st_mode & 0o777
            atomic_text(path, value, mode)
            self.undo.append(lambda: atomic_text(path, previous, mode))

    def setting(self, settings, key, value):
        from gi.repository import GLib
        previous = settings.get_user_value(key)
        if value is None:
            settings.reset(key)
        else:
            variant = GLib.Variant(settings.get_value(key).get_type_string(), value)
            if not settings.set_value(key, variant):
                raise LzError(f"O GNOME bloqueou a migração de {key}.")

        def restore():
            if previous is None:
                settings.reset(key)
            else:
                settings.set_value(key, previous)

        self.undo.append(restore)

    def rollback(self):
        errors = []
        for restore in reversed(self.undo):
            try:
                restore()
            except OSError as exc:
                errors.append(str(exc))
        if errors:
            raise LzError("Algumas preferências exigem recuperação manual: " + "; ".join(errors))


def read_services():
    return {name: {
        "old": name.replace("lz-", OLD_ID + "-", 1),
        "enabled": run("systemctl", "--user", "is-enabled", name.replace("lz-", OLD_ID + "-", 1),
                       check=False).stdout.strip() == "enabled",
        "active": run("systemctl", "--user", "is-active", name.replace("lz-", OLD_ID + "-", 1),
                      check=False).stdout.strip() == "active",
    } for name in SERVICE_NAMES}


def service_state(service, state):
    run("systemctl", "--user", "enable" if state["enabled"] else "disable", service)
    run("systemctl", "--user", "start" if state["active"] else "stop", service)


def migrate_shortcuts(journal, receipt):
    from gi.repository import Gio
    media = Gio.Settings.new(MEDIA)
    present = media.get_strv("custom-keybindings")
    managed = receipt.get("shortcuts", {})
    for path in managed:
        if not path.startswith(OLD_SHORTCUT_PREFIX):
            continue
        renamed = new_shortcut(path)
        source = Gio.Settings.new_with_path(CUSTOM, path)
        target = Gio.Settings.new_with_path(CUSTOM, renamed)
        if renamed in present or any(target.get_user_value(key) is not None for key in ("name", "command", "binding")):
            raise LzError(f"Já existe um atalho em {renamed}.")
        for key in ("name", "command", "binding"):
            value = source.get_user_value(key)
            if value is not None:
                journal.setting(target, key, rebrand(value.unpack()) if key != "binding" else value.unpack())
                journal.setting(source, key, None)
    if managed:
        journal.setting(media, "custom-keybindings", [new_shortcut(path) if path in managed else path for path in present])
    receipt["shortcuts"] = {new_shortcut(path): binding for path, binding in managed.items()}


def migrate_preferences(journal):
    from gi.repository import Gio
    theme = Gio.Settings.new("org.gnome.shell.extensions.user-theme")
    if theme.get_string("name") == OLD_NAME and NEW_THEME.is_dir():
        journal.setting(theme, "name", "Lz")
    background = Gio.Settings.new("org.gnome.desktop.background")
    for key in ("picture-uri", "picture-uri-dark"):
        if NEW_WALLPAPER.is_file() and background.get_string(key) == OLD_WALLPAPER.as_uri():
            journal.setting(background, key, NEW_WALLPAPER.as_uri())
    shell = Gio.Settings.new("org.gnome.shell")
    pinned = shell.get_strv("favorite-apps")
    if OLD_APP.name in pinned:
        journal.setting(shell, "favorite-apps", [NEW_APP.name if app == OLD_APP.name else app for app in pinned])
    enabled = shell.get_strv("enabled-extensions")
    old_extension = OLD_ID + "@local"
    if old_extension in enabled:
        journal.setting(shell, "enabled-extensions",
                        ["lz@local" if extension == old_extension else extension for extension in enabled])
    profiles = Gio.Settings.new("org.gnome.Terminal.ProfilesList")
    for identifier in profiles.get_strv("list"):
        profile = Gio.Settings.new_with_path("org.gnome.Terminal.Legacy.Profile",
                                             f"/org/gnome/terminal/legacy/profiles:/:{identifier}/")
        name = profile.get_string("visible-name")
        if name in {OLD_NAME, OLD_NAME + " flutuante"}:
            journal.setting(profile, "visible-name", rebrand(name))
    Gio.Settings.sync()


def migrate_backups(journal):
    for path in sorted((STATE / "backups").glob("*/snapshot.json")):
        if path.is_symlink() or path.parent.is_symlink():
            continue
        data = read(path, {})
        names = data.get("files", [])
        if OLD_WALLPAPER.name in names:
            journal.move(path.parent / OLD_WALLPAPER.name, path.parent / NEW_WALLPAPER.name)
            data["files"] = [NEW_WALLPAPER.name if name == OLD_WALLPAPER.name else name for name in names]
        for filename in ("shell.css", "terminal-gtk.txt", "terminal-zsh.txt"):
            preset = path.parent / filename
            if preset.is_file() and not preset.is_symlink():
                journal.text(preset, rebrand(preset.read_text()))
        settings = data.get("settings", {})
        for key, value in settings.copy().items():
            renamed = key.replace(OLD_SHORTCUT_PREFIX, NEW_SHORTCUT_PREFIX)
            if renamed != key:
                settings.pop(key)
                settings[renamed] = rebrand(value) if isinstance(value, str) and key.endswith("/name") else value
            elif isinstance(value, str):
                settings[key] = value.replace(OLD_SHORTCUT_PREFIX, NEW_SHORTCUT_PREFIX).replace(
                    OLD_WALLPAPER.as_uri(), NEW_WALLPAPER.as_uri(),
                )
                if (key.endswith("/visible-name") or key == "/org/gnome/shell/extensions/user-theme/name") and value in {
                    repr(OLD_NAME), repr(OLD_NAME + " flutuante"),
                }:
                    settings[key] = rebrand(value)
        journal.text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def migrate_owned_files(journal):
    for path in (CONFIG.parent / "gtk-3.0/gtk.css", HOME / ".zshrc"):
        if path.is_file():
            text = path.read_text()
            for label in ("Estilo do Terminal", "Fim do estilo do Terminal"):
                text = text.replace(f"{OLD_NAME}: {label}", f"Lz: {label}")
            journal.text(path, text)
    for name in ("desktop.py", "estilo-mac.py", "preferencias-anteriores.json", "preferencias-estilo-mac.json"):
        path = DATA / "lz-desktop" / name
        if path.is_file():
            journal.text(path, rebrand(path.read_text()))
    shell_css = NEW_THEME / "gnome-shell/gnome-shell.css"
    if shell_css.is_file():
        journal.text(shell_css, rebrand(shell_css.read_text()))
    if BIN.is_file() and rebrand(BIN.read_text()) == WRAPPER:
        journal.text(BIN, WRAPPER)
    old_extension = DATA / "gnome-shell/extensions" / (OLD_ID + "@local")
    extension = old_extension.with_name("lz@local")
    if journal.move(old_extension, extension):
        for name in ("metadata.json", "extension.js"):
            path = extension / name
            if path.is_file():
                journal.text(path, rebrand(path.read_text()))


def migrate_open_terminal(journal):
    if os.environ.get("XDG_SESSION_TYPE") != "x11":
        return
    from .windows import DROPDOWN_ROLE, Desktop
    desktop = Desktop()
    previous = OLD_ID + "-dropdown"
    for window in desktop.screen.get_windows():
        if "terminal" not in (window.get_class_group_name() or "").lower() or desktop.role(window) != previous:
            continue
        command = ["xprop", "-id", str(window.get_xid()), "-f", "WM_WINDOW_ROLE", "8s", "-set", "WM_WINDOW_ROLE"]
        run(*command, DROPDOWN_ROLE)
        journal.undo.append(lambda command=command: run(*command, previous, check=False))


def archive_releases(path, backup):
    with tarfile.open(backup, "x:gz") as archive:
        archive.add(path, arcname="releases")
    with tarfile.open(backup, "r:gz") as archive:
        if not any(entry.isfile() for entry in archive):
            raise LzError("O arquivo de recuperação das versões anteriores está vazio.")
    backup.chmod(0o600)


@contextmanager
def migrate_existing():
    receipt = read(OLD_STATE / "installation.json", {})
    if not receipt:
        yield
        return
    from gi.repository import Gio
    for destination in (CONFIG, STATE, DATA / "lz", NEW_THEME, NEW_WALLPAPER, NEW_APP,
                        *(UNITS / name for name in SERVICE_NAMES)):
        if destination.exists() or destination.is_symlink():
            raise LzError(f"Já existe uma instalação independente em {destination}.")
    if not isinstance(receipt, dict) or "source" not in receipt:
        raise LzError("O registro da instalação anterior está incompleto.")
    services = read_services()
    journal = Journal()
    with TemporaryDirectory(prefix="lz-migracao-", dir=STATE.parent) as temp:
        stage = Path(temp)
        installer_started = False
        try:
            for info in services.values():
                run("systemctl", "--user", "disable", "--now", info["old"])
            for old, new in ((OLD_CONFIG, CONFIG), (OLD_STATE, STATE), (OLD_DATA, DATA / "lz"),
                             (OLD_DESKTOP, DATA / "lz-desktop"), (OLD_THEME, NEW_THEME),
                             (OLD_WALLPAPER, NEW_WALLPAPER)):
                journal.move(old, new)
            recovery = STATE / "migration"
            private_dir(recovery)
            releases = DATA / "lz/releases"
            if journal.move(releases, stage / "releases"):
                archive_releases(stage / "releases", recovery / "previous-releases.tar.gz")
                journal.undo.append(lambda: (recovery / "previous-releases.tar.gz").unlink(missing_ok=True))
            journal.move(DATA / "lz/current", stage / "current")
            journal.move(OLD_APP, recovery / "control.previous.desktop")
            for name, info in services.items():
                journal.move(UNITS / info["old"], recovery / f"{name}.previous")
            migrate_shortcuts(journal, receipt)
            migrate_owned_files(journal)
            migrate_preferences(journal)
            migrate_open_terminal(journal)
            migrate_backups(journal)
            for key in ("release", "previous", "unit_files"):
                receipt.pop(key, None)
            journal.text(STATE / "installation.json", json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
            installer_started = True
            yield
            for name, info in services.items():
                service_state(name, info)
        except Exception:
            if installer_started:
                for name in SERVICE_NAMES:
                    run("systemctl", "--user", "disable", "--now", name, check=False)
                discarded = (NEW_APP, DATA / "lz/current", DATA / "lz/releases", *(UNITS / name for name in SERVICE_NAMES))
                for path in discarded:
                    if path.exists() or path.is_symlink():
                        path.rename(stage / f"failed-{path.name}")
            try:
                journal.rollback()
                Gio.Settings.sync()
            finally:
                run("systemctl", "--user", "daemon-reload", check=False)
                for info in services.values():
                    service_state(info["old"], info)
            raise
    audit("identidade Lz migrada")
