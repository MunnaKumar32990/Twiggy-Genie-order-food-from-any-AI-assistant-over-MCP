"""G2: Preference memory from past orders (e.g., 'your usual from Meghana's?')."""

from __future__ import annotations

from collections import Counter
from sqlalchemy.orm import Session

from app.models import Order, User


def get_user_preferences(db: Session, user: User) -> dict:
    orders = (
        db.query(Order)
        .filter(Order.user_id == user.id, Order.status != "CANCELLED")
        .order_by(Order.created_at.desc())
        .all()
    )
    if not orders:
        return {
            "order_count": 0,
            "favorite_restaurants": [],
            "usual_dishes": [],
            "prompt": None,
        }

    rest_counts = Counter()
    rest_names: dict[str, str] = {}
    dish_counts = Counter()
    dish_meta: dict[str, dict] = {}

    for o in orders:
        rest_counts[o.restaurant_id] += 1
        rest_names[o.restaurant_id] = o.restaurant.name if o.restaurant else o.restaurant_id
        for it in o.items:
            dish_counts[it.dish_id] += it.quantity
            dish_meta[it.dish_id] = {
                "dish_id": it.dish_id,
                "dish_name": it.dish_name,
                "restaurant_id": o.restaurant_id,
                "restaurant_name": rest_names[o.restaurant_id],
                "price": it.unit_price,
            }

    fav_rests = [
        {"restaurant_id": rid, "name": rest_names[rid], "orders": cnt}
        for rid, cnt in rest_counts.most_common(3)
    ]
    usual_dishes = [
        {**dish_meta[did], "times_ordered": cnt}
        for did, cnt in dish_counts.most_common(5)
    ]
    top_dish = usual_dishes[0]
    prompt = f"Want your usual {top_dish['dish_name']} from {top_dish['restaurant_name']}?"
    return {
        "order_count": len(orders),
        "favorite_restaurants": fav_rests,
        "usual_dishes": usual_dishes,
        "prompt": prompt,
    }
