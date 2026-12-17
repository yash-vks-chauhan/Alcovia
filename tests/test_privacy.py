import pytest
from fastapi.testclient import TestClient

from alcovia import store
from alcovia.main import create_app
from alcovia.store import source


@pytest.mark.parametrize(
    "caller,expected",
    [
        ("ST006", {"ST006"}),
        ("P004", {"ST005", "ST006"}),
        ("P006", {"ST008"}),
        ("P007", {"ST008"}),
        ("C01", {"ST001", "ST002", "ST005", "ST008", "ST012"}),
    ],
)
def test_relationships_and_fields(call, caller, expected):
    students = call("list_students", caller)["data"]["students"]
    assert {s["student_id"] for s in students} == expected
    assert all(set(s) == {"student_id", "name", "grade", "coach_id", "status"} for s in students)


def test_visibility_before_name_matching(call):
    def matches(caller):
        rows = call("list_students", caller, name="  AArav ")["data"]["students"]
        return {s["student_id"] for s in rows}

    assert matches("C02") == {"ST003", "ST011"}
    assert matches("P011") == {"ST011"}
    assert matches("P001") == set()


@pytest.mark.parametrize(
    "display,query",
    [("Kiara D'Souza", "d’souza"), ("Kiara D’Souza", "D'Souza"), ("Kiara D'Souza", "d‘souza")],
)
def test_apostrophes_match_without_changing_spelling_or_scope(monkeypatch, journal, display, query):
    def with_spelling(name):
        rows = source(name)
        if name == "students":
            next(row for row in rows if row["student_id"] == "ST014")["name"] = display
        return rows

    monkeypatch.setattr(store, "source", with_spelling)
    with TestClient(create_app(journal)) as api:

        def matches(parent):
            body = {"caller_id": parent, "role": "parent", "args": {"name": query}}
            return api.post("/tools/list_students", json=body).json()["data"]["students"]

        assert [row["name"] for row in matches("P014")] == [display]
        assert matches("P001") == []


@pytest.mark.parametrize(
    "role,caller", [("coach", "P001"), ("parent", "ST001"), ("teen", "ST999"), ("coach", "C99")]
)
def test_invalid_identity_even_for_public_questions(client, role, caller):
    response = client.post(
        "/tools/search_faqs", json={"caller_id": caller, "role": role, "args": {"query": "refund"}}
    )
    assert response.json()["error"]["code"] == "forbidden"


@pytest.mark.parametrize("caller", ["ST008", "P007", "C03"])
@pytest.mark.parametrize(
    "tool,args",
    [
        ("get_roadmap", {"student_id": "ST012"}),
        ("get_progress", {"student_id": "ST012"}),
        ("list_sessions", {"student_id": "ST012", "status": "upcoming"}),
        ("reschedule_session", {"session_id": "S060", "new_datetime": "2026-12-25T16:00:00+05:30"}),
        ("escalate_to_coach", {"student_id": "ST012", "summary": "check", "reason": "help"}),
        ("log_feedback", {"student_id": "ST012", "text": "test"}),
    ],
)
def test_no_cross_family_access_or_writes(call, journal, caller, tool, args):
    response = call(tool, caller, **args)
    assert response["error"]["code"] == "forbidden"
    assert "ST012" not in str(response) and "Zoya" not in str(response)
    assert not journal.exists()


def test_only_family_safe_session_fields(call):
    originals = {s["session_id"]: s for s in source("sessions")}
    checked = set()
    for role in source("coaches"):
        for sid in role["student_ids"]:
            rows = call("list_sessions", role["coach_id"], student_id=sid)["data"]["sessions"]
            for row in rows:
                assert set(row) == {
                    "session_id",
                    "student_id",
                    "mentor_name",
                    "duration_min",
                    "status",
                    "type",
                    "start",
                    "summary",
                }
                original = originals[row["session_id"]]
                assert row["summary"] == (original["summary_for_family"] or None)
                assert row["student_id"] == sid
                assert row["session_id"] not in checked
                checked.add(row["session_id"])
    assert checked == set(originals)


def test_new_roadmap_fields_never_reach_a_family(monkeypatch, journal):
    def add_notes(name):
        rows = source(name)
        if name == "roadmaps":
            goal = rows[0]["goals"][0]
            for record in (rows[0], goal, goal["milestones"][0]):
                record["internal_note"] = "Private coach comment"
        return rows

    monkeypatch.setattr(store, "source", add_notes)
    with TestClient(create_app(journal)) as api:
        r = api.post(
            "/tools/get_roadmap",
            json={"caller_id": "P001", "role": "parent", "args": {"student_id": "ST001"}},
        )
        assert r.json()["data"] == source("roadmaps")[0]
