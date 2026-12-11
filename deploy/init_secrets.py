"""Generate fresh Compose secrets without displaying or replacing them."""

import os
import secrets
from pathlib import Path

directory = Path(__file__).resolve().parents[1] / "secrets"
directory.mkdir(mode=0o700, exist_ok=True)
for name in ("db_password", "app_db_password", "bootstrap_password"):
    try:
        fd = os.open(directory / name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o444)
    except FileExistsError:
        continue
    # Bind-mounted secret files must be readable by separate UIDs. Restrict the host directory.
    with os.fdopen(fd, "w", encoding="ascii") as f:
        f.write(secrets.token_urlsafe(36))
    (directory / name).chmod(0o444)
print("Secret files ready. Read bootstrap_password privately for first sign-in.")
