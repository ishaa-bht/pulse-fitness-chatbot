# Notes

To run the evaluation: `python -m evaluation.eval --system engine --live` (all 60 messages, about
3 minutes and $0.015). Without `--live` it rescores the saved outputs for free; `--labels corrected`
uses the corrected labels. Other commands are in the README.

## Results

Both systems were scored on all 60 messages with the same harness.

| | Baseline (mock mode) | Engine (original → corrected labels) |
|---|---|---|
| Model calls per message | 4.0 | **0.90** |
| Cost per message | ~$0.0044 (gpt-4o list price, estimated) | **$0.00023** (billed) |
| Latency, mean / p95 | not measured in mock mode | 2.7s / 6.1s |
| Correct KB document retrieved | 30/40 (75%) | **39/40 (98%)** |
| Lead precision (name, phone, branch) | placeholders | 1.00, 1.00, 1.00 |
| Lead recall (name, phone, branch) | placeholders | 7/7, 7/8 → 7/7, 14/14 |
| Reply in the customer's script | placeholders | 60/60 |
| Correct refusals | placeholders | 11/13 → 12/14 |
| Answerable questions refused | placeholders | 3/41 → 2/40 |
| Grounded replies | placeholders | 50/53 (all 3 flags were false alarms) |

The baseline could not run against a real model: `baseline.py` does not set `max_tokens`, so
OpenRouter reserves 16,384 output tokens per call and rejected it at my credit level (HTTP 402). In
mock mode only the call counts, token estimates and retrieval are real. So the table shows 78% fewer
calls and better retrieval (Devanagari 6/12 to 12/12), but not answer quality before and after. Most
of the cost difference comes from the model (gpt-4o vs DeepSeek), not the design.

## Decisions

The engine makes at most one model call per message and does everything else in code. The model
(`deepseek/deepseek-v4.1-flash-1017` via OpenRouter, temperature 0) returns JSON with a status, the
reply and the IDs of the chunks it used. If the call fails, one fallback model is tried.

Every number in a reply must appear in the retrieved chunks, and an answer must cite a chunk.
Otherwise the customer gets a fixed reply with the support contact, in their language. The prompt
gets only the last 2 turns of history. Every call is traced (step, model, tokens, billed cost,
latency), and each run writes `results/engine_answers.jsonl` in the same format as the labels.

## What I did not use a model for

**Lead extraction.** Rules, with phone validation from `business_profile.json` (97/98 mobiles, 01
landlines), Devanagari digits, numbers in words, and the business's and bot's own numbers skipped.
Precision is 1.00 on all three fields, with full recall on the corrected labels. The baseline uses a
model call for this, at temperature 0.7, with no validation.

**Messages without a question.** A rule looks for a question mark or a question word in any of the
three languages. Messages that only share details or say thanks get a template reply. It matches the
labels on all 60 messages, and the 6 messages without a question cost 0 calls.

**Language and script.** Letter counts plus a short list of romanized Nepali words. It picked the
right script for all 60 messages, and every reply was written in it. The baseline spent 120 of its
240 model calls on three jobs: detecting the language, translating the reply and shortening it. The
engine makes none of these calls.

**Retrieval.** BM25 over 51 chunks split by markdown headings, with a word list that links the same
term across scripts (sauna, सौना, souna). It finds a correct document for 39 of 40 questions (the
baseline: 30) and sends 2,269 characters of KB text per question instead of 3,167. No embeddings:
each query would be a billed call, and BM25 already finds 39 of 40.

**Scoring.** All metrics are computed by code, so results are reproducible and saved outputs can be
rescored at no cost. Because the dataset is small (60 messages, 25 KB documents), all flagged replies
and label mismatches were also reviewed manually against the KB. Unit tests inject known errors (wrong
price, invented time, flipped yes/no) to confirm each check catches them.

## How the evaluation works

- **Leads:** precision and recall per field. A wrong value counts as a false positive and a false
  negative, so a wrong phone number scores worse than a missing one.
- **Groundedness:** every number, price, time, day and branch in a reply must appear in the cited
  chunks or the customer's message. Other claims ("we have parking") are not checked.
- **Refusals:** the bot's `kb_answerable` (true, false or null) against the label (56/60 agree on
  corrected labels), plus refusals of questions the KB can answer.
- **Cost and indexing:** billed cost per call and per step. The BM25 index builds at start-up in under
  0.01 seconds with no model calls, and only needs rebuilding when the KB changes.

## Label errors

Four labels are wrong. I checked each against `kb/` before changing anything.

1. **c009**, found by the lead extraction tests. `7781920334` is labelled as a phone, but the message
   calls it an order ID and it matches no Nepali phone format. Fixed to null.
2. **c030**, the planted error, found by reading `conversations.jsonl`. It is the only reference answer
   with no `kb_doc_ids`. It asks how many days are left on a membership, and the reference says "42
   days left", but the KB has no member data. Fixed to not answerable.
3. **c016**, found by a label check script I wrote after the first two (`evaluation/label_audit.py`,
   17 rules). The reference quotes the NPR 1,000 fee from the pricing document but cites only the
   corporate document. Added the pricing document.
4. **c041**, found by reading the KB. The reference gives Plus as NPR 4,500 a month; the KB says 5,200.
   The script missed it because 3,500 + 1,000 = 4,500, so sums are now flagged for a manual check.

I did not edit `conversations.jsonl`, since changing the answer key without a record would make the
scores impossible to check. Each fix is recorded in `evaluation/label_corrections.json` with its
evidence, and results are reported on both label sets. The fixes move phone recall from 7/8 to 7/7,
correct refusals from 11/13 to 12/14, and refused answerable questions from 3/41 to 2/40.

## Problems with the task

- `business_profile.json` gives support hours as Sunday to Friday, `kb/25-contact.md` as Monday to
  Friday. The KB is the source of truth, so the bot uses the KB hours.
- A correct-refusal rate alone rewards a bot that refuses everything, so I also report refusals of
  answerable questions.

## Where it breaks

- Retrieval can find the right document but miss the part with the answer. In c019 and c025 it missed
  the table rows with the 12-month price and the sauna branches, so the bot said it did not know. The
  document-level score hides this. c042 ("kaha kaha chha?") also missed the locations document.
- A prompt injection (c013) and a discount demand (c055) got a safe refusal, but were marked as
  answered, so they count as missed refusals.
- Answers are often shorter than the reference: 15 of the 22 mismatches are correct but leave out
  details such as the registration fee.
- Some metric rules are too strict. The groundedness check flagged 3 correct replies ("3" vs "three",
  "Monday to Friday" for "weekdays"), and the manual check gave 5 false alarms.
- The scores are probably a little optimistic: the rules were written while looking at these messages,
  names are only found after phrases like "my name is", and only one message has history.
- Latency varies. More than half of the output tokens are hidden reasoning, and calls went to 19
  different providers. The slowest reply took 9.7 seconds.

## With another week

- Run the real baseline to compare answer quality before and after.
- Fix retrieval for long tables, mark injection and discount demands as not answerable, and re-run.
- Compare other models, and this one with reasoning off, on cost per correct answer.
- Add an LLM judge for what code checks cannot verify, such as claims without numbers and whether the
  reply answers the question, validated against a blind human review.
- Test on new questions from a Nepali speaker and on a few multi-turn conversations.
