from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.guardrails import GuardrailViolation
from app.models import User
from app.schemas import GroupAddItemRequest, GroupCreateRequest
from app.security import get_current_user
from app.services import group as group_svc


router = APIRouter(prefix="/api/groups", tags=["groups"])


@router.post("")
def create_group(payload: GroupCreateRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return group_svc.create_group_order(db, user, payload.restaurant_id, payload.title)
    except GuardrailViolation as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})


@router.get("/{share_code}")
def get_group(share_code: str, db: Session = Depends(get_db)):
    try:
        return group_svc.get_group_by_code(db, share_code)
    except GuardrailViolation as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})


@router.post("/{share_code}/items")
def add_group_item(share_code: str, payload: GroupAddItemRequest, db: Session = Depends(get_db)):
    try:
        return group_svc.add_item_to_group(db, share_code, payload.participant_name, payload.dish_id, payload.quantity)
    except GuardrailViolation as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})


@router.post("/{share_code}/load-cart")
def load_group_cart(share_code: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return group_svc.load_group_into_host_cart(db, user, share_code)
    except GuardrailViolation as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})
