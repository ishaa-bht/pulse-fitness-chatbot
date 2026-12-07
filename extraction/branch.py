"""Find which branch the customer is asking about or interested in.

Branch names are matched in English, Devanagari and common romanized spellings, with a
small allowance for typos (e.g. "jhamshikel"). If a message names more than one branch,
nothing is returned: guessing wrong is worse than leaving the field empty.
"""

from __future__ import annotations

import difflib
import re

BRANCH_NAMES = {
    "Thamel": ["thamel", "thamal", "थमेल"],
    "Baluwatar": ["baluwatar", "baluatar", "baluwater", "बालुवाटार", "बालुवाटर"],
    "Jhamsikhel": ["jhamsikhel", "jhamshikhel", "jhamsikel", "jhamsekhel", "झम्सिखेल", "झमसिखेल"],
}
TYPO_CUTOFF = 0.85
WORD = re.compile(r"[a-z]+|[ऀ-ॿ]+")


def branch_of_word(word: str) -> str | None:
    for branch, names in BRANCH_NAMES.items():
        for name in names:
            if word.startswith(name):
                return branch
    if word.isascii() and len(word) >= 6:
        all_names = [name for names in BRANCH_NAMES.values() for name in names if name.isascii()]
        close = difflib.get_close_matches(word, all_names, n=1, cutoff=TYPO_CUTOFF)
        if close:
            return next(b for b, names in BRANCH_NAMES.items() if close[0] in names)
    return None


def extract_branch(message: str) -> str | None:
    found = set()
    for word in WORD.findall(message.casefold()):
        branch = branch_of_word(word)
        if branch:
            found.add(branch)
    if len(found) == 1:
        return found.pop()
    return None
