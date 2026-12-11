"""Credenciais dos endpoints HTTP externas à configuração Lz."""

import shutil
import subprocess

from ..core import LzError

KEYED = ("groq", "gemini", "openrouter")


def credential(provider, operation="lookup", value=None):
    if provider not in KEYED:
        raise LzError("Este provedor gerencia a própria autenticação.")
    executable = shutil.which("secret-tool")
    if not executable:
        raise LzError("O chaveiro Secret Service está indisponível.",
                      hint="Instale secret-tool (libsecret-tools no Ubuntu e Debian).")
    argv = [executable, operation]
    if operation == "store":
        if not value or len(value) > 2048 or any(not ch.isascii() or not ch.isprintable() or ch.isspace()
                                                for ch in value):
            raise LzError("A chave deve ter até 2048 caracteres e ser informada sem espaços.")
        argv.append("--label=Lz Intelligence · " + provider)
    argv.extend(("application", "lz-intelligence", "provider", provider))
    try:
        result = subprocess.run(argv, input=value or "", stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        raise LzError("O chaveiro Secret Service não respondeu.") from None
    if result.returncode:
        raise LzError("Chave ausente ou chaveiro bloqueado.", hint="Use a configuração de credenciais do Lz.")
    return result.stdout.strip() if operation == "lookup" else None
