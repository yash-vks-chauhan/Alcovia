"""Run a single local service instance against Alcovia's synthetic records."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .contracts import Call, ToolError
from .store import Store
from .tools import catalogue, invoke


def create_app(log_path: Path = Path("actions_log.jsonl")) -> FastAPI:
    app = FastAPI(title="Alcovia assistant tools")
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
        return catalogue()

    @app.post("/tools/{tool_name}")
    def call_tool(tool_name: str, body: Call):
        with db.lock:
            return {"ok": True, "data": invoke(db, tool_name, body)}

    @app.post("/reset")
    def reset():
        with db.lock:
            db.reset()
        return {"ok": True, "data": {}}

    return app
