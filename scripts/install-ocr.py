#!/usr/bin/python3
"""Extrai pacotes OCR do índice APT local sem modificar o sistema."""

import hashlib
import os
import platform
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from basalto.capture import OCR_HOME, ocr_command
from basalto.core import BasaltoError, private_dir, run


PACKAGES = ("libleptonica6", "libtesseract5", "tesseract-ocr", "tesseract-ocr-eng", "tesseract-ocr-por")
MIRRORS = ("https://old-releases.ubuntu.com/ubuntu/", "https://archive.ubuntu.com/ubuntu/")


def acquire(name, dest):
    details = run("apt-cache", "show", name).stdout
    filename = re.search(r"^Filename: (pool/[a-zA-Z0-9/._+-]+\.deb)$", details, re.M)
    sha = re.search(r"^SHA256: ([a-f0-9]{64})$", details, re.M)
    if filename is None or sha is None or ".." in filename.group(1):
        raise BasaltoError(f"Índice APT local sem metadados utilizáveis para {name}.")
    for mirror in MIRRORS:
        try:
            with urlopen(mirror + filename.group(1), timeout=12) as reply:
                data = reply.read(20 * 1024 * 1024 + 1)
            if len(data) > 20 * 1024 * 1024 or hashlib.sha256(data).hexdigest() != sha.group(1):
                raise BasaltoError(f"Checksum diferente do esperado para {name}.")
            dest.write_bytes(data)
            return
        except (URLError, TimeoutError):
            continue
    raise BasaltoError(f"Não foi possível baixar {name} dos espelhos Ubuntu.")


def main():
    if os.geteuid() == 0 or platform.machine() != "x86_64" or platform.freedesktop_os_release().get("ID") != "ubuntu":
        raise BasaltoError("Este instalador local atende a uma conta Ubuntu x86_64.")
    if OCR_HOME.exists():
        argv, env = ocr_command()
        return subprocess.run([*argv, "--list-langs"], check=True, env=env).returncode
    private_dir(OCR_HOME.parent)
    with TemporaryDirectory(dir=OCR_HOME.parent) as directory:
        temporary = Path(directory)
        staging = temporary / "ocr"
        staging.mkdir()
        for name in PACKAGES:
            deb = temporary / f"{name}.deb"
            acquire(name, deb)
            run("dpkg-deb", "--extract", str(deb), str(staging), timeout=20)
        bins = staging / "usr"
        environment = {
            **os.environ, "LD_LIBRARY_PATH": str(bins / "lib/x86_64-linux-gnu"),
            "TESSDATA_PREFIX": str(bins / "share/tesseract-ocr/5/tessdata"),
        }
        result = subprocess.run([str(bins / "bin/tesseract"), "--list-langs"], env=environment, check=True,
                                capture_output=True, text=True, timeout=8)
        if not {"eng", "por"}.issubset(result.stdout.splitlines()):
            raise BasaltoError("A validação dos modelos de OCR falhou.")
        staging.rename(OCR_HOME)
        print(result.stdout.rstrip())
    return 0


try:
    raise SystemExit(main())
except (BasaltoError, OSError, subprocess.SubprocessError) as exc:
    print(f"Basalto OCR: {exc}", file=sys.stderr)
    raise SystemExit(1)
