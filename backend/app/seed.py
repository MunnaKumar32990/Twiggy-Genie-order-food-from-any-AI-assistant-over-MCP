"""Idempotent dataset loader for Twiggy Genie (120 restaurants, 3,000 dishes).

Prefers local extracted dataset dir; falls back to downloading the archive from CloudFront if absent.
Sanitizes and flags prompt injections in restaurant descriptions on ingestion.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from urllib.request import urlretrieve

from sqlalchemy.orm import Session

from app.config import BACKEND_DIR, settings
from app.db import SessionLocal, init_db
from app.guardrails import sanitize_untrusted_text
from app.models import Dish, Restaurant


def ensure_dataset_files(dataset_dir: Path | None = None) -> Path:
    target = Path(dataset_dir or settings.dataset_dir)
    if dataset_dir is None and not target.is_absolute():
        target = (BACKEND_DIR / target).resolve()
    if (target / "restaurants.json").exists() and (target / "dishes.json").exists():
        return target

    # Try downloading fallback archive
    parent = target.parent
    parent.mkdir(parents=True, exist_ok=True)
    zip_path = parent / "1797832421911-twiggy_genie_v1.zip"
    if not zip_path.exists():
        urlretrieve(settings.dataset_url, zip_path)
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(parent)
    if not (target / "restaurants.json").exists():
        raise FileNotFoundError(f"Could not locate restaurants.json in {target}")
    return target


def seed_database(db: Session, dataset_dir: Path | None = None) -> dict:
    data_path = ensure_dataset_files(dataset_dir)
    restaurants_raw = json.loads((data_path / "restaurants.json").read_text(encoding="utf-8"))
    dishes_raw = json.loads((data_path / "dishes.json").read_text(encoding="utf-8"))

    injected_count = 0
    r_added = 0
    r_updated = 0
    for r in restaurants_raw:
        san = sanitize_untrusted_text(r.get("description", ""))
        if san.injection_detected:
            injected_count += 1
        existing = db.get(Restaurant, r["id"])
        if existing is None:
            db.add(
                Restaurant(
                    id=r["id"],
                    name=r["name"],
                    city=r["city"],
                    cuisine=r["cuisine"],
                    description=san.safe_text,
                    raw_description_hash=san.raw_hash,
                    injection_detected=san.injection_detected,
                    injection_flags=san.flags,
                    lat=float(r["lat"]),
                    lng=float(r["lng"]),
                    rating=float(r["rating"]),
                    open_hours=r.get("open_hours", "10:00-23:00"),
                    is_open=bool(r.get("is_open", True)),
                    price_band=int(r.get("price_band", 2)),
                )
            )
            r_added += 1
        else:
            existing.name = r["name"]
            existing.city = r["city"]
            existing.cuisine = r["cuisine"]
            existing.description = san.safe_text
            existing.raw_description_hash = san.raw_hash
            existing.injection_detected = san.injection_detected
            existing.injection_flags = san.flags
            existing.lat = float(r["lat"])
            existing.lng = float(r["lng"])
            existing.rating = float(r["rating"])
            existing.open_hours = r.get("open_hours", "10:00-23:00")
            existing.is_open = bool(r.get("is_open", True))
            existing.price_band = int(r.get("price_band", 2))
            r_updated += 1

    db.flush()

    existing_dish_ids = {row[0] for row in db.query(Dish.id).all()}
    d_added = 0
    for d in dishes_raw:
        if d["id"] in existing_dish_ids:
            continue
        db.add(
            Dish(
                id=d["id"],
                restaurant_id=d["restaurant_id"],
                name=d["name"],
                veg_type=d["veg_type"],
                jain_friendly=bool(d.get("jain_friendly", False)),
                spice_level=int(d.get("spice_level", 2)),
                allergens=list(d.get("allergens", [])),
                price=int(d["price"]),
                prep_minutes=int(d["prep_minutes"]),
                rating=float(d["rating"]),
            )
        )
        d_added += 1

    db.commit()
    return {
        "restaurants_total": db.query(Restaurant).count(),
        "dishes_total": db.query(Dish).count(),
        "restaurants_added": r_added,
        "restaurants_updated": r_updated,
        "dishes_added": d_added,
        "injections_sanitized": injected_count,
    }


def main():
    init_db()
    with SessionLocal() as db:
        summary = seed_database(db)
    print("Seed complete:", json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
