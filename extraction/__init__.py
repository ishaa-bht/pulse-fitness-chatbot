"""Lead extraction without a model: phone, name and preferred branch."""

from __future__ import annotations

from extraction.branch import extract_branch
from extraction.name import extract_name
from extraction.phone import extract_phone


def extract_leads(message: str, history: list[dict], business_numbers: list[str]) -> dict:
    return {
        "name": extract_name(message),
        "phone": extract_phone(message, history, business_numbers),
        "preferred_branch": extract_branch(message),
    }
