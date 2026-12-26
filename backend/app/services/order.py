"""Order service: preview_order (confirmation_id), place_order, track_order, cancel_order.

Lifecycle simulator progresses deterministically over elapsed time:
PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED
"""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.config import settings
from app.guardrails import (
    GuardrailViolation,
    enforce_cart_item_guardrails,
    validate_confirmation_token,
)
from app.models import CartItem, ConfirmationToken, Dish, Order, OrderItem, Restaurant, User
from app.services.cart import view_cart, invalidate, lock_cart, spending_limit


ORDER_STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
STAGE_SECONDS = [0, 10, 25, 45, 70]  # Fast live demo progression for SSE & tracking


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def compute_simulated_status(order: Order) -> str:
    if order.status == "CANCELLED":
        return "CANCELLED"
    elapsed = (_utcnow() - _ensure_utc(order.created_at)).total_seconds()
    current = "PLACED"
    for stage, threshold in zip(ORDER_STAGES, STAGE_SECONDS):
        if elapsed >= threshold:
            current = stage
    return current


def serialize_order(order: Order, db: Session | None = None) -> dict:
    live_status = compute_simulated_status(order)
    if live_status != order.status and order.status != "CANCELLED":
        order.status = live_status
        history = list(order.status_history or [])
        if not history or history[-1].get("status") != live_status:
            history.append({"status": live_status, "at": _utcnow().isoformat()})
            order.status_history = history
        if db is not None:
            db.commit()

    return {
        "order_id": order.id,
        "restaurant_id": order.restaurant_id,
        "restaurant_name": order.restaurant.name if order.restaurant else order.restaurant_id,
        "status": order.status,
        "subtotal": order.subtotal,
        "delivery_fee": order.delivery_fee,
        "total": order.total,
        "delivery_eta_minutes": order.delivery_eta_minutes,
        "delivery_address": order.delivery_address,
        "status_history": list(order.status_history or []),
        "items": [
            {
                "dish_id": it.dish_id,
                "dish_name": it.dish_name,
                "unit_price": it.unit_price,
                "quantity": it.quantity,
                "line_total": it.line_total,
            }
            for it in order.items
        ],
        "created_at": _ensure_utc(order.created_at).isoformat(),
        "can_cancel": order.status in ("PLACED", "ACCEPTED"),
    }


def preview_order(db: Session, user: User, *, chat=False) -> dict:
    lock_cart(db, user)
    cart = view_cart(db, user)
    if cart["total"] > spending_limit(db, user):
        raise GuardrailViolation("BUDGET_EXCEEDED", "Cart exceeds budget.", status_code=409)
    if not cart["items"]:
        raise GuardrailViolation("EMPTY_CART", "Your cart is empty. Add at least one dish first.", status_code=400)

    restaurant = db.get(Restaurant, cart["restaurant"]["id"])
    if not restaurant:
        raise GuardrailViolation("RESTAURANT_NOT_FOUND", "Restaurant not found.", status_code=404)

    # Re-verify ALL guardrails at preview time
    for item in cart["items"]:
        dish = db.get(Dish, item["dish_id"])
        if dish:
            enforce_cart_item_guardrails(user, restaurant, dish)

    confirmation_id = f"cfm_{secrets.token_urlsafe(18)}"
    expires_at = _utcnow() + timedelta(seconds=settings.confirmation_ttl_seconds)
    requires_secondary = cart["total"] > settings.high_value_threshold_inr

    rec = ConfirmationToken(
        id=confirmation_id,
        user_id=user.id,
        restaurant_id=restaurant.id,
        cart_snapshot=cart["items"],
        subtotal=cart["subtotal"],
        delivery_fee=cart["delivery_fee"],
        total=cart["total"],
        delivery_eta_minutes=cart["delivery_eta_minutes"],
        delivery_address=user.address,
        requires_secondary_confirm=requires_secondary,
        secondary_confirmed=False,
        used=False,
        expires_at=expires_at,
    )
    policy = invalidate(db, user)
    if chat:
        policy.chat_preview = confirmation_id
    db.add(rec)
    db.commit()

    return {
        "confirmation_id": confirmation_id,
        "expires_at": expires_at.isoformat(),
        "restaurant": cart["restaurant"],
        "items": cart["items"],
        "subtotal": cart["subtotal"],
        "delivery_fee": cart["delivery_fee"],
        "total": cart["total"],
        "delivery_eta_minutes": cart["delivery_eta_minutes"],
        "delivery_address": user.address,
        "requires_secondary_confirm": requires_secondary,
        "high_value_threshold_inr": settings.high_value_threshold_inr,
        "message": (
            f"Total is ₹{cart['total']} (above ₹{settings.high_value_threshold_inr}). "
            "Please explicitly confirm this high-value order before placing."
            if requires_secondary
            else f"Ready to place order from {restaurant.name} for ₹{cart['total']} "
            f"(ETA {cart['delivery_eta_minutes']} min). Reply 'yes' to confirm."
        ),
    }


def place_order(
    db: Session,
    user: User,
    confirmation_id: str,
    confirm_high_value: bool = False,
) -> dict:
    lock_cart(db, user)
    token = db.get(ConfirmationToken, confirmation_id.strip())
    validate_confirmation_token(token, user, secondary_confirmed=confirm_high_value)
    cart = view_cart(db, user)
    if (cart["items"] != token.cart_snapshot or cart["total"] != token.total
            or token.delivery_address != user.address or token.total > spending_limit(db, user)):
        raise GuardrailViolation("STALE_PREVIEW", "Review your updated cart first.", status_code=409)

    restaurant = db.get(Restaurant, token.restaurant_id)
    if not restaurant:
        raise GuardrailViolation("RESTAURANT_NOT_FOUND", "Restaurant not found.", status_code=404)

    # Re-verify open status, diet, and allergens at placement time (defense in depth)
    for item in token.cart_snapshot:
        dish = db.get(Dish, item["dish_id"])
        if dish:
            enforce_cart_item_guardrails(user, restaurant, dish)

    # Mark confirmation_id used atomically before creating order
    claimed = db.query(ConfirmationToken).filter_by(id=token.id, used=False).update(
        {"used": True, "used_at": _utcnow()}, synchronize_session=False)
    if claimed != 1:
        raise GuardrailViolation("CONFIRMATION_ALREADY_USED", "Preview is no longer active.", status_code=409)
    invalidate(db, user).spending_limit = None
    if confirm_high_value:
        token.secondary_confirmed = True

    order_id = f"ORD-{secrets.token_hex(4).upper()}"
    now = _utcnow()
    order = Order(
        id=order_id,
        user_id=user.id,
        restaurant_id=restaurant.id,
        confirmation_id=token.id,
        status="PLACED",
        subtotal=token.subtotal,
        delivery_fee=token.delivery_fee,
        total=token.total,
        delivery_eta_minutes=token.delivery_eta_minutes,
        delivery_address=token.delivery_address,
        status_history=[{"status": "PLACED", "at": now.isoformat()}],
        created_at=now,
    )
    db.add(order)
    db.flush()

    for item in token.cart_snapshot:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=item["dish_id"],
                dish_name=item["dish_name"],
                unit_price=item["unit_price"],
                quantity=item["quantity"],
                line_total=item["line_total"],
            )
        )

    # Clear user's cart
    db.query(CartItem).filter(CartItem.user_id == user.id).delete()
    db.commit()
    db.refresh(order)
    return serialize_order(order, db)


def track_order(db: Session, user: User, order_id: str) -> dict:
    order = db.get(Order, order_id.strip().upper())
    if not order or order.user_id != user.id:
        raise GuardrailViolation("ORDER_NOT_FOUND", f"Order '{order_id}' not found for this user.", status_code=404)
    return serialize_order(order, db)


def list_orders(db: Session, user: User) -> list[dict]:
    orders = (
        db.query(Order)
        .filter(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
        .all()
    )
    return [serialize_order(o, db) for o in orders]


def cancel_order(db: Session, user: User, order_id: str) -> dict:
    order = db.get(Order, order_id.strip().upper())
    if not order or order.user_id != user.id:
        raise GuardrailViolation("ORDER_NOT_FOUND", f"Order '{order_id}' not found for this user.", status_code=404)

    live_status = compute_simulated_status(order)
    if live_status == "CANCELLED":
        return serialize_order(order, db)
    if live_status not in ("PLACED", "ACCEPTED"):
        raise GuardrailViolation(
            "CANNOT_CANCEL_ORDER",
            f"Order {order.id} is already '{live_status}' and cannot be cancelled.",
            status_code=409,
        )

    order.status = "CANCELLED"
    history = list(order.status_history or [])
    history.append({"status": "CANCELLED", "at": _utcnow().isoformat()})
    order.status_history = history
    db.commit()
    db.refresh(order)
    return serialize_order(order, db)
