import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from basalto import clipboard, core, providers, search, system
from basalto.core import BasaltoError, valid_setting
from basalto.daemon import corner_at, night_hours
from basalto.windows import geometry_for


class Calculator(unittest.TestCase):
    def test_arithmetic_and_limits(self):
        self.assertEqual(search.calculate("(16 + 4) / 2"), "10")
        for bad in ("__import__('os')", "2 ** 999", "1 / 0", "'text'", "1e999", "(-3) ** .1"):
            with self.subTest(bad=bad), self.assertRaises(BasaltoError):
                search.calculate(bad)

    def test_file_search_ignores_hidden_and_symlinks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "Anotação.txt").touch()
            (root / ".anotacao.txt").touch()
            (root / "anotacao-link").symlink_to(root / "Anotação.txt")
            self.assertEqual([path.name for path in search.files("anotacao", [root])], ["Anotação.txt"])


class Clipboard(unittest.TestCase):
    def test_privacy_and_transforms(self):
        self.assertTrue(clipboard.private_text("api_key: exemplo"))
        self.assertTrue(clipboard.private_text("4111 1111 1111 1111"))
        self.assertFalse(clipboard.private_text("uma anotação comum"))
        self.assertEqual(clipboard.format_text('{"a":1}', "json"), '{\n  "a": 1\n}')
        self.assertEqual(clipboard.format_text("select 'from' from docs", "sql"), "SELECT 'from'\nFROM docs")
        self.assertIn("\n", clipboard.format_text("<a><b>7</b></a>", "xml"))
        with self.assertRaises(BasaltoError):
            clipboard.format_text("<!DOCTYPE a><a/>", "xml")

    def test_history_deduplicates_pins_and_rejects_secrets(self):
        prefs = {"clipboard": {"enabled": True, "days": 7, "items": 150}}
        with tempfile.TemporaryDirectory() as state, patch.object(clipboard, "STATE", Path(state)), \
                patch.object(clipboard, "config", return_value=prefs):
            self.assertFalse(clipboard.record("text", "senha: exemplo"))
            self.assertTrue(clipboard.record("text", "Teste 100% seguro"))
            self.assertTrue(clipboard.record("text", "Teste 100% seguro"))
            self.assertEqual(clipboard.search("_"), [])
            items = clipboard.search("100%")
            self.assertEqual(len(items), 1)
            clipboard.pin(items[0]["id"])
            self.assertEqual(clipboard.search()[0]["pinned"], 1)
            clipboard.clear()
            self.assertEqual(clipboard.search(), [])


class LayoutAndCorners(unittest.TestCase):
    def test_geometry_with_monitor_origin(self):
        self.assertEqual(geometry_for([.5, 0, .5, 1], (1366, 0, 1920, 1080)), (2334, 8, 944, 1064))
        with self.assertRaises(BasaltoError):
            geometry_for([.9, 0, .5, 1], (0, 0, 1920, 1080))

    def test_corners_leave_outer_pixels_for_circular_desktop(self):
        area = (0, 218, 1366, 768)
        self.assertIsNone(corner_at(0, 218, area))
        self.assertEqual(corner_at(18, 235, area), "top-left")
        self.assertTrue(night_hours(23, 21, 7))
        self.assertFalse(night_hours(12, 21, 7))

    def test_restore_allowlist(self):
        self.assertTrue(valid_setting("/org/gnome/desktop/interface/accent-color"))
        self.assertFalse(valid_setting("/org/gnome/desktop/lockdown/disable-lock-screen"))
        self.assertFalse(valid_setting("/org/gnome/terminal/legacy/profiles:/:11111111-1111-1111-1111-111111111111/custom-command"))


class Downloads(unittest.TestCase):
    def test_preview_move_and_undo_preserve_contents(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "downloads"
            state = Path(directory) / "state"
            root.mkdir()
            one = root / "A.pdf"
            dupe = root / "B.pdf"
            for path in (one, dupe):
                path.write_bytes(b"duplicate")
                old = time.time() - 60 * 60 * 72
                os.utime(path, (old, old))
            with patch.object(system, "STATE", state), patch.object(system, "downloads_root", return_value=root), \
                    patch.object(system, "audit"):
                preview = system.downloads_plan(root, duplicates=True)
                self.assertEqual(preview["duplicates"], [["A.pdf", "B.pdf"]])
                self.assertTrue(one.exists())
                self.assertEqual(system.move_downloads(), (2, 0))
                self.assertEqual((root / "Documentos/A.pdf").read_bytes(), b"duplicate")
                self.assertEqual(system.move_downloads(undo=True), (2, 0))
                self.assertEqual(one.read_bytes(), b"duplicate")


class RecoveryAndConsent(unittest.TestCase):
    def test_snapshot_restores_config_and_preserves_fallback(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            conf = base / "config"
            with patch.object(core, "STATE", base / "state"), patch.object(core, "CONFIG", conf), \
                    patch.object(core, "CONFIG_FILE", conf / "config.json"), \
                    patch.object(core, "LEGACY_FILES", {}), patch.object(core, "MANAGED_BLOCKS", {}), \
                    patch.object(core, "run", return_value=SimpleNamespace(stdout="")):
                core.save_config({"projects": [{"name": "Projeto inicial", "path": "/tmp"}]})
                first = core.snapshot()
                core.save_config({"projects": [{"name": "Projeto atual", "path": "/tmp"}]})
                recovery = core.restore(first.name)
                self.assertEqual(core.config()["projects"][0]["name"], "Projeto inicial")
                self.assertEqual(core.read(recovery / "snapshot.json")["config"]["projects"][0]["name"], "Projeto atual")

    def test_provider_requires_consent_and_never_executes_output(self):
        with patch.object(providers, "configured", return_value=["tradutor"]), \
                patch("subprocess.run", return_value=type("Reply", (), {"stdout": "um comando sugerido"})()) as call:
            with self.assertRaises(BasaltoError):
                providers.request("translation", "texto")
            call.assert_not_called()
            self.assertEqual(providers.request("translation", "texto", approved=True), "um comando sugerido")
            self.assertEqual(call.call_args.args, (["tradutor"],))
            self.assertEqual(call.call_args.kwargs["input"], "texto")

    def test_relocation_requires_the_recorded_source_and_revision(self):
        from types import SimpleNamespace
        from basalto import install

        previous = Path("/tmp/basalto-checkout-anterior")
        source = Path("/tmp/lz-cli")
        receipt = {"source": str(previous), "revision": "a1b2c3d"}
        with patch.object(install, "run", return_value=SimpleNamespace(returncode=0)) as git:
            with self.assertRaises(BasaltoError):
                install.validate_source(source, receipt, None)
            with self.assertRaises(BasaltoError):
                install.validate_source(source, receipt, Path("/tmp/checkout-incorreto"))
            git.assert_not_called()
            install.validate_source(source, receipt, previous)
            git.assert_called_once_with("git", "-C", str(source), "merge-base", "--is-ancestor",
                                        receipt["revision"], "HEAD", check=False)
            git.return_value.returncode = 1
            with self.assertRaises(BasaltoError):
                install.validate_source(source, receipt, previous)


if __name__ == "__main__":
    unittest.main()
