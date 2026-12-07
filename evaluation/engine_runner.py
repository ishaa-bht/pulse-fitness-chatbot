"""Run the new engine over the eval set and save its outputs for scoring.

    python -m evaluation.eval --system engine --live                    all 60 messages
    python -m evaluation.eval --system engine --live --ids c001-c005    a few, saved as their own run

For a run named <name> (engine, or engine_c001-c005) it writes:
    results/<name>_outputs.jsonl   everything the engine returned, one line per message
    results/<name>_answers.jsonl   the same answers in the label format of conversations.jsonl
    results/<name>_run.json        model, git commit and time of the run
"""

from __future__ import annotations

import json
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from src.engine import Engine

ROOT = Path(__file__).resolve().parent.parent
KB_ANSWERABLE = {"answered": True, "not_in_kb": False, "no_question": None}


def git_rev() -> str:
    try:
        rev = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
        dirty = subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no", "--", ".",
                                         ":!results"], cwd=ROOT, text=True).strip()
        return rev + ("-dirty" if dirty else "")
    except Exception:
        return "unknown"


def load_conversations() -> list[dict]:
    lines = (ROOT / "conversations.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def parse_ids(spec: str, all_ids: list[str]) -> list[str]:
    """'c001-c005', 'c001,c009' or both mixed, to ids in file order."""
    chosen = []
    for part in (p.strip() for p in spec.split(",")):
        if not part:
            continue
        start, _, end = part.partition("-")
        end = end or start
        if start not in all_ids or end not in all_ids:
            raise ValueError(f"unknown id in '{part}'")
        chosen += all_ids[all_ids.index(start): all_ids.index(end) + 1]
    return [i for i in all_ids if i in set(chosen)]


def as_label(conversation: dict, result: dict) -> dict:
    """The engine's answer as a line of conversations.jsonl. Fields that describe the message
    are copied; the answer fields come from the engine."""
    return {
        "id": conversation["id"],
        "lang_mode": conversation["lang_mode"],
        "history": conversation.get("history") or [],
        "message": conversation["message"],
        "expected_lead_fields": result["lead_fields"],
        "kb_answerable": KB_ANSWERABLE[result["status"]],
        "reference_answer": result["answer"],
        "kb_doc_ids": result["kb_doc_ids"],
        "expected_reply_script": result["expected_reply_script"],
        "tags": conversation.get("tags") or [],
    }


def generate(name: str = "engine", ids: list[str] | None = None, limit: int = 0, out_dir: str = "results") -> Path:
    engine = Engine()
    conversations = load_conversations()
    if ids:
        conversations = [c for c in conversations if c["id"] in set(ids)]
    elif limit:
        conversations = conversations[:limit]

    out = ROOT / out_dir
    out.mkdir(parents=True, exist_ok=True)
    outputs_path = out / f"{name}_outputs.jsonl"
    provider_errors = []
    with outputs_path.open("w", encoding="utf-8", newline="\n") as outputs, \
            (out / f"{name}_answers.jsonl").open("w", encoding="utf-8", newline="\n") as answers:
        for i, conversation in enumerate(conversations, 1):
            result = engine.handle(conversation["message"], conversation.get("history") or [])
            outputs.write(json.dumps({"id": conversation["id"], **result}, ensure_ascii=False) + "\n")
            answers.write(json.dumps(as_label(conversation, result), ensure_ascii=False) + "\n")
            if result["provider_error"]:
                provider_errors.append(conversation["id"])
            print(f"[{i}/{len(conversations)}] {conversation['id']}  {result['route']:8s} {result['status']:11s} "
                  f"calls={len(result['trace'])}  {result['latency_s']}s"
                  + ("  PROVIDER ERROR" if result["provider_error"] else ""))

    if provider_errors:
        print(f"\nProvider errors on {', '.join(provider_errors)}: every model call failed, so these got the "
              f"safe fallback reply. Re-run them before trusting their scores.")

    run = {
        "system": "engine",
        "name": name,
        "mode": "real",
        "model": engine.llm.cfg.primary_model,
        "fallback_model": engine.llm.cfg.fallback_model,
        "top_k": engine.top_k,
        "ids": [c["id"] for c in conversations] if ids or limit else "all",
        "provider_errors": provider_errors,
        "git": git_rev(),
        "time_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "python": platform.python_version(),
    }
    (out / f"{name}_run.json").write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
    return outputs_path
