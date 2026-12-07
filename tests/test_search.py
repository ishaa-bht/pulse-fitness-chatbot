import pytest

from retrieval.bm25 import load_index
from retrieval.normalizer import terms, trim, words

INDEX = load_index()


def test_devanagari_digits_and_case():
    assert words("Premium ८,५०० NPR") == ["premium", "8", "500", "npr"]


def test_nepali_postposition_trimmed():
    assert trim("थमेलमा") == "थमेल"
    assert trim("शाखाबाट") == "शाखा"


def test_english_plural_trimmed():
    assert trim("prices") == "price"
    assert trim("classes") == "class"


def test_same_concept_across_scripts():
    assert "@sauna" in terms("सौना") and "@sauna" in terms("sauna") and "@sauna" in terms("souna")
    assert "@thamel" in terms("थमेलमा") and "@thamel" in terms("Thamel")


def test_kati_is_not_price():
    assert "@price" not in terms("कति बजे खुल्छ?")


@pytest.mark.parametrize("question,expected_doc", [
    ("Is there car parking at the Thamel branch?", "20-parking.md"),
    ("sauna thamel ma cha ki chhaina?", "19-amenities.md"),
    ("aaitabar thamel khulcha?", "03-opening-hours.md"),
    ("student discount kati chha?", "04-membership-pricing.md"),
])
def test_finds_the_right_doc(question, expected_doc):
    docs = [hit.chunk.doc for hit in INDEX.search(question, k=3)]
    assert expected_doc in docs


def test_unrelated_question_finds_little():
    assert len(INDEX.search("xyzzy qwerty", k=3)) == 0
