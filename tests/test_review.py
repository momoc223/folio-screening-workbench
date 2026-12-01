import io
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from screener.datasets import SEED
from screener.providers.local import build
from screener.review import accounts
from screener.review.recheck import recheck
from screener.storage import Store, create_policy
from screener.web.app import create_app

PASSWORD = "only-in-test-fixtures"
Q = {"name": "Northglass Dawn", "kind": "Vessel", "customer_ref": "SHIP-007"}


@pytest.fixture
def desk(provider):
    store = Store(provider.directory)
    app = create_app(provider)
    with TestClient(app) as c:
        with store.connect(write=True) as db:
            for name, role in [
                ("ana", "Analyst"),
                ("rev", "Reviewer"),
                ("admin", "Admin"),
                ("audit", "Auditor"),
            ]:
                accounts.add_user(db, "Fixture", name, role, PASSWORD)
        yield c, store, provider


def signin(c, name):
    c.cookies.clear()
    assert (
        c.post(
            "/login",
            data={"username": name, "password": PASSWORD},
            follow_redirects=False,
        ).status_code
        == 303
    )


def search(c, q=None):
    res = c.post("/api/v1/search", json=Q if q is None else q)
    assert res.status_code == 200
    data = res.json()
    return data["search_id"], data["matches"][0]["alert_id"]


def action(c, aid, op, **kw):
    return c.post(f"/api/v1/alerts/{aid}/{op}", json=kw)


def final_case(c, decision="False positive"):
    signin(c, "ana")
    sid, aid = search(c)
    assert action(c, aid, "open").status_code == 200
    assert (
        action(
            c, aid, "decision", decision=decision, comment="IMO and ownership checked."
        ).json()["state"]
        == "Pending approval"
    )
    signin(c, "rev")
    assert action(c, aid, "approve").json()["state"] == "Final"
    return sid, aid


def make_rule(c):
    sid, aid = final_case(c)
    expires = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    assert (
        action(
            c, aid, "suppress", reason="Distinct fictional customer.", expires=expires
        ).status_code
        == 200
    )
    return aid


def test_roles_and_session_storage(desk):
    c, store, _ = desk
    assert c.get("/api/v1/queue").status_code == 401
    assert c.post("/api/v1/search", json=Q).status_code == 401
    assert c.get("/reports/search/1/pdf", follow_redirects=False).status_code == 303
    signin(c, "audit")
    assert c.get("/api/v1/audit").status_code == 200
    for url in (
        "/api/v1/search",
        "/api/v1/alerts/1/open",
        "/policies",
        "/admin/users",
        "/admin/four-eyes",
        "/batches",
    ):
        assert c.post(url, json=Q).status_code == 403
    signin(c, "ana")
    assert c.get("/audit").status_code == 403
    assert c.get("/admin").status_code == 403
    assert (
        c.post(
            "/admin/users",
            data={"username": "fake", "role": "Admin", "password": PASSWORD},
        ).status_code
        == 403
    )
    with store.connect() as db:
        hashes = [r[0] for r in db.execute("select password_hash from users")]
        assert all(s.startswith("$argon2id$") for s in hashes) and len(set(hashes)) == 4
        assert c.cookies.get(accounts.COOKIE) not in [
            r[0] for r in db.execute("select token_hash from sessions")
        ]
    assert c.post("/logout", follow_redirects=False).status_code == 303
    assert c.get("/api/v1/queue").status_code == 401


def test_four_eyes_pinned_and_queue_filters(desk):
    c, _, _ = desk
    signin(c, "rev")
    sid, aid = search(c)
    assert action(c, aid, "open").json()["state"] == "In review"
    assert action(c, aid, "assign", assignee="audit").status_code == 422
    assert action(c, aid, "assign", assignee="rev").json()["assignee"] == "rev"
    assert (
        action(c, aid, "decision", decision="Escalate", comment="  ").status_code == 422
    )
    assert (
        action(
            c, aid, "decision", decision="Escalate", comment="Check ownership history."
        ).status_code
        == 200
    )
    assert action(c, aid, "approve").status_code == 403
    assert action(c, aid, "return", comment="x").status_code == 403
    signin(c, "ana")
    assert action(c, aid, "approve").status_code == 403
    good = {
        "score": 90,
        "kind": "Vessel",
        "age": 0,
        "assignee": "rev",
        "state": "Pending approval",
    }
    data = c.get("/api/v1/queue", params=good).json()
    assert data["total"] == 1 and data["counts"]["Pending approval"] == 1
    assert (
        c.get(
            "/api/v1/queue", params={**good, "source": "Fictional maritime register"}
        ).json()["total"]
        == 1
    )
    for field, value in [
        ("age", 1),
        ("source", "other"),
        ("kind", "Person"),
        ("assignee", "ana"),
    ]:
        assert (
            c.get("/api/v1/queue", params={**good, field: value}).json()["total"] == 0
        )
    signin(c, "admin")
    assert c.post("/admin/four-eyes", data={"four_eyes": "off"}).status_code == 200
    assert (
        action(c, aid, "return", comment="Please check former flag.").json()["state"]
        == "In review"
    )
    signin(c, "ana")
    assert (
        action(
            c, aid, "decision", decision="True match", comment="Verified the flag."
        ).json()["state"]
        == "Pending approval"
    )
    signin(c, "admin")
    assert action(c, aid, "approve").json()["state"] == "Final"
    assert action(c, aid, "approve").status_code == 409
    _, single = search(c)
    action(c, single, "open")
    assert (
        action(
            c,
            single,
            "decision",
            decision="False positive",
            comment="Distinct subject.",
        ).json()["state"]
        == "Final"
    )


def test_scoped_suppression_and_customer_change(desk):
    c, store, _ = desk
    make_rule(c)
    sid, aid = search(c)
    assert c.get(f"/api/v1/alerts/{aid}").json()["a"]["state"] == "Suppressed"
    for q in (
        {**Q, "customer_ref": "ANOTHER"},
        {**Q, "customer_ref": ""},
        {
            **Q,
            "name": "Sable Quay Logistics",
            "kind": "Organization",
            "customer_ref": "OTHER",
        },
    ):
        _, other = search(c, q)
        assert c.get(f"/api/v1/alerts/{other}").json()["a"]["state"] == "Open"
    _, changed = search(c, {**Q, "country": "LR"})
    assert c.get(f"/api/v1/alerts/{changed}").json()["a"]["state"] == "Open"
    _, old = search(c)
    assert c.get(f"/api/v1/alerts/{old}").json()["a"]["state"] == "Open"
    with store.connect() as db:
        assert (
            db.execute(
                "select count(*) from audit where action='suppression.ended'"
            ).fetchone()[0]
            == 1
        )


@pytest.mark.parametrize("cause", ["expiry", "record", "metadata"])
def test_automatic_suppression_recheck(desk, tmp_path, cause):
    c, store, p = desk
    make_rule(c)
    recheck(store, p)
    if cause == "expiry":
        with store.connect(write=True) as db:
            db.execute("UPDATE suppressions SET expires='2001-01-01T00:00:00+00:00'")
    else:
        rows = [json.loads(l) for l in SEED.read_text().splitlines()]
        if cause == "record":
            for r in rows:
                if r["id"] == "DEMO-V01":
                    r["properties"]["flag"] = ["lr"]
        path = tmp_path / "refreshed.jsonl"
        path.write_text("\n".join(json.dumps(r) for r in rows))
        meta = {**p.snapshot(), "version": "fixture-new"}
        meta.pop("records")
        with p.lock:
            build(p.path, path, "json", meta)
    recheck(store, p)
    recheck(store, p)
    with store.connect() as db:
        alerts = db.execute(
            "SELECT count(*) FROM alerts WHERE state='Open'"
        ).fetchone()[0]
        ended = db.execute("SELECT ended FROM suppressions").fetchone()[0]
    assert alerts == int(cause != "metadata")
    assert bool(ended) == (cause != "metadata")


def test_reports_from_history_and_audit_atomicity(desk):
    c, store, p = desk
    sid, aid = final_case(c)
    saved = {}
    for kind, ident in [("search", sid), ("case", aid)]:
        for fmt in ("xlsx", "pdf"):
            path = f"/reports/{kind}/{ident}/{fmt}"
            response = c.get(path)
            assert response.status_code == 200
            saved[path] = (response.content, response.headers["content-location"])
            if fmt == "xlsx":
                wb = load_workbook(io.BytesIO(response.content), read_only=True)
                values = [v[1] for sheet in wb for v in sheet.values]
                for term in (
                    "fixture-1",
                    "standard-1",
                    "ana",
                    "rev",
                    "False positive",
                    "Northglass Dawn",
                ):
                    assert term in values
                wb.close()
            else:
                assert response.content.startswith(b"%PDF-")
    build(p.path, SEED, "json", {**p.snapshot(), "version": "changed-release"})
    create_policy(
        store,
        "standard",
        {"Vessel": 100, "Person": 100, "Organization": 100},
        "admin",
        "Changed after review",
    )
    signin(c, "audit")
    for path, (blob, archive) in saved.items():
        assert c.get(path).content == blob
        assert c.get(archive).content == blob
    events = c.get("/api/v1/audit").json()["rows"]
    assert {
        "search.completed",
        "alert.created",
        "case.opened",
        "decision.proposed",
        "decision.approved",
        "policy.created",
        "report.export",
        "report.download",
    } <= {r["action"] for r in events}
    assert (
        len(
            c.get(
                "/api/v1/audit", params={"actor": "audit", "action": "report.export"}
            ).json()["rows"]
        )
        == 4
    )
    for sql in (
        "DELETE FROM audit",
        "UPDATE audit SET actor='changed'",
        "INSERT OR REPLACE INTO audit SELECT * FROM audit LIMIT 1",
    ):
        with pytest.raises(sqlite3.IntegrityError), store.connect(write=True) as db:
            db.execute(sql)


def test_batch_alerts_no_hit_and_export_audit(desk):
    import time
    from screener.batch.jobs import draft, enqueue, map_rows

    c, store, p = desk
    signin(c, "ana")
    job = draft(
        store,
        "test.csv",
        ["name", "kind"],
        [(2, ["Northglass Dawn", "Vessel"]), (3, ["ZZZZZZ", "Person"])],
    )
    map_rows(store, job, {"name": 0, "kind": 1})
    enqueue(store, p, job, "standard", actor="ana")
    deadline = time.monotonic() + 10
    while c.get(f"/api/v1/batches/{job}").json()["status"] != "completed":
        assert time.monotonic() < deadline, "Batch worker did not finish"
        time.sleep(0.02)
    assert c.get(f"/batches/{job}/export/csv").status_code == 200
    with store.connect() as db:
        assert (
            db.execute(
                "select count(*) from searches where job=? and actor='ana'", (job,)
            ).fetchone()[0]
            == 2
        )
        assert db.execute("select count(*) from alerts").fetchone()[0] == 1
        assert (
            db.execute(
                "select count(*) from audit where action='batch.export' and actor='ana'"
            ).fetchone()[0]
            == 1
        )


def test_rollback_search_if_alert_event_fails(desk):
    c, store, p = desk
    with store.connect(write=True) as db:
        db.execute(
            "CREATE TRIGGER fault BEFORE INSERT ON audit WHEN NEW.action='alert.created' BEGIN SELECT RAISE(ABORT,'test failure'); END;"
        )
    from screener.domain import Query
    from screener.matching.score import screen
    from screener.review.workflow import save_search
    from screener.storage import active_policy

    with pytest.raises(sqlite3.IntegrityError), store.connect(write=True) as db:
        policy = active_policy(db, "standard")
        save_search(db, "ana", screen(p, Query(**Q), policy), policy)
    with store.connect() as db:
        for table in ("alerts", "searches"):
            assert db.execute(f"select count(*) from {table}").fetchone()[0] == 0
        assert (
            db.execute(
                "select count(*) from audit where action='search.completed'"
            ).fetchone()[0]
            == 0
        )


def test_disabling_account_revokes_sessions(desk):
    c, store, _ = desk
    signin(c, "ana")
    token = c.cookies.get(accounts.COOKIE)
    signin(c, "admin")
    assert (
        c.post(
            "/admin/access", data={"username": "ana", "role": "Analyst", "active": "no"}
        ).status_code
        == 200
    )
    assert (
        c.post(
            "/admin/access",
            data={"username": "admin", "role": "Auditor", "active": "no"},
        ).status_code
        == 422
    )
    c.cookies.clear()
    c.cookies.set(accounts.COOKIE, token)
    assert c.get("/api/v1/queue").status_code == 401
    assert (
        c.post("/login", data={"username": "ana", "password": PASSWORD}).status_code
        == 401
    )


def test_concurrent_approvals_only_finalise_once(desk):
    c, _, _ = desk
    signin(c, "ana")
    _, aid = search(c)
    action(c, aid, "open")
    action(c, aid, "decision", decision="Escalate", comment="Flag history unclear.")
    signin(c, "rev")
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(
            pool.map(lambda _: action(c, aid, "approve").status_code, range(2))
        )
    assert sorted(responses) == [200, 409]


def test_no_hit_report_and_post_proposal_archive(desk):
    c, store, p = desk
    signin(c, "ana")
    clean = c.post("/api/v1/search", json={"name": "Zzzzzz", "kind": "Person"}).json()
    assert not clean["matches"]
    path = f"/reports/search/{clean['search_id']}/xlsx"
    after_refresh = {**p.snapshot(), "version": "another-release"}
    build(p.path, SEED, "json", after_refresh)
    create_policy(
        store,
        "standard",
        {"Person": 90, "Organization": 92, "Vessel": 93},
        "admin",
        "Subsequent policy",
    )
    wb = load_workbook(io.BytesIO(c.get(path).content), read_only=True)
    summary = dict(list(wb["Summary"].values)[1:])
    assert (
        summary["Data version"] == "fixture-1"
        and summary["Policy"] == "standard-1"
        and summary["Referrals"] == 0
    )
    wb.close()
    _, aid = search(c)
    action(c, aid, "open")
    action(c, aid, "decision", decision="True match", comment="Review alias.")
    old = c.get(f"/reports/case/{aid}/xlsx")
    archive = old.headers["content-location"]
    signin(c, "rev")
    action(c, aid, "approve")
    final = c.get(f"/reports/case/{aid}/xlsx")
    assert final.content != old.content
    assert c.get(archive).content == old.content


def test_scoped_record_number_and_empty_customer(desk):
    c, store, p = desk
    make_rule(c)
    # Two separate listed records can share the same name.
    rows = [json.loads(l) for l in SEED.read_text().splitlines()]
    extra = next(r.copy() for r in rows if r["id"] == "DEMO-V01")
    extra["id"] = "ANOTHER-VESSEL"
    source = store.directory / "two-ships.jsonl"
    source.write_text("\n".join(json.dumps(r) for r in [*rows, extra]))
    build(p.path, source, "json", {**p.snapshot(), "version": "two-ships"})
    hits = c.post("/api/v1/search", json=Q).json()["matches"]
    states = {h["record"]["id"]: h["review_state"] for h in hits}
    assert states == {"DEMO-V01": "Suppressed", "ANOTHER-VESSEL": "Open"}


def test_successive_startups_do_not_backfill_twice(desk):
    c, store, p = desk
    signin(c, "ana")
    search(c)
    store.initialize()
    store.initialize()
    with store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM searches").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM alerts").fetchone()[0] == 1


def test_escalation_stays_visible_until_reviewer_followup(desk):
    c, _, _ = desk
    _, aid = final_case(c, "False positive")
    signin(c, "ana")
    _, second = search(c)
    action(c, second, "open")
    action(
        c,
        second,
        "decision",
        decision="Escalate",
        comment="Investigate vessel ownership.",
    )
    signin(c, "rev")
    assert action(c, second, "approve").json()["state"] == "Escalated"
    assert c.get("/api/v1/queue", params={"state": "reviewer"}).json()["total"] == 1
    signin(c, "ana")
    assert action(c, second, "followup", comment="Attempt").status_code == 403
    signin(c, "rev")
    assert (
        action(
            c, second, "followup", comment="Review completed with the trade desk."
        ).json()["state"]
        == "Final"
    )


def test_session_expiry_and_login_delay(desk):
    c, store, _ = desk
    signin(c, "ana")
    with store.connect(write=True) as db:
        db.execute("UPDATE sessions SET expires='2000-01-01T00:00:00+00:00'")
    assert c.get("/api/v1/queue").status_code == 401
    for _ in range(5):
        assert (
            c.post(
                "/login", data={"username": "ana", "password": "incorrect"}
            ).status_code
            == 401
        )
    assert (
        c.post("/login", data={"username": "ana", "password": PASSWORD}).status_code
        == 401
    )
    with store.connect(write=True) as db:
        db.execute(
            "UPDATE users SET locked_until='2000-01-01T00:00:00+00:00' WHERE username='ana'"
        )
    signin(c, "ana")


def test_old_case_cannot_create_rule_for_changed_customer(desk):
    c, _, _ = desk
    _, aid = final_case(c)
    search(c, {**Q, "country": "LR"})
    response = action(
        c,
        aid,
        "suppress",
        reason="Older review",
        expires=(datetime.now(UTC) + timedelta(days=2)).isoformat(),
    )
    assert response.status_code == 409
