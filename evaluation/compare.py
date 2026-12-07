"""Before/after table from the saved metrics of two runs, written to results/comparison.md.

    python -m evaluation.compare                                   baseline_mock vs engine
    python -m evaluation.compare --before baseline --after engine  once a real baseline run exists

No model calls: it only reads results/<name>_metrics.json files written by evaluation.eval.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from retrieval.bm25 import load_index

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"


def load(name: str) -> dict:
    return json.loads((RESULTS / f"{name}_metrics.json").read_text(encoding="utf-8"))


def frac(a, b) -> str:
    return f"{a}/{b} ({a / b:.0%})" if b else "-"


def rows(m: dict, mock: bool) -> dict[str, str]:
    c, q = m["cost_latency"], m["quality"]
    lead = q["lead"]
    real = (lambda text: "placeholder (mock)") if mock else (lambda text: text)
    return {
        "Model calls per message": f"{c['calls']['per_message']} ({c['calls']['total']} total)",
        "Tokens per message": f"{c['tokens']['per_message']:,.0f}" + (" (estimated)" if mock else ""),
        "Cost per message": f"${c['cost_usd']['per_message']:.5f}" + (" (list price estimate)" if mock else " (billed)"),
        "Latency mean / p95": real(f"{c['latency_s']['mean']}s / {c['latency_s']['p95']}s"),
        "Search: right doc found": frac(q["retrieval"]["any_hit"], q["retrieval"]["n"]),
        "Lead precision (name, phone, branch)": real(", ".join(
            "-" if lead[f]["precision"] is None else f"{lead[f]['precision']:.2f}"
            for f in ("name", "phone", "preferred_branch"))),
        "Lead recall (name, phone, branch)": real(", ".join(
            f"{lead[f]['tp']}/{lead[f]['tp'] + lead[f]['fn']}" for f in ("name", "phone", "preferred_branch"))),
        "Reply in the expected script": real(frac(q["script"]["match"], q["script"]["n"])),
        "Correct refusal": real(frac(q["refusal"]["correct_refusal"]["refused"], q["refusal"]["correct_refusal"]["n"])),
        "Refused an answerable question": real(frac(q["refusal"]["over_refusal_answerable"]["refused"],
                                                    q["refusal"]["over_refusal_answerable"]["n"])),
        "Grounded (replies with checkable facts)": real(frac(q["grounding"]["grounded"], q["grounding"]["n"])),
    }


def by_step(m: dict) -> str:
    lines = ["| Step | Calls | Input tokens | Output tokens | Cost |", "|---|---|---|---|---|"]
    for step, d in m["cost_latency"]["by_step"].items():
        lines.append(f"| {step} | {d['calls']} | {d['input_tokens']:,} | {d['output_tokens']:,} | ${d['cost_usd']:.4f} |")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description="Write results/comparison.md from two saved runs")
    ap.add_argument("--before", default="baseline_mock")
    ap.add_argument("--after", default="engine")
    args = ap.parse_args()

    before, after = load(args.before), load(args.after)
    mock = before["run"].get("mode") == "mock"
    b, a = rows(before, mock), rows(after, False)

    start = time.perf_counter()
    index = load_index()
    build_s = time.perf_counter() - start

    lines = [
        f"# Before / after: {args.before} vs {args.after}",
        "",
        f"Labels: {after['labels']}. Before: git {before['run'].get('git', '?')}, "
        f"{before['run'].get('time_utc', '?')}. After: git {after['run'].get('git', '?')}, model "
        f"{after['run'].get('model', '?')}, {after['run'].get('time_utc', '?')}.",
        "",
    ]
    if mock:
        lines += ["The before run is the baseline in mock mode: no model is called, so its replies and lead "
                  "fields are placeholders. Only its call count, token estimate and search are real. Its cost "
                  f"is estimated at {before['run'].get('mock_priced_as')} list prices.", ""]
    lines += ["| | Before | After |", "|---|---|---|"]
    lines += [f"| {k} | {b[k]} | {a[k]} |" for k in b]
    lines += ["", f"## Calls per step: {args.before}", "", by_step(before),
              "", f"## Calls per step: {args.after}", "", by_step(after),
              "", "## One-off work (outside the per-message budget)", "",
              f"Search index: {len(index.chunks)} chunks from kb/, built in {build_s:.3f}s with 0 model calls. "
              "It is rebuilt at start-up, so it only needs re-running when the KB changes.", ""]

    out = RESULTS / "comparison.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    print(f"Wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
