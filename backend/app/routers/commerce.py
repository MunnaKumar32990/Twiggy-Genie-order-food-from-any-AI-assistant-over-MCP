import asyncio
import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.db import SessionLocal, get_db
from app.guardrails import GuardrailViolation
from app.models import User
from app.schemas import AddToCartRequest, PlaceOrderRequest, UpdateCartItemRequest
from app.security import get_current_user, resolve_user_from_token
from app.services import cart as cart_svc
from app.services import catalog as catalog_svc
from app.services import order as order_svc


router = APIRouter(prefix="/api", tags=["commerce"])


def _http_err(exc: GuardrailViolation) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})


@router.get("/restaurants")
def list_restaurants(
    query: Optional[str] = None,
    city: Optional[str] = None,
    cuisine: Optional[str] = None,
    diet: Optional[str] = None,
    max_price: Optional[int] = None,
    min_rating: Optional[float] = None,
    max_eta_minutes: Optional[int] = None,
    min_spice: Optional[int] = None,
    max_spice: Optional[int] = None,
    include_closed: bool = False,
    limit: int = Query(default=20, ge=1, le=50),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = catalog_svc.search_restaurants(
        db,
        user,
        query=query,
        city=city,
        cuisine=cuisine,
        diet=diet,
        max_price=max_price,
        min_rating=min_rating,
        max_eta_minutes=max_eta_minutes,
        min_spice=min_spice,
        max_spice=max_spice,
        include_closed=include_closed,
        limit=limit,
    )
    return {"count": len(rows), "restaurants": rows}


@router.get("/restaurants/{restaurant_id}/menu")
def restaurant_menu(
    restaurant_id: str,
    safe_only: bool = False,
    max_price: Optional[int] = None,
    min_spice: Optional[int] = None,
    max_spice: Optional[int] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return catalog_svc.get_menu(
            db,
            user,
            restaurant_id=restaurant_id,
            safe_only=safe_only,
            max_price=max_price,
            min_spice=min_spice,
            max_spice=max_spice,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/cart")
def get_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return cart_svc.view_cart(db, user)


@router.post("/cart/items")
def add_cart_item(payload: AddToCartRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return cart_svc.add_to_cart(db, user, payload.dish_id, payload.quantity, payload.notes)
    except GuardrailViolation as exc:
        raise _http_err(exc)


@router.patch("/cart/items/{dish_id}")
def update_cart_item(
    dish_id: str,
    payload: UpdateCartItemRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return cart_svc.update_cart_item(db, user, dish_id, payload.quantity)
    except GuardrailViolation as exc:
        raise _http_err(exc)


@router.delete("/cart")
def clear_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return cart_svc.clear_cart(db, user)


@router.post("/orders/preview")
def preview_order(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return order_svc.preview_order(db, user)
    except GuardrailViolation as exc:
        raise _http_err(exc)


@router.post("/orders")
def place_order(payload: PlaceOrderRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return order_svc.place_order(db, user, payload.confirmation_id, payload.confirm_high_value)
    except GuardrailViolation as exc:
        raise _http_err(exc)


@router.get("/orders")
def list_orders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"orders": order_svc.list_orders(db, user)}


@router.get("/orders/{order_id}")
def get_order(order_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return order_svc.track_order(db, user, order_id)
    except GuardrailViolation as exc:
        raise _http_err(exc)


@router.post("/orders/{order_id}/cancel")
def cancel_order(order_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return order_svc.cancel_order(db, user, order_id)
    except GuardrailViolation as exc:
        raise _http_err(exc)


@router.get("/orders/{order_id}/stream")
async def stream_order_status(order_id: str, token: Optional[str] = Query(default=None)):
    """G3: Server-Sent Events stream pushing live order status transitions into chat/UI."""
    with SessionLocal() as db:
        user = resolve_user_from_token(db, token)
        if not user:
            raise HTTPException(status_code=401, detail="Invalid or missing token query parameter.")
        try:
            initial = order_svc.track_order(db, user, order_id)
        except GuardrailViolation as exc:
            raise _http_err(exc)
        user_id = user.id

    async def event_gen():
        last_status = None
        for _ in range(45):
            with SessionLocal() as db:
                u = db.get(User, user_id)
                if not u:
                    break
                data = order_svc.track_order(db, u, order_id)
            if data["status"] != last_status:
                last_status = data["status"]
                yield f"event: status\ndata: {json.dumps(data)}\n\n"
            if last_status in ("DELIVERED", "CANCELLED"):
                break
            await asyncio.sleep(2.5)

    return StreamingResponse(event_gen(), media_type="text/event-stream")
