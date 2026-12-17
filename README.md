# Alcovia assistant tools

Start the service from the project root with [uv](https://docs.astral.sh/uv/) and Python 3.11+.

```sh
uv run --locked uvicorn alcovia.main:create_app --factory
```

Docker users can run `docker compose up --build`. Open [Swagger](http://127.0.0.1:8000/docs) and select the same tool and example. [GET /tools](http://127.0.0.1:8000/tools) lists the eight tools and their argument schemas.

```text
POST /tools/{name} → Validate caller, arguments and access
                     ├─ Read   → Return allowed fields
                     └─ Action → Check rules → Append log → Apply change
```

| Check | Run with uv |
| --- | --- |
| Five reviewer scenarios | `uv run --locked pytest -v tests/test_review.py` |
| All checks with branch coverage | `uv run --locked pytest -q --cov` |

Tests cover the [eight examples](data/sample_calls.json), source consistency, all 33 identities, FAQ paraphrases, recovery and 1,000 reproducible scheduling cases across eight UTC offsets.

## Decisions from the data

- **Privacy.** Trust the app’s identity. Teens see themselves. Parent and coach links must agree in both directions. Filter before matching names because two students share “Aarav”. Unknown and inaccessible IDs get the same refusal. Only family summaries appear in sessions.
- **Evidence.** Collapse identical S057 rows and normalize stored dates and IDs. Keep ST002’s conflicting roadmap and progress entries with their dates. A missing plan returns `not_found`. No progress returns an empty list. Match FAQ subjects and facts against the latest visible versions. Decline unsupported questions and clarify mixed topics.
- **Scheduling.** Use [the fixed IST clock](data/meta.json). Time overrides stale status. Cancellations appear only in unfiltered lists. Linked callers may move active students’ upcoming sessions. Require seconds, an offset and 12 hours’ notice for both times. Allow three moves per student per request month (F017). Reject overlaps for student or mentor. Keep S068 visible but block new slots touching 30 Dec–3 Jan (F016).
- **State.** Keep one local worker. `actions_log.jsonl` records changes without sending messages. Reuse `Idempotency-Key` only for retries. It returns the old receipt, so reread the schedule. Restart replays the log and isolates an interrupted last write. `POST /reset` clears the shared log and restores the original state.
