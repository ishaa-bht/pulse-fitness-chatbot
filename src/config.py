from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


def load_env(path: Path = ROOT / ".env") -> None:
    """Minimal .env reader. Never overrides variables already set in the shell."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if value and key not in os.environ:
            os.environ[key] = value


@dataclass(frozen=True)
class Settings:
    api_key: str
    primary_model: str
    fallback_model: str | None
    baseline_model: str
    timeout_s: float


def settings() -> Settings:
    load_env()
    key = os.environ.get("OPENROUTER_API_KEY", "")
    if not key:
        raise SystemExit("OPENROUTER_API_KEY is not set (see .env.example).")
    return Settings(
        api_key=key,
        primary_model=os.environ.get("PRIMARY_MODEL", "deepseek/deepseek-v4.1-flash-1017"),
        fallback_model=os.environ.get("FALLBACK_MODEL") or None,
        baseline_model=os.environ.get("BASELINE_MODEL", "openai/gpt-4o"),
        timeout_s=float(os.environ.get("LLM_TIMEOUT_S", "30")),
    )


def use_openrouter_for_baseline() -> None:
    """baseline.py only knows OPENAI_* variables. Point them at OpenRouter so the baseline
    runs unchanged with the same key. Variables already set in the shell win."""
    s = settings()
    os.environ.setdefault("PROVIDER", "openai")
    os.environ.setdefault("OPENAI_API_KEY", s.api_key)
    os.environ.setdefault("OPENAI_BASE_URL", OPENROUTER_BASE_URL)
    os.environ.setdefault("OPENAI_MODEL", s.baseline_model)
