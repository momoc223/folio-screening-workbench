"""Cross-platform, one-command bootstrap for the local demonstration."""

import hashlib
import os
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    if sys.version_info < (3, 11):
        raise SystemExit("Install Python 3.11 or newer.")
    env = ROOT / ".venv"
    python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    stamp = env / ".workbench-dependencies"
    digest = hashlib.sha256((ROOT / "pyproject.toml").read_bytes()).hexdigest()
    if not python.exists():
        venv.create(env, with_pip=True)
    if not stamp.exists() or stamp.read_text() != digest:
        subprocess.run([python, "-m", "pip", "install", "-e", str(ROOT)], check=True)
        stamp.write_text(digest)
    subprocess.run([python,"-m","screener.cli","bootstrap"],cwd=ROOT,check=True)
    subprocess.run([python, "-m", "screener.cli", "serve"], cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
