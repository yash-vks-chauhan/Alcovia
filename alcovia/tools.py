"""Tool handlers. Only the dispatcher decides whose records a caller can use."""

from datetime import date
from inspect import cleandoc
from uuid import uuid4

from pydantic import MISSING, ValidationError

from . import faqs, schedule
from .contracts import (
    Call,
    Escalation,
    Feedback,
    Lookup,
    Move,
    Progress,
    Search,
    Sessions,
    Student,
    ToolError,
)
from .store import Store


def _name_key(name: str) -> str:
    return " ".join(name.casefold().split()).replace("’", "'").replace("‘", "'")


def list_students(db, call, args, scope):
    """
    Find students visible to the caller, optionally by partial name. If several match, ask for
    the full name before selecting one. An empty list means no visible match. On forbidden,
    stop and keep the caller's identity unchanged.
    """
    query = "" if args.name is MISSING else _name_key(args.name)
    students = []
    for sid, row in db.students.items():
        if sid not in scope:
            continue
        if query in _name_key(row["name"]):
            students.append(
                {
                    "student_id": sid,
                    "name": " ".join(row["name"].split()),
                    "grade": row["grade"],
                    "coach_id": row["coach_id"],
                    "status": row["status"],
                }
            )
    return {"students": students}


def get_roadmap(db, call, args, scope):
    """
    Read goals, milestones and their recorded status. Check updated_at against get_progress
    before claiming completion. Explain any disagreement. On not_found, say the plan is
    missing and avoid conclusions about the student's goals.
    """
    plan = db.roadmaps.get(args.student_id)
    if plan is None:
        raise ToolError("roadmap_missing", "No roadmap is recorded for this student.")
    # Project the published fields at every level, even if the upstream export grows.
    goals = []
    for goal in plan["goals"]:
        milestones = [
            {k: row[k] for k in ("milestone_id", "title", "status", "due_date")}
            for row in goal["milestones"]
        ]
        goals.append({"goal_id": goal["goal_id"], "title": goal["title"], "milestones": milestones})
    return {"student_id": args.student_id, "updated_at": plan["updated_at"], "goals": goals}


def list_sessions(db, call, args, scope):
    """
    Find the next session with upcoming. Omit status to include cancellations. Trust start
    times over stale scheduled labels. A null summary means no shareable notes. If an existing
    booking falls in the winter break, verify with the coach before confirming attendance.
    """
    status = None if args.status is MISSING else args.status
    rows = [
        row
        for row in db.sessions.values()
        if row["student_id"] == args.student_id and schedule.matches(row, status, db.now)
    ]
    return {
        "sessions": [
            schedule.visible_session(row, db.zone) for row in sorted(rows, key=schedule.start)
        ]
    }


def get_progress(db, call, args, scope):
    """
    Read dated progress entries, earliest first. Omit either bound for an open range. On
    invalid_request, check dates and range order. Empty results mean no entries in that
    period. Do not infer that the student made no progress.
    """
    try:
        first = date.fromisoformat(args.start) if args.start is not MISSING else date.min
        last = date.fromisoformat(args.end) if args.end is not MISSING else date.max
    except ValueError:
        raise ToolError(
            "invalid_date_range", "Use real calendar dates in YYYY-MM-DD format."
        ) from None
    if first > last:
        raise ToolError("invalid_date_range", "The start date must not follow the end date.")
    entries = [
        e
        for e in db.progress.get(args.student_id, [])
        if first <= date.fromisoformat(e["date"]) <= last
    ]
    return {"entries": sorted(entries, key=lambda e: e["date"])}


def search_faqs(db, call, args, scope):
    """
    Find current programme policies for the caller's audience. Keep personal records out of
    the query. On needs_clarification, ask which topic to address. On not_found, say the
    answer is unavailable and offer to ask the coach.
    """
    return {"results": faqs.search(db.faqs, args.query, call.role)}


def reschedule_session(db, call, args, scope):
    """
    Move one active student's upcoming session only after the caller chooses a session from
    list_sessions and an explicit time. Ask for a different time on conflict. A retry can
    return an old receipt. Reread list_sessions before confirming the current booking.
    """
    row = db.sessions[args.session_id]
    when = schedule.check_move(db, row, args)
    return {"session": schedule.visible_session({**row, "start": when.isoformat()}, db.zone)}


def escalate_to_coach(db, call, args, scope):
    """
    Create a task for the student's assigned coach when the caller wants human follow-up. Ask
    for missing context. Record only the stated issue. This returns a task ID and sends no
    message. Do not submit twice.
    """
    task = {
        "task_id": f"T-{uuid4().hex}",
        "student_id": args.student_id,
        "coach_id": db.students[args.student_id]["coach_id"],
        "reason": args.reason,
    }
    return {"task": task}


def log_feedback(db, call, args, scope):
    """
    Record feedback or a complaint once at the caller's request. It returns a receipt without
    creating a coach task or sending messages. For requested follow-up use escalate_to_coach.
    """
    feedback = {"feedback_id": f"FB-{uuid4().hex}", "student_id": args.student_id}
    return {"feedback": feedback}


TOOLS = {
    "list_students": (Lookup, list_students, "read"),
    "get_roadmap": (Student, get_roadmap, "read"),
    "list_sessions": (Sessions, list_sessions, "read"),
    "get_progress": (Progress, get_progress, "read"),
    "search_faqs": (Search, search_faqs, "faq_matched"),
    "reschedule_session": (Move, reschedule_session, "rescheduled"),
    "escalate_to_coach": (Escalation, escalate_to_coach, "task_created"),
    "log_feedback": (Feedback, log_feedback, "feedback_recorded"),
}


def catalogue(db: Store):
    clock = f"Now is {db.now.isoformat()} (IST)."
    hours = schedule.NOTICE.total_seconds() / 3600
    start, end = schedule.BREAK_START, schedule.BREAK_END
    winter = f"{start[0]:02}-{start[1]:02} through {end[0]:02}-{end[1]:02} (MM-DD)"
    policy = (
        f"Both starts require {hours:g} hours' notice. At most {schedule.MONTHLY_LIMIT} moves "
        f"per student in the request month. No overlaps or moves into {winter}."
    )
    hints = {
        "get_progress": clock,
        "list_sessions": f"{clock} Winter break runs {winter}.",
        "reschedule_session": f"{clock} {policy}",
    }
    specs = []
    for name, (model, handler, _) in TOOLS.items():
        description = cleandoc(handler.__doc__).replace("\n", " ")
        if name in hints:
            description += " " + hints[name]
        specs.append(
            {
                "name": name,
                "description": description,
                "parameters": model.model_json_schema(),
            }
        )
    return specs


MISSING_HINTS = {
    "student_id": "Use list_students. If the student is unclear, ask for their full name.",
    "session_id": (
        "Use list_students if needed, then list_sessions with status upcoming. "
        "If several bookings match, ask for the current session date or time."
    ),
    "new_datetime": "Ask for the new date, time and time zone.",
    "query": "Ask which programme question the caller wants answered.",
    "reason": "Use a short label for the caller's stated issue.",
    "summary": "Ask what the caller wants the coach to resolve.",
    "text": "Ask for the feedback in the caller's own words.",
}


def invoke(db: Store, name: str, call: Call, key: str | None = None) -> tuple[dict, str]:
    """Return the public data and a separate internal decision for this request."""
    scope = db.scope(call)
    if name not in TOOLS:
        raise ToolError("unknown_tool", "Unknown tool. Consult GET /tools.")
    model, handler, success = TOOLS[name]
    try:
        args = model.model_validate(call.args)
    except ValidationError as error:
        missing = [e["loc"][0] for e in error.errors() if e["type"] == "missing"]
        if missing:
            guidance = " ".join(MISSING_HINTS[field] for field in missing)
            raise ToolError("missing_args", guidance) from None
        raise ToolError(
            "invalid_args", "Check argument names, types and values against GET /tools."
        ) from None

    if isinstance(args, Student):
        sid = args.student_id
    elif isinstance(args, Move):
        # Always derive ownership from the session, never a supplied student ID.
        sid = db.sessions.get(args.session_id, {}).get("student_id")
    else:
        return handler(db, call, args, scope), success
    if sid not in scope:
        raise ToolError(
            "outside_scope",
            "Use only records available to this caller. Do not retry with another identity.",
        )
    if isinstance(args, (Move, Escalation, Feedback)):
        prior = db.receipt(name, call, key)
        if prior is not None:
            return prior, "receipt_replayed"
        data = handler(db, call, args, scope)
        db.record(name, call, data, key)
        return data, success
    return handler(db, call, args, scope), success
