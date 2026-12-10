"""Busca local e calculadora com gramática limitada."""

import ast
import math
import operator
import os
import unicodedata
from collections import deque
from pathlib import Path
from time import monotonic

from .core import BasaltoError, HOME, config


OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
             ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
             ast.Pow: operator.pow}
IGNORED = {"node_modules", "venv", "__pycache__", "vendor", "build", "dist"}


def calculate(value):
    if len(value) > 150:
        raise BasaltoError("A expressão é longa demais.")

    def solve(node):
        if isinstance(node, ast.Constant) and type(node.value) in {int, float}:
            result = node.value
        elif isinstance(node, ast.UnaryOp) and type(node.op) in {ast.UAdd, ast.USub}:
            result = solve(node.operand) * (-1 if isinstance(node.op, ast.USub) else 1)
        elif isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
            left, right = solve(node.left), solve(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 20:
                raise BasaltoError("O expoente pode ter no máximo 20.")
            result = OPERATORS[type(node.op)](left, right)
        else:
            raise BasaltoError("Use apenas números, parênteses e operadores aritméticos.")
        if not isinstance(result, (int, float)) or not math.isfinite(result) or abs(result) > 10 ** 40:
            raise BasaltoError("O resultado ultrapassou o limite numérico.")
        return result

    try:
        result = solve(ast.parse(value.strip(), mode="eval").body)
    except (SyntaxError, ArithmeticError, RecursionError) as exc:
        raise BasaltoError("Expressão matemática inválida.") from exc
    return str(result) if isinstance(result, int) else f"{result:.12g}"


def normalize(value):
    return "".join(char for char in unicodedata.normalize("NFKD", value.casefold())
                   if not unicodedata.combining(char))


def matches(query, value):
    words = normalize(query).split()
    normalized = normalize(value)
    return all(word in normalized for word in words)


def files(query, roots=None, limit=20, deadline=.5):
    if len(query.strip()) < 2:
        return []
    if roots is None:
        roots = [
            HOME / "Documentos", HOME / "Documents", HOME / "Downloads",
            HOME / "Área de Trabalho", HOME / "Desktop", HOME / "Imagens",
        ]
        roots += [Path(entry["path"]).expanduser() for entry in config()["projects"]
                  if isinstance(entry, dict) and isinstance(entry.get("path"), str)]
    queue = deque(Path(root).expanduser() for root in roots)
    seen, found = set(), []
    end = monotonic() + deadline
    while queue and len(found) < limit and monotonic() < end:
        folder = queue.popleft()
        if folder in seen or folder.is_symlink():
            continue
        seen.add(folder)
        try:
            with os.scandir(folder) as children:
                for child in children:
                    if len(found) >= limit or monotonic() >= end:
                        break
                    if child.name.startswith(".") or child.name in IGNORED or child.is_symlink():
                        continue
                    path = Path(child.path)
                    if matches(query, child.name):
                        found.append(path)
                    if child.is_dir(follow_symlinks=False):
                        queue.append(path)
        except OSError:
            continue
    return found
