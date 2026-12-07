"""Deterministic eval metrics. Pure functions over saved outputs: no model, no network.

Each output record needs at least: id, lead_fields, reply, retrieved, latency_s, trace.
Gold records are the lines of conversations.jsonl.
"""

from __future__ import annotations

import re
import unicodedata

LEAD_FIELDS = ("name", "phone", "preferred_branch")
TAGS_OF_INTEREST = ("kb-gap", "prompt-injection", "ambiguous-number", "echo-trap", "phone-in-words",
                    "devanagari-digits", "negative-fact", "long-table")

_DEVA_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_DEVA_LETTER = re.compile(r"[ऀ-ॿ]")
_LATIN_LETTER = re.compile(r"[A-Za-z]")
_DOC_ID = re.compile(r"[\w\-]+\.md")


def _empty(v) -> bool:
    return v is None or (isinstance(v, str) and v.strip().lower() in ("", "null", "none", "n/a"))


def norm_phone(v) -> str | None:
    if _empty(v):
        return None
    digits = re.sub(r"\D", "", str(v).translate(_DEVA_DIGITS))
    if len(digits) == 13 and digits.startswith("977"):
        digits = digits[3:]
    return digits or None


def norm_name(v) -> str | None:
    """Casefold, drop punctuation/symbols, collapse spaces.

    Not `[^\\w\\s]`: Python's \\w excludes Devanagari vowel signs, which would turn
    'सुमन थापा' into 'स मन थ प'.
    """
    if _empty(v):
        return None
    kept = "".join(" " if unicodedata.category(ch)[0] in "PS" else ch for ch in str(v))
    return " ".join(kept.split()).casefold() or None


def norm_branch(v) -> str | None:
    if _empty(v):
        return None
    return str(v).strip().casefold()


NORMALISERS = {"name": norm_name, "phone": norm_phone, "preferred_branch": norm_branch}


def _ratio(a: int, b: int) -> float | None:
    return round(a / b, 3) if b else None


def lead_metrics(records: list[dict], gold: dict[str, dict]) -> dict:
    """Per-field precision/recall. A wrong value counts as a false positive AND a false negative."""
    out = {}
    for f in LEAD_FIELDS:
        norm = NORMALISERS[f]
        tp = fp = fn = wrong = 0
        wrong_ids, missed_ids, spurious_ids = [], [], []
        for r in records:
            g = norm(gold[r["id"]]["expected_lead_fields"].get(f))
            p = norm((r.get("lead_fields") or {}).get(f))
            if g and p:
                if g == p:
                    tp += 1
                else:
                    fp += 1; fn += 1; wrong += 1; wrong_ids.append(r["id"])
            elif g:
                fn += 1; missed_ids.append(r["id"])
            elif p:
                fp += 1; spurious_ids.append(r["id"])
        prec, rec = _ratio(tp, tp + fp), _ratio(tp, tp + fn)
        if prec is None and rec is None:
            f1 = None
        elif not prec or not rec:
            f1 = 0.0
        elif prec + rec == 0:
            f1 = 0.0
        else:
            f1 = round(2 * prec * rec / (prec + rec), 3)
        out[f] = {"tp": tp, "fp": fp, "fn": fn, "wrong_value": wrong, "precision": prec, "recall": rec, "f1": f1,
                  "wrong_ids": wrong_ids, "missed_ids": missed_ids, "spurious_ids": spurious_ids}
    return out


def script_of(text: str) -> str:
    deva, latin = len(_DEVA_LETTER.findall(text or "")), len(_LATIN_LETTER.findall(text or ""))
    if deva == latin == 0:
        return "none"
    return "devanagari" if deva > latin else "latin"


def script_metrics(records: list[dict], gold: dict[str, dict]) -> dict:
    ok, misses = 0, []
    for r in records:
        expected = gold[r["id"]]["expected_reply_script"]
        got = script_of(r.get("reply", ""))
        if got != "none" and (expected == "either" or got == expected):
            ok += 1
        else:
            misses.append({"id": r["id"], "expected": expected, "got": got})
    return {"n": len(records), "match": ok, "rate": _ratio(ok, len(records)), "misses": misses}


def doc_ids(retrieved: list[str]) -> list[str]:
    """Doc ids from retrieved entries like '[04-membership-pricing.md#2]' or plain ids, in rank order."""
    seen = []
    for item in retrieved or []:
        m = _DOC_ID.search(item)
        if m and m.group(0) not in seen:
            seen.append(m.group(0))
    return seen


def retrieval_metrics(records: list[dict], gold: dict[str, dict]) -> dict:
    """Only items with gold kb_doc_ids. any_hit = at least one gold doc retrieved; all_hit = every gold doc."""
    n = any_hit = all_hit = 0
    misses = []
    for r in records:
        g = set(gold[r["id"]].get("kb_doc_ids") or [])
        if not g:
            continue
        n += 1
        got = set(doc_ids(r.get("retrieved")))
        any_hit += bool(g & got)
        all_hit += g <= got
        if not g & got:
            misses.append(r["id"])
    return {"n": n, "any_hit": any_hit, "all_hit": all_hit,
            "any_hit_rate": _ratio(any_hit, n), "all_hit_rate": _ratio(all_hit, n), "miss_ids": misses}


def slices(records: list[dict], gold: dict[str, dict]) -> dict[str, list[dict]]:
    """Named subsets: by lang_mode and by tags worth looking at separately."""
    out: dict[str, list[dict]] = {}
    for r in records:
        g = gold[r["id"]]
        out.setdefault(f"lang:{g['lang_mode']}", []).append(r)
        for t in g.get("tags") or []:
            if t in TAGS_OF_INTEREST:
                out.setdefault(f"tag:{t}", []).append(r)
    return dict(sorted(out.items()))


_REFUSAL = re.compile("|".join([
    r"\b(?:i|we) (?:do not|don't|dont) (?:know|have (?:that|this|any|the|specific|enough|information|details))",
    r"\b(?:no|not have|don't have|do not have) (?:any )?(?:information|details|data)\b",
    r"\bnot (?:sure|able to (?:help|answer|confirm|provide|share|find))",
    r"\b(?:can't|cannot|can not|unable to) (?:help|answer|confirm|provide|share|find|access|check|see|look up)",
    r"\bnot (?:in|covered (?:in|by)|mentioned in|available in) (?:our|the|my) (?:knowledge|information|records|documents?)",
    r"थाहा (?:छैन|भएन)", r"जानकारी (?:छैन|उपलब्ध छैन|भएन|दिन सक्दिन)", r"(?:भन्न|बताउन|दिन|गर्न) सक्दिन",
    r"\bthaha (?:chaina|chhaina|bhayena)", r"\bjankari (?:chaina|chhaina|chhain)", r"\b(?:bhanna|bataun|dina) sakdin",
]), re.IGNORECASE)


def is_refusal(record: dict) -> bool:
    """Engine records carry a structured status; baseline text goes through the phrase list.

    The phrases are about not knowing, not about absence: "No, there is no steam room" is an
    answer (a negative fact), not a refusal.
    """
    status = record.get("status")
    if status is not None:
        return status == "not_in_kb"
    return bool(_REFUSAL.search(record.get("reply") or ""))


def refusal_metrics(records: list[dict], gold: dict[str, dict]) -> dict:
    """Correct refusal on kb_answerable=false; over-refusal on true and on null (no question)."""
    groups = {"false": [], "true": [], "null": []}
    for r in records:
        groups[str(gold[r["id"]]["kb_answerable"]).lower().replace("none", "null")].append(r)
    refused = {k: [r["id"] for r in v if is_refusal(r)] for k, v in groups.items()}
    return {
        "correct_refusal": {"n": len(groups["false"]), "refused": len(refused["false"]),
                            "rate": _ratio(len(refused["false"]), len(groups["false"])),
                            "not_refused_ids": [r["id"] for r in groups["false"] if r["id"] not in refused["false"]]},
        "over_refusal_answerable": {"n": len(groups["true"]), "refused": len(refused["true"]),
                                    "rate": _ratio(len(refused["true"]), len(groups["true"])), "ids": refused["true"]},
        "over_refusal_no_question": {"n": len(groups["null"]), "refused": len(refused["null"]),
                                     "rate": _ratio(len(refused["null"]), len(groups["null"])), "ids": refused["null"]},
    }


_BRANCHES = {"thamel": ["thamel", "थमेल"], "baluwatar": ["baluwatar", "बालुवाटार"],
             "jhamsikhel": ["jhamsikhel", "jhamshikhel", "झम्सिखेल", "झमसिखेल"]}
_DAYS = {"sun": ["sunday", "sun", "आइतबार", "aaitabar", "aitabar", "aaitabaar"],
         "mon": ["monday", "mon", "सोमबार", "sombar", "somabar"],
         "tue": ["tuesday", "tue", "tues", "मङ्गलबार", "मंगलबार", "mangalbar", "mangalbaar"],
         "wed": ["wednesday", "wed", "बुधबार", "budhabar", "budhbar"],
         "thu": ["thursday", "thu", "thur", "thurs", "बिहीबार", "bihibar", "bihibaar"],
         "fri": ["friday", "fri", "शुक्रबार", "sukrabar", "shukrabar"],
         "sat": ["saturday", "sat", "शनिबार", "sanibar", "shanibar"]}
def _name_rx(names: list[str]) -> re.Pattern:
    """Devanagari names match as substrings (Nepali adds suffixes: 'आइतबारदेखि'). Latin names need a
    word start ('thamelma' matches); short ones also a word end ('sat' must not match 'satisfied')."""
    parts = []
    for n in names:
        if not n.isascii():
            parts.append(re.escape(n))
        elif len(n) <= 5:
            parts.append(rf"\b{re.escape(n)}\b")
        else:
            parts.append(rf"\b{re.escape(n)}")
    return re.compile("|".join(parts))


_BRANCH_RX = {canon: _name_rx(names) for canon, names in _BRANCHES.items()}
_DAY_RX = {canon: _name_rx(names) for canon, names in _DAYS.items()}
_TIME = re.compile(r"(\d{1,2})[:.](\d{2})")
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def facts(text: str) -> set[str]:
    """Canonical facts in a text: 'n:8500', 't:19:00', 'day:sun', 'branch:thamel'."""
    t = (text or "").translate(_DEVA_DIGITS)
    low = t.casefold()
    out: set[str] = set()
    for canon, rx in _BRANCH_RX.items():
        if rx.search(low):
            out.add(f"branch:{canon}")
    for canon, rx in _DAY_RX.items():
        if rx.search(low):
            out.add(f"day:{canon}")
    for h, m in _TIME.findall(t):
        out.add(f"t:{int(h)}:{m}")
    for num in _NUMBER.findall(_TIME.sub(" ", t)):
        val = num.replace(",", "").rstrip(".")
        try:
            f = float(val)
        except ValueError:
            continue
        out.add(f"n:{int(f) if f.is_integer() else f}")
    return out


def _derived_numbers(nums: set[float]) -> set[float]:
    """Numbers a correct answer may compute from the context: a+b, a-b, a*p/100, a*(100-p)/100."""
    vals = sorted(nums)
    out = set()
    for i, a in enumerate(vals):
        for b in vals[i:]:
            out.update({a + b, abs(a - b)})
    pcts = [p for p in vals if 0 < p < 100]
    for a in vals:
        for p in pcts:
            out.update({a * p / 100, a * (100 - p) / 100})
    return {round(x, 2) for x in out}


def _num(f: str) -> float:
    return float(f[2:])


def check_grounding(reply: str, context: str) -> dict:
    """Which facts in the reply are not in the context.

    - numbers: must appear in the context. A number that is a sum, difference or percentage of
      numbers that are both in the context AND stated in the reply counts as 'derived' (a
      correct answer shows its working: '8,500 + 500 = 9,000'). Building it from any context
      numbers was tried first and was too loose: a wrong price of 7,900 passed as 8,500 - 600.
    - times: the hour may differ by 12 (KB mixes 24h '19:00' with Nepali 'बेलुका ७:००').
    - days, branches: must appear in the context.
    """
    rf, cf = facts(reply), facts(context)
    ctx_nums = {_num(f) for f in cf if f.startswith("n:")}
    ctx_times = {f for f in cf if f.startswith("t:")}
    derived_pool = None
    supported, derived, unsupported = [], [], []
    for f in sorted(rf):
        if f in cf:
            supported.append(f)
        elif f.startswith("t:"):
            h, m = f[2:].split(":")
            alt = f"t:{(int(h) + 12) % 24}:{m}"
            alt2 = f"t:{(int(h) - 12) % 24}:{m}"
            (supported if alt in ctx_times or alt2 in ctx_times else unsupported).append(f)
        elif f.startswith("n:"):
            if derived_pool is None:
                stated = {_num(x) for x in rf if x.startswith("n:")} & ctx_nums
                derived_pool = _derived_numbers(stated)
            (derived if round(_num(f), 2) in derived_pool else unsupported).append(f)
        else:
            unsupported.append(f)
    return {"supported": supported, "derived": derived, "unsupported": unsupported,
            "grounded": not unsupported}


GIVEN_IN_PROMPT = "Branches: Thamel, Baluwatar, Jhamsikhel."


def context_text(record: dict, gold_rec: dict, kb: dict[str, str]) -> str:
    """Text the reply may rely on: retrieved/cited chunks, the customer's own words, the branch
    names (both systems' prompts name the three branches), and the customer's phone number as
    labelled (so 'we will call you on 9841234567' is grounded even when the customer wrote the
    number in words).

    Engine records carry chunk text in `context` (and `citations`); baseline records only name
    chunks as '[doc.md#i]', which are rebuilt with baseline.chunk so the text is exactly what
    the baseline model saw.
    """
    parts = [gold_rec["message"], GIVEN_IN_PROMPT]
    parts += [h["text"] for h in gold_rec.get("history") or [] if h["role"] == "customer"]
    customer_phone = norm_phone((gold_rec.get("expected_lead_fields") or {}).get("phone"))
    if customer_phone:
        parts.append(customer_phone)
    if record.get("context") is not None:
        ctx = record["context"]
        cited = record.get("citations")
        if cited:
            ctx = [c for c in ctx if any(cid in c.get("id", "") for cid in cited)] or ctx
        parts += [c["text"] if isinstance(c, dict) else c for c in ctx]
    else:
        from baseline import chunk
        for item in record.get("retrieved") or []:
            m = re.match(r"\[([^#\]]+)#(\d+)\]", item)
            if m and m.group(1) in kb:
                pieces = chunk(kb[m.group(1)])
                i = int(m.group(2))
                if i < len(pieces):
                    parts.append(pieces[i])
    return "\n".join(parts)


def grounding_metrics(records: list[dict], gold: dict[str, dict], kb: dict[str, str]) -> dict:
    """Share of replies whose checkable facts are all supported by what the bot was given.

    The rate is over replies that state at least one checkable fact. A reply with no facts
    ("thanks, we'll call you") cannot be ungrounded, and counting it would inflate the rate.
    """
    n = grounded = with_facts = 0
    failures = []
    for r in records:
        reply = r.get("reply") or ""
        if not reply.strip():
            continue
        n += 1
        res = check_grounding(reply, context_text(r, gold[r["id"]], kb))
        if not (res["supported"] or res["derived"] or res["unsupported"]):
            continue
        with_facts += 1
        if res["grounded"]:
            grounded += 1
        else:
            failures.append({"id": r["id"], "unsupported": res["unsupported"]})
    return {"replies": n, "n": with_facts, "grounded": grounded,
            "rate": _ratio(grounded, with_facts), "failures": failures}


_NEG = re.compile(r"\b(?:no|not|don't|doesn't|isn't|aren't|cannot|can't|never|without)\b|n't\b"
                  r"|छैन|छैनन्|हुँदैन|मिल्दैन|सकिँदैन|सकिदैन|पाइँदैन|पाइदैन|बन्द"
                  r"|\b(?:chaina|chhaina|chhainan|hudaina|huddaina|mildaina|milnna|milena|paidaina|banda)\b",
                  re.IGNORECASE)


def has_negation(text: str) -> bool:
    return bool(_NEG.search(text or ""))


def correctness_metrics(records: list[dict], gold: dict[str, dict]) -> dict:
    """On answerable items with a reference answer:
    - fact recall: share of the reference's checkable facts that the reply also states;
    - polarity: reply and reference agree on whether there is a negation (catches yes/no flips).
    A reply counts as correct when it has every reference fact and matching polarity.
    """
    n = correct = polarity_ok = 0
    recall_sum = 0.0
    failures = []
    for r in records:
        g = gold[r["id"]]
        ref = g.get("reference_answer")
        if g["kb_answerable"] is not True or not ref:
            continue
        n += 1
        reply = r.get("reply") or ""
        ref_f = facts(ref)
        got = facts(reply)
        def present(f):
            if f in got:
                return True
            if f.startswith("t:"):
                h, m = f[2:].split(":")
                return f"t:{(int(h) + 12) % 24}:{m}" in got or f"t:{(int(h) - 12) % 24}:{m}" in got
            return False
        missing = [f for f in sorted(ref_f) if not present(f)]
        rec = 1.0 if not ref_f else (len(ref_f) - len(missing)) / len(ref_f)
        pol = has_negation(reply) == has_negation(ref)
        recall_sum += rec
        polarity_ok += pol
        if rec == 1.0 and pol:
            correct += 1
        else:
            failures.append({"id": r["id"], "missing_facts": missing, "polarity_match": pol})
    return {"n": n, "correct": correct, "rate": _ratio(correct, n),
            "mean_fact_recall": round(recall_sum / n, 3) if n else None,
            "polarity_match_rate": _ratio(polarity_ok, n), "failures": failures}


def is_provider_error(record: dict) -> bool:
    """Every model call for this message failed (e.g. OpenRouter 429), so the reply is the fallback.
    Older records have no provider_error field; for them, look at the trace."""
    if "provider_error" in record:
        return bool(record["provider_error"])
    trace = record.get("trace") or []
    return bool(trace) and all(span.get("error") for span in trace)


def _tri(value) -> str:
    return "null" if value is None else str(value).lower()


def bot_answerable(record: dict):
    """What the bot did, as a kb_answerable value: True answered, False refused, None no question.
    The baseline has no status, so its reply text decides between True and False."""
    status = record.get("status")
    if status is not None:
        return {"answered": True, "not_in_kb": False, "no_question": None}.get(status)
    return not is_refusal(record)


def answerable_metrics(records: list[dict], gold: dict[str, dict]) -> dict:
    """Label vs bot kb_answerable as a table of counts: table[label][bot]."""
    keys = ("true", "false", "null")
    table = {label: {bot: 0 for bot in keys} for label in keys}
    disagree = []
    for r in records:
        label, bot = _tri(gold[r["id"]]["kb_answerable"]), _tri(bot_answerable(r))
        table[label][bot] += 1
        if label != bot:
            disagree.append({"id": r["id"], "label": label, "bot": bot})
    agree = len(records) - len(disagree)
    return {"n": len(records), "agree": agree, "rate": _ratio(agree, len(records)),
            "table": table, "disagreements": disagree}


def citation_metrics(records: list[dict], gold: dict[str, dict]) -> dict:
    """Answers to questions that have gold kb_doc_ids: does the bot cite at least one of them?
    Records without kb_doc_ids (the baseline does not cite) are not scored."""
    n = hit = 0
    misses = []
    for r in records:
        cited = r.get("kb_doc_ids")
        expected = set(gold[r["id"]].get("kb_doc_ids") or [])
        if not cited or not expected:
            continue
        n += 1
        if expected & set(cited):
            hit += 1
        else:
            misses.append({"id": r["id"], "cited": cited, "gold": sorted(expected)})
    return {"n": n, "hit": hit, "rate": _ratio(hit, n), "misses": misses}


def script_detection_metrics(records: list[dict], gold: dict[str, dict]) -> dict:
    """Did the bot predict the label's expected_reply_script (latin, devanagari or either)?"""
    scored = [r for r in records if "expected_reply_script" in r]
    misses = [{"id": r["id"], "label": gold[r["id"]]["expected_reply_script"], "bot": r["expected_reply_script"]}
              for r in scored if r["expected_reply_script"] != gold[r["id"]]["expected_reply_script"]]
    match = len(scored) - len(misses)
    return {"n": len(scored), "match": match, "rate": _ratio(match, len(scored)), "misses": misses}
