import json
from pathlib import Path

import pytest

from src.language import expected_reply_script, is_mixed

ROOT = Path(__file__).resolve().parent.parent
CONVERSATIONS = [json.loads(line) for line in (ROOT / "conversations.jsonl").read_text(encoding="utf-8").splitlines()
                 if line.strip()]


# From the labelled conversations in conversations.jsonl
@pytest.mark.parametrize("item", CONVERSATIONS, ids=lambda item: item["id"])
def test_expected_reply_script_from_conversations(item):
    assert expected_reply_script(item["message"]) == item["expected_reply_script"]


@pytest.mark.parametrize("item", CONVERSATIONS, ids=lambda item: item["id"])
def test_mixed_from_conversations(item):
    assert is_mixed(item["message"]) == (item["lang_mode"] == "mixed")


# New examples, not in conversations.jsonl
@pytest.mark.parametrize("message,expected", [
    ("Is there parking at Baluwatar?", "latin"),
    ("parking cha ki chaina baluwatar ma?", "latin"),
    ("बालुवाटारमा पार्किङ छ?", "devanagari"),
    ("मेरो नम्बर PF-1234 हो", "devanagari"),
    ("Baluwatar मा parking छ कि छैन?", "either"),
    ("Hi, म यो हप्ता trial लिन चाहन्छु", "either"),
])
def test_expected_reply_script_new_examples(message, expected):
    assert expected_reply_script(message) == expected
