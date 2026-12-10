import io
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lz.cli import parser
from lz.help_view import render
from lz import terminal_style


class TerminalOutput(io.StringIO):
    encoding = "UTF-8"

    def isatty(self):
        return True


class HelpView(unittest.TestCase):
    def test_interactive_and_plain_help(self):
        with patch.dict(os.environ, {"TERM": "xterm-256color"}, clear=True):
            output = TerminalOutput()
            parser().print_help(output)
            colored = output.getvalue()
            self.assertIn("\x1b[", colored)
            title = re.sub(r"\x1b\[[0-9;]*m", "", colored.splitlines()[0])
            self.assertEqual(title, "Lz  DESKTOP TOOLKIT / LZ CLI")
            self.assertIn("PRODUTIVIDADE", colored)
            self.assertIn("lz <comando> --help", colored)
            self.assertNotIn(";48;", colored)
            plain = io.StringIO()
            parser().print_help(plain)
            self.assertNotIn("\x1b[", plain.getvalue())
            with patch.dict(os.environ, {"NO_COLOR": "1"}):
                output = TerminalOutput()
                parser().print_help(output)
                self.assertNotIn("\x1b[", output.getvalue())

    def test_table_fits_available_columns(self):
        controls = re.compile(r"\x1b\[[0-9;]*m")
        for width in (42, 60, 91, 92, 102, 120, 160):
            with self.subTest(width=width):
                lines = controls.sub("", render(parser().commands, width)).splitlines()
                self.assertLessEqual(max(map(len, lines)), width)
                self.assertTrue(any("clipboard" in line for line in lines))
                for name, _ in parser().commands:
                    self.assertRegex("\n".join(lines), r"│\s+" + re.escape(name) + r"\s+│")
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
from lz import terminal_style as style

base = Path(__import__('sys').argv[1])
profile_id = '8187877a-c96a-4944-a3d4-5b66237d62d4'
profiles = Gio.Settings.new('org.gnome.Terminal.ProfilesList')
profiles.set_strv('list', [profile_id])
profiles.set_string('default', profile_id)
profile = style.settings_for(profile_id)
profile.set_string('background-color', '#112233')
zsh = base / '.zshrc'
zsh.write_text('# configuração existente\\n')
with patch.object(style, 'BACKUP', base / 'state/style.json'), patch.object(style, 'CONFIG', base / 'config/lz'), patch.object(style, 'HOME', base), patch.object(style, 'audit'), patch.object(style, 'has_nerd_font', return_value=True):
    previous = '\\n# Início do visual lz\\nPROMPT=anterior\\n# Fim do visual lz\\n'
    previous_css = '\\n/* Início do visual lz */\\n/* anterior */\\n/* Fim do visual lz */\\n'
    css = base / 'config/gtk-3.0/gtk.css'
    css.parent.mkdir(parents=True)
    css.write_text(previous_css)
    zsh.write_text(zsh.read_text() + previous)
    style.write(style.BACKUP, {'profiles': {profile_id: {'background-color': None}}, 'existed': {'gtk.css': False, '.zshrc': True}})
    style.apply_style()
    assert profile.get_string('background-color') == '#0D1521'
    assert profile.get_string('font') == 'JetBrainsMono Nerd Font Mono 12'
    assert 'luiz@Lz' in zsh.read_text()
    assert '' in zsh.read_text()
    style.restore_style()
    assert profile.get_string('background-color') == '#112233'
    assert zsh.read_text().endswith(previous)
    assert css.read_text() == previous_css
    style.restore_style()
    assert zsh.read_text() == '# configuração existente\\n'
    assert not css.exists()
""", directory],
                env={**os.environ, "GSETTINGS_BACKEND": "memory"}, capture_output=True, text=True,
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
