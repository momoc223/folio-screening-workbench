import json
from datetime import UTC, datetime


def event(db, actor, action, subject, **details):
    db.execute(
        "INSERT INTO audit(at,actor,action,subject,detail) VALUES (?,?,?,?,?)",
        (
            datetime.now(UTC).isoformat(),
            actor,
            action,
            str(subject),
            json.dumps(details, ensure_ascii=False, sort_keys=True),
        ),
    )
