import hashlib
import io
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest

from screener.datasets import SEED, ensure_demo, refresh
from screener.domain import Query
from screener.providers.local import LocalProvider, build
from screener.providers.opensanctions import nested, simple


def test_nested_evidence():
    rec = nested(
        {
            "id": "fixture",
            "schema": "Person",
            "datasets": ["test"],
            "properties": {
                "name": ["Test Person"],
                "nationality": ["ml"],
                "identification": [
                    {
                        "schema": "Passport",
                        "properties": {"country": ["ml"], "number": ["0012"]},
                    }
                ],
                "sanctions": [
                    {
                        "datasets": ["source"],
                        "properties": {
                            "programId": ["TEST"],
                            "listingDate": ["2026-01-01"],
                        },
                    }
                ],
            },
        }
    )
    assert rec.identifiers[0].issuer == "ml" and rec.identifiers[0].value == "0012"
    assert rec.listings[0].dates == ["2026-01-01"] and rec.listings[0].programmes == [
        "TEST"
    ]
    assert rec.adverse_media is None and rec.pep_level is None


def test_csv_preserves_limits():
    rec = simple(
        dict(
            id="x",
            name="Vessel One",
            schema="Vessel",
            identifiers="IMO9876543;103",
            aliases="Old One;Old Two",
            countries="pa",
            dataset="Test",
            first_seen="2000-01-01",
        )
    )
    assert [i.kind for i in rec.identifiers] == ["imo"]
    assert rec.aliases == ["Old One", "Old Two"] and rec.listings[0].dates == []
    assert rec.country_role == "association"


def test_failed_import_preserves_snapshot(provider, tmp_path):
    original = provider.snapshot()
    path = tmp_path / "incomplete.jsonl"
    path.write_bytes(SEED.read_bytes() + b"{")
    with pytest.raises(ValueError):
        build(provider.path, path, "json", {})
    assert provider.snapshot() == original
    assert not list(tmp_path.glob("*.building"))


def test_concurrent_first_start(tmp_path):
    p = LocalProvider(tmp_path)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda _: ensure_demo(LocalProvider(tmp_path)), range(4)))
    assert p.snapshot()["records"] == 12
    assert len(list(tmp_path.glob("*.sqlite"))) == 1


def test_refresh_checks_checksum_and_pins_reader(provider, monkeypatch):
    data = SEED.read_bytes()
    res = {
        "name": "targets.nested.json",
        "url": "https://data.opensanctions.org/test",
        "size": len(data),
        "checksum": hashlib.sha1(data).hexdigest(),
    }
    manifest = {
        "name": "sanctions",
        "version": "2",
        "updated_at": "2026-11-01",
        "resources": [res],
    }
    calls = []

    def download(url, timeout):
        calls.append(url)
        return io.BytesIO(
            json.dumps(manifest).encode() if url.endswith("index.json") else data
        )

    monkeypatch.setattr("screener.datasets.urlopen", download)
    with closing(provider.connect()) as old:
        snap = refresh(provider, "sanctions")
        assert snap["version"] == "2"
        assert json.loads(old.execute("select payload from metadata").fetchone()[0])[
            "demo"
        ]
    refresh(provider, "sanctions")
    assert calls.count(res["url"]) == 1
    res["checksum"] = "bad"
    with pytest.raises(ValueError, match="checksum"):
        refresh(provider, "sanctions")
    assert provider.snapshot() == snap


def test_retrieval_truncation_is_explicit(provider, monkeypatch):
    monkeypatch.setattr("screener.providers.local.LIMIT", 1)
    assert provider.candidates(Query(name="Moussa Tisrane")).limited


def test_generic_legal_entity_searches_both_scopes(provider, tmp_path):
    path = tmp_path / "generic.jsonl"
    path.write_text(
        json.dumps(
            {
                "id": "generic",
                "schema": "LegalEntity",
                "properties": {"name": ["Demo Wharf LLC"]},
            }
        )
    )
    build(provider.path, path, "json", {})
    for kind in ["Person", "Organization"]:
        assert (
            provider.candidates(Query(kind=kind, name="Demo Wharf")).records[0].kind
            == "LegalEntity"
        )
    assert not provider.candidates(Query(kind="Vessel", name="Demo Wharf")).records
