"""Genie Agent loop powered by Google Gemini calling the live /mcp server."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncGenerator
from typing import Any

from google import genai
from google.genai import types
from mcp import ClientSession
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

from datetime import datetime, timezone

from app.agent.prompts import build_system_prompt
from app.config import settings
from app.db.models import OrderConfirmation, Restaurant, User
from app.db.session import SessionLocal
from app.services import commerce

# Tool declarations mirroring the 8 MCP tools cleanly for Gemini function calling
TOOL_DECLARATIONS = [
    types.FunctionDeclaration(
        name="search_restaurants",
        description="Search open restaurants & safe dishes matching the user's diet, allergens, price, spice, and ETA.",
        parameters=types.Schema(
            type="OBJECT",
            properties={
                "city": types.Schema(type="STRING"),
                "cuisine": types.Schema(type="STRING"),
                "query": types.Schema(type="STRING"),
                "max_price": types.Schema(type="INTEGER"),
                "min_rating": types.Schema(type="NUMBER"),
                "max_eta_mins": types.Schema(type="INTEGER"),
                "spice_min": types.Schema(type="INTEGER", description="0 to 5"),
                "spice_max": types.Schema(type="INTEGER", description="0 to 5"),
                "open_only": types.Schema(type="BOOLEAN"),
                "limit": types.Schema(type="INTEGER"),
            },
        ),
    ),
    types.FunctionDeclaration(
        name="get_menu",
        description="Get a restaurant's menu (e.g. restaurant_id='R001') with per-dish safety flags.",
        parameters=types.Schema(
            type="OBJECT",
            properties={
                "restaurant_id": types.Schema(type="STRING"),
                "safe_only": types.Schema(type="BOOLEAN"),
            },
            required=["restaurant_id"],
        ),
    ),
    types.FunctionDeclaration(
        name="add_to_cart",
        description="Add or update a dish in the cart (quantity=0 removes). Enforces diet, allergen, and closed-restaurant guardrails.",
        parameters=types.Schema(
            type="OBJECT",
            properties={
                "dish_id": types.Schema(type="STRING"),
                "quantity": types.Schema(type="INTEGER"),
                "replace_cart": types.Schema(type="BOOLEAN"),
            },
            required=["dish_id"],
        ),
    ),
    types.FunctionDeclaration(
        name="view_cart",
        description="View the authenticated user's current cart, totals, ETA, and budget warnings.",
        parameters=types.Schema(type="OBJECT", properties={}),
    ),
    types.FunctionDeclaration(
        name="preview_order",
        description="Preview the current cart, re-run all guardrails, and generate a single-use expiring confirmation_id.",
        parameters=types.Schema(type="OBJECT", properties={}),
    ),
    types.FunctionDeclaration(
        name="place_order",
        description="Place an order using a valid confirmation_id from preview_order. Only call after explicit user confirmation.",
        parameters=types.Schema(
            type="OBJECT",
            properties={
                "confirmation_id": types.Schema(type="STRING"),
                "confirm_high_value": types.Schema(type="BOOLEAN"),
            },
            required=["confirmation_id"],
        ),
    ),
    types.FunctionDeclaration(
        name="track_order",
        description="Track an order's live status and event timeline.",
        parameters=types.Schema(
            type="OBJECT",
            properties={"order_id": types.Schema(type="STRING")},
            required=["order_id"],
        ),
    ),
    types.FunctionDeclaration(
        name="cancel_order",
        description="Cancel an order if it is still PLACED or ACCEPTED.",
        parameters=types.Schema(
            type="OBJECT",
            properties={"order_id": types.Schema(type="STRING")},
            required=["order_id"],
        ),
    ),
]


_FALLBACK_MODELS = ("gemini-3.1-flash-lite", "gemini-3.8-flash")

def _is_transient_gemini_error(exc: Exception) -> bool:
    msg = str(exc).upper()
    return any(
        token in msg
        for token in ("503", "UNAVAILABLE", "HIGH DEMAND", "OVERLOADED", "429", "RESOURCE_EXHAUSTED")
    )


async def _generate_with_retry(
    client: genai.Client,
    *,
    primary_model: str,
    contents: list[types.Content],
    config: types.GenerateContentConfig,
    max_retries: int = 2,
) -> Any:
    """Retry transient 503/429 spikes with backoff, then try lighter fallback models."""
    models_to_try = [primary_model] + [m for m in _FALLBACK_MODELS if m != primary_model]
    last_exc: Exception | None = None

    for idx, model_name in enumerate(models_to_try):
        attempts = max_retries + 1 if idx == 0 else 1
        for attempt in range(attempts):
            try:
                return await asyncio.to_thread(
                    client.models.generate_content,
                    model=model_name,
                    contents=contents,
                    config=config,
                )
            except Exception as exc:
                if not _is_transient_gemini_error(exc):
                    raise
                last_exc = exc
                if attempt < attempts - 1:
                    await asyncio.sleep(1.5 * (attempt + 1))

    assert last_exc is not None
    raise last_exc


def _extract_past_favorites(user: User) -> list[str]:
    db = SessionLocal()
    try:
        orders = commerce.list_user_orders(db, user, limit=15)
        rest_ids = {o.get("restaurant_id") for o in orders if o.get("restaurant_id")}
        if not rest_ids:
            return []
        city_rests = (
            db.query(Restaurant.id)
            .filter(Restaurant.id.in_(rest_ids), Restaurant.city.ilike(user.city))
            .all()
        )
        allowed_ids = {r[0] for r in city_rests}
        names: list[str] = []
        for o in orders:
            rid = o.get("restaurant_id")
            rname = o.get("restaurant_name")
            if rid in allowed_ids and rname and rname not in names:
                names.append(rname)
        return names
    finally:
        db.close()


def _get_current_cart(user: User) -> dict[str, Any]:
    db = SessionLocal()
    try:
        fresh_user = db.query(User).filter(User.id == user.id).first()
        return commerce.get_cart_summary(db, fresh_user) if fresh_user else {"empty": True}
    finally:
        db.close()


def _looks_like_cart_edit(messages: list[dict[str, str]]) -> bool:
    last_user = next(
        ((m.get("content") or "").lower() for m in reversed(messages) if m.get("role") == "user"),
        "",
    )
    if not last_user:
        return False
    triggers = (
        "make it ",
        "double it",
        "quantity",
        "qty",
        "remove ",
        "delete ",
        "one more",
        "two of",
        "kar do",
        "ek aur",
        "hata do",
        "add ",
    )
    return any(t in last_user for t in triggers)


def _get_pending_confirmation(user: User) -> dict[str, Any] | None:
    db = SessionLocal()
    try:
        conf = (
            db.query(OrderConfirmation)
            .filter(
                OrderConfirmation.user_id == user.id,
                OrderConfirmation.used_at.is_(None),
            )
            .order_by(OrderConfirmation.created_at.desc())
            .first()
        )
        if not conf:
            return None
        expires_at = conf.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at < datetime.now(timezone.utc):
            return None
        return {
            "confirmation_id": conf.id,
            "total": conf.total,
            "requires_high_value_confirm": conf.requires_high_value_confirm,
        }
    finally:
        db.close()


def _parse_mcp_result(result: Any) -> dict[str, Any]:
    if getattr(result, "structuredContent", None) and isinstance(result.structuredContent, dict):
        sc = result.structuredContent
        if "result" in sc and isinstance(sc["result"], dict):
            return sc["result"]
        return sc
    texts = [c.text for c in (getattr(result, "content", None) or []) if hasattr(c, "text")]
    if texts:
        try:
            return json.loads(texts[0])
        except Exception:
            return {"raw": texts[0]}
    return {"ok": True}


def _build_contents(messages: list[dict[str, str]]) -> list[types.Content]:
    contents: list[types.Content] = []
    for msg in messages:
        role = "model" if msg.get("role") == "assistant" else "user"
        text = (msg.get("content") or "").strip()
        if not text:
            continue
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=text)]))
    return contents


async def stream_genie_turn(
    *,
    user: User,
    bearer_token: str,
    messages: list[dict[str, str]],
    mcp_url: str | None = None,
    max_steps: int = 8,
) -> AsyncGenerator[dict[str, Any], None]:
    """Run one multi-step Gemini turn over the live /mcp server, yielding SSE events."""
    if not settings.gemini_api_key:
        yield {
            "type": "error",
            "message": "GEMINI_API_KEY is not configured on the backend. Add it to backend/.env to enable Genie chat.",
        }
        return

    client = genai.Client(api_key=settings.gemini_api_key)
    favorites = _extract_past_favorites(user)
    pending_conf = _get_pending_confirmation(user)
    current_cart = _get_current_cart(user)
    system_prompt = build_system_prompt(
        user,
        past_favorites=favorites,
        pending_confirmation=pending_conf,
        current_cart=current_cart,
    )
    contents = _build_contents(messages)
    tools = [types.Tool(function_declarations=TOOL_DECLARATIONS)]
    target_mcp = (mcp_url or settings.mcp_self_url).rstrip("/") + "/"

    t_start = time.perf_counter()
    tool_calls_made: list[dict[str, Any]] = []
    final_text = ""
    previewed_this_turn = False
    cart_edit_nudged = False

    async with create_mcp_http_client(
        headers={"Authorization": f"Bearer {bearer_token}"},
    ) as http_client:
        async with streamable_http_client(
            target_mcp,
            http_client=http_client,
        ) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as mcp_session:
                await mcp_session.initialize()

                for _step in range(max_steps):
                    response = await _generate_with_retry(
                        client,
                        primary_model=settings.gemini_model,
                        contents=contents,
                        config=types.GenerateContentConfig(
                            system_instruction=system_prompt,
                            tools=tools,
                            temperature=0.2,
                        ),
                    )

                    candidate = response.candidates[0] if response.candidates else None
                    parts = (candidate.content.parts if candidate and candidate.content else None) or []
                    fn_calls = [p.function_call for p in parts if getattr(p, "function_call", None)]

                    if not fn_calls:
                        if (
                            not tool_calls_made
                            and not cart_edit_nudged
                            and not current_cart.get("empty")
                            and _looks_like_cart_edit(messages)
                        ):
                            cart_edit_nudged = True
                            contents.append(
                                types.Content(
                                    role="user",
                                    parts=[
                                        types.Part.from_text(
                                            text=(
                                                "Do NOT answer from memory or claim the cart changed without calling a tool. "
                                                "If the user is asking to add, update quantity, or remove an item, call `add_to_cart(dish_id=..., quantity=...)` right now using the exact `dish_id` from Current Live Cart. "
                                                "Only respond without a tool call if the request is genuinely ambiguous and requires asking one clarifying question."
                                            )
                                        )
                                    ],
                                )
                            )
                            continue
                        text_chunks = [p.text for p in parts if getattr(p, "text", None)]
                        final_text = "".join(text_chunks).strip()
                        yield {"type": "assistant_delta", "text": final_text}
                        break

                    # Append model tool-call turn
                    contents.append(candidate.content)

                    fn_response_parts: list[types.Part] = []
                    for fc in fn_calls:
                        tool_name = fc.name
                        tool_args = dict(fc.args or {})
                        t0 = time.perf_counter()
                        if tool_name == "place_order" and previewed_this_turn:
                            parsed = {
                                "ok": False,
                                "error_code": "CONFIRMATION_WAIT_REQUIRED",
                                "error": (
                                    "Cannot call place_order in the same turn as preview_order. "
                                    "Show the preview summary to the user and wait for explicit confirmation ('yes' / 'haan') in the next turn."
                                ),
                            }
                        else:
                            try:
                                mcp_res = await mcp_session.call_tool(tool_name, arguments=tool_args)
                                parsed = _parse_mcp_result(mcp_res)
                            except Exception as exc:
                                parsed = {"ok": False, "error_code": "MCP_ERROR", "error": str(exc)}
                        duration_ms = round((time.perf_counter() - t0) * 1000)

                        trace_item = {
                            "name": tool_name,
                            "args": tool_args,
                            "result": parsed,
                            "ok": bool(parsed.get("ok", True)),
                            "error_code": parsed.get("error_code"),
                            "duration_ms": duration_ms,
                        }
                        tool_calls_made.append(trace_item)
                        yield {"type": "tool_call", "tool": trace_item}

                        # If preview_order succeeded, push confirmation preview event to UI
                        if tool_name == "preview_order" and parsed.get("ok"):
                            previewed_this_turn = True
                            yield {"type": "order_preview", "preview": parsed}
                        if tool_name == "place_order" and parsed.get("ok") and parsed.get("order"):
                            placed_payload = parsed["order"]
                            placed_list = placed_payload.get("orders") or [placed_payload]
                            for placed_ord in placed_list:
                                yield {"type": "order_placed", "order": placed_ord}

                        fn_response_parts.append(
                            types.Part.from_function_response(name=tool_name, response={"result": parsed})
                        )

                    contents.append(types.Content(role="user", parts=fn_response_parts))

                # Safety net: if max_steps hit while still making tool calls, force one final text-only reply.
                if not final_text:
                    contents.append(
                        types.Content(
                            role="user",
                            parts=[
                                types.Part.from_text(
                                    text="Stop calling tools now and give the user a clear, helpful summary based on the tool results above. If no exact match exists, state that honestly and suggest the closest safe alternatives."
                                )
                            ],
                        )
                    )
                    final_resp = await _generate_with_retry(
                        client,
                        primary_model=settings.gemini_model,
                        contents=contents,
                        config=types.GenerateContentConfig(
                            system_instruction=system_prompt,
                            temperature=0.2,
                        ),
                    )
                    cand = final_resp.candidates[0] if final_resp.candidates else None
                    fparts = (cand.content.parts if cand and cand.content else None) or []
                    final_text = "".join(p.text for p in fparts if getattr(p, "text", None)).strip()
                    if not final_text:
                        final_text = "I checked the available restaurants and menus, but couldn't find an exact safe match for that request. Would you like to try a different dish or cuisine?"
                    yield {"type": "assistant_delta", "text": final_text}

    # Refresh live cart snapshot at end of turn
    db = SessionLocal()
    try:
        fresh_user = db.query(User).filter(User.id == user.id).first()
        cart = commerce.get_cart_summary(db, fresh_user) if fresh_user else {}
    finally:
        db.close()

    yield {
        "type": "done",
        "text": final_text,
        "tool_count": len(tool_calls_made),
        "latency_ms": round((time.perf_counter() - t_start) * 1000),
        "cart": cart,
    }
