"""Versões locais de arquivos escolhidos explicitamente."""

import difflib
import hashlib
import os
import re
import shutil
from contextlib import contextmanager
from fcntl import LOCK_EX, flock
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import time, time_ns

from .core import STATE, LzError, private_dir
from .smartsearch import eligible, file_data

ROOT = STATE / "versions"
MAX_FILE = 4 * 1024 * 1024
MAX_TOTAL = 64 * 1024 * 1024
KEEP = 10
DAYS = 30
IDENTITY = re.compile(r"\d{19,20}-[a-f0-9]{16}")


def source_path(path):
    path = Path(path).expanduser().absolute()
    if path.resolve() != path or not eligible(path):
        raise LzError("Selecione um arquivo fora de pastas ocultas e sensíveis, sem links simbólicos.")
    return path


def folder(path):
    return ROOT / hashlib.sha256(os.fsencode(source_path(path))).hexdigest()


@contextmanager
def locked():
    private_dir(ROOT)
    fd = os.open(ROOT / ".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "rb") as handle:
        flock(handle, LOCK_EX)
        yield


def revisions(target):
    if not target.is_dir() or target.is_symlink():
        return []
    return sorted((item for item in target.iterdir() if IDENTITY.fullmatch(item.name) and item.is_file()
                   and not item.is_symlink()), reverse=True)


def list_versions(path):
    return [{"id": item.name, "bytes": item.stat().st_size, "saved_at": int(item.name.split("-")[0]) / 1e9}
            for item in revisions(folder(path))]


def prune(target):
    cutoff = time() - DAYS * 86400
    oldest = []
    for child in ROOT.iterdir():
        for index, item in enumerate(revisions(child)):
            if item.stat().st_mtime < cutoff or (child == target and index >= KEEP):
                item.unlink()
            else:
                oldest.append(item)
    used = sum(path.stat().st_size for path in oldest)
    for item in sorted(oldest, key=lambda path: path.name):
        if used <= MAX_TOTAL:
            break
        used -= item.stat().st_size
        item.unlink()


def save(path):
    path = source_path(path)
    raw = file_data(path, MAX_FILE)
    if len(raw) > MAX_FILE:
        raise LzError("O arquivo excede 4 MiB.")
    digest = hashlib.sha256(raw).hexdigest()[:16]
    target = folder(path)
    with locked():
        private_dir(target)
        existing = revisions(target)
        if existing and existing[0].name.endswith("-" + digest):
            prune(target)
            if existing[0].exists():
                return existing[0].name
        name = f"{time_ns()}-{digest}"
        temporary = None
        try:
            with NamedTemporaryFile(dir=target, delete=False) as handle:
                temporary = Path(handle.name)
                handle.write(raw)
            temporary.replace(target / name)
        finally:
            if temporary:
                temporary.unlink(missing_ok=True)
        prune(target)
        return name


def version(path, identity):
    if not IDENTITY.fullmatch(identity):
        raise LzError("Identificador de versão inválido.")
    file = folder(path) / identity
    if not file.is_file() or file.is_symlink() or file.parent.is_symlink():
        raise LzError("A versão solicitada não está disponível.")
    return file


def compare(path, first, last):
    with locked():
        try:
            files = [version(path, name) for name in (first, last)]
            if any(item.stat().st_size > 512 * 1024 for item in files):
                raise LzError("Compare textos de até 512 KiB ou extraia as versões para comparação externa.")
            a, b = (item.read_text(encoding="utf-8").splitlines(True) for item in files)
        except UnicodeError:
            raise LzError("A comparação requer versões em texto UTF-8.") from None
    return "".join(difflib.unified_diff(a, b, fromfile=first, tofile=last))


def restore(path, identity, destination):
    with locked():
        source = version(path, identity)
        fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        try:
            with os.fdopen(fd, "wb") as out, source.open("rb") as content:
                shutil.copyfileobj(content, out)
        except BaseException:
            destination.unlink(missing_ok=True)
            raise
    return destination


def register(item):
    item.add_argument("action", choices=("save", "list", "diff", "restore"))
    item.add_argument("path", type=Path)
    item.add_argument("ids", nargs="*")
    item.add_argument("--to", type=Path, help="Novo arquivo para recuperar o conteúdo")


def execute(args):
    count = {"save": 0, "list": 0, "diff": 2, "restore": 1}[args.action]
    if len(args.ids) != count or bool(args.to) != (args.action == "restore"):
        raise LzError("Confira os IDs e o destino exigidos pela ação.", hint="Use lz versions --help.", status=2)
    if args.action == "save":
        return save(args.path)
    if args.action == "list":
        return list_versions(args.path)
    if args.action == "diff":
        return compare(args.path, *args.ids)
    return str(restore(args.path, args.ids[0], args.to))
