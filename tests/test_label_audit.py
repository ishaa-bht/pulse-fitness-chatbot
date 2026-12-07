"""Each audit rule must fire on a planted bad label, and stay quiet on a clean one."""
import copy

import pytest

from evaluation.label_audit import audit, load

GOLD, KB, PROFILE = load()
BY_ID = {g["id"]: g for g in GOLD}


def rules_for(item):
    return {f["rule"] for f in audit([item], KB, PROFILE)}


def planted(cid, **changes):
    item = copy.deepcopy(BY_ID[cid])
    for k, v in changes.items():
        if k in ("name", "phone", "preferred_branch"):
            item["expected_lead_fields"][k] = v
        else:
            item[k] = v
    return item


def test_clean_item_has_no_findings():
    assert rules_for(BY_ID["c019"]) == set()


@pytest.mark.parametrize("item,rule", [
    (planted("c003", phone="1234567890"), "phone-format"),
    (planted("c003", phone="9801122334"), "phone-is-business"),
    (planted("c002", preferred_branch="Lalitpur"), "branch-enum"),
    (planted("c002", preferred_branch="Thamel"), "branch-not-in-message"),
    (planted("c002", preferred_branch=None), "branch-unlabelled"),
    (planted("c003", name="Ram Bahadur"), "name-not-in-message"),
    (planted("c024", kb_answerable=True), "answerable-vs-tags"),
    (planted("c002", reference_answer=None), "missing-reference"),
    (planted("c002", kb_doc_ids=[]), "reference-without-docs"),
    (planted("c024", reference_answer="We have a diet plan."), "unexpected-reference"),
    (planted("c002", kb_doc_ids=["99-nope.md"]), "doc-missing"),
    (planted("c002", reference_answer=BY_ID["c002"]["reference_answer"].replace("8,500", "8,900")),
     "reference-not-in-kb"),
    (planted("c002", kb_doc_ids=["19-amenities.md"]), "reference-docs-incomplete"),
    (planted("c023", expected_reply_script="latin"), "script-vs-lang"),
    (planted("c041", reference_answer=BY_ID["c041"]["reference_answer"]), "reference-derived-number"),
])
def test_rule_fires_on_planted_error(item, rule):
    assert rule in rules_for(item)


def test_real_findings():
    found = {(f["id"], f["rule"]) for f in audit(GOLD, KB, PROFILE) if f["severity"] == "error"}
    assert {("c030", "reference-without-docs"), ("c030", "answerable-vs-tags"), ("c030", "reference-not-in-kb"),
            ("c009", "phone-format"), ("c016", "reference-docs-incomplete")} <= found
