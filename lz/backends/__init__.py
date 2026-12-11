"""Seleção de backend para recursos sujeitos ao protocolo gráfico."""

import os


def session():
    declared = os.environ.get("XDG_SESSION_TYPE", "").lower()
    if declared in {"x11", "wayland"}:
        return declared
    if declared and declared not in {"unspecified", "tty"}:
        return "desconhecido"
    if os.environ.get("WAYLAND_DISPLAY"):
        return "wayland"
    return "x11" if os.environ.get("DISPLAY") else "desconhecido"


def x11():
    return session() == "x11"


def gnome():
    return "gnome" in os.environ.get("XDG_CURRENT_DESKTOP", "").lower().split(":")
