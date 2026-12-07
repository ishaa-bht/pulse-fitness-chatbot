"""Checks on a model reply before it goes to the customer.

- The reply must be valid JSON with a non-empty reply.
- Every number in the reply (prices, times, percentages) must appear in the chunks the model
  was given or in the customer's message. A total is allowed if it adds or subtracts two
  numbers that both appear in the reply and in the chunks ("8,500 + 500 = 9,000").
  Times may differ by 12 hours (the KB mixes 19:00 and "beluka 7").
- Script and length are checked and reported, but do not block the reply.
"""

from __future__ import annotations

import json
import re

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
DEVANAGARI_LETTER = re.compile(r"[ऀ-ॿ]")
LATIN_LETTER = re.compile(r"[A-Za-z]")
MAX_REPLY_CHARS = 300


def parse_reply(text: str) -> dict | None:
    """The model's JSON answer, or None if it is not usable."""
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict) or not str(data.get("reply", "")).strip():
        return None
    if data.get("status") not in ("answered", "not_in_kb"):
        data["status"] = "answered"
    if not isinstance(data.get("citations"), list):
        data["citations"] = []
    return data


def numbers_in(text: str) -> set[float]:
    found = set()
    for raw in NUMBER.findall(text.translate(DEVANAGARI_DIGITS)):
        try:
            found.add(float(raw.replace(",", "")))
        except ValueError:
            continue
    return found


def unsupported_numbers(reply: str, context: str) -> list[float]:
    in_reply = numbers_in(reply)
    in_context = numbers_in(context)
    stated = in_reply & in_context
    computed = {a + b for a in stated for b in stated} | {abs(a - b) for a in stated for b in stated}
    missing = []
    for n in sorted(in_reply):
        if n in in_context or n in computed:
            continue
        if n <= 12 and (n + 12 in in_context or n - 12 in in_context):
            continue
        missing.append(n)
    return missing


def script_of(text: str) -> str:
    devanagari = len(DEVANAGARI_LETTER.findall(text))
    latin = len(LATIN_LETTER.findall(text))
    return "devanagari" if devanagari > latin else "latin"


def check(reply: str, context: str, expected_script: str) -> dict:
    missing = unsupported_numbers(reply, context)
    return {
        "unsupported_numbers": missing,
        "grounded": not missing,
        "script_ok": expected_script == "either" or script_of(reply) == expected_script,
        "length_ok": len(reply) <= MAX_REPLY_CHARS,
    }
