"""Session views and rescheduling policy. All comparisons use aware datetimes."""

import re
from datetime import datetime, timedelta

from .contracts import Move, ToolError
from .store import Store

# F017 supersedes F002. F016 describes the winter break in local calendar days.
NOTICE = timedelta(hours=12)
MONTHLY_LIMIT = 3


def start(row):
    return datetime.fromisoformat(row["start"])


def duration(row):
    return timedelta(minutes=row["duration_min"])


def visible_session(row, zone):
    visible = {
        k: row[k]
        for k in ("session_id", "student_id", "type", "mentor_name", "duration_min", "status")
    }
    visible["start"] = start(row).astimezone(zone).isoformat()
    visible["summary"] = row.get("summary_for_family") or None
    return visible


def matches(row, status, now):
    if status == "upcoming":
        return row["status"] == "scheduled" and start(row) > now
    if status == "past":
        return start(row) <= now and row["status"] != "cancelled"
    return True


def requested_time(value, zone):
    if not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt ][0-9]{2}:[0-9]{2}"
        r"(?::[0-9]{2}(?:\.[0-9]+)?)?(?:[Zz]|[+-][0-9]{2}:[0-5][0-9])?",
        value,
    ):
        raise ToolError("invalid_request", "Use an ISO date and time with a UTC offset.")
    try:
        result = datetime.fromisoformat(value.upper())
        if result.tzinfo is None:
            raise ToolError("needs_clarification", "Ask for a timezone or UTC offset.")
        return result.astimezone(zone)
    except (ValueError, OverflowError):
        raise ToolError("invalid_request", "Check the requested date and time.") from None


def check_move(db: Store, row: dict, args: Move) -> datetime:
    sid = row["student_id"]
    if db.students[sid]["status"] != "active":
        raise ToolError("forbidden", "A paused enrolment cannot move sessions.")
    if not matches(row, "upcoming", db.now):
        raise ToolError("invalid_request", "Only upcoming scheduled sessions can move.")
    new = requested_time(args.new_datetime, db.zone)
    if new == start(row):
        raise ToolError("invalid_request", "This is already the scheduled time.")
    if min(new, start(row)) < db.now + NOTICE:
        raise ToolError("invalid_request", "Both times must be at least 12 hours from now.")
    if db.moves[sid, db.now.strftime("%Y-%m")] >= MONTHLY_LIMIT:
        raise ToolError("invalid_request", "Monthly limit of three moves reached.")

    try:
        end = new + duration(row)
    except OverflowError:
        raise ToolError("invalid_request", "Choose an earlier date.") from None
    for instant in (new, end - timedelta(microseconds=1)):
        if (instant.month, instant.day) >= (12, 30) or (instant.month, instant.day) <= (1, 3):
            raise ToolError("invalid_request", "No sessions during 30 December to 3 January IST.")

    for other in db.sessions.values():
        if other["session_id"] == args.session_id or other["status"] != "scheduled":
            continue
        if other["student_id"] != sid and other["mentor_id"] != row["mentor_id"]:
            continue
        # Half-open intervals allow one session to begin as another ends.
        if new < start(other) + duration(other) and start(other) < end:
            raise ToolError(
                "invalid_request", "That time is unavailable. Ask for a different slot."
            )
    return new
