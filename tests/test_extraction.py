"""Lead extraction tests. For each field there are two tests:

- from_conversations: every labelled conversation in conversations.jsonl, full message,
  checked against its label (with approved fixes from label_corrections.json applied).
- new_examples: messages that are not in conversations.jsonl.
"""

import json
from pathlib import Path

import pytest

from extraction.branch import extract_branch
from extraction.name import extract_name
from extraction.phone import extract_phone

ROOT = Path(__file__).resolve().parent.parent
BUSINESS_NUMBERS = json.loads((ROOT / "business_profile.json").read_text(encoding="utf-8"))["business_contact_numbers"]


def load_labelled_conversations():
    """Conversations with a labelled name, phone or branch, and their expected fields."""
    conversations = [json.loads(line) for line in (ROOT / "conversations.jsonl").read_text(encoding="utf-8").splitlines()]
    fixes_file = ROOT / "evaluation" / "label_corrections.json"
    fixes = json.loads(fixes_file.read_text(encoding="utf-8")) if fixes_file.exists() else {}
    labelled = []
    for conversation in conversations:
        if not any(conversation["expected_lead_fields"].values()):
            continue
        expected = dict(conversation["expected_lead_fields"])
        fix = fixes.get(conversation["id"], {})
        if fix.get("status") == "approved":
            expected.update(fix["set"].get("expected_lead_fields", {}))
        labelled.append((conversation, expected))
    return labelled


LABELLED = load_labelled_conversations()


def cases_for(field):
    return [pytest.param(conversation, expected[field], id=conversation["id"]) for conversation, expected in LABELLED]


# From the labelled conversations in conversations.jsonl
@pytest.mark.parametrize("conversation,expected", cases_for("phone"))
def test_phone_from_conversations(conversation, expected):
    assert extract_phone(conversation["message"], conversation.get("history") or [], BUSINESS_NUMBERS) == expected


# New examples, not in conversations.jsonl
@pytest.mark.parametrize("message,expected", [
    ("you can reach me at 9841234567", "9841234567"),
    ("my number is 98 41 23 45 67", "9841234567"),
    ("number 98.41.234.567 ma call garnus", "9841234567"),
    ("📞 9841📱234567", "9841234567"),
    ("+977 9812345678", "9812345678"),
    ("+977-9812345678 is my whatsapp", "9812345678"),
    ("nine eight one two three four five six seven eight", "9812345678"),
    ("नौ आठ चार एक दुई तीन चार पाँच छ सात", "9841234567"),
    ("office landline 01-5544332", "015544332"),
    ("call 9761234567 after 6", "9761234567"),
    ("my number is 1234567890", None),
    ("I'll call 9801122334 tomorrow", None),
    ("is 01-4512300 open on Sunday?", None),
    ("Premium is 8500 per month, 12 months is 75000", None),
    ("ek mahina ko kati ho?", None),
    ("my account number is 98412345", None),
])
def test_phone_new_examples(message, expected):
    assert extract_phone(message, [], BUSINESS_NUMBERS) == expected


# New examples, not in conversations.jsonl
def test_phone_ignores_number_the_bot_already_gave():
    history = [{"role": "bot", "text": "You can WhatsApp us on 9808765432."}]
    assert extract_phone("ok I will message 9808765432", history, BUSINESS_NUMBERS) is None


# From the labelled conversations in conversations.jsonl
@pytest.mark.parametrize("conversation,expected", cases_for("name"))
def test_name_from_conversations(conversation, expected):
    assert extract_name(conversation["message"]) == expected


# New examples, not in conversations.jsonl
@pytest.mark.parametrize("message,expected", [
    ("I'm looking for a gym. My name is Ram Bahadur Thapa", "Ram Bahadur Thapa"),
    ("Hello, this is Anil. Do you have zumba?", "Anil"),
    ("mero nam Sita ho, trial class kati baje?", "Sita"),
    ("मेरो नाम हरि प्रसाद हो, मलाई योग सिक्न मन छ।", "हरि प्रसाद"),
    ("I'm looking at the premium plan", None),
    ("I am interested in yoga", None),
    ("This is Thamel branch right?", None),
    ("I'm a student, any discount?", None),
    ("what is your name?", None),
])
def test_name_new_examples(message, expected):
    assert extract_name(message) == expected


# From the labelled conversations in conversations.jsonl
@pytest.mark.parametrize("conversation,expected", cases_for("preferred_branch"))
def test_branch_from_conversations(conversation, expected):
    assert extract_branch(conversation["message"]) == expected


# New examples, not in conversations.jsonl
@pytest.mark.parametrize("message,expected", [
    ("do you have lockers at thamel?", "Thamel"),
    ("jhamshikhel ma premium kati?", "Jhamsikhel"),
    ("baluatar ma parking cha?", "Baluwatar"),
    ("थमेल शाखा कति बजे बन्द हुन्छ?", "Thamel"),
    ("Which branch has a sauna?", None),
    ("Is Thamel or Baluwatar closer to Lazimpat?", None),
    ("how much is premium?", None),
])
def test_branch_new_examples(message, expected):
    assert extract_branch(message) == expected
