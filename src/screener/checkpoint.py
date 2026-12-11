"""Optional operator-side verification of the audit prefix, independent of app writes."""

import argparse
import base64
import hashlib
import json
from pathlib import Path
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from screener.datasets import provider
from screener.storage import Store, now


def chain(db, through=None):
    digest = bytes(32)
    count = last = 0
    sql = "SELECT id,at,actor,action,subject,detail FROM audit"
    params = ()
    if through is not None:
        sql += " WHERE id<=?"
        params = (through,)
    for row in db.execute(sql + " ORDER BY id", params):
        last = row["id"]
        count += 1
        payload = json.dumps(
            dict(row), sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
        digest = hashlib.sha256(digest + payload).digest()
    return {"last": last, "count": count, "sha256": digest.hex()}


def encode(body):
    return json.dumps(body, sort_keys=True, separators=(",", ":")).encode()


def sign(db, private):
    body = {"format": "folio-audit-1", "created": now(), **chain(db)}
    return {
        "body": body,
        "signature": base64.b64encode(private.sign(encode(body))).decode(),
    }


def verify(db, public, checkpoint):
    body = checkpoint["body"]
    public.verify(
        base64.b64decode(checkpoint["signature"], validate=True), encode(body)
    )
    expected = chain(db, body["last"])
    if body["format"] != "folio-audit-1" or any(
        body[k] != v for k, v in expected.items()
    ):
        raise ValueError("Audit prefix changed.")
    return expected["count"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["sign", "verify"])
    parser.add_argument("key", type=Path)
    parser.add_argument("checkpoint", type=Path)
    args = parser.parse_args()
    material = args.key.read_bytes()
    with Store(provider().directory).connect() as db:
        if args.operation == "sign":
            private = serialization.load_pem_private_key(material, password=None)
            if not isinstance(private, Ed25519PrivateKey):
                raise SystemExit("An Ed25519 signing key is required.")
            with args.checkpoint.open("x", encoding="utf-8") as out:
                json.dump(sign(db, private), out)
        else:
            public = serialization.load_pem_public_key(material)
            if not isinstance(public, Ed25519PublicKey):
                raise SystemExit("An Ed25519 verification key is required.")
            try:
                count = verify(
                    db, public, json.loads(args.checkpoint.read_text(encoding="utf-8"))
                )
            except (InvalidSignature, ValueError, KeyError, TypeError):
                raise SystemExit("Checkpoint verification failed.") from None
            print(f"Verified {count} audit events through the signed checkpoint.")


if __name__ == "__main__":
    main()
