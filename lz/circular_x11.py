#!/usr/bin/python3
import ctypes as c
from dataclasses import dataclass
import os
import re
from select import select
import subprocess
import time


X11 = c.CDLL("libX11.so.6")
XI = c.CDLL("libXi.so.6")
RANDR = c.CDLL("libXrandr.so.2")
Display = c.c_void_p
Window = c.c_ulong
Int = c.c_int
UInt = c.c_uint
IntPtr = c.POINTER(Int)
BytePtr = c.POINTER(c.c_ubyte)
DoublePtr = c.POINTER(c.c_double)


class Cookie(c.Structure):
    _fields_ = [
        ("type", Int), ("serial", c.c_ulong), ("send_event", Int),
        ("display", Display), ("extension", Int), ("evtype", Int),
        ("cookie", UInt), ("data", c.c_void_p),
    ]


class Event(c.Union):
    _fields_ = [("type", Int), ("cookie", Cookie), ("padding", c.c_long * 24)]


class Valuators(c.Structure):
    _fields_ = [("mask_len", Int), ("mask", BytePtr), ("values", DoublePtr)]


class RawMotion(c.Structure):
    _fields_ = [
        ("type", Int), ("serial", c.c_ulong), ("send_event", Int),
        ("display", Display), ("extension", Int), ("evtype", Int),
        ("time", c.c_ulong), ("deviceid", Int), ("sourceid", Int),
        ("detail", Int), ("flags", Int), ("valuators", Valuators),
        ("raw_values", DoublePtr),
    ]


class EventMask(c.Structure):
    _fields_ = [("deviceid", Int), ("mask_len", Int), ("mask", BytePtr)]


def bind(library, name, result, *arguments):
    method = getattr(library, name)
    method.restype, method.argtypes = result, arguments
    return method


open_display = bind(X11, "XOpenDisplay", Display, c.c_char_p)
close_display = bind(X11, "XCloseDisplay", Int, Display)
root_window = bind(X11, "XDefaultRootWindow", Window, Display)
connection_fd = bind(X11, "XConnectionNumber", Int, Display)
query_extension = bind(X11, "XQueryExtension", Int, Display, c.c_char_p, IntPtr, IntPtr, IntPtr)
pending = bind(X11, "XPending", Int, Display)
next_event = bind(X11, "XNextEvent", Int, Display, c.POINTER(Event))
get_event_data = bind(X11, "XGetEventData", Int, Display, c.POINTER(Cookie))
free_event_data = bind(X11, "XFreeEventData", None, Display, c.POINTER(Cookie))
query_pointer = bind(
    X11, "XQueryPointer", Int, Display, Window, c.POINTER(Window), c.POINTER(Window),
    IntPtr, IntPtr, IntPtr, IntPtr, c.POINTER(UInt),
)
warp_pointer = bind(X11, "XWarpPointer", Int, Display, Window, Window, Int, Int, UInt, UInt, Int, Int)
flush = bind(X11, "XFlush", Int, Display)
xi_version = bind(XI, "XIQueryVersion", Int, Display, IntPtr, IntPtr)
xi_select = bind(XI, "XISelectEvents", Int, Display, Window, c.POINTER(EventMask), Int)
rr_extension = bind(RANDR, "XRRQueryExtension", Int, Display, IntPtr, IntPtr)
rr_select = bind(RANDR, "XRRSelectInput", None, Display, Window, Int)

RAW_MOTION = 17
GENERIC_EVENT = 35
ALL_MASTER_DEVICES = 1
RANDR_SCREEN_CRTC_AND_OUTPUT = 0b111


@dataclass(frozen=True, order=True)
class Monitor:
    x: int
    y: int
    width: int
    height: int


def monitor_pair():
    try:
        output = subprocess.check_output(
            ["/usr/bin/xrandr", "--listactivemonitors"], text=True, timeout=2,
        )
    except (subprocess.SubprocessError, OSError):
        return ()
    screens = [
        Monitor(int(x), int(y), int(width), int(height))
        for width, height, x, y in re.findall(r"(\d+)/\d+x(\d+)/\d+([+-]\d+)([+-]\d+)", output)
    ]
    if len(screens) != 2:
        return ()
    left, right = sorted(screens)
    vertically_overlap = max(left.y, right.y) < min(left.y + left.height, right.y + right.height)
    return (left, right) if left.x + left.width == right.x and vertically_overlap else ()


def pointer(display, root):
    x, y, local_x, local_y = Int(), Int(), Int(), Int()
    screen, child, buttons = Window(), Window(), UInt()
    if query_pointer(
        display, root, c.byref(screen), c.byref(child), c.byref(x), c.byref(y),
        c.byref(local_x), c.byref(local_y), c.byref(buttons),
    ):
        return x.value, y.value, buttons.value
    return None


def outer_edge(pair, x, y, dx):
    left, right = pair
    if dx < 0 and x == left.x and left.y <= y < left.y + left.height:
        return left, right, right.x + right.width - 5
    if dx > 0 and x == right.x + right.width - 1 and right.y <= y < right.y + right.height:
        return right, left, left.x + 4
    return None


class Crossing:
    def __init__(self):
        self.reset()

    def reset(self):
        self.source = None
        self.distance = 0
        self.last_motion = 0

    def move(self, pair, x, y, dx, now):
        edge = outer_edge(pair, x, y, dx)
        if edge is None:
            self.reset()
            return None
        source, target, target_x = edge
        if self.source != source or now - self.last_motion > 0.24:
            self.source, self.distance, self.last_motion = source, 0, now
            return None
        self.last_motion = now
        self.distance += abs(dx)
        if self.distance < 12:
            return None
        self.reset()
        fraction = (y - source.y) / max(1, source.height - 1)
        target_y = target.y + round(fraction * (target.height - 1))
        return target_x, target_y


def run(display):
    root = root_window(display)
    opcode, event_code, error_code = Int(), Int(), Int()
    major, minor = Int(2), Int(1)
    if not query_extension(display, b"XInputExtension", c.byref(opcode), c.byref(event_code), c.byref(error_code)):
        raise RuntimeError("XInput2 indisponível.")
    if xi_version(display, c.byref(major), c.byref(minor)) or (major.value, minor.value) < (2, 1):
        raise RuntimeError("A sessão precisa de XInput 2.1.")
    mask = (c.c_ubyte * 3)()
    mask[RAW_MOTION // 8] |= 1 << (RAW_MOTION % 8)
    selection = EventMask(ALL_MASTER_DEVICES, len(mask), mask)
    if xi_select(display, root, c.byref(selection), 1):
        raise RuntimeError("Não foi possível acompanhar o movimento do ponteiro.")
    randr, randr_error = Int(), Int()
    if not rr_extension(display, c.byref(randr), c.byref(randr_error)):
        raise RuntimeError("RandR indisponível.")
    rr_select(display, root, RANDR_SCREEN_CRTC_AND_OUTPUT)
    flush(display)

    pair, crossing = monitor_pair(), Crossing()
    fd = connection_fd(display)
    event = Event()
    refresh_at = None
    while True:
        now = time.monotonic()
        if refresh_at is not None and now >= refresh_at:
            pair, refresh_at = monitor_pair(), None
            crossing.reset()
        if not pending(display):
            timeout = max(0, refresh_at - now) if refresh_at is not None else None
            select([fd], [], [], timeout)
            continue
        next_event(display, c.byref(event))
        if event.type in (randr.value, randr.value + 1):
            refresh_at = now + 0.25
            pair = ()
        if not pair or event.type != GENERIC_EVENT or event.cookie.extension != opcode.value:
            continue
        if event.cookie.evtype != RAW_MOTION or not get_event_data(display, c.byref(event.cookie)):
            continue
        try:
            raw = c.cast(event.cookie.data, c.POINTER(RawMotion)).contents
            dx = raw.valuators.values[0] if raw.valuators.mask_len and raw.valuators.mask[0] & 1 else 0
        finally:
            free_event_data(display, c.byref(event.cookie))
        if not dx:
            continue
        pos = pointer(display, root)
        if pos is not None:
            target = crossing.move(pair, *pos[:2], dx, now)
            if target is not None:
                warp_pointer(display, 0, root, 0, 0, 0, 0, *target)
                flush(display)


def main():
    if os.environ.get("XDG_SESSION_TYPE") != "x11":
        raise SystemExit("O desktop circular requer uma sessão X11.")
    display = open_display(None)
    if not display:
        raise SystemExit("Não foi possível conectar à sessão X11.")
    try:
        run(display)
    finally:
        close_display(display)


if __name__ == "__main__":
    main()
