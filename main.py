"""Chat with the Pulse Fitness bot in the terminal.

    python main.py            type a message, press Enter; type 'quit' to stop
    python main.py --details  also show the chunks used, checks and per-call cost
"""

from __future__ import annotations

import argparse

from src.engine import Engine


def merge_leads(saved: dict, new: dict) -> dict:
    """Keep what the customer told us earlier; a later message only fills in or updates fields."""
    return {key: new.get(key) or saved.get(key) for key in ("name", "phone", "preferred_branch")}


def show(result: dict, details: bool) -> None:
    print(f"\nbot: {result['reply'] if result['reply'] is not None else 'null'}")
    if result["sources"]:
        print(f"     Sources: {', '.join(result['sources'])}")
    print()
    cost = sum(span["cost_usd"] or 0 for span in result["trace"])
    print(f"     [{result['route']}, {result['status']}, {len(result['trace'])} call(s), "
          f"${cost:.6f}, {result['latency_s']}s]")
    if details:
        print(f"     cited chunks: {', '.join(result['citations']) or '-'}")
        print(f"     language: {result['language']}")
        print(f"     retrieved: {', '.join(result['retrieved']) or '-'}")
        print(f"     checks: {result['checks']}")
        for span in result["trace"]:
            print(f"     call: {span['model']} in {span['input_tokens']} out {span['output_tokens']} "
                  f"(reasoning {span['reasoning_tokens']}) ${span['cost_usd']} {span['latency_s']}s {span['error'] or ''}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Chat with the Pulse Fitness bot")
    parser.add_argument("--details", action="store_true", help="show chunks, checks and per-call cost")
    args = parser.parse_args()

    engine = Engine()
    history: list[dict] = []
    leads = {"name": None, "phone": None, "preferred_branch": None}
    print("Pulse Fitness bot. Type 'quit' to stop.\n")

    while True:
        try:
            message = input("you: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if message.lower() in ("quit", "exit"):
            break
        if not message:
            continue
        result = engine.handle(message, history)
        leads = merge_leads(leads, result["lead_fields"])
        show(result, args.details)
        print(f"     lead so far: {leads}\n")
        history.append({"role": "customer", "text": message})
        if result["reply"] is not None:
            history.append({"role": "bot", "text": result["reply"]})


if __name__ == "__main__":
    main()
