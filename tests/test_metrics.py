from evaluation.metrics import (doc_ids, lead_metrics, norm_name, norm_phone, retrieval_metrics,
                           script_metrics, script_of)


def gold(id_, phone=None, name=None, branch=None, script="latin", docs=None, lang="en"):
    return {id_: {"id": id_, "lang_mode": lang, "tags": [], "expected_reply_script": script,
                  "kb_doc_ids": docs or [],
                  "expected_lead_fields": {"name": name, "phone": phone, "preferred_branch": branch}}}


def rec(id_, phone=None, name=None, branch=None, reply="ok", retrieved=None):
    return {"id": id_, "reply": reply, "retrieved": retrieved or [],
            "lead_fields": {"name": name, "phone": phone, "preferred_branch": branch}}


# ---- normalisation

def test_phone_normalisation():
    assert norm_phone("98-41-22-33-44") == "9841223344"
    assert norm_phone("९८४१२३४५६७") == "9841234567"
    assert norm_phone("+977 9841234567") == "9841234567"
    assert norm_phone("null") is None
    assert norm_phone("") is None


def test_name_normalisation():
    assert norm_name("  Sabina  Rai. ") == "sabina rai"
    assert norm_name("सुमन थापा") == "सुमन थापा"


# ---- lead fields

def test_correct_value_is_true_positive():
    m = lead_metrics([rec("a", phone="9841234567")], gold("a", phone="9841234567"))["phone"]
    assert (m["tp"], m["fp"], m["fn"]) == (1, 0, 0)


def test_wrong_value_counts_as_fp_and_fn():
    m = lead_metrics([rec("a", phone="9801122334")], gold("a", phone="9841234567"))["phone"]
    assert (m["tp"], m["fp"], m["fn"], m["wrong_value"]) == (0, 1, 1, 1)
    assert m["precision"] == 0.0 and m["recall"] == 0.0


def test_missing_value_is_fn_only():
    m = lead_metrics([rec("a")], gold("a", phone="9841234567"))["phone"]
    assert (m["tp"], m["fp"], m["fn"]) == (0, 0, 1)
    assert m["precision"] is None  # nothing predicted: precision undefined, not 0


def test_value_where_none_expected_is_fp():
    m = lead_metrics([rec("a", phone="9801122334")], gold("a"))["phone"]
    assert (m["tp"], m["fp"], m["fn"]) == (0, 1, 0)
    assert m["spurious_ids"] == ["a"]


def test_wrong_phone_scores_worse_than_missing():
    g = {**gold("a", phone="9841234567"), **gold("b", phone="9841234567")}
    wrong = lead_metrics([rec("a", phone="9800000000"), rec("b", phone="9841234567")], g)["phone"]
    missing = lead_metrics([rec("a"), rec("b", phone="9841234567")], g)["phone"]
    assert wrong["f1"] < missing["f1"]


# ---- script

def test_script_of():
    assert script_of("Thamel ma sauna chhaina") == "latin"
    assert script_of("थमेलमा सौना छैन") == "devanagari"
    assert script_of("Premium योजनामा मात्र सौना पाइन्छ") == "devanagari"   # mixed, mostly Devanagari
    assert script_of("") == "none"


def test_script_match_either_and_empty():
    g = {**gold("a", script="either"), **gold("b", script="devanagari"), **gold("c", script="latin")}
    m = script_metrics([rec("a", reply="hello"), rec("b", reply="hello"), rec("c", reply="")], g)
    assert m["match"] == 1
    assert {x["id"] for x in m["misses"]} == {"b", "c"}


# ---- retrieval

def test_doc_ids_from_baseline_format():
    assert doc_ids(["[04-membership-pricing.md#0]", "[04-membership-pricing.md#2]", "[19-amenities.md#0]"]) \
        == ["04-membership-pricing.md", "19-amenities.md"]


def test_retrieval_any_and_all_hit():
    g = {**gold("a", docs=["03-opening-hours.md", "06-samaya-ne.md"]), **gold("b", docs=["19-amenities.md"]),
         **gold("c")}
    recs = [rec("a", retrieved=["[03-opening-hours.md#0]"]), rec("b", retrieved=["[20-parking.md#0]"]), rec("c")]
    m = retrieval_metrics(recs, g)
    assert m["n"] == 2                      # c has no gold docs, so it is skipped
    assert (m["any_hit"], m["all_hit"]) == (1, 0)
    assert m["miss_ids"] == ["b"]


def test_f1_is_zero_when_gold_has_values_but_nothing_predicted():
    m = lead_metrics([rec("a")], gold("a", phone="9841234567"))["phone"]
    assert m["precision"] is None and m["recall"] == 0.0 and m["f1"] == 0.0


def test_f1_undefined_when_nothing_expected_or_predicted():
    assert lead_metrics([rec("a")], gold("a"))["phone"]["f1"] is None
