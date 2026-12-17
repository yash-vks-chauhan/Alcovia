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
| Five reviewer scenarios | `uv run --locked pytest -v tests/test_review.py` |
| Service tests and branch coverage | `uv run --locked pytest -q --cov` |
| [AI agent evaluation](reports/agent-evaluation.md) and HTTP benchmark | `uv run --locked python -m evaluation --benchmark` |

Tests cover the [eight examples](data/sample_calls.json), all 33 identities, FAQ paraphrases, recovery and 1,000 scheduling cases across eight UTC offsets. The evaluation simulates agent calls without a model. Open `reports/agent-evaluation.html` for decisions and timings.

## Decisions from the data

- **Privacy.** Trust the app’s identity. Teens see themselves. Verify parent and coach links both ways. Filter before matching names because two students share “Aarav”. Refuse unknown and inaccessible IDs identically. Share only family summaries.
- **Evidence.** Deduplicate S057 and normalize dates and IDs. Preserve ST002’s conflicting dated accounts. A missing plan returns `not_found`. An empty progress history returns `[]`. Match subjects and facts against current, visible FAQs. Decline unsupported questions and clarify mixed topics.
- **Scheduling.** Use [the fixed IST clock](data/meta.json). Time overrides stale labels. Only unfiltered lists include cancellations. Linked callers may move active students’ upcoming sessions. Require seconds, an offset and 12 hours’ notice for both times. Allow three moves per student per request month (F017). Reject overlaps for student or mentor. Keep S068 visible but block new slots touching 30 Dec–3 Jan (F016).
- **State.** Run one worker. `actions_log.jsonl` records changes without sending messages. Reuse `Idempotency-Key` only for retries. It returns the old receipt, so reread the schedule. Restart replays the log and saves any torn final entry separately. `POST /reset` clears the shared log and restores the original state.
