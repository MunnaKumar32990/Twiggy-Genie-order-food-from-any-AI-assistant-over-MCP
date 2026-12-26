import secrets
from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.guardrails import GuardrailViolation, normalize_allergens, normalize_diet
from app.models import AuthToken, User
from app.schemas import (
    EvalTokenRequest,
    EvalTokenResponse,
    LoginRequest,
    ProfileUpdateRequest,
    SignupRequest,
    UserProfileResponse,
)
from app.security import (
    city_coords,
    extract_bearer_token,
    get_current_user,
    hash_password,
    hash_token,
    issue_token,
    normalize_city,
    verify_password,
)


router = APIRouter(tags=["auth"])


def _serialize_user(user: User) -> UserProfileResponse:
    return UserProfileResponse(
        id=user.id,
        email=user.email,
        name=user.name,
        city=user.city,
        address=user.address,
        lat=user.lat,
        lng=user.lng,
        diet=user.diet,
        allergens=list(user.allergens or []),
        budget=user.budget,
    )


@router.post("/api/eval/token", response_model=EvalTokenResponse)
def create_eval_token(payload: EvalTokenRequest, db: Session = Depends(get_db)):
    """Required Round 2 eval contract: creates an isolated user with exact profile and returns Bearer token."""
    try:
        diet = normalize_diet(payload.diet)
    except GuardrailViolation as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    allergens = normalize_allergens(payload.allergens)
    city = normalize_city(payload.city)
    lat, lng, default_addr = city_coords(city)

    nonce = secrets.token_hex(6)
    user = User(
        email=f"eval-{nonce}@twiggy.local",
        name=f"Eval User {nonce}",
        password_hash=hash_password(secrets.token_urlsafe(16)),
        city=city,
        address=default_addr,
        lat=lat,
        lng=lng,
        diet=diet,
        allergens=allergens,
        budget=payload.budget,
        is_eval_user=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = issue_token(db, user, label="eval")
    return EvalTokenResponse(
        token=token,
        user_id=user.id,
        diet=user.diet,
        allergens=list(user.allergens or []),
        city=user.city,
        budget=user.budget,
    )


@router.post("/api/auth/signup")
def signup(payload: SignupRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="Email is already registered.")
    try:
        diet = normalize_diet(payload.diet)
    except GuardrailViolation as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    city = normalize_city(payload.city)
    lat, lng, default_addr = city_coords(city)
    user = User(
        email=email,
        name=payload.name.strip() or "Twiggy User",
        password_hash=hash_password(payload.password),
        city=city,
        address=(payload.address or default_addr).strip(),
        lat=lat,
        lng=lng,
        diet=diet,
        allergens=normalize_allergens(payload.allergens),
        budget=payload.budget,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = issue_token(db, user, label="web")
    return {"token": token, "user": _serialize_user(user)}


@router.post("/api/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    token = issue_token(db, user, label="web")
    return {"token": token, "user": _serialize_user(user)}


@router.post("/api/auth/logout")
def logout(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    raw = extract_bearer_token(authorization)
    if raw:
        rec = db.query(AuthToken).filter(AuthToken.token_hash == hash_token(raw)).first()
        if rec:
            rec.revoked = True
            db.commit()
    return {"ok": True}


@router.get("/api/auth/me", response_model=UserProfileResponse)
def get_me(user: User = Depends(get_current_user)):
    return _serialize_user(user)


@router.put("/api/auth/profile", response_model=UserProfileResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.name is not None:
        user.name = payload.name.strip() or user.name
    if payload.city is not None:
        city = normalize_city(payload.city)
        lat, lng, default_addr = city_coords(city)
        user.city = city
        user.lat = lat
        user.lng = lng
        if payload.address is None:
            user.address = default_addr
    if payload.address is not None:
        user.address = payload.address.strip() or user.address
    if payload.diet is not None:
        try:
            user.diet = normalize_diet(payload.diet)
        except GuardrailViolation as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.message)
    if payload.allergens is not None:
        user.allergens = normalize_allergens(payload.allergens)
    if payload.budget is not None:
        user.budget = payload.budget
    db.commit()
    db.refresh(user)
    return _serialize_user(user)
