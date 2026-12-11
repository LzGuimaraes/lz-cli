"""Configuração local, operações do sistema e snapshots privados."""

import copy
import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile


HOME = Path.home()
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", HOME / ".config")) / "lz"
DATA = Path(os.environ.get("XDG_DATA_HOME", HOME / ".local/share"))
STATE = Path(os.environ.get("XDG_STATE_HOME", HOME / ".local/state")) / "lz"
CONFIG_FILE = CONFIG / "config.json"
DEFAULT = {
    "projects": [],
    "commands": {},
    "clipboard": {"enabled": False, "days": 7, "items": 150},
    "terminal": {"transparency": 8, "height": 46},
    "features": {"launcher": True, "windows": True, "terminal": True, "capture": True,
                 "audio": True, "downloads": True},
    "windows": {"auto_layout": 0},
    "corners": {},
    "audio_profiles": {},
    "window_regions": {"2": [[0, 0, .5, 1], [.5, 0, .5, 1]],
                       "3": [[0, 0, .5, 1], [.5, 0, .5, .5], [.5, .5, .5, .5]],
                       "4": [[0, 0, .5, .5], [.5, 0, .5, .5], [0, .5, .5, .5], [.5, .5, .5, .5]]},
    "downloads": {"automatic": False, "minimum_age_hours": 48},
    "session": {"automatic_snapshot": False, "automatic_restore": False},
    "profiles": {"development": {"services": []}, "study": {"materials": [], "pomodoro": 25},
                 "gaming": {}, "night": {"brightness": 35, "schedule": [21, 7], "scheduled": False}},
    "provider": {"translation": []},
}

WM_KEYS = ["button-layout", "num-workspaces"]
MEDIA_ROOT = "/org/gnome/settings-daemon/plugins/media-keys/"
KEYS = {
    "/org/gnome/desktop/wm/preferences/": WM_KEYS,
    "/org/gnome/desktop/wm/keybindings/": ["activate-window-menu"],
    "/org/gnome/desktop/interface/": ["color-scheme", "accent-color", "gtk-theme", "icon-theme"],
    "/org/gnome/desktop/background/": ["picture-uri", "picture-uri-dark", "picture-options"],
    "/org/gnome/shell/extensions/user-theme/": ["name"],
    "/org/gnome/shell/extensions/dash-to-dock/": [
        "dock-position", "multi-monitor", "autohide", "intellihide", "dock-fixed", "extend-height",
        "custom-theme-shrink", "background-color", "background-opacity", "transparency-mode",
        "custom-background-color", "apply-custom-theme", "dash-max-icon-size", "always-center-icons",
        "force-straight-corner", "require-pressure-to-show", "running-indicator-style",
        "custom-theme-customize-running-dots", "custom-theme-running-dots-color",
        "custom-theme-running-dots-border-width",
    ],
    "/org/gnome/desktop/notifications/": ["show-banners"],
    "/org/gnome/settings-daemon/plugins/color/": ["night-light-enabled", "night-light-schedule-automatic",
        "night-light-schedule-from", "night-light-schedule-to"],
    "/org/gnome/terminal/legacy/": ["headerbar", "default-show-menubar"],
    MEDIA_ROOT: ["custom-keybindings"],
}

LEGACY_FILES = {
    "shell.css": DATA / "themes/Lz/gnome-shell/gnome-shell.css",
    "Lz.png": DATA / "backgrounds/Lz.png",
    "aparencia-anterior.json": DATA / "lz-desktop/preferencias-anteriores.json",
    "terminal-anterior.json": DATA / "lz-desktop/preferencias-estilo-mac.json",
    "passagem-telas.py": DATA / "passagem-telas/passagem-telas.py",
    "passagem-telas.service": CONFIG.parent / "systemd/user/passagem-telas.service",
}
PROFILE_KEYS = {
    "visible-name", "foreground-color", "background-color", "font", "palette", "bold-is-bright",
    "use-system-font", "use-theme-colors", "use-theme-transparency", "use-transparent-background",
    "background-transparency-percent", "cursor-shape", "cursor-colors-set", "cursor-background-color",
    "cursor-foreground-color", "highlight-colors-set", "highlight-background-color", "highlight-foreground-color",
}
PROFILE_PREFIX = "/org/gnome/terminal/legacy/profiles:/"
MANAGED_BLOCKS = {
    "terminal-gtk.txt": (CONFIG.parent / "gtk-3.0/gtk.css",
                         "/* Lz: Estilo do Terminal */", "/* Lz: Fim do estilo do Terminal */"),
    "terminal-zsh.txt": (HOME / ".zshrc",
                         "# Lz: Estilo do Terminal", "# Lz: Fim do estilo do Terminal"),
}


class LzError(Exception):
    def __init__(self, message, *, hint=None, status=1):
        super().__init__(message)
        self.hint = hint
        self.status = status


def safe_text(value):
    return "".join(ch if ch.isprintable() or ch in "\n\t" else "�" for ch in value)


def process_start_error(command, error):
    program = Path(command).name
    if isinstance(error, FileNotFoundError):
        return LzError(f"Programa «{program}» não encontrado.",
                       hint=f"Verifique se {program} está instalado e disponível no PATH.")
    if isinstance(error, PermissionError):
        return LzError(f"Permissão negada ao executar «{program}».",
                       hint="Confira as permissões de execução do programa.")
    return LzError(f"Não foi possível iniciar «{program}»: {error.strerror or type(error).__name__}.")


def run(*args, timeout=8, check=True):
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise LzError(f"«{Path(args[0]).name}» excedeu o limite de {timeout:g} s.",
                      hint="Verifique se o programa está respondendo antes de tentar novamente.") from exc
    except OSError as exc:
        raise process_start_error(args[0], exc) from exc
    if check and result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        message = f"«{Path(args[0]).name}» terminou com código {result.returncode}."
        if detail:
            message += f" {detail.splitlines()[-1]}"
        raise LzError(message)
    return result


def read(path, default=None, *, required=False):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        if required:
            raise LzError(f"Arquivo não encontrado: {path}.",
                          hint="Confira o nome e o caminho do arquivo.") from exc
        return copy.deepcopy(default)
    except json.JSONDecodeError as exc:
        raise LzError(f"JSON inválido em {path}, linha {exc.lineno}, coluna {exc.colno}.",
                      hint="Corrija a sintaxe do arquivo e tente novamente.") from exc
    except UnicodeDecodeError as exc:
        raise LzError(f"O arquivo {path} não está em UTF-8.",
                      hint="Salve o arquivo em UTF-8 antes de usá-lo no Lz.") from exc
    except OSError as exc:
        raise LzError(f"Não foi possível ler {path}: {exc.strerror or type(exc).__name__}.",
                      hint="Confira se o caminho aponta para um arquivo legível.") from exc


def private_dir(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.is_symlink() or path.stat().st_uid != os.getuid():
        raise LzError(f"Diretório privado inválido: {path}")
    path.chmod(0o700)


def export_json(path, data):
    content = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def write(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(data, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def merged(default, current):
    if not isinstance(current, dict):
        return copy.deepcopy(default)
    result = copy.deepcopy(default)
    for key, item in current.items():
        if isinstance(result.get(key), dict) and result[key]:
            result[key] = merged(result[key], item)
        else:
            result[key] = item
    return result


def config():
    current = read(CONFIG_FILE, {})
    try:
        validate_config(current)
    except LzError as exc:
        raise LzError(str(exc), hint=f"Revise o arquivo {CONFIG_FILE}.") from exc
    return merged(DEFAULT, current)


def validate_config(settings):
    if not isinstance(settings, dict):
        raise LzError("A configuração precisa ser um objeto JSON.")
    validate_config_fields(settings, DEFAULT)
    if any(not isinstance(item, dict) or not all(isinstance(item.get(key), str) for key in ("name", "path"))
           for item in settings.get("projects", [])):
        raise LzError("Cada projeto requer nome e caminho.")
    if any(not isinstance(argv, list) or not argv or not all(isinstance(arg, str) for arg in argv)
           for argv in settings.get("commands", {}).values()):
        raise LzError("Cada comando requer uma lista de programa e argumentos.")


def validate_config_fields(settings, defaults, prefix=""):
    types = {dict: "um objeto JSON", list: "uma lista JSON", bool: "true ou false"}
    for key, value in settings.items():
        expected = defaults.get(key)
        kind = type(expected)
        name = prefix + key
        if kind in types and not isinstance(value, kind):
            raise LzError(f"O campo «{name}» deve conter {types[kind]}.")
        if kind is dict:
            validate_config_fields(value, expected, name + ".")
        if kind is int:
            try:
                int(value)
            except (TypeError, ValueError, OverflowError) as exc:
                raise LzError(f"O campo «{name}» deve conter um número.") from exc


def save_config(settings):
    validate_config(settings)
    private_dir(CONFIG)
    write(CONFIG_FILE, settings)


def require_feature(name):
    if not config()["features"].get(name, True):
        raise LzError(f"Recurso «{name}» desativado na configuração.",
                      hint=f"Use lz enable {name} para ativá-lo.")


def import_config(incoming):
    if not isinstance(incoming, dict):
        raise LzError("O arquivo precisa conter um objeto JSON.")
    previous = config()
    for group in ("downloads", "session", "clipboard", "corners"):
        incoming[group] = previous[group]
    supplied = incoming.setdefault("profiles", {})
    if not isinstance(supplied, dict):
        raise LzError("A seção de perfis precisa ser um objeto JSON.")
    for profile in ("development", "night"):
        supplied[profile] = previous["profiles"][profile]
    validate_config(incoming)
    snapshot("antes de importar")
    save_config(incoming)


def audit(event, **data):
    private_dir(STATE)
    entry = {"time": datetime.now(timezone.utc).isoformat(), "event": event, **data}
    path = STATE / "historico.jsonl"
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as stream:
        stream.write(json.dumps(entry, ensure_ascii=False) + "\n")


def unit(action, name):
    if not re.fullmatch(r"[A-Za-z0-9_.@-]+\.(service|timer)", name) or name.startswith("-"):
        raise LzError("Nome de serviço inválido.")
    return run("systemctl", "--user", action, name)


def launch(argv, *, cwd=None):
    if not isinstance(argv, list) or not argv or not all(isinstance(arg, str) and "\0" not in arg for arg in argv):
        raise LzError("Configure um programa e seus argumentos em uma lista.")
    try:
        return subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as exc:
        raise process_start_error(argv[0], exc) from exc


def valid_setting(key):
    if any(key.startswith(prefix) and key[len(prefix):] in names for prefix, names in KEYS.items()):
        return True
    profile = re.fullmatch(re.escape(PROFILE_PREFIX) + r":[a-f0-9-]{36}/([a-z0-9-]+)", key)
    if profile:
        return profile.group(1) in PROFILE_KEYS
    return bool(re.fullmatch(re.escape(MEDIA_ROOT) + r"custom-keybindings/lz-[a-z0-9-]+/(?:name|command|binding)", key))


def store_block(source, start, end):
    if not source.is_file() or source.is_symlink():
        return None
    original = source.read_text()
    first, last = original.find(start), original.find(end)
    if 0 <= first < last:
        return original[first:last + len(end)]
    return None


def desktop_snapshot():
    settings = {}
    for prefix, names in KEYS.items():
        for name in names:
            key = prefix + name
            settings[key] = run("dconf", "read", key, check=False).stdout.strip() or None
    for entry in run("dconf", "list", PROFILE_PREFIX, check=False).stdout.splitlines():
        if not re.fullmatch(r":[a-f0-9-]{36}/", entry):
            continue
        prefix = PROFILE_PREFIX + entry
        title = run("dconf", "read", prefix + "visible-name", check=False).stdout.strip()
        if title in {"'Lz'", "'Lz flutuante'"}:
            for name in sorted(PROFILE_KEYS):
                settings[prefix + name] = run("dconf", "read", prefix + name, check=False).stdout.strip() or None
    for shortcut in ("launcher", "terminal", "left", "right", "tile2", "tile3", "tile4", "center", "above", "pip", "intelligence"):
        path = MEDIA_ROOT + f"custom-keybindings/lz-{shortcut}/"
        for name in ("name", "binding", "command"):
            value = run("dconf", "read", path + name, check=False).stdout.strip()
            if value:
                settings[path + name] = value
    return settings


def snapshot(label="manual", root=None):
    target = root or STATE / "backups"
    private_dir(target)
    identity = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    folder = target / identity
    private_dir(folder)
    settings = desktop_snapshot() if shutil.which("dconf") else {}
    files = []
    for name, source in LEGACY_FILES.items():
        if source.is_file() and not source.is_symlink():
            shutil.copyfile(source, folder / name)
            (folder / name).chmod(0o600)
            files.append(name)
    for name, (source, start, end) in MANAGED_BLOCKS.items():
        block = store_block(source, start, end)
        if block:
            (folder / name).write_text(block)
            (folder / name).chmod(0o600)
            files.append(name)
    write(folder / "snapshot.json", {
        "version": 1, "label": label, "config": config(), "settings": settings, "files": files,
    })
    audit("snapshot", id=identity, label=label)
    return folder


def backups():
    root = STATE / "backups"
    if not root.is_dir():
        return []
    return sorted((folder for folder in root.iterdir()
                   if not folder.is_symlink() and (folder / "snapshot.json").is_file()), reverse=True)


def restore(identity, desktop=False):
    if not re.fullmatch(r"\d{8}T\d{12}Z", identity):
        raise LzError("Identificador de snapshot inválido.")
    folder = STATE / "backups" / identity
    if folder.is_symlink() or not folder.is_dir():
        raise LzError("Snapshot não encontrado.")
    data = read(folder / "snapshot.json")
    if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("config"), dict):
        raise LzError("Formato de snapshot incompatível.")
    settings = data.get("settings", {})
    if desktop:
        if settings and not shutil.which("dconf"):
            raise LzError("Instale dconf para restaurar as preferências gráficas do snapshot.")
        if not isinstance(settings, dict) or any(
            not valid_setting(key) or (value is not None and not isinstance(value, str))
            for key, value in settings.items()
        ):
            raise LzError("Snapshot contém preferências fora do Lz.")
        if any(name not in LEGACY_FILES | MANAGED_BLOCKS or not (folder / name).is_file() or (folder / name).is_symlink()
               for name in data.get("files", [])):
            raise LzError("Snapshot contém um arquivo inválido.")
    previous = snapshot("antes de restaurar")
    save_config(data["config"])
    if desktop:
        for name in data.get("files", []):
            if name in MANAGED_BLOCKS:
                path, start, end = MANAGED_BLOCKS[name]
                if path.is_symlink():
                    raise LzError(f"Destino simbólico: {path.name}.")
                block = (folder / name).read_text()
                if not block.startswith(start) or not block.endswith(end):
                    raise LzError("Bloco de tema inválido neste snapshot.")
                # A configuração do shell é código. Restaurar somente blocos capturados por esta instalação.
                if name == "terminal-zsh.txt":
                    scope = r"# Lz: Estilo do Terminal\nif \[\[ \$TERM == xterm\* && -n \$\{GNOME_TERMINAL_SCREEN-\} \]\]; then\n    PROMPT='[^'\n]*'\nfi\n# Lz: Fim do estilo do Terminal"
                    if not re.fullmatch(scope, block) or "$" in block.split("PROMPT=", 1)[1] or "`" in block:
                        raise LzError("O bloco de prompt não corresponde à configuração Lz.")
                current = path.read_text() if path.is_file() else ""
                previous_block = store_block(path, start, end)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(current.replace(previous_block, block, 1) if previous_block else current + "\n" + block + "\n")
                continue
            if name not in {"shell.css", "Lz.png"}:
                continue
            dest = LEGACY_FILES[name]
            if dest.is_symlink():
                raise LzError("A restauração encontrou um destino simbólico.")
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(folder / name, dest)
        for key, value in settings.items():
            if value is None:
                run("dconf", "reset", key)
            else:
                run("dconf", "write", key, value)
    audit("restore", id=identity, previous=previous.name, desktop=desktop)
    return previous
