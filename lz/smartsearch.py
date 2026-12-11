"""Busca local por metadados e texto, com orçamento de leitura por consulta."""

import os
import re
import stat
from collections import deque
from pathlib import Path
from time import monotonic, time

from .core import HOME, LzError
from .search import IGNORED, matches, normalize

PRIVATE_NAMES = {"credentials", "credential", "secrets", "secret", "passwords", "password",
                 "private", "id_rsa", "id_ed25519", "keepass"}
PRIVATE_EXTENSIONS = {".pem", ".key", ".p12", ".pfx", ".kdbx", ".jks", ".gnupg"}
READ_LIMIT = 256 * 1024


def eligible(path, exclusions=()):
    parts = set(path.parts)
    if parts & set(exclusions):
        return False
    for part in path.parts:
        lower = part.casefold()
        if part.startswith(".") or part in IGNORED or PRIVATE_NAMES.intersection(re.split(r"[._-]", lower)):
            return False
    return path.suffix.lower() not in PRIVATE_EXTENSIONS


def file_data(path, size):
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise LzError("Selecione um arquivo regular.")
        return stream.read(size + 1)


def text_matches(path, terms):
    try:
        raw = file_data(path, READ_LIMIT)
        if len(raw) > READ_LIMIT or b"\0" in raw:
            return False
        return all(word in normalize(raw.decode("utf-8")) for word in terms)
    except (OSError, UnicodeError, LzError):
        return False


def scan(query="", *, roots=(), content=False, extensions=(), days=None, minimum=0,
         maximum=None, exclusions=(), limit=30, seconds=2):
    if limit < 1 or limit > 200 or minimum < 0 or (maximum is not None and maximum < minimum) or (
            days is not None and days < 0):
        raise LzError("Filtros inválidos de tamanho, data ou limite.")
    if content and not query.strip():
        raise LzError("Informe o texto a pesquisar.")
    if not roots:
        roots = [HOME / name for name in ("Documentos", "Documents", "Downloads", "Desktop", "Área de Trabalho")]
    pending, seen, rows = deque(), set(), []
    for raw in roots:
        folder = Path(raw).expanduser().absolute()
        if not eligible(folder, exclusions) or not folder.is_dir() or folder.resolve() != folder:
            continue
        if folder == Path("/") or folder == HOME:
            raise LzError("Escolha pastas de trabalho específicas.")
        pending.append(folder)
    extensions = {"." + item.casefold().lstrip(".") for item in extensions}
    terms = normalize(query).split()
    cutoff = time() - days * 86400 if days is not None else None
    end = monotonic() + seconds
    touched, bytes_read, limited = 0, 0, False
    while pending and not limited:
        if monotonic() > end:
            limited = True
            break
        folder = pending.popleft()
        if folder in seen:
            continue
        seen.add(folder)
        try:
            with os.scandir(folder) as iterator:
                for entry in iterator:
                    if touched >= 20000 or monotonic() > end or len(rows) >= limit:
                        limited = True
                        break
                    touched += 1
                    path = Path(entry.path)
                    if entry.is_symlink() or not eligible(path, exclusions):
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        pending.append(path)
                        continue
                    if not entry.is_file(follow_symlinks=False) or (extensions and path.suffix.casefold() not in extensions):
                        continue
                    if not content and not matches(query, path.name):
                        continue
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if info.st_size < minimum or (maximum is not None and info.st_size > maximum):
                        continue
                    if cutoff is not None and info.st_mtime < cutoff:
                        continue
                    if content:
                        if info.st_size > READ_LIMIT:
                            continue
                        if bytes_read + READ_LIMIT > 8 * 1024 * 1024:
                            limited = True
                            break
                        bytes_read += info.st_size + 1
                        if not text_matches(path, terms):
                            continue
                    rows.append({"path": str(path), "size": info.st_size, "modified": info.st_mtime})
        except OSError:
            continue
    return {"results": rows, "limited": limited, "entries_checked": touched}


def register(item):
    item.add_argument("query", nargs="?", default="")
    item.add_argument("--root", action="append", default=[], help="Pasta incluída, repetível")
    item.add_argument("--exclude", action="append", default=[], help="Nome de pasta excluída, repetível")
    item.add_argument("--content", action="store_true", help="Pesquisar dentro de texto UTF-8")
    item.add_argument("--ext", action="append", default=[], help="Extensão, repetível")
    item.add_argument("--days", type=int, help="Modificado nos últimos N dias")
    item.add_argument("--min-bytes", type=int, default=0)
    item.add_argument("--max-bytes", type=int)
    item.add_argument("--limit", type=int, default=30)


def execute(args):
    return scan(args.query, roots=args.root, content=args.content, extensions=args.ext, days=args.days,
                minimum=args.min_bytes, maximum=args.max_bytes, exclusions=args.exclude, limit=args.limit)
