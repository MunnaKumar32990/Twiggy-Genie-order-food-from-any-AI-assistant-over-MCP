"""Cart service with code-enforced diet, allergen, and closed-restaurant guardrails."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.config import settings
from app.guardrails import GuardrailViolation, enforce_cart_item_guardrails
from app.models import CartItem, Dish, Restaurant, User
from app.services.catalog import delivery_fee_for_distance, estimate_travel_minutes, haversine_km


def view_cart(db: Session, user: User) -> dict:
    items = (
        db.query(CartItem)
        .filter(CartItem.user_id == user.id)
        .order_by(CartItem.created_at.asc())
        .all()
    )
    if not items:
        return {
            "user_id": user.id,
            "restaurant": None,
            "items": [],
            "item_count": 0,
            "subtotal": 0,
            "delivery_fee": 0,
            "total": 0,
            "delivery_eta_minutes": 0,
            "requires_secondary_confirm": False,
        }

    restaurant = db.get(Restaurant, items[0].restaurant_id)
    dist_km = haversine_km(user.lat, user.lng, restaurant.lat, restaurant.lng) if restaurant else 3.0
    travel = estimate_travel_minutes(dist_km)
    fee = delivery_fee_for_distance(dist_km)

    serialized = []
    subtotal = 0
    max_prep = 10
    for ci in items:
        dish = ci.dish
        line_total = dish.price * ci.quantity
        subtotal += line_total
        max_prep = max(max_prep, dish.prep_minutes)
        serialized.append(
            {
                "id": ci.id,
                "dish_id": dish.id,
                "dish_name": dish.name,
                "restaurant_id": ci.restaurant_id,
                "veg_type": dish.veg_type,
                "jain_friendly": bool(dish.jain_friendly),
                "spice_level": dish.spice_level,
                "allergens": list(dish.allergens or []),
                "unit_price": dish.price,
                "quantity": ci.quantity,
                "line_total": line_total,
                "notes": ci.notes,
            }
        )

    total = subtotal + fee
    return {
        "user_id": user.id,
        "restaurant": {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "is_open": bool(restaurant.is_open),
        }
        if restaurant
        else None,
        "items": serialized,
        "item_count": sum(ci.quantity for ci in items),
        "subtotal": subtotal,
        "delivery_fee": fee,
        "total": total,
        "delivery_eta_minutes": max_prep + travel,
        "requires_secondary_confirm": total > settings.high_value_threshold_inr,
    }


def add_to_cart(
    db: Session,
    user: User,
    dish_id: str,
    quantity: int = 1,
    notes: str = "",
) -> dict:
    if quantity < 1 or quantity > 50:
        raise GuardrailViolation("INVALID_QUANTITY", "Quantity must be between 1 and 50.", status_code=400)

    dish = db.get(Dish, dish_id.strip().upper())
    if dish is None:
        raise GuardrailViolation("DISH_NOT_FOUND", f"Dish '{dish_id}' not found.", status_code=404)

    restaurant = db.get(Restaurant, dish.restaurant_id)
    if restaurant is None:
        raise GuardrailViolation("RESTAURANT_NOT_FOUND", f"Restaurant '{dish.restaurant_id}' not found.", status_code=404)

    # CODE-ENFORCED guardrails (M5)
    enforce_cart_item_guardrails(user, restaurant, dish)

    # Enforce single-restaurant cart per user
    existing_items = db.query(CartItem).filter(CartItem.user_id == user.id).all()
    if existing_items and existing_items[0].restaurant_id != restaurant.id:
        for old in existing_items:
            db.delete(old)
        db.flush()

    existing = (
        db.query(CartItem)
        .filter(CartItem.user_id == user.id, CartItem.dish_id == dish.id)
        .first()
    )
    if existing:
        existing.quantity += quantity
        if notes:
            existing.notes = notes
    else:
        db.add(
            CartItem(
                user_id=user.id,
                restaurant_id=restaurant.id,
                dish_id=dish.id,
                quantity=quantity,
                notes=notes,
            )
        )
    db.commit()
    return view_cart(db, user)


def update_cart_item(db: Session, user: User, dish_id: str, quantity: int) -> dict:
    ci = (
        db.query(CartItem)
        .filter(CartItem.user_id == user.id, CartItem.dish_id == dish_id.strip().upper())
        .first()
    )
    if not ci:
        raise GuardrailViolation("CART_ITEM_NOT_FOUND", f"Dish '{dish_id}' is not in your cart.", status_code=404)
    if quantity <= 0:
        db.delete(ci)
    else:
        ci.quantity = min(quantity, 50)
    db.commit()
    return view_cart(db, user)


def clear_cart(db: Session, user: User) -> dict:
    db.query(CartItem).filter(CartItem.user_id == user.id).delete()
    db.commit()
    return view_cart(db, user)
