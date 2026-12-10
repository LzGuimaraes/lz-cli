import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from lz import cli, core


class CliErrors(unittest.TestCase):
    def setUp(self):
        state = tempfile.TemporaryDirectory()
        self.addCleanup(state.cleanup)
        self.home = Path(state.name)
        self.env = dict(os.environ, XDG_CONFIG_HOME=str(self.home / "config"),
                        XDG_STATE_HOME=str(self.home / "state"), NO_COLOR="1")

    def invoke(self, *argv, data=""):
        return subprocess.run([sys.executable, "-m", "lz", *argv], input=data,
                              capture_output=True, text=True, env=self.env)

    def test_parser_suggests_close_command_without_dumping_all_choices(self):
        result = self.invoke("stauts")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("Comando desconhecido", result.stderr)
        self.assertIn("lz status", result.stderr)
        self.assertNotIn("choose from", result.stderr)

    def test_bad_flag_points_to_the_subcommand_help(self):
        result = self.invoke("status", "--jsoon")
        self.assertEqual(result.returncode, 2)
        self.assertIn("lz status --help", result.stderr)
        self.assertIn("--jsoon", result.stderr)

    def test_clipboard_usage_errors_are_rejected_before_access(self):
        for command in (("copy", "abc"), ("pin", "-1"), ("copy", "1" * 30), ("format", "bogus"),
                        ("clear", "42", "--yes")):
            with self.subTest(command=command):
                result = self.invoke("clipboard", *command)
                self.assertEqual(result.returncode, 2)
                self.assertIn("Dica:", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
        self.assertFalse((self.home / "state/lz/clipboard.sqlite").exists())

    def test_missing_clipboard_item_is_a_failure(self):
        result = self.invoke("clipboard", "pin", "42")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Item 42 não encontrado", result.stderr)
        self.assertIn("lz clipboard search", result.stderr)

    def test_bad_config_does_not_contaminate_json_output(self):
        path = self.home / "config/lz/config.json"
        path.parent.mkdir(parents=True)
        path.write_text('{"features": false}')
        result = self.invoke("status", "--json")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("features", result.stderr)
        self.assertIn(str(path), result.stderr)
        path.write_text('{"features": {"terminal": "false"}}')
        result = self.invoke("config", "show")
        self.assertEqual(result.returncode, 1)
        self.assertIn("features.terminal", result.stderr)
        path.write_text("{}")
        result = self.invoke("status", "--json")
        self.assertEqual(result.returncode, 0)
        self.assertIn("features", json.loads(result.stdout))

    def test_config_import_distinguishes_missing_file_and_invalid_json(self):
        path = self.home / "ajustes.json"
        result = self.invoke("config", "import", str(path), "--yes")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Arquivo não encontrado", result.stderr)
        path.write_text('{"features":\n]}')
        result = self.invoke("config", "import", str(path), "--yes")
        self.assertEqual(result.returncode, 1)
        self.assertIn("linha 2, coluna 1", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_config_export_preserves_existing_file(self):
        path = self.home / "ajustes.json"
        result = self.invoke("config", "export", str(path))
        self.assertEqual(result.returncode, 0)
        original = path.read_text()
        self.assertIn("features", json.loads(original))
        result = self.invoke("config", "export", str(path))
        self.assertEqual(result.returncode, 1)
        self.assertEqual(path.read_text(), original)
        self.assertIn("destino já existe", result.stderr)
        self.assertEqual(list(self.home.iterdir()), [path])

    def test_debug_is_opt_in_and_available_after_the_command(self):
        path = self.home / "inexistente.json"
        result = self.invoke("config", "import", str(path), "--debug", "--yes")
        self.assertIn("Traceback", result.stderr)
        self.assertIn("FileNotFoundError", result.stderr)
        self.assertEqual(result.returncode, 1)

    def test_interrupt_and_unexpected_failure_keep_stdout_clean(self):
        for error, status, message in (
            (KeyboardInterrupt(), 130, "Operação interrompida"),
            (RuntimeError("detalhe interno"), 1, "Falha inesperada"),
        ):
            with patch.object(cli, "dispatch", side_effect=error), redirect_stdout(io.StringIO()) as out, \
                    redirect_stderr(io.StringIO()) as err:
                self.assertEqual(cli.main(["status"]), status)
                self.assertEqual(out.getvalue(), "")
                self.assertIn(message, err.getvalue())
                self.assertNotIn("detalhe interno", err.getvalue())

    def test_closed_output_pipe_is_not_an_error(self):
        read_end, write_end = os.pipe()
        os.close(read_end)
        try:
            result = subprocess.run([sys.executable, "-m", "lz", "--help"], stdout=write_end,
                                    stderr=subprocess.PIPE, text=True, env=self.env)
        finally:
            os.close(write_end)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, "")


class ProcessErrors(unittest.TestCase):
    def test_missing_executable_and_timeout_have_different_messages(self):
        for error, expected in (
            (FileNotFoundError(), "não encontrado"),
            (subprocess.TimeoutExpired("example", 1), "excedeu o limite de 1 s"),
            (PermissionError(), "Permissão negada"),
        ):
            with patch.object(core.subprocess, "run", side_effect=error), self.assertRaisesRegex(core.LzError, expected):
                core.run("example", timeout=1)
