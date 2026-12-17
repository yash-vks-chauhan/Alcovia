"""Cross-check every fixture identity against the relationships in students.json."""

import json

from alcovia.store import source


def test_every_identity_and_target(call, journal):
    students = source("students")
    people = [s["student_id"] for s in students]
    people.extend(p["parent_id"] for p in source("parents"))
    people.extend(c["coach_id"] for c in source("coaches"))
    sessions = source("sessions")
    private = [s["internal_note"] for s in sessions if s["internal_note"]]
    for file in ("students", "parents", "coaches"):
        for row in source(file):
            private.extend(row[key] for key in ("phone", "email") if key in row)

    def checked(tool, caller, **args):
        response = call(tool, caller, **args)
        rendered = json.dumps(response, ensure_ascii=False)
        assert not any(value in rendered for value in private), (caller, tool)
        return response

    expected_writes = set()
    for caller in people:
        visible = {
            s["student_id"]
            for s in students
            if caller in (s["student_id"], s["coach_id"], *s["parent_ids"])
        }
        rows = checked("list_students", caller)["data"]["students"]
        assert {r["student_id"] for r in rows} == visible
        for student in students:
            sid = student["student_id"]
            for name, extra in [
                ("get_roadmap", {}),
                ("get_progress", {}),
                ("list_sessions", {}),
                ("log_feedback", {"text": "Please slow down"}),
                ("escalate_to_coach", {"reason": "schedule", "summary": "Need a later start"}),
            ]:
                answer = checked(name, caller, student_id=sid, **extra)
                if sid not in visible:
                    assert answer["error"]["code"] == "forbidden", (caller, sid, name)
                elif sid == "ST015" and name == "get_roadmap":
                    assert answer["error"]["code"] == "not_found"
                else:
                    assert answer["ok"], (caller, sid, name)
                    if name in {"list_sessions", "get_progress"}:
                        items = next(iter(answer["data"].values()))
                        assert all(item["student_id"] == sid for item in items)
                    elif name in {"log_feedback", "escalate_to_coach"}:
                        expected_writes.add((caller, sid, name))
        for session in sessions:
            if session["student_id"] not in visible:
                denied = checked(
                    "reschedule_session",
                    caller,
                    session_id=session["session_id"],
                    new_datetime="2026-12-28T14:00:00+05:30",
                )
                assert denied["error"]["code"] == "forbidden"
        for faq in source("faqs"):
            answer = checked("search_faqs", caller, query=faq["question"])
            assert answer["ok"] == (faq["audience"] == "all" or caller.startswith("C"))

    events = [json.loads(line) for line in journal.read_text().splitlines()]
    assert len(events) == len(expected_writes)
    assert {(e["caller_id"], e["args"]["student_id"], e["tool"]) for e in events} == expected_writes
