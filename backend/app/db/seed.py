import json
from sqlalchemy.orm import Session

from app.config import DATA_DIR
from app.db.models import Dish, Restaurant
from app.db.session import SessionLocal, init_db


def seed_database(db: Session | None = None) -> tuple[int, int]:
    """Idempotently load restaurants.json and dishes.json preserving exact IDs."""
    owns_session = db is None
    if db is None:
        init_db()
        db = SessionLocal()

    try:
        restaurants_path = DATA_DIR / "restaurants.json"
        dishes_path = DATA_DIR / "dishes.json"

        with restaurants_path.open("r", encoding="utf-8") as f:
            restaurants_data = json.load(f)
        with dishes_path.open("r", encoding="utf-8") as f:
            dishes_data = json.load(f)

        existing_r = {row[0] for row in db.query(Restaurant.id).all()}
        added_r = 0
        for r in restaurants_data:
            if r["id"] in existing_r:
                continue
            db.add(
                Restaurant(
                    id=r["id"],
                    name=r["name"],
                    city=r["city"],
                    cuisine=r["cuisine"],
                    description=r.get("description", ""),
                    lat=float(r["lat"]),
                    lng=float(r["lng"]),
                    rating=float(r["rating"]),
                    open_hours=r.get("open_hours", "10:00-23:00"),
                    is_open=bool(r.get("is_open", True)),
                    price_band=int(r.get("price_band", 2)),
                )
            )
            added_r += 1

        if added_r:
            db.commit()

        existing_d = {row[0] for row in db.query(Dish.id).all()}
        added_d = 0
        batch: list[Dish] = []
        for d in dishes_data:
            if d["id"] in existing_d:
                continue
            batch.append(
                Dish(
                    id=d["id"],
                    restaurant_id=d["restaurant_id"],
                    name=d["name"],
                    veg_type=d["veg_type"],
                    jain_friendly=bool(d.get("jain_friendly", False)),
                    spice_level=int(d.get("spice_level", 1)),
                    allergens=[str(a).strip().lower() for a in (d.get("allergens") or [])],
                    price=int(d["price"]),
                    prep_minutes=int(d.get("prep_minutes", 15)),
                    rating=float(d.get("rating", 4.0)),
                )
            )
            added_d += 1
        if batch:
            db.add_all(batch)
            db.commit()

        return added_r, added_d
    finally:
        if owns_session:
            db.close()


if __name__ == "__main__":
    r_count, d_count = seed_database()
    print(f"Seed complete: added {r_count} restaurants and {d_count} dishes.")
