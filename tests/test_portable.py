import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from lz import portable
from lz.core import DEFAULT, LzError


class PortableProfile(unittest.TestCase):
    def test_export_omits_private_and_executable_settings(self):
        settings = {**DEFAULT, "projects": [{"name": "private", "path": "/private"}],
                    "commands": {"fixture": ["env", "SECRET=should-not-export"]},
                    "provider": {"translation": ["external", "--api-key", "test-secret"]},
                    "clipboard": {**DEFAULT["clipboard"], "enabled": True}}
        with TemporaryDirectory() as directory, patch.object(portable, "config", return_value=settings):
            path = Path(directory) / "profile.json"
            portable.create(path)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            profile = path.read_text()
            for forbidden in ("private", "fixture", "should-not-export", "test-secret", "enabled"):
                self.assertNotIn(forbidden, profile)
            with self.assertRaises(LzError):
                portable.create(path)
            self.assertEqual(portable.load(path)["terminal"], DEFAULT["terminal"])

    def test_rejects_commands_and_bad_regions(self):
        for settings in ({"commands": {"launch": ["bash"]}}, {"windows": {"auto_layout": True}},
                         {"window_regions": {"2": [[0, 0, 0, 1], [.5, 0, .5, 1]]}}):
            with self.subTest(settings=settings), TemporaryDirectory() as directory:
                path = Path(directory) / "profile.json"
                path.write_text(json.dumps({"format": "lz-profile", "version": 1, "settings": settings}))
                with self.assertRaises(LzError):
                    portable.load(path)

    def test_preview_and_apply_keep_other_settings_and_snapshot_before_writing(self):
        settings = {**DEFAULT, "provider": {"translation": ["existing"]}}
        with TemporaryDirectory() as directory, patch.object(portable, "config", return_value=settings):
            path = Path(directory) / "profile.json"
            path.write_text(json.dumps({"format": "lz-profile", "version": 1,
                                        "settings": {"terminal": {"height": 77}}}))
            changes, warnings = portable.preview(path)
            self.assertEqual(changes, [(("terminal", "height"), 46, 77)])
            self.assertEqual(warnings, [])
            with patch.object(portable, "snapshot", return_value=Path("recovery")), \
                 patch.object(portable, "save_config") as save:
                self.assertEqual(portable.apply(changes), Path("recovery"))
                updated = save.call_args.args[0]
            self.assertEqual(updated["terminal"]["height"], 77)
            self.assertEqual(updated["provider"], settings["provider"])
            self.assertEqual(settings["terminal"]["height"], 46)


@unittest.skipIf(os.geteuid() == 0, "Instalador por conta requer usuário comum")
class MinimalInstallation(unittest.TestCase):
    def test_install_update_rollback_uninstall_in_isolated_account(self):
        with TemporaryDirectory() as directory:
            home = Path(directory)
            env = {**os.environ, "HOME": str(home), "XDG_CONFIG_HOME": str(home / "config"),
                   "XDG_STATE_HOME": str(home / "state"), "XDG_DATA_HOME": str(home / "data")}
            code = """
from unittest.mock import patch
from pathlib import Path
from lz import install
source = Path.cwd()
with patch.object(install, "system_revision", return_value="aaaa"):
    install.install_minimal(source)
    install.install_minimal(source)
first = install.read(install.INSTALLATION)
assert first["previous"] is None
with patch.object(install, "system_revision", return_value="bbbb"):
    install.install_minimal(source)
install.switch_release(install.read(install.INSTALLATION))
assert (install.APP / "current").readlink().name == first["release"]
install.uninstall()
assert not install.BIN.exists()
assert not install.UNITS.exists()
assert not install.INSTALLATION.exists()
"""
            result = subprocess.run([sys.executable, "-c", code], env=env,
                                    capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_failed_full_install_restores_account_files(self):
        with TemporaryDirectory() as directory:
            home = Path(directory)
            env = {**os.environ, "HOME": str(home), "XDG_CONFIG_HOME": str(home / "config"),
                   "XDG_STATE_HOME": str(home / "state"), "XDG_DATA_HOME": str(home / "data")}
            code = """
from contextlib import nullcontext
from unittest.mock import patch
from pathlib import Path
from lz import install
from lz.core import LzError

def systemctl(*args, **kw):
    if "enable" in args:
        raise LzError("falha de teste do systemd")

def shortcuts(receipt):
    receipt["shortcuts"], receipt["skipped"] = {}, []

with patch.object(install, "system_revision", return_value="aaaa"), \\
     patch("lz.platform_info.install_check", return_value={"missing": []}), \\
     patch.object(install, "snapshot", return_value=Path("snapshot")), \\
     patch.object(install, "run", systemctl), \\
     patch.object(install, "recover_shortcuts", nullcontext), \\
     patch.object(install, "shortcuts", shortcuts):
    try:
        install.install(Path.cwd())
    except LzError as error:
        assert "falha de teste" in str(error)
    else:
        raise AssertionError("A falha devia interromper a instalação")
assert not install.BIN.exists()
assert not (install.APPLICATIONS / "lz-control.desktop").exists()
assert not any(install.UNITS.glob("*.service"))
assert not (install.APP / "current").is_symlink()
assert not install.INSTALLATION.exists()
assert not install.CONFIG_FILE.exists()
"""
            result = subprocess.run([sys.executable, "-c", code], env=env,
                                    capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)


class DesktopProfile(unittest.TestCase):
    def test_portable_appearance_rejects_paths_and_unknown_preferences(self):
        from lz import appearance
        with self.assertRaises(LzError):
            appearance.validate({"org.gnome.desktop.interface": {"gtk-theme": "/tmp/untrusted"}})
        with self.assertRaises(LzError):
            appearance.validate({"org.gnome.desktop.interface": {"picture-uri": "file:///private"}})
        expected = {"org.gnome.desktop.interface": {"color-scheme": "prefer-dark"}}
        self.assertEqual(appearance.validate(expected), expected)
        with patch.object(appearance, "settings_handles", return_value={}):
            changes, warnings = appearance.preview(expected)
        self.assertEqual(changes, [])
        self.assertIn("color-scheme", warnings[0])
