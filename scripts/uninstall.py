#!/usr/bin/python3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from basalto.core import BasaltoError
from basalto.install import uninstall

if sys.argv[1:] != ["--yes"]:
    raise SystemExit("Use --yes para confirmar a desinstalação da aplicação Basalto.")
try:
    uninstall()
except (BasaltoError, OSError) as exc:
    print(f"Basalto: {exc}", file=sys.stderr)
    raise SystemExit(1)
