"""Run baseline.py with per-call tracing, without changing baseline.py.

Every provider call the baseline makes is recorded as a span: which step it was,
input/output tokens, cost, latency and the raw output. The baseline's own pipeline
(handle_message) runs as-is.

Usage:
    python -m evaluation.baseline_runner --mock            # no key, writes results/baseline_mock_*
    python -m evaluation.baseline_runner --limit 5         # real, first 5 messages

Usually called through the eval runner: python -m evaluation.eval --system baseline --live
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import baseline
from src.config import use_openrouter_for_baseline
from src.llm import fill_usage
from src.tracing import Span, Trace, price_cost

ROOT = Path(__file__).resolve().parent.parent

# Each baseline prompt template starts with fixed text. Match on that (up to the first
# placeholder) to name the step.
def _prefix(template: str) -> str:
    return template.split("\n", 1)[0].split("%", 1)[0]


STEP_BY_PREFIX = [
    (_prefix(baseline.EXTRACT_PROMPT), "extract_fields"),
    (_prefix(baseline.LANGUAGE_PROMPT), "detect_language"),
    (_prefix(baseline.REPLY_PROMPT), "reply"),
    (_prefix(baseline.SHORTEN_PROMPT), "shorten"),
    (_prefix(baseline.TRANSLATE_PROMPT), "translate"),
]


def step_of(prompt: str) -> str:
    for prefix, name in STEP_BY_PREFIX:
        if prompt.startswith(prefix):
            return name
    return "unknown"


def instrument(provider: baseline.Provider, trace_holder: dict, price_model: str) -> None:
    """Wrap Provider.complete (step, latency, output) and the SDK call (tokens, cost)."""
    original_complete = provider.complete

    def traced_complete(prompt, usage, temperature=0.7):
        span = Span(step=step_of(prompt), model=provider.model, prompt_chars=len(prompt))
        trace_holder["current"] = span
        t0 = time.perf_counter()
        out = original_complete(prompt, usage, temperature)
        span.latency_s = round(time.perf_counter() - t0, 3)
        span.output = out
        if provider.mock:
            # Same estimate baseline.py itself uses: chars/4 in, flat 40 out.
            span.input_tokens = baseline._approx_tokens(prompt)
            span.output_tokens = 40
            span.model = f"mock (priced as {price_model})"
            span.cost_usd = price_cost(price_model, span.input_tokens, span.output_tokens)
            span.cost_source = "price_table"
        trace_holder["trace"].spans.append(span)
        return out

    provider.complete = traced_complete
    if provider.mock:
        return

    if provider.name == "openai":
        original_create = provider._client.chat.completions.create
        on_openrouter = "openrouter.ai" in str(provider._client.base_url)

        def traced_create(*args, **kwargs):
            if on_openrouter:
                # Ask OpenRouter to include the billed cost in the response.
                kwargs.setdefault("extra_body", {})["usage"] = {"include": True}
            resp = original_create(*args, **kwargs)
            fill_usage(trace_holder["current"], resp)
            return resp

        provider._client.chat.completions.create = traced_create
    else:
        original_create = provider._client.messages.create

        def traced_create(*args, **kwargs):
            resp = original_create(*args, **kwargs)
            span = trace_holder["current"]
            span.input_tokens = resp.usage.input_tokens
            span.output_tokens = resp.usage.output_tokens
            span.cost_usd = price_cost(provider.model, span.input_tokens, span.output_tokens)
            span.cost_source = "price_table" if span.cost_usd is not None else "none"
            return resp

        provider._client.messages.create = traced_create


def git_rev() -> str:
    try:
        rev = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
        dirty = subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True).strip()
        return rev + ("-dirty" if dirty else "")
    except Exception:
        return "unknown"


def generate(mock: bool, limit: int = 0, out_dir: str = "results", price_as: str = "openai/gpt-4o") -> Path:
    """Run the baseline over the eval set. Writes <prefix>_outputs.jsonl and <prefix>_run.json."""
    if not mock:
        use_openrouter_for_baseline()   # same OPENROUTER_API_KEY; model = BASELINE_MODEL

    provider = baseline.Provider(mock=mock)
    holder: dict = {"trace": None, "current": None}
    instrument(provider, holder, price_as)

    kb = baseline.load_kb()
    convs = [json.loads(l) for l in (ROOT / "conversations.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    if limit:
        convs = convs[:limit]

    prefix = "baseline_mock" if mock else "baseline"
    out = ROOT / out_dir
    out.mkdir(parents=True, exist_ok=True)
    outputs_path = out / f"{prefix}_outputs.jsonl"

    records = []
    with outputs_path.open("w", encoding="utf-8", newline="\n") as fh:
        for i, conv in enumerate(convs, 1):
            holder["trace"] = Trace()
            conversation = baseline.Conversation(history=list(conv.get("history") or []))
            result = baseline.handle_message(provider, kb, conversation, conv["message"])
            record = {"id": conv["id"], **result, "trace": holder["trace"].as_list()}
            records.append(record)
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
            steps = ",".join(s.step for s in holder["trace"].spans)
            print(f"[{i}/{len(convs)}] {conv['id']}  calls={len(holder['trace'].spans)}  {steps}  {result['latency_s']}s")

    run = {
        "system": "baseline",
        "mode": "mock" if mock else "real",
        "provider": provider.name,
        "model": provider.model,
        "base_url": os.environ.get("OPENAI_BASE_URL") if provider.name == "openai" else None,
        "mock_priced_as": price_as if mock else None,
        "limit": limit or None,
        "git": git_rev(),
        "time_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "python": platform.python_version(),
        # Our per-call token counts must add up to the baseline's own lump sum per message.
        "check_tokens_match_baseline": all(
            sum(s["input_tokens"] + s["output_tokens"] for s in r["trace"]) == r["total_tokens"] for r in records),
    }
    (out / f"{prefix}_run.json").write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
    return outputs_path


def main() -> None:
    ap = argparse.ArgumentParser(description="Run baseline.py with per-call tracing")
    ap.add_argument("--mock", action="store_true", help="no API calls; tokens estimated")
    ap.add_argument("--limit", type=int, default=0, help="only the first N messages")
    ap.add_argument("--out-dir", default="results")
    ap.add_argument("--price-as", default="openai/gpt-4o",
                    help="model whose list price is used to estimate mock cost")
    args = ap.parse_args()
    path = generate(args.mock, args.limit, args.out_dir, args.price_as)
    print(f"\nWrote {path.relative_to(ROOT)}. Score it with: python -m evaluation.eval --system "
          f"{'baseline_mock' if args.mock else 'baseline'}")


if __name__ == "__main__":
    main()
