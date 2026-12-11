"""Inspect reachable Git objects before publication. Run a secret scanner separately."""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def git(*args, data=None):
    return subprocess.check_output(["git", *args], cwd=ROOT, input=data)


def main():
    objects = git("rev-list", "--objects", "--all")
    details = git(
        "cat-file", "--batch-check=%(objecttype) %(objectsize) %(rest)", data=objects
    )
    blobs = []
    flagged = []
    sensitive = re.compile(
        r"(^|/)(\.screening|\.venv|secrets|backups|batch-indexes|node_modules)(/|$)"
        r"|(^|/)\.env($|\.)|\.(db|sqlite\d*|pem|pfx|p12|key|dump|bak|zip|gz)(-|$)"
        r"|(^|/)(targets\.(nested|simple)|entities\.ftm)\.",
        re.I,
    )
    for line in details.decode("utf-8", "replace").splitlines():
        if line.startswith("blob "):
            _, size, path = line.split(" ", 2)
            blobs.append((int(size), path))
            if int(size) >= 5 * 1024**2:
                flagged.append(path)
    # Check every historical filename, including renamed copies of the same blob.
    paths = set(git("log", "--all", "--format=", "--name-only", "-z").split(b"\0"))
    for raw in sorted(paths):
        path = raw.decode("utf-8", "replace").strip()
        if sensitive.search(path) and path != ".env.example":
            flagged.append(path)
        if path.lower().endswith((".csv", ".json", ".jsonl", ".xlsx", ".parquet")):
            print("Review data-like file:", path)
    print(f"{len(blobs)} blobs. Largest by bytes:", max(blobs))
    if flagged:
        raise SystemExit("Review before publishing: " + ", ".join(sorted(set(flagged))))
    print("No blocked filenames or blobs of 5 MiB or more. Review contents separately.")


if __name__ == "__main__":
    main()
