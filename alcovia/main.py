"""Run a single local service instance against Alcovia's synthetic records."""

from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from typing import Annotated

from fastapi import Body, FastAPI, Header
from fastapi import Path as PathParameter
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from . import website
from .contracts import OUTCOMES, Call, Refusal, Success, ToolError, ToolSpec
from .store import Store, source
from .tools import TOOLS, catalogue, invoke

STORAGE_ERROR = {
    "ok": False,
    "error": {
        "code": OUTCOMES["storage_unavailable"],
        "message": "Storage unavailable. Check the result before retrying.",
    },
}
STORAGE_RESPONSE = {
    "model": Refusal,
    "description": "The action log could not be updated.",
    "content": {"application/json": {"example": STORAGE_ERROR}},
}


def create_app(
    log_path: Path = Path("actions_log.jsonl"),
    *,
    on_decision: Callable[[dict[str, str]], None] | None = None,
) -> FastAPI:
    """Pass on_decision=events.append locally to observe tool, outcome and reason codes."""
    app = FastAPI(
        title="Alcovia assistant tools",
        description="Use GET /tools to choose a tool and inspect its arguments. "
        "The logged-in app supplies caller_id and role. This local demo uses synthetic identities.",
    )
    db = Store(log_path)

    def notify(name: str | None, reason: str):
        if on_decision is None or name is None:
            return
        tool = name if name in TOOLS else "unknown"
        # The observer never sees request data. Its failure must not undo a committed action.
        with suppress(Exception):
            on_decision({"tool": tool, "outcome": OUTCOMES[reason], "reason": reason})

    @app.exception_handler(ToolError)
    async def refused(request, exc):
        notify(request.path_params.get("tool_name"), exc.reason)
        return JSONResponse({"ok": False, "error": {"code": exc.code, "message": str(exc)}})

    @app.exception_handler(RequestValidationError)
    async def invalid_body(request, exc):
        # Never echo caller input in framework validation errors.
        return await refused(
            request, ToolError("invalid_envelope", "Supply caller_id, role and an args object.")
        )

    @app.exception_handler(OSError)
    async def storage_error(request, exc):
        notify(request.path_params.get("tool_name"), "storage_unavailable")
        return JSONResponse(STORAGE_ERROR, status_code=503)

    @app.get("/tools", response_model=list[ToolSpec])
    def describe_tools():
        """List the eight operations with their JSON argument schemas."""
        return catalogue(db)

    samples = source("sample_calls")
    requests = {row["tool"]: {"value": row["request"]} for row in samples}
    responses = {row["tool"]: {"value": row["response"]} for row in samples}
    responses["refusal"] = {
        "value": {
            "ok": False,
            "error": {"code": "forbidden", "message": "Use only records available to this caller."},
        }
    }

    @app.post(
        "/tools/{tool_name}",
        response_model=Success | Refusal,
        responses={
            200: {"description": "Check ok for success or a tool refusal."},
            "4XX": {"description": "HTTP error before tool dispatch."},
            503: STORAGE_RESPONSE,
        },
    )
    def call_tool(
        tool_name: Annotated[str, PathParameter(json_schema_extra={"enum": list(TOOLS)})],
        body: Annotated[Call, Body(openapi_examples=requests)],
        idempotency_key: str | None = Header(
            None,
            min_length=1,
            max_length=128,
            description="Optional for actions. Reuse only when retrying the same request.",
        ),
    ):
        """Select the same tool in both dropdowns to try a published example.

        Check ok first. A refusal contains an error code and a message. Action examples
        write to the local log. Reset before replaying a sequence.
        """
        with db.lock:
            data, reason = invoke(db, tool_name, body, idempotency_key)
        notify(tool_name, reason)
        return {"ok": True, "data": data}

    @app.post("/reset", response_model=Success, responses={503: STORAGE_RESPONSE})
    def reset():
        """Restore original sessions and clear all local receipts, quotas and actions."""
        with db.lock:
            db.reset()
        return {"ok": True, "data": {}}

    website.install(app, db)

    # Install examples after schema generation so FastAPI preserves explicit null summaries.
    operation = app.openapi()["paths"]["/tools/{tool_name}"]["post"]
    operation["responses"]["200"]["content"]["application/json"]["examples"] = responses
    return app
