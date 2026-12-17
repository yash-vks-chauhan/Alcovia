# Alcovia assistant tools

From the project root, use [uv](https://docs.astral.sh/uv/) and Python 3.11+.

```sh
uv run --locked uvicorn alcovia.main:create_app --factory
```

Or run `docker compose up --build`. In [Swagger](http://127.0.0.1:8000/docs), match the tool and example. [GET /tools](http://127.0.0.1:8000/tools) lists all eight tool schemas.

```text
POST /tools/{name} → Validate caller, arguments and access
                     ├─ Read   → Return allowed fields
                     └─ Action → Check rules → Append log → Apply change
```

| Check | Run with uv |
| --- | --- |
| Five end-to-end scenarios | `uv run --locked pytest -v tests/test_review.py` |
| All tests with service coverage | `uv run --locked pytest -q --cov` |
| [AI agent evaluation](reports/agent-evaluation.md) and HTTP benchmark | `uv run --locked python -m evaluation --benchmark` |

Tests cover the [eight examples](data/sample_calls.json), all 33 identities, [46 regression cases](tests/test_review_regressions.py) and 1,000 moves across eight UTC offsets. The evaluation simulates agent calls without a model. Open `reports/agent-evaluation.html` for decisions and timings.

## Decisions from the data

- **Privacy.** Trust the app’s identity. Teens see themselves. Verify parent and coach links both ways. Filter before matching names because two students share “Aarav”. Refuse unknown and inaccessible IDs identically. Share only family summaries.
- **Records.** Deduplicate S057 and normalize dates and IDs. Preserve ST002’s conflicting dated accounts. A missing plan returns `not_found`. Empty progress returns `[]`.
- **FAQs.** Use the latest visible policy. Check the requested fact and qualifiers such as support channel. Ask about mixed topics. These English rules can decline unfamiliar wording.
- **Scheduling.** Use [the fixed IST clock](data/meta.json) over stale labels. Only unfiltered lists include cancellations. Linked callers may move active students’ upcoming sessions. Require seconds, an offset and 12 hours’ notice for both times. Allow three moves per student per request month (F017). Reject student or mentor overlaps. Keep S068 visible but block new slots touching 30 Dec–3 Jan (F016).
- **State.** One worker writes `actions_log.jsonl` without sending messages. Reuse `Idempotency-Key` only for retries. Reread the schedule after an old receipt. Failed appends roll back. If rollback fails, writes stop until recovery or reset. Restart replays the log and isolates a torn tail. `POST /reset` clears the log and restores the dataset.
