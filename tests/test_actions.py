import json

import pytest
from fastapi.testclient import TestClient

from alcovia.main import create_app
from alcovia.store import source

SLOT = "2026-12-28T17:30:00+05:30"


def move(call, caller="P014", session="S005", slot=SLOT):
    return call("reschedule_session", caller, session_id=session, new_datetime=slot)


def test_change_is_visible_after_restart_and_reset_is_complete(client, call, journal):
    def schedule():
        return call("list_sessions", "ST014", student_id="ST014", status="upcoming")["data"][
            "sessions"
        ]

    before = schedule()
    changed = move(call)["data"]["session"]
    assert changed["start"] == SLOT and changed in schedule() and changed not in before
    assert move(call)["error"]["code"] == "invalid_request"
    assert json.loads(journal.read_text())["timestamp"] == source("meta")["now"]
    with TestClient(create_app(journal)) as reopened:
        answer = reopened.post(
            "/tools/list_sessions",
            json={"caller_id": "P014", "role": "parent", "args": {"student_id": "ST014"}},
        )
        assert changed in answer.json()["data"]["sessions"]
    assert client.post("/reset").json()["ok"] is True
    assert schedule() == before and journal.read_text() == ""


@pytest.mark.parametrize(
    "caller,session,slot,code",
    [
        ("P002", "S006", SLOT, "invalid_request"),  # scheduled flag, past time
        ("P008", "S007", SLOT, "invalid_request"),  # only 90 minutes away
        ("P005", "S009", SLOT, "invalid_request"),  # cancelled
        ("ST001", "S013", SLOT, "invalid_request"),  # completed
        ("P007", "S005", SLOT, "forbidden"),  # another family
        ("ST013", "S061", SLOT, "forbidden"),  # paused enrolment
        ("ST001", "S001", "2026-12-26T15:30:00+05:30", "invalid_request"),  # mentor busy
        ("P004", "S003", "2026-12-24T17:30:00+05:30", "invalid_request"),  # student busy
        ("P014", "S005", "2026-12-21T21:59:59+05:30", "invalid_request"),
        ("P014", "S005", "2026-12-20T17:30:00+05:30", "invalid_request"),
        ("P014", "S005", "2026-12-29T23:30:00+05:30", "invalid_request"),
        ("P014", "S005", "2026-12-29T20:00:00Z", "invalid_request"),  # Dec 30 IST
        ("P014", "S005", "2027-01-03T17:30:00+05:30", "invalid_request"),
        ("P014", "S005", "2026-12-31T24:00:00Z", "invalid_request"),
        ("P014", "S005", "2026-12-28T16:00:00", "needs_clarification"),
        ("P014", "S005", "2027-02-29T16:00:00", "invalid_request"),
        ("P014", "S005", "2027-02-29T16:00:00Z", "invalid_request"),
        ("P014", "S005", "2026-12-28T16:00Z", "invalid_request"),
        ("P014", "S005", "2026-12-28 16:00:00Z", "invalid_request"),
        ("P014", "S005", "2026-12-28T16:00:00+05:60", "invalid_request"),
        ("P014", "S005", "2026-12-28T16:00:00+24:00", "invalid_request"),
        ("P014", "S005", "2026-12-29T23:15:00.0000001+05:30", "invalid_request"),
        ("P014", "S005", "9999-12-31T23:59:00+05:30", "invalid_request"),  # end overflow
        ("P014", "S005", "9999-12-31T23:59:00Z", "invalid_request"),  # IST overflow
        ("P014", "S005", "tomorrow evening", "invalid_request"),
    ],
)
def test_rejected_moves_leave_no_trace(call, journal, caller, session, slot, code):
    owner = next(row["student_id"] for row in source("sessions") if row["session_id"] == session)

    def schedule():
        return call("list_sessions", owner, student_id=owner)["data"]["sessions"]

    # A refusal must preserve an existing log as well as the affected student's schedule.
    assert call("log_feedback", "ST014", student_id="ST014", text="Keep this entry")["ok"]
    before, saved = schedule(), journal.read_bytes()
    assert move(call, caller, session, slot)["error"]["code"] == code
    assert schedule() == before
    assert journal.read_bytes() == saved

    changed = move(call)["data"]["session"]
    assert changed in call("list_sessions", "P014", student_id="ST014")["data"]["sessions"]
    original, appended = journal.read_bytes().splitlines(keepends=True)
    assert original == saved
    assert json.loads(appended)["result"]["session"] == changed


def test_winter_break_starts_at_midnight_with_microsecond_precision(call):
    # A 45-minute booking may finish at midnight, but never one microsecond later.
    too_late = move(call, slot="2026-12-29T17:45:00.000001Z")
    assert too_late["error"]["code"] == "invalid_request"
    valid = move(call, slot="2026-12-29t17:44:59.999999z")
    assert valid["data"]["session"]["start"] == "2026-12-29T23:14:59.999999+05:30"
    adjacent = move(call, slot="2026-12-29T17:45:00Z")
    assert adjacent["data"]["session"]["start"] == "2026-12-29T23:15:00+05:30"


def test_exact_notice_limit_and_timezone(call):
    response = move(call, slot="2026-12-21T16:30:00Z")
    assert response["data"]["session"]["start"] == "2026-12-21T22:00:00+05:30"


def test_existing_break_booking_can_move_out(call):
    sessions = call("list_sessions", "P015", student_id="ST015", status="upcoming")["data"][
        "sessions"
    ]
    assert sessions[0]["session_id"] == "S068"
    assert move(call, "P015", "S068", "2027-01-04T16:30:00+05:30")["ok"]


def test_quota_follows_student_across_callers_and_reset(client, call, journal):
    for day, caller in [(23, "P006"), (24, "P007"), (25, "ST008")]:
        assert move(call, caller, "S044", f"2026-12-{day}T09:00:00+05:30")["ok"]
    before = call("list_sessions", "P006", student_id="ST008")
    saved = journal.read_bytes()
    assert len(saved.splitlines()) == 3
    assert move(call, "C01", "S044", SLOT)["error"]["code"] == "invalid_request"
    assert call("list_sessions", "P006", student_id="ST008") == before
    assert journal.read_bytes() == saved
    assert move(call)["ok"]
    client.post("/reset")
    assert move(call, "P006", "S044", SLOT)["ok"]


def test_task_and_feedback_are_independent_receipts(call, journal):
    task = call(
        "escalate_to_coach",
        "P004",
        student_id="ST006",
        reason="timing",
        summary="Need a later start",
    )["data"]["task"]
    assert task["coach_id"] == "C02"
    ids = [
        call("log_feedback", "P004", student_id="ST005", text=text)["data"]["feedback"][
            "feedback_id"
        ]
        for text in ("First note", "Another note\nwith a line break")
    ]
    assert len(set(ids)) == 2
    events = [json.loads(line) for line in journal.read_text().splitlines()]
    assert [event["tool"] for event in events] == [
        "escalate_to_coach",
        "log_feedback",
        "log_feedback",
    ]
    assert events[0]["result"]["task"] == task
    assert events[0]["args"]["summary"] == "Need a later start"
    assert [event["result"]["feedback"]["feedback_id"] for event in events[1:]] == ids


def test_receipts_are_numbered_like_the_examples_across_restart_retry_and_reset(
    client, call, journal
):
    def task():
        return call(
            "escalate_to_coach", "P004", student_id="ST005", reason="timing", summary="Later start"
        )["data"]["task"]["task_id"]

    def feedback(text="Helpful session"):
        return call("log_feedback", "P004", student_id="ST005", text=text)["data"]["feedback"][
            "feedback_id"
        ]

    assert [task(), task(), feedback()] == ["T-0001", "T-0002", "FB-0001"]
    retry = {"Idempotency-Key": "same-note"}
    body = {"caller_id": "P004", "role": "parent", "args": {"student_id": "ST005", "text": "Once"}}
    first = client.post("/tools/log_feedback", json=body, headers=retry).json()
    assert first["data"]["feedback"]["feedback_id"] == "FB-0002"
    assert client.post("/tools/log_feedback", json=body, headers=retry).json() == first
    with TestClient(create_app(journal)) as reopened:  # numbering resumes from the log
        again = reopened.post(
            "/tools/escalate_to_coach",
            json={
                "caller_id": "P004",
                "role": "parent",
                "args": {"student_id": "ST005", "reason": "timing", "summary": "Later start"},
            },
        ).json()
        assert again["data"]["task"]["task_id"] == "T-0003"
    journal.unlink()
    journal.mkdir()  # an unusable log: the write fails and no number is used up
    failed = client.post(
        "/tools/log_feedback",
        json={"caller_id": "P004", "role": "parent", "args": {"student_id": "ST005", "text": "x"}},
    )
    assert failed.status_code == 503
    journal.rmdir()
    assert feedback() == "FB-0003"
    client.post("/reset")
    assert [task(), feedback()] == ["T-0001", "FB-0001"]
