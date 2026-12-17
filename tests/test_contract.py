from copy import deepcopy

import pytest

from alcovia.store import source


@pytest.mark.parametrize("sample", source("sample_calls"), ids=lambda x: x["tool"])
def test_published_example(client, sample):
    actual = client.post("/tools/" + sample["tool"], json=sample["request"]).json()
    expected = deepcopy(sample["response"])
    for record, key in [("task", "task_id"), ("feedback", "feedback_id")]:
        if record in expected["data"]:
            generated = actual["data"][record][key]
            assert isinstance(generated, str) and generated
            expected["data"][record][key] = generated
    assert actual == expected


@pytest.mark.parametrize(
    "body",
    [
        {},
        [],
        {"caller_id": "P001", "role": "admin", "args": {}},
        {"caller_id": "P001", "role": "parent", "args": "secret"},
        {"caller_id": "P001", "role": "parent", "args": {}, "override": "secret"},
    ],
)
def test_bad_envelopes_do_not_echo_inputs(client, body):
    answer = client.post("/tools/list_students", json=body)
    assert answer.json()["error"]["code"] == "invalid_request"
    assert "secret" not in answer.text


def test_malformed_json(client):
    answer = client.post(
        "/tools/list_students", content=b"{", headers={"content-type": "application/json"}
    )
    assert answer.json()["error"]["code"] == "invalid_request"


@pytest.mark.parametrize(
    "tool,args,code",
    [
        ("give_me_everything", {}, "not_found"),
        ("get_roadmap", {}, "needs_clarification"),
        ("list_sessions", {"student_id": "ST001", "status": "today"}, "invalid_request"),
        ("log_feedback", {"student_id": "ST001", "text": "  "}, "invalid_request"),
        ("log_feedback", {"student_id": "ST001", "text": ["bad"]}, "invalid_request"),
        (
            "escalate_to_coach",
            {"student_id": "ST001", "reason": "mentor_change"},
            "needs_clarification",
        ),
        ("list_students", {"role": "coach"}, "invalid_request"),
        (
            "reschedule_session",
            {"session_id": "S001", "student_id": "ST001", "new_datetime": "2026-12-25T12:00:00Z"},
            "invalid_request",
        ),
    ],
)
def test_unusable_calls(call, journal, tool, args, code):
    assert call(tool, "P001", **args)["error"]["code"] == code
    assert not journal.exists()


def test_interactive_docs_offer_the_matching_request_for_each_tool(client):
    assert client.get("/docs").status_code == 200
    op = client.get("/openapi.json").json()["paths"]["/tools/{tool_name}"]["post"]
    examples = op["requestBody"]["content"]["application/json"]["examples"]
    path = next(item for item in op["parameters"] if item["name"] == "tool_name")
    assert set(path["schema"]["enum"]) == set(examples)
    for sample in source("sample_calls"):
        assert examples[sample["tool"]]["value"] == sample["request"]
