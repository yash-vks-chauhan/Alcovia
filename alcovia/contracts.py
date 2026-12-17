"""One source for runtime argument validation and the schemas in GET /tools."""

from typing import Annotated, Literal

from pydantic import MISSING, BaseModel, ConfigDict, Field, StringConstraints

# Omitted filters are allowed. JSON null and blank strings are never valid inputs.
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, pattern=r"\S")]
LOCAL_DATETIME = (
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt](?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]"
    r"(?:\.[0-9]{1,6})?"
)
UTC_OFFSET = r"(?:[Zz]|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
Day = Annotated[
    str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$", json_schema_extra={"format": "date"})
]

# Only these internal decisions and their public outcomes can reach a developer callback.
OUTCOMES = {
    "read": "ok",
    "faq_matched": "ok",
    "rescheduled": "ok",
    "task_created": "ok",
    "feedback_recorded": "ok",
    "receipt_replayed": "ok",
    "outside_scope": "forbidden",
    "unknown_identity": "forbidden",
    "paused_enrolment": "forbidden",
    "unknown_tool": "not_found",
    "roadmap_missing": "not_found",
    "faq_no_answer": "not_found",
    "missing_args": "needs_clarification",
    "missing_offset": "needs_clarification",
    "faq_ambiguous": "needs_clarification",
    "invalid_envelope": "invalid_request",
    "invalid_args": "invalid_request",
    "invalid_date_range": "invalid_request",
    "invalid_datetime": "invalid_request",
    "not_upcoming": "invalid_request",
    "unchanged_time": "invalid_request",
    "notice_period": "invalid_request",
    "monthly_limit": "invalid_request",
    "blocked_dates": "invalid_request",
    "slot_conflict": "invalid_request",
    "key_conflict": "invalid_request",
    "storage_unavailable": "invalid_request",
}


class ToolError(Exception):
    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason
        self.code = OUTCOMES[reason]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Call(StrictModel):
    caller_id: str = Field(
        min_length=1, description="Authenticated app identity, outside tool arguments."
    )
    role: Literal["teen", "parent", "coach"]
    args: dict


class Lookup(StrictModel):
    name: Text | MISSING = Field(MISSING, description="Optional partial or full student name.")


class Student(StrictModel):
    student_id: Text = Field(
        description="Exact ID selected from list_students. Never guess from a name."
    )


class Sessions(Student):
    status: Literal["upcoming", "past"] | MISSING = Field(
        MISSING, description="Omit for the full history and schedule."
    )


class Progress(Student):
    start: Day | MISSING = Field(
        MISSING, alias="from", description="First date, inclusive (YYYY-MM-DD)."
    )
    end: Day | MISSING = Field(
        MISSING, alias="to", description="Last date, inclusive (YYYY-MM-DD)."
    )


class Search(StrictModel):
    query: Text = Field(description="One question about the programme, without personal details.")


class Move(StrictModel):
    session_id: Text = Field(description="Exact upcoming session ID from list_sessions.")
    new_datetime: str = Field(
        description="Requested local start with seconds and explicit offset, e.g. 2026-12-28T17:30:00+05:30.",
        # Keep missing offsets distinguishable from invalid dates in schedule.requested_time.
        json_schema_extra={"format": "date-time", "pattern": f"^{LOCAL_DATETIME}{UTC_OFFSET}$"},
    )


class Escalation(Student):
    reason: Text = Field(description="Short label for the issue, e.g. mentor_change.")
    summary: Text = Field(description="What the caller wants the assigned coach to resolve.")


class Feedback(Student):
    text: Text = Field(description="Feedback or complaint in the caller’s own words.")


class Success(StrictModel):
    ok: Literal[True]
    data: dict


class Problem(StrictModel):
    code: Literal["forbidden", "not_found", "invalid_request", "needs_clarification"]
    message: str


class Refusal(StrictModel):
    ok: Literal[False]
    error: Problem


class ToolSpec(StrictModel):
    name: str
    description: str
    parameters: dict
