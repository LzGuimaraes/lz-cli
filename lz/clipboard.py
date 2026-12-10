"""Histórico local com prazo, limite e filtros de privacidade."""

import hashlib
import json
import re
import sqlite3
import time
from contextlib import contextmanager
from xml.etree import ElementTree

from .core import LzError, STATE, config, private_dir, save_config


MAX_TEXT = 256 * 1024
MAX_IMAGE = 3 * 1024 * 1024
FORMATS = ("json", "xml", "sql", "upper", "lower", "trim")
PRIVATE_TARGETS = ("password", "secret", "concealed", "keepass", "1password", "bitwarden",
                   "sensitive", "x-kde-passwordmanagerhint")
SENSITIVE = re.compile(
    r"(?i)BEGIN (?:[A-Z]+ )?PRIVATE KEY|(?:password|passwd|senha|secret|token|api[_-]?key)\s*[:=]"
    r"|\b(?:bearer\s+[a-z0-9._~-]+|sk-(?:proj-)?[a-z0-9_-]{12,}|gh[pousr]_[a-z0-9]{12,}|"
    r"github_pat_[a-z0-9_]{12,}|AKIA[A-Z0-9]{16}|xox[baprs]-[a-z0-9-]{10,})"
    r"|\beyJ[a-z0-9_-]{8,}\.[a-z0-9_-]{8,}\.[a-z0-9_-]{8,}"
    r"|[a-z][a-z0-9+.-]*://[^\s/:]+:[^\s@]+@"
)


def private_text(value):
    if SENSITIVE.search(value):
        return True
    compact = value.strip()
    if re.fullmatch(r"[\w+\-/.=!$%^&*#?@]{18,}", compact) and (
        len(set(compact)) > 12 and re.search(r"\d", compact) and re.search(r"[A-Za-z]", compact)
    ):
        return True
    if re.fullmatch(r"(?:\d[ -]?){13,19}", compact):
        digits = [int(digit) for digit in re.sub(r"\D", "", compact)][::-1]
        return sum(digit if i % 2 == 0 else (2 * digit - 9 if digit > 4 else 2 * digit)
                   for i, digit in enumerate(digits)) % 10 == 0
    return False


@contextmanager
def database():
    private_dir(STATE)
    path = STATE / "clipboard.sqlite"
    if path.is_symlink():
        raise LzError("O banco do clipboard precisa ser um arquivo local.")
    path.touch(mode=0o600, exist_ok=True)
    path.chmod(0o600)
    connection = sqlite3.connect(path, timeout=2)
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA secure_delete = ON")
        connection.execute("""CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY, digest TEXT UNIQUE, kind TEXT, value BLOB, preview TEXT,
            copied INTEGER, pinned INTEGER NOT NULL DEFAULT 0
        )""")
        with connection:
            yield connection
    finally:
        connection.close()


def prune(db, settings):
    days = max(1, min(90, int(settings["days"])))
    maximum = max(10, min(500, int(settings["items"])))
    db.execute("DELETE FROM items WHERE pinned = 0 AND copied < ?", (int(time.time()) - 86400 * days,))
    db.execute("""DELETE FROM items WHERE pinned = 0 AND id IN (
        SELECT id FROM items WHERE pinned = 0 ORDER BY copied DESC, id DESC LIMIT -1 OFFSET ?
    )""", (maximum,))


def record(kind, value, settings=None):
    prefs = settings or config()["clipboard"]
    if not prefs["enabled"] or kind not in {"text", "image"}:
        return False
    if kind == "text":
        raw = value.encode("utf-8")
        if not value.strip() or len(raw) > MAX_TEXT or private_text(value):
            return False
        payload, preview = value, " ".join(value.split())[:180]
    else:
        raw = bytes(value)
        if not raw or len(raw) > MAX_IMAGE:
            return False
        payload, preview = raw, "Imagem copiada"
    digest = hashlib.sha256(kind.encode() + raw).hexdigest()
    with database() as db:
        db.execute("""INSERT INTO items(digest, kind, value, preview, copied) VALUES(?, ?, ?, ?, ?)
                   ON CONFLICT(digest) DO UPDATE SET copied=excluded.copied""",
                   (digest, kind, payload, preview, int(time.time())))
        prune(db, prefs)
    return True


def search(query="", limit=30):
    with database() as db:
        prune(db, config()["clipboard"])
        return [dict(row) for row in db.execute(
            """SELECT id,kind,preview,copied,pinned FROM items WHERE instr(lower(preview), lower(?)) > 0
            ORDER BY pinned DESC, copied DESC, id DESC LIMIT ?""", (query, limit),
        )]


def require_item(row, identity):
    if row is None:
        raise LzError(f"Item {identity} não encontrado no histórico.",
                      hint="Use lz clipboard search para consultar os IDs disponíveis.")
    return row


def detail(identity):
    with database() as db:
        row = db.execute("SELECT * FROM items WHERE id = ?", (identity,)).fetchone()
    return dict(require_item(row, identity))


def pin(identity):
    with database() as db:
        count = db.execute("SELECT count(*) FROM items WHERE pinned = 1").fetchone()[0]
        row = db.execute("SELECT pinned FROM items WHERE id = ?", (identity,)).fetchone()
        if not require_item(row, identity)[0] and count >= 50:
            raise LzError("O limite é de 50 favoritos.")
        db.execute("UPDATE items SET pinned = 1-pinned WHERE id = ?", (identity,))


def clear():
    with database() as db:
        db.execute("DELETE FROM items")


def prune_expired():
    if (STATE / "clipboard.sqlite").is_file():
        with database() as db:
            prune(db, config()["clipboard"])


def enabled(active):
    prefs = config()
    prefs["clipboard"]["enabled"] = active
    save_config(prefs)


def format_text(value, mode):
    try:
        if mode == "json":
            return json.dumps(json.loads(value), ensure_ascii=False, indent=2)
        if mode == "xml":
            if re.search(r"<!\s*(DOCTYPE|ENTITY)", value, re.IGNORECASE):
                raise LzError("O formatador XML aceita documentos sem DTD ou entidades.")
            parsed = ElementTree.fromstring(value, parser=ElementTree.XMLParser(
                target=ElementTree.TreeBuilder(insert_comments=True, insert_pis=True),
            ))
            if any(element.text and element.text.strip() and len(element) for element in parsed.iter()):
                raise LzError("O XML possui conteúdo misto. A formatação alteraria espaços significativos.")
            if any(child.tail and child.tail.strip() for child in parsed.iter()):
                raise LzError("O XML possui conteúdo misto. A formatação alteraria espaços significativos.")
            ElementTree.indent(parsed)
            return ElementTree.tostring(parsed, encoding="unicode")
        if mode == "sql":
            return format_sql(value)
        if mode == "upper":
            return value.upper()
        if mode == "lower":
            return value.lower()
        if mode == "trim":
            return "\n".join(line.rstrip() for line in value.strip().splitlines())
    except (ValueError, ElementTree.ParseError) as exc:
        raise LzError(f"Texto inválido para {mode}.") from exc
    raise LzError("Transformação desconhecida.")


SQL_TOKEN = re.compile(
    r"--[^\n]*|/\*[\s\S]*?\*/|'(?:''|[^'])*'|\"(?:\"\"|[^\"])*\"|"
    r"`(?:``|[^`])*`|\[[^\]]*\]|[A-Za-z_][A-Za-z_0-9]*|\s+|.", re.DOTALL,
)


def format_sql(value):
    if re.search(r"\$[A-Za-z_0-9]*\$|\\['\"]", value):
        raise LzError("O formatador SQL básico preserva apenas literais com aspas padrão.")
    starts = {"SELECT", "FROM", "WHERE", "HAVING", "LIMIT", "OFFSET", "JOIN",
              "UNION", "VALUES", "RETURNING", "SET"}
    keywords = starts | {"AS", "AND", "OR", "IN", "IS", "NOT", "NULL", "DISTINCT",
                         "GROUP", "ORDER", "BY", "INSERT", "INTO", "UPDATE", "DELETE",
                         "ASC", "DESC", "INNER", "LEFT", "RIGHT", "OUTER", "ON"}
    pieces = []
    depth = 0
    for match in SQL_TOKEN.finditer(value.strip()):
        token = match.group()
        upper = token.upper()
        if token == "(":
            depth += 1
        elif token == ")":
            depth -= 1
        if upper in starts | {"GROUP", "ORDER"} and depth == 0 and pieces and pieces[-1].isspace():
            if not (upper == "JOIN" and len(pieces) > 1 and pieces[-2] in {"INNER", "LEFT", "RIGHT", "OUTER"}):
                pieces[-1] = "\n"
        pieces.append(upper if upper in keywords else token)
    return "".join(pieces)


def clipboard_object(selection=None):
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, Gtk
    if not Gtk.init_check()[0]:
        raise LzError("A área de transferência precisa da sessão gráfica.")
    return Gtk.Clipboard.get(Gdk.Atom.intern(selection, False) if selection else Gdk.SELECTION_CLIPBOARD)


def copy_text(value):
    clipboard = clipboard_object()
    clipboard.set_text(value, -1)
    clipboard.store()


def copy_item(identity):
    item = detail(identity)
    if item["kind"] == "text":
        copy_text(item["value"])
    else:
        from gi.repository import GdkPixbuf
        loader = GdkPixbuf.PixbufLoader.new_with_type("png")
        loader.write(item["value"])
        loader.close()
        clipboard = clipboard_object()
        clipboard.set_image(loader.get_pixbuf())
        clipboard.store()


def watch(selection=None):
    import os
    if os.environ.get("XDG_SESSION_TYPE") != "x11":
        raise LzError("A leitura global do clipboard requer X11 nesta versão.")
    clipboard = clipboard_object(selection)
    from gi.repository import GLib
    serial = 0

    def changed(clip, _event):
        nonlocal serial
        serial += 1
        generation = serial
        if not config()["clipboard"]["enabled"]:
            return

        def targets(owner, atoms, *_):
            if generation != serial or not atoms:
                return
            names = {atom.name().lower() for atom in atoms}
            if any(hint in name for hint in PRIVATE_TARGETS for name in names):
                return
            if names.intersection({"text/uri-list", "x-special/gnome-copied-files"}):
                return

            def text_ready(_clipboard, value, *_):
                if value is not None and generation == serial:
                    record("text", value)

            def image_ready(_clipboard, image, *_):
                if image is not None and generation == serial and image.get_width() * image.get_height() <= 8_000_000:
                    saved, data = image.save_to_bufferv("png", [], [])
                    if saved:
                        record("image", data)

            if "image/png" in names or any(name.startswith("image/") for name in names):
                owner.request_image(image_ready)
            elif names.intersection({"utf8_string", "text/plain", "text/plain;charset=utf-8", "string"}):
                owner.request_text(text_ready)

        clip.request_targets(targets)

    clipboard.connect("owner-change", changed)
    GLib.MainLoop().run()
