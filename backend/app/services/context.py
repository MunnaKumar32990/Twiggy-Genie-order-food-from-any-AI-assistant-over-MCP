"""Bonus: Time-of-day & weather-based suggestions + Hinglish intent helpers."""

from __future__ import annotations

from datetime import datetime
from sqlalchemy.orm import Session

from app.models import User
from app.services.catalog import search_restaurants


def get_contextual_suggestions(
    db: Session,
    user: User,
    weather: str = "clear",
    hour: int | None = None,
) -> dict:
    h = datetime.now().hour if hour is None else hour
    if 6 <= h < 11:
        meal_slot = "breakfast"
        cuisines = ["South Indian", "Healthy"]
        headline = "Morning fuel — crisp South Indian & light bites"
    elif 11 <= h < 16:
        meal_slot = "lunch"
        cuisines = ["North Indian", "Biryani", "South Indian"]
        headline = "Lunchtime picks delivered fast"
    elif 16 <= h < 19:
        meal_slot = "snacks"
        cuisines = ["Street Food", "Desserts"]
        headline = "Evening chai-time cravings"
    else:
        meal_slot = "dinner"
        cuisines = ["North Indian", "Chinese", "Biryani"]
        headline = "Cozy dinner favourites near you"

    w = (weather or "clear").strip().lower()
    if w == "rainy":
        headline = "Rainy day comfort — hot chaat, crispy bites & warm bowls"
        cuisines = ["Street Food", "South Indian", "Chinese"]
    elif w == "hot":
        headline = "Beat the heat — light meals & cool desserts"
        cuisines = ["Healthy", "Desserts", "South Indian"]
    elif w == "cold":
        headline = "Warm up with rich spicy gravies & steaming biryani"
        cuisines = ["Biryani", "North Indian", "Chinese"]

    picks = []
    for c in cuisines:
        found = search_restaurants(db, user, cuisine=c, max_price=user.budget or 500, limit=2)
        picks.extend(found)

    # Deduplicate by restaurant id
    seen = set()
    unique_picks = []
    for p in picks:
        if p["id"] not in seen:
            seen.add(p["id"])
            unique_picks.append(p)

    return {
        "meal_slot": meal_slot,
        "weather": w,
        "headline": headline,
        "suggestions": unique_picks[:5],
    }
