"""Run a single local service instance against Alcovia's synthetic records."""

from pathlib import Path
from typing import Annotated

from fastapi import Body, FastAPI, Header
from fastapi import Path as PathParameter
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .contracts import Call, ToolError
from .store import Store, source
from .tools import TOOLS, catalogue, invoke


def create_app(log_path: Path = Path("actions_log.jsonl")) -> FastAPI:
    app = FastAPI(
        title="Alcovia assistant tools",
        description="Use GET /tools to choose a tool and inspect its arguments. "
        "The logged-in app supplies caller_id and role. This local demo uses synthetic identities.",
    )
    db = Store(log_path)

    @app.exception_handler(ToolError)
    async def refused(request, exc):
        return JSONResponse({"ok": False, "error": {"code": exc.code, "message": str(exc)}})

    @app.exception_handler(RequestValidationError)
    async def invalid_body(request, exc):
        # Framework errors can echo private input. Keep the contract even for malformed JSON.
        return await refused(
            request, ToolError("invalid_request", "Supply caller_id, role and an args object.")
        )

    @app.exception_handler(OSError)
    async def storage_error(request, exc):
        return JSONResponse(
            {
                "ok": False,
                "error": {
                    "code": "invalid_request",
                    "message": "Storage unavailable. Check the result before retrying.",
                },
            },
            status_code=503,
        )

    @app.get("/tools")
    def describe_tools():
        """List the eight operations with their JSON argument schemas."""
        return catalogue()

    examples = {
        row["tool"]: {"summary": row["tool"], "value": row["request"]}
        for row in source("sample_calls")
    }

    @app.post("/tools/{tool_name}")
    def call_tool(
        tool_name: Annotated[str, PathParameter(json_schema_extra={"enum": list(TOOLS)})],
        body: Annotated[Call, Body(openapi_examples=examples)],
        idempotency_key: str | None = Header(
            None,
            min_length=1,
            max_length=128,
            description="Optional for actions. Reuse only when retrying the same request.",
        ),
    ):
        """Select the same tool in both dropdowns to try a published example.

        A refusal has ok=false and a structured error. Action examples will write to
        the local log. Reset before replaying a sequence."""
        with db.lock:
            return {"ok": True, "data": invoke(db, tool_name, body, idempotency_key)}

    @app.post("/reset")
    def reset():
        """Restore original sessions and clear all local receipts, quotas and actions."""
        with db.lock:
            db.reset()
        return {"ok": True, "data": {}}

    return app
