"""Spot messages that ask nothing, and answer them with a template instead of a model call.

A message skips the model only when it is clearly not a question: no question mark, no
question word in any of the three languages, and it either gives a phone number (so the team
can call back) or only says thanks/ok. Anything unclear goes to the model, e.g. "I'm looking
at a corporate plan" has no question mark but still wants an answer.
"""

from __future__ import annotations

import re

from src.language import ENGLISH, NEPALI_DEVANAGARI, NEPALI_ROMAN

QUESTION_WORDS = re.compile(
    r"\b(?:what|how|when|where|which|who|why|whom|whose)\b"
    r"|(?:^|[.!?,]\s*)(?:can|could|do|does|did|is|are|will|would|should|any)\b"
    r"|\b(?:ke|kati|kun|kaha|kahile|kasari|kina|ki|milcha|milchha|milne)\b"
    r"|के|कति|कुन|कहाँ|कहिले|कसरी|किन|कि\b|मिल्छ|हुन्छ\s*\?",
    re.IGNORECASE,
)
THANKS = re.compile(
    r"\b(?:thanks|thank you|thank u|ok|okay|great|dhanyabad|dhanyabaad|dhanyawad|thik cha|hunchha|huss)\b"
    r"|धन्यवाद|ठीक छ|हुन्छ|हस्",
    re.IGNORECASE,
)


def needs_answer(message: str, leads: dict) -> bool:
    """True unless the message is clearly just details or thanks."""
    if "?" in message or "？" in message:
        return True
    if QUESTION_WORDS.search(message):
        return True
    gives_phone = bool(leads.get("phone"))
    says_thanks = bool(THANKS.search(message))
    return not (gives_phone or says_thanks)


TEMPLATES = {
    ENGLISH: {
        "thanks_name": "Thank you, {name}! ",
        "thanks": "Thank you! ",
        "will_call": "Our team will call you on {phone} soon.",
        "ask_phone": "If you share your phone number, our team can call you back.",
        "branch": " We have noted your interest in our {branch} branch.",
        "plain": "You're welcome! Let us know if you have any questions.",
    },
    NEPALI_DEVANAGARI: {
        "thanks_name": "धन्यवाद, {name}! ",
        "thanks": "धन्यवाद! ",
        "will_call": "हाम्रो टोलीले चाँडै {phone} मा फोन गर्नेछ।",
        "ask_phone": "तपाईंको फोन नम्बर दिनुभयो भने हाम्रो टोलीले फोन गर्नेछ।",
        "branch": " {branch} शाखामा तपाईंको रुचि टिपेका छौं।",
        "plain": "धन्यवाद! केही प्रश्न भए सोध्नुहोला।",
    },
    NEPALI_ROMAN: {
        "thanks_name": "Dhanyabad, {name}! ",
        "thanks": "Dhanyabad! ",
        "will_call": "Hamro team le chado {phone} ma phone garchha.",
        "ask_phone": "Tapai ko phone number dinu bhayo bhane hamro team le phone garchha.",
        "branch": " {branch} branch ma tapai ko interest note gareka chhau.",
        "plain": "Dhanyabad! Kehi prashna bhaye sodhnu hola.",
    },
}


def template_reply(language: str, leads: dict) -> str:
    t = TEMPLATES[language]
    if not any(leads.values()):
        return t["plain"]
    reply = t["thanks_name"].format(name=leads["name"]) if leads.get("name") else t["thanks"]
    reply += t["will_call"].format(phone=leads["phone"]) if leads.get("phone") else t["ask_phone"]
    if leads.get("preferred_branch"):
        reply += t["branch"].format(branch=leads["preferred_branch"])
    return reply
