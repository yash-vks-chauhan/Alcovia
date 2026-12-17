# Alcovia assistant tools

Eight HTTP tools for teens, parents and coaches. From the repo root, start one local server with [uv](https://docs.astral.sh/uv/) and Python 3.11+.

```sh
uv run --locked uvicorn alcovia.main:create_app --factory
```

With Docker, run `docker compose up --build`. Open [interactive docs](http://127.0.0.1:8000/docs), select the same tool and example, then execute. [GET /tools](http://127.0.0.1:8000/tools) describes each argument schema.

| Check | Command |
| --- | --- |
| Five reviewer scenarios | `uv run --locked pytest -v tests/test_review.py` |
| All 33 identities and the eight [examples](data/sample_calls.json) | `uv run --locked pytest -q` |

## Decisions from the data

- **Access.** Trust the app’s caller ID and role. Teens see themselves. Parent and coach links must agree in both directions. Filter before matching names because two students share “Aarav”. Unknown and inaccessible IDs give the same refusal. Sessions expose only family summaries, even when a private note looks like an instruction.
- **Records.** Collapse the identical S057 rows. Normalize mixed dates and stored IDs. Keep dated evidence separate when ST002’s roadmap says done and a later log says pending. A missing roadmap returns `not_found`. An empty progress range returns a list with no entries.
- **FAQs.** Match questions and common paraphrases against the latest visible versions. Only coaches see internal policies. Ask for clarification on multiple topics. Unmatched questions get `not_found`.
- **Schedule.** Use `meta.json` for now and IST. Past “scheduled” rows count as past. Cancellations appear only in unfiltered lists. Any linked caller may move an active student’s upcoming session. Require an offset, 12 hours’ notice for both times and at most three moves per student in the month of the request (F017). Reject overlaps for either participant. Allow adjacent slots. Keep S068 visible and block new moves into 30 Dec–3 Jan (F016).
- **Actions.** One worker serializes decisions and appends successful actions to `actions_log.jsonl`. Restart replays the log. An optional `Idempotency-Key` header lets the same caller retry an action for its original receipt. Tasks and feedback stay local. `POST /reset` clears the log, receipts and changes. Keep this demo local because callers supply identities and reset affects everyone.
