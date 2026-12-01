"""Checkpoint each customer and its active hits atomically after a published generation."""

import json
from datetime import UTC, datetime, timedelta

from filelock import FileLock

from screener.domain import Query
from screener.providers.adapters import selected
from screener.providers.screening import screen_selected
from screener.review.audit import event
from screener.review.workflow import customer_fingerprint, fingerprint, save_search
from screener.storage import active_policy, now


def enrol(db, actor, list_name, query, keys):
    if not list_name.strip() or len(list_name) > 80 or not query.customer_ref:
        raise ValueError("Supply a list name and stable customer reference.")
    keys = selected(keys)
    db.execute(
        """INSERT INTO monitored(list_name,customer,query,providers) VALUES(?,?,?,?)
        ON CONFLICT(customer) DO UPDATE SET list_name=excluded.list_name,query=excluded.query,
        providers=excluded.providers,generation='',next_attempt='',revision=monitored.revision+1""",
        (
            list_name.strip(),
            query.customer_ref,
            query.model_dump_json(),
            json.dumps(keys),
        ),
    )
    event(
        db,
        actor,
        "monitoring.saved",
        query.customer_ref,
        list=list_name,
        providers=keys,
    )


def run_pending(store, local, *, limit=50):
    processed = 0
    with FileLock(str(store.directory / "monitoring.lock"), timeout=0):
        for _ in range(limit):
            # A refresh can publish while HTTP runs. Discard that stale result before commit.
            generation = local.path.read_text().strip()
            with store.connect() as db:
                row = db.execute(
                    """SELECT * FROM monitored WHERE generation!=? AND next_attempt<=?
                       ORDER BY coalesce(last_run,''),id LIMIT 1""",
                    (generation, now()),
                ).fetchone()
                if not row:
                    break
                policy = active_policy(db, "standard")
            q = Query.model_validate_json(row["query"])
            result = screen_selected(local, q, policy, json.loads(row["providers"]))
            with local.lock, store.connect(write=True) as db:
                current = db.execute(
                    "SELECT revision FROM monitored WHERE id=?", (row["id"],)
                ).fetchone()
                if (
                    not current
                    or current[0] != row["revision"]
                    or local.path.read_text().strip() != generation
                ):
                    continue
                apply_result(db, row, result, policy, generation)
                processed += 1
    return processed


def apply_result(db, row, result, policy, generation):
    actor = "Monitoring worker"
    previous = json.loads(row["active_hits"])
    failed = {p["key"] for p in result["providers"] if not p["completed"]}
    # Keep failed providers' last known hits until a successful comparison is possible.
    uncertain = failed | {p["key"] for p in result["providers"] if p.get("limited")}
    active = {k: v for k, v in previous.items() if v["provider_key"] in uncertain}
    seen = {}
    subject = customer_fingerprint(result["query"])
    for hit in result["matches"]:
        record = hit["record"]
        key = json.dumps([hit["provider"], record["id"]])
        content = fingerprint({k: v for k, v in record.items() if k != "url"})
        sig = fingerprint([subject, content])
        old = previous.get(key)
        last = db.execute(
            """SELECT * FROM alerts WHERE customer=? AND source=? AND record_id=?
               ORDER BY id DESC LIMIT 1""",
            (row["customer"], hit["provider"], record["id"]),
        ).fetchone()
        # Reuse a referral already raised for these details since the prior pass,
        # including a manual search or suppression recheck racing this worker.
        if (
            last
            and last["customer_hash"] == subject
            and last["record_hash"] == content
            and (not row["last_run"] or last["created"] >= row["last_run"])
        ):
            hit["existing_alert_id"] = last["id"]
        elif old and old["signature"] == sig:
            hit["existing_alert_id"] = old["alert"]
        seen[key] = (hit, sig)
    result["monitoring"] = {
        "list": row["list_name"],
        "customer": row["customer"],
        "generation": generation,
    }
    sid = save_search(db, actor, result, policy)
    for key, (hit, sig) in seen.items():
        active[key] = {
            "signature": sig,
            "alert": hit.get("existing_alert_id") or hit["alert_id"],
            "provider_key": hit["provider_key"],
        }
    retry = (datetime.now(UTC) + timedelta(minutes=5)).isoformat() if failed else ""
    db.execute(
        """UPDATE monitored SET generation=?,last_run=?,active_hits=?,latest_search=?,next_attempt=?
                  WHERE id=?""",
        (
            row["generation"] if failed else generation,
            now(),
            json.dumps(active),
            sid,
            retry,
            row["id"],
        ),
    )
    event(
        db,
        actor,
        "monitoring.screened",
        row["customer"],
        search=sid,
        new_alerts=sum("existing_alert_id" not in h for h in result["matches"]),
        complete=not failed,
    )
