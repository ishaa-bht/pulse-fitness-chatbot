"""Find a customer's phone number in a message.

Handles Devanagari digits (९८४१...), numbers spelled out in words (nau aath char ...),
and digits broken up by spaces, dashes, dots or emoji (98-41-22-33-44, 984 - 102 - 3344).

A number is only kept if it is a valid Nepali number (mobile: 10 digits starting 97 or 98;
Kathmandu landline: 01 + 7 digits), is not one of the business's own numbers, and was not
already said by the bot (a customer repeating our number back is not a lead).
"""

from __future__ import annotations

import re

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

NUMBER_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
    "six": "6", "seven": "7", "eight": "8", "nine": "9",
    "sunya": "0", "shunya": "0", "suny": "0", "ek": "1", "dui": "2", "do": "2", "teen": "3", "tin": "3",
    "char": "4", "chaar": "4", "panch": "5", "paanch": "5", "pach": "5", "chha": "6", "cha": "6",
    "chhah": "6", "saat": "7", "sat": "7", "aath": "8", "ath": "8", "nau": "9", "nou": "9",
    "शून्य": "0", "सुन्य": "0", "एक": "1", "दुई": "2", "तीन": "3", "चार": "4", "पाँच": "5", "पांच": "5",
    "छ": "6", "सात": "7", "आठ": "8", "नौ": "9",
}
MIN_SPELLED_DIGITS = 7

DIGIT_RUN = re.compile(r"\+?\d(?:[^\w\n]{0,3}\d)+")
MOBILE = re.compile(r"^9[78]\d{8}$")
LANDLINE = re.compile(r"^01\d{7}$")
WORD = re.compile(r"[a-z]+|[ऀ-ॿ]+")


def normalise(number: str) -> str:
    """Keep digits only and drop a +977 country code."""
    digits = re.sub(r"\D", "", number.translate(DEVANAGARI_DIGITS))
    if len(digits) == 13 and digits.startswith("977"):
        digits = digits[3:]
    return digits


def is_valid(digits: str) -> bool:
    return bool(MOBILE.match(digits) or LANDLINE.match(digits))


def spelled_out_numbers(text: str) -> list[str]:
    """Turn runs of number words into digit strings. Short runs are ignored, because
    words like 'ek' (one) or 'chha' (is / six) are common on their own."""
    numbers, current = [], []
    for word in WORD.findall(text.casefold()):
        if word in NUMBER_WORDS:
            current.append(NUMBER_WORDS[word])
        else:
            if len(current) >= MIN_SPELLED_DIGITS:
                numbers.append("".join(current))
            current = []
    if len(current) >= MIN_SPELLED_DIGITS:
        numbers.append("".join(current))
    return numbers


def candidates(text: str) -> list[str]:
    """Every number-like string in the text, normalised to digits, in order."""
    folded = text.translate(DEVANAGARI_DIGITS)
    found = [normalise(match) for match in DIGIT_RUN.findall(folded)]
    found += spelled_out_numbers(text)
    return found


def known_numbers(business_numbers: list[str], history: list[dict]) -> set[str]:
    """Numbers that are not leads: the business's own, and any the bot has already said."""
    numbers = {normalise(n) for n in business_numbers}
    for turn in history:
        if turn.get("role") == "bot":
            numbers.update(candidates(turn.get("text", "")))
    return numbers


def extract_phone(message: str, history: list[dict], business_numbers: list[str]) -> str | None:
    """The first valid customer number in the message, as 10 ASCII digits (or 9 for a landline)."""
    skip = known_numbers(business_numbers, history)
    for digits in candidates(message):
        if is_valid(digits) and digits not in skip:
            return digits
    return None
