from __future__ import annotations

import math
import statistics
from dataclasses import asdict, dataclass, field

# USD per 1M tokens (input, output), from OpenRouter's /api/v1/models on 2026-12-07.
# Used only when the response carries no billed cost (mock runs). Real runs use the cost
# OpenRouter reports per request.
PRICES = {
    "openai/gpt-4o": (2.50, 10.00),
    "openai/gpt-4o-mini": (0.15, 0.60),
    "deepseek/deepseek-v4.1-flash-1017": (0.02, 0.20),
    "deepseek/deepseek-v4.1-flash": (0.0503, 0.48),
}


def price_cost(model: str, input_tokens: int, output_tokens: int) -> float | None:
    p = PRICES.get(model)
    if p is None:
        return None
    return (input_tokens * p[0] + output_tokens * p[1]) / 1_000_000


@dataclass
class Span:
    step: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float | None = None
    cost_source: str = "none"          # provider | price_table | none
    latency_s: float = 0.0
    upstream: str | None = None        # which provider OpenRouter routed to
    prompt_chars: int = 0
    output: str = ""
    reasoning_tokens: int = 0          # hidden "thinking" tokens, billed as output
    attempt: str = "primary"           # primary | fallback
    error: str | None = None           # set when the call failed (it may still be billed)


@dataclass
class Trace:
    spans: list[Span] = field(default_factory=list)

    def as_list(self) -> list[dict]:
        return [asdict(s) for s in self.spans]


def p95(values: list[float]) -> float:
    """Nearest-rank 95th percentile."""
    if not values:
        return 0.0
    v = sorted(values)
    return v[max(0, math.ceil(0.95 * len(v)) - 1)]


def summarise(records: list[dict]) -> dict:
    """Run-level numbers from per-message records that each carry `trace` and `latency_s`."""
    n = len(records)
    spans = [s for r in records for s in r["trace"]]
    calls = [len(r["trace"]) for r in records]
    lat = [r["latency_s"] for r in records]

    by_step: dict[str, dict] = {}
    for s in spans:
        d = by_step.setdefault(s["step"], {"calls": 0, "input_tokens": 0, "output_tokens": 0,
                                           "cost_usd": 0.0, "latencies": []})
        d["calls"] += 1
        d["input_tokens"] += s["input_tokens"]
        d["output_tokens"] += s["output_tokens"]
        d["cost_usd"] += s["cost_usd"] or 0.0
        d["latencies"].append(s["latency_s"])
    for d in by_step.values():
        lats = d.pop("latencies")
        d["cost_usd"] = round(d["cost_usd"], 6)
        d["latency_mean_s"] = round(statistics.mean(lats), 3)
        d["latency_p95_s"] = round(p95(lats), 3)

    total_in = sum(s["input_tokens"] for s in spans)
    total_out = sum(s["output_tokens"] for s in spans)
    total_cost = sum(s["cost_usd"] or 0.0 for s in spans)
    sources = sorted({s["cost_source"] for s in spans})

    return {
        "messages": n,
        "calls": {
            "total": sum(calls),
            "per_message": round(sum(calls) / n, 2) if n else 0,
            "distribution": {str(k): calls.count(k) for k in sorted(set(calls))},
        },
        "tokens": {
            "input": total_in,
            "output": total_out,
            "per_message": round((total_in + total_out) / n, 1) if n else 0,
        },
        "cost_usd": {
            "total": round(total_cost, 6),
            "per_message": round(total_cost / n, 6) if n else 0,
            "source": sources,
        },
        "latency_s": {
            "mean": round(statistics.mean(lat), 3) if lat else 0,
            "p95": round(p95(lat), 3),
        },
        "by_step": by_step,
    }
