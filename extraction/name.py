"""Find a customer's name when they introduce themselves.

Only clear introductions count, so a wrong name is rare:
- English: "my name is Sabina Rai", "I'm Prakash", "I am Dipesh Shrestha", "this is Anil"
- Romanized Nepali: "mero naam Bikash Karki ho", "mero nam Rojina ho"
- Devanagari: "मेरो नाम सुमन थापा हो", "मेरो नाम अनिता गुरुङ।"

In Latin script a name must be capitalised ("I'm looking for..." is not a name).
At most three words are taken.
"""

from __future__ import annotations

import re

MAX_NAME_WORDS = 3

LATIN_INTRO = re.compile(r"\b(?:my name is|my name's|i am|i'm|im|this is|mero naa?m|mero name)\s+(\S+(?:\s+\S+){0,3})", re.IGNORECASE)
DEVANAGARI_INTRO = re.compile(r"मेरो\s+नाम\s+(.+)")

LATIN_STOP_WORDS = {"ho", "hu", "and", "from", "here", "at", "in"}
DEVANAGARI_STOP_WORDS = {"हो", "हुँ", "र", "छ"}
NOT_NAMES = {"Sir", "Madam", "Interested", "Looking", "Planning", "From", "Here", "Not", "Just", "Also",
             "Thamel", "Baluwatar", "Jhamsikhel", "Basic", "Plus", "Premium", "Pulse", "Member"}


def name_after(intro_text: str) -> str | None:
    words = []
    for raw in re.split(r"\s+", intro_text):
        word = raw.strip(".,!?;:")
        if not word or word.casefold() in LATIN_STOP_WORDS or not word[0].isupper() or not word.isalpha():
            break
        if word in NOT_NAMES:
            break
        words.append(word)
        if len(words) == MAX_NAME_WORDS or raw != word:
            break
    return " ".join(words) or None


def latin_name(text: str) -> str | None:
    for match in LATIN_INTRO.finditer(text):
        name = name_after(match.group(1))
        if name:
            return name
    return None


def devanagari_name(text: str) -> str | None:
    match = DEVANAGARI_INTRO.search(text)
    if not match:
        return None
    words = []
    for word in re.split(r"\s+", match.group(1)):
        clean = word.strip("।,.!?")
        if not clean or clean in DEVANAGARI_STOP_WORDS or not re.fullmatch(r"[ऀ-ॿ]+", clean):
            break
        words.append(clean)
        if len(words) == MAX_NAME_WORDS or clean != word:
            break
    return " ".join(words) or None


def extract_name(message: str) -> str | None:
    return devanagari_name(message) or latin_name(message)
