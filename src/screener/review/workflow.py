"""Review transitions run in the same write transaction as their audit events."""

import hashlib
import json
from datetime import UTC, datetime

from fastapi import HTTPException

from screener.review.audit import event
from screener.review import groups
from screener.storage import now

DECISIONS = ("True match", "False positive", "Escalate")


def fingerprint(value):
    def canonical(item):
        if isinstance(item, dict):
            return {k: canonical(v) for k, v in item.items()}
        if isinstance(item, list):
            return sorted(
                (canonical(v) for v in item),
                key=lambda v: json.dumps(v, sort_keys=True),
            )
        if isinstance(item, str):
            return " ".join(item.casefold().split())
        return item

    return hashlib.sha256(
        json.dumps(canonical(value), sort_keys=True).encode()
    ).hexdigest()


def customer_fingerprint(query):
    return fingerprint({k: v for k, v in query.items() if k != "customer_ref" and v})


def end_suppression(db, rule, actor, reason):
    db.execute("UPDATE suppressions SET ended=? WHERE id=?", (now(), rule["id"]))
    event(db, actor, "suppression.ended", rule["id"], reason=reason)


def save_search(db, actor, result, policy, *, job=None, row_number=None, legacy=False):
    at = now()
    sid = db.execute(
        "INSERT INTO searches(created,actor,result,policy,job,row_number) VALUES (?,?,?,?,?,?)",
        (at, actor, json.dumps(result), json.dumps(policy), job, row_number),
    ).lastrowid
    q = result["query"]
    customer = q.get("customer_ref", "")
    subject_hash = customer_fingerprint(q)
    fallback_source = (
        result["snapshot"]["provider"]
        if "provider" in result["snapshot"]
        else "Local index"
    )
    event(
        db,
        actor,
        "search.imported" if legacy else "search.completed",
        sid,
        policy=result["policy"],
        matches=len(result["matches"]),
        job=job,
        row=row_number,
    )
    if customer and not legacy:
        checked_sources = {
            run["snapshot"].get("provider", "Local index")
            for run in result.get("providers", [])
            if run["completed"]
        }
        if "providers" not in result:
            checked_sources.add(fallback_source)
        for r in db.execute(
            "SELECT * FROM suppressions WHERE customer=? AND ended IS NULL", (customer,)
        ).fetchall():
            if (r["source"] in checked_sources and r["expires"] <= at) or r[
                "customer_hash"
            ] != subject_hash:
                end_suppression(
                    db,
                    r,
                    actor,
                    "Expired" if r["expires"] <= at else "Customer details changed",
                )
    for pos, hit in enumerate(result["matches"]):
        if hit.get("existing_alert_id"):
            continue
        source = hit.get("provider", fallback_source)
        rec = hit["record"]
        record_hash = fingerprint({k: v for k, v in rec.items() if k != "url"})
        rule = None
        if customer and not legacy:
            rule = db.execute(
                """SELECT * FROM suppressions WHERE customer=? AND source=? AND record_id=?
                               AND ended IS NULL ORDER BY id DESC LIMIT 1""",
                (customer, source, rec["id"]),
            ).fetchone()
            if rule and rule["record_hash"] != record_hash:
                end_suppression(db, rule, actor, "Listed record changed")
                rule = None
        state = "Suppressed" if rule else "Open"
        aid = db.execute(
            """INSERT INTO alerts(search_id,position,created,kind,source,record_id,listed,score,state,
                       customer,customer_hash,record_hash,suppression_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                sid,
                pos,
                at,
                q["kind"],
                source,
                rec["id"],
                rec["name"],
                hit["score"],
                state,
                customer,
                subject_hash,
                record_hash,
                rule["id"] if rule else None,
            ),
        ).lastrowid
        sources = {n for listing in rec["listings"] for n in listing["sources"]}
        db.executemany(
            "INSERT INTO alert_sources VALUES (?,?)", [(aid, n) for n in sources]
        )
        hit["alert_id"] = aid
        hit["review_state"] = state
        event(
            db,
            actor,
            "alert.suppressed" if rule else "alert.created",
            aid,
            search=sid,
            rule=rule["id"] if rule else None,
        )
    return sid


def alert(db, aid):
    row = db.execute("SELECT * FROM alerts WHERE id=?", (aid,)).fetchone()
    if row is None:
        raise HTTPException(404, "Alert not found.")
    return dict(row)


def case(db, aid):
    row = db.execute("SELECT * FROM cases WHERE id=?", (aid,)).fetchone()
    if row is None:
        raise HTTPException(404, "Case not found.")
    return dict(row)


def open_case(db, aid, user):
    a = alert(db, aid)
    if db.execute("SELECT 1 FROM cases WHERE id=?", (aid,)).fetchone():
        return
    if a["state"] != "Open":
        raise HTTPException(409, "Only open alerts can become cases.")
    members = groups.open_members(db, a)
    aid = min(members)
    four = db.execute("SELECT four_eyes FROM settings").fetchone()[0]
    db.execute(
        "INSERT INTO cases(id,opened,opened_by,four_eyes) VALUES(?,?,?,?)",
        (aid, now(), user, four),
    )
    db.execute(
        "UPDATE alerts SET state='In review',assignee=coalesce(assignee,?) WHERE id=?",
        (user, aid),
    )
    db.executemany(
        "INSERT INTO case_members(alert_id,case_id) VALUES(?,?)",
        [(member, aid) for member in members],
    )
    groups.propagate(db, aid, user, "opened")
    event(db, user, "case.opened", aid, four_eyes=bool(four), alerts=members)


def assign(db, aid, user, assignee):
    a = alert(db, aid)
    if a["state"] not in ("Open", "In review", "Pending approval", "Escalated"):
        raise HTTPException(409, "This alert is closed.")
    if (
        assignee
        and not db.execute(
            "SELECT 1 FROM users WHERE username=? AND role!='Auditor' AND active=1",
            (assignee,),
        ).fetchone()
    ):
        raise HTTPException(422, "Choose an active review team member.")
    db.execute("UPDATE alerts SET assignee=? WHERE id=?", (assignee or None, aid))
    event(db, user, "alert.assigned", aid, assignee=assignee or None)


def decide(db, aid, user, decision, comment):
    a = alert(db, aid)
    c = case(db, aid)
    if a["state"] != "In review":
        raise HTTPException(409, "This case already has a decision.")
    if not comment.strip() or len(comment) > 2000 or decision not in DECISIONS:
        raise HTTPException(
            422, "Choose a decision and enter a comment of 1–2,000 characters."
        )
    state = "Escalated" if decision == "Escalate" else "Final"
    if c["four_eyes"]:
        state = "Pending approval"
    db.execute(
        "UPDATE cases SET decision=?,comment=?,decided_by=?,proposed=? WHERE id=?",
        (decision, comment.strip(), user, now(), aid),
    )
    db.execute("UPDATE alerts SET state=? WHERE id=?", (state, aid))
    event(
        db,
        user,
        "decision.proposed" if c["four_eyes"] else "decision.final",
        aid,
        decision=decision,
        comment=comment.strip(),
    )


def approve(db, aid, user):
    a = alert(db, aid)
    c = case(db, aid)
    if a["state"] != "Pending approval":
        raise HTTPException(409, "This case is not awaiting approval.")
    if c["decided_by"] == user:
        raise HTTPException(403, "A different reviewer must approve this decision.")
    db.execute(
        "UPDATE cases SET approved=?,approved_by=? WHERE id=?", (now(), user, aid)
    )
    db.execute(
        "UPDATE alerts SET state=? WHERE id=?",
        ("Escalated" if c["decision"] == "Escalate" else "Final", aid),
    )
    event(
        db,
        user,
        "decision.approved",
        aid,
        decision=c["decision"],
        proposer=c["decided_by"],
    )


def suppress(db, aid, user, reason, expires):
    a = alert(db, aid)
    root = groups.case_id(db, aid)
    c = case(db, root)
    if a["state"] != "Final" or c["decision"] != "False positive" or not a["customer"]:
        raise HTTPException(
            409, "A final false positive and a customer reference are required."
        )
    latest = db.execute(
        """SELECT json_extract(result,'$.query') FROM searches
        WHERE json_extract(result,'$.query.customer_ref')=? ORDER BY id DESC LIMIT 1""",
        (a["customer"],),
    ).fetchone()
    if latest and customer_fingerprint(json.loads(latest[0])) != a["customer_hash"]:
        raise HTTPException(
            409, "Customer details changed since this case. Review the latest search."
        )
    if not reason.strip() or len(reason) > 1000:
        raise HTTPException(422, "Enter a reason of 1–1,000 characters.")
    try:
        end = datetime.fromisoformat(expires)
        if end.tzinfo is None:
            raise ValueError()
        until = end.astimezone(UTC).isoformat()
        if until <= now():
            raise ValueError()
    except ValueError:
        raise HTTPException(422, "Choose a future expiry with a time zone.") from None
    for rule in db.execute(
        "SELECT * FROM suppressions WHERE customer=? AND source=? AND record_id=? AND ended IS NULL",
        (a["customer"], a["source"], a["record_id"]),
    ).fetchall():
        end_suppression(db, rule, user, "Replaced by new suppression")
    ident = db.execute(
        """INSERT INTO suppressions(case_id,customer,source,record_id,customer_hash,record_hash,
                     actor,reason,created,expires) VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (
            root,
            a["customer"],
            a["source"],
            a["record_id"],
            a["customer_hash"],
            a["record_hash"],
            user,
            reason.strip(),
            now(),
            until,
        ),
    ).lastrowid
    event(
        db,
        user,
        "suppression.created",
        ident,
        case=root,
        alert=aid,
        provider=a["source"],
        record_id=a["record_id"],
        reason=reason.strip(),
        expires=until,
    )
    return ident


def import_legacy_results(db):
    if db.execute("SELECT 1 FROM migrations WHERE name='phase3-evidence'").fetchone():
        return
    for r in db.execute("""SELECT r.job,r.n,r.result,j.snapshot,j.policy,j.actor FROM rows r JOIN jobs j ON j.id=r.job
                           WHERE r.result IS NOT NULL ORDER BY r.job,r.n"""):
        result = json.loads(r["result"])
        result["snapshot"] = json.loads(r["snapshot"])
        save_search(
            db,
            r["actor"],
            result,
            json.loads(r["policy"]),
            job=r["job"],
            row_number=r["n"],
            legacy=True,
        )
    db.execute("INSERT INTO migrations VALUES ('phase3-evidence')")


def return_for_review(db, aid, user, comment):
    a = alert(db, aid)
    c = case(db, aid)
    if a["state"] != "Pending approval":
        raise HTTPException(409, "This case is not awaiting approval.")
    if c["decided_by"] == user:
        raise HTTPException(403, "A different reviewer must return the proposal.")
    if not comment.strip() or len(comment) > 2000:
        raise HTTPException(422, "Explain what the analyst needs to review.")
    event(
        db,
        user,
        "decision.returned",
        aid,
        reason=comment.strip(),
        decision=c["decision"],
        proposer=c["decided_by"],
    )
    db.execute(
        "UPDATE alerts SET state='In review',assignee=? WHERE id=?",
        (c["decided_by"], aid),
    )
    db.execute(
        "UPDATE cases SET decision=NULL,comment=NULL,proposed=NULL,decided_by=NULL WHERE id=?",
        (aid,),
    )


def complete_followup(db, aid, user, comment):
    if alert(db, aid)["state"] != "Escalated":
        raise HTTPException(409, "Only escalated cases need this follow-up.")
    if not comment.strip() or len(comment) > 2000:
        raise HTTPException(422, "Record the outcome of the escalation.")
    db.execute("UPDATE alerts SET state='Final',assignee=? WHERE id=?", (user, aid))
    event(db, user, "decision.followup", aid, comment=comment.strip())
