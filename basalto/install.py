"""Instalação e remoção por conta com versões lado a lado."""

import os
import re
import shutil
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from . import CLI_NAME
from .core import (CONFIG, CONFIG_FILE, DATA, HOME, STATE, BasaltoError, audit, config,
                   private_dir, read, run, save_config, snapshot, unit, write)


APP = DATA / "basalto"
BIN = HOME / ".local/bin" / CLI_NAME
LEGACY_BIN = HOME / ".local/bin/basalto"
UNITS = CONFIG.parent / "systemd/user"
APPLICATIONS = DATA / "applications"
INSTALLATION = STATE / "installation.json"
WM = "org.gnome.desktop.wm.keybindings"
MEDIA = "org.gnome.settings-daemon.plugins.media-keys"
CUSTOM = "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding"
CUSTOM_ROOT = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/"
SERVICE_NAMES = ("basalto-desktop.service", "basalto-clipboard.service")
BINDINGS = (
    ("launcher", "Central de comandos Basalto", "<Alt>space", "launcher"),
    ("terminal", "Terminal flutuante Basalto", "F12", "terminal"),
    ("left", "Mover janela para o monitor anterior", "<Super><Alt>h", "window previous"),
    ("right", "Mover janela para o próximo monitor", "<Super><Alt>l", "window next"),
    ("tile2", "Layout Basalto de duas janelas", "<Super><Alt>2", "window tile 2"),
    ("tile3", "Layout Basalto de três janelas", "<Super><Alt>3", "window tile 3"),
    ("tile4", "Layout Basalto de quatro janelas", "<Super><Alt>4", "window tile 4"),
    ("center", "Centralizar a janela", "<Super><Alt>c", "window center"),
    ("above", "Alternar sempre visível", "<Super><Alt>a", "window above"),
    ("pip", "Alternar janela flutuante", "<Super><Alt>p", "window pip"),
)

WRAPPER = """#!/usr/bin/python3
# Executável gerenciado pelo Basalto
import os
from pathlib import Path
import sys

data = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
sys.path.insert(0, str(data / "basalto/current"))
from basalto.cli import main

raise SystemExit(main())
"""
APP_ENTRY = """[Desktop Entry]
Type=Application
Name=Basalto Control Center
Comment=Configurações e ferramentas do desktop Basalto
Exec="{binary}" gui
Icon=preferences-system-symbolic
Terminal=false
Categories=Settings;Utility;
StartupNotify=true
"""


def owned_write(path, content, old=None, mode=0o644):
    if path.is_symlink():
        raise BasaltoError(f"Destino simbólico: {path}.")
    if path.exists() and path.read_text() not in {content, old}:
        raise BasaltoError(f"Arquivo existente fora do Basalto: {path}.")
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_text() != content:
        with TemporaryDirectory(dir=path.parent) as temp:
            staged = Path(temp) / path.name
            staged.write_text(content)
            staged.chmod(mode)
            staged.replace(path)


def binding_id(value):
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    key, modifiers = Gtk.accelerator_parse(value)
    return key, int(modifiers)


def keys_in_use(paths):
    from gi.repository import Gio
    used = {}
    schemas = (WM, MEDIA, "org.gnome.shell.keybindings", "org.gnome.mutter.keybindings",
               "org.gnome.mutter.wayland.keybindings", "org.gnome.settings-daemon.plugins.media-keys")
    source = Gio.SettingsSchemaSource.get_default()
    for schema in set(schemas):
        entry = source.lookup(schema, True)
        if entry is None:
            continue
        settings = Gio.Settings.new(schema)
        for key in entry.list_keys():
            value = settings.get_value(key)
            if value.get_type_string() != "as" or key == "custom-keybindings":
                continue
            for accelerator in value.unpack():
                if accelerator:
                    used.setdefault(binding_id(accelerator), []).append((schema, key))
    for path in paths:
        settings = Gio.Settings.new_with_path(CUSTOM, path)
        accelerator = settings.get_string("binding")
        if accelerator:
            used.setdefault(binding_id(accelerator), []).append((CUSTOM, path))
    return used


def shortcuts(receipt):
    from gi.repository import Gio
    media = Gio.Settings.new(MEDIA)
    wm = Gio.Settings.new(WM)
    paths = media.get_strv("custom-keybindings")
    managed = receipt.get("shortcuts", {})
    used = keys_in_use([path for path in paths if path not in managed])
    installed = dict(managed)
    skipped = []
    for key, name, bind, command in BINDINGS:
        path = f"{CUSTOM_ROOT}basalto-{key}/"
        if path in paths and path not in managed:
            skipped.append(bind)
            continue
        conflicts = used.get(binding_id(bind), [])
        native_menu = (WM, "activate-window-menu")
        if key == "launcher" and conflicts and set(conflicts) == {native_menu}:
            original = wm.get_user_value("activate-window-menu")
            receipt["native_menu"] = None if original is None else original.print_(True)
            replacement = [entry for entry in wm.get_strv("activate-window-menu") if binding_id(entry) != binding_id(bind)]
            receipt["menu_applied"] = replacement
            if not wm.set_strv("activate-window-menu", replacement):
                raise BasaltoError("O Alt+Espaço está bloqueado pelo GNOME.")
            conflicts = []
        if conflicts:
            skipped.append(bind)
            continue
        action = Gio.Settings.new_with_path(CUSTOM, path)
        action.set_string("name", name)
        action.set_string("binding", bind)
        action.set_string("command", f'"{BIN}" {command}')
        if path not in paths:
            paths.append(path)
        installed[path] = bind
    if not media.set_strv("custom-keybindings", paths):
        raise BasaltoError("O GNOME está bloqueando os atalhos personalizados.")
    Gio.Settings.sync()
    receipt["shortcuts"] = installed
    receipt["skipped"] = skipped


def remove_shortcuts(receipt):
    from gi.repository import Gio, GLib
    media, wm = Gio.Settings.new(MEDIA), Gio.Settings.new(WM)
    paths = media.get_strv("custom-keybindings")
    managed = set(receipt.get("shortcuts", {}))
    for path in managed:
        entry = Gio.Settings.new_with_path(CUSTOM, path)
        if entry.get_string("command").startswith(f'"{BIN}" '):
            for name in ("name", "binding", "command"):
                entry.reset(name)
        else:
            paths = [item for item in paths if item != path] if not entry.get_string("command") else paths
            continue
        paths = [item for item in paths if item != path]
    media.set_strv("custom-keybindings", paths)
    if receipt.get("menu_applied") == wm.get_strv("activate-window-menu"):
        previous = receipt.get("native_menu")
        if previous is None:
            wm.reset("activate-window-menu")
        else:
            wm.set_value("activate-window-menu", GLib.Variant.parse(GLib.VariantType.new("as"), previous, None, None))
    Gio.Settings.sync()


def set_shortcuts_enabled(feature, enabled):
    from gi.repository import Gio, GLib
    groups = {
        "launcher": {"launcher"}, "terminal": {"terminal"},
        "windows": {"left", "right", "tile2", "tile3", "tile4", "center", "above", "pip"},
    }
    if feature not in groups:
        return
    receipt = read(INSTALLATION, {})
    if not receipt:
        return
    media, wm = Gio.Settings.new(MEDIA), Gio.Settings.new(WM)
    paths = media.get_strv("custom-keybindings")
    scope = {f"{CUSTOM_ROOT}basalto-{identifier}/" for identifier in groups[feature]}
    current = {path: bind for path, bind in receipt.get("shortcuts", {}).items() if path in scope}
    if not enabled:
        for path in current:
            if Gio.Settings.new_with_path(CUSTOM, path).get_string("command").startswith(f'"{BIN}" '):
                paths = [item for item in paths if item != path]
        if feature == "launcher" and receipt.get("menu_applied") == wm.get_strv("activate-window-menu"):
            previous = receipt.get("native_menu")
            if previous is None:
                wm.reset("activate-window-menu")
            else:
                wm.set_value("activate-window-menu", GLib.Variant.parse(GLib.VariantType.new("as"), previous, None, None))
    else:
        used = keys_in_use([path for path in paths if path not in scope])
        for path, accelerator in current.items():
            entry = Gio.Settings.new_with_path(CUSTOM, path)
            if not entry.get_string("command").startswith(f'"{BIN}" '):
                continue
            if path in paths:
                continue
            conflicts = used.get(binding_id(accelerator), [])
            if (feature == "launcher" and conflicts and "menu_applied" in receipt
                    and set(conflicts) == {(WM, "activate-window-menu")}):
                replacement = [item for item in wm.get_strv("activate-window-menu")
                               if binding_id(item) != binding_id(accelerator)]
                if replacement == receipt["menu_applied"]:
                    wm.set_strv("activate-window-menu", replacement)
                    conflicts = []
            if conflicts:
                continue
            paths.append(path)
    if not media.set_strv("custom-keybindings", paths):
        raise BasaltoError("Não foi possível alterar os atalhos desta função.")
    Gio.Settings.sync()


def link_release(name):
    if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9-]{4,80}", name):
        raise BasaltoError("Identificador de instalação inválido.")
    release = APP / "releases" / name
    if release.is_symlink() or not (release / "basalto/cli.py").is_file():
        raise BasaltoError("A instalação anterior já não está disponível.")
    pointer = APP / "current"
    if pointer.exists() and not pointer.is_symlink():
        raise BasaltoError("O caminho de instalação está ocupado.")
    with TemporaryDirectory(dir=APP) as temp:
        stage = Path(temp) / "current"
        stage.symlink_to(release)
        stage.replace(pointer)


def switch_release(receipt):
    previous = receipt["previous"]
    snapshot("antes de reverter versão")
    if previous.get("command", LEGACY_BIN.name) == LEGACY_BIN.name:
        owned_write(LEGACY_BIN, WRAPPER, mode=0o755)
    link_release(previous["release"])
    switched = {**receipt, **previous, "command": previous.get("command", LEGACY_BIN.name),
                "previous": release_record(receipt)}
    write(INSTALLATION, switched)
    unit("try-restart", "basalto-desktop.service")
    unit("try-restart", "basalto-clipboard.service")
    if switched["command"] == CLI_NAME:
        remove_owned(LEGACY_BIN, WRAPPER)
    audit("versão revertida", revision=previous["revision"])
    print(f"Basalto voltou para {previous['revision']}.")


def release_record(receipt):
    return {"release": receipt["release"], "revision": receipt["revision"],
            "command": receipt.get("command", LEGACY_BIN.name)}


def validate_source(source, receipt, relocate_from):
    if not receipt or receipt.get("source") == str(source):
        return
    if relocate_from is None or str(relocate_from.resolve()) != receipt.get("source"):
        raise BasaltoError("O Basalto já usa outro repositório. Informe a origem com --relocate-from.")
    revision = receipt.get("revision", "")
    if not re.fullmatch(r"[a-f0-9]{4,64}", revision) or run(
        "git", "-C", str(source), "merge-base", "--is-ancestor", revision, "HEAD", check=False,
    ).returncode != 0:
        raise BasaltoError("O novo repositório não contém a revisão instalada.")


def remove_owned(path, content):
    if not path.is_symlink() and path.is_file() and path.read_text() == content:
        path.unlink()


def install(source, relocate_from=None):
    if os.geteuid() == 0:
        raise BasaltoError("Instale com a conta da sessão gráfica.")
    source = source.resolve()
    old = read(INSTALLATION, {})
    rev = system_revision(source)
    validate_source(source, old, relocate_from)
    prior_config = snapshot("antes de instalar ou atualizar")
    candidate = f"{rev}-{time.time_ns()}"
    private_dir(APP)
    private_dir(APP / "releases")
    dest = APP / "releases" / candidate
    dest.mkdir(mode=0o700)
    shutil.copytree(source / "basalto", dest / "basalto", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    owned_write(BIN, WRAPPER, mode=0o755)
    owned_write(APPLICATIONS / "basalto-control.desktop", APP_ENTRY.format(binary=BIN),
                APP_ENTRY.format(binary=LEGACY_BIN))
    for name in SERVICE_NAMES:
        content = (source / "services" / name).read_text().replace("@BASALTO@", str(BIN))
        existing = old.get("unit_files", {}).get(name)
        owned_write(UNITS / name, content, existing)
    receipt = {
        **old, "source": str(source), "revision": rev, "release": candidate, "command": CLI_NAME,
        "snapshot": prior_config.name,
        "previous": release_record(old) if "release" in old else None,
        "unit_files": {name: (UNITS / name).read_text() for name in SERVICE_NAMES},
    }
    if not CONFIG_FILE.exists():
        save_config(config())
    link_release(candidate)
    try:
        shortcuts(receipt)
        write(INSTALLATION, receipt)
        for feature, enabled in config()["features"].items():
            if not enabled:
                set_shortcuts_enabled(feature, False)
        run("systemctl", "--user", "daemon-reload")
        run("systemctl", "--user", "enable", "--now", "basalto-desktop.service")
        if old:
            unit("try-restart", "basalto-desktop.service")
            unit("try-restart", "basalto-clipboard.service")
    except BasaltoError:
        write(INSTALLATION, receipt)
        if old.get("release"):
            link_release(old["release"])
        raise
    write(INSTALLATION, receipt)
    remove_owned(LEGACY_BIN, WRAPPER)
    audit("Basalto instalado", revision=rev)
    print("Basalto instalado na conta da sessão gráfica.")
    print("Atalhos:", ", ".join(receipt["shortcuts"].values()))
    if receipt["skipped"]:
        print("Atalhos já ocupados:", ", ".join(receipt["skipped"]))


def system_revision(source):
    return run("git", "-C", str(source), "rev-parse", "--short", "HEAD").stdout.strip()


def uninstall():
    receipt = read(INSTALLATION, {})
    if not receipt:
        raise BasaltoError("Não foi encontrada uma instalação do aplicativo Basalto.")
    snapshot("antes de desinstalar")
    from .system import profile_off
    pending = profile_off()
    if pending:
        raise BasaltoError("Restaure os ajustes do perfil antes da desinstalação: " + ", ".join(pending))
    for name in SERVICE_NAMES:
        run("systemctl", "--user", "disable", "--now", name, check=False)
        destination = UNITS / name
        if destination.is_file() and not destination.is_symlink() and destination.read_text() == receipt["unit_files"].get(name):
            destination.unlink()
    remove_shortcuts(receipt)
    from gi.repository import Gio
    from .windows import DROPDOWN_PROFILE
    profiles = Gio.Settings.new("org.gnome.Terminal.ProfilesList")
    identifiers = profiles.get_strv("list")
    if DROPDOWN_PROFILE in identifiers and profiles.get_string("default") != DROPDOWN_PROFILE:
        profiles.set_strv("list", [item for item in identifiers if item != DROPDOWN_PROFILE])
        Gio.Settings.sync()
    app = APPLICATIONS / "basalto-control.desktop"
    for path, content in ((app, APP_ENTRY.format(binary=BIN)), (BIN, WRAPPER), (LEGACY_BIN, WRAPPER)):
        remove_owned(path, content)
    run("systemctl", "--user", "daemon-reload")
    INSTALLATION.unlink()
    audit("Basalto desinstalado")
