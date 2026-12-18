"""Serve the website and the two read-only views it needs beside the eight tools."""

import mimetypes
from datetime import timedelta
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from . import schedule
from .contracts import Call, Move, StrictModel, Text, ToolError
from .store import Store, source

SITE = Path(__file__).resolve().parent.parent / "web"
# An unchanged file costs a 304, never a stale page. Each file is used only as its stated type.
HEADERS = {"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"}
# The page runs its own files and nothing else: no inline code, no other origin, no plugins.
POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self'; "
    "connect-src 'self'; base-uri 'none'; form-action 'self'"
)
TEXT_FILES = (".css", ".js", ".json", ".svg")

# Slim containers and some Windows machines lack these, and browsers refuse modules sent as text.
for kind, ending in (
    ("text/javascript", ".js"),
    ("image/webp", ".webp"),
    ("font/woff2", ".woff2"),
):
    mimetypes.add_type(kind, ending)

# The dataset has no calendar of free time. Offer the half hours mentors already start at,
# and let the scheduling rules decide which of them this booking could move to.
STARTS = ("16:00", "16:30", "17:00", "17:30", "18:00", "18:30", "19:00")
DAYS_AHEAD = 21
ABOUT_THE_BOOKING = {"paused_enrolment", "not_upcoming", "monthly_limit"}


class Booking(StrictModel):
    session_id: Text


def people(db: Store) -> dict:
    """List the synthetic identities for the demo's "View as" menu. Real sign-in replaces it."""
    names = {
        row[f"{kind}_id"]: " ".join(row["name"].split())
        for kind in ("student", "parent", "coach")
        for row in source("coaches" if kind == "coach" else f"{kind}s")
    }
    return {
        "now": db.now.isoformat(),
        "people": [{"id": key, "role": role, "name": names[key]} for role, key in db.access],
    }


def open_times(db: Store, call: Call) -> dict:
    """List the starts that reschedule_session would accept for one visible booking."""
    scope = db.scope(call)
    try:
        session_id = Booking.model_validate(call.args).session_id
    except ValidationError:
        raise ToolError("invalid_args", "Supply one session_id.") from None
    row = db.sessions.get(session_id, {})
    sid = row.get("student_id")
    if sid not in scope:
        raise ToolError(
            "outside_scope",
            "Use only records available to this caller. Do not retry with another identity.",
        )
    days, refusal = [], None
    for ahead in range(DAYS_AHEAD + 1):
        day = (db.now + timedelta(days=ahead)).date().isoformat()
        times = []
        for start in STARTS:
            move = Move(session_id=session_id, new_datetime=f"{day}T{start}:00+05:30")
            try:
                schedule.check_move(db, row, move)
            except ToolError as error:
                if error.reason in ABOUT_THE_BOOKING:
                    raise
                refusal = error
            else:
                times.append(start)
        if times:
            days.append({"date": day, "times": times})
    if not days:
        raise refusal
    used = db.moves[sid, db.now.strftime("%Y-%m")]
    return {"days": days, "moves_left": schedule.MONTHLY_LIMIT - used}


class Assets(StaticFiles):
    """Static files, with text compressed on the way out. Pictures and fonts already are."""

    def __init__(self, directory: Path):
        super().__init__(directory=directory)
        self.compressed = GZipMiddleware(super().__call__, minimum_size=1024, compresslevel=6)

    async def __call__(self, scope, receive, send):
        serve = self.compressed if scope["path"].endswith(TEXT_FILES) else super().__call__
        await serve(scope, receive, send)

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers.update(HEADERS)
        return response


def install(app: FastAPI, db: Store):
    """Add the site without touching the tool routes or their published schema."""

    @app.get("/site/people", include_in_schema=False)
    def list_people():
        return {"ok": True, "data": people(db)}

    @app.post("/site/open-times", include_in_schema=False)
    def list_open_times(body: Call):
        with db.lock:
            return {"ok": True, "data": open_times(db, body)}

    if SITE.is_dir():
        files = Assets(SITE / "assets")
        app.mount("/assets", files, name="assets")

        @app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
        def home(request: Request):
            page = SITE / "index.html"
            response = files.file_response(page, page.stat(), request.scope)
            response.headers["Content-Security-Policy"] = POLICY
            return response
