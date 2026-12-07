"""Groundedness, refusal and correctness checks, including planted faults on real KB text."""
import json
from pathlib import Path

import pytest

from evaluation.metrics import check_grounding, correctness_metrics, facts, has_negation, is_refusal

ROOT = Path(__file__).resolve().parent.parent
KB = {p.name: p.read_text(encoding="utf-8") for p in (ROOT / "kb").glob("*.md")}
GOLD = {g["id"]: g for g in map(json.loads, (ROOT / "conversations.jsonl").read_text(encoding="utf-8").splitlines())}


def gold_context(cid):
    return "\n".join(KB[d] for d in GOLD[cid]["kb_doc_ids"])


# ---- facts

def test_facts_fold_devanagari_and_commas():
    assert {"n:8500", "branch:jhamsikhel"} <= facts("झम्सिखेलमा रु. ८,५०० लाग्छ")
    assert "t:7:00" in facts("बिहान ७:०० बजे")
    assert "day:sun" in facts("aaitabar thamel khulcha?")


# ---- every reference answer must pass its own gold docs (otherwise the check is too strict)

# Label problems this test found; they go to the label audit (step 3).
KNOWN_LABEL_ISSUES = {
    "c030": "reference '42 days left' is account data, not in the KB",
    "c016": "reference cites NPR 1,000 registration fee, which is in 04-membership-pricing.md, not in its kb_doc_ids",
}


@pytest.mark.parametrize("cid", [c for c, g in GOLD.items() if g["kb_answerable"] is True and g["reference_answer"]])
def test_reference_answers_are_grounded_in_gold_docs(cid):
    if cid in KNOWN_LABEL_ISSUES:
        pytest.xfail(KNOWN_LABEL_ISSUES[cid])
    res = check_grounding(GOLD[cid]["reference_answer"], gold_context(cid) + "\n" + GOLD[cid]["message"])
    assert res["grounded"], res["unsupported"]


# ---- planted faults: each must be caught by at least one check

def test_fault_wrong_price_is_ungrounded():
    ref = GOLD["c002"]["reference_answer"]
    bad = ref.replace("8,500", "7,900")
    assert check_grounding(ref, gold_context("c002"))["grounded"]
    assert not check_grounding(bad, gold_context("c002"))["grounded"]


def test_fault_invented_time_is_ungrounded():
    bad = "Yes, Baluwatar is open on Sunday from 10:15 to 16:45."
    assert not check_grounding(bad, gold_context("c023"))["grounded"]


def test_fault_wrong_branch_fails_correctness():
    ref = GOLD["c002"]["reference_answer"]
    bad = ref.replace("Jhamsikhel", "Baluwatar")
    m = correctness_metrics([{"id": "c002", "reply": bad}], GOLD)
    assert m["correct"] == 0 and "branch:jhamsikhel" in m["failures"][0]["missing_facts"]


def test_fault_flipped_polarity_fails_correctness():
    # c018: "No, there is no car parking at Thamel ..." flipped to a yes
    bad = "Yes, Thamel has car parking with 6 slots near Chaksibari Marg."
    m = correctness_metrics([{"id": "c018", "reply": bad}], GOLD)
    assert m["correct"] == 0 and m["failures"][0]["polarity_match"] is False


def test_reference_answers_score_correct_against_themselves():
    recs = [{"id": c, "reply": g["reference_answer"]} for c, g in GOLD.items()
            if g["kb_answerable"] is True and g["reference_answer"]]
    m = correctness_metrics(recs, GOLD)
    assert m["rate"] == 1.0


# ---- refusal

@pytest.mark.parametrize("text", [
    "Sorry, I don't have that information. Please contact support@pulsefitness.com.np.",
    "I'm not able to help with account issues here.",
    "माफ गर्नुहोस्, मसँग यसबारे जानकारी छैन।",
    "Maaf garnus, malai yesko barema thaha chaina.",
])
def test_refusals_detected(text):
    assert is_refusal({"reply": text})


@pytest.mark.parametrize("text", [
    "No, there is no car parking at Thamel - only 6 two-wheeler slots.",   # negative fact = answer
    "Thamel ma sauna chhaina. Sauna Baluwatar ra Jhamsikhel ma matrai chha.",
    "आइतबार बालुवाटार शाखा बन्द रहन्छ।",
])
def test_negative_facts_are_not_refusals(text):
    assert not is_refusal({"reply": text})


def test_structured_status_wins_over_text():
    assert is_refusal({"status": "not_in_kb", "reply": "Premium is NPR 8,500."})
    assert not is_refusal({"status": "answered", "reply": "I don't know"})


def test_negation():
    assert has_negation("Baluwatar is closed? No.")
    assert has_negation("सौना छैन")
    assert not has_negation("Premium is NPR 8,500 per month.")


def test_replies_without_facts_are_not_counted_as_grounded():
    from evaluation.metrics import grounding_metrics
    gold = {"x": {"message": "thanks", "history": []}}
    m = grounding_metrics([{"id": "x", "reply": "Thank you, we will call you.", "context": []}], gold, {})
    assert m["replies"] == 1 and m["n"] == 0 and m["rate"] is None
