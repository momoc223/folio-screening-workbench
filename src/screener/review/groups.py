"""Freeze unambiguous identifier groups at case opening. Keep one alert per source."""

import json
from screener.review.audit import event


def case_id(db, alert_id):
    member = db.execute(
        "SELECT case_id FROM case_members WHERE alert_id=?", (alert_id,)
    ).fetchone()
    return member[0] if member else alert_id


def open_members(db, alert):
    saved = json.loads(
        db.execute(
            "SELECT result FROM searches WHERE id=?", (alert["search_id"],)
        ).fetchone()[0]
    )
    key = (alert["source"], alert["record_id"])
    groups = [
        {(m["provider"], m["record_id"]) for m in g["members"]}
        for g in saved.get("groups", [])
    ]
    # Avoid joining two different groups through an ambiguous bridge record.
    for group in groups:
        if key in group and not any(
            group != other and group & other for other in groups
        ):
            rows = db.execute(
                "SELECT id,source,record_id,state FROM alerts WHERE search_id=? ORDER BY id",
                (alert["search_id"],),
            )
            return [
                r["id"]
                for r in rows
                if r["state"] == "Open" and (r["source"], r["record_id"]) in group
            ]
    return [alert["id"]]


def propagate(db, primary, actor, action):
    master = db.execute(
        "SELECT state,assignee FROM alerts WHERE id=?", (primary,)
    ).fetchone()
    members = db.execute(
        "SELECT alert_id FROM case_members WHERE case_id=? AND alert_id!=?",
        (primary, primary),
    ).fetchall()
    for row in members:
        db.execute(
            "UPDATE alerts SET state=?,assignee=? WHERE id=?",
            (master["state"], master["assignee"], row[0]),
        )
        event(
            db,
            actor,
            "case.member." + action,
            row[0],
            case_id=primary,
            state=master["state"],
        )
