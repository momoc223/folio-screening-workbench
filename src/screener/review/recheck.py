"""Recheck only scoped false-positive rules on expiry or a local index replacement."""

import json
from contextlib import closing

from screener.domain import Query
from screener.matching.score import screen
from screener.review.workflow import end_suppression, fingerprint, save_search
from screener.storage import active_policy, now


def recheck(store, provider, *, lock_timeout=-1):
    # Same lock order as batch enqueue. Keep both the record lookup and any
    # subsequent screening on the same active generation.
    with provider.lock.acquire(timeout=lock_timeout), store.connect(write=True) as db:
        generation = provider.path.read_text().strip()
        rules = db.execute(
            """SELECT r.*,s.result,s.policy FROM suppressions r JOIN alerts a ON a.id=r.case_id
             JOIN searches s ON s.id=a.search_id LEFT JOIN suppression_checks c ON c.rule_id=r.id
             WHERE r.ended IS NULL AND (r.expires<=? OR c.generation IS NULL OR c.generation!=?)
             ORDER BY r.id LIMIT 32""",
            (now(), generation),
        ).fetchall()
        if not rules:
            return
        snapshot = provider.snapshot()
        with closing(provider.connect()) as index:
            for r in rules:
                db.execute(
                    "INSERT INTO suppression_checks VALUES(?,?) ON CONFLICT(rule_id) DO UPDATE SET generation=excluded.generation",
                    (r["id"], generation),
                )
                same_provider = snapshot.get("provider", "Local index") == r["source"]
                expired = r["expires"] <= now()
                if not same_provider and not expired:
                    continue
                row = (
                    index.execute(
                        "SELECT payload FROM record WHERE id=?", (r["record_id"],)
                    ).fetchone()
                    if same_provider
                    else None
                )
                material = json.loads(row[0]) if row else {}
                material.pop("url", None)
                if not expired and fingerprint(material) == r["record_hash"]:
                    continue
                reason = (
                    "Expired" if expired else "Listed record changed or was removed"
                )
                end_suppression(db, r, "Local review worker", reason)
                if not same_provider:
                    continue
                q = Query.model_validate(json.loads(r["result"])["query"])
                policy = active_policy(db, json.loads(r["policy"])["appetite"])
                result = screen(provider, q, policy)
                save_search(db, "Local review worker", result, policy)
