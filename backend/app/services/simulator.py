"""Background simulator advancing active orders through the required lifecycle."""

import asyncio
import logging
import uuid
from datetime import datetime, timezone

from app.config import settings
from app.db.models import Order, OrderEvent
from app.db.session import SessionLocal
from app.services.commerce import ORDER_STATUS_FLOW

logger = logging.getLogger(__name__)

STATUS_NOTES = {
    "ACCEPTED": "Restaurant accepted your order.",
    "PREPARING": "Kitchen is preparing your dishes fresh.",
    "OUT_FOR_DELIVERY": "Delivery partner picked up your order and is on the way.",
    "DELIVERED": "Order delivered. Enjoy your meal!",
}


def advance_orders_once() -> int:
    """Advance eligible orders by one lifecycle step if enough time elapsed."""
    now = datetime.now(timezone.utc)
    updated = 0
    db = SessionLocal()
    try:
        active_orders = (
            db.query(Order)
            .filter(Order.status.in_(ORDER_STATUS_FLOW[:-1]))
            .all()
        )
        for order in active_orders:
            last_ts = order.status_updated_at or order.created_at
            if last_ts.tzinfo is None:
                last_ts = last_ts.replace(tzinfo=timezone.utc)
            if (now - last_ts).total_seconds() < settings.order_step_seconds:
                continue

            idx = ORDER_STATUS_FLOW.index(order.status)
            next_status = ORDER_STATUS_FLOW[idx + 1]
            order.status = next_status
            order.status_updated_at = now
            db.add(
                OrderEvent(
                    id=str(uuid.uuid4()),
                    order_id=order.id,
                    status=next_status,
                    note=STATUS_NOTES.get(next_status, f"Status updated to {next_status}."),
                    timestamp=now,
                )
            )
            updated += 1
        if updated:
            db.commit()
    except Exception:
        logger.exception("Order simulator tick failed")
        db.rollback()
    finally:
        db.close()
    return updated


async def run_order_simulator_loop(stop_event: asyncio.Event) -> None:
    while not stop_event.is_set():
        advance_orders_once()
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=3.0)
        except asyncio.TimeoutError:
            pass
