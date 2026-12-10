"""Testes de captura, OCR e áudio com dados e fluxo descartáveis."""

import os
import subprocess
import time
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw, ImageFont

from basalto import capture, system
from basalto.ui_base import Gdk, Gtk, attach_style


def pump(seconds=.35):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        time.sleep(.01)


def capture_check():
    attach_style()
    display = Gdk.Display.get_default()
    _, px, py = display.get_default_seat().get_pointer().get_position()
    target = display.get_monitor_at_point(px, py).get_workarea()
    fixture = Gtk.Window(title="Basalto: área de teste")
    fixture.set_default_size(480, 230)
    fixture.move(target.x + 110, target.y + 100)
    fixture.add(Gtk.Label(label="Texto de teste Basalto"))
    fixture.show_all()
    pump()
    overlay = capture.capture()
    try:
        pump()
        widget = overlay.get_child()
        _, gx, gy = overlay.get_window().get_origin()
        _, x, y = fixture.get_window().get_origin()
        coords = x - gx + 75, y - gy + 75
        for signal, kind, dx, dy in (
            ("button-press-event", Gdk.EventType.BUTTON_PRESS, 0, 0),
            ("motion-notify-event", Gdk.EventType.MOTION_NOTIFY, 175, 90),
            ("button-release-event", Gdk.EventType.BUTTON_RELEASE, 175, 90),
        ):
            event = Gdk.Event.new(kind)
            event.window = widget.get_window()
            event.x, event.y = coords[0] + dx, coords[1] + dy
            if kind != Gdk.EventType.MOTION_NOTIFY:
                event.button = 1
            widget.emit(signal, event)
        pump()
        preview = next((window for window in Gtk.Window.list_toplevels() if window.get_title() == "Captura Basalto"), None)
        assert preview is not None and preview.get_visible(), "recorte não abriu o editor"
        preview.destroy()
    finally:
        if overlay.get_visible():
            overlay.destroy()
        fixture.destroy()
    print("Recorte real X11 e abertura do editor GTK: OK.")


def ocr_check():
    image = Image.new("RGB", (750, 145), "white")
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 40)
    ImageDraw.Draw(image).text((16, 24), "Basalto ação local 4827", font=font, fill="black")
    assert "Basalto ação local 4827" in capture.ocr(image)
    print("OCR local pt/en com fixture independente: OK.")


def audio_check():
    nodes = system.audio_nodes()
    outputs = [node for node in nodes if node["mode"] == "Audio/Sink"]
    if not outputs:
        print("Áudio sem saída disponível para o fluxo de verificação.")
        return
    with TemporaryDirectory(prefix="basalto-amostra-audio-") as directory:
        filename = Path(directory) / "silencio.wav"
        with wave.open(str(filename), "wb") as stream:
            stream.setnchannels(2)
            stream.setsampwidth(2)
            stream.setframerate(16000)
            stream.writeframes(b"\0" * (16000 * 4 * 6))
        marker = f"basalto-verificacao-{os.getpid()}"
        speaker = outputs[0]
        player = subprocess.Popen(["pw-play", "--properties", '{"node.name":"' + marker + '"}',
                                   "--target", str(speaker["serial"]), str(filename)])
        try:
            active = None
            for _ in range(12):
                time.sleep(.10)
                active = next((node for node in system.audio_nodes() if node["name"] == marker), None)
                if active is not None:
                    break
            assert active, "fluxo de verificação não apareceu"
            system.audio_volume(active["id"], 23)
            current = system.optional("wpctl", "get-volume", str(active["id"])) or ""
            assert "0.23" in current, current
            system.audio_route(active["id"], speaker["id"])
        finally:
            if player.poll() is None:
                player.terminate()
            player.wait(timeout=3)
    print(f"PipeWire: {len(outputs)} saída(s), volume e roteamento de fluxo silencioso OK.")


if __name__ == "__main__":
    capture_check()
    ocr_check()
    audio_check()
