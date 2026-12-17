"""One source for runtime argument validation and the schemas in GET /tools."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Day = Annotated[
    str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$", json_schema_extra={"format": "date"})
]


class ToolError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Call(StrictModel):
    caller_id: str = Field(
        min_length=1, description="Authenticated app identity, outside tool arguments."
    )
    role: Literal["teen", "parent", "coach"]
    args: dict


class Lookup(StrictModel):
    name: Text | None = Field(None, description="Optional partial or full student name.")


class Student(StrictModel):
    student_id: Text = Field(
        description="Exact ID selected from list_students. Never guess from a name."
    )


class Sessions(Student):
    status: Literal["upcoming", "past"] | None = Field(
        None, description="Omit for the full history and schedule."
    )


class Progress(Student):
    start: Day | None = Field(None, alias="from", description="First date, inclusive (YYYY-MM-DD).")
    end: Day | None = Field(None, alias="to", description="Last date, inclusive (YYYY-MM-DD).")


class Search(StrictModel):
    query: Text = Field(description="One question about the programme, without personal details.")


class Move(StrictModel):
    session_id: Text = Field(description="Exact upcoming session ID from list_sessions.")
    new_datetime: Text = Field(
        description="Requested start as ISO 8601 with offset, e.g. 2026-12-28T17:30:00+05:30.",
        json_schema_extra={"format": "date-time"},
    )


class Escalation(Student):
    reason: Text = Field(description="Short label for the issue, e.g. mentor_change.")
    summary: Text = Field(description="What the caller wants the assigned coach to resolve.")


class Feedback(Student):
    text: Text = Field(description="Feedback or complaint in the caller’s own words.")
