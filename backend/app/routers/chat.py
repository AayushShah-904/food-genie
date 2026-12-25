"""Streaming SSE chat endpoint for the Genie web agent."""

import json

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.agent.chat import stream_genie_turn
from app.db.models import User
from app.routers.auth import get_current_user

router = APIRouter(prefix="/api", tags=["chat"])


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(..., min_length=1)


def _format_exception(exc: BaseException) -> str:
    if isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        parts = [_format_exception(sub) for sub in exc.exceptions]
        return " | ".join(parts)
    msg = str(exc).upper()
    if any(t in msg for t in ("503", "UNAVAILABLE", "HIGH DEMAND", "OVERLOADED")):
        return "Genie is temporarily busy due to high demand. Please send your message again in a few seconds."
    if any(t in msg for t in ("429", "RESOURCE_EXHAUSTED", "QUOTA")):
        return "Genie hit the API rate limit for the moment. Please wait 30–60 seconds and try again."
    return f"{type(exc).__name__}: {exc}"


@router.post("/chat")
async def chat_stream(
    body: ChatRequest,
    authorization: str | None = Header(default=None),
    user: User = Depends(get_current_user),
):
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing Authorization header")
    raw_token = authorization.replace("Bearer ", "").replace("bearer ", "").strip()
    msgs = [{"role": m.role, "content": m.content} for m in body.messages]

    async def event_generator():
        try:
            async for event in stream_genie_turn(
                user=user,
                bearer_token=raw_token,
                messages=msgs,
            ):
                yield f"data: {json.dumps(event)}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'message': _format_exception(exc)})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )
