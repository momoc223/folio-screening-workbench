"""Exercise demo.py and its generated environment without displaying credentials."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 8000))
    env = {
        **os.environ,
        "SCREENING_HOME": tmp,
        "PYTHONUNBUFFERED": "1",
        "FOLIO_DATABASE_BACKEND": "sqlite",
    }
    proc = subprocess.Popen(
        [sys.executable, str(ROOT / "demo.py")],
        env=env,
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=os.name != "nt",
    )
    try:
        until = time.monotonic() + 240
        while time.monotonic() < until:
            if proc.poll() is not None:
                raise SystemExit("Demo exited before readiness.")
            try:
                with urlopen("http://127.0.0.1:8000/health", timeout=2) as response:
                    assert json.load(response)["status"] == "ok"
                with urlopen("http://127.0.0.1:8000/login", timeout=2) as response:
                    assert b"Sign in" in response.read()
                print("Demo bootstrap, database/index health and sign-in page passed.")
                break
            except OSError:
                time.sleep(0.4)
        else:
            raise SystemExit("Demo readiness deadline exceeded.")
    finally:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                check=False,
            )
        else:
            import signal

            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(timeout=30)
