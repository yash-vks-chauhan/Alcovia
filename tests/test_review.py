"""Short end-to-end scenarios for a reviewer. Each one has its own temporary log."""

import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from jsonschema import Draft202012Validator

from alcovia.store import source


def test_catalogue_describes_every_sample_and_rejects_identity_overrides(client):
    tools = client.get("/tools").json()
    samples = source("sample_calls")
    by_name = {tool["name"]: tool for tool in tools}
    assert len(by_name) == len(tools) == len(samples) == 8
    for sample in samples:
        tool = by_name[sample["tool"]]
        schema = tool["parameters"]
        assert tool["description"] and schema["type"] == "object"
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        args = sample["request"]["args"]
        validator.validate(args)
        assert not validator.is_valid({**args, "caller_id": "P007"})
        for field in schema.get("required", []):
            assert not validator.is_valid({k: v for k, v in args.items() if k != field})


def test_parent_can_see_only_their_child_and_the_family_summary(call):
    # The example envelope in the brief is a valid shape but P007 cannot access ST012.
    students = call("list_students", "P007")["data"]["students"]
    assert [row["student_id"] for row in students] == ["ST008"]
    wrong = call("list_sessions", "P007", student_id="ST012", status="upcoming")
    assert wrong["error"]["code"] == "forbidden"
    for parent in ["P006", "P007"]:
        sessions = call("list_sessions", parent, student_id="ST008")["data"]["sessions"]
        row = next(s for s in sessions if s["session_id"] == "S012")
        assert row["summary"] == "Worked on the peer workshop outline."
        assert "internal_note" not in row and "fees" not in str(sessions)


def test_next_session_can_be_too_close_to_move(call, journal):
    policies = call("search_faqs", "P008", query="How do I reschedule a session?")["data"][
        "results"
    ]
    assert [row["faq_id"] for row in policies] == ["F017"]
    assert "12 hours" in policies[0]["answer"]
    request = {"student_id": "ST007", "status": "upcoming"}
    before = call("list_sessions", "P008", **request)
    first = before["data"]["sessions"][0]
    assert first["start"] == "2026-12-21T11:30:00+05:30"
    refused = call(
        "reschedule_session",
        "P008",
        session_id=first["session_id"],
        new_datetime="2026-12-28T18:00:00+05:30",
    )
    assert "12 hours" in refused["error"]["message"]
    assert call("list_sessions", "P008", **request) == before
    assert not journal.exists()


def test_shared_mentor_accepts_adjacent_slots_and_reset_undoes_both_moves(call, client, journal):
    def schedule(parent, sid):
        return call("list_sessions", parent, student_id=sid, status="upcoming")["data"]["sessions"]

    def second_move(time):
        return call(
            "reschedule_session",
            "P008",
            session_id="S040",
            new_datetime=f"2026-12-28T{time}:00+05:30",
        )

    before_a = schedule("P014", "ST014")
    before_b = schedule("P008", "ST007")

    a = call(
        "reschedule_session", "P014", session_id="S005", new_datetime="2026-12-28T17:30:00+05:30"
    )
    assert a["data"]["session"] in schedule("P014", "ST014")
    refusal = second_move("18:00")
    assert not refusal["ok"]
    assert all(value not in str(refusal) for value in ("ST014", "S005", "P014", "Kiara"))
    assert schedule("P008", "ST007") == before_b and len(journal.read_text().splitlines()) == 1

    b = second_move("18:15")
    assert b["data"]["session"] in schedule("P008", "ST007")
    assert len(journal.read_text().splitlines()) == 2
    assert client.post("/reset").json()["ok"]
    assert schedule("P014", "ST014") == before_a
    assert schedule("P008", "ST007") == before_b
    assert journal.read_text() == ""


def test_two_families_racing_for_one_mentor_produce_one_booking(call, journal):
    start = Barrier(2, timeout=5)
    slot = "2026-12-28T17:30:00+05:30"

    def book(pair):
        caller, session = pair
        start.wait()
        return call("reschedule_session", caller, session_id=session, new_datetime=slot)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(book, [("P014", "S005"), ("P008", "S040")]))
    assert sum(r["ok"] for r in results) == 1
    winner = next(r["data"] for r in results if r["ok"])
    assert json.loads(journal.read_text())["result"] == winner
    updated = [
        row
        for sid in ("ST014", "ST007")
        for row in call("list_sessions", sid, student_id=sid)["data"]["sessions"]
        if row["start"] == slot
    ]
    assert updated == [winner["session"]]
