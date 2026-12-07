from __future__ import annotations

import argparse
import time

from openai import OpenAI

from src.config import OPENROUTER_BASE_URL, Settings, settings
from src.tracing import Span, price_cost


class LLM:
    def __init__(self, cfg: Settings | None = None) -> None:
        self.cfg = cfg or settings()
        # max_retries=0: the SDK would otherwise retry silently, hiding extra requests
        # (and latency) from the trace. Fallback is handled here instead, visibly.
        self._client = OpenAI(api_key=self.cfg.api_key, base_url=OPENROUTER_BASE_URL,
                              timeout=self.cfg.timeout_s, max_retries=0)

    def complete(self, messages: list[dict], step: str, *, max_tokens: int = 400,
                 temperature: float = 0.0, json_mode: bool = False) -> tuple[str, list[Span]]:
        """Returns (text, spans). Tries the primary model, then the fallback once."""
        spans: list[Span] = []
        models = [("primary", self.cfg.primary_model)]
        if self.cfg.fallback_model and self.cfg.fallback_model != self.cfg.primary_model:
            models.append(("fallback", self.cfg.fallback_model))

        last_error = None
        for attempt, model in models:
            span = Span(step=step, model=model, attempt=attempt,
                        prompt_chars=sum(len(m["content"]) for m in messages))
            kwargs = dict(model=model, messages=messages, max_tokens=max_tokens, temperature=temperature,
                          extra_body={"usage": {"include": True}})
            if json_mode:
                kwargs["response_format"] = {"type": "json_object"}
            t0 = time.perf_counter()
            try:
                resp = self._client.chat.completions.create(**kwargs)
            except Exception as e:  # network, 4xx/5xx, timeout: try the next model
                span.latency_s = round(time.perf_counter() - t0, 3)
                span.error = f"{type(e).__name__}: {str(e)[:200]}"
                spans.append(span)
                last_error = e
                continue
            span.latency_s = round(time.perf_counter() - t0, 3)
            fill_usage(span, resp)
            text = (resp.choices[0].message.content or "").strip() if resp.choices else ""
            span.output = text
            spans.append(span)
            if text:
                return text, spans
            span.error = "empty response"
            last_error = RuntimeError("empty response")
        raise LLMError(f"all models failed for step '{step}': {last_error}", spans)


class LLMError(RuntimeError):
    def __init__(self, msg: str, spans: list[Span]) -> None:
        super().__init__(msg)
        self.spans = spans


def fill_usage(span: Span, resp) -> None:
    span.model = resp.model or span.model
    span.upstream = getattr(resp, "provider", None)
    u = resp.usage
    if u is None:
        return
    span.input_tokens = u.prompt_tokens or 0
    span.output_tokens = u.completion_tokens or 0
    details = getattr(u, "completion_tokens_details", None)
    span.reasoning_tokens = (getattr(details, "reasoning_tokens", 0) or 0) if details else 0
    cost = getattr(u, "cost", None)
    if cost is not None:
        span.cost_usd, span.cost_source = float(cost), "provider"
    else:
        span.cost_usd = price_cost(span.model, span.input_tokens, span.output_tokens)
        span.cost_source = "price_table" if span.cost_usd is not None else "none"


def main() -> None:
    ap = argparse.ArgumentParser(description="OpenRouter client check")
    ap.add_argument("--ping", action="store_true", help="one tiny call to check key and model")
    args = ap.parse_args()
    if not args.ping:
        ap.print_help()
        return
    llm = LLM()
    print(f"primary  {llm.cfg.primary_model}\nfallback {llm.cfg.fallback_model}")
    text, spans = llm.complete([{"role": "user", "content": "Reply with the single word: OK"}],
                               step="ping", max_tokens=20)
    for s in spans:
        print(f"{s.attempt:8s} {s.model}  via {s.upstream}  in {s.input_tokens} out {s.output_tokens} "
              f"(reasoning {s.reasoning_tokens})  ${s.cost_usd} ({s.cost_source})  {s.latency_s}s  error={s.error}")
    print(f"reply: {text!r}")


if __name__ == "__main__":
    main()
