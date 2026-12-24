"""REST Commerce endpoints for the Genie web UI + SSE live order tracking."""

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.models import User
from app.db.session import SessionLocal, get_db
from app.routers.auth import get_current_user
from app.services import commerce
from app.services.commerce import CommerceError

router = APIRouter(prefix="/api", tags=["commerce"])


def _http_err(err: CommerceError) -> HTTPException:
    status = 404 if err.code == "NOT_FOUND" else 403 if err.code == "FORBIDDEN" else 400
    return HTTPException(status_code=status, detail={"code": err.code, "message": err.message, "details": err.details})


class CartAddRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=0, le=50)
    replace_cart: bool = False


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    confirm_high_value: bool = False


@router.get("/restaurants")
def list_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    query: str | None = None,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta_mins: int | None = None,
    spice_min: int | None = None,
    spice_max: int | None = None,
    open_only: bool = True,
    limit: int = Query(default=15, ge=1, le=50),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return commerce.search_restaurants(
        db,
        user,
        city=city,
        cuisine=cuisine,
        query=query,
        max_price=max_price,
        min_rating=min_rating,
        max_eta_mins=max_eta_mins,
        spice_min=spice_min,
        spice_max=spice_max,
        open_only=open_only,
        limit=limit,
    )


@router.get("/restaurants/{restaurant_id}/menu")
def get_restaurant_menu(
    restaurant_id: str,
    safe_only: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return commerce.get_menu(db, user, restaurant_id, safe_only=safe_only)
    except CommerceError as e:
        raise _http_err(e)


@router.get("/cart")
def get_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return commerce.get_cart_summary(db, user)


@router.post("/cart/items")
def add_cart_item(
    body: CartAddRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return commerce.add_to_cart(
            db,
            user,
            dish_id=body.dish_id,
            quantity=body.quantity,
            replace_cart=body.replace_cart,
        )
    except CommerceError as e:
        raise _http_err(e)


@router.delete("/cart")
def empty_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return commerce.clear_cart(db, user)


@router.post("/orders/preview")
def preview_user_order(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return commerce.preview_order(db, user)
    except CommerceError as e:
        raise _http_err(e)


@router.post("/orders")
def create_user_order(
    body: PlaceOrderRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return commerce.place_order(
            db,
            user,
            confirmation_id=body.confirmation_id,
            confirm_high_value=body.confirm_high_value,
        )
    except CommerceError as e:
        raise _http_err(e)


@router.get("/orders")
def get_orders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"orders": commerce.list_user_orders(db, user)}


@router.get("/orders/{order_id}")
def get_order(order_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return commerce.track_order(db, user, order_id)
    except CommerceError as e:
        raise _http_err(e)


@router.post("/orders/{order_id}/cancel")
def cancel_user_order(order_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return commerce.cancel_order(db, user, order_id)
    except CommerceError as e:
        raise _http_err(e)


@router.get("/orders/{order_id}/stream")
async def stream_order_status(order_id: str, token: str | None = None, db: Session = Depends(get_db)):
    """SSE endpoint pushing live order status updates into the Genie UI."""
    from app.services.auth import get_user_by_bearer_token

    user = get_user_by_bearer_token(db, token)
    if not user:
        raise HTTPException(status_code=401, detail="Valid ?token= query param required for SSE")

    try:
        initial = commerce.track_order(db, user, order_id)
    except CommerceError as e:
        raise _http_err(e)

    user_id = user.id

    async def event_gen():
        last_status = None
        last_event_count = -1
        for _ in range(120):
            s = SessionLocal()
            try:
                u = s.query(User).filter(User.id == user_id).first()
                if not u:
                    break
                current = commerce.track_order(s, u, order_id)
            except Exception:
                break
            finally:
                s.close()

            if current["status"] != last_status or len(current["events"]) != last_event_count:
                last_status = current["status"]
                last_event_count = len(current["events"])
                yield f"data: {json.dumps(current)}\n\n"

            if current["status"] in {"DELIVERED", "CANCELLED"}:
                break
            await asyncio.sleep(2.5)

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )
