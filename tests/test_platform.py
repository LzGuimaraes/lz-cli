import os
import unittest
from unittest.mock import patch

from lz.backends import session, x11
from lz.core import LzError
from lz.windows import Desktop


class Platform(unittest.TestCase):
    def test_wayland_is_preferred_over_xwayland(self):
        for env in ({"XDG_SESSION_TYPE": "wayland", "DISPLAY": ":0"},
                    {"WAYLAND_DISPLAY": "wayland-0", "DISPLAY": ":0"}):
            with self.subTest(env=env), patch.dict(os.environ, env, clear=True):
                self.assertEqual(session(), "wayland")
                self.assertFalse(x11())
                with self.assertRaisesRegex(LzError, "X11"):
                    Desktop()

    def test_headless_and_explicit_x11(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(session(), "desconhecido")
        with patch.dict(os.environ, {"XDG_SESSION_TYPE": "x11", "DISPLAY": ":0"}, clear=True):
            self.assertTrue(x11())
