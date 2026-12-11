import io
import json
import unittest
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from lz.ai import codex_cli, http_providers, service
from lz.ai.transport import Cancellation, ProviderError, error_for
from lz.core import LzError

ENABLED = {**service.DEFAULT, "enabled": True, "models": {"ollama": "qwen2.5:3b"}}
LOCAL_MODEL = {"name": "qwen2.5:3b", "size": 1900000000, "digest": "a" * 64}


class Consent(unittest.TestCase):
    def test_disabled_without_touching_any_provider(self):
        with patch.object(service, "settings", return_value=service.DEFAULT), \
                patch.object(http_providers, "credential") as credential:
            with self.assertRaisesRegex(LzError, "desativado"):
                service.prepare("chat", "fixture")
            credential.assert_not_called()

    def test_request_requires_approval_and_strips_terminal_sequences(self):
        def generate(provider, model, instructions, messages, cancel, emit, **kwargs):
            emit("texto \033]52;c;dGVzdGU=\a")
            return {"total_tokens": 7}, {}
        with patch.object(service, "settings", return_value=ENABLED), \
                patch.object(http_providers, "generate", side_effect=generate) as request:
            query = service.prepare("explain", "mensagem de teste")
            self.assertIn("mensagem de teste", query.preview())
            with self.assertRaises(LzError):
                service.send(query)
            request.assert_not_called()
            result = service.send(query, approved=True)
            self.assertNotIn("\033", result["text"])
            self.assertNotIn("\a", result["text"])
            self.assertEqual(result["usage"]["total_tokens"], 7)

    def test_local_only_and_billing_authorization(self):
        with patch.object(service, "settings", return_value={**ENABLED, "local_only": True}):
            with self.assertRaisesRegex(LzError, "somente local"):
                service.prepare("chat", "fixture", provider="codex")
        with patch.object(service, "settings", return_value=ENABLED):
            for model in ("test/paid", "openrouter/auto"):
                with self.assertRaises(LzError):
                    service.prepare("chat", "fixture", provider="openrouter", model=model)
            query = service.prepare("chat", "fixture", provider="openrouter", model="test/paid", allow_paid=True)
            self.assertIn("cobrança", query.preview())
            self.assertTrue(query.allow_paid)

    def test_config_and_history_are_stored_separately(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.multiple(service, CONFIG=root / "config", STATE=root / "state",
                                SETTINGS=root / "config/ai.json", HISTORY=root / "state/history.json"):
                self.assertFalse(service.settings()["enabled"])
                service.save(ENABLED)
                service.remember([{"role": "user", "content": "fixture de conversa"}])
                self.assertFalse(service.HISTORY.exists())
                service.save({**ENABLED, "history": True})
                service.remember([{"role": "user", "content": "fixture de conversa"}])
                self.assertNotIn("fixture", service.SETTINGS.read_text())
                self.assertEqual(service.history()[0]["content"], "fixture de conversa")
                self.assertEqual(service.HISTORY.stat().st_mode & 0o777, 0o600)


class Adapters(unittest.TestCase):
    def test_streamed_groq_gemini_openrouter_and_local_ollama(self):
        cases = {
            "groq": ("test", {"choices": [{"delta": {"content": "texto"}}],
                             "x_groq": {"usage": {"prompt_tokens": 3}}}, {"input_tokens": 3}),
            "gemini": ("test", {"candidates": [{"content": {"parts": [{"text": "texto"}]}}],
                                "usageMetadata": {"totalTokenCount": 4}}, {"total_tokens": 4}),
            "openrouter": ("test/model:free", {"choices": [{"delta": {"content": "texto"}}],
                                             "usage": {"total_tokens": 5}}, {"total_tokens": 5}),
            "ollama": (LOCAL_MODEL["name"], {"message": {"content": "texto"}, "eval_count": 7}, {"output_tokens": 7}),
        }
        for provider, (model, event, expected) in cases.items():
            calls = []
            class Response(io.BytesIO):
                def getheader(self, _):
                    return None
            @contextmanager
            def fixture(endpoint, path, auth, cancel, payload=None):
                calls.append((path, payload))
                if payload is None and provider == "ollama":
                    raw = json.dumps({"models": [LOCAL_MODEL]})
                elif payload is None:
                    raw = json.dumps({"data": [{"id": model, "pricing": {"prompt": "0", "completion": "0"}}]})
                else:
                    raw = ("" if provider == "ollama" else "data: ") + json.dumps(event) + "\n"
                yield Response(raw.encode())
            out = []
            with self.subTest(provider=provider), patch.object(http_providers, "request", side_effect=fixture), \
                    patch.object(http_providers, "headers", return_value={}):
                usage, limits = http_providers.generate(provider, model, "texto", [], Cancellation(),
                                                         out.append, allow_paid=False, strict=True)
                self.assertEqual(usage, expected)
                self.assertEqual(limits, {})
                self.assertEqual(out, ["texto"])
                self.assertNotIn("tools", calls[-1][1])
                if provider == "ollama":
                    self.assertEqual(calls[-1][1]["keep_alive"], 0)
                if provider == "openrouter":
                    routing = calls[-1][1]["provider"]
                    self.assertFalse(routing["allow_fallbacks"])
                    self.assertTrue(routing["zdr"])
                    self.assertTrue(all(value == 0 for value in routing["max_price"].values()))

    def test_paid_variants_and_remote_ollama_are_rejected(self):
        self.assertFalse(http_providers.is_free("test/model:free", {"prompt": "0", "completion": "1"}))
        self.assertFalse(http_providers.local_model({**LOCAL_MODEL, "remote_host": "test.invalid"}))
        self.assertFalse(http_providers.local_model({**LOCAL_MODEL, "name": "test:cloud"}))
        self.assertTrue(http_providers.local_model(LOCAL_MODEL))
        with patch.object(http_providers, "headers", return_value={}), \
                patch.object(http_providers, "catalog", return_value=([], {})), \
                patch.object(http_providers, "request") as request:
            with self.assertRaises(LzError):
                http_providers.generate("openrouter", "test/model:free", "", [], Cancellation(),
                                        print, allow_paid=False, strict=True)
            request.assert_not_called()

    def test_rate_limit_and_cancellation(self):
        error = error_for(429, {"retry-after": "3"})
        self.assertTrue(error.retryable)
        self.assertEqual(error.limits["retry-after"], "3")
        callbacks = []
        cancel = Cancellation()
        with cancel.bind(lambda: callbacks.append("closed")):
            cancel.cancel()
        self.assertEqual(callbacks, ["closed"])
        with self.assertRaises(LzError):
            cancel.check()

    def test_codex_uses_ephemeral_process_and_stdin(self):
        with TemporaryDirectory() as directory:
            mock_codex = Path(directory) / "codex"
            mock_codex.write_text("""#!/usr/bin/python3
import json
import sys
argv = sys.argv[1:]
if argv == ["exec", "--help"]:
    print("--ignore-user-config --ignore-rules --ephemeral --json")
elif argv[0] == "login" and argv[-1] == "status":
    print("Logged in using ChatGPT")
else:
    assert argv[-1] == "-"
    assert "--ephemeral" in argv and "--ignore-user-config" in argv
    assert 'web_search="disabled"' in argv and "shell_tool" in argv
    assert "teste enviado" in sys.stdin.read() and "teste enviado" not in argv
    print(json.dumps({"type":"item.completed","item":{"type":"agent_message","text":"fixture"}}))
    print(json.dumps({"type":"turn.completed","usage":{"input_tokens":2}}))
""")
            mock_codex.chmod(0o700)
            output = []
            with patch.object(codex_cli, "executable", return_value=str(mock_codex)):
                usage = codex_cli.generate("", "teste enviado", [], Cancellation(), output.append)
            self.assertEqual(output, ["fixture"])
            self.assertEqual(usage, {"input_tokens": 2})
