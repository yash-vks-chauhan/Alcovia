"""Read-only source data with a replayable journal for the three action tools."""

import json
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path
from threading import Lock
from zoneinfo import ZoneInfo

from .contracts import Call, ToolError

DATA = Path(__file__).resolve().parent.parent / "data"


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
        self.receipts = {}
        if log.exists():
            with log.open(encoding="utf-8") as entries:
                for line in entries:
                    self._apply(json.loads(line))

    def scope(self, call: Call) -> set[str]:
        ids = self.access.get((call.role, call.caller_id))
        if ids is None:
            raise ToolError("forbidden", "This identity cannot use the tools.")
        return ids

    def receipt(self, tool, call, key):
        if key is None:
            return None
        event = self.receipts.get((call.role, call.caller_id, key))
        if event is None:
            return None
        if event["tool"] != tool or event["args"] != call.args:
            raise ToolError(
                "invalid_request", "Use a fresh Idempotency-Key for a different action."
            )
        return event["result"]

    def _apply(self, event):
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
        with self.log.open("a", encoding="utf-8") as log:
            log.write(json.dumps(event) + "\n")
        self._apply(event)

    def reset(self):
        self.log.write_text("", encoding="utf-8")
        self.sessions = self.original.copy()
        self.moves.clear()
        self.receipts.clear()
