import pytest

from screener.matching.names import form


@pytest.mark.parametrize(
    "company",
    [
        "شركة Awan Metals ذ.م.م",
        "مؤسسة Awan Metals",
        "Awan Metals ش.م.م",
        "شركة Awan Metals ذات مسؤولية محدودة",
        "Awan Metals مساهمة عامة",
        "SharikAt Awan Metals",
        "Mu'assasat Awan Metals",
        "Mu’assasat Awan Metals",
        "Awan Metals Joint Stock Company",
        "Awan Metals Société Anonyme",
        "Awan Metals S.A.R.L.",
        "Awan Metals LLC",
    ],
)
def test_legal_boundaries(company):
    assert form(company, "Organization") == "awan metals"


def test_meaningful_business_tokens_survive():
    assert form("شركة قاف ذات مسؤولية محدودة", "Organization") == form(
        "قاف", "Organization"
    )
    assert form("شركة ذ.م.م", "Organization") == ""
    assert (
        form("Sahara Group Consulting LLC", "Organization") == "sahara group consulting"
    )
    assert form("Group Dynamics LLC", "Organization") == "group dynamics"
    assert form("Sharikatou SA", "Organization") == "sharikatou"
    assert form("Sharikat Wane", "Person") == "sharikat wane"


@pytest.mark.parametrize(
    "source,canonical",
    [
        ("Mohd", "Mohamed"),
        ("Jallow", "Diallo"),
        ("Djalo", "Diallo"),
        ("Kulibali", "Coulibaly"),
        ("Kamara", "Camara"),
        ("Diara", "Diarra"),
    ],
)
def test_person_variants_only(source, canonical):
    assert form(source, "Person") == form(canonical, "Person")
    assert form(source, "Vessel") != form(canonical, "Vessel")


def test_initials_and_lineage_are_preserved():
    assert form("M. O. Abdallahi", "Person").split()[:2] == ["m", "o"]
    assert form("M. ibn Nema", "Person") != form("M. Ag Nema", "Person")
