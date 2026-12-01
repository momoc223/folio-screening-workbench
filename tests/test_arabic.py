import pytest

from screener.domain import Query, Record
from screener.matching.arabic import cross_script_agreement
from screener.matching.score import match


@pytest.mark.parametrize(
    "left,right",
    [
        ("فريد الكناني", "Farid el Kinani"),
        ("Abdul Latif bin Khalaf", "عبد اللطيف بن خلف"),
    ],
)
def test_bidirectional(left, right):
    for a, b in ((left, right), (right, left)):
        hit = match(Query(name=a), Record(id="p", kind="Person", name=b))
        assert hit["score"] >= 82
        assert "Cross-script" in hit["name_rule"]


def test_consonant_ambiguity_guards():
    assert not cross_script_agreement("فريد بن خلف", "Farid Ould Khalaf")
    assert not cross_script_agreement("لطيف", "Latif")
    assert not cross_script_agreement("Latif Fareed", "Lateef Farid")
