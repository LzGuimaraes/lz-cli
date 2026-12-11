"""Integração textual usando o modo efêmero e a autenticação oficial do Codex."""

import json
import os
import selectors
import shutil
import signal
import subprocess
import time
from tempfile import TemporaryDirectory, TemporaryFile

from ..core import LzError
from .transport import MAX_RESPONSE, ProviderError, decode

ENV_KEYS = {"HOME", "PATH", "LANG", "LC_ALL", "CODEX_HOME", "XDG_RUNTIME_DIR",
            "XDG_CONFIG_HOME", "XDG_DATA_HOME", "DBUS_SESSION_BUS_ADDRESS", "TMPDIR",
            "SSL_CERT_FILE", "SSL_CERT_DIR"}
DISABLED = ("shell_tool", "unified_exec", "shell_snapshot", "multi_agent",
            "apps", "browser_use", "browser_use_external", "skill_mcp_dependency_install", "hooks")
AUTH_STORE = 'cli_auth_credentials_store="auto"'
CONFIG = ('model_provider="openai"', AUTH_STORE, 'web_search="disabled"', 'check_for_update_on_startup=false',
          'project_doc_max_bytes=0', 'mcp_servers={}', 'history.persistence="none"',
          'approval_policy="never"', 'allow_login_shell=false')


def environment():
    return {key: value for key, value in os.environ.items() if key in ENV_KEYS}


def executable():
    binary = shutil.which("codex")
    if not binary:
        raise LzError("O Codex CLI não está disponível no PATH.")
    return binary


def check():
    binary = executable()
    try:
        result = subprocess.run([binary, "exec", "--help"], env=environment(), timeout=8,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        raise LzError("O Codex CLI não respondeu.") from None
    if result.returncode or any(flag not in result.stdout for flag in
                               (b"--ignore-user-config", b"--ignore-rules", b"--ephemeral", b"--json")):
        raise LzError("A versão do Codex CLI não oferece os controles exigidos para o modo efêmero.")
    return binary


def status(check_binary=False):
    binary = check()
    try:
        result = subprocess.run([binary, "login", "-c", AUTH_STORE, "status"], env=environment(), timeout=10,
                                capture_output=True, text=True)
    except (OSError, subprocess.SubprocessError):
        raise LzError("Não foi possível conferir a autenticação do Codex CLI.") from None
    if result.returncode or "logged in using chatgpt" not in (result.stdout + result.stderr).lower():
        raise LzError("Entre com ChatGPT pelo comando oficial codex login.")
    return binary if check_binary else "Sessão ChatGPT detectada no Codex CLI."


def command(binary, directory, model):
    argv = [binary, "exec", "--ignore-user-config", "--ignore-rules", "--ephemeral", "--json",
            "--skip-git-repo-check", "--sandbox", "read-only", "--cd", directory]
    for feature in DISABLED:
        argv.extend(("--disable", feature))
    for value in CONFIG:
        argv.extend(("-c", value))
    if model:
        argv.extend(("--model", model))
    return [*argv, "-"]


def stop(process):
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def records(process, cancel):
    deadline = time.monotonic() + 150
    data = b""
    received = 0
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ)
        while time.monotonic() < deadline:
            cancel.check()
            if not selector.select(timeout=.2):
                continue
            chunk = os.read(process.stdout.fileno(), 65536)
            if not chunk:
                if data.strip():
                    yield decode(data, check_error=False)
                return
            received += len(chunk)
            if received > MAX_RESPONSE:
                raise ProviderError("A resposta excedeu o tamanho permitido.")
            lines = (data + chunk).split(b"\n")
            data = lines.pop()
            for line in lines:
                if line.strip():
                    yield decode(line, check_error=False)
    raise ProviderError("O Codex CLI atingiu o tempo limite.", retryable=True)


def generate(model, instructions, messages, cancel, emit):
    cancel.check()
    binary = status(check_binary=True)
    prompt = instructions + "\n\nDados para a operação (JSON)\n" + json.dumps(messages, ensure_ascii=False)
    usage = {}
    with TemporaryDirectory(prefix="lz-codex-") as directory:
        # Usar arquivo anônimo de entrada evita bloqueio caso o CLI não leia stdin.
        with TemporaryFile(dir=directory) as source:
            source.write(prompt.encode())
            source.seek(0)
            cancel.check()
            try:
                process = subprocess.Popen(command(binary, directory, model), stdin=source, stdout=subprocess.PIPE,
                                           stderr=subprocess.DEVNULL, env=environment(), cwd=directory, start_new_session=True)
            except OSError:
                raise ProviderError("Falha ao iniciar o Codex CLI.") from None
            try:
                with cancel.bind(lambda: stop(process)):
                    for event in records(process, cancel):
                        kind = event.get("type")
                        item = event.get("item", {})
                        if kind == "item.completed" and item.get("type") == "agent_message":
                            emit(item.get("text", ""))
                        elif kind == "turn.completed":
                            counts = event.get("usage")
                            if isinstance(counts, dict):
                                usage = {key: counts[key] for key in ("input_tokens", "cached_input_tokens",
                                                                     "output_tokens") if type(counts.get(key)) is int}
                        elif kind in {"error", "turn.failed"}:
                            detail = str(event.get("message", "")) + str(event.get("error", {}))
                            if any(word in detail.lower() for word in ("usage limit", "rate limit", "429")):
                                raise ProviderError("O Codex informou um limite de uso da conta.", retryable=True)
                            raise ProviderError("O Codex CLI informou uma falha ao gerar a resposta.")
                    cancel.check()
                    if process.wait(timeout=3) != 0:
                        raise ProviderError("O Codex CLI terminou com falha.")
            except subprocess.TimeoutExpired:
                raise ProviderError("O Codex CLI não encerrou a requisição.") from None
            finally:
                if process.poll() is None:
                    stop(process)
                    process.wait()
                process.stdout.close()
    return usage
