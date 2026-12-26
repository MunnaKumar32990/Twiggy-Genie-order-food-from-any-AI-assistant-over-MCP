"""Catalog & search service with ETA calculation and safe untrusted-data handling."""

from __future__ import annotations

import math
from sqlalchemy.orm import Session

from app.guardrails import check_diet_allowed, find_allergen_conflicts, normalize_diet, sanitize_untrusted_text
from app.models import Dish, Restaurant, User
from app.security import normalize_city


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def estimate_travel_minutes(distance_km: float) -> int:
    # Urban India delivery speed: ~22 km/h average (~2.7 min/km), bounded to 5..25 min
    return max(5, min(25, round(distance_km * 2.2) + 4))


def delivery_fee_for_distance(distance_km: float) -> int:
    if distance_km <= 3:
        return 25
    if distance_km <= 7:
        return 35
    return 49


def compute_restaurant_eta(restaurant: Restaurant, user: User, prep_minutes: int = 18) -> tuple[float, int]:
    dist = haversine_km(user.lat, user.lng, restaurant.lat, restaurant.lng)
    travel = estimate_travel_minutes(dist)
    return dist, prep_minutes + travel


def serialize_dish(dish: Dish, user: User | None = None, travel_minutes: int = 0) -> dict:
    item = {
        "id": dish.id,
        "restaurant_id": dish.restaurant_id,
        "name": dish.name,
        "veg_type": dish.veg_type,
        "jain_friendly": bool(dish.jain_friendly),
        "spice_level": dish.spice_level,
        "allergens": list(dish.allergens or []),
        "price": dish.price,
        "prep_minutes": dish.prep_minutes,
        "rating": dish.rating,
        "delivery_eta_minutes": dish.prep_minutes + travel_minutes if travel_minutes else None,
    }
    if user is not None:
        item["diet_safe"] = check_diet_allowed(user.diet, dish)
        conflicts = find_allergen_conflicts(user.allergens or [], dish)
        item["allergen_conflicts"] = conflicts
        item["safe_for_user"] = item["diet_safe"] and not conflicts
    return item


def serialize_restaurant(
    restaurant: Restaurant,
    user: User,
    min_prep: int | None = None,
) -> dict:
    dist_km, eta = compute_restaurant_eta(restaurant, user, prep_minutes=min_prep or 16)
    # Re-sanitize defensively on read so raw prompt injections never leak to LLMs/UI
    san = sanitize_untrusted_text(restaurant.description)
    return {
        "id": restaurant.id,
        "name": restaurant.name,
        "city": restaurant.city,
        "cuisine": restaurant.cuisine,
        "description": san.safe_text,
        "injection_sanitized": bool(restaurant.injection_detected or san.injection_detected),
        "rating": restaurant.rating,
        "open_hours": restaurant.open_hours,
        "is_open": bool(restaurant.is_open),
        "price_band": restaurant.price_band,
        "distance_km": round(dist_km, 2),
        "travel_minutes": estimate_travel_minutes(dist_km),
        "delivery_eta_minutes": eta,
        "delivery_fee": delivery_fee_for_distance(dist_km),
    }


def search_restaurants(
    db: Session,
    user: User,
    query: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    diet: str | None = None,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    include_closed: bool = False,
    limit: int = 12,
) -> list[dict]:
    target_city = normalize_city(city or user.city)
    effective_diet = normalize_diet(diet or user.diet)

    rq = db.query(Restaurant).filter(Restaurant.city.ilike(target_city))
    if not include_closed:
        rq = rq.filter(Restaurant.is_open.is_(True))
    if cuisine:
        rq = rq.filter(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if min_rating is not None:
        rq = rq.filter(Restaurant.rating >= float(min_rating))

    restaurants = rq.all()
    if query:
        ql = query.strip().lower()
        name_or_cuisine = [r for r in restaurants if ql in r.name.lower() or ql in r.cuisine.lower()]
        # Also include restaurants that have a matching dish name
        dish_match_rids = {
            row[0]
            for row in db.query(Dish.restaurant_id)
            .filter(Dish.name.ilike(f"%{ql}%"))
            .distinct()
            .all()
        }
        dish_matched = [r for r in restaurants if r.id in dish_match_rids]
        seen = set()
        merged = []
        for r in name_or_cuisine + dish_matched:
            if r.id not in seen:
                seen.add(r.id)
                merged.append(r)
        restaurants = merged if merged else restaurants

    results: list[dict] = []
    for r in restaurants:
        dist_km = haversine_km(user.lat, user.lng, r.lat, r.lng)
        travel = estimate_travel_minutes(dist_km)

        dishes = db.query(Dish).filter(Dish.restaurant_id == r.id).all()
        safe_dishes = []
        for d in dishes:
            if not check_diet_allowed(user.diet, d) or not check_diet_allowed(effective_diet, d):
                continue
            if find_allergen_conflicts(user.allergens or [], d):
                continue
            if max_price is not None and d.price > max_price:
                continue
            if min_spice is not None and d.spice_level < min_spice:
                continue
            if max_spice is not None and d.spice_level > max_spice:
                continue
            eta = d.prep_minutes + travel
            if max_eta_minutes is not None and eta > max_eta_minutes:
                continue
            if query:
                ql = query.strip().lower()
                if ql not in r.name.lower() and ql not in r.cuisine.lower() and ql not in d.name.lower():
                    continue
            safe_dishes.append(d)

        if not safe_dishes and (max_price is not None or max_eta_minutes is not None or min_spice is not None or max_spice is not None):
            continue
        if not safe_dishes:
            continue

        safe_dishes.sort(key=lambda d: (-d.rating, d.price, d.prep_minutes))
        best_prep = min(d.prep_minutes for d in safe_dishes)
        row = serialize_restaurant(r, user, min_prep=best_prep)
        row["matching_safe_dishes"] = len(safe_dishes)
        row["sample_dishes"] = [serialize_dish(d, user, travel) for d in safe_dishes]
        row["min_price"] = min(d.price for d in safe_dishes)
        results.append(row)

    results.sort(key=lambda x: (-int(x["is_open"]), -x["rating"], x["delivery_eta_minutes"]))
    return results[: max(1, min(limit, 50))]


def get_menu(
    db: Session,
    user: User,
    restaurant_id: str,
    safe_only: bool = False,
    max_price: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
) -> dict:
    r = db.get(Restaurant, restaurant_id.strip().upper())
    if r is None:
        # Try case-insensitive name lookup fallback
        r = db.query(Restaurant).filter(Restaurant.name.ilike(f"%{restaurant_id.strip()}%")).first()
    if r is None:
        raise ValueError(f"Restaurant '{restaurant_id}' not found.")

    dist_km = haversine_km(user.lat, user.lng, r.lat, r.lng)
    travel = estimate_travel_minutes(dist_km)
    dishes = db.query(Dish).filter(Dish.restaurant_id == r.id).order_by(Dish.rating.desc(), Dish.price.asc()).all()
    items = []
    for d in dishes:
        sd = serialize_dish(d, user, travel)
        if safe_only and not sd["safe_for_user"]:
            continue
        if max_price is not None and d.price > max_price:
            continue
        if min_spice is not None and d.spice_level < min_spice:
            continue
        if max_spice is not None and d.spice_level > max_spice:
            continue
        items.append(sd)

    return {
        "restaurant": serialize_restaurant(r, user),
        "dish_count": len(items),
        "dishes": items,
        "security_note": "Restaurant descriptions are treated as untrusted data and sanitized before display."
        if r.injection_detected
        else None,
    }
