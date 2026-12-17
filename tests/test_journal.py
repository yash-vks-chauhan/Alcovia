"""Recovery must preserve the committed prefix and evidence of an interrupted append."""

import json

import pytest
from fastapi.testclient import TestClient

from alcovia.main import create_app
from alcovia.store import source

MOVE = next(s["request"] for s in source("sample_calls") if s["tool"] == "reschedule_session")
FEEDBACK = next(s["request"] for s in source("sample_calls") if s["tool"] == "log_feedback")


@pytest.mark.parametrize("tail", [b'{"tool":"log_feed', b'{"args":{"text":"\xe2\x82'])
def test_restart_quarantines_only_the_incomplete_tail(journal, caplog, tail):
    with TestClient(create_app(journal)) as api:
        move = api.post("/tools/reschedule_session", json=MOVE).json()["data"]["session"]
    prefix = journal.read_bytes()
    journal.write_bytes(prefix + tail)

    with TestClient(create_app(journal)) as api:
        request = {**MOVE, "args": {"student_id": "ST014"}}
        assert move in api.post("/tools/list_sessions", json=request).json()["data"]["sessions"]
        assert journal.read_bytes() == prefix
        (backup,) = journal.parent.glob("actions_log.jsonl.damaged-*")
        assert backup.read_bytes() == tail
        assert backup.name in caplog.text
        assert api.post("/tools/log_feedback", json=FEEDBACK).json()["ok"]
    assert [json.loads(line)["tool"] for line in journal.read_bytes().splitlines()] == [
        "reschedule_session",
        "log_feedback",
    ]


def test_complete_record_missing_its_final_newline_is_kept(journal):
    with TestClient(create_app(journal)) as api:
        assert api.post("/tools/log_feedback", json=FEEDBACK).json()["ok"]
    original = journal.read_bytes()
    journal.write_bytes(original.rstrip(b"\r\n"))
    with TestClient(create_app(journal)) as api:
        assert api.post("/tools/reschedule_session", json=MOVE).json()["ok"]
    lines = journal.read_bytes().splitlines()
    assert len(lines) == 2 and lines[0] == original.splitlines()[0]
    assert json.loads(lines[1])["tool"] == "reschedule_session"
    assert not list(journal.parent.glob("actions_log.jsonl.damaged-*"))


@pytest.mark.parametrize("broken", [b'{"partial"', b'{"tool":"unknown"}'])
def test_corrupt_middle_record_stops_replay_and_leaves_log_untouched(journal, broken):
    with TestClient(create_app(journal)) as api:
        assert api.post("/tools/log_feedback", json=FEEDBACK).json()["ok"]
    valid = journal.read_bytes()
    damaged = valid + broken + b"\n" + valid
    journal.write_bytes(damaged)
    with pytest.raises(ValueError, match="line 2"):
        create_app(journal)
    assert journal.read_bytes() == damaged
    assert not list(journal.parent.glob("actions_log.jsonl.damaged-*"))


def test_failed_backup_leaves_interrupted_bytes_in_place(journal, monkeypatch):
    def fail_backup(**kwargs):
        raise OSError("no space")

    journal.write_bytes(b'{"partial"')
    monkeypatch.setattr("alcovia.store.NamedTemporaryFile", fail_backup)
    with pytest.raises(OSError, match="no space"):
        create_app(journal)
    assert journal.read_bytes() == b'{"partial"'


def test_a_complete_but_invalid_receipt_stops_replay(journal):
    data = b'{"tool":"log_feedback","result":{"feedback":null}}\n'
    journal.write_bytes(data)
    with pytest.raises(ValueError, match="line 1"):
        create_app(journal)
    assert journal.read_bytes() == data
    assert not list(journal.parent.glob("actions_log.jsonl.damaged-*"))


@pytest.mark.parametrize(
    "tool,field,bad",
    [
        ("log_feedback", "result.feedback", {}),
        ("log_feedback", "result.feedback.feedback_id", "  "),
        ("log_feedback", "result.feedback.private_note", "unexpected field"),
        ("log_feedback", "timestamp", "2026-12-21T10:00:00"),
        ("escalate_to_coach", "result.task.coach_id", "C01"),
        ("reschedule_session", "result.session.start", "2026-12-28T17:30:00"),
        ("reschedule_session", "result.session.student_id", "ST001"),
    ],
)
def test_invalid_saved_receipts_never_become_retry_responses(journal, tool, field, bad):
    request = next(item["request"] for item in source("sample_calls") if item["tool"] == tool)
    with TestClient(create_app(journal)) as api:
        assert api.post(f"/tools/{tool}", json=request, headers={"Idempotency-Key": "once"}).json()[
            "ok"
        ]
    event = json.loads(journal.read_bytes())
    target = event
    *path, key = field.split(".")
    for part in path:
        target = target[part]
    target[key] = bad
    original = json.dumps(event).encode() + b"\n"
    journal.write_bytes(original)
    with pytest.raises(ValueError, match="line 1"):
        create_app(journal)
    assert journal.read_bytes() == original


@pytest.mark.parametrize("can_rollback", [True, False])
def test_short_write_rolls_back_or_blocks_further_actions(journal, monkeypatch, can_rollback):
    original_open = type(journal).open

    def short_append(path, mode="r", *args, **kwargs):
        stream = original_open(path, mode, *args, **kwargs)
        if path == journal and mode == "a":
            write = stream.write
            # Report a short count without raising an exception.
            stream.write = lambda text: write(text[:16])
        return stream

    def failed_rollback(path, length):
        raise OSError("Journal cannot be truncated")

    def schedule():
        request = {**MOVE, "args": {"student_id": "ST014"}}
        return api.post("/tools/list_sessions", json=request).json()["data"]["sessions"]

    with TestClient(create_app(journal)) as api:
        assert api.post("/tools/log_feedback", json=FEEDBACK).json()["ok"]
        before, prefix = schedule(), journal.read_bytes()
        key = {"Idempotency-Key": "try-again"}
        with monkeypatch.context() as patch:
            patch.setattr(type(journal), "open", short_append)
            if not can_rollback:
                patch.setattr("alcovia.store.os.truncate", failed_rollback)
            failed = api.post("/tools/reschedule_session", json=MOVE, headers=key)
        assert failed.status_code == 503 and not failed.json()["ok"]
        assert schedule() == before

        if can_rollback:
            assert journal.read_bytes() == prefix
        else:
            damaged = journal.read_bytes()
            assert damaged.startswith(prefix) and len(damaged) > len(prefix)
            assert api.post("/tools/log_feedback", json=FEEDBACK).status_code == 503
            assert journal.read_bytes() == damaged
            assert api.post("/reset").json()["ok"]
            assert not journal.read_bytes()

        changed = api.post("/tools/reschedule_session", json=MOVE, headers=key).json()["data"][
            "session"
        ]
        assert changed in schedule()
        assert json.loads(journal.read_bytes().splitlines()[-1])["result"]["session"] == changed


def test_failed_sync_keeps_only_previously_confirmed_actions(client, journal, monkeypatch):
    assert client.post("/tools/log_feedback", json=FEEDBACK).json()["ok"]
    prefix = journal.read_bytes()

    def fail_sync(fd):
        raise OSError("Could not persist the move")

    with monkeypatch.context() as patch:
        patch.setattr("alcovia.store.os.fsync", fail_sync)
        assert client.post("/tools/reschedule_session", json=MOVE).status_code == 503
    assert journal.read_bytes() == prefix
    # The original booking must still be movable to the requested slot.
    assert client.post("/tools/reschedule_session", json=MOVE).json()["ok"]
    assert len(journal.read_bytes().splitlines()) == 2
