"""Anotações privadas com edição Markdown e exportação explícita."""

import os
import re
from contextlib import contextmanager
from fcntl import LOCK_EX, flock
from uuid import uuid4

from .core import LzError, STATE, private_dir, read, write
from .search import matches

ROOT = STATE / "notes"
MAX_BODY = 256 * 1024


def path_for(identity):
    if not re.fullmatch(r"[a-f0-9]{32}", identity):
        raise LzError("Identificador da nota inválido.")
    path = ROOT / (identity + ".json")
    if path.is_symlink():
        raise LzError("A nota aponta para um destino simbólico.")
    return path


@contextmanager
def locked():
    private_dir(ROOT)
    fd = os.open(ROOT / ".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "rb") as handle:
        flock(handle, LOCK_EX)
        yield


def save(identity, text, pinned=False, previous=None):
    if len(text.encode()) > MAX_BODY:
        raise LzError("A nota deve ter até 256 KiB.")
    identity = identity or uuid4().hex
    with locked():
        path = path_for(identity)
        if read(path) != previous:
            raise LzError("A nota mudou em outra janela. Abra a nova versão antes de editar.")
        data = {"id": identity, "text": text, "pinned": bool(pinned)}
        write(path, data)
    return data


def find(query=""):
    if ROOT.is_symlink() or not ROOT.is_dir():
        return []
    rows = []
    for path in sorted(ROOT.glob("*.json"), key=lambda item: item.stat(follow_symlinks=False).st_mtime, reverse=True):
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_BODY * 6 + 1024:
            continue
        note = read(path)
        if not isinstance(note, dict) or not isinstance(note.get("text"), str) or note.get("id") != path.stem:
            continue
        if matches(query, note["text"]):
            rows.append(note)
    return sorted(rows, key=lambda row: bool(row.get("pinned")), reverse=True)


def export(note, target):
    fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(note["text"])
    except BaseException:
        target.unlink(missing_ok=True)
        raise
