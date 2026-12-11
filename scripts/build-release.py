#!/usr/bin/python3
"""Gera o pacote Debian, o instalador genérico e hashes a partir de uma revisão Git."""

import argparse
import gzip
import hashlib
import io
import os
import shutil
import subprocess
import tarfile
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
CONTENTS = ("lz", "services", "extensions", "scripts/install.py", "scripts/uninstall.py",
            "scripts/install-ocr.py", "pyproject.toml", "README.md", "INSTALL.md", "ARCHITECTURE.md",
            "CHANGELOG.md", "PHASE2.md", "RECOVERY.md", "SECURITY.md", "INTELLIGENCE.md",
            "TERMINAL.md", "PRODUCTIVITY.md", "DISTRIBUTION.md", "THIRD-PARTY.md")
LAUNCHER = """#!/usr/bin/python3
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib/lz-cli"))
from lz.cli import main

raise SystemExit(main())
"""


def git(*args):
    return subprocess.run(("git", "-C", str(ROOT), *args), check=True, stdout=subprocess.PIPE).stdout


def unpack(revision, destination):
    tracked = set(git("ls-tree", "-r", "--name-only", revision).decode().splitlines())
    paths = [name for name in CONTENTS if name in tracked or any(item.startswith(name + "/") for item in tracked)]
    if "LICENSE" in tracked:
        paths.append("LICENSE")
    with tarfile.open(fileobj=io.BytesIO(git("archive", revision, *paths))) as archive:
        archive.extractall(destination, filter="data")
    (destination / ".lz-release").write_text(revision + "\n", encoding="utf-8")


def generic(source, filename, epoch):
    def normalized(entry):
        entry.uid = entry.gid = 0
        entry.uname = entry.gname = "root"
        entry.mtime = epoch
        return entry
    with filename.open("wb") as out, gzip.GzipFile(filename="", fileobj=out, mode="wb", mtime=epoch) as archive:
        with tarfile.open(fileobj=archive, mode="w") as tar:
            for item in sorted(source.iterdir()):
                tar.add(item, arcname=source.name + "/" + item.name, filter=normalized)


def debian(source, result, control_dir, version, epoch):
    lib = control_dir / "usr/lib/lz-cli"
    shutil.copytree(source, lib)
    bin_dir = control_dir / "usr/bin"
    bin_dir.mkdir()
    command = bin_dir / "lz"
    command.write_text(LAUNCHER, encoding="utf-8")
    command.chmod(0o755)
    control = control_dir / "DEBIAN"
    control.mkdir()
    (control / "control").write_text(f"""Package: lz-cli
Version: {version}
Section: utils
Priority: optional
Architecture: all
Maintainer: Lz CLI contributors
Depends: python3 (>= 3.11), python3-psutil
Recommends: python3-gi, gir1.2-gtk-3.0, gir1.2-wnck-3.0, python3-pil, dconf-cli
Suggests: gnome-terminal, x11-xserver-utils, x11-utils, libsecret-tools, tesseract-ocr, ripgrep
Description: Lz productivity tools for Linux
 GTK desktop tools, a local CLI, portable profiles and optional AI.
 User services and preferences can be installed separately per account.
""", encoding="utf-8")
    environment = {**os.environ, "SOURCE_DATE_EPOCH": str(epoch)}
    subprocess.run(("dpkg-deb", "--root-owner-group", "--build", str(control_dir), str(result)),
                   env=environment, check=True)


def build(output, ref):
    revision = git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()
    version = tomllib.loads(git("show", revision + ":pyproject.toml").decode())["project"]["version"]
    epoch = int(git("show", "-s", "--format=%ct", revision).strip())
    output.mkdir(parents=True, exist_ok=True)
    names = (f"lz-{version}-linux.tar.gz", f"lz-cli_{version}_all.deb")
    if any((output / name).exists() for name in (*names, "SHA256SUMS")):
        raise SystemExit("Use um diretório sem artefatos dessa versão.")
    with TemporaryDirectory(prefix=".lz-build-", dir=output) as temporary:
        temp = Path(temporary)
        source = temp / f"lz-{version}"
        unpack(revision, source)
        generic(source, temp / names[0], epoch)
        debian(source, temp / names[1], temp / "debian", version, epoch)
        lines = []
        for name in names:
            with (temp / name).open("rb") as stream:
                lines.append(f"{hashlib.file_digest(stream, 'sha256').hexdigest()}  {name}")
        (temp / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="ascii")
        for name in (*names, "SHA256SUMS"):
            (temp / name).replace(output / name)
    for name in (*names, "SHA256SUMS"):
        print(output / name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Diretório local de destino")
    parser.add_argument("--ref", default="HEAD", help="Revisão Git de origem")
    args = parser.parse_args()
    build(args.directory.resolve(), args.ref)


if __name__ == "__main__":
    main()
