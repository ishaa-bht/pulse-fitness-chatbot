"""Lead extraction without a model: phone, name and preferred branch."""

from __future__ import annotations

from extraction.branch import extract_branch
from extraction.name import extract_name
from extraction.phone import extract_phone


LEAD_FIELDS = ("name", "phone", "preferred_branch")


def extract_leads(message: str, history: list[dict], business_numbers: list[str]) -> dict:
    return {
        "name": extract_name(message),
        "phone": extract_phone(message, history, business_numbers),
        "preferred_branch": extract_branch(message),
    }


def merge_leads(saved: dict | None, new: dict) -> dict:
    """Keep what the customer told us earlier; a later message only fills in or updates fields."""
    saved = saved or {}
    return {key: new.get(key) or saved.get(key) for key in LEAD_FIELDS}
