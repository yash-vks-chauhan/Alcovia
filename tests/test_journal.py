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
