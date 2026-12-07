import pytest

from evaluation.engine_runner import as_label, parse_ids
from evaluation.metrics import (answerable_metrics, citation_metrics, is_provider_error,
                                script_detection_metrics)

ALL_IDS = [f"c{i:03d}" for i in range(1, 11)]


def label(id_, answerable=True, docs=None, script="latin"):
    return {id_: {"id": id_, "kb_answerable": answerable, "kb_doc_ids": docs or [],
                  "expected_reply_script": script}}


def test_parse_ids_range_and_list():
    assert parse_ids("c001-c003", ALL_IDS) == ["c001", "c002", "c003"]
    assert parse_ids("c009,c002", ALL_IDS) == ["c002", "c009"]
    assert parse_ids("c001-c002,c005", ALL_IDS) == ["c001", "c002", "c005"]


def test_parse_ids_unknown_id():
    with pytest.raises(ValueError):
        parse_ids("c001-c099", ALL_IDS)


def test_as_label_has_the_label_fields_in_order():
    conversation = {"id": "c002", "lang_mode": "en", "history": [], "message": "Premium at Jhamsikhel?",
                    "expected_lead_fields": {"name": None, "phone": None, "preferred_branch": "Jhamsikhel"},
                    "kb_answerable": True, "reference_answer": "NPR 9,000", "kb_doc_ids": ["04-membership-pricing.md"],
                    "expected_reply_script": "latin", "tags": ["pricing"]}
    result = {"lead_fields": {"name": None, "phone": None, "preferred_branch": "Jhamsikhel"},
              "status": "answered", "answer": "It is NPR 9,000 a month.", "kb_doc_ids": ["04-membership-pricing.md"],
              "expected_reply_script": "latin"}
    out = as_label(conversation, result)
    assert list(out) == list(conversation)
    assert out["kb_answerable"] is True
    assert out["reference_answer"] == "It is NPR 9,000 a month."
    assert out["tags"] == ["pricing"]


def test_as_label_refusal_and_no_question():
    conversation = {"id": "c030", "lang_mode": "ne_deva", "history": [], "message": "कति दिन बाँकी छ?", "tags": []}
    refused = {"lead_fields": {}, "status": "not_in_kb", "answer": None, "kb_doc_ids": [],
               "expected_reply_script": "devanagari"}
    assert as_label(conversation, refused)["kb_answerable"] is False
    assert as_label(conversation, refused)["reference_answer"] is None
    assert as_label(conversation, {**refused, "status": "no_question"})["kb_answerable"] is None


def test_provider_error_from_field_or_trace():
    assert is_provider_error({"provider_error": True})
    assert not is_provider_error({"provider_error": False, "trace": [{"error": "429"}]})
    assert is_provider_error({"trace": [{"error": "429"}, {"error": "429"}]})
    assert not is_provider_error({"trace": [{"error": "429"}, {"error": None}]})
    assert not is_provider_error({"trace": []})


def test_answerable_table():
    gold = {**label("a", True), **label("b", False), **label("c", None), **label("d", True)}
    records = [{"id": "a", "status": "answered"}, {"id": "b", "status": "not_in_kb"},
               {"id": "c", "status": "no_question"}, {"id": "d", "status": "not_in_kb"}]
    m = answerable_metrics(records, gold)
    assert m["agree"] == 3
    assert m["table"]["true"] == {"true": 1, "false": 1, "null": 0}
    assert m["disagreements"] == [{"id": "d", "label": "true", "bot": "false"}]


def test_citations_score_only_answers_with_gold_docs():
    gold = {**label("a", docs=["04.md"]), **label("b", docs=["04.md"]), **label("c", False)}
    records = [{"id": "a", "kb_doc_ids": ["04.md", "05.md"]}, {"id": "b", "kb_doc_ids": ["19.md"]},
               {"id": "c", "kb_doc_ids": []}]
    m = citation_metrics(records, gold)
    assert (m["hit"], m["n"]) == (1, 2)
    assert m["misses"][0]["id"] == "b"


def test_script_detection():
    gold = {**label("a", script="either"), **label("b", script="devanagari")}
    records = [{"id": "a", "expected_reply_script": "either"}, {"id": "b", "expected_reply_script": "latin"},
               {"id": "a"}]
    m = script_detection_metrics(records, gold)
    assert (m["match"], m["n"]) == (1, 2)
