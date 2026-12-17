"""Check the relationships and policy assumptions the service relies on, without fixing the files."""

import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from alcovia import schedule
from alcovia.store import progress_date, source


def indexed(file, key):
    rows = source(file)
    result = {r[key]: r for r in rows}
    assert len(result) == len(rows), f"Duplicate {key} in {file}"
    return result


def test_relationships_are_reciprocal():
    students = indexed("students", "student_id")
    parents = indexed("parents", "parent_id")
    coaches = indexed("coaches", "coach_id")
    assert {(sid, p) for sid, s in students.items() for p in s["parent_ids"]} == {
        (sid, pid) for pid, p in parents.items() for sid in p["student_ids"]
    }
    assert {(sid, s["coach_id"]) for sid, s in students.items()} == {
        (sid, cid) for cid, c in coaches.items() for sid in c["student_ids"]
    }
    assert all(s["status"] in {"active", "paused"} for s in students.values())


def test_records_link_to_students_and_dates_are_interpretable():
    students = indexed("students", "student_id")
    plans = indexed("roadmaps", "student_id")
    assert set(plans) == set(students) - {"ST015"}
    for log in indexed("progress_logs", "log_id").values():
        sid = log["student_id"].strip().upper()
        assert students[sid]["coach_id"] == log["logged_by"]
        assert progress_date(log["date"]) >= date.fromisoformat(students[sid]["joined_on"])

    sessions = {}
    for row in source("sessions"):
        assert row["student_id"] in students
        assert datetime.fromisoformat(row["start"]).tzinfo is not None
        assert row["duration_min"] > 0
        assert row["status"] in {"scheduled", "completed", "cancelled"}
        assert sessions.setdefault(row["session_id"], row) == row, row["session_id"]


def test_current_policy_matches_the_calendar_rules():
    meta = source("meta")
    now = datetime.fromisoformat(meta["now"])
    assert now.utcoffset() == now.astimezone(ZoneInfo(meta["timezone"])).utcoffset()
    faqs = indexed("faqs", "faq_id")
    versions = {}
    for row in faqs.values():
        assert row["audience"] in {"all", "internal"}
        updated = date.fromisoformat(row["updated_at"])
        assert updated <= now.date()
        key = row["audience"], row["question"].casefold().strip()
        history = versions.setdefault(key, {})
        assert updated not in history, f"Ambiguous FAQ versions for {key}"
        history[updated] = row["answer"]

    def current(example):
        history = versions["all", faqs[example]["question"].casefold().strip()]
        return history[max(history)]

    policy = current("F017")
    hours, limit = re.search(r"at least (\d+) hours.*up to (\d+) sessions a month", policy).groups()
    assert schedule.NOTICE == timedelta(hours=int(hours))
    assert schedule.MONTHLY_LIMIT == int(limit)
    start, end = schedule.BREAK_START, schedule.BREAK_END
    assert f"{start[1]} December to {end[1]} January" in current("F016")
    assert start[0] == 12 and end[0] == 1


def test_conflicting_copies_of_a_session_stop_startup(journal, monkeypatch):
    from alcovia import store

    def conflicting_source(name):
        rows = source(name)
        if name == "sessions":
            rows.append({**rows[0], "student_id": "ST015"})
        return rows

    monkeypatch.setattr(store, "source", conflicting_source)
    with pytest.raises(ValueError, match="Conflicting session"):
        store.Store(journal)


def test_latest_visible_faq_wins_even_when_older_record_is_last():
    from alcovia.faqs import search

    rows = list(reversed(source("faqs")))
    assert [row["faq_id"] for row in search(rows, "refund policy", "teen")] == ["F018"]
    assert [row["faq_id"] for row in search(rows, "reschedule", "parent")] == ["F017"]
