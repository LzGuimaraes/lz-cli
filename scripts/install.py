#!/usr/bin/python3
import sys
from pathlib import Path

source = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(source))
from basalto.core import BasaltoError
from basalto.install import install

try:
    install(source)
except (BasaltoError, OSError) as exc:
    print(f"Basalto: {exc}", file=sys.stderr)
    raise SystemExit(1)
