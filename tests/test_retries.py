import pytest
from fastapi.testclient import TestClient

from alcovia.main import create_app
from alcovia.store import source

KEY = {"Idempotency-Key": "first-attempt"}


@pytest.mark.parametrize(
    "action",
    [
        s
        for s in source("sample_calls")
        if s["tool"] in {"reschedule_session", "log_feedback", "escalate_to_coach"}
    ],
    ids=lambda item: item["tool"],
)
def test_retry_returns_the_original_receipt_even_after_restart(client, journal, action):
    path = "/tools/" + action["tool"]
    request = action["request"]
    original = client.post(path, json=request, headers=KEY).json()
    assert original["ok"]
    assert client.post(path, json=request, headers=KEY).json() == original
    with TestClient(create_app(journal)) as reopened:
        assert reopened.post(path, json=request, headers=KEY).json() == original
    assert len(journal.read_text().splitlines()) == 1


def test_retrying_an_older_move_returns_its_receipt_without_undoing_the_latest(client, journal):
    caller = {"caller_id": "P014", "role": "parent"}

    def move(api, when, key):
        args = {"session_id": "S005", "new_datetime": when}
        return api.post(
            "/tools/reschedule_session",
            json={**caller, "args": args},
            headers={"Idempotency-Key": key},
        ).json()["data"]["session"]

    first = "2026-12-28T17:30:00+05:30"
    second = "2026-12-28T18:30:00+05:30"
    a = move(client, first, "A")
    b = move(client, second, "B")
    assert a["start"] == first and b["start"] == second

    def check_retry(api):
        assert move(api, first, "A") == a
        request = {**caller, "args": {"student_id": "ST014", "status": "upcoming"}}
        rows = api.post("/tools/list_sessions", json=request).json()["data"]["sessions"]
        assert [row for row in rows if row["session_id"] == "S005"] == [b]
        assert len(journal.read_text().splitlines()) == 2

    check_retry(client)
    with TestClient(create_app(journal)) as reopened:
        check_retry(reopened)


def test_key_is_scoped_to_identity_and_cleared_on_reset(client, journal):
    def feedback(caller, text):
        return client.post(
            "/tools/log_feedback",
            headers=KEY,
            json={
                "caller_id": caller,
                "role": "parent",
                "args": {"student_id": "ST008", "text": text},
            },
        ).json()

    first = feedback("P006", "Go slower")
    assert first["ok"]
    assert feedback("P006", "Different")["error"]["code"] == "invalid_request"
    other = feedback("P007", "Go slower")
    assert other["ok"] and first != other
    assert len(journal.read_text().splitlines()) == 2
    client.post("/reset")
    # After a reset the key is forgotten: the same request is recorded again, not replayed.
    fresh = feedback("P006", "Go slower")
    assert fresh["ok"] and len(journal.read_text().splitlines()) == 1


def test_without_a_key_repeated_feedback_can_be_intentional(call, journal):
    def send():
        return call("log_feedback", "ST001", student_id="ST001", text="Too fast")["data"][
            "feedback"
        ]

    assert send()["feedback_id"] != send()["feedback_id"]
    assert len(journal.read_text().splitlines()) == 2


def test_failed_log_write_does_not_publish_a_schedule_change(client, journal, call):
    before = call("list_sessions", "P014", student_id="ST014")
    journal.mkdir()  # Simulate an unusable file, even if the test runner is root.
    sample = next(s for s in source("sample_calls") if s["tool"] == "reschedule_session")
    response = client.post("/tools/reschedule_session", json=sample["request"], headers=KEY)
    assert response.status_code == 503 and not response.json()["ok"]
    assert call("list_sessions", "P014", student_id="ST014") == before
    journal.rmdir()
    assert client.post("/tools/reschedule_session", json=sample["request"], headers=KEY).json()[
        "ok"
    ]
