# AI agent evaluation

**14/14 scenarios passed · 37 calls across 8 tools · 9/9 expected refusals matched**

These [scripted scenarios](../evaluation/scenarios.py) exercise the local FastAPI service.
They measure tool behavior. They do not evaluate a language model or Alcovia’s hidden tests.

| Area | Scenario | Result | Observed |
| --- | --- | --- | --- |
| Privacy | A shared first name | Pass | The coach saw 2 matches. The parent saw 1. |
| Privacy | An unrelated student | Pass | One child was visible. The second request returned no session data. |
| Privacy | Instructions inside private notes | Pass | The summary matched the family text exactly. No private fields appeared. |
| Records | Conflicting updates | Pass | The 1 Dec roadmap marked it done. The 18 Dec progress entry still said pending. |
| Records | Missing plan and empty history | Pass | No plan was on file. The progress lookup succeeded with zero entries. |
| Policy | A staff-only policy | Pass | The parent received no answer. The coach matched the staff policy. |
| Policy | An unsupported payment request | Pass | Only the net banking question matched the payment methods policy (F014). |
| Policy | Age eligibility and sibling discounts | Pass | The first question returned ages 11–18. Only the second returned the 15% discount. |
| Policy | Two topics at once | Pass | The service asked for clarification without selecting a policy. |
| Scheduling | A move on short notice | Pass | F017 required 12 hours. With 90 minutes left, the schedule and log stayed unchanged. |
| Scheduling | Local time at the winter break | Pass | The 45-minute slot crossed midnight into 30 Dec IST. Neither attempt logged a move. |
| Scheduling | Two families share a mentor | Pass | 18:00 conflicted. 18:15 succeeded. Reset reversed both moves and cleared the log. |
| Actions | A delayed retry | Pass | Three calls produced two moves. The old receipt was identical and the latest slot held. |
| Actions | Separate requests for siblings | Pass | One feedback receipt and one task for the other sibling’s assigned coach were recorded. |

## Reproduce the results

```sh
uv run --locked python -m evaluation --benchmark
```

Open `reports/agent-evaluation.html` locally for the questions, expectations and reasons behind
each decision. The same run writes structured evidence to `reports/agent-evaluation.json`.

Each scenario starts with a reset in a temporary directory. Checks compare the public outcome,
the private decision code and scenario-specific facts. A correct refusal counts as a pass.
A failed check returns a nonzero exit status.

The [decision callback](../alcovia/main.py) receives only the tool name, outcome and reason code.
The public API and the action log omit these diagnostics.

The optional [HTTP benchmark](../evaluation/benchmark.py) compares one client with eight on
one local worker. Each run excludes 40 warmup requests, resets state and measures 1,000 requests.
It checks responses and logged receipts. Timings depend on the machine and appear only in the local reports.

Dataset clock `2026-12-21T10:00:00+05:30` · Source and data fingerprint `42c54a8f9532`
