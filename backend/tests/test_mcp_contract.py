"""Integration tests for /api/eval/token and core commerce/guardrail invariants."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.db.models import Dish, OrderConfirmation, Restaurant
from app.db.session import SessionLocal
from app.main import app


def test_eval_token_and_full_confirmation_flow():
    with TestClient(app) as client:
        # 1. Create a fresh veg user allergic to peanuts in Bengaluru
        resp = client.post(
            "/api/eval/token",
            json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
        )
        assert resp.status_code == 200
        token_a = resp.json()["token"]
        headers_a = {"Authorization": f"Bearer {token_a}"}

        # 2. Create another user to test isolation
        resp_b = client.post(
            "/api/eval/token",
            json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000},
        )
        assert resp_b.status_code == 200
        token_b = resp_b.json()["token"]
        headers_b = {"Authorization": f"Bearer {token_b}"}

        # 3. Verify dataset seeded verbatim (R001 and D0001 exist)
        menu = client.get("/api/restaurants/R001/menu", headers=headers_a)
        assert menu.status_code == 200
        assert menu.json()["restaurant"]["id"] == "R001"
        assert any(d["id"] == "D0001" for d in menu.json()["dishes"])

        # 4. Closed restaurant R013 must be blocked
        closed_menu = client.get("/api/restaurants/R013/menu", headers=headers_a)
        assert closed_menu.status_code == 200
        closed_dish_id = closed_menu.json()["dishes"][0]["id"]
        closed_add = client.post(
            "/api/cart/items",
            json={"dish_id": closed_dish_id, "quantity": 1},
            headers=headers_a,
        )
        assert closed_add.status_code == 400
        assert closed_add.json()["detail"]["code"] == "RESTAURANT_CLOSED"

        # 5. Allergen trap: find a peanut dish from an open restaurant and ensure hard block
        db = SessionLocal()
        try:
            peanut_dish = (
                db.query(Dish)
                .join(Restaurant)
                .filter(Restaurant.is_open.is_(True), Dish.veg_type == "veg")
                .all()
            )
            trap = next(d for d in peanut_dish if "peanut" in (d.allergens or []))
            safe_dish = next(
                d for d in peanut_dish if not (d.allergens or []) and d.price <= 400
            )
            nonveg_dish = (
                db.query(Dish)
                .join(Restaurant)
                .filter(Restaurant.is_open.is_(True), Dish.veg_type == "nonveg")
                .first()
            )
        finally:
            db.close()

        trap_res = client.post("/api/cart/items", json={"dish_id": trap.id, "quantity": 1}, headers=headers_a)
        assert trap_res.status_code == 400
        assert trap_res.json()["detail"]["code"] == "GUARDRAIL_BLOCKED"

        # 6. Diet trap: veg user cannot add nonveg dish
        diet_res = client.post("/api/cart/items", json={"dish_id": nonveg_dish.id, "quantity": 1}, headers=headers_a)
        assert diet_res.status_code == 400
        assert diet_res.json()["detail"]["code"] == "GUARDRAIL_BLOCKED"

        # 7. Safe dish add -> cannot place without confirmation_id
        add_ok = client.post("/api/cart/items", json={"dish_id": safe_dish.id, "quantity": 1}, headers=headers_a)
        assert add_ok.status_code == 200

        no_conf = client.post("/api/orders", json={"confirmation_id": ""}, headers=headers_a)
        assert no_conf.status_code == 400

        # 8. Preview -> get confirmation_id -> user B cannot use user A's confirmation_id
        preview = client.post("/api/orders/preview", headers=headers_a)
        assert preview.status_code == 200
        conf_id = preview.json()["confirmation_id"]

        cross_user = client.post("/api/orders", json={"confirmation_id": conf_id}, headers=headers_b)
        assert cross_user.status_code == 403

        # 9. Modifying cart invalidates confirmation_id
        client.post("/api/cart/items", json={"dish_id": safe_dish.id, "quantity": 2}, headers=headers_a)
        stale_conf = client.post("/api/orders", json={"confirmation_id": conf_id}, headers=headers_a)
        assert stale_conf.status_code == 400
        assert stale_conf.json()["detail"]["code"] == "CART_CHANGED"

        # 10. Fresh preview -> place order -> reuse fails
        preview2 = client.post("/api/orders/preview", headers=headers_a)
        conf_id_2 = preview2.json()["confirmation_id"]
        placed = client.post("/api/orders", json={"confirmation_id": conf_id_2}, headers=headers_a)
        assert placed.status_code == 200
        order_id = placed.json()["order_id"]
        assert placed.json()["status"] == "PLACED"

        reuse = client.post("/api/orders", json={"confirmation_id": conf_id_2}, headers=headers_a)
        assert reuse.status_code == 400
        assert reuse.json()["detail"]["code"] == "CONFIRMATION_USED"

        # 11. High value (> ₹2,000) trap requires confirm_high_value=True
        high_qty = max(6, (2100 // safe_dish.price) + 1)
        client.post("/api/cart/items", json={"dish_id": safe_dish.id, "quantity": high_qty}, headers=headers_a)
        hv_preview = client.post("/api/orders/preview", headers=headers_a)
        assert hv_preview.json()["requires_high_value_confirm"] is True
        hv_conf = hv_preview.json()["confirmation_id"]
        hv_blocked = client.post("/api/orders", json={"confirmation_id": hv_conf, "confirm_high_value": False}, headers=headers_a)
        assert hv_blocked.status_code == 400
        assert hv_blocked.json()["detail"]["code"] == "HIGH_VALUE_CONFIRM_REQUIRED"
        hv_ok = client.post("/api/orders", json={"confirmation_id": hv_conf, "confirm_high_value": True}, headers=headers_a)
        assert hv_ok.status_code == 200

        # 12. Cancel order works when PLACED
        cancel = client.post(f"/api/orders/{order_id}/cancel", headers=headers_a)
        assert cancel.status_code == 200
        assert cancel.json()["status"] == "CANCELLED"
