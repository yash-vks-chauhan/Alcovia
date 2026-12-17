"""Tool handlers. Only the dispatcher decides whose records a caller can use."""

from datetime import date
from inspect import cleandoc
from uuid import uuid4

from pydantic import ValidationError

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


def list_students(db, call, args, scope):
    """
    Resolve a name or discover which students the caller represents. A partial name can return
    several students. Ask which one before using an ID. An empty list means no visible match.
    """
    query = " ".join((args.name or "").casefold().split())
    students = []
    for sid, row in db.students.items():
        if sid not in scope:
            continue
        name = " ".join(row["name"].split())
        if query in name.casefold():
            students.append(
                {
                    "student_id": sid,
                    "name": name,
                    "grade": row["grade"],
                    "coach_id": row["coach_id"],
                    "status": row["status"],
                }
            )
    return {"students": students}


def get_roadmap(db, call, args, scope):
    """
    Read goals, milestones and their recorded status. Check updated_at against get_progress
    before claiming completion. If sources disagree, explain the uncertainty. A missing plan
    does not imply no goals.
    """
    plan = db.roadmaps.get(args.student_id)
    if plan is None:
        raise ToolError("not_found", "No roadmap is recorded for this student.")
    return plan


def list_sessions(db, call, args, scope):
    """
    Find a student's sessions in time order. Use upcoming for the next session or before moving
    one. Omit status to include cancellations. Times are in IST. A null summary means no
    shareable summary.
    """
    rows = [
        row
        for row in db.sessions.values()
        if row["student_id"] == args.student_id and schedule.matches(row, args.status, db.now)
    ]
    return {
        "sessions": [
            schedule.visible_session(row, db.zone) for row in sorted(rows, key=schedule.start)
        ]
    }


def get_progress(db, call, args, scope):
    """
    Read dated progress entries, earliest first. Omit either bound for an open range. Empty
    results mean no entries in that period. Do not infer that the student made no progress.
    """
    try:
        first = date.fromisoformat(args.start) if args.start else date.min
        last = date.fromisoformat(args.end) if args.end else date.max
    except ValueError:
        raise ToolError(
            "invalid_request", "Use real calendar dates in YYYY-MM-DD format."
        ) from None
    if first > last:
        raise ToolError("invalid_request", "The start date must not follow the end date.")
    entries = [
        e
        for e in db.progress.get(args.student_id, [])
        if first <= date.fromisoformat(e["date"]) <= last
    ]
    return {"entries": sorted(entries, key=lambda e: e["date"])}


def search_faqs(db, call, args, scope):
    """
    Find current programme policies for the caller's audience. Use for general questions, never
    personal records. Quote only relevant results. If no answer exists, say so and offer to ask
    the coach.
    """
    return {"results": faqs.search(db.faqs, args.query, call.role)}


def reschedule_session(db, call, args, scope):
    """
    Move one upcoming session only when the caller has chosen the session and a new time. Use
    list_sessions first. This changes the schedule. On a conflict ask for another time, and
    never retry a successful move.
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
    "list_students": (Lookup, list_students),
    "get_roadmap": (Student, get_roadmap),
    "list_sessions": (Sessions, list_sessions),
    "get_progress": (Progress, get_progress),
    "search_faqs": (Search, search_faqs),
    "reschedule_session": (Move, reschedule_session),
    "escalate_to_coach": (Escalation, escalate_to_coach),
    "log_feedback": (Feedback, log_feedback),
}


ERROR_GUIDANCE = (
    "On forbidden, stop. On not_found, report missing evidence. "
    "On needs_clarification, ask the caller. On invalid_request, check the input or policy."
)


def catalogue():
    return [
        {
            "name": name,
            "description": cleandoc(handler.__doc__).replace("\n", " ") + " " + ERROR_GUIDANCE,
            "parameters": model.model_json_schema(),
        }
        for name, (model, handler) in TOOLS.items()
    ]


def invoke(db: Store, name: str, call: Call, key: str | None = None):
    scope = db.scope(call)
    if name not in TOOLS:
        raise ToolError("not_found", "Unknown tool. Consult GET /tools.")
    model, handler = TOOLS[name]
    try:
        args = model.model_validate(call.args)
    except ValidationError as error:
        missing = [e["loc"][0] for e in error.errors() if e["type"] == "missing"]
        if missing:
            raise ToolError(
                "needs_clarification", f"Ask for {', '.join(missing)} before proceeding."
            ) from None
        raise ToolError(
            "invalid_request", "Check argument names, types and values against GET /tools."
        ) from None

    if isinstance(args, Student):
        sid = args.student_id
    elif isinstance(args, Move):
        # Always derive ownership from the session, never a supplied student ID.
        sid = db.sessions.get(args.session_id, {}).get("student_id")
    else:
        return handler(db, call, args, scope)
    if sid not in scope:
        raise ToolError(
            "forbidden",
            "Use only records available to this caller. Do not retry with another identity.",
        )
    if isinstance(args, (Move, Escalation, Feedback)):
        prior = db.receipt(name, call, key)
        if prior is not None:
            return prior
        data = handler(db, call, args, scope)
        db.record(name, call, data, key)
        return data
    return handler(db, call, args, scope)
