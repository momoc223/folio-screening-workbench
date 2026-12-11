"""Cold, paired workflow/index backups for the Compose edition."""

import argparse
import hashlib
import json
import subprocess
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("operation", choices=["backup", "restore"])
parser.add_argument("directory", type=Path)
parser.add_argument(
    "--project",
    required=True,
    help="Restore requires an empty, separate Compose project.",
)
args = parser.parse_args()
folder = args.directory.resolve()
compose = ["docker", "compose", "-p", args.project]


def run(*cmd, **kwargs):
    return subprocess.run([*compose, *cmd], cwd=ROOT, check=True, **kwargs)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


database = folder / "workflow.dump"
index = folder / "index.tar.gz"
manifest = folder / "manifest.json"
if args.operation == "backup":
    folder.mkdir(parents=True, exist_ok=False, mode=0o700)
    run("stop", "proxy", "app")
    try:
        with database.open("xb") as out:
            run(
                "exec",
                "-T",
                "db",
                "pg_dump",
                "-U",
                "folio_owner",
                "-d",
                "folio",
                "-Fc",
                "--no-owner",
                "--no-acl",
                stdout=out,
            )
        with index.open("xb") as out:
            run(
                "run",
                "--rm",
                "--no-deps",
                "-T",
                "--entrypoint",
                "tar",
                "app",
                "--hard-dereference",
                "-czf",
                "-",
                "-C",
                "/var/lib/folio",
                ".",
                stdout=out,
            )
        manifest.write_text(
            json.dumps(
                {
                    "project": args.project,
                    "release": "1.0.0",
                    "workflow": digest(database),
                    "index": digest(index),
                },
                indent=2,
            )
        )
    finally:
        run("start", "app", "proxy")
else:
    saved = json.loads(manifest.read_text())
    if (
        saved["project"] == args.project
        or saved["workflow"] != digest(database)
        or saved["index"] != digest(index)
    ):
        raise SystemExit(
            "Use a separate empty project and a complete, checksum-verified backup."
        )
    with tarfile.open(index) as archive:
        for member in archive:
            if (
                Path(member.name).is_absolute()
                or ".." in Path(member.name).parts
                or not (member.isfile() or member.isdir())
            ):
                raise SystemExit("Unexpected backup path or member type.")
    if run("ps", "--all", "-q", capture_output=True).stdout.strip():
        raise SystemExit("Restore requires a new project without existing containers.")
    run("up", "--wait", "-d", "db")
    checked = run(
        "exec",
        "-T",
        "db",
        "psql",
        "-U",
        "folio_owner",
        "-d",
        "folio",
        "-Atc",
        "SELECT count(*) FROM pg_tables WHERE schemaname='public'",
        capture_output=True,
    )
    if checked.stdout.strip() != b"0":
        raise SystemExit("Destination database is not empty.")
    run(
        "run",
        "--rm",
        "-T",
        "--no-deps",
        "--entrypoint",
        "sh",
        "app",
        "-ec",
        'test -z "$(ls -A /var/lib/folio)"',
    )
    with database.open("rb") as f:
        run(
            "exec",
            "-T",
            "db",
            "pg_restore",
            "--exit-on-error",
            "--single-transaction",
            "--no-owner",
            "--no-acl",
            "-U",
            "folio_owner",
            "-d",
            "folio",
            stdin=f,
        )
    with index.open("rb") as f:
        run(
            "run",
            "--rm",
            "--no-deps",
            "-T",
            "--entrypoint",
            "tar",
            "app",
            "-xzf",
            "-",
            "-C",
            "/var/lib/folio",
            stdin=f,
        )
    run(
        "exec",
        "-T",
        "db",
        "psql",
        "-U",
        "folio_owner",
        "-d",
        "folio",
        "-v",
        "ON_ERROR_STOP=1",
        "-c",
        "TRUNCATE sessions,oidc_flows;",
    )
    print("Restored. Confirm TLS ports and host before starting this project.")
