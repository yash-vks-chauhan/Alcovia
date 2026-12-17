from copy import deepcopy

import pytest
from jsonschema import Draft202012Validator, FormatChecker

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


@pytest.mark.parametrize(
    "tool,hints",
    [
        ("get_roadmap", ["list_students", "name"]),
        ("get_progress", ["list_students", "name"]),
        ("list_sessions", ["list_students", "name"]),
        ("reschedule_session", ["list_sessions", "upcoming", "date or time", "time zone"]),
        ("escalate_to_coach", ["list_students", "name", "issue", "resolve"]),
        ("log_feedback", ["list_students", "name", "feedback"]),
        ("search_faqs", ["question"]),
    ],
)
def test_missing_arguments_guide_the_model_without_asking_people_for_ids(
    call, journal, tool, hints
):
    error = call(tool, "P004")["error"]
    assert error["code"] == "needs_clarification"
    assert all(hint in error["message"] for hint in hints)
    assert "student_id" not in error["message"] and "session_id" not in error["message"]
    assert not journal.exists()


def test_missing_booking_does_not_prompt_for_a_new_time_already_supplied(call):
    move = call("reschedule_session", "P004", new_datetime="2026-12-28T17:30:00+05:30")
    message = move["error"]["message"]
    assert "list_sessions" in message and "current" in message
    assert "new date" not in message


def test_interactive_docs_offer_the_matching_request_for_each_tool(client):
    assert client.get("/docs").status_code == 200
    op = client.get("/openapi.json").json()["paths"]["/tools/{tool_name}"]["post"]
    examples = op["requestBody"]["content"]["application/json"]["examples"]
    path = next(item for item in op["parameters"] if item["name"] == "tool_name")
    assert set(path["schema"]["enum"]) == set(examples)
    for sample in source("sample_calls"):
        assert examples[sample["tool"]]["value"] == sample["request"]


@pytest.mark.parametrize(
    "name,args,code",
    [
        ("list_students", {"name": None}, "invalid_request"),
        ("list_students", {"name": "   "}, "invalid_request"),
        ("list_sessions", {"student_id": "ST001", "status": None}, "invalid_request"),
        ("list_sessions", {"student_id": "ST001", "status": "cancelled"}, "invalid_request"),
        ("get_progress", {"student_id": "ST001", "from": "2026-02-29"}, "invalid_request"),
        ("get_progress", {"student_id": "ST001", "to": None}, "invalid_request"),
        ("get_roadmap", {}, "needs_clarification"),
        ("search_faqs", {"query": "\t"}, "invalid_request"),
        (
            "reschedule_session",
            {"session_id": "S001", "new_datetime": "2026-12-25T17:00:00"},
            "needs_clarification",
        ),
        (
            "reschedule_session",
            {"session_id": "S001", "new_datetime": "2026-12-25T17:00:00.1234567Z"},
            "invalid_request",
        ),
        (
            "escalate_to_coach",
            {"student_id": "ST001", "reason": "help", "summary": " "},
            "invalid_request",
        ),
        ("log_feedback", {"student_id": "ST001", "text": "  "}, "invalid_request"),
    ],
)
def test_schema_and_service_reject_invalid_inputs(client, call, journal, name, args, code):
    tools = {tool["name"]: tool for tool in client.get("/tools").json()}
    schema = tools[name]["parameters"]
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    assert not validator.is_valid(args)
    assert call(name, "P001", **args)["error"]["code"] == code
    assert not journal.exists()


def test_optional_filters_can_be_omitted(client, call):
    schemas = {t["name"]: t["parameters"] for t in client.get("/tools").json()}
    for name in ["list_students", "list_sessions", "get_progress"]:
        args = {} if name == "list_students" else {"student_id": "ST001"}
        Draft202012Validator(schemas[name]).validate(args)
        assert call(name, "P001", **args)["ok"]


def test_catalogue_supplies_clock_policy_and_retry_context(client):
    descriptions = {row["name"]: row["description"] for row in client.get("/tools").json()}
    for tool in ["list_sessions", "reschedule_session", "get_progress"]:
        assert source("meta")["now"] in descriptions[tool]
    move = descriptions["reschedule_session"]
    for term in ("12 hours", "3 moves", "12-30", "01-03", "receipt", "list_sessions"):
        assert term in move
    assert "stale" in descriptions["list_sessions"]
    assert "forbidden" in descriptions["list_students"]
    assert "not_found" in descriptions["get_roadmap"]
    assert "invalid_request" in descriptions["get_progress"]
    assert "needs_clarification" in descriptions["search_faqs"]


def test_openapi_documents_real_success_and_refusal_envelopes(client):
    spec = client.get("/openapi.json").json()
    op = spec["paths"]["/tools/{tool_name}"]["post"]
    responses = op["responses"]
    assert "422" not in responses
    content = responses["200"]["content"]["application/json"]
    assert {item["$ref"].split("/")[-1] for item in content["schema"]["anyOf"]} == {
        "Success",
        "Refusal",
    }
    examples = content["examples"]
    for row in source("sample_calls"):
        assert examples[row["tool"]]["value"] == row["response"]
    assert examples["refusal"]["value"]["error"]["code"] == "forbidden"
    storage = responses["503"]["content"]["application/json"]
    assert storage["schema"]["$ref"].endswith("/Refusal")
    assert storage["example"]["ok"] is False
