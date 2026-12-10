"""Ponto de extensão para integrações externas com confirmação por operação."""

import subprocess

from .core import BasaltoError, config


CAPABILITIES = {
    "translation": "traduzir o texto",
    "terminal-error": "explicar o erro do terminal",
    "file-search": "interpretar a pesquisa de arquivos",
    "code-explanation": "explicar o código selecionado",
    "command-suggestion": "sugerir um comando",
    "system-diagnosis": "analisar o diagnóstico",
    "log-analysis": "analisar os logs selecionados",
}


def configured(capability):
    argv = config()["provider"].get(capability)
    if not isinstance(argv, list) or not argv or not all(isinstance(item, str) and "\0" not in item for item in argv):
        return None
    return argv


def request(capability, text, *, approved=False):
    if capability not in CAPABILITIES:
        raise BasaltoError("Capacidade desconhecida.")
    if not approved:
        raise BasaltoError("Confirme o envio deste texto ao provedor.")
    argv = configured(capability)
    if not argv:
        raise BasaltoError("Configure o comando do provedor antes de usar esta operação.")
    if not isinstance(text, str) or len(text.encode()) > 1024 ** 2:
        raise BasaltoError("Selecione até 1 MiB de texto.")
    try:
        result = subprocess.run(argv, input=text, capture_output=True, text=True, timeout=45, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise BasaltoError("O provedor configurado não respondeu.") from exc
    return result.stdout.strip()
