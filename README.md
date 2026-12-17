# Alcovia assistant tools

Eight HTTP tools for teens, parents and coaches. Run from the repository root with [uv](https://docs.astral.sh/uv/) and Python 3.11+.

```sh
uv run --locked uvicorn alcovia.main:create_app --factory
```

Open [GET /tools](http://127.0.0.1:8000/tools) for argument schemas. Run `uv run --locked pytest -q` for the tests. Each test uses a separate log.

```sh
curl -s http://127.0.0.1:8000/tools/list_students -H 'Content-Type: application/json' \
  -d '{"caller_id":"P004","role":"parent","args":{}}'
```

### Decisions from the data

- **Access.** The app supplies a trusted identity. Teens see themselves. Parents and coaches need matching links in both records. Filter before matching names because two students share “Aarav”. Unknown and inaccessible IDs produce the same refusal. Only family summaries leave the service, even when a private note looks like an instruction.
- **Evidence.** Collapse identical S057 rows, normalize stored dates and student IDs, and preserve conflicting dated sources. ST002’s roadmap says done while a newer entry says pending. A missing roadmap returns `not_found`. An empty date range returns an empty list. FAQs use the latest visible version per question, with internal answers limited to coaches.
- **Time.** Use only `meta.json` (21 Dec 2026, 10 am IST). A past “scheduled” row is past. Cancellations appear only in unfiltered lists. Require an explicit offset for moves. F017 implies 12 hours’ notice for both times and three successful moves per student per IST calendar month of the request.
- **Scheduling.** Any linked caller can move an active student’s upcoming session. Reject overlaps for either participant and new slots touching 30 Dec–3 Jan (F016). Adjacent slots are fine. Keep S068 visible and allow moving it out of the break. Paused students can still read, give feedback and request help.
- **State.** Use one local worker. A lock covers checking, logging and applying each change. Successful actions append to `actions_log.jsonl`. Moves replay on restart. Tasks and feedback stay in the log without external delivery. `POST /reset` restores the supplied data and clears the log. Keep this synthetic service local because identities and reset are supplied by the test harness.
