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
            """SELECT r.*,s.result,s.policy FROM suppressions r JOIN alerts parent ON parent.id=r.case_id JOIN alerts a ON a.search_id=parent.search_id AND a.source=r.source AND a.record_id=r.record_id
             JOIN searches s ON s.id=a.search_id LEFT JOIN suppression_checks c ON c.rule_id=r.id
             WHERE coalesce(json_extract(s.result,'$.matches['||a.position||'].provider_key'),'local')='local'
             AND r.ended IS NULL AND (r.expires<=? OR c.generation IS NULL OR c.generation!=?)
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


def recheck_external_expiries(store, local):
    """Reopen expired rules only against the original adapter; keep failures retryable."""
    from datetime import UTC, datetime, timedelta
    from screener.providers.screening import screen_selected

    with store.connect() as db:
        pending = db.execute(
            """SELECT r.id, s.result, s.policy,
                  json_extract(s.result,'$.matches['||a.position||'].provider_key') AS provider_key
              FROM suppressions r JOIN alerts parent ON parent.id=r.case_id JOIN alerts a ON a.search_id=parent.search_id AND a.source=r.source AND a.record_id=r.record_id JOIN searches s ON s.id=a.search_id
              LEFT JOIN suppression_retry retry ON retry.rule_id=r.id
              WHERE r.ended IS NULL AND r.expires<=? AND coalesce(retry.retry_at,'')<=?
                AND json_extract(s.result,'$.matches['||a.position||'].provider_key')!='local'
              ORDER BY r.expires LIMIT 16""",
            (now(), now()),
        ).fetchall()
    for rule in pending:
        with store.connect() as db:
            policy = active_policy(db, json.loads(rule["policy"])["appetite"])
        query = Query.model_validate(json.loads(rule["result"])["query"])
        result = screen_selected(local, query, policy, [rule["provider_key"]])
        with store.connect(write=True) as db:
            current = db.execute(
                "SELECT * FROM suppressions WHERE id=? AND ended IS NULL", (rule["id"],)
            ).fetchone()
            if not current:
                continue
            if not result["completed"]:
                retry_at = (datetime.now(UTC) + timedelta(minutes=5)).isoformat()
                db.execute(
                    "INSERT INTO suppression_retry VALUES(?,?) ON CONFLICT(rule_id) DO UPDATE SET retry_at=excluded.retry_at",
                    (rule["id"], retry_at),
                )
                continue
            end_suppression(db, current, "Local review worker", "Expired")
            save_search(db, "Local review worker", result, policy)
