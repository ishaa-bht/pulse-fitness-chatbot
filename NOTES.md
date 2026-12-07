# Pulse Fitness reply engine: notes

**Eval, one command:** `python -m evaluation.eval --system engine --live` (60 messages, ~3 min,
~$0.015). Without `--live` it rescores saved outputs for free; `--labels corrected` uses the fixed
labels. All other commands are in the README.

## Results: all 60 messages, same harness

| | Baseline (mock mode) | Engine (original → corrected labels) |
|---|---|---|
| Model calls per message | 4.0 | **0.90** (6 messages use 0, 54 use 1) |
| Cost per message | ~$0.0044 (gpt-4o list price, estimated) | **$0.00023** billed ($0.014 in all) |
| Latency mean / p95 | not real in mock | 2.7s / 6.1s |
| Search: right KB doc found | 30/40 (75%) | **39/40 (98%)** |
| Lead precision (name, phone, branch) | placeholders | 1.00, 1.00, 1.00 |
| Lead recall (name, phone, branch) | placeholders | 7/7, 7/8 → **7/7**, 14/14 |
| Reply in the customer's script | placeholders | 60/60 |
| Correct refusal / refused an answerable question | placeholders | 11/13 → 12/14 / 3/41 → 2/40 |
| Grounded (replies with checkable facts) | placeholders | 50/53 by rule; the 3 flags are false alarms on hand review |

**What this proves.** A real baseline run failed: `baseline.py` never caps output tokens, so OpenRouter
reserves 16,384 per call and refused it (402) at my credit level. In mock mode only its calls, token
estimates and search are real. Proven: 78% fewer calls, and better search, mostly on Devanagari (6/12
to 12/12). Not proven: reply quality before vs after. Most of the cost gap is the model, not the design.

## Decisions and why

- **One model call per question; code for the rest.** `deepseek/deepseek-v4.1-flash-1017` on OpenRouter,
  temperature 0, returns JSON `{status, reply, citations}`. A fallback model is tried once on failure,
  so the worst case is 2 calls.
- **Checks before sending:** every number must be in the chunks, and an answer must cite one.
  Otherwise the customer gets a safe reply with the support contact, in their language.
- **Every message gets a reply,** and each result carries the label's own fields (`answer`,
  `kb_doc_ids`, `expected_reply_script`), so `results/engine_answers.jsonl` compares line by line
  with `conversations.jsonl`.
- **History:** the last 2 turns, not all of it. In the chat, earlier details are passed in, so the bot
  never asks twice for a phone.
- **Tracing:** one span per call (step, model, tokens, billed cost, latency).

## What I did not use a model for, and the numbers

- **Leads:** rules plus validation (97/98 mobile or 01 landline, Devanagari digits, numbers in words,
  business and bot numbers skipped). Precision 1.00 on all fields, full recall on corrected labels. The
  baseline spends a call per message on this, at temperature 0.7, unvalidated.
- **"Is there a question?"** A rule agrees with the labels on 60/60; 6 messages get a template reply
  with 0 calls.
- **Language and script:** letter counts plus a romanized-Nepali word list: 60/60 on expected script,
  60/60 replies in it. This replaces the baseline's detect, translate and shorten calls (120 of its 240).
- **Search:** BM25 over 51 heading-based chunks, plus a word list linking one word across scripts
  (sauna, सौना, souna). 75% to 98%, with 2,269 instead of 3,167 characters of KB text per question. No
  embeddings: each query would be a billed call, and BM25 already finds 39 of 40.
- **Scoring:** no model judge; every metric is a rule, tested on planted errors.

## How the eval measures

- **Leads:** per field; a wrong value is a false positive and a false negative, so a wrong phone scores
  worse than a missing one.
- **Groundedness:** every number, price, time, day and branch in the reply must be in the chunks it
  cites or the customer's message. Claims without these ("we have parking") are not checked.
- **Refusal:** label vs bot `kb_answerable` as a true/false/null table (56/60 agree, corrected), plus
  over-refusal (see below).
- **Cost:** billed per call and per step; provider errors counted apart (0 here).
- **One-off work:** the index builds in under 0.01s with 0 calls at start-up; re-run only when the KB changes.

## Label errors

Four, each confirmed by hand against `kb/` before changing anything.

1. **c009, found by the lead tests.** Running lead extraction on every labelled message, c009 failed:
   the label says phone `7781920334`, but the message calls it an order ID, and 77... is not a Nepali
   mobile or landline. Fix: phone = null.
2. **c030, the planted error, found by reading `conversations.jsonl`.** It is the only reference
   answer (1 of 41) with no `kb_doc_ids`. It asks how many days are left on membership PF-20481; the
   reference says "42 days left", but the KB has no member records. Fix: not answerable, no reference.
3. **c016, found by a label check script** I wrote after the first two (`evaluation/label_audit.py`,
   17 rules over every label). The reference quotes the NPR 1,000 fee from the pricing doc but cites
   only the corporate doc. Fix: add the pricing doc.
4. **c041, found by reading the KB.** The reference says Plus is NPR 4,500 a month; both pricing docs
   say 5,200. Fix: 5,200. The script had missed it because 3,500 + 1,000 = 4,500 passed as a total,
   so such totals now go to a hand check.

**What I did about them.** I did not edit `conversations.jsonl`: quietly changing the answer key would
make every score impossible to check. Each fix is its own entry in `evaluation/label_corrections.json`,
with the reason and evidence, and only approved fixes are applied. Every result is reported on both
label sets, so the effect is visible: phone recall 7/8 → 7/7, correct refusal 11/13 → 12/14, refusing
an answerable question 3/41 → 2/40.

## Things in the task that look wrong

- **Support hours:** `business_profile.json` says Sunday to Friday, `kb/25-contact.md` Monday to
  Friday. The KB is the source of truth, so the bot uses it.
- **A correct-refusal rate alone** rewards refusing everything, hence the over-refusal numbers.

## Where it breaks

- **Right doc, wrong piece:** c019 and c025 got the pricing and amenities docs, but not the table rows
  with the answer, so the bot said "not in KB". Doc-level search scores hide this.
- **Injection and discount demands** (c013, c055) get a safe "no" but are marked "answered", so they
  count as missed refusals.
- **Short answers:** 15 of the 22 replies that miss the reference are right but leave out extras (the
  registration fee, other branches' hours). "kaha kaha" (where) missed the locations doc (c042).
- **Metric limits:** the yes/no word check gave 5 false alarms; numbers in words ("three") don't match;
  c058's "Monday to Friday" for "weekdays" was flagged as ungrounded, but the KB's own opening and
  support hours use Monday to Friday as the weekday block. It just was not in the cited chunk.
- **Optimistic:** rules were tuned on the eval set; names need an introduction ("my name is"); only 1
  of 60 messages has history.
- **Latency:** 55% of output tokens are hidden reasoning, and calls went to 19 hosts (slowest: 9.7s).

## With another week

- A real baseline run, for reply quality before vs after.
- Fix the breaks above (bring a doc's matching table rows, send injection and discount demands to
  support), then re-run.
- Reasoning off, and other models, compared on cost per correct answer.
- A blind human review of both systems' replies, to check the rule metrics against a person, plus
  unseen questions from a Nepali speaker and a small multi-turn set.
