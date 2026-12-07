import json

from extraction import merge_leads
from src.engine import Engine


class FakeLLM:
    def __init__(self):
        self.prompts = []

    def complete(self, messages, step, **kwargs):
        self.prompts.append(messages[-1]["content"])
        reply = {"status": "answered", "reply": "Premium is NPR 8,500 a month.",
                 "citations": ["04-membership-pricing.md#1"]}
        return json.dumps(reply), []


EARLIER = {"name": "Ram", "phone": "9841000111", "preferred_branch": None}


def test_merge_keeps_earlier_fields_and_takes_new_ones():
    new = {"name": None, "phone": None, "preferred_branch": "Thamel"}
    assert merge_leads(EARLIER, new) == {"name": "Ram", "phone": "9841000111", "preferred_branch": "Thamel"}
    assert merge_leads(None, new) == new


def test_prompt_knows_a_phone_given_earlier():
    llm = FakeLLM()
    Engine(llm=llm).handle("how much is premium per month?", known_leads=EARLIER)
    assert "Customer phone known: yes" in llm.prompts[0]


def test_prompt_without_earlier_phone():
    llm = FakeLLM()
    Engine(llm=llm).handle("how much is premium per month?")
    assert "Customer phone known: no" in llm.prompts[0]


def test_result_leads_are_this_message_only():
    result = Engine(llm=FakeLLM()).handle("how much is premium per month?", known_leads=EARLIER)
    assert result["lead_fields"] == {"name": None, "phone": None, "preferred_branch": None}


def test_thanks_after_earlier_phone_does_not_ask_again():
    result = Engine(llm=FakeLLM()).handle("thank you", known_leads=EARLIER)
    assert result["status"] == "no_question"
    assert "9841000111" in result["reply"]
    assert "share your phone" not in result["reply"]
