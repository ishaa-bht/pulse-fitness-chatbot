"""Fallback and usage accounting, with a fake client (no network)."""
from types import SimpleNamespace

import pytest

from src.config import Settings
from src.llm import LLM, LLMError

CFG = Settings(api_key="test", primary_model="p/primary", fallback_model="f/fallback",
               baseline_model="openai/gpt-4o", timeout_s=5)


def response(text, model, cost=0.0001):
    usage = SimpleNamespace(prompt_tokens=10, completion_tokens=3, cost=cost,
                            completion_tokens_details=SimpleNamespace(reasoning_tokens=0))
    return SimpleNamespace(model=model, provider="X", usage=usage,
                           choices=[SimpleNamespace(message=SimpleNamespace(content=text))])


class FakeCompletions:
    def __init__(self, behaviour):
        self.behaviour, self.calls = behaviour, []

    def create(self, **kw):
        self.calls.append(kw)
        out = self.behaviour[kw["model"]]
        if isinstance(out, Exception):
            raise out
        return response(out, kw["model"])


def make_llm(behaviour):
    llm = LLM(CFG)
    fake = FakeCompletions(behaviour)
    llm._client = SimpleNamespace(chat=SimpleNamespace(completions=fake))
    return llm, fake


def test_primary_ok_makes_one_call():
    llm, fake = make_llm({"p/primary": "hi"})
    text, spans = llm.complete([{"role": "user", "content": "x"}], step="reply")
    assert text == "hi" and len(spans) == 1 and len(fake.calls) == 1
    s = spans[0]
    assert (s.attempt, s.input_tokens, s.output_tokens, s.cost_source) == ("primary", 10, 3, "provider")


def test_primary_error_falls_back_and_both_calls_are_traced():
    llm, fake = make_llm({"p/primary": TimeoutError("slow"), "f/fallback": "hi"})
    text, spans = llm.complete([{"role": "user", "content": "x"}], step="reply")
    assert text == "hi"
    assert [s.attempt for s in spans] == ["primary", "fallback"]
    assert spans[0].error.startswith("TimeoutError")


def test_empty_primary_falls_back():
    llm, _ = make_llm({"p/primary": "", "f/fallback": "hi"})
    text, spans = llm.complete([{"role": "user", "content": "x"}], step="reply")
    assert text == "hi" and spans[0].error == "empty response"


def test_all_fail_raises_with_spans():
    llm, _ = make_llm({"p/primary": RuntimeError("a"), "f/fallback": RuntimeError("b")})
    with pytest.raises(LLMError) as e:
        llm.complete([{"role": "user", "content": "x"}], step="reply")
    assert len(e.value.spans) == 2


def test_request_settings():
    llm, fake = make_llm({"p/primary": "{}"})
    llm.complete([{"role": "user", "content": "x"}], step="reply", json_mode=True, max_tokens=50)
    kw = fake.calls[0]
    assert kw["temperature"] == 0.0 and kw["max_tokens"] == 50      # deterministic, output capped
    assert kw["response_format"] == {"type": "json_object"}
    assert kw["extra_body"] == {"usage": {"include": True}}           # billed cost in the response
