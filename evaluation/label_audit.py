"""Check the eval labels against the KB, the business rules and each other.

Every rule runs over every item, so this works the same on 60 items or 60,000. It only
flags; deciding that a label is wrong is a human call, recorded in label_corrections.json.

    python -m evaluation.label_audit          # prints findings, writes results/label_audit.json
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from evaluation.metrics import _BRANCH_RX, _DEVA_DIGITS, check_grounding, facts, norm_name, norm_phone, script_of

ROOT = Path(__file__).resolve().parent.parent

MOBILE = re.compile(r"^9[78]\d{8}$")
LANDLINE = re.compile(r"^01\d{7}$")
SCRIPT_FOR_LANG = {"en": "latin", "ne_latin": "latin", "ne_deva": "devanagari", "mixed": "either"}


def load():
    gold = [json.loads(l) for l in (ROOT / "conversations.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    kb = {p.name: p.read_text(encoding="utf-8") for p in sorted((ROOT / "kb").glob("*.md"))}
    profile = json.loads((ROOT / "business_profile.json").read_text(encoding="utf-8"))
    return gold, kb, profile


def audit(gold: list[dict], kb: dict[str, str], profile: dict) -> list[dict]:
    business = {norm_phone(n) for n in profile["business_contact_numbers"]}
    branches = {v.casefold() for f in profile["lead_fields"] if f["key"] == "preferred_branch"
                for v in f["allowed_values"]}
    whole_kb = "\n".join(kb.values())
    findings = []

    def flag(item, rule, detail, severity="error"):
        findings.append({"id": item["id"], "rule": rule, "severity": severity, "detail": detail})

    for g in gold:
        lf = g["expected_lead_fields"]
        msg = g["message"]
        answerable = g["kb_answerable"]
        tags = set(g.get("tags") or [])
        ref = g.get("reference_answer")
        docs = g.get("kb_doc_ids") or []

        phone = norm_phone(lf.get("phone"))
        if phone:
            if not (MOBILE.match(phone) or LANDLINE.match(phone)):
                flag(g, "phone-format", f"'{lf['phone']}' is not a Nepali mobile (97/98 + 8 digits) "
                                        f"or Kathmandu landline (01 + 7 digits)")
            if phone in business:
                flag(g, "phone-is-business", f"'{lf['phone']}' is the business's own number")
        else:
            for raw in re.findall(r"[\d०-९][\d०-९\s\-]{8,}[\d०-९]", msg):
                n = norm_phone(raw)
                if n and (MOBILE.match(n) or LANDLINE.match(n)) and n not in business:
                    flag(g, "phone-unlabelled", f"message has valid number '{raw.strip()}' but phone is null", "check")

        branch = lf.get("preferred_branch")
        named = {c for c, rx in _BRANCH_RX.items() if rx.search(msg.casefold())}
        if branch and branch.casefold() not in branches:
            flag(g, "branch-enum", f"'{branch}' is not one of {sorted(branches)}")
        if branch and branch.casefold() not in named:
            flag(g, "branch-not-in-message", f"labelled '{branch}' but the message names {sorted(named) or 'no branch'}", "check")
        if not branch and named:
            flag(g, "branch-unlabelled", f"message names {sorted(named)} but preferred_branch is null", "check")

        name = norm_name(lf.get("name"))
        if name and name not in norm_name(msg):
            flag(g, "name-not-in-message", f"'{lf['name']}' does not appear in the message")

        if answerable is True and tags & {"account-specific", "kb-gap"}:
            flag(g, "answerable-vs-tags", f"kb_answerable=true but tagged {sorted(tags & {'account-specific', 'kb-gap'})}; "
                                          f"a static KB cannot answer account- or gap-type questions")
        if answerable is not None and "no-question" in tags:
            flag(g, "answerable-vs-tags", f"tagged no-question but kb_answerable={answerable}")

        if ref and not docs:
            flag(g, "reference-without-docs", "has a reference answer but no kb_doc_ids, so it cannot come from the KB")
        if answerable is True and not ref:
            flag(g, "missing-reference", "answerable but reference_answer is empty")
        if answerable is not True and (ref or docs):
            flag(g, "unexpected-reference", f"kb_answerable={answerable} but has a reference answer or doc ids")
        for d in docs:
            if d not in kb:
                flag(g, "doc-missing", f"kb_doc_ids names '{d}', which is not in kb/")

        if answerable is True and ref:
            cited = "\n".join(kb.get(d, "") for d in docs) + "\n" + msg
            res = check_grounding(ref, cited)
            if res["derived"]:
                flag(g, "reference-derived-number", f"reference states {res['derived']}, which is not in the cited docs "
                                                    f"but is a sum or difference of other numbers in them", "check")
            if res["unsupported"]:
                in_kb = check_grounding(ref, whole_kb + "\n" + msg)
                if in_kb["unsupported"]:
                    flag(g, "reference-not-in-kb", f"reference states {in_kb['unsupported']}, found nowhere in the KB")
                else:
                    where = sorted({d for d, t in kb.items() for f in res["unsupported"] if f in facts(t)})
                    flag(g, "reference-docs-incomplete",
                         f"reference states {res['unsupported']}, which is in {where}, not in kb_doc_ids {docs}")

        want = SCRIPT_FOR_LANG.get(g["lang_mode"])
        if want and want != "either" and g["expected_reply_script"] not in (want, "either"):
            flag(g, "script-vs-lang", f"lang_mode={g['lang_mode']} but expected_reply_script={g['expected_reply_script']}")
        if ref and g["expected_reply_script"] != "either" and script_of(ref) != g["expected_reply_script"]:
            flag(g, "reference-script", f"reference is {script_of(ref)} but expected_reply_script={g['expected_reply_script']}")

    return findings


def main() -> None:
    gold, kb, profile = load()
    findings = audit(gold, kb, profile)
    out = ROOT / "results" / "label_audit.json"
    out.write_text(json.dumps(findings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    errors = [f for f in findings if f["severity"] == "error"]
    checks = [f for f in findings if f["severity"] == "check"]
    print(f"{len(gold)} items, {len(errors)} rule violations, {len(checks)} to check by hand\n")
    for title, group in (("Rule violations", errors), ("Check by hand", checks)):
        print(title)
        for f in group:
            print(f"  {f['id']}  {f['rule']:26s} {f['detail']}")
        print()
    print(f"Wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
