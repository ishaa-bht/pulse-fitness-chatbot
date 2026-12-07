# Pulse Fitness support bot

A reply engine for a gym's customer-support chat. It answers questions only from the knowledge base
in `kb/`, says plainly when the answer is not there, and captures lead details (name, phone,
preferred branch). Customers write in English, Nepali (Devanagari) and romanized Nepali.

It replaces `baseline.py`, which makes 4 to 5 model calls per message, with one call per question and
code for everything else. The exercise brief is in [TASK.md](TASK.md). Decisions, results and limits
are in [NOTES.md](NOTES.md).

## Results at a glance

All 60 labelled messages, scored by the same harness ([full table](results/comparison.md)):

| | Baseline (mock mode) | This engine |
|---|---|---|
| Model calls per message | 4.0 | 0.90 |
| Cost per message | ~$0.0044 (estimated) | $0.00023 (billed) |
| Search finds a right KB doc | 75% | 98% |
| Lead precision (name, phone, branch) | – | 1.00, 1.00, 1.00 |
| Reply in the customer's script | – | 60/60 |

The baseline could only be run in mock mode, so its reply quality is not measured. NOTES.md explains why.

## Setup

Python 3.10 or newer.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # then set OPENROUTER_API_KEY
```

The engine uses `deepseek/deepseek-v4.1-flash-1017` through OpenRouter, with a fallback model if a
call fails. Both can be changed in `.env`.

## Commands

| What | Command |
|---|---|
| Run and score the engine on all 60 messages | `python -m evaluation.eval --system engine --live` |
| Run and score a few messages | `python -m evaluation.eval --system engine --live --ids c001-c005` |
| Rescore saved outputs (no calls) | `python -m evaluation.eval --system engine` |
| Score on the corrected labels | add `--labels corrected` |
| Score the baseline in mock mode (no key) | `python -m evaluation.eval --system baseline_mock --live` |
| Before/after table | `python -m evaluation.compare` |
| Check the labels | `python -m evaluation.label_audit` |
| Compare search: baseline vs BM25 | `python -m evaluation.retrieval_eval` |
| Chat in the terminal | `python main.py` (add `--details` for chunks, checks and cost) |
| Tests | `pytest` |

A full engine run takes about 3 minutes and costs about $0.015.

## How it works

For each message:

1. **Language and script** of the reply, from letter counts and a romanized-Nepali word list. No model.
2. **Lead fields** (name, phone, branch) by rules, with phone validation. No model.
3. **No question?** A thank-you reply from a template. No model.
4. **Search:** BM25 over heading-based chunks of the KB, with a word list linking the same word
   across scripts. No model.
5. **One model call** returns JSON `{status, reply, citations}`.
6. **Checks:** every number in the reply must be in the chunks, and an answer must cite a chunk.
   Otherwise the customer gets a safe reply with the support contact.

Every call is traced: step, model, tokens, billed cost and latency.

## Project layout

```
main.py                  terminal chat
src/                     engine, model client, tracing, language, routing, reply checks
extraction/              phone, name and branch rules
retrieval/               chunking, word list, BM25 search
prompts/system.txt       the model's instructions
evaluation/              eval harness, metrics, runners, label check, label fixes
tests/                   unit tests
results/                 committed eval output
kb/                      knowledge base (25 documents)
conversations.jsonl      the 60 labelled messages, as given
baseline.py              the original implementation, unchanged
```

## Eval output in `results/`

| File | What it is |
|---|---|
| `engine_outputs.jsonl` | every reply with its leads, chunks, citations, checks, tokens, cost and latency |
| `engine_answers.jsonl` | the same answers in the format of `conversations.jsonl` |
| `engine_metrics.json`, `engine_metrics_corrected.json` | scores on the original and corrected labels |
| `baseline_mock_*` | the baseline run in mock mode |
| `comparison.md` | before/after table, calls per step, one-off indexing cost |
| `label_audit.json` | label check findings |
| `retrieval_eval.json` | search comparison |

## Labels

Four labels in `conversations.jsonl` are wrong. The file is left as given. Fixes, with reasons and
evidence, are in `evaluation/label_corrections.json`. `conversations_corrected.jsonl` is the corrected
copy, and every score can be reported on either set. See NOTES.md.
