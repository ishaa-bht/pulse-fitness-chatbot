# Before / after: baseline_mock vs engine

Labels: original. Before: git c4e3a70, 2026-12-07T16:46:11+00:00. After: git c4e3a70, model deepseek/deepseek-v4.1-flash-1017, 2026-12-07T16:38:20+00:00.

The before run is the baseline in mock mode: no model is called, so its replies and lead fields are placeholders. Only its call count, token estimate and search are real. Its cost is estimated at openai/gpt-4o list prices.

| | Before | After |
|---|---|---|
| Model calls per message | 4.0 (240 total) | 0.9 (54 total) |
| Tokens per message | 1,280 (estimated) | 1,497 |
| Cost per message | $0.00440 (list price estimate) | $0.00023 (billed) |
| Latency mean / p95 | placeholder (mock) | 2.706s / 6.107s |
| Search: right doc found | 30/40 (75%) | 39/40 (98%) |
| Lead precision (name, phone, branch) | placeholder (mock) | 1.00, 1.00, 1.00 |
| Lead recall (name, phone, branch) | placeholder (mock) | 7/7, 7/8, 14/14 |
| Reply in the expected script | placeholder (mock) | 60/60 (100%) |
| Correct refusal | placeholder (mock) | 11/13 (85%) |
| Refused an answerable question | placeholder (mock) | 3/41 (7%) |
| Grounded (replies with checkable facts) | placeholder (mock) | 50/53 (94%) |

## Calls per step: baseline_mock

| Step | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|
| extract_fields | 60 | 4,959 | 2,400 | $0.0364 |
| reply | 60 | 53,786 | 2,400 | $0.1585 |
| detect_language | 60 | 2,509 | 2,400 | $0.0303 |
| shorten | 35 | 3,500 | 1,400 | $0.0227 |
| translate | 25 | 2,475 | 1,000 | $0.0162 |

## Calls per step: engine

| Step | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|
| reply | 54 | 75,952 | 13,856 | $0.0139 |

## One-off work (outside the per-message budget)

Search index: 51 chunks from kb/, built in 0.006s with 0 model calls. It is rebuilt at start-up, so it only needs re-running when the KB changes.
