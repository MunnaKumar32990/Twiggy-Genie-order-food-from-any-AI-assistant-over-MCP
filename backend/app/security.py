import hashlib
import hmac
import secrets
from typing import Optional

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import AuthToken, User


CITY_DEFAULT_COORDS: dict[str, tuple[float, float, str]] = {
    "Bengaluru": (12.9716, 77.5946, "Indiranagar, Bengaluru"),
    "Mumbai": (19.0760, 72.8777, "Bandra West, Mumbai"),
    "Delhi": (28.6139, 77.2090, "Connaught Place, Delhi"),
    "Hyderabad": (17.3850, 78.4867, "Banjara Hills, Hyderabad"),
    "Chennai": (13.0827, 80.2707, "T. Nagar, Chennai"),
    "Pune": (18.5204, 73.8567, "Koregaon Park, Pune"),
}


def normalize_city(city: str | None) -> str:
    if not city:
        return "Bengaluru"
    c = city.strip().lower()
    aliases = {
        "bangalore": "Bengaluru",
        "blr": "Bengaluru",
        "bengaluru": "Bengaluru",
        "mumbai": "Mumbai",
        "bombay": "Mumbai",
        "delhi": "Delhi",
        "new delhi": "Delhi",
        "ncr": "Delhi",
        "hyderabad": "Hyderabad",
        "hyd": "Hyderabad",
        "chennai": "Chennai",
        "madras": "Chennai",
        "pune": "Pune",
    }
    if c in aliases:
        return aliases[c]
    for known in CITY_DEFAULT_COORDS:
        if known.lower() == c:
            return known
    return city.strip().title()


def city_coords(city: str) -> tuple[float, float, str]:
    return CITY_DEFAULT_COORDS.get(normalize_city(city), CITY_DEFAULT_COORDS["Bengaluru"])


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return f"pbkdf2_sha256${salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, salt, expected = stored_hash.split("$", 2)
        if scheme != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def issue_token(db: Session, user: User, label: str = "session") -> str:
    raw = f"tg_{secrets.token_urlsafe(32)}"
    rec = AuthToken(token_hash=hash_token(raw), user_id=user.id, label=label)
    db.add(rec)
    db.commit()
    return raw


def resolve_user_from_token(db: Session, raw_token: str | None) -> Optional[User]:
    if not raw_token:
        return None
    token_hash = hash_token(raw_token.strip())
    rec = db.query(AuthToken).filter(AuthToken.token_hash == token_hash, AuthToken.revoked.is_(False)).first()
    if not rec:
        return None
    return db.query(User).filter(User.id == rec.user_id).first()


def extract_bearer_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
        return parts[1].strip()
    return None


def get_current_user(
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    raw = extract_bearer_token(authorization)
    user = resolve_user_from_token(db, raw)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing, invalid, or revoked Bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user
