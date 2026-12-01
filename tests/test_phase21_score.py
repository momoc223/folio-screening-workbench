import json
from pathlib import Path
import pytest

from screener.datasets import ensure_demo
from screener.domain import Query, Record
from screener.matching.score import match, screen
from screener.providers.local import LocalProvider, build


def comparison(query, name, **extra):
    return match(
        Query(name=query, **extra), Record(id="example", kind="Person", name=name)
    )


@pytest.mark.parametrize(
    "short,full",
    [
        ("M. O. Abdallahi", "Mansour Ould Abdallahi"),
        ("Faye M. N.", "Mamadou Nafi Faye"),
        ("Abd. Bangoura", "Abdoulaye Bangoura"),
    ],
)
def test_anchored_abbreviations(short, full):
    hit = comparison(short, full)
    assert 82 <= hit["score"] < 100
    assert "initials" in hit["name_rule"]


def test_unsupported_initials():
    assert comparison("M. F.", "Mamadou Fall")["score"] < 82
    assert (
        "initials" not in comparison("N. S. Fall", "Mamadou Seydou Fall")["name_rule"]
    )


def test_conflicting_and_missing_lineage():
    assert comparison("Mansour Ag Bathily", "Mansour ben Bathily")["score"] <= 76
    assert 82 <= comparison("Mansour Bathily", "Mansour Ould Bathily")["score"] < 100
    assert comparison("Mansour Wuld Bathily", "Mansour Ould Bathily")["score"] == 100


def test_common_partial_and_corroboration():
    r = Record(id="x", kind="Person", name="Mohamed Abiba Camara", dob=["1978-12-11"])
    q = Query(name="Mohd Kamara")
    assert match(q, r)["score"] <= 78
    assert match(q.model_copy(update={"dob": "1978"}), r)["score"] >= 82
    assert (
        match(q.model_copy(update={"dob": "1978-12-11"}), r)["adjustments"][0]["points"]
        == 12
    )
    assert match(q.model_copy(update={"dob": "1984"}), r)["score"] < 78
    assert comparison("Mohamed Bintou Kamara", r.name)["score"] <= 79


def test_rarity_changes_evidence_with_snapshot_frequency():
    q = Query(name="Binta Namori")
    r = Record(id="r", kind="Person", name="Binta Nimari")
    common = match(q, r, token_counts={"binta": 90, "namori": 1}, corpus_size=100)
    rare = match(q, r, token_counts={"binta": 1, "namori": 90}, corpus_size=100)
    assert common["score"] < rare["score"]
    assert "namori" in common["name_rule"]


def test_snapshot_counts_and_migration(tmp_path, monkeypatch):
    from screener.providers import local

    p = LocalProvider(tmp_path)
    rows = [
        {"schema": "Person", "id": str(i), "properties": {"name": [n], "alias": [n]}}
        for i, n in enumerate(["Moctar Mendy", "Moctar Ndiaye"])
    ]
    source = tmp_path / "test.jsonl"
    source.write_text("\n".join(json.dumps(x) for x in rows))
    with monkeypatch.context() as m:
        m.setattr(local, "INDEX_VERSION", 1)
        build(p.path, source, "json", {"version": "retained", "demo": False})
    previous = p.path.read_text()
    ensure_demo(p)
    page = p.candidates(Query(name="Moctar Mendy"))
    assert p.path.read_text() != previous
    assert page.snapshot["version"] == "retained"
    assert page.snapshot["index_version"] == 2
    assert page.token_counts == {"moctar": 2, "mendy": 1}
    assert len(page.records) == 2
