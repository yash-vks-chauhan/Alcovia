"""Exercise the real ASGI app and retain only allowlisted decision codes."""

from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from alcovia.contracts import OUTCOMES, Refusal, Success
from alcovia.main import create_app

EXPLANATIONS = {
    "read": "The caller has access to the requested view. Only shareable fields are returned.",
    "outside_scope": "The requested record falls outside the caller’s allowed set.",
    "roadmap_missing": "The student is visible, but there is no roadmap on file.",
    "faq_matched": "A current policy available to this audience answers the question.",
    "faq_ambiguous": "Several policies apply. Ask which topic to address first.",
    "faq_no_answer": "No visible policy supports an answer. Offer to ask the coach.",
    "missing_offset": "The requested time lacks a time zone. Ask before moving the session.",
    "blocked_dates": "Part of the new session falls inside the IST winter break.",
    "notice_period": "Both start times must be at least 12 hours away.",
    "slot_conflict": "The student or mentor is busy. Ask for another slot.",
    "rescheduled": "Both times and availability passed the checks. The move was recorded.",
    "receipt_replayed": "The caller repeated the same action with the same key. Return its receipt.",
    "task_created": "A local task was recorded for the assigned coach. No message was sent.",
    "feedback_recorded": "The comment was recorded without creating a follow-up task.",
}


class Mismatch(Exception):
    """Only pass fixed, report-safe descriptions here."""


def check(condition, message):
    if not condition:
        raise Mismatch(message)


class Probe:
    def __init__(self, client, events, journal):
        self.client = client
        self.events = events
        self.journal = journal
        self.steps = []

    def call(self, tool, caller, expected="ok", decision="read", *, key=None, **args):
        role = {"C": "coach", "S": "teen", "P": "parent"}[caller[0]]
        step = {
            "tool": tool,
            "role": role,
            "expected": expected,
            "expected_reason": decision,
            "outcome": "no_response",
            "reason": "unknown",
            "matched": False,
            "explanation": "The request did not produce a valid tool response.",
        }
        self.steps.append(step)
        self.events.clear()
        response = self.client.post(
            f"/tools/{tool}",
            json={"caller_id": caller, "role": role, "args": args},
            headers={"Idempotency-Key": key} if key else {},
        )
        if response.status_code != 200:
            step["outcome"] = f"HTTP {response.status_code}"
            raise Mismatch(f"{tool} returned HTTP {response.status_code}.")
        step["outcome"] = "invalid_response"
        body = response.json()
        if body["ok"] is True:
            Success.model_validate(body)
            outcome = "ok"
        else:
            refusal = Refusal.model_validate(body)
            check(refusal.error.message.strip(), "Refusal message was empty.")
            outcome = refusal.error.code

        event = self.events[0] if len(self.events) == 1 else {}
        actual = event.get("reason")
        if actual not in OUTCOMES:
            actual = "unknown"
        step.update(
            outcome=outcome,
            reason=actual,
            explanation=EXPLANATIONS.get(actual, "Unexpected decision. Check the tool handler."),
        )
        check(outcome == expected, f"Expected {expected} from {tool}, got {outcome}.")
        check(
            event == {"tool": tool, "outcome": expected, "reason": decision},
            f"Expected one matching decision with reason {decision}.",
        )
        step["matched"] = True
        return body["data"] if body["ok"] else body["error"]

    def writes(self):
        return len(self.journal.read_bytes().splitlines()) if self.journal.exists() else 0

    def reset(self):
        response = self.client.post("/reset")
        check(
            response.status_code == 200
            and response.json() == {"ok": True, "data": {}}
            and self.writes() == 0,
            "Reset did not restore an empty action log.",
        )


def evaluate(scenarios):
    results = []
    with TemporaryDirectory() as tmp:
        journal = Path(tmp) / "actions_log.jsonl"
        events = []
        with TestClient(
            create_app(journal, on_decision=events.append), raise_server_exceptions=False
        ) as client:
            for group, title, question, expectation, run in scenarios:
                probe = Probe(client, events, journal)
                passed = False
                try:
                    probe.reset()
                    observed = run(probe)
                    check(probe.steps, "Scenario did not exercise a tool.")
                    passed = True
                except Mismatch as error:
                    observed = str(error)
                except (ValueError, LookupError, TypeError, StopIteration, OSError) as error:
                    # A validation error may include the original request or response.
                    observed = f"Could not complete this scenario ({type(error).__name__})."
                results.append(
                    {
                        "group": group,
                        "title": title,
                        "question": question,
                        "expectation": expectation,
                        "observed": observed,
                        "passed": passed,
                        "steps": probe.steps,
                    }
                )
    return results
