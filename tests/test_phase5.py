import json
from datetime import UTC, datetime, timedelta

from conftest import signed_client
from screener.batch.jobs import draft
from screener.retention import purge
from screener.review.accounts import add_user, rate_limit
from screener.review.reports import evidence
from screener.storage import Store


def test_identifier_group_shares_case_and_requires_other_reviewer(provider):
    store = Store(provider.directory)
    with signed_client(provider) as c:
        r = c.post(
            "/api/v1/search?providers=local&providers=lseg&providers=dj",
            json={"kind": "Vessel", "name": "Northglass Dawn", "customer_ref": "V-13"},
        ).json()
        members = [h["alert_id"] for h in r["matches"]]
        root = min(members)
        second = max(members)
        with store.connect(write=True) as db:
            add_user(db, "Fixture", "review.one", "Reviewer", "fixture-pass-phrase-one")

        def change(member, op, **fields):
            return c.post(f"/api/v1/alerts/{member}/{op}", json=fields)

        assert change(second, "open").status_code == 200
        assert change(root, "open").status_code == 200
        assert (
            change(
                second,
                "decision",
                decision="False positive",
                comment="Port file reviewed.",
            ).status_code
            == 200
        )
        assert change(root, "approve").status_code == 403
        c.post("/logout")
        c.post(
            "/login",
            data={"username": "review.one", "password": "fixture-pass-phrase-one"},
        )
        assert change(second, "approve").status_code == 200
        assert (
            change(
                second,
                "suppress",
                reason="One provider only.",
                expires=(datetime.now(UTC) + timedelta(days=2)).isoformat(),
            ).status_code
            == 200
        )
        with store.connect() as db:
            assert db.execute("SELECT count(*) FROM cases").fetchone()[0] == 1
            assert (
                db.execute(
                    "SELECT count(*) FROM alerts WHERE state='Final'"
                ).fetchone()[0]
                == 3
            )
            assert len(evidence(db, "case", root)["Matches"]) == 3
            rule = db.execute("SELECT source,record_id FROM suppressions").fetchone()
            logged = json.loads(
                db.execute(
                    "SELECT detail FROM audit WHERE action='suppression.created'"
                ).fetchone()[0]
            )
            assert (logged["case"], logged["alert"]) == (root, second)
            assert logged["provider"] == rule["source"]
            assert logged["record_id"] == rule["record_id"]
            assert rule["source"] == next(
                h["provider"] for h in r["matches"] if h["alert_id"] == second
            )
            assert (
                db.execute(
                    "SELECT count(*) FROM audit WHERE action='case.member.approve'"
                ).fetchone()[0]
                == 2
            )
        assert f"Case {root}" in c.get(f"/alerts/{second}").text
        assert c.get(f"/reports/case/{root}/pdf").status_code == 200


def test_name_only_cases_remain_separate(provider):
    with signed_client(provider) as c:
        hits = c.post(
            "/api/v1/search?providers=lseg&providers=dj", json={"name": "Nadia Kelvar"}
        ).json()["matches"]
        assert len(hits) == 2
        for hit in hits:
            assert (
                c.post(f"/api/v1/alerts/{hit['alert_id']}/open", json={}).status_code
                == 200
            )
        with Store(provider.directory).connect() as db:
            assert db.execute("SELECT count(*) FROM cases").fetchone()[0] == 2


def test_navigation_demo_and_missing_date(provider, monkeypatch):
    monkeypatch.delenv("FOLIO_YENTE_URL", raising=False)
    with signed_client(provider) as c:
        html = c.get("/").text
        assert "Demo data" in html and 'href="/settings"' not in html
        assert c.get("/settings").status_code == 403
        partial = c.post(
            "/search", data={"name": "Unknown", "providers": ["local", "yente"]}
        ).text
        assert (
            "Data date not provided by this source" in partial
            and "Data as of Unknown" not in partial
        )
    with signed_client(provider, "Auditor", "audreader") as c:
        assert (
            c.get("/settings").status_code == 200
            and 'href="/audit"' in c.get("/settings").text
        )
        assert c.get("/admin/retention").status_code == 403


def test_retention_and_login_limits(provider):
    store = Store(provider.directory)
    with signed_client(provider, "Admin") as c:
        job = draft(store, "old.csv", ["name"], [(1, ["Temporary name"])])
        assert (
            c.post(
                "/admin/retention", data={"draft_days": 7, "raw_days": 30}
            ).status_code
            == 200
        )
        with store.connect(write=True) as db:
            db.execute("UPDATE jobs SET created='2000-01-01' WHERE id=?", (job,))
        assert purge(store)[0] == 1
        assert purge(store) == (0, 0)
        with store.connect() as db:
            assert (
                db.execute(
                    "SELECT count(*) FROM audit WHERE action='retention.applied'"
                ).fetchone()[0]
                == 1
            )
        assert all(rate_limit(store, "test-interface") for _ in range(40))
        assert not rate_limit(store, "test-interface")


def test_deployment_csrf_and_session_headers(provider, monkeypatch):
    from fastapi.testclient import TestClient
    from screener.web.app import create_app

    monkeypatch.setenv("FOLIO_SECURE_COOKIE", "1")
    monkeypatch.setenv("FOLIO_PUBLIC_ORIGIN", "https://folio.test")
    with TestClient(create_app(provider), base_url="https://folio.test") as c:
        with Store(provider.directory).connect(write=True) as db:
            add_user(db, "Setup", "sam", "Analyst", "training-example-long")
        data = {"username": "sam", "password": "training-example-long"}
        for headers in (
            {},
            {"origin": "https://elsewhere.test"},
            {"sec-fetch-site": "cross-site", "x-folio-request": "1"},
        ):
            assert c.post("/login", data=data, headers=headers).status_code == 403
        ok = c.post(
            "/login",
            data=data,
            headers={"origin": "https://folio.test"},
            follow_redirects=False,
        )
        cookie = ok.headers["set-cookie"].lower()
        assert all(v in cookie for v in ("secure", "httponly", "samesite=strict"))
        assert "strict-transport-security" in ok.headers


def test_signed_checkpoint_allows_growth_but_detects_changed_prefix(provider):
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    import pytest
    from screener.checkpoint import sign, verify
    from screener.review.audit import event

    store = Store(provider.directory)
    store.initialize()
    key = Ed25519PrivateKey.generate()
    with store.connect(write=True) as db:
        checkpoint = sign(db, key)
        event(db, "Analyst", "test.event", "test")
        assert verify(db, key.public_key(), checkpoint) == 3
        with pytest.raises(InvalidSignature):
            verify(db, Ed25519PrivateKey.generate().public_key(), checkpoint)

        class AlteredCopy:
            def execute(self, *args):
                for r in db.execute(*args):
                    yield {**dict(r), "detail": "altered"}

        with pytest.raises(ValueError):
            verify(AlteredCopy(), key.public_key(), checkpoint)
