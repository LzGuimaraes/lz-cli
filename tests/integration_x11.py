"""Inspeção das interfaces e do controlador com janelas próprias."""

import os
import re
import subprocess
import sys
import time
from pathlib import Path

from PIL import ImageGrab

from basalto.control import Control
from basalto.launcher import Launcher
from basalto.ui_base import Gdk, Gtk, attach_style
from basalto.windows import Desktop


def events(duration=.25):
    until = time.monotonic() + duration
    while time.monotonic() < until:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        time.sleep(.01)


def image(window, path):
    xid = str(window.get_window().get_xid())
    info = subprocess.check_output(["xwininfo", "-id", xid], text=True)
    coords = {key: int(value) for key, value in re.findall(
        r"^\s*(Absolute upper-left [XY]|Width|Height):\s*(-?\d+)", info, flags=re.M,
    )}
    frame = subprocess.check_output(["xprop", "-id", xid, "_GTK_FRAME_EXTENTS"], text=True)
    borders = re.search(r"=\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+)", frame)
    left, right, top, bottom = tuple(map(int, borders.groups())) if borders else (0, 0, 0, 0)
    x, y = coords["Absolute upper-left X"], coords["Absolute upper-left Y"]
    ImageGrab.grab(bbox=(x + left, y + top, x + coords["Width"] - right,
                         y + coords["Height"] - bottom)).save(path)


def main(directory):
    if os.environ.get("XDG_SESSION_TYPE") != "x11":
        raise SystemExit("Execute esta inspeção numa sessão X11.")
    attach_style()
    panel = Control()
    panel.move(110, 265)
    panel.show_all()
    events(.7)
    assert panel.values["disk"].get_text().endswith("GiB")
    image(panel, directory / "controle.png")
    panel.resize(640, 495)
    events(.35)
    assert panel.nav.get_visible()
    image(panel, directory / "controle-compacto.png")
    panel.destroy()
    events()

    launcher = Launcher()
    launcher.show_all()
    events()
    image(launcher, directory / "central.png")
    launcher.entry.set_text("= 6 * 7")
    events()
    assert launcher.rows.get_row_at_index(0).result.title == "42"
    launcher.destroy()
    events()

    demo = Gtk.Window(title="Validação de geometria Basalto")
    demo.set_default_size(420, 240)
    demo.show_all()
    events()
    desktop = Desktop()
    original = desktop.active(demo.get_window().get_xid())
    desktop.set_geometry(original, (150, 330, 410, 260))
    events()
    x, y, width, height = original.get_geometry()
    assert abs(x - 150) < 16 and abs(y - 330) < 40 and abs(width - 410) < 24 and abs(height - 260) < 48, (x, y, width, height)
    desktop.above(original.get_xid())
    events()
    assert original.is_above()
    demo.destroy()
    print("GTK amplo/compacto, calculadora da central, geometria e sempre visível: OK.")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
