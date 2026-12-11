"""Mede a montagem de janelas GTK em uma tela de testes, com HOME temporário."""

import argparse
import gc
import json
import os
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import psutil


def pump(gtk):
    while gtk.events_pending():
        gtk.main_iteration_do(False)


def map_window(factory, gtk):
    start = time.perf_counter()
    window = factory()
    window.move(8, 8)
    window.show_all()
    limit = time.monotonic() + 3
    while not window.get_mapped() and time.monotonic() < limit:
        pump(gtk)
    assert window.get_mapped(), "A janela GTK não foi mapeada."
    pump(gtk)
    return window, round((time.perf_counter() - start) * 1000, 1)


def measure(common, screenshots):
    from lz.control import Control
    from lz.launcher import Launcher
    from lz.ui_base import GLib, Gdk, Gtk, attach_style
    attach_style()
    targets = {"control": Control, "launcher": Launcher}
    if not common:
        from lz.ai.window import Assistant
        from lz.installer_ui import Installer
        from lz.productivity_ui import Notes
        targets.update(intelligence=Assistant, installer=lambda: Installer(Path.cwd()), notes=lambda: Notes().view)
    process = psutil.Process()
    rows = {}
    for name, factory in targets.items():
        window, elapsed = map_window(factory, Gtk)
        if screenshots and name in {"installer", "intelligence", "notes"}:
            native = window.get_window()
            _, _, width, height = native.get_geometry()
            pix = Gdk.pixbuf_get_from_window(native, 0, 0, width, height)
            assert pix is not None
            pix.savev(str(screenshots / (name + ".png")), "png", [], [])
        before = process.cpu_times()
        loop = GLib.MainLoop()

        def finish():
            loop.quit()
            return False

        GLib.timeout_add(2500, finish)
        loop.run()
        after = process.cpu_times()
        rows[name] = {"map_ms": elapsed, "idle_cpu_ms": round(1000 * (after.user + after.system - before.user - before.system)),
                      "rss_kib": process.memory_info().rss // 1024}
        window.destroy()
        pump(Gtk)
    gc.collect()
    start = process.memory_info().rss
    for _ in range(12):
        window, _ = map_window(Control, Gtk)
        window.destroy()
        pump(Gtk)
    gc.collect()
    pump(Gtk)
    rows["reopen_control"] = {"iterations": 12, "rss_delta_kib": (process.memory_info().rss - start) // 1024}
    # GTK and allocators cache memory, so this observation has no pass/fail threshold.
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--common", action="store_true", help="Medir apenas janelas da primeira fase")
    parser.add_argument("--screens", type=Path)
    args = parser.parse_args()
    if args.screens:
        args.screens.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="lz-gtk-test-") as home:
        os.environ.update(HOME=home, XDG_CONFIG_HOME=home + "/config", XDG_STATE_HOME=home + "/state",
                          XDG_DATA_HOME=home + "/data", GSETTINGS_BACKEND="memory")
        print(json.dumps(measure(args.common, args.screens), indent=2))


if __name__ == "__main__":
    main()
