"""Transactional local workflow store, separate from replaceable provider generations."""

import os
import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from screener.review.audit import event
from screener.domain import THRESHOLDS

APPETITES = ("strict", "standard", "relaxed")


def now():
    return datetime.now(UTC).isoformat(timespec="microseconds")


class Store:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.postgres = os.getenv("FOLIO_DATABASE_BACKEND", "sqlite") == "postgres"
        self.path = self.directory / "workbench.sqlite"

    @contextmanager
    def connect(self, write=False):
        if self.postgres:
            from screener.postgres import connect

            with connect(write) as db:
                yield db
            return
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def initialize(self):
        if self.postgres:
            from screener.postgres import migrate

            verify = os.getenv("FOLIO_SCHEMA_MODE") == "verify"
            with self.connect(write=not verify) as db:
                migrate(db, verify)
                if not verify:
                    self.seed(db)
            return
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS policies (
                    appetite TEXT NOT NULL, revision INTEGER NOT NULL,
                    effective TEXT NOT NULL, created TEXT NOT NULL,
                    author TEXT NOT NULL, reason TEXT NOT NULL, thresholds TEXT NOT NULL,
                    PRIMARY KEY(appetite,revision), UNIQUE(appetite,effective));
                CREATE TRIGGER IF NOT EXISTS policy_no_replacement BEFORE INSERT ON policies
                    WHEN EXISTS (SELECT 1 FROM policies WHERE appetite=NEW.appetite
                       AND (revision=NEW.revision OR effective=NEW.effective))
                    BEGIN SELECT RAISE(ABORT,'Duplicate policy version or effective time'); END;
                CREATE TRIGGER IF NOT EXISTS policy_no_update BEFORE UPDATE ON policies
                    BEGIN SELECT RAISE(ABORT,'Immutable policy'); END;
                CREATE TRIGGER IF NOT EXISTS policy_no_delete BEFORE DELETE ON policies
                    BEGIN SELECT RAISE(ABORT,'Immutable policy'); END;
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY, filename TEXT NOT NULL, created TEXT NOT NULL,
                    status TEXT NOT NULL, headers TEXT NOT NULL, mapping TEXT, policy TEXT,
                    snapshot TEXT, generation TEXT, message TEXT NOT NULL DEFAULT '');
                CREATE TABLE IF NOT EXISTS rows (
                    job TEXT NOT NULL REFERENCES jobs(id), n INTEGER NOT NULL, raw TEXT NOT NULL,
                    query TEXT, error TEXT, result TEXT, PRIMARY KEY(job,n));
                CREATE INDEX IF NOT EXISTS rows_pending ON rows(job,n)
                    WHERE query IS NOT NULL AND result IS NULL;
                CREATE TABLE IF NOT EXISTS outcomes (
                    job TEXT NOT NULL, n INTEGER NOT NULL, pos INTEGER NOT NULL, kind TEXT NOT NULL,
                    name TEXT NOT NULL, listed TEXT, record_id TEXT, topics TEXT NOT NULL,
                    score REAL, referred INTEGER NOT NULL, PRIMARY KEY(job,n,pos),
                    FOREIGN KEY(job,n) REFERENCES rows(job,n));
            """)
        with self.connect(write=True) as db:
            schema = Path(__file__).with_name("review") / "schema.sql"
            db.executescript(schema.read_text(encoding="utf-8"))
            db.execute("BEGIN IMMEDIATE")
            if "actor" not in {
                r["name"] for r in db.execute("PRAGMA table_info(jobs)")
            }:
                db.execute(
                    "ALTER TABLE jobs ADD COLUMN actor TEXT NOT NULL DEFAULT 'Legacy (unknown)'"
                )
            self.seed(db)

    @staticmethod
    def seed(db):
        from screener.review.workflow import import_legacy_results

        import_legacy_results(db)
        for appetite, delta in (("strict", -6), ("standard", 0), ("relaxed", 6)):
            thresholds = {k: v + delta for k, v in THRESHOLDS.items()}
            epoch = "1970-01-01T00:00:00.000000+00:00"
            if db.execute(
                "SELECT 1 FROM policies WHERE appetite=? LIMIT 1", (appetite,)
            ).fetchone():
                continue
            db.execute(
                "INSERT INTO policies VALUES (?,?,?,?,?,?,?)",
                (
                    appetite,
                    1,
                    epoch,
                    epoch,
                    "Folio",
                    "Initial portfolio policy",
                    json.dumps(thresholds),
                ),
            )
            event(
                db,
                "Folio",
                "policy.initialised",
                f"{appetite}-1",
                thresholds=thresholds,
            )


def policy_dict(row):
    return {
        **dict(row),
        "version": f"{row['appetite']}-{row['revision']}",
        "thresholds": json.loads(row["thresholds"]),
    }


def active_policy(db, appetite, at=None):
    if appetite not in APPETITES:
        raise ValueError("Choose strict, standard or relaxed.")
    row = db.execute(
        "SELECT * FROM policies WHERE appetite=? AND effective<=? ORDER BY effective DESC LIMIT 1",
        (appetite, at or now()),
    ).fetchone()
    return policy_dict(row)


def create_policy(store, appetite, thresholds, author, reason, effective=None):
    if appetite not in APPETITES or set(thresholds) != set(THRESHOLDS):
        raise ValueError("Select an appetite and enter all three thresholds.")
    if any(type(v) is not int or not 0 <= v <= 100 for v in thresholds.values()):
        raise ValueError("Thresholds must be whole numbers from 0 to 100.")
    if not author.strip() or not reason.strip() or len(reason) > 500:
        raise ValueError("An author and a reason of 1–500 characters are required.")
    with store.connect(write=True) as db:
        created = now()
        if effective:
            try:
                dt = datetime.fromisoformat(effective)
                if dt.tzinfo is None:
                    raise ValueError()
                effective = dt.astimezone(UTC).isoformat(timespec="microseconds")
            except ValueError as exc:
                raise ValueError("Enter an ISO timestamp with its time zone.") from exc
            if effective < created:
                raise ValueError(
                    "Choose a future time or leave it blank for immediate use."
                )
        else:
            effective = created
        revision = db.execute(
            "SELECT MAX(revision)+1 FROM policies WHERE appetite=?", (appetite,)
        ).fetchone()[0]
        try:
            db.execute(
                "INSERT INTO policies VALUES (?,?,?,?,?,?,?)",
                (
                    appetite,
                    revision,
                    effective,
                    created,
                    author,
                    reason.strip(),
                    json.dumps(thresholds),
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError("A version already takes effect at that instant.") from exc
        version = f"{appetite}-{revision}"
        event(
            db,
            author,
            "policy.created",
            version,
            thresholds=thresholds,
            effective=effective,
            reason=reason,
        )
        return version
