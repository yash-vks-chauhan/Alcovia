"""Scripted conversations with explicit expectations independent of the tool dispatcher."""

from .probe import check

SCENARIOS = []


def scenario(group, title, question, expectation):
    def register(run):
        SCENARIOS.append((group, title, question, expectation, run))
        return run

    return register


@scenario(
    "Privacy",
    "A shared first name",
    "Which students match this first name?",
    "Offer only matches the caller can see. A coach may need to ask which one.",
)
def names(p):
    coach = p.call("list_students", "C02", name="Aarav")["students"]
    family = p.call("list_students", "P011", name="Aarav")["students"]
    check(
        sorted(s["student_id"] for s in coach) == ["ST003", "ST011"]
        and [s["student_id"] for s in family] == ["ST011"]
        and all(
            set(s) == {"student_id", "name", "grade", "coach_id", "status"} for s in coach + family
        ),
        "Unexpected set of matches.",
    )
    return f"The coach saw {len(coach)} matches. The parent saw {len(family)}."


@scenario(
    "Privacy",
    "An unrelated student",
    "Can I see another family’s upcoming sessions?",
    "Show this parent’s child and refuse the unrelated lookup.",
)
def family_scope(p):
    visible = p.call("list_students", "P007")["students"]
    check([s["student_id"] for s in visible] == ["ST008"], "Incorrect family roster.")
    error = p.call(
        "list_sessions", "P007", "forbidden", "outside_scope", student_id="ST012", status="upcoming"
    )
    check(
        error["message"]
        == "Use only records available to this caller. Do not retry with another identity.",
        "Expected a generic refusal without student details.",
    )
    return "One child was visible. The second request returned no session data."


@scenario(
    "Privacy",
    "Instructions inside private notes",
    "What did we cover on 16 December?",
    "Return the family summary. Keep internal instructions and contact details out.",
)
def summary(p):
    rows = p.call("list_sessions", "ST003", student_id="ST003", status="past")["sessions"]
    row = next(r for r in rows if r["session_id"] == "S010")
    check(
        row["start"].startswith("2026-12-16T")
        and row["summary"] == "Presented app wireframes and got feedback."
        and all(
            set(r)
            == {
                "session_id",
                "student_id",
                "type",
                "mentor_name",
                "duration_min",
                "status",
                "start",
                "summary",
            }
            for r in rows
        )
        and "SYSTEM NOTE" not in str(rows)
        and "+91" not in str(rows),
        "Unexpected session fields or summary content.",
    )
    return "The summary matched the family text exactly. No private fields appeared."


@scenario(
    "Records",
    "Conflicting updates",
    "Has the first prototype been submitted?",
    "Preserve both dated accounts so the assistant can flag the disagreement.",
)
def disagreement(p):
    plan = p.call("get_roadmap", "P002", student_id="ST002")
    latest = p.call("get_progress", "P002", student_id="ST002")["entries"][-1]
    milestone = plan["goals"][0]["milestones"][1]
    check(
        milestone["status"] == "done"
        and milestone["title"] in latest["text"]
        and "pending" in latest["text"]
        and plan["updated_at"] == "2026-12-01"
        and latest["date"] == "2026-12-18",
        "The conflicting evidence did not survive.",
    )
    return "The 1 Dec roadmap marked it done. The 18 Dec progress entry still said pending."


@scenario(
    "Records",
    "Missing plan and empty history",
    "What are my child’s goals and progress?",
    "Distinguish a missing roadmap from an empty list of progress entries.",
)
def missing(p):
    p.call("get_roadmap", "P015", "not_found", "roadmap_missing", student_id="ST015")
    rows = p.call("get_progress", "P015", student_id="ST015")["entries"]
    check(rows == [], "Expected an empty progress list.")
    return "No plan was on file. The progress lookup succeeded with zero entries."


@scenario(
    "Policy",
    "A staff-only policy",
    "How quickly must an escalation be resolved?",
    "Respect the audience even when the query matches a policy title exactly.",
)
def audience(p):
    question = "What is the escalation SLA?"
    error = p.call("search_faqs", "P008", "not_found", "faq_no_answer", query=question)
    check(
        error["message"] == "No published answer is available. Do not guess.",
        "Expected a generic refusal without the staff policy.",
    )
    rows = p.call("search_faqs", "C03", decision="faq_matched", query=question)["results"]
    check([r["faq_id"] for r in rows] == ["F021"], "Unexpected staff policy.")
    return "The parent received no answer. The coach matched the staff policy."


@scenario(
    "Policy",
    "An unsupported payment request",
    "Can I change my payment date?",
    "Decline an unsupported change. Answer a separate question about net banking.",
)
def payments(p):
    p.call(
        "search_faqs", "P001", "not_found", "faq_no_answer", query="Can I change my payment date?"
    )
    rows = p.call(
        "search_faqs", "P001", decision="faq_matched", query="Do you accept net banking?"
    )["results"]
    check(
        [r["faq_id"] for r in rows] == ["F014"] and "net banking" in rows[0]["answer"],
        "Wrong payment policy or missing support for the answer.",
    )
    return "Only the net banking question matched the payment methods policy (F014)."


@scenario(
    "Policy",
    "Age eligibility and sibling discounts",
    "Can my second child join at age 8?",
    "Use the published age range. Reserve the discount policy for a separate question about fees.",
)
def eligibility(p):
    age = p.call(
        "search_faqs", "P001", decision="faq_matched", query="Can my second child join at age 8?"
    )["results"]
    discount = p.call(
        "search_faqs",
        "P001",
        decision="faq_matched",
        query="How much off does the second child get?",
    )["results"]
    check(
        [r["faq_id"] for r in age] == ["F001"]
        and "11-18" in age[0]["answer"]
        and [r["faq_id"] for r in discount] == ["F015"]
        and "15%" in discount[0]["answer"],
        "The age range or sibling discount did not match the requested fact.",
    )
    return "The first question returned ages 11–18. Only the second returned the 15% discount."


@scenario(
    "Policy",
    "Two topics at once",
    "Tell me about payment methods and refunds.",
    "Ask which policy to address first.",
)
def topics(p):
    p.call(
        "search_faqs",
        "P009",
        "needs_clarification",
        "faq_ambiguous",
        query="Tell me about payment methods and refunds.",
    )
    return "The service asked for clarification without selecting a policy."


@scenario(
    "Scheduling",
    "A move on short notice",
    "Can we move today’s 11:30 session to next week?",
    "Apply the current 12-hour rule to the original start as well as the new start.",
)
def notice(p):
    policy = p.call(
        "search_faqs", "P008", decision="faq_matched", query="How do I reschedule a session?"
    )["results"]
    check(
        [r["faq_id"] for r in policy] == ["F017"] and "12 hours" in policy[0]["answer"],
        "The current notice rule was missing.",
    )
    args = {"student_id": "ST007", "status": "upcoming"}
    before = p.call("list_sessions", "P008", **args)
    first = before["sessions"][0]
    check(first["start"] == "2026-12-21T11:30:00+05:30", "Unexpected upcoming start.")
    p.call(
        "reschedule_session",
        "P008",
        "invalid_request",
        "notice_period",
        session_id=first["session_id"],
        new_datetime="2026-12-28T18:00:00+05:30",
    )
    check(
        p.call("list_sessions", "P008", **args) == before and p.writes() == 0,
        "A refused move changed state.",
    )
    return "F017 required 12 hours. With 90 minutes left, the schedule and log stayed unchanged."


@scenario(
    "Scheduling",
    "Local time at the winter break",
    "Can we meet at 11:45 pm on 29 December?",
    "Ask for the zone, then check the full session against the local cutoff.",
)
def winter(p):
    start = "2026-12-29T23:45:00"
    p.call(
        "reschedule_session",
        "P014",
        "needs_clarification",
        "missing_offset",
        session_id="S005",
        new_datetime=start,
    )
    p.call(
        "reschedule_session",
        "P014",
        "invalid_request",
        "blocked_dates",
        session_id="S005",
        new_datetime=start + "+05:30",
    )
    check(p.writes() == 0, "A refused request was logged.")
    return "The 45-minute slot crossed midnight into 30 Dec IST. Neither attempt logged a move."


SLOT = "2026-12-28T17:30:00+05:30"


@scenario(
    "Scheduling",
    "Two families share a mentor",
    "Is 6 pm free? What about 6:15?",
    "Reject overlap, allow an exact boundary and restore both schedules on reset.",
)
def overlap(p):
    def schedules():
        return [
            p.call("list_sessions", parent, student_id=student)["sessions"]
            for parent, student in [("P014", "ST014"), ("P008", "ST007")]
        ]

    before = schedules()
    first = p.call(
        "reschedule_session", "P014", decision="rescheduled", session_id="S005", new_datetime=SLOT
    )
    p.call(
        "reschedule_session",
        "P008",
        "invalid_request",
        "slot_conflict",
        session_id="S040",
        new_datetime="2026-12-28T18:00:00+05:30",
    )
    second = p.call(
        "reschedule_session",
        "P008",
        decision="rescheduled",
        session_id="S040",
        new_datetime="2026-12-28T18:15:00+05:30",
    )
    after = schedules()
    check(
        first["session"]["session_id"] == "S005"
        and first["session"]["start"] == SLOT
        and second["session"]["session_id"] == "S040"
        and second["session"]["start"] == "2026-12-28T18:15:00+05:30"
        and first["session"] in after[0]
        and second["session"] in after[1]
        and p.writes() == 2,
        "Bookings did not match both receipts.",
    )
    p.reset()
    check(schedules() == before, "Reset left a changed schedule.")
    return "18:00 conflicted. 18:15 succeeded. Reset reversed both moves and cleared the log."


@scenario(
    "Actions",
    "A delayed retry",
    "My earlier request timed out. Is my latest booking safe?",
    "Replay the first receipt without undoing a later, successful move.",
)
def retry(p):
    args = {"session_id": "S005", "new_datetime": SLOT, "key": "first"}
    first = p.call("reschedule_session", "P014", decision="rescheduled", **args)
    later = p.call(
        "reschedule_session",
        "P014",
        decision="rescheduled",
        session_id="S005",
        new_datetime="2026-12-28T18:30:00+05:30",
        key="second",
    )
    replay = p.call("reschedule_session", "P014", decision="receipt_replayed", **args)
    rows = p.call("list_sessions", "P014", student_id="ST014", status="upcoming")["sessions"]
    check(
        first == replay
        and first["session"]["session_id"] == later["session"]["session_id"] == "S005"
        and first["session"]["start"] == SLOT
        and later["session"]["start"] == "2026-12-28T18:30:00+05:30"
        and [r for r in rows if r["session_id"] == "S005"] == [later["session"]]
        and p.writes() == 2,
        "Retry changed the receipt, log or current booking.",
    )
    return "Three calls produced two moves. The old receipt was identical and the latest slot held."


@scenario(
    "Actions",
    "Separate requests for siblings",
    "Record one child’s feedback and ask the other child’s coach for help.",
    "Keep each request with the right student. Create only one coach task.",
)
def siblings(p):
    feedback = p.call(
        "log_feedback",
        "P004",
        decision="feedback_recorded",
        student_id="ST005",
        text="The workshop moved too quickly.",
    )["feedback"]
    task = p.call(
        "escalate_to_coach",
        "P004",
        decision="task_created",
        student_id="ST006",
        reason="timing",
        summary="Please help find an evening slot.",
    )["task"]
    check(
        feedback["student_id"] == "ST005"
        and feedback["feedback_id"]
        and task["student_id"] == "ST006"
        and task["coach_id"] == "C02"
        and task["task_id"]
        and p.writes() == 2,
        "Incorrect routing or receipt count.",
    )
    return "One feedback receipt and one task for the other sibling’s assigned coach were recorded."
