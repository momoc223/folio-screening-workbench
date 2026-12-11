"""DB-API boundary for PostgreSQL workflow state and verified migrations."""

import os
import re
import hashlib
import sqlite3
from pathlib import Path
from contextlib import contextmanager
import psycopg


class Row(dict):
    def __getitem__(self, key):
        return (
            tuple(self.values())[key]
            if isinstance(key, int)
            else super().__getitem__(key)
        )


def rows(cursor):
    names = [col.name for col in (cursor.description or ())]
    return lambda values: Row(zip(names, values))


class Cursor:
    def __init__(self, cur):
        self.cur = cur

    def __iter__(self):
        return iter(self.cur)

    def fetchone(self):
        return self.cur.fetchone()

    def fetchall(self):
        return self.cur.fetchall()

    @property
    def rowcount(self):
        return self.cur.rowcount

    @property
    def lastrowid(self):
        return self.fetchone()[0]


class Connection:
    def __init__(self, raw):
        self.raw = raw

    def statement(self, sql):
        # Only application SQL passes through here. All external values are bound.
        sql = sql.replace("%", "%%").replace("?", "%s")
        if re.match(
            r"\s*INSERT INTO (searches|alerts|suppressions|trade_rules|trades)\s*\(",
            sql,
            re.I,
        ):
            sql += " RETURNING id"
        return sql

    def execute(self, sql, params=()):
        try:
            return Cursor(self.raw.execute(self.statement(sql), params))
        except psycopg.IntegrityError as exc:
            raise sqlite3.IntegrityError(
                "Workflow constraint rejected the change."
            ) from exc

    def executemany(self, sql, params):
        with self.raw.cursor() as cur:
            cur.executemany(self.statement(sql), params)


@contextmanager
def connect(write=False):
    opts = {}
    if filename := os.getenv("FOLIO_DB_PASSWORD_FILE"):
        opts["password"] = Path(filename).read_text().rstrip("\r\n")
    with psycopg.connect(
        os.getenv("FOLIO_DATABASE_DSN", ""), row_factory=rows, connect_timeout=5, **opts
    ) as raw:
        if write:
            # Match the local store's single-writer semantics across processes.
            raw.execute("SELECT pg_advisory_xact_lock(381174206)")
        else:
            raw.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        yield Connection(raw)


def migrate(db, verify_only=False):
    if not verify_only:
        db.raw.execute("""CREATE TABLE IF NOT EXISTS schema_versions
            (version text PRIMARY KEY, sha256 text NOT NULL, applied timestamptz DEFAULT now())""")
    files = sorted((Path(__file__).parent / "migrations/postgres").glob("*.sql"))
    if not files:
        raise RuntimeError("Missing workflow migrations.")
    for file in files:
        content = file.read_bytes().replace(b"\r\n", b"\n")
        digest = hashlib.sha256(content).hexdigest()
        old = db.execute(
            "SELECT sha256 FROM schema_versions WHERE version=?", (file.stem,)
        ).fetchone()
        if old:
            if old[0] != digest:
                raise RuntimeError(
                    "Installed migration checksum differs from distribution."
                )
        elif verify_only:
            raise RuntimeError("Workflow migration pending.")
        else:
            db.raw.execute(content.decode())
            db.execute(
                "INSERT INTO schema_versions(version,sha256) VALUES(?,?)",
                (file.stem, digest),
            )
