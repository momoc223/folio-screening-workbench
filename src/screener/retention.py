"""Remove transient data while preserving historical review and report evidence."""

from datetime import UTC, datetime, timedelta
from screener.review.audit import event


def purge(store, at=None):
    current = at or datetime.now(UTC)
    with store.connect(write=True) as db:
        config = db.execute("SELECT draft_days,raw_days FROM retention").fetchone()
        cutoffs = [
            (current - timedelta(days=config[key])).isoformat()
            for key in ("draft_days", "raw_days")
        ]
        jobs = db.execute(
            """SELECT id FROM jobs WHERE status IN ('draft','preview') AND created<? ORDER BY created LIMIT 50""",
            (cutoffs[0],),
        ).fetchall()
        for row in jobs:
            db.execute("DELETE FROM rows WHERE job=?", (row[0],))
            db.execute("DELETE FROM jobs WHERE id=?", (row[0],))
        scrubbed = db.execute(
            """UPDATE rows SET raw='[]' WHERE raw!='[]' AND job IN
            (SELECT id FROM jobs WHERE status='completed' AND created<? AND
             NOT EXISTS(SELECT 1 FROM searches s WHERE s.job=jobs.id AND s.created>=?))""",
            (cutoffs[1], cutoffs[1]),
        ).rowcount
        db.execute("DELETE FROM sessions WHERE expires<=?", (current.isoformat(),))
        db.execute("DELETE FROM oidc_flows WHERE expires<=?", (current.isoformat(),))
        db.execute(
            "DELETE FROM login_limits WHERE started<=?",
            ((current - timedelta(minutes=5)).isoformat(),),
        )
        if jobs or scrubbed:
            event(
                db,
                "Retention worker",
                "retention.applied",
                "workflow",
                expired_drafts=len(jobs),
                cleared_raw_rows=scrubbed,
            )
        return len(jobs), scrubbed
