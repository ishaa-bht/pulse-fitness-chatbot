"""The eval harness. One command scores a system's saved outputs; --live generates them first.

    python -m evaluation.eval --system baseline_mock --live     # no key: run mock baseline, then score
    python -m evaluation.eval --system baseline                 # score saved real baseline outputs (no calls)
    python -m evaluation.eval --system baseline --live          # real baseline run (costs credit), then score
    python -m evaluation.eval --system baseline --labels corrected
    python -m evaluation.eval --system engine --live --ids c001-c005   # a few messages, own files

Reads  results/<name>_outputs.jsonl (+ <name>_run.json if present)
Writes results/<name>_metrics.json            (or <name>_metrics_corrected.json)
<name> is the system, plus the ids or limit for a partial engine run (engine_c001-c005).

Messages where every model call failed (provider errors) count toward cost and latency, but are
left out of reply quality, and are listed so they can be re-run.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from evaluation import metrics as M
from src.tracing import summarise

ROOT = Path(__file__).resolve().parent.parent
CORRECTIONS = ROOT / "evaluation" / "label_corrections.json"


def load_gold(labels: str) -> dict[str, dict]:
    gold = {g["id"]: g for g in map(json.loads, (ROOT / "conversations.jsonl").read_text(encoding="utf-8").splitlines())}
    if labels == "corrected":
        if not CORRECTIONS.exists():
            sys.exit(f"--labels corrected needs {CORRECTIONS.relative_to(ROOT)} (written by the label audit)")
        for cid, fix in json.loads(CORRECTIONS.read_text(encoding="utf-8")).items():
            if fix.get("status") != "approved":
                continue
            for key, value in fix.get("set", {}).items():
                if key == "expected_lead_fields":
                    gold[cid][key] = {**gold[cid][key], **value}
                else:
                    gold[cid][key] = value
    return gold


def score(records: list[dict], gold: dict[str, dict], kb: dict[str, str]) -> dict:
    """Leads, search and language detection run before the model, so they use every record.
    Reply quality leaves out provider errors."""
    replied = [r for r in records if not M.is_provider_error(r)]
    return {
        "n": len(records),
        "provider_errors": [r["id"] for r in records if M.is_provider_error(r)],
        "lead": M.lead_metrics(records, gold),
        "retrieval": M.retrieval_metrics(records, gold),
        "script_detection": M.script_detection_metrics(records, gold),
        "script": M.script_metrics(replied, gold),
        "answerable": M.answerable_metrics(replied, gold),
        "refusal": M.refusal_metrics(replied, gold),
        "citations": M.citation_metrics(replied, gold),
        "grounding": M.grounding_metrics(replied, gold, kb),
        "correctness": M.correctness_metrics(replied, gold),
    }


def compact(s: dict) -> dict:
    """The few numbers worth a column in the slice table."""
    return {
        "n": s["n"],
        "phone_f1": s["lead"]["phone"]["f1"],
        "branch_f1": s["lead"]["preferred_branch"]["f1"],
        "script": s["script"]["rate"],
        "retrieval": s["retrieval"]["any_hit_rate"],
        "refusal": s["refusal"]["correct_refusal"]["rate"],
        "over_refusal": s["refusal"]["over_refusal_answerable"]["rate"],
        "grounded": s["grounding"]["rate"],
        "correct": s["correctness"]["rate"],
    }


def fmt(v) -> str:
    if v is None:
        return "  -  "
    if isinstance(v, float):
        return f"{v:5.2f}"
    return f"{v:5}"


def print_report(system: str, labels: str, run: dict, cost: dict, s: dict, by_slice: dict) -> None:
    print(f"\n=== {system}  ({run.get('mode', '?')}, model {run.get('model', '?')}, labels {labels}) ===")
    if run.get("mode") == "mock":
        print("MOCK RUN: replies are placeholders. Only calls, tokens and retrieval mean anything.")

    c, t, k, lat = cost["calls"], cost["tokens"], cost["cost_usd"], cost["latency_s"]
    print(f"\ncalls     {c['per_message']} per message ({c['total']} total)  distribution {c['distribution']}")
    print(f"tokens    {t['per_message']} per message (in {t['input']}, out {t['output']})")
    print(f"cost      ${k['per_message']:.5f} per message, ${k['total']:.4f} total  (source: {', '.join(k['source']) or 'none'})")
    print(f"latency   mean {lat['mean']}s  p95 {lat['p95']}s")
    print("by step:")
    for step, d in cost["by_step"].items():
        print(f"  {step:16s} {d['calls']:3d} calls  in {d['input_tokens']:6d}  out {d['output_tokens']:5d}"
              f"  ${d['cost_usd']:.4f}  mean {d['latency_mean_s']}s  p95 {d['latency_p95_s']}s")

    print("\nlead fields         P      R      F1    tp  fp  fn  wrong")
    for f, m in s["lead"].items():
        print(f"  {f:16s} {fmt(m['precision'])}  {fmt(m['recall'])}  {fmt(m['f1'])}  {m['tp']:3d} {m['fp']:3d} {m['fn']:3d}  {m['wrong_value']:3d}")

    r, g, cr, sc, rt = s["refusal"], s["grounding"], s["correctness"], s["script"], s["retrieval"]
    pe, an, ci, sd = s["provider_errors"], s["answerable"], s["citations"], s["script_detection"]
    print(f"\nprovider errors      {len(pe)}/{s['n']}" + (f"  {', '.join(pe)}: left out of reply quality, re-run them"
                                                         if pe else ""))
    print(f"script detected      {sd['match']}/{sd['n']}  ({fmt(sd['rate'])})  bot's expected_reply_script vs label")
    print(f"script match         {sc['match']}/{sc['n']}  ({fmt(sc['rate'])})  reply written in the expected script")
    print(f"kb_answerable        {an['agree']}/{an['n']}  ({fmt(an['rate'])})  label (rows) vs bot (columns):")
    print("                       bot true  false   null")
    for label, row in an["table"].items():
        print(f"    label {label:5s}      {row['true']:6d} {row['false']:6d} {row['null']:6d}")
    print(f"cited a gold doc     {ci['hit']}/{ci['n']}  ({fmt(ci['rate'])})  answers whose kb_doc_ids include a labelled doc")
    print(f"retrieval (any gold) {rt['any_hit']}/{rt['n']}  ({fmt(rt['any_hit_rate'])}),  all gold {rt['all_hit']}/{rt['n']}")
    print(f"correct refusal      {r['correct_refusal']['refused']}/{r['correct_refusal']['n']}  ({fmt(r['correct_refusal']['rate'])})")
    print(f"over-refusal         answerable {r['over_refusal_answerable']['refused']}/{r['over_refusal_answerable']['n']}, "
          f"no-question {r['over_refusal_no_question']['refused']}/{r['over_refusal_no_question']['n']}")
    print(f"grounded             {g['grounded']}/{g['n']}  ({fmt(g['rate'])})  over replies stating checkable facts "
          f"({g['n']} of {g['replies']})")
    print(f"correct vs reference {cr['correct']}/{cr['n']}  ({fmt(cr['rate'])}); fact recall {fmt(cr['mean_fact_recall'])}, "
          f"polarity match {fmt(cr['polarity_match_rate'])}")

    cols = ["n", "phone_f1", "branch_f1", "script", "retrieval", "refusal", "over_refusal", "grounded", "correct"]
    print("\nslice                  " + " ".join(f"{c[:9]:>9s}" for c in cols))
    for name, row in by_slice.items():
        print(f"  {name:20s} " + " ".join(f"{fmt(row[c]):>9s}" for c in cols))
    print("('-' = not applicable in that slice, e.g. no phone labels or no unanswerable items)")


def main() -> None:
    ap = argparse.ArgumentParser(description="Score a system's outputs on the eval set")
    ap.add_argument("--system", required=True, help="baseline | baseline_mock | engine")
    ap.add_argument("--live", action="store_true", help="generate outputs first (real runs cost credit)")
    ap.add_argument("--limit", type=int, default=0, help="with --live: only the first N messages")
    ap.add_argument("--ids", help="engine only: some messages, e.g. c001-c005 or c001,c009; saved as their own run")
    ap.add_argument("--labels", choices=["original", "corrected"], default="original")
    args = ap.parse_args()

    results = ROOT / "results"
    gold = load_gold(args.labels)
    ids, name = None, args.system
    if args.ids:
        if args.system != "engine":
            sys.exit("--ids works with --system engine only")
        from evaluation.engine_runner import parse_ids
        ids = parse_ids(args.ids, list(gold))
        name = f"engine_{args.ids.replace(',', '_')}"
    elif args.system == "engine" and args.limit:
        name = f"engine_first{args.limit}"

    if args.live:
        if args.system in ("baseline", "baseline_mock"):
            from evaluation.baseline_runner import generate
            generate(mock=args.system == "baseline_mock", limit=args.limit)
        elif args.system == "engine":
            from evaluation.engine_runner import generate
            generate(name=name, ids=ids, limit=args.limit)
        else:
            sys.exit(f"--live is not wired for '{args.system}'")

    outputs = results / f"{name}_outputs.jsonl"
    if not outputs.exists():
        sys.exit(f"{outputs.relative_to(ROOT)} not found. Run with --live to generate it.")
    records = [json.loads(l) for l in outputs.read_text(encoding="utf-8").splitlines() if l.strip()]
    run_file = results / f"{name}_run.json"
    run = json.loads(run_file.read_text(encoding="utf-8")) if run_file.exists() else {}

    kb = {p.name: p.read_text(encoding="utf-8") for p in sorted((ROOT / "kb").glob("*.md"))}

    cost = summarise(records)
    overall = score(records, gold, kb)
    by_slice = {"all": compact(overall)}
    by_slice.update({name: compact(score(sub, gold, kb)) for name, sub in M.slices(records, gold).items()})

    report = {"run": run, "labels": args.labels, "cost_latency": cost, "quality": overall, "slices": by_slice}
    suffix = "" if args.labels == "original" else "_corrected"
    out = results / f"{name}_metrics{suffix}.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print_report(name, args.labels, run, cost, overall, by_slice)
    print(f"\nWrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
