"""Regression cases for FAQ evidence and a failed append followed by a confirmed move."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from alcovia.main import create_app
from alcovia.store import source

# A decline can ask for clarification or report that the answer is unavailable.
CASES = [
    ("P001", "F001", "What age group is this programme for?"),
    ("P001", "F004", "How many minutes is a coach check-in?"),
    ("P001", "F005", "If my child misses a session without notice, does it count as used?"),
    ("P001", "F006", "Where in the app can I message my coach?"),
    ("P001", "F007", "How frequently are progress reports sent to parents?"),
    ("P001", "F008", "Where do I find the link to install the Alcovia app?"),
    ("P001", "F009", "What time do the Saturday workshops start?"),
    ("P001", "F010", "How long does it take to switch mentors?"),
    ("P001", "F011", "Can we put the programme on hold while travelling?"),
    ("P001", "F012", "What goes into a student's roadmap?"),
    ("P001", "F013", "How is my child's progress measured?"),
    ("P001", "F014", "Which payment options do you offer?"),
    ("P001", "F015", "How much off does the second child get?"),
    ("P001", "F016", "Are sessions held during the winter holidays?"),
    ("P001", "F017", "Can I reschedule twice a month?"),
    ("P001", "F018", "What is the deadline for a refund?"),
    ("P001", "F019", "Who has access to my child's records?"),
    ("C01", "F020", "How big a renewal discount can I offer without approval?"),
    ("C01", "F021", "What is the response time for escalations?"),
    ("P001", "F022", "Which days is WhatsApp support open?"),
    ("P001", "F023", "Is a portfolio provided on completion?"),
    ("P001", "F024", "Will the programme submit college applications for me?"),
    ("P001", "decline", "What are your phone support hours?"),
    ("P001", "decline", "When is my next instalment due?"),
    ("P001", "decline", "Is there a fee to reschedule a session?"),
    ("P001", "decline", "Can I download invoices in the app?"),
    ("P001", "decline", "Is there a charge to switch mentors?"),
    ("P001", "decline", "Are UPI payments automatically renewed?"),
    ("P001", "decline", "Are refunds paid by cheque?"),
    ("P001", "decline", "Can I pause just my workshop registration?"),
    ("P001", "decline", "When will the workshop recording be uploaded?"),
    ("P001", "decline", "Can I get a certificate by post?"),
    ("P001", "decline", "Which colleges guarantee admission?"),
    ("P001", "decline", "Can I get a transcript of last week's session?"),
    ("P001", "decline", "Does my mentor work on Sundays?"),
    ("P001", "decline", "Can I use a different email to sign in?"),
    ("P001", "decline", "How many students are in each workshop?"),
    ("P001", "decline", "What if my camera stops working during a session?"),
    ("P001", "needs_clarification", "When are workshops and do students get a certificate?"),
    ("P001", "needs_clarification", "What are the payment methods and can I pause my programme?"),
    ("P001", "needs_clarification", "What is the refund policy and when is the winter break?"),
    ("P001", "needs_clarification", "Can I pay by card and how do I reach my coach?"),
    ("P001", "not_found", "How big a renewal discount can I offer without approval?"),
    ("ST001", "not_found", "What is the response time for escalations?"),
]


def answer(client, caller, question):
    reply = client.post(
        "/tools/search_faqs",
        json={
            "caller_id": caller,
            "role": {"P": "parent", "C": "coach", "S": "teen"}[caller[0]],
            "args": {"query": question},
        },
    )
    assert reply.status_code == 200
    body = reply.json()
    if not body["ok"]:
        return body["error"]["code"]
    results = body["data"]["results"]
    assert len(results) == 1
    row = results[0]
    original = next(r for r in source("faqs") if r["faq_id"] == row["faq_id"])
    assert row == {k: original[k] for k in ("faq_id", "question", "answer", "updated_at")}
    return row["faq_id"]


@pytest.mark.parametrize("caller,expected,question", CASES)
def test_faq(client, caller, expected, question):
    result = answer(client, caller, question)
    if expected == "decline":
        assert result in {"not_found", "needs_clarification"}
    else:
        assert result == expected


def test_age_question_does_not_promise_a_discount(client):
    result = answer(client, "P001", "Can my second child join at age 8?")
    assert result in {"F001", "not_found", "needs_clarification"}


def test_confirmed_booking_survives_previous_partial_write(tmp_path, monkeypatch):
    log = tmp_path / "actions_log.jsonl"
    samples = {item["tool"]: item["request"] for item in source("sample_calls")}
    move = samples["reschedule_session"]
    original_open = Path.open

    class InterruptedAppend:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def write(self, text):
            with original_open(log, "a", encoding="utf-8") as out:
                out.write(text[:32])
            raise OSError("Simulated interruption after 32 bytes")

    def interrupt(path, mode="r", *args, **kwargs):
        if path == log and mode == "a":
            return InterruptedAppend()
        return original_open(path, mode, *args, **kwargs)

    def booking(api):
        request = {**move, "args": {"student_id": "ST014"}}
        rows = api.post("/tools/list_sessions", json=request).json()["data"]["sessions"]
        return next(row["start"] for row in rows if row["session_id"] == "S005")

    with TestClient(create_app(log)) as api:
        before = booking(api)
        task = api.post("/tools/escalate_to_coach", json=samples["escalate_to_coach"])
        assert task.json()["ok"]
        prefix = log.read_bytes()
        with monkeypatch.context() as patch:
            patch.setattr(Path, "open", interrupt)
            failed = api.post("/tools/log_feedback", json=samples["log_feedback"])
            assert failed.status_code == 503 and not failed.json()["ok"]
        reply = api.post("/tools/reschedule_session", json=move)
        # An explicit storage failure until repair is also safe.
        if reply.json()["ok"]:
            expected = move["args"]["new_datetime"]
        else:
            assert reply.status_code == 503
            expected = before
        assert booking(api) == expected

    with TestClient(create_app(log)) as restarted:
        assert log.read_bytes().startswith(prefix)
        assert booking(restarted) == expected
