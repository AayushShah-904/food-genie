"""Per-request Bearer authentication for the Streamable HTTP MCP server."""

from __future__ import annotations

from contextvars import ContextVar

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.db.models import User
from app.db.session import SessionLocal
from app.services.auth import get_user_by_bearer_token

_current_user_id: ContextVar[str | None] = ContextVar("mcp_current_user_id", default=None)


def get_current_mcp_user_id() -> str | None:
    return _current_user_id.get()


def load_authenticated_user(db) -> User:
    user_id = get_current_mcp_user_id()
    if not user_id:
        raise PermissionError("Missing authenticated MCP user context.")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise PermissionError("Authenticated user no longer exists.")
    return user


class MCPBearerAuthMiddleware:
    """ASGI middleware authenticating every request to /mcp using Bearer token."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Allow CORS preflight through
        if scope.get("method") == "OPTIONS":
            await self.app(scope, receive, send)
            return

        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        auth_header = headers.get("authorization")

        db = SessionLocal()
        try:
            user = get_user_by_bearer_token(db, auth_header)
        finally:
            db.close()

        if not user:
            response = JSONResponse(
                status_code=401,
                content={
                    "error": "unauthorized",
                    "message": "Valid Authorization: Bearer <token> header required. Create a test token via POST /api/eval/token.",
                },
            )
            await response(scope, receive, send)
            return

        token = _current_user_id.set(user.id)
        try:
            await self.app(scope, receive, send)
        finally:
            _current_user_id.reset(token)
