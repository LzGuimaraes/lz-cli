"""Visualização da ajuda no terminal, com fallback para texto de argparse."""

import argparse
import os
import shutil
import sys
import textwrap


RESET = "\x1b[0m"
TEXT = "234;243;255"
CYAN = "100;231;240"
VIOLET = "201;172;255"
BORDER = "93;132;169"
TITLE_BG = "24;45;72"
PANEL_BG = "15;28;47"


def color(text, foreground, *, background=None, bold=False):
    prefix = "1;" if bold else ""
    style = f"{prefix}38;2;{foreground}"
    if background:
        style += f";48;2;{background}"
    return f"\x1b[{style}m{text}{RESET}"


def frame(rows, width):
    marker_width = max(len(key) for key, _ in rows)
    label_width = marker_width + 2
    body_width = width - label_width - 5
    edge = lambda text: color(text, BORDER)
    lines = [edge("╭" + "─" * (width - 2) + "╮")]
    for name, description in rows:
        wrapped = textwrap.wrap(description, body_width) or [""]
        for index, part in enumerate(wrapped):
            marker = name if index == 0 else ""
            lines.append(
                edge("│") + color(" " + marker.ljust(marker_width) + " ", CYAN, background=PANEL_BG, bold=True)
                + color("│", BORDER, background=PANEL_BG)
                + color(" " + part.ljust(body_width) + " ", TEXT, background=PANEL_BG) + edge("│")
            )
    lines.append(edge("╰" + "─" * (width - 2) + "╯"))
    return lines


def heading(title, width):
    return color(title, TEXT, bold=True) + " " + color("─" * (width - len(title) - 1), BORDER)


def render(commands, width):
    title = " lz "
    subtitle = " Ferramentas do desktop Basalto"
    return "\n".join([
        color("Uso", VIOLET, bold=True) + "  lz <comando> [opções]",
        color(title, CYAN, background=TITLE_BG, bold=True)
        + color(subtitle.ljust(width - len(title)), TEXT, background=TITLE_BG, bold=True),
        "",
        heading("Comandos", width),
        *frame(commands, width),
        heading("Opções", width),
        *frame([("-h, --help", "Mostrar esta ajuda"), ("--version", "Mostrar a versão instalada")], width),
        "",
        color("Ajuda por comando", VIOLET, bold=True) + "  lz <comando> --help",
    ]) + "\n"


class ArgumentParser(argparse.ArgumentParser):
    commands = None

    def print_help(self, file=None):
        output = file if file is not None else sys.stdout
        width = min(shutil.get_terminal_size().columns, 120)
        is_interactive = output.isatty() and os.environ.get("TERM") not in {"dumb", ""}
        if not self.commands or not is_interactive or "NO_COLOR" in os.environ or width < 42:
            super().print_help(file)
            return
        if (getattr(output, "encoding", "") or "").lower().replace("-", "") != "utf8":
            super().print_help(file)
            return
        output.write(render(self.commands, width))
