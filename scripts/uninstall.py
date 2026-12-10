#!/usr/bin/python3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lz.core import LzError
from lz.install import uninstall

if sys.argv[1:] != ["--yes"]:
    raise SystemExit("Use --yes para confirmar a desinstalação da aplicação Lz.")
try:
    uninstall()
except (LzError, OSError) as exc:
    print(f"Lz: {exc}", file=sys.stderr)
    raise SystemExit(1)
