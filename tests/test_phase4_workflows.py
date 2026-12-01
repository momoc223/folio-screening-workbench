import json

from conftest import signed_client

from screener.batch.jobs import draft, enqueue, map_rows, process_chunk
from screener.batch.results import counts, export_rows, filters, result_rows
from screener.datasets import SEED
from screener.domain import Query
from screener.monitoring import enrol, run_pending
from screener.providers.local import build
from screener.review.reports import evidence
from screener.storage import Store
from screener.trade import CATEGORIES, add_rule
from screener.web.app import display_time


def test_time_formats():
    assert display_time("2026-12-01T11:21:38.000001-05:00") == "1 Dec 2026, 16:21 UTC"
    assert display_time("2026-12-01") == "1 Dec 2026"


def test_trade_mixed_and_frozen_sourced_flags(provider):
    store = Store(provider.directory)
    with signed_client(provider) as c:
        with store.connect(write=True) as db:
            for cat in CATEGORIES:
                add_rule(
                    db,
                    "Admin",
                    cat,
                    "training pump" if cat == "Goods rule" else "sn",
                    "Training rule",
                    "Fictional pack, revision 1",
                )
        resp = c.post(
            "/trade",
            data={
                "reference": "Trade 01",
                "buyer": "Sable Quay Logistics",
                "buyer_country": "sn",
                "seller": "Fictional Zzzzz Importers",
                "issuing_bank": "Pebbleton Bank",
                "advising_bank": "Thimblethorn Bank",
                "imo": "9876543",
                "loading": "Marble Landing",
                "discharge": "Twine Harbour",
                "goods": "One training pump",
            },
        )
        assert resp.status_code == 200
        assert all(cat in resp.text for cat in CATEGORIES)
        with store.connect(write=True) as db:
            db.execute("UPDATE trade_rules SET active=0")
            rows = db.execute("SELECT * FROM trade_parties").fetchall()
            assert len(rows) == 7
            assert db.execute("SELECT count(*) FROM alerts").fetchone()[0] == 2
            for row in db.execute("SELECT * FROM alerts"):
                facts = evidence(db, "search", row["search_id"])
                assert facts["Trade"]["party"] in ("Vessel", "Applicant / buyer")
                assert facts["Trade"]["party"] in c.get(f"/alerts/{row['id']}").text
        assert "Fictional pack" in c.get(resp.url.path).text
        resp = c.post(
            "/trade",
            data={
                "reference": "B",
                "goods": "Cobalt Meridian",
                "buyer": "Pebbleton Bank",
            },
        )
        assert "No configured rule matched" in resp.text
        assert (
            c.post("/trade", data={"reference": "T", "imo": "123"}).status_code == 422
        )
        assert c.post("/admin/rules", data={}).status_code == 403


def add_fixture(provider, name=None, alias=None):
    records = [json.loads(line) for line in SEED.read_text().splitlines()]
    if name:
        records.append(
            {
                "id": "LOCAL-N01",
                "schema": "Person",
                "properties": {"name": [name], "alias": [alias] if alias else []},
            }
        )
    path = provider.directory / "updated.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in records))
    with provider.lock:
        build(
            provider.path,
            path,
            "json",
            {**provider.snapshot(), "version": "training-refresh"},
        )


def test_refresh_exactly_one_new_hit_resume_and_change(provider):
    store = Store(provider.directory)
    store.initialize()
    with store.connect(write=True) as db:
        for ref, name in [("M1", "Muhammad Ould Al-Nouri"), ("M2", "Petra Veldrun")]:
            enrol(db, "A", "Importers", Query(name=name, customer_ref=ref), ["local"])
    assert run_pending(store, provider) == 2
    add_fixture(provider, "Petra Veldrun")
    assert run_pending(store, provider, limit=1) == 1
    assert run_pending(Store(provider.directory), provider) == 1
    assert run_pending(store, provider) == 0
    with store.connect() as db:
        assert db.execute("SELECT count(*) FROM alerts").fetchone()[0] == 2
        rows = db.execute(
            "SELECT detail FROM audit WHERE action='monitoring.screened' ORDER BY id DESC LIMIT 2"
        ).fetchall()
        assert sum(json.loads(r[0])["new_alerts"] for r in rows) == 1
        sid = db.execute(
            "SELECT latest_search FROM monitored WHERE customer='M1'"
        ).fetchone()[0]
        assert evidence(db, "search", sid)["Matches"][0]["Evidence"][
            "existing_alert_id"
        ]
    add_fixture(provider, "Petra Veldrun", "P. Veldrun")
    assert run_pending(store, provider) == 2
    with store.connect() as db:
        assert (
            db.execute("SELECT count(*) FROM alerts WHERE customer='M2'").fetchone()[0]
            == 2
        )


def test_monitored_partial_retry_remembers_successes(provider, monkeypatch):
    monkeypatch.delenv("FOLIO_YENTE_URL", raising=False)
    store = Store(provider.directory)
    store.initialize()
    with store.connect(write=True) as db:
        enrol(
            db,
            "Tester",
            "List",
            Query(kind="Vessel", name="Cobalt Meridian", customer_ref="M3"),
            ["local", "yente"],
        )
    assert run_pending(store, provider) == 1
    assert run_pending(store, provider) == 0
    with store.connect(write=True) as db:
        db.execute("UPDATE monitored SET next_attempt=''")
    assert run_pending(store, provider) == 1
    with store.connect() as db:
        assert db.execute("SELECT count(*) FROM alerts").fetchone()[0] == 1


def test_batch_pins_selection_and_exports_incomplete(provider, monkeypatch):
    monkeypatch.delenv("FOLIO_YENTE_URL", raising=False)
    store = Store(provider.directory)
    store.initialize()
    job = draft(
        store, "parties.csv", ["name"], [(2, ["Nadia Kelvar"]), (3, ["Zzzzzzzz"])]
    )
    map_rows(store, job, {"name": 0})
    enqueue(store, provider, job, "standard", keys=["dj", "lseg", "yente"])
    process_chunk(store, 1)
    process_chunk(Store(provider.directory), 1)
    with store.connect() as db:
        assert counts(db, job)["incomplete"] == 2
        assert list(result_rows(db, job, filters({"decision": "no"}))) == []
        rows = list(result_rows(db, job, filters({"decision": "incomplete"})))
        assert len(rows) == 3
        item = db.execute("SELECT * FROM jobs WHERE id=?", (job,)).fetchone()
        names, *data = export_rows(db, item, filters({}))
        exported = [dict(zip(names, r)) for r in data]
        assert exported[-1]["referred"] == "Incomplete"
        assert all(
            "Mock" in r["provider"] and r["data_version"] == "mock-1"
            for r in exported[:2]
        )
        assert all(len(json.loads(r["provider_outcomes"])) == 3 for r in exported)


def test_manual_alert_between_monitoring_passes_is_reused(provider):
    from screener.providers.screening import screen_selected
    from screener.review.workflow import save_search
    from screener.storage import active_policy

    store = Store(provider.directory)
    store.initialize()
    q = Query(name="Petra Veldrun", customer_ref="M4")
    with store.connect(write=True) as db:
        enrol(db, "Tester", "List", q, ["local"])
    run_pending(store, provider)
    add_fixture(provider, q.name)
    with store.connect(write=True) as db:
        policy = active_policy(db, "standard")
        result = screen_selected(provider, q, policy)
        save_search(db, "Manual", result, policy)
    run_pending(store, provider)
    with store.connect() as db:
        assert db.execute("SELECT count(*) FROM alerts").fetchone()[0] == 1


def test_external_suppression_expiry_uses_original_provider(provider):
    from screener.review.recheck import recheck_external_expiries
    from screener.review.workflow import open_case, decide, suppress
    from datetime import UTC, datetime, timedelta

    store = Store(provider.directory)
    with signed_client(provider) as c:
        hit = c.post(
            "/api/v1/search?providers=lseg",
            json={"kind": "Vessel", "name": "Northglass Dawn", "customer_ref": "SUP-1"},
        ).json()["matches"][0]
        with store.connect(write=True) as db:
            db.execute("UPDATE settings SET four_eyes=0")
            open_case(db, hit["alert_id"], "tester")
            decide(db, hit["alert_id"], "tester", "False positive", "Training review")
            suppress(
                db,
                hit["alert_id"],
                "tester",
                "Reviewed",
                (datetime.now(UTC) + timedelta(days=1)).isoformat(),
            )
            db.execute("UPDATE suppressions SET expires='2000-01-01T00:00:00+00:00'")
        recheck_external_expiries(store, provider)
        recheck_external_expiries(store, provider)
        with store.connect() as db:
            rows = db.execute("SELECT source,state FROM alerts ORDER BY id").fetchall()
            assert [r["state"] for r in rows] == ["Final", "Open"]
            assert {r["source"] for r in rows} == {hit["provider"]}


def test_trade_api_monitoring_role_boundaries(provider):
    payload = {
        "reference": "Finance trial",
        "parties": {
            "vessel": {"kind": "Vessel", "id_kind": "imo", "id_value": "9876543"}
        },
        "providers": ["local", "dj"],
    }
    customer = {
        "list_name": "Shipping clients",
        "query": {
            "kind": "Vessel",
            "name": "Northglass Dawn",
            "customer_ref": "SHIP-113",
        },
    }
    with signed_client(provider) as analyst:
        res = analyst.post("/api/v1/trades", json=payload)
        assert res.status_code == 201
        path = f"/api/v1/trades/{res.json()['id']}"
        assert analyst.post("/api/v1/monitoring", json=customer).status_code == 200
    with signed_client(provider, "Auditor", "reader") as auditor:
        assert len(auditor.get(path).json()["parties"][0]["alerts"]) == 2
        assert auditor.post("/api/v1/monitoring", json=customer).status_code == 403
        assert auditor.post("/api/v1/trades", json=payload).status_code == 403
        assert auditor.post("/admin/providers/check").status_code == 403
        assert auditor.post("/monitoring/1/remove").status_code == 403


def test_mock_only_batch_needs_no_local_index(provider):
    store = Store(provider.directory)
    store.initialize()
    job = draft(store, "people.csv", ["name"], [(2, ["Nadia Kelvar"])])
    map_rows(store, job, {"name": 0})
    provider.path.unlink()
    enqueue(store, provider, job, "standard", keys=["dj"])
    assert process_chunk(store)
    with store.connect() as db:
        job_row = db.execute("SELECT * FROM jobs WHERE id=?", (job,)).fetchone()
        assert job_row["generation"] is None and job_row["status"] == "completed"
        assert list(result_rows(db, job, filters({})))[0]["provider"].endswith("(Mock)")


def test_candidate_limit_preserves_last_known_hit(provider, monkeypatch):
    from screener import monitoring

    store = Store(provider.directory)
    store.initialize()
    q = Query(name="Petra Veldrun", customer_ref="PAGED")
    with store.connect(write=True) as db:
        enrol(db, "Tester", "Clients", q, ["local"])
    add_fixture(provider, q.name)
    run_pending(store, provider)
    original = monitoring.screen_selected

    def capped(*args, **kwargs):
        result = original(*args, **kwargs)
        result["matches"] = []
        result["limited"] = True
        result["providers"][0]["limited"] = True
        return result

    with monkeypatch.context() as patch:
        patch.setattr(monitoring, "screen_selected", capped)
        add_fixture(provider, q.name)
        run_pending(store, provider)
    add_fixture(provider, q.name)
    run_pending(store, provider)
    with store.connect() as db:
        assert db.execute("SELECT count(*) FROM alerts").fetchone()[0] == 1
