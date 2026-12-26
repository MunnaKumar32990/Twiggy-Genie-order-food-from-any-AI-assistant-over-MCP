"""Bonus: Group orders where friends add items from a shareable link."""

from __future__ import annotations

import secrets
from sqlalchemy.orm import Session

from app.guardrails import GuardrailViolation, enforce_restaurant_open
from app.models import Dish, GroupOrder, GroupOrderItem, Restaurant, User
from app.services.cart import add_to_cart, clear_cart


def serialize_group(group: GroupOrder) -> dict:
    items = []
    total = 0
    for it in group.items:
        line = it.dish.price * it.quantity
        total += line
        items.append(
            {
                "id": it.id,
                "participant_name": it.participant_name,
                "dish_id": it.dish_id,
                "dish_name": it.dish.name,
                "veg_type": it.dish.veg_type,
                "unit_price": it.dish.price,
                "quantity": it.quantity,
                "line_total": line,
            }
        )
    return {
        "group_id": group.id,
        "share_code": group.share_code,
        "share_path": f"/?group={group.share_code}",
        "restaurant_id": group.restaurant_id,
        "restaurant_name": group.restaurant.name if group.restaurant else group.restaurant_id,
        "title": group.title,
        "status": group.status,
        "items": items,
        "total": total,
    }


def create_group_order(db: Session, host: User, restaurant_id: str, title: str = "Team Lunch") -> dict:
    r = db.get(Restaurant, restaurant_id.strip().upper())
    if not r:
        raise GuardrailViolation("RESTAURANT_NOT_FOUND", f"Restaurant '{restaurant_id}' not found.", status_code=404)
    enforce_restaurant_open(r)
    gid = f"GRP-{secrets.token_hex(3).upper()}"
    code = secrets.token_urlsafe(6)
    grp = GroupOrder(id=gid, share_code=code, host_user_id=host.id, restaurant_id=r.id, title=title)
    db.add(grp)
    db.commit()
    db.refresh(grp)
    return serialize_group(grp)


def get_group_by_code(db: Session, share_code: str) -> dict:
    grp = db.query(GroupOrder).filter(GroupOrder.share_code == share_code.strip()).first()
    if not grp:
        raise GuardrailViolation("GROUP_NOT_FOUND", "Group order link not found.", status_code=404)
    data = serialize_group(grp)
    data["menu"] = [
        {"id": d.id, "name": d.name, "price": d.price, "diet": d.veg_type, "allergens": d.allergens}
        for d in db.query(Dish).filter_by(restaurant_id=grp.restaurant_id).order_by(Dish.name)
    ]
    return data


def add_item_to_group(
    db: Session,
    share_code: str,
    participant_name: str,
    dish_id: str,
    quantity: int = 1,
) -> dict:
    grp = db.query(GroupOrder).filter(GroupOrder.share_code == share_code.strip()).first()
    if not grp:
        raise GuardrailViolation("GROUP_NOT_FOUND", "Group order link not found.", status_code=404)
    if grp.status != "OPEN":
        raise GuardrailViolation("GROUP_LOCKED", "This group order is no longer accepting items.", status_code=409)
    dish = db.get(Dish, dish_id.strip().upper())
    if not dish or dish.restaurant_id != grp.restaurant_id:
        raise GuardrailViolation("INVALID_DISH", "Dish must belong to the group order's restaurant.", status_code=400)
    enforce_restaurant_open(grp.restaurant)
    db.add(
        GroupOrderItem(
            group_id=grp.id,
            participant_name=participant_name.strip()[:80] or "Guest",
            dish_id=dish.id,
            quantity=quantity,
        )
    )
    db.commit()
    db.refresh(grp)
    return serialize_group(grp)


def load_group_into_host_cart(db: Session, host: User, share_code: str) -> dict:
    grp = db.query(GroupOrder).filter(GroupOrder.share_code == share_code.strip()).first()
    if not grp or grp.host_user_id != host.id:
        raise GuardrailViolation("GROUP_NOT_FOUND", "Group order not found for this host.", status_code=404)
    if not grp.items or grp.status != "OPEN":
        raise GuardrailViolation("GROUP_UNAVAILABLE", "Add items to an open group first.", status_code=409)
    clear_cart(db, host)
    skipped = []
    for it in grp.items:
        try:
            add_to_cart(db, host, it.dish_id, it.quantity, notes=f"For {it.participant_name}")
        except GuardrailViolation as exc:
            skipped.append({"dish_id": it.dish_id, "participant": it.participant_name, "reason": exc.message})
    grp.status = "LOCKED"
    db.commit()
    from app.services.cart import view_cart

    return {"cart": view_cart(db, host), "skipped_by_guardrail": skipped, "group": serialize_group(grp)}
