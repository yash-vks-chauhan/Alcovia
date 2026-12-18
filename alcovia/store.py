"""Read-only source data with a replayable journal for the three action tools."""

import json
import logging
import os
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from zoneinfo import ZoneInfo

from .contracts import Call, ToolError

DATA = Path(__file__).resolve().parent.parent / "data"
logger = logging.getLogger(__name__)
RECEIPTS = {
    "reschedule_session": (
        "session",
        {
            "session_id",
            "student_id",
            "type",
            "mentor_name",
            "start",
            "duration_min",
            "status",
            "summary",
        },
    ),
    "log_feedback": ("feedback", {"feedback_id", "student_id"}),
    "escalate_to_coach": ("task", {"task_id", "student_id", "coach_id", "reason"}),
}


def source(name):
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


def progress_date(value):
    if "/" in value:
        return datetime.strptime(value, "%d/%m/%Y").date()
    return date.fromisoformat(value)


class Store:
    def __init__(self, log: Path):
        self.lock = Lock()
        self.log = log
        meta = source("meta")
        self.zone = ZoneInfo(meta["timezone"])
        self.now = datetime.fromisoformat(meta["now"]).astimezone(self.zone)
        self.students = {s["student_id"]: s for s in source("students")}
        self.roadmaps = {r["student_id"]: r for r in source("roadmaps")}
        self.faqs = source("faqs")
        self.progress = defaultdict(list)
        for row in source("progress_logs"):
            sid = row["student_id"].strip().upper()
            self.progress[sid].append(
                {
                    "student_id": sid,
                    "log_id": row["log_id"],
                    "date": progress_date(row["date"]).isoformat(),
                    "text": row["text"],
                }
            )

        # Require agreement on both sides of a relationship. Drop contact details.
        self.access = {("teen", sid): {sid} for sid in self.students}
        for parent in source("parents"):
            pid = parent["parent_id"]
            self.access["parent", pid] = {
                sid for sid in parent["student_ids"] if pid in self.students[sid]["parent_ids"]
            }
        for coach in source("coaches"):
            cid = coach["coach_id"]
            self.access["coach", cid] = {
                sid for sid in coach["student_ids"] if cid == self.students[sid]["coach_id"]
            }

        self.original = {}
        for row in source("sessions"):
            key = row["session_id"]
            if self.original.setdefault(key, row) != row:
                raise ValueError("Conflicting session records")
        self.sessions = self.original.copy()
        self.moves = Counter()
        self.issued = Counter()  # receipts recorded so far, by kind, for numbering the next one
        self.receipts = {}
        self._append_blocked = False
        if log.exists():
            self._replay()

    def _replay(self):
        # Byte offsets still work when a write stopped in the middle of a UTF-8 character.
        with self.log.open("r+b") as entries:
            for number, line in enumerate(entries, 1):
                try:
                    event = json.loads(line.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    if entries.read(1):
                        raise ValueError(f"Corrupt action log at line {number}") from None
                    # Save the original bytes before touching the journal. If backup fails,
                    # leave the entire file intact and let startup fail.
                    with NamedTemporaryFile(
                        dir=self.log.parent, prefix=self.log.name + ".damaged-", delete=False
                    ) as backup:
                        backup.write(line)
                        backup.flush()
                        os.fsync(backup.fileno())
                    entries.truncate(entries.tell() - len(line))
                    logger.warning("Saved damaged action log line %d to %s", number, backup.name)
                    return

                try:
                    # Complete JSON with an unknown action or a missing receipt is not a
                    # torn write. Stop rather than replaying an incomplete history.
                    self._validate_record(event)
                    self._apply(event)
                except (KeyError, TypeError, ValueError):
                    raise ValueError(f"Invalid action record at line {number}") from None
                if not line.endswith(b"\n"):
                    # The receipt was complete. Keep it separate from the next append.
                    entries.write(b"\n")

    def _validate_record(self, event):
        # A retry returns the saved receipt directly. Reject missing or unexpected fields.
        kind, fields = RECEIPTS[event["tool"]]
        data = event["result"]
        row = data[kind]
        if not isinstance(row, dict) or set(data) != {kind} or set(row) != fields:
            raise ValueError
        ref = row[f"{kind}_id"]
        if not isinstance(ref, str) or not ref.strip():
            raise ValueError
        if datetime.fromisoformat(event["timestamp"]).tzinfo is None:
            raise ValueError

        student = self.students[row["student_id"]]
        if kind == "session":
            if datetime.fromisoformat(row["start"]).tzinfo is None:
                raise ValueError
            if self.original[ref]["student_id"] != row["student_id"]:
                raise ValueError
        elif kind == "task" and row["coach_id"] != student["coach_id"]:
            raise ValueError

    def scope(self, call: Call) -> set[str]:
        ids = self.access.get((call.role, call.caller_id))
        if ids is None:
            raise ToolError("unknown_identity", "This identity cannot use the tools.")
        return ids

    def receipt(self, tool, call, key):
        if key is None:
            return None
        event = self.receipts.get((call.role, call.caller_id, key))
        if event is None:
            return None
        if event["tool"] != tool or event["args"] != call.args:
            raise ToolError("key_conflict", "Use a fresh Idempotency-Key for a different action.")
        return event["result"]

    def next_id(self, kind: str, prefix: str) -> str:
        # Numbered as in sample_calls.json: T-0001 is the first task since the last reset.
        # Counting recorded receipts survives restarts, and a failed append consumes no number.
        return f"{prefix}-{self.issued[kind] + 1:04}"

    def _apply(self, event):
        self.issued[RECEIPTS[event["tool"]][0]] += 1
        if event["tool"] == "reschedule_session":
            session = event["result"]["session"]
            sid = session["session_id"]
            self.sessions[sid] = {**self.sessions[sid], "start": session["start"]}
            self.moves[session["student_id"], event["timestamp"][:7]] += 1
        if "key" in event:
            self.receipts[event["role"], event["caller_id"], event["key"]] = event

    def record(self, tool, call, result, key):
        # One journal entry describes the request and the receipt it produced.
        event = {
            "tool": tool,
            "timestamp": self.now.isoformat(),
            **call.model_dump(),
            "result": result,
        }
        if key is not None:
            event["key"] = key
        self._append(json.dumps(event) + "\n")
        self._apply(event)

    def _append(self, line):
        if self._append_blocked:
            raise OSError("Journal requires recovery before further writes.")
        # The caller holds the lock throughout. A failed open leaves the journal intact.
        try:
            boundary = self.log.stat().st_size
        except FileNotFoundError:
            boundary = 0
        stream = self.log.open("a", encoding="utf-8")
        try:
            with stream as log:
                if log.write(line) != len(line):
                    raise OSError("Incomplete action log append.")
                log.flush()
                os.fsync(log.fileno())
        except OSError:
            # Close first so buffered bytes cannot spill into a later record. If rollback
            # itself fails, leave writes blocked until restart recovery or an explicit reset.
            self._append_blocked = True
            os.truncate(self.log, boundary)
            self._append_blocked = False
            raise

    def reset(self):
        self.log.write_text("", encoding="utf-8")
        self.sessions = self.original.copy()
        self.moves.clear()
        self.issued.clear()
        self.receipts.clear()
        self._append_blocked = False
