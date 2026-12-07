"""Turn text into search terms that match across English, Devanagari and romanized Nepali.

Steps:
1. Lowercase, and turn Devanagari digits into ASCII digits.
2. Split into words. Drop very common words.
3. Trim simple endings: English plurals, Nepali postpositions ("थमेलमा" -> "थमेल").
4. Add a concept term for every word found in CONCEPTS, so "सौना", "sauna" and "souna"
   all add "@sauna" and can match each other.

CONCEPTS is built from the topics in kb/, not from the eval questions.
"""

from __future__ import annotations

import re

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
WORD = re.compile(r"[a-z0-9]+|[ऀ-ॿ]+")

STOPWORDS = {
    "a", "an", "the", "is", "are", "am", "was", "be", "do", "does", "did", "i", "me", "my", "we", "you",
    "your", "it", "this", "that", "to", "of", "in", "on", "at", "for", "and", "or", "can", "will",
    "what", "which", "how", "there", "any", "have", "has", "with", "please", "hi", "hello",
    "ma", "ko", "ki", "ho", "ra", "ni", "ta", "pani", "ke", "kun", "malai", "mero", "tapai", "hajur",
    "cha", "chha", "chaina", "chhaina", "garna", "garne", "hunchha", "huncha", "sir",
    "मा", "को", "का", "की", "ले", "लाई", "र", "छ", "छन्", "हो", "कि", "पनि", "के", "कुन", "म",
    "मेरो", "तपाईं", "हुन्छ", "गर्न", "छैन",
}

NEPALI_SUFFIXES = ("हरूलाई", "हरूको", "हरू", "लाई", "देखि", "सम्म", "बाट", "को", "का", "की", "मा", "ले")

CONCEPTS = {
    "thamel": ["thamel", "थमेल"],
    "baluwatar": ["baluwatar", "बालुवाटार"],
    "jhamsikhel": ["jhamsikhel", "jhamshikhel", "झम्सिखेल", "झमसिखेल"],
    "branch": ["branch", "shakha", "sakha", "शाखा", "location", "address", "where", "kaha", "kahan",
               "ठेगाना", "कहाँ"],
    "price": ["price", "cost", "fee", "rate", "pay", "much", "npr", "rs", "paisa", "mulya",
              "shulka", "sulka", "मूल्य", "शुल्क", "रुपैयाँ", "रु", "पर्छ", "लाग्छ"],
    "instalment": ["instalment", "installment", "emi", "later", "kista", "किस्ता", "किस्ताबन्दी"],
    "plan": ["plan", "membership", "basic", "plus", "premium", "join", "sadasyata", "yojana",
             "सदस्यता", "योजना", "बेसिक", "प्लस", "प्रिमियम"],
    "month": ["month", "monthly", "mahina", "mahinako", "महिना", "मासिक"],
    "discount": ["discount", "offer", "chhut", "chut", "छुट", "अफर"],
    "student": ["student", "college", "vidyarthi", "bidyarthi", "विद्यार्थी"],
    "corporate": ["corporate", "company", "staff", "employee", "karmachari", "कर्पोरेट", "कम्पनी", "कर्मचारी"],
    "referral": ["referral", "refer", "friend", "sathi", "साथी"],
    "hours": ["hour", "open", "opening", "close", "closed", "time", "timing", "khulcha", "khulchha",
              "khulne", "khula", "banda", "baje", "samaya", "खुल्छ", "खुल्ने", "खुला", "बन्द", "बजे",
              "समय"],
    "holiday": ["holiday", "dashain", "tihar", "festival", "chad", "bida", "दशैं", "तिहार", "चाड", "बिदा"],
    "sunday": ["sunday", "sun", "aaitabar", "aitabar", "आइतबार"],
    "saturday": ["saturday", "sat", "sanibar", "shanibar", "शनिबार"],
    "weekday": ["weekday", "monday", "tuesday", "wednesday", "thursday", "friday",
                "mon", "tue", "wed", "thu", "fri", "sombar",
                "mangalbar", "budhabar", "bihibar", "sukrabar", "सोमबार", "मङ्गलबार", "मंगलबार",
                "बुधबार", "बिहीबार", "शुक्रबार"],
    "trial": ["trial", "free", "try", "parikshan", "nishulka", "निःशुल्क", "परीक्षण", "ट्रायल"],
    "class": ["class", "group", "yoga", "yog", "zumba", "hiit", "spin", "cycling", "strength",
              "mobility", "boxing", "mma", "crossfit", "pilates", "kaksha", "कक्षा", "क्लास", "योग",
              "जुम्बा", "स्पिन", "बक्सिङ"],
    "schedule": ["schedule", "timetable", "routine", "तालिका"],
    "trainer": ["trainer", "personal", "pt", "coach", "prashikshan", "prashikshak", "प्रशिक्षण",
                "प्रशिक्षक", "ट्रेनर", "ट्रेनिङ"],
    "payment": ["payment", "esewa", "khalti", "card", "cash", "bank", "fonepay", "bhuktani", "tirne",
                "भुक्तानी", "तिर्ने", "कार्ड", "नगद", "इसेवा", "खल्ती"],
    "cancel": ["cancel", "refund", "money", "back", "rad", "radda", "firta", "रद्द", "फिर्ता", "रकम"],
    "freeze": ["freeze", "pause", "hold", "rokne", "रोक्ने"],
    "transfer": ["transfer", "sarne", "सार्ने", "हस्तान्तरण"],
    "sauna": ["sauna", "souna", "सौना"],
    "steam": ["steam", "स्टिम"],
    "supplement": ["supplement", "protein", "powder", "wear", "sell", "प्रोटिन", "पाउडर", "सप्लिमेन्ट"],
    "amenity": ["facility", "amenity", "shower", "locker", "towel", "changing", "water", "cafe",
                "suvidha", "सुविधा", "लकर", "नुहाउने"],
    "parking": ["parking", "park", "car", "bike", "scooter", "motorbike", "gadi", "पार्किङ", "गाडी",
                "बाइक", "स्कुटर"],
    "women": ["women", "woman", "ladies", "female", "mahila", "keti", "महिला", "महिलाहरू", "केटी"],
    "age": ["age", "old", "year", "child", "teen", "senior", "umer", "barsa", "उमेर", "वर्ष", "बच्चा"],
    "health": ["health", "medical", "pregnant", "injury", "doctor", "swasthya", "स्वास्थ्य", "गर्भवती"],
    "contact": ["contact", "phone", "call", "email", "whatsapp", "viber", "number", "sampark",
                "सम्पर्क", "फोन", "नम्बर", "इमेल"],
    "equipment": ["equipment", "machine", "treadmill", "weight", "dumbbell", "brand", "upakaran",
                  "उपकरण", "मेसिन", "ट्रेडमिल"],
}

BRANCH_CONCEPTS = {"thamel", "baluwatar", "jhamsikhel"}
VARIANT_TO_CONCEPT = {}


def fold_digits(text: str) -> str:
    return text.translate(DEVANAGARI_DIGITS)


def trim(word: str) -> str:
    """Remove a simple ending. Only when enough of the word is left."""
    if word.isascii():
        if len(word) > 4 and word.endswith("ies"):
            return word[:-3] + "y"
        if len(word) > 4 and word.endswith(("sses", "ches", "shes", "xes")):
            return word[:-2]
        if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us")):
            return word[:-1]
        return word
    for suffix in NEPALI_SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 2:
            return word[: -len(suffix)]
    return word


def words(text: str) -> list[str]:
    """Lowercased, trimmed words without stopwords."""
    result = []
    for word in WORD.findall(fold_digits(text).casefold()):
        if word in STOPWORDS:
            continue
        word = trim(word)
        if word and word not in STOPWORDS:
            result.append(word)
    return result


def build_concept_index() -> None:
    for concept, variants in CONCEPTS.items():
        for variant in variants:
            VARIANT_TO_CONCEPT[trim(variant.casefold())] = concept


def terms(text: str) -> list[str]:
    """Search terms for a text: its words plus one '@concept' term per word that names a concept."""
    if not VARIANT_TO_CONCEPT:
        build_concept_index()
    result = []
    for word in words(text):
        result.append(word)
        concept = VARIANT_TO_CONCEPT.get(word)
        if concept:
            result.append("@" + concept)
        if concept in BRANCH_CONCEPTS:
            result.append("@branch")
    return result
