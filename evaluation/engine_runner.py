"""Run the new engine over the eval set and save its outputs for scoring.

    python -m evaluation.eval --system engine --live
"""

from __future__ import annotations

import json
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from src.engine import Engine

ROOT = Path(__file__).resolve().parent.parent


def git_rev() -> str:
    try:
        rev = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
        dirty = subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True).strip()
        return rev + ("-dirty" if dirty else "")
    except Exception:
        return "unknown"


def generate(limit: int = 0, out_dir: str = "results") -> Path:
    engine = Engine()
    lines = (ROOT / "conversations.jsonl").read_text(encoding="utf-8").splitlines()
    conversations = [json.loads(line) for line in lines if line.strip()]
    if limit:
        conversations = conversations[:limit]

    out = ROOT / out_dir
    out.mkdir(parents=True, exist_ok=True)
    outputs_path = out / "engine_outputs.jsonl"
    with outputs_path.open("w", encoding="utf-8", newline="\n") as file:
        for i, conversation in enumerate(conversations, 1):
            result = engine.handle(conversation["message"], conversation.get("history") or [])
            record = {"id": conversation["id"], **result}
            file.write(json.dumps(record, ensure_ascii=False) + "\n")
            print(f"[{i}/{len(conversations)}] {conversation['id']}  {result['route']:8s} {result['status']:11s} "
                  f"calls={len(result['trace'])}  {result['latency_s']}s")

    run = {
        "system": "engine",
        "mode": "real",
        "model": engine.llm.cfg.primary_model,
        "fallback_model": engine.llm.cfg.fallback_model,
        "top_k": engine.top_k,
        "limit": limit or None,
        "git": git_rev(),
        "time_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "python": platform.python_version(),
    }
    (out / "engine_run.json").write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
    return outputs_path
