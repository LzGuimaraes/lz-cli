"""Visualização da ajuda no terminal, com fallback para texto de argparse."""

import argparse
import os
import re
import shutil
import sys
import textwrap
from difflib import get_close_matches

from . import CLI_NAME


RESET = "\x1b[0m"
TEXT = "197;208;223"
CYAN = "118;224;209"
MUTED = "137;161;185"
BORDER = "82;112;139"
CATEGORIES = (
    ("SISTEMA", ("status", "doctor", "monitor", "platform")),
    ("PERFIS", ("dev", "study", "gaming", "night")),
    ("PRODUTIVIDADE", ("launcher", "gui", "terminal", "capture", "timer", "clipboard", "ai",
                       "search", "versions", "notes", "dev-center")),
    ("MANUTENÇÃO", ("backup", "restore", "export", "import", "clean", "enable", "disable", "install",
                   "uninstall", "update", "rollback", "config")),
    ("JANELAS E SESSÃO", ("window", "session")),
    ("FERRAMENTAS DA CLI", ("help", "daemon")),
)


def color(text, foreground, *, bold=False):
    prefix = "1;" if bold else ""
    style = f"{prefix}38;2;{foreground}"
    return f"\x1b[{style}m{text}{RESET}"


def frame(title, rows, width, marker_width):
    body_width = width - marker_width - 7
    edge = lambda text: color(text, BORDER)
    caption = f" {title} "
    lines = [edge("╭─") + color(caption, TEXT, bold=True)
             + edge("─" * (width - len(caption) - 3) + "╮")]
    for name, description in rows:
        wrapped = textwrap.wrap(description, body_width) or [""]
        for index, part in enumerate(wrapped):
            marker = name if index == 0 else ""
            lines.append(edge("│") + color(" " + marker.ljust(marker_width) + " ", CYAN, bold=True)
                         + edge("│") + color(" " + part.ljust(body_width) + " ", TEXT) + edge("│"))
    lines.append(edge("╰" + "─" * (width - 2) + "╯"))
    return lines


def grouped(commands):
    remaining = dict(commands)
    for category, names in CATEGORIES:
        matches = [(name, remaining.pop(name)) for name in names if name in remaining]
        if matches:
            yield category, matches
    if remaining:
        yield "OUTROS COMANDOS", list(remaining.items())


def columns(sections, width):
    marker_width = max(len(name) for _, rows in sections for name, _ in rows)
    if width < 92:
        for title, rows in sections:
            yield from frame(title, rows, width, marker_width)
        return
    gap = 3
    left_width = (width - gap) // 2
    right_width = width - gap - left_width
    for index in range(0, len(sections), 2):
        title, rows = sections[index]
        left = frame(title, rows, left_width, marker_width)
        if index + 1 == len(sections):
            yield from left
            break
        title, rows = sections[index + 1]
        right = frame(title, rows, right_width, marker_width)
        for line in range(max(len(left), len(right))):
            if line < len(right):
                first = left[line] if line < len(left) else " " * left_width
                yield first + " " * gap + right[line]
            else:
                yield left[line]


def render(commands, width):
    title = color(CLI_NAME.capitalize(), CYAN, bold=True)
    signature = color("DESKTOP TOOLKIT / LZ CLI", MUTED)
    usage = color("Uso", TEXT, bold=True) + "  lz <comando> [opções]"
    return "\n".join([
        title + "  " + signature, usage, "",
        *columns(list(grouped(commands)), width), "",
        color("Opções", TEXT, bold=True) + "  " + color("-h, --help · --version · --debug", CYAN),
        color("Use", MUTED) + " " + color("lz <comando> --help", CYAN) + color(" para mais informações.", MUTED)
        if width >= 50 else color("Ajuda", MUTED) + "  lz <comando> --help",
    ]) + "\n"


class ArgumentParser(argparse.ArgumentParser):
    commands = None
    context = None

    def error(self, message):
        active = self.context or self
        hint = "Use lz help para listar os comandos." if active.commands else f"Use {active.prog} --help."
        choice = re.fullmatch(r"argument ([^:]+): invalid choice: (.+?) \(choose from (.+)\)", message)
        if choice:
            argument, value, choices = choice.groups()
            if self.commands and argument == "comando":
                command = value.strip("'\"")
                message = f"Comando desconhecido: {value}."
                matches = get_close_matches(command, [name for name, _ in self.commands], n=1, cutoff=.6)
                if matches:
                    hint = f"Você quis dizer «lz {matches[0]}»?"
            else:
                message = f"Valor inválido para {argument}: {value}. Opções: {choices}."
        else:
            message = message.replace("unrecognized arguments:", "Argumentos não reconhecidos:", 1)
            message = message.replace("the following arguments are required:", "Argumentos obrigatórios ausentes:", 1)
            message = message.replace("expected one argument", "informe um valor", 1)
            message = message.replace("invalid int value:", "esperado um número inteiro, recebido:", 1)
            message = message.replace("not allowed with argument", "incompatível com", 1)
        usage = active.format_usage().removeprefix("usage: ")
        message = "".join(char if char.isprintable() else " " for char in message)
        usage = usage.rstrip()
        self.exit(2, f"{active.prog}: {message}\nUso: {usage}\nDica: {hint}\n")

    def print_help(self, file=None):
        output = file if file is not None else sys.stdout
        width = min(shutil.get_terminal_size().columns, 160)
        is_interactive = output.isatty() and os.environ.get("TERM") not in {"dumb", ""}
        if not self.commands or not is_interactive or "NO_COLOR" in os.environ or width < 42:
            super().print_help(file)
            return
        if (getattr(output, "encoding", "") or "").lower().replace("-", "") != "utf8":
            super().print_help(file)
            return
        output.write(render(self.commands, width))
