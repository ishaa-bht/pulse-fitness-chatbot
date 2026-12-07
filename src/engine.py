"""The reply engine: at most one model call per message.

    message
      -> reply language (no model)
      -> lead fields: phone, name, branch (no model)
      -> no question? template reply (no model)
      -> BM25 search, top chunks + the contact chunk
      -> one model call: JSON {status, reply, citations}
      -> checks: valid JSON, every number found in the chunks, an answer cites a chunk;
         otherwise a safe fallback

The customer always gets a reply. Next to it, the result carries the same fields as a label in
conversations.jsonl: `answer` (like reference_answer) and `kb_doc_ids`, both empty unless the reply
is an answer from the KB, and `expected_reply_script` ("either" for a mixed-script message).
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict
from pathlib import Path

from extraction import extract_leads, merge_leads
from retrieval.bm25 import BM25Index, load_index
from src.guards import check, parse_reply
from src.language import ENGLISH, NEPALI_DEVANAGARI, NEPALI_ROMAN, expected_reply_script, reply_language
from src.llm import LLM, LLMError
from src.router import needs_answer, template_reply

ROOT = Path(__file__).resolve().parent.parent
SYSTEM_PROMPT = (ROOT / "prompts" / "system.txt").read_text(encoding="utf-8")
CONTACT_DOC = "25-contact.md"
HISTORY_TURNS = 2
HISTORY_CHARS = 300

LANGUAGE_NAMES = {
    ENGLISH: "English",
    NEPALI_DEVANAGARI: "Nepali, in Devanagari script",
    NEPALI_ROMAN: "Nepali, written in English letters (romanized Nepali, like the customer)",
}

FALLBACK = {
    ENGLISH: "Sorry, I can't confirm that right now. Please contact support@pulsefitness.com.np "
             "or WhatsApp 9801122334 (Monday to Friday, 09:00 to 18:00).",
    NEPALI_DEVANAGARI: "माफ गर्नुहोस्, म अहिले यो पक्का गर्न सक्दिन। कृपया support@pulsefitness.com.np "
                       "वा ह्वाट्सएप ९८०११२२३३४ मा सम्पर्क गर्नुहोस् (सोमबारदेखि शुक्रबार, ०९:०० देखि १८:००)।",
    NEPALI_ROMAN: "Maaf garnus, ma ahile yo pakka garna sakdina. Kripaya support@pulsefitness.com.np "
                  "wa WhatsApp 9801122334 ma sampark garnus (Somabar dekhi Sukrabar, 09:00 dekhi 18:00).",
}


def cited_docs(chunk_ids: list[str]) -> list[str]:
    """KB file names from chunk ids, in order, without repeats: '04-pricing.md#1' -> '04-pricing.md'."""
    docs = []
    for chunk_id in chunk_ids:
        doc = chunk_id.split("#")[0]
        if doc not in docs:
            docs.append(doc)
    return docs


class Engine:
    def __init__(self, llm: LLM | None = None, index: BM25Index | None = None, top_k: int = 5) -> None:
        self.llm = llm or LLM()
        self.index = index or load_index()
        self.top_k = top_k
        profile = json.loads((ROOT / "business_profile.json").read_text(encoding="utf-8"))
        self.business_numbers = profile["business_contact_numbers"]
        self.contact_chunks = [c for c in self.index.chunks if c.doc == CONTACT_DOC]

    def handle(self, message: str, history: list[dict] | None = None, known_leads: dict | None = None) -> dict:
        """known_leads: details the customer gave earlier in the chat. They shape the reply (no
        second ask for a phone), but lead_fields in the result is this message only, as in the labels."""
        start = time.perf_counter()
        history = history or []
        language = reply_language(message)
        reply_script = expected_reply_script(message)
        leads = extract_leads(message, history, self.business_numbers)
        all_leads = merge_leads(known_leads, leads)
        result = {"language": language, "expected_reply_script": reply_script, "lead_fields": leads,
                  "context": [], "retrieved": [], "citations": [], "answer": None, "kb_doc_ids": [],
                  "trace": [], "checks": None, "provider_error": False}

        if not needs_answer(message, leads):
            result.update(route="template", status="no_question", reply=template_reply(language, all_leads))
            return self.finish(result, start)

        chunks = self.search(message)
        result["context"] = [{"id": c.id, "text": c.text} for c in chunks]
        result["retrieved"] = [c.id for c in chunks]

        messages = [{"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": self.build_prompt(message, history, chunks, language, all_leads)}]
        try:
            raw, spans = self.llm.complete(messages, step="reply", json_mode=True, max_tokens=800)
        except LLMError as error:
            result["trace"] = [asdict(s) for s in error.spans]
            result.update(route="fallback", status="not_in_kb", reply=FALLBACK[language], provider_error=True)
            return self.finish(result, start)
        result["trace"] = [asdict(s) for s in spans]

        parsed = parse_reply(raw)
        if parsed is None:
            result.update(route="fallback", status="not_in_kb", reply=FALLBACK[language])
            return self.finish(result, start)

        context_text = message + "\n" + "\n".join(c.text for c in chunks)
        checks = check(parsed["reply"], context_text, reply_script)
        result["checks"] = checks
        if not checks["grounded"]:
            result.update(route="fallback", status="not_in_kb", reply=FALLBACK[language])
            return self.finish(result, start)

        known_ids = {c.id for c in chunks}
        citations = [cid for cid in parsed["citations"] if cid in known_ids]
        if parsed["status"] == "answered" and not citations:
            result.update(route="fallback", status="not_in_kb", reply=FALLBACK[language])
            return self.finish(result, start)

        reply = parsed["reply"].strip()
        result.update(route="model", status=parsed["status"], reply=reply, citations=citations)
        if parsed["status"] == "answered":
            result.update(answer=reply, kb_doc_ids=cited_docs(citations))
        return self.finish(result, start)

    def search(self, message: str) -> list:
        chunks = [hit.chunk for hit in self.index.search(message, k=self.top_k)]
        for contact in self.contact_chunks:
            if contact not in chunks:
                chunks.append(contact)
        return chunks

    def build_prompt(self, message: str, history: list[dict], chunks: list, language: str, leads: dict) -> str:
        recent = history[-HISTORY_TURNS:]
        history_text = "\n".join(f"{turn['role']}: {turn['text'][:HISTORY_CHARS]}" for turn in recent) or "(none)"
        chunk_text = "\n\n".join(f"[{c.id}]\n{c.text}" for c in chunks)
        return (
            f"Reply in: {LANGUAGE_NAMES[language]}\n"
            f"Customer phone known: {'yes' if leads.get('phone') else 'no'}\n\n"
            f"Recent conversation:\n{history_text}\n\n"
            f"Knowledge base chunks:\n{chunk_text}\n\n"
            f"Customer message:\n{message}"
        )

    @staticmethod
    def finish(result: dict, start: float) -> dict:
        result["latency_s"] = round(time.perf_counter() - start, 3)
        return result
