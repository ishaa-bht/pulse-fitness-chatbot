"""Decide which language and script the reply should use, from the customer's message.

- More Devanagari letters than Latin letters -> Nepali in Devanagari.
- Latin letters with common Nepali words (cha, kati, garna, ...), or with some Devanagari
  mixed in -> romanized Nepali.
- Otherwise -> English.

The reply is always in one script. A message with 2 or more words in each script is "mixed", and
for it either script is fine, so its expected reply script is "either" (as in the labels).
"""

from __future__ import annotations

import re

DEVANAGARI_LETTER = re.compile(r"[ऀ-ॿ]")
LATIN_LETTER = re.compile(r"[A-Za-z]")
LATIN_WORD = re.compile(r"[a-z]+")
LATIN_WORD_ANY_CASE = re.compile(r"[A-Za-z]{2,}")
DEVANAGARI_WORD = re.compile(r"[ऀ-ॿ]*[अ-ह][ऀ-ॿ]*")
MIN_WORDS_EACH_SCRIPT = 2

NEPALI_WORDS = {
    "cha", "chha", "chaina", "chhaina", "ho", "hoina", "ma", "ko", "ki", "kati", "ke", "kun", "kaha",
    "kasari", "garna", "garne", "garnu", "milcha", "milchha", "milne", "huncha", "hunchha", "khulcha",
    "khulchha", "parcha", "parchha", "mero", "malai", "tapai", "hajur", "bata", "dekhi", "samma",
    "pani", "ra", "baje", "aaitabar", "sanibar", "mahina", "chahanchu", "chahinchha", "thiyo", "bhayo",
    "dinus", "garnus", "naam", "nam", "sakchu", "paincha",
}
MIN_NEPALI_WORDS = 1
MIN_DEVANAGARI_LETTERS = 5

ENGLISH = "english"
NEPALI_DEVANAGARI = "nepali_devanagari"
NEPALI_ROMAN = "nepali_roman"


def reply_language(message: str) -> str:
    devanagari = len(DEVANAGARI_LETTER.findall(message))
    latin = len(LATIN_LETTER.findall(message))
    if devanagari > latin:
        return NEPALI_DEVANAGARI
    nepali_words = [w for w in LATIN_WORD.findall(message.casefold()) if w in NEPALI_WORDS]
    if len(nepali_words) >= MIN_NEPALI_WORDS or devanagari >= MIN_DEVANAGARI_LETTERS:
        return NEPALI_ROMAN
    return ENGLISH


def script_of(language: str) -> str:
    return "devanagari" if language == NEPALI_DEVANAGARI else "latin"


def is_mixed(message: str) -> bool:
    latin_words = LATIN_WORD_ANY_CASE.findall(message)
    devanagari_words = DEVANAGARI_WORD.findall(message)
    return len(latin_words) >= MIN_WORDS_EACH_SCRIPT and len(devanagari_words) >= MIN_WORDS_EACH_SCRIPT


def expected_reply_script(message: str) -> str:
    """'either' for a mixed message, otherwise the script of the reply language."""
    if is_mixed(message):
        return "either"
    return script_of(reply_language(message))
