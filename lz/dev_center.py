"""Projetos e diagnóstico de desenvolvimento local."""

import os
import re
import shlex
from pathlib import Path

from .core import HOME, LzError, config, launch, run, safe_text, save_config


def projects():
    return config()["projects"]


def add(name, path):
    name = name.strip()
    path = Path(path).expanduser().resolve()
    if not name or len(name) > 100 or not path.is_dir():
        raise LzError("Informe um nome e uma pasta de projeto existente.")
    prefs = config()
    if any(entry["name"].casefold() == name.casefold() for entry in prefs["projects"]):
        raise LzError("Já existe um projeto com este nome.")
    prefs["projects"].append({"name": name, "path": str(path)})
    save_config(prefs)


def selected(name):
    entry = next((row for row in projects() if row["name"] == name), None)
    if not entry:
        raise LzError("Projeto não encontrado.")
    path = Path(entry["path"]).expanduser().resolve()
    if not path.is_dir():
        raise LzError("A pasta do projeto não está disponível.")
    return path


def git_status(path):
    try:
        result = run("git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null",
                     "-C", str(path), "status", "--porcelain=v1", "--branch", timeout=3, check=False)
    except LzError:
        return {"branch": None, "changes": None}
    lines = result.stdout.splitlines()
    if result.returncode or not lines or not lines[0].startswith("## "):
        return {"branch": None, "changes": None}
    return {"branch": lines[0][3:], "changes": len(lines) - 1}


def list_projects(with_git=False):
    return [{**row, **git_status(Path(row["path"]).expanduser())} if with_git else row for row in projects()]


def open_project(name, editor):
    if editor not in {"code", "codium", "gnome-text-editor", "xdg-open"}:
        raise LzError("Editor não reconhecido.")
    launch([editor, str(selected(name))])


def container_list():
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    candidates = [Path(runtime) / "docker.sock"] if runtime else []
    candidates.append(Path("/var/run/docker.sock"))
    endpoint = next((path for path in candidates if path.is_socket()), None)
    if endpoint is None:
        raise LzError("Socket Docker local indisponível.")
    return run("env", "-u", "DOCKER_CONTEXT", "-u", "DOCKER_HOST", "-u", "DOCKER_TLS_VERIFY",
               "docker", "--host", "unix://" + str(endpoint), "ps", "--all",
               "--format", "table {{.Names}}\t{{.Status}}\t{{.Ports}}", timeout=5).stdout.strip()


def ssh_aliases():
    path = HOME / ".ssh/config"
    if not path.is_file():
        return []
    aliases = set()
    with path.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            try:
                words = shlex.split(line.replace("=", " ", 1), comments=True)
            except ValueError:
                continue
            if words and words[0].lower() == "host":
                aliases.update(name for name in words[1:] if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", name))
    return sorted(aliases)


def inspect(action, unit=None):
    if action == "containers":
        return container_list()
    if action == "ports":
        return run("ss", "-H", "-ltnup", timeout=4).stdout.strip()
    if action == "services":
        return run("systemctl", "--user", "list-units", "--type=service", "--state=running,failed",
                   "--no-pager", "--no-legend", timeout=4).stdout.strip()
    if action == "ssh":
        return "\n".join(ssh_aliases())
    if action == "logs":
        if not unit or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.@:-]*\.service", unit):
            raise LzError("Informe o nome da unidade de usuário, como lz-desktop.service.")
        return run("journalctl", "--user", "--unit", unit, "-n", "30", "--no-pager", timeout=4).stdout.strip()
    raise LzError("Consulta de desenvolvimento desconhecida.")


def register(item):
    commands = item.add_subparsers(dest="dev_action", metavar="ação")
    commands.add_parser("list", help="Listar projetos, branches e alterações")
    commands.add_parser("gui", help="Abrir Dev Center")
    for operation in ("add", "open"):
        command = commands.add_parser(operation)
        command.add_argument("name")
        if operation == "add":
            command.add_argument("path", type=Path)
        else:
            command.add_argument("--editor", choices=("code", "codium", "gnome-text-editor", "xdg-open"), default="code")
    for operation in ("containers", "ports", "services", "ssh", "logs"):
        command = commands.add_parser(operation)
        if operation == "logs":
            command.add_argument("unit")
    item = commands.add_parser("start", help="Executar um comando salvo no diretório do projeto")
    item.add_argument("name")
    item.add_argument("command")
    item.add_argument("--yes", action="store_true", help="Confirmar a execução do comando exibido")


def dispatch(args):
    action = args.dev_action
    if action == "list":
        from .cli import json_out
        json_out(list_projects(with_git=True))
    elif action == "add":
        add(args.name, args.path)
    elif action == "open":
        open_project(args.name, args.editor)
    elif action == "start":
        from .cli import required_confirmation
        path = selected(args.name)
        argv = config()["commands"].get(args.command)
        if not argv:
            raise LzError("Cadastre primeiro esse comando nas preferências Lz.")
        print(safe_text(str(path)))
        print(safe_text(shlex.join(argv)), flush=True)
        required_confirmation(args.yes, "Executar este comando salvo no projeto?")
        launch(argv, cwd=path)
    elif action in {None, "gui"}:
        from .productivity_ui import show_dev
        show_dev()
    else:
        print(safe_text(inspect(action, getattr(args, "unit", None))))
