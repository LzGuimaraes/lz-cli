"""Instalação e remoção por conta com versões lado a lado."""

import os
from fcntl import LOCK_EX, flock
from functools import wraps
from importlib.resources import files
import re
import shutil
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from . import CLI_NAME
from .core import (CONFIG, CONFIG_FILE, DATA, HOME, STATE, LzError, audit, config,
                   private_dir, read, run, save_config, snapshot, unit, write)


APP = DATA / "lz"
BIN = HOME / ".local/bin" / CLI_NAME
UNITS = CONFIG.parent / "systemd/user"
APPLICATIONS = DATA / "applications"
INSTALLATION = STATE / "installation.json"
WM = "org.gnome.desktop.wm.keybindings"
MEDIA = "org.gnome.settings-daemon.plugins.media-keys"
CUSTOM = "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding"
CUSTOM_ROOT = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/"
SERVICE_NAMES = ("lz-desktop.service", "lz-clipboard.service")
CIRCULAR_SERVICE = "passagem-telas.service"
BINDINGS = (
    ("launcher", "Central de comandos Lz", "<Alt>space", "launcher"),
    ("intelligence", "Lz Intelligence", "<Super><Alt>i", "ai gui"),
    ("terminal", "Terminal flutuante Lz", "F12", "terminal"),
    ("left", "Mover janela para o monitor anterior", "<Super><Alt>h", "window previous"),
    ("right", "Mover janela para o próximo monitor", "<Super><Alt>l", "window next"),
    ("tile2", "Layout Lz de duas janelas", "<Super><Alt>2", "window tile 2"),
    ("tile3", "Layout Lz de três janelas", "<Super><Alt>3", "window tile 3"),
    ("tile4", "Layout Lz de quatro janelas", "<Super><Alt>4", "window tile 4"),
    ("center", "Centralizar a janela", "<Super><Alt>c", "window center"),
    ("above", "Alternar sempre visível", "<Super><Alt>a", "window above"),
    ("pip", "Alternar janela flutuante", "<Super><Alt>p", "window pip"),
)

WRAPPER = """#!/usr/bin/python3
# Executável gerenciado pelo Lz
import os
from pathlib import Path
import sys

data = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
sys.path.insert(0, str(data / "lz/current"))
from lz.cli import main

raise SystemExit(main())
"""
APP_ENTRY = """[Desktop Entry]
Type=Application
Name=Lz Control Center
Comment=Configurações e ferramentas do desktop Lz
Exec="{binary}" gui
Icon=preferences-system-symbolic
Terminal=false
Categories=Settings;Utility;
StartupNotify=true
"""


def owned_write(path, content, old=None, mode=0o644):
    if path.is_symlink():
        raise LzError(f"Destino simbólico: {path}.")
    if path.exists() and path.read_text() not in {content, old}:
        raise LzError(f"Arquivo existente fora do Lz: {path}.")
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_text() != content:
        with TemporaryDirectory(dir=path.parent) as temp:
            staged = Path(temp) / path.name
            staged.write_text(content)
            staged.chmod(mode)
            staged.replace(path)


def serialized(operation):
    @wraps(operation)
    def locked(*args, **kwargs):
        private_dir(STATE)
        fd = os.open(STATE / "installation.lock", os.O_CREAT | os.O_NOFOLLOW | os.O_RDWR, 0o600)
        with os.fdopen(fd, "rb") as lock:
            flock(lock, LOCK_EX)
            return operation(*args, **kwargs)
    return locked


def install_circular():
    """Adota apenas a unidade criada pelo Lz. Uma unidade local é usada como está."""
    target = UNITS / CIRCULAR_SERVICE
    if target.exists() or target.is_symlink():
        return
    result = run("systemctl", "--user", "show", "--property=LoadState", "--value",
                 CIRCULAR_SERVICE, check=False)
    if result.stdout.strip() not in {"", "not-found"}:
        return
    if not BIN.is_file():
        raise LzError("Instale o Lz na conta antes de ativar o desktop circular.")
    if read(INSTALLATION, {}).get("mode") == "minimal":
        raise LzError("O serviço circular requer a instalação completa.")
    content = files("lz").joinpath(CIRCULAR_SERVICE).read_text().replace("@LZ@", str(BIN))
    owned_write(target, content)
    try:
        run("systemctl", "--user", "daemon-reload")
    except LzError:
        remove_owned(target, content)
        raise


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
        path = f"{CUSTOM_ROOT}lz-{key}/"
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
                raise LzError("O Alt+Espaço está bloqueado pelo GNOME.")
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
        raise LzError("O GNOME está bloqueando os atalhos personalizados.")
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
    scope = {f"{CUSTOM_ROOT}lz-{identifier}/" for identifier in groups[feature]}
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
        raise LzError("Não foi possível alterar os atalhos desta função.")
    Gio.Settings.sync()


def link_release(name):
    if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9-]{4,80}", name):
        raise LzError("Identificador de instalação inválido.")
    release = APP / "releases" / name
    if release.is_symlink() or not (release / "lz/cli.py").is_file():
        raise LzError("A instalação anterior já não está disponível.")
    pointer = APP / "current"
    if pointer.exists() and not pointer.is_symlink():
        raise LzError("O caminho de instalação está ocupado.")
    with TemporaryDirectory(dir=APP) as temp:
        stage = Path(temp) / "current"
        stage.symlink_to(release)
        stage.replace(pointer)


@serialized
def switch_release(receipt):
    if receipt != read(INSTALLATION, {}):
        raise LzError("A instalação mudou. Consulte o estado antes de tentar novamente.")
    previous = receipt["previous"]
    if receipt.get("mode") != "minimal":
        snapshot("antes de reverter versão")
    link_release(previous["release"])
    switched = {**receipt, **previous, "command": CLI_NAME,
                "previous": release_record(receipt)}
    try:
        write(INSTALLATION, switched)
        if receipt.get("mode") != "minimal":
            for name in SERVICE_NAMES:
                unit("try-restart", name)
    except (LzError, OSError):
        link_release(receipt["release"])
        write(INSTALLATION, receipt)
        if receipt.get("mode") != "minimal":
            for name in SERVICE_NAMES:
                run("systemctl", "--user", "try-restart", name, check=False)
        raise
    audit("versão revertida", revision=previous["revision"])
    print(f"Lz voltou para {previous['revision']}.")


def release_record(receipt):
    return {"release": receipt["release"], "revision": receipt["revision"],
            "command": CLI_NAME}


def validate_source(source, receipt, relocate_from):
    if not receipt or receipt.get("source") == str(source):
        return
    if relocate_from is None or str(relocate_from.resolve()) != receipt.get("source"):
        raise LzError("O Lz já usa outro repositório. Informe a origem com --relocate-from.")
    revision = receipt.get("revision", "")
    if not re.fullmatch(r"[a-f0-9]{4,64}", revision) or run(
        "git", "-C", str(source), "merge-base", "--is-ancestor", revision, "HEAD", check=False,
    ).returncode != 0:
        raise LzError("O novo repositório não contém a revisão instalada.")


def remove_owned(path, content):
    if not path.is_symlink() and path.is_file() and path.read_text() == content:
        path.unlink()


def stage_release(source, revision):
    candidate = f"{revision}-{time.time_ns()}"
    private_dir(APP)
    private_dir(APP / "releases")
    dest = APP / "releases" / candidate
    dest.mkdir(mode=0o700)
    try:
        shutil.copytree(source / "lz", dest / "lz", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    except BaseException:
        shutil.rmtree(dest)
        raise
    return candidate


def same_release(source, old):
    previous = APP / "releases" / old["release"] / "lz"
    def contents(root):
        return {item.relative_to(root): item.read_bytes() for item in root.rglob("*")
                if item.is_file() and "__pycache__" not in item.parts and item.suffix != ".pyc"}
    return contents(previous) == contents(source / "lz")


@serialized
def install_minimal(source, relocate_from=None):
    if os.geteuid() == 0:
        raise LzError("Instale com a conta que vai usar o Lz.")
    source = source.resolve()
    old = read(INSTALLATION, {})
    validate_source(source, old, relocate_from)
    if old and old.get("mode") != "minimal":
        raise LzError("Esta conta já tem uma instalação completa.", hint="Use lz update para atualizá-la.")
    revision = system_revision(source)
    previous = release_record(old) if old else None
    created_wrapper = not BIN.exists()
    if old and old.get("revision") == revision and same_release(source, old):
        owned_write(BIN, WRAPPER, mode=0o755)
        link_release(old["release"])
        if old["source"] != str(source):
            write(INSTALLATION, {**old, "source": str(source)})
        print("Lz CLI já está instalado.")
        return
    candidate = stage_release(source, revision)
    try:
        owned_write(BIN, WRAPPER, mode=0o755)
        link_release(candidate)
        write(INSTALLATION, {"source": str(source), "revision": revision, "release": candidate,
                             "mode": "minimal", "command": CLI_NAME, "previous": previous})
    except (LzError, OSError):
        if previous:
            link_release(previous["release"])
        elif (APP / "current").is_symlink() and (APP / "current").readlink().name == candidate:
            (APP / "current").unlink()
        if created_wrapper:
            remove_owned(BIN, WRAPPER)
        shutil.rmtree(APP / "releases" / candidate)
        raise
    print("Lz CLI instalado na conta.")


@serialized
def install(source, relocate_from=None):
    if os.geteuid() == 0:
        raise LzError("Instale com a conta da sessão gráfica.")
    source = source.resolve()
    old = read(INSTALLATION, {})
    rev = system_revision(source)
    validate_source(source, old, relocate_from)
    prior_config = snapshot("antes de instalar ou atualizar")
    candidate = stage_release(source, rev)
    owned_write(BIN, WRAPPER, mode=0o755)
    owned_write(APPLICATIONS / "lz-control.desktop", APP_ENTRY.format(binary=BIN))
    for name in SERVICE_NAMES:
        content = (source / "services" / name).read_text().replace("@LZ@", str(BIN))
        existing = old.get("unit_files", {}).get(name)
        owned_write(UNITS / name, content, existing)
    receipt = {
        **old, "source": str(source), "revision": rev, "release": candidate, "command": CLI_NAME, "mode": "full",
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
        run("systemctl", "--user", "enable", "--now", "lz-desktop.service")
        if old:
            unit("try-restart", "lz-desktop.service")
            unit("try-restart", "lz-clipboard.service")
    except LzError:
        write(INSTALLATION, receipt)
        if old.get("release"):
            link_release(old["release"])
        raise
    write(INSTALLATION, receipt)
    audit("Lz instalado", revision=rev)
    print("Lz instalado na conta da sessão gráfica.")
    print("Atalhos:", ", ".join(receipt["shortcuts"].values()))
    if receipt["skipped"]:
        print("Atalhos já ocupados:", ", ".join(receipt["skipped"]))


def system_revision(source):
    return run("git", "-C", str(source), "rev-parse", "--short", "HEAD").stdout.strip()


@serialized
def uninstall():
    receipt = read(INSTALLATION, {})
    if not receipt:
        raise LzError("Não foi encontrada uma instalação do aplicativo Lz.")
    if receipt.get("mode") == "minimal":
        remove_owned(BIN, WRAPPER)
        INSTALLATION.unlink()
        return
    snapshot("antes de desinstalar")
    from .system import profile_off
    pending = profile_off()
    if pending:
        raise LzError("Restaure os ajustes do perfil antes da desinstalação: " + ", ".join(pending))
    for name in SERVICE_NAMES:
        run("systemctl", "--user", "disable", "--now", name, check=False)
        destination = UNITS / name
        if destination.is_file() and not destination.is_symlink() and destination.read_text() == receipt["unit_files"].get(name):
            destination.unlink()
    circular = UNITS / CIRCULAR_SERVICE
    content = files("lz").joinpath(CIRCULAR_SERVICE).read_text().replace("@LZ@", str(BIN))
    if circular.is_file() and not circular.is_symlink() and circular.read_text() == content:
        run("systemctl", "--user", "disable", "--now", CIRCULAR_SERVICE)
        remove_owned(circular, content)
    remove_shortcuts(receipt)
    from gi.repository import Gio
    from .windows import DROPDOWN_PROFILE
    profiles = Gio.Settings.new("org.gnome.Terminal.ProfilesList")
    identifiers = profiles.get_strv("list")
    if DROPDOWN_PROFILE in identifiers and profiles.get_string("default") != DROPDOWN_PROFILE:
        profiles.set_strv("list", [item for item in identifiers if item != DROPDOWN_PROFILE])
        Gio.Settings.sync()
    app = APPLICATIONS / "lz-control.desktop"
    for path, content in ((app, APP_ENTRY.format(binary=BIN)), (BIN, WRAPPER)):
        remove_owned(path, content)
    run("systemctl", "--user", "daemon-reload")
    INSTALLATION.unlink()
    audit("Lz desinstalado")
