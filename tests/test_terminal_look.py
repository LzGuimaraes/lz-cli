import io
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from basalto.cli import parser
from basalto.help_view import render
from basalto import terminal_style


class TerminalOutput(io.StringIO):
    encoding = "UTF-8"

    def isatty(self):
        return True


class HelpView(unittest.TestCase):
    def test_interactive_and_plain_help(self):
        with patch.dict(os.environ, {"TERM": "xterm-256color"}, clear=True):
            output = TerminalOutput()
            parser().print_help(output)
            self.assertIn("\x1b[", output.getvalue())
            self.assertIn("Ferramentas do desktop Basalto", output.getvalue())
            self.assertIn("Ajuda por comando", output.getvalue())
            plain = io.StringIO()
            parser().print_help(plain)
            self.assertNotIn("\x1b[", plain.getvalue())
            with patch.dict(os.environ, {"NO_COLOR": "1"}):
                output = TerminalOutput()
                parser().print_help(output)
                self.assertNotIn("\x1b[", output.getvalue())

    def test_table_fits_available_columns(self):
        controls = re.compile(r"\x1b\[[0-9;]*m")
        for width in (42, 60, 102, 120):
            with self.subTest(width=width):
                lines = controls.sub("", render(parser().commands, width)).splitlines()
                self.assertLessEqual(max(map(len, lines)), width)
                self.assertTrue(any("clipboard" in line for line in lines))
                if width >= 102:
                    self.assertLessEqual(len(lines), 36)


class StyleRecovery(unittest.TestCase):
    def test_restores_managed_files_without_removing_existing_text(self):
        import subprocess
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run(
                ["/usr/bin/python3", "-c", """
from pathlib import Path
from unittest.mock import patch
from gi.repository import Gio
from basalto import terminal_style as style

base = Path(__import__('sys').argv[1])
profile_id = '8187877a-c96a-4944-a3d4-5b66237d62d4'
profiles = Gio.Settings.new('org.gnome.Terminal.ProfilesList')
profiles.set_strv('list', [profile_id])
profiles.set_string('default', profile_id)
profile = style.settings_for(profile_id)
profile.set_string('background-color', '#112233')
zsh = base / '.zshrc'
zsh.write_text('# configuração existente\\n')
with patch.object(style, 'BACKUP', base / 'state/style.json'), patch.object(style, 'CONFIG', base / 'config/basalto'), patch.object(style, 'HOME', base), patch.object(style, 'audit'):
    style.apply_style()
    assert profile.get_string('background-color') == '#0B1424'
    assert '# Início do visual lz' in zsh.read_text()
    style.restore_style()
    assert profile.get_string('background-color') == '#112233'
    assert zsh.read_text() == '# configuração existente\\n'
    assert not (base / 'config/gtk-3.0/gtk.css').exists()
""", directory],
                env={**os.environ, "GSETTINGS_BACKEND": "memory"}, capture_output=True, text=True,
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
