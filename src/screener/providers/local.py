"""One writer builds a private generation. Readers pin a complete generation per request."""
import json
import os
import sqlite3
import tempfile
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import jellyfish
from filelock import FileLock

from screener.domain import CandidatePage, Query, Record
from screener.matching.names import form, identifier_key
from .opensanctions import read_records

LIMIT = 100


def tokens(value):
    result = {"t" + t for t in value.split()}
    result.update("p" + jellyfish.metaphone(t).lower() for t in value.split() if len(t) >= 3)
    for t in value.split():
        result.update("g" + t[i:i + 3] for i in range(len(t) - 2))
    return result


def build(path, source, fmt, metadata):
    """The caller owns the writer lock. Any exception leaves the active index untouched."""
    path = Path(path)
    fd, work = tempfile.mkstemp(dir=path.parent, suffix=".building")
    os.close(fd)
    work = Path(work)
    skipped = Counter()
    count = 0
    try:
        with closing(sqlite3.connect(work)) as db:
            db.executescript("""
                PRAGMA journal_mode=OFF;
                CREATE TABLE record (id TEXT UNIQUE NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL);
                CREATE TABLE identifier (kind TEXT, value TEXT, rid INTEGER);
                CREATE VIRTUAL TABLE terms USING fts5(keys, content='');
                CREATE VIRTUAL TABLE vocabulary USING fts5vocab(terms, 'row');
                CREATE TABLE metadata (payload TEXT NOT NULL);
            """)
            for schema, rec in read_records(source, fmt):
                if rec is None:
                    skipped[schema] += 1
                    continue
                rid = db.execute("INSERT INTO record VALUES (?,?,?)",
                                 (rec.id, rec.kind, rec.model_dump_json())).lastrowid
                keys = set()
                for n in [rec.name, *rec.aliases]:
                    keys.update(tokens(form(n, rec.kind)))
                db.execute("INSERT INTO terms(rowid,keys) VALUES (?,?)", (rid, " ".join(sorted(keys))))
                for ident in rec.identifiers:
                    db.execute("INSERT INTO identifier VALUES (?,?,?)",
                               (ident.kind, identifier_key(ident.kind, ident.value), rid))
                count += 1
            if not count:
                raise ValueError("No supported records; the previous index is still active")
            db.execute("CREATE INDEX identifier_lookup ON identifier(kind,value)")
            db.execute("INSERT INTO terms(terms) VALUES ('optimize')")
            snapshot = dict(metadata, records=count, skipped=dict(skipped),
                            imported_at=datetime.now(timezone.utc).isoformat())
            db.execute("INSERT INTO metadata VALUES (?)", (json.dumps(snapshot),))
            db.commit()
            if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ValueError("SQLite integrity check failed")
        # Generation files also allow concurrent readers on Windows during refresh.
        # Publish the generation name with a single atomic pointer replacement.
        pointer = work.with_suffix(".pointer")
        generation = work.with_suffix(".sqlite")
        os.replace(work, generation)
        pointer.write_text(generation.name, encoding="utf-8")
        os.replace(pointer, path)
        return snapshot
    finally:
        work.unlink(missing_ok=True)


class LocalProvider:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / "active"
        self.lock = FileLock(str(self.directory / "refresh.lock"))

    def connect(self):
        generation = self.path.read_text(encoding="utf-8").strip()
        uri = (self.directory / generation).resolve().as_uri() + "?mode=ro&immutable=1"
        return sqlite3.connect(uri, uri=True)

    def snapshot(self):
        with closing(self.connect()) as db:
            return json.loads(db.execute("SELECT payload FROM metadata").fetchone()[0])

    def candidates(self, query: Query):
        keys = sorted(tokens(form(query.name, query.kind)))
        with closing(self.connect()) as db:
            snapshot = json.loads(db.execute("SELECT payload FROM metadata").fetchone()[0])
            rids = set()
            limited = False
            if query.id_kind:
                rows = db.execute("""SELECT rid FROM identifier WHERE kind=? AND value=?""",
                                  (query.id_kind, identifier_key(query.id_kind, query.id_value)))
                rids.update(r[0] for r in rows)
            grams = [k for k in keys if k.startswith("g")]
            words = [k for k in keys if not k.startswith("g")]
            # Rarest available grams give spelling variants an independent retrieval lane.
            if grams:
                marks = ",".join("?" for _ in grams)
                grams = [r[0] for r in db.execute(
                    f"SELECT term FROM vocabulary WHERE term IN ({marks}) ORDER BY doc,term LIMIT 6", grams)]
            for lane in (words, grams):
                if not lane:
                    continue
                rows = db.execute("""SELECT terms.rowid FROM terms JOIN record ON record.rowid=terms.rowid
                                     WHERE terms MATCH ? AND record.kind=? ORDER BY rank, terms.rowid LIMIT ?""",
                                  (" OR ".join('"' + k + '"' for k in lane), query.kind, LIMIT + 1)).fetchall()
                limited |= len(rows) > LIMIT
                rids.update(r[0] for r in rows[:LIMIT])
            records = []
            for start in range(0, len(rids), 400):
                group = sorted(rids)[start:start + 400]
                marks = ",".join("?" for _ in group)
                rows = db.execute(f"SELECT payload FROM record WHERE kind=? AND rowid IN ({marks})",
                                  (query.kind, *group))
                records.extend(Record.model_validate_json(r[0]) for r in rows)
        return CandidatePage(records=records, snapshot=snapshot, limited=limited)
