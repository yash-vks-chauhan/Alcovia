"""Compare the HTTP service with a minute-by-minute calendar for the supplied season."""

import json
from datetime import date, datetime, timedelta, timezone
from random import Random

from alcovia.store import source


def minutes(start, length):
    # All fixture and generated starts are on whole minutes. Set intersection is
    # independent of the interval comparisons in the production scheduler.
    return {start + timedelta(minutes=i) for i in range(length)}


def expected_move(row, when, now, active, bookings):
    original = datetime.fromisoformat(row["start"])
    if row["status"] != "scheduled" or row["student_id"] not in active or original == when:
        return False
    if original - now < timedelta(hours=12) or when - now < timedelta(hours=12):
        return False
    requested = minutes(when, row["duration_min"])
    if any(date(2026, 12, 30) <= m.date() <= date(2027, 1, 3) for m in requested):
        return False
    for other, occupied in bookings:
        if other["session_id"] == row["session_id"]:
            continue
        shared = other["student_id"] == row["student_id"] or other["mentor_id"] == row["mentor_id"]
        if shared and requested & occupied:
            return False
    return True


def test_one_thousand_moves_across_eight_offsets(client, call, journal):
    rng = Random(20261221)
    offsets = (-480, -210, 0, 60, 330, 345, 600, 840)
    now = datetime.fromisoformat(source("meta")["now"])
    active = {s["student_id"] for s in source("students") if s["status"] == "active"}
    rows = source("sessions")
    scheduled = [r for r in rows if r["status"] == "scheduled"]
    bookings = [
        (r, minutes(datetime.fromisoformat(r["start"]), r["duration_min"])) for r in scheduled
    ]
    outcomes = set()
    for trial in range(1000):
        row = rng.choice(rows if trial % 5 == 0 else scheduled)
        # Exercise conflicts and exact adjacency as well as arbitrary free slots.
        if rng.choice((True, False)):
            neighbours = [
                r
                for r in scheduled
                if r["mentor_id"] == row["mentor_id"] or r["student_id"] == row["student_id"]
            ]
            anchor = datetime.fromisoformat(rng.choice(neighbours)["start"])
            when = anchor.astimezone(now.tzinfo) + timedelta(
                minutes=rng.choice((-45, -44, 0, 44, 45))
            )
        else:
            when = now + timedelta(minutes=rng.randrange(-720, 25 * 24 * 60))

        offset = offsets[trial % len(offsets)]
        value = when.astimezone(timezone(timedelta(minutes=offset))).isoformat()
        sid, session = row["student_id"], row["session_id"]
        expected = expected_move(row, when, now, active, bookings)
        assert client.post("/reset").json()["ok"]
        result = call("reschedule_session", sid, session_id=session, new_datetime=value)
        assert result["ok"] == expected, (trial, session, value, result)
        outcomes.add((offset, expected))

        rows_after = call("list_sessions", sid, student_id=sid)["data"]["sessions"]
        moved = next(r for r in rows_after if r["session_id"] == session)
        actual = datetime.fromisoformat(moved["start"])
        assert actual == (when if expected else datetime.fromisoformat(row["start"]))
        if expected:
            assert result["data"]["session"] == moved
            assert json.loads(journal.read_text())["result"] == result["data"]
        else:
            assert journal.read_bytes() == b""
    assert outcomes == {(offset, ok) for offset in offsets for ok in (True, False)}
