import pytest
from pydantic import ValidationError

from screener.domain import Identifier, Query, Record
from screener.matching.names import form
from screener.matching.score import match, screen


@pytest.mark.parametrize(
    "left,right",
    [
        ("Dr. Mohamed Ould El-Nouri", "Muhammad Wuld Al Nouri"),
        ("محمد ولد النوري", "Mohamad Ould El-Nouri"),
        ("موسى أغ تسران", "Moussa Ag Tisrane"),
        ("Youssef ben Darwani", "Yusuf ibn Darwani"),
        ("Abdul Rahim Sefrani", "Abd al-Rahim Sefrani"),
        ("Aïssata Djeloré", "Aissata Djelore"),
    ],
)
def test_comparison_forms(left, right):
    assert form(left, "Person") == form(right, "Person")


def test_particles_and_type_specific_suffixes():
    assert form("Ag Tisrane", "Person") != form("Ould Tisrane", "Person")
    assert form("Tisrane SA", "Person") != form("Tisrane", "Person")
    assert form("Sable Quay S.A.R.L.", "Organization") == "sable quay"


@pytest.mark.parametrize(
    "name,expected",
    [
        ("محمد ولد النوري", "DEMO-P01"),
        ("Ag Tisrane Moussa", "DEMO-P02"),
        ("Darwani Youssef ben", "DEMO-P03"),
        ("Sefrani Abdul Rahim", "DEMO-P04"),
    ],
)
def test_retrieval_and_ranking(provider, name, expected):
    hits = screen(provider, Query(name=name))["matches"]
    assert hits[0]["record"]["id"] == expected
    assert hits[0]["score"] == 100


def test_former_name_and_identifier_only(provider):
    hits = screen(provider, Query(kind="Vessel", name="Northglass Dawn"))["matches"]
    assert hits[0]["alias"] == "Northglass Dawn"
    query = Query(
        name="Completely different",
        kind="Vessel",
        id_kind="imo",
        id_value="IMO 9876543",
    )
    hit = screen(provider, query)["matches"][0]
    assert hit["score"] >= 97
    assert hit["adjustments"][0]["field"] == "IMO"


def test_identifier_conflict_is_visible(provider):
    q = Query(name="Cobalt Meridian", kind="Vessel", id_kind="imo", id_value="9321483")
    rec = next(r for r in provider.candidates(q).records if r.id == "DEMO-V01")
    hit = match(q, rec)
    assert hit["score"] < 85 and hit["adjustments"][-1]["points"] < 0


def test_missing_fields_neutral_and_partial_dates(provider):
    rec = next(
        r
        for r in provider.candidates(Query(name="Moussa")).records
        if r.id == "DEMO-P02"
    )
    q = Query(name=rec.name)
    assert match(q, rec)["adjustments"] == []
    assert (
        match(Query(name=rec.name, dob="1968-04-01"), rec)["adjustments"][0][
            "assessment"
        ]
        == "Compatible partial date"
    )
    assert match(Query(name=rec.name, dob="1980"), rec)["score"] == 80
    assert screen(provider, Query(name="Moussa"))["matches"] == []


def test_issuer_separation_and_weak_alias():
    rec = Record(
        id="x",
        kind="Person",
        name="Other Example",
        weak_aliases=["Test Alias"],
        identifiers=[Identifier(kind="passport", value="123", issuer="ml")],
    )
    q = Query(name="Test Alias", id_kind="passport", id_value="123", issuer="Canada")
    assert match(q, rec)["score"] == 75
    assert match(q, rec)["adjustments"] == []


@pytest.mark.parametrize(
    "fields",
    [
        {"dob": "2024-02-30"},
        {"country": "made-up"},
        {"kind": "Vessel", "dob": "1980"},
        {"id_kind": "imo", "id_value": "1234560", "kind": "Vessel"},
        {"id_value": "1234"},
        {"name": "!!!"},
        {"id_kind": "passport", "id_value": "___"},
    ],
)
def test_bad_input(fields):
    with pytest.raises(ValidationError):
        Query.model_validate({"name": "Example", **fields})


def test_non_latin_identifiers_preserve_discriminating_letters():
    from screener.matching.names import identifier_key

    assert identifier_key("registration", "أ-١٢") != identifier_key(
        "registration", "ب-١٢"
    )
    assert identifier_key("registration", "أ-١٢") == identifier_key(
        "registration", "أ12"
    )
