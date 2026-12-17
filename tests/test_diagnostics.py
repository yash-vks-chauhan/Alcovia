"""Local evaluator events must be separate from API responses and the action journal."""

import pytest
from fastapi.testclient import TestClient

from alcovia.main import create_app
from alcovia.store import source

SAMPLES = {row["tool"]: row["request"] for row in source("sample_calls")}


@pytest.fixture
def observe(journal):
    events = []
    with TestClient(create_app(journal, on_decision=events.append)) as api:

        def post(name, request, expected, **kwargs):
            response = api.post(f"/tools/{name}", json=request, **kwargs).json()
            outcome = "ok" if response["ok"] else response["error"]["code"]
            tool = name if name in SAMPLES else "unknown"
            assert events == [{"tool": tool, "outcome": outcome, "reason": expected}]
            events.clear()
            return response

        yield post


def test_sample_decisions_and_retries_do_not_expose_payloads(observe, journal):
    headers = {"Idempotency-Key": "private-retry-token"}
    actions = {
        "reschedule_session": "rescheduled",
        "escalate_to_coach": "task_created",
        "log_feedback": "feedback_recorded",
    }
    for name, request in SAMPLES.items():
        if name in actions:
            first = observe(name, request, actions[name], headers=headers)
            assert observe(name, request, "receipt_replayed", headers=headers) == first
        else:
            observe(name, request, "faq_matched" if name == "search_faqs" else "read")
    changed = {"student_id": "ST010", "text": "Another private message"}
    observe(
        "log_feedback",
        {**SAMPLES["log_feedback"], "args": changed},
        "key_conflict",
        headers=headers,
    )
    assert len(journal.read_text().splitlines()) == 3
    assert "feedback_recorded" not in journal.read_text()


def test_unknown_tool_names_and_rejected_inputs_are_never_copied(observe):
    identity = SAMPLES["list_students"]
    observe("a-private-name", identity, "unknown_tool")
    observe("list_students", {**identity, "caller_id": "private-id"}, "unknown_identity")
    observe("list_students", {"extra": "private-data"}, "invalid_envelope")
    observe("get_progress", identity, "missing_args")
    observe("get_progress", {**identity, "args": {"student_id": None}}, "invalid_args")
    observe("get_progress", {**identity, "args": {"student_id": "ST009"}}, "outside_scope")
    dates = {"student_id": "ST001", "from": "2026-02-30"}
    observe("get_progress", {**identity, "args": dates}, "invalid_date_range")
    missing = {"caller_id": "P015", "role": "parent", "args": {"student_id": "ST015"}}
    observe("get_roadmap", missing, "roadmap_missing")
    for query, reason in [
        ("What is the escalation SLA?", "faq_no_answer"),
        ("What is the price of a workshop?", "faq_no_answer"),
        ("Payment methods and refunds", "faq_ambiguous"),
    ]:
        observe("search_faqs", {**identity, "args": {"query": query}}, reason)


def test_schedule_decisions_do_not_disclose_which_party_has_a_conflict(observe):
    def move(caller, session, when, reason):
        role = "teen" if caller.startswith("ST") else "parent"
        args = {"session_id": session, "new_datetime": when}
        observe("reschedule_session", {"role": role, "caller_id": caller, "args": args}, reason)

    move("ST001", "S001", "2026-12-26T15:30:00+05:30", "slot_conflict")  # mentor
    move("P004", "S003", "2026-12-24T17:30:00+05:30", "slot_conflict")  # student
    slot = "2026-12-28T17:30:00+05:30"
    move("ST013", "S061", slot, "paused_enrolment")
    move("P008", "S007", slot, "notice_period")
    move("P005", "S009", slot, "not_upcoming")
    move("P014", "S005", "2026-12-29T16:30:00+05:30", "unchanged_time")
    move("P014", "S005", "2026-12-31T17:30:00+05:30", "blocked_dates")
    move("P014", "S005", "tomorrow", "invalid_datetime")
    move("P014", "S005", "2026-12-28T17:30:00", "missing_offset")
    for day in (23, 24, 25):
        move("P014", "S005", f"2026-12-{day}T09:00:00+05:30", "rescheduled")
    move("P014", "S005", slot, "monthly_limit")


def test_only_tool_calls_emit_events_even_on_storage_failure(journal):
    events = []
    with TestClient(create_app(journal, on_decision=events.append)) as api:
        api.get("/tools")
        api.get("/docs")
        api.post("/reset")
        journal.unlink()
        journal.mkdir()
        assert api.post("/reset").status_code == 503
        response = api.post("/tools/log_feedback", json=SAMPLES["log_feedback"])
        assert response.status_code == 503
        assert events == [
            {"tool": "log_feedback", "outcome": "invalid_request", "reason": "storage_unavailable"}
        ]


def test_broken_observer_does_not_change_success_or_refusal(journal, caplog):
    def broken(event):
        event.clear()
        raise RuntimeError("private callback failure")

    with TestClient(create_app(journal, on_decision=broken)) as api:
        sample = SAMPLES["reschedule_session"]
        first = api.post("/tools/reschedule_session", json=sample).json()
        assert first["ok"] and set(first) == {"ok", "data"}
        second = api.post("/tools/reschedule_session", json=sample).json()
        assert second["error"]["code"] == "invalid_request"
        assert set(second["error"]) == {"code", "message"}
        assert len(journal.read_text().splitlines()) == 1
    assert "private callback failure" not in caplog.text
