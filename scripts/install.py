#!/usr/bin/python3
import argparse
import sys
from pathlib import Path

source = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(source))
from lz.core import LzError
from lz.install import install
from lz.migration import migrate_existing

parser = argparse.ArgumentParser(description="Instala o comando lz na conta da sessão gráfica.")
parser.add_argument("--relocate-from", type=Path, metavar="DIRETÓRIO",
                    help="Origem registrada, ao mover o repositório da instalação existente")
args = parser.parse_args()
try:
    with migrate_existing():
        install(source, args.relocate_from)
except (LzError, OSError) as exc:
    print(f"Lz: {exc}", file=sys.stderr)
    raise SystemExit(1)
