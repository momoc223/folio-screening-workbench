import argparse
import hashlib
import json
import logging
import time
from pathlib import Path

from .datasets import COLLECTIONS, configured_collection, ensure_demo, provider, refresh
from .providers.local import build


def main():
    parser = argparse.ArgumentParser(description="Local sanctions screening workbench")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("bootstrap", help="Create the first local administrator")
    commands.add_parser("migrate", help="Apply pending workflow schema migrations")
    bind = commands.add_parser(
        "bind-oidc", help="Bind an existing local user to a verified OIDC subject"
    )
    bind.add_argument("username")
    bind.add_argument("subject")
    serve = commands.add_parser("serve", help="Start the loopback-only demo")
    serve.add_argument("--port", type=int, default=8000)
    for name in ("refresh", "watch", "import"):
        sub = commands.add_parser(name)
        sub.add_argument(
            "--collection", choices=COLLECTIONS, default=configured_collection()
        )
        sub.add_argument("--format", choices=("json", "csv"), default="json")
        if name == "watch":
            sub.add_argument(
                "--hours", type=int, choices=range(1, 169), default=24, metavar="1..168"
            )
        if name == "import":
            sub.add_argument("file", type=Path)
            sub.add_argument("--source-date", help="Publisher date, if known")
    args = parser.parse_args()
    p = provider()
    if args.command in ("migrate", "bind-oidc"):
        from screener.storage import Store
        from screener.oidc import issuer, endpoint
        from screener.review.audit import event

        store = Store(p.directory)
        store.initialize()
        if args.command == "bind-oidc":
            if not issuer() or not 1 <= len(args.subject) <= 255:
                raise SystemExit("Configure the issuer and supply its exact subject.")
            with store.connect(write=True) as db:
                if not db.execute(
                    "SELECT 1 FROM users WHERE username=? AND active=1",
                    (args.username,),
                ).fetchone():
                    raise SystemExit("Provision the named active local account first.")
                db.execute(
                    "INSERT INTO oidc_links VALUES(?,?,?)",
                    (endpoint(issuer()), args.subject, args.username),
                )
                event(
                    db,
                    "Deployment operator",
                    "oidc.bound",
                    args.username,
                    issuer=issuer(),
                )
    elif args.command == "bootstrap":
        from .review.accounts import bootstrap
        from .storage import Store

        bootstrap(Store(p.directory))
    elif args.command == "serve":
        import uvicorn

        ensure_demo(p)
        uvicorn.run(
            "screener.web.app:app", host="127.0.0.1", port=args.port, access_log=False
        )
    elif args.command == "import":
        with p.lock, args.file.open("rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
            result = build(
                p.path,
                args.file,
                args.format,
                {
                    "collection": args.collection,
                    "version": digest[:16],
                    "checksum": digest,
                    "demo": False,
                    "provider": "OpenSanctions local",
                    "source_date": args.source_date,
                    "format": args.format,
                },
            )
        print(json.dumps(result, indent=2))
    elif args.command == "refresh":
        print(json.dumps(refresh(p, args.collection, args.format), indent=2))
    else:
        while True:
            try:
                print(json.dumps(refresh(p, args.collection, args.format)), flush=True)
            except Exception:
                logging.exception("Refresh failed; previous generation remains active")
            time.sleep(args.hours * 3600)


if __name__ == "__main__":
    main()
