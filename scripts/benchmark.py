#!/usr/bin/python3
"""Mede caminhos usuais da CLI no Linux e aceita um checkout de referência."""

import argparse
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

SOURCE = Path(__file__).resolve().parents[1]
SCENARIOS = {"help": ("help",), "version": ("--version",), "status": ("status", "--json")}


def measure(source, args, env):
    started = perf_counter()
    result = subprocess.run(
        ("/usr/bin/time", "-f", "%M %U %S", sys.executable, "-B", "-m", "lz", *args),
        cwd=source, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        text=True, check=True, timeout=15,
    )
    elapsed = (perf_counter() - started) * 1000
    rss, user, system = map(float, result.stderr.strip().splitlines()[-1].split())
    return elapsed, rss, (user + system) * 1000


def run(count, baseline=None):
    sources = {"candidate": SOURCE}
    if baseline:
        sources = {"baseline": baseline.resolve(), **sources}
    report = {key: {} for key in sources}
    with TemporaryDirectory(prefix="lz-bench-") as temporary:
        env = {**os.environ, "XDG_CONFIG_HOME": temporary + "/config", "XDG_STATE_HOME": temporary + "/state",
               "XDG_DATA_HOME": temporary + "/data", "LC_ALL": "C"}
        for name, command in SCENARIOS.items():
            rows = {key: [] for key in sources}
            for iteration in range(count + 1):
                order = list(sources.items())
                if iteration % 2:
                    order.reverse()
                for key, source in order:
                    result = measure(source, command, env)
                    if iteration:
                        rows[key].append(result)
            for key, samples in rows.items():
                milliseconds, rss, cpu = map(statistics.median, zip(*samples))
                report[key][name] = {"wall_ms": round(milliseconds, 1), "peak_rss_kib": int(rss), "cpu_ms": cpu}
    for key, source in sources.items():
        report[key]["source_bytes"] = sum(
            path.stat().st_size for path in (source / "lz").rglob("*")
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
        )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--samples", type=int, default=9)
    args = parser.parse_args()
    if not 1 <= args.samples <= 50:
        parser.error("as amostras devem estar entre 1 e 50")
    print(json.dumps(run(args.samples, args.baseline), indent=2))


if __name__ == "__main__":
    main()
