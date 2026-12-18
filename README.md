# Alcovia assistant tools

From the project root, use [uv](https://docs.astral.sh/uv/) and Python 3.11+.

```sh
uv run --locked uvicorn alcovia.main:create_app --factory
```

Or run `docker compose up --build`. Open [the website](http://127.0.0.1:8000) to use Alcovia as a family or coach would. In [Swagger](http://127.0.0.1:8000/docs), match the tool and example. [GET /tools](http://127.0.0.1:8000/tools) lists all eight tool schemas.

```text
POST /tools/{name} → Validate caller, arguments and access
                     ├─ Read   → Return allowed fields
                     └─ Action → Check rules → Append log → Apply change
```

| Check | Run with uv |
| --- | --- |
| Five end-to-end scenarios | `uv run --locked pytest -v tests/test_review.py` |
| Website routes, offered times, wording and retries | `uv run --locked pytest -v tests/test_website.py` |
| All tests with service coverage | `uv run --locked pytest -q --cov` |
| [AI agent evaluation](reports/agent-evaluation.md) and HTTP benchmark | `uv run --locked python -m evaluation --benchmark` |

Tests cover the [eight examples](data/sample_calls.json), all 33 identities, [46 regression cases](tests/test_review_regressions.py) and 1,000 moves across eight UTC offsets. The evaluation simulates agent calls without a model. Open `reports/agent-evaluation.html` for decisions and timings.

## Website

![The parent view: one sentence about today, with each goal as a trail up a mountain](docs/website.jpg)

The page at `/` introduces the programme, then opens the app as any of the 33 identities. Start with [a parent](http://127.0.0.1:8000/#P004), [a teen](http://127.0.0.1:8000/#ST006) or [a coach](http://127.0.0.1:8000/#C01), and use the name at the top right to switch. It opens on a short title sequence: the mark is drawn as a route while a count follows the real loading, the range is surveyed as a contour map, and the map becomes the mountain. The page is a climb told by scrolling: each chapter holds still while its words come into focus and the camera moves on. Each view of the app opens with one sentence about what matters today, and every underlined word leads to the action behind it.

- **Same rules.** `web/` is plain HTML, CSS and JavaScript modules with no build step. It calls the eight tools, so every rule below applies to it.
- **Two extra reads.** `alcovia/website.py` lists the demo identities and the starts `reschedule_session` would accept. The picker never offers a time the service would refuse. Neither read is part of the tool schema.
- **Retries.** After a lost or unreadable reply, trying again reuses the same `Idempotency-Key`.
- **Own files only.** A content security policy refuses inline code and other origins. Text from the service is never treated as markup.
- **Reach.** Keyboard, touch, screen readers and reduced motion are supported. With reduced motion the title sequence is skipped. Without WebGL 2, a still picture replaces the live mountain.
- **Credits.** The scroll effects and several controls adapt [Vue Bits](https://vue-bits.dev): Scroll Float, Scroll Reveal, Scroll Velocity, Option Wheel and others. See the [notices](web/THIRD-PARTY.txt) and [how the landscapes are made](web/landscapes/README.md).

## Decisions from the data

- **Privacy.** Trust the app’s identity. Teens see themselves. Verify parent and coach links both ways. Filter before matching names because two students share “Aarav”. Refuse unknown and inaccessible IDs identically. Share only family summaries.
- **Records.** Deduplicate S057 and normalize dates and IDs. Preserve ST002’s conflicting dated accounts. A missing plan returns `not_found`. Empty progress returns `[]`.
- **FAQs.** Use the latest visible policy. Check the requested fact and qualifiers such as support channel. Ask about mixed topics. These English rules can decline unfamiliar wording.
- **Scheduling.** Use [the fixed IST clock](data/meta.json) over stale labels. Only unfiltered lists include cancellations. Linked callers may move active students’ upcoming sessions. Require seconds, an offset and 12 hours’ notice for both times. Allow three moves per student per request month (F017). Reject student or mentor overlaps. Keep S068 visible but block new slots touching 30 Dec–3 Jan (F016).
- **State.** One worker writes `actions_log.jsonl` without sending messages. Reuse `Idempotency-Key` only for retries. Reread the schedule after an old receipt. Failed appends roll back. If rollback fails, writes stop until recovery or reset. Restart replays the log and isolates a torn tail. `POST /reset` clears the log and restores the dataset.
