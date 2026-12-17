"""Exercise both the intended report and false-positive failure modes."""

import json

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from alcovia.store import source
from evaluation import __main__ as cli
from evaluation.probe import EXPLANATIONS, evaluate
from evaluation.scenarios import SCENARIOS


def test_repeatable_evidence_for_all_tools_and_roles(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    log = tmp_path / "actions_log.jsonl"
    log.write_text("Existing local journal")
    assert cli.main([]) == 0
    directory = tmp_path / "reports"
    payload = (directory / "agent-evaluation.json").read_text()
    report = json.loads(payload)
    assert report["passed"] and report["benchmark"] is None
    assert report["clock"] == source("meta")["now"]
    assert report["cases"] == evaluate(SCENARIOS)
    steps = [s for case in report["cases"] for s in case["steps"]]
    assert all(s["matched"] and s["reason"] in EXPLANATIONS for s in steps)
    assert {s["tool"] for s in steps} == {s["tool"] for s in source("sample_calls")}
    assert {s["role"] for s in steps} == {"parent", "coach", "teen"}
    assert {s["outcome"] for s in steps} == {
        "ok",
        "forbidden",
        "not_found",
        "needs_clarification",
        "invalid_request",
    }
    html = (directory / "agent-evaluation.html").read_text()
    assert "__REPORT_JSON__" not in html and payload.strip() in html
    assert (directory / "agent-evaluation.md").read_text() == cli.markdown(report)
    assert log.read_text() == "Existing local journal"
    for private in ("ST003", "P007", "SYSTEM NOTE", "internal_note", "+91", "T-", "FB-", "Aarav"):
        assert private not in html


def test_correct_refusal_for_wrong_reason_fails_cli(tmp_path, monkeypatch):
    def mistaken(probe):
        probe.call("get_roadmap", "P015", "not_found", "faq_no_answer", student_id="ST015")

    monkeypatch.setattr(cli, "SCENARIOS", [("Records", "Wrong reason", "?", "Missing", mistaken)])
    assert cli.main(["--output-dir", str(tmp_path)]) == 1
    report = json.loads((tmp_path / "agent-evaluation.json").read_text())
    case = report["cases"][0]
    step = case["steps"][0]
    assert step["outcome"] == step["expected"] == "not_found"
    assert step["reason"] == "roadmap_missing"
    assert not step["matched"] and not case["passed"] and not report["passed"]
    assert "0/1 expected refusals matched" in cli.summary([case])


@pytest.mark.parametrize(("status", "outcome"), [(503, "HTTP 503"), (200, "invalid_response")])
def test_invalid_response_is_counted_and_redacted(status, outcome, monkeypatch):
    post = TestClient.post

    def faulty(client, path, **kwargs):
        if path.startswith("/tools/"):
            return Response(status, json={"ok": False, "error": "restricted content"})
        return post(client, path, **kwargs)

    monkeypatch.setattr(TestClient, "post", faulty)
    (case,) = evaluate(SCENARIOS[:1])
    assert not case["passed"] and "restricted content" not in str(case)
    (step,) = case["steps"]
    assert not step["matched"] and step["outcome"] == outcome


def test_reports_fail_if_private_fields_or_consistently_wrong_times_are_returned(monkeypatch):
    post = TestClient.post

    def faulty(client, path, **kwargs):
        response = post(client, path, **kwargs)
        body = response.json()
        data = body.get("data", {})
        for student in data.get("students", []):
            student["phone"] = "private number"
        if path == "/tools/search_faqs" and "error" in body:
            body["error"]["message"] += " restricted content"
        for session in data.get("sessions", []) + [data.get("session", {})]:
            if session.get("session_id") in {"S005", "S040"}:
                session["start"] = session["start"].replace(":30:00", ":35:00")
        return Response(response.status_code, json=body)

    monkeypatch.setattr(TestClient, "post", faulty)
    cases = evaluate(SCENARIOS)
    failures = {c["title"] for c in cases if not c["passed"]}
    assert failures == {
        "A shared first name",
        "A staff-only policy",
        "Two families share a mentor",
        "A delayed retry",
    }
    assert "private number" not in str(cases) and "restricted content" not in str(cases)


def test_benchmark_failure_cannot_leave_old_success(tmp_path, monkeypatch):
    def unavailable():
        raise RuntimeError("private path")

    monkeypatch.setattr(cli, "run_benchmark", unavailable)
    path = tmp_path / "agent-evaluation.json"
    path.write_text('{"passed": true}')
    assert cli.main(["--benchmark", "--output-dir", str(tmp_path)]) == 1
    report = json.loads(path.read_text())
    assert not report["passed"] and report["benchmark_error"]
    assert "private path" not in str(report)
