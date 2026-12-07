"""Compare the baseline's search with BM25 search on the eval set. No model calls.

    python -m evaluation.retrieval_eval
    python -m evaluation.retrieval_eval --questions evaluation/new_questions.jsonl

For each question with gold kb_doc_ids: did the top-k results include a gold doc (any hit),
all gold docs (all hit), and how much text would go into the prompt (chars).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import baseline
from retrieval.bm25 import load_index

ROOT = Path(__file__).resolve().parent.parent
LANG_MODES = ["en", "ne_deva", "ne_latin", "mixed"]


def baseline_search(kb, question: str) -> list[tuple[str, str]]:
    results = []
    for text in baseline.retrieve(question, kb):
        header, body = text.split("\n", 1)
        results.append((header.strip("[]").split("#")[0], body))
    return results


def bm25_search(index, question: str, k: int) -> list[tuple[str, str]]:
    return [(hit.chunk.doc, hit.chunk.text) for hit in index.search(question, k=k)]


def score(name: str, search, items: list[dict]) -> dict:
    rows = {mode: {"n": 0, "any": 0, "all": 0, "chars": 0, "misses": []} for mode in LANG_MODES + ["all"]}
    for item in items:
        results = search(item["message"])
        found = {doc for doc, _ in results}
        gold = set(item["kb_doc_ids"])
        for mode in (item["lang_mode"], "all"):
            row = rows[mode]
            row["n"] += 1
            row["any"] += bool(gold & found)
            row["all"] += gold <= found
            row["chars"] += sum(len(text) for _, text in results)
            if not gold & found:
                row["misses"].append(item["id"])
    return {"name": name, "rows": rows}


def print_table(results: list[dict]) -> None:
    print(f"{'search':14s} {'slice':9s} {'n':>3s}  {'any gold':>9s}  {'all gold':>9s}  {'avg chars':>9s}")
    for result in results:
        for mode, row in result["rows"].items():
            if row["n"]:
                print(f"{result['name']:14s} {mode:9s} {row['n']:3d}  {row['any']:4d} ({row['any'] / row['n']:.0%})"
                      f"  {row['all']:4d} ({row['all'] / row['n']:.0%})  {row['chars'] // row['n']:9d}")
        print()
    for result in results:
        print(f"{result['name']} misses: {result['rows']['all']['misses']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare baseline search with BM25")
    parser.add_argument("--questions", default="conversations.jsonl",
                        help="JSONL with id, lang_mode, message, kb_doc_ids")
    args = parser.parse_args()

    lines = (ROOT / args.questions).read_text(encoding="utf-8").splitlines()
    items = [json.loads(line) for line in lines if line.strip()]
    items = [item for item in items if item.get("kb_doc_ids")]

    kb = baseline.load_kb()
    index = load_index()
    results = [score("baseline top5", lambda q: baseline_search(kb, q), items)]
    for k in (3, 4, 5):
        results.append(score(f"bm25 top{k}", lambda q, k=k: bm25_search(index, q, k), items))
    print_table(results)

    name = Path(args.questions).stem
    out = ROOT / "results" / ("retrieval_eval.json" if name == "conversations" else f"retrieval_eval_{name}.json")
    out.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"\nWrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
