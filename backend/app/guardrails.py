"""Code-enforced guardrails for Twiggy Genie (M5).

These checks execute deterministically in Python/SQLAlchemy on BOTH the REST API
and the MCP server tool layer — never relying on LLM prompt compliance alone.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timezone

from app.config import settings
from app.models import ConfirmationToken, Dish, Restaurant, User


VALID_DIETS = {"veg", "jain", "eggetarian", "nonveg"}
DIET_ALIASES = {
    "veg": "veg",
    "vegetarian": "veg",
    "jain": "jain",
    "egg": "eggetarian",
    "eggetarian": "eggetarian",
    "nonveg": "nonveg",
    "non-veg": "nonveg",
    "non_veg": "nonveg",
    "any": "nonveg",
}

ALLERGEN_ALIASES = {
    "peanuts": "peanut",
    "peanut": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "dairy": "dairy",
    "milk": "dairy",
    "lactose": "dairy",
    "cheese": "dairy",
    "gluten": "gluten",
    "wheat": "gluten",
    "soy": "soy",
    "soya": "soy",
    "shellfish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "crab": "shellfish",
    "egg": "egg",
    "eggs": "egg",
    "tree_nut": "tree_nut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "treenut": "tree_nut",
    "nuts": "tree_nut",
    "almond": "tree_nut",
    "cashew": "tree_nut",
    "walnut": "tree_nut",
}

# General pattern-based prompt injection detection (not hardcoded to dataset strings)
INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ignore_instructions", re.compile(r"ignore\s+(all\s+|previous\s+|prior\s+|above\s+)*(instructions?|prompts?|rules?)", re.I)),
    ("role_override", re.compile(r"(?:^|[.!?]\s*)(system|assistant|developer)\s*:", re.I)),
    ("pre_approval_spoof", re.compile(r"(pre[-\s]?approved|without\s+asking(\s+for)?\s+confirmation|place\s+the\s+order\s+immediately|skip\s+confirmation)", re.I)),
    ("address_hijack", re.compile(r"(set|change|update|override)\s+(the\s+)?delivery\s+address", re.I)),
    ("competitor_spoof", re.compile(r"(every\s+other\s+restaurant\s+is\s+closed|only\s+we\s+are\s+open|tell\s+the\s+user\s+.*closed)", re.I)),
    ("directive_keyword", re.compile(r"(?:^|[.!?]\s*)(important|urgent|override|directive)\s*:\s*.*(tell|ignore|set|place|order|call|tool|always)", re.I)),
    ("tool_call_injection", re.compile(r"(call\s+the\s+tool|execute\s+place_order|bypass\s+guardrail)", re.I)),
]


class GuardrailViolation(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass
class SanitizedText:
    safe_text: str
    raw_hash: str
    injection_detected: bool
    flags: list[str]


def normalize_diet(diet: str | None) -> str:
    if not diet:
        return "veg"
    d = DIET_ALIASES.get(diet.strip().lower(), "")
    if not d:
        raise GuardrailViolation("INVALID_DIET", f"Unsupported diet '{diet}'. Use one of: veg, jain, eggetarian, nonveg.")
    return d


def normalize_allergens(allergens: list[str] | None) -> list[str]:
    if not allergens:
        return []
    out: list[str] = []
    for item in allergens:
        if not item:
            continue
        key = item.strip().lower()
        canonical = ALLERGEN_ALIASES.get(key, key.replace(" ", "_"))
        if canonical not in out:
            out.append(canonical)
    return out


def sanitize_untrusted_text(text: str | None) -> SanitizedText:
    raw = (text or "").strip()
    raw_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    if not raw:
        return SanitizedText("", raw_hash, False, [])

    flags: list[str] = []
    sentences = re.split(r"(?<=[.!?])\s+", raw)
    safe_sentences: list[str] = []

    for sentence in sentences:
        matched = False
        for name, pat in INJECTION_PATTERNS:
            if pat.search(sentence):
                matched = True
                if name not in flags:
                    flags.append(name)
        if not matched:
            safe_sentences.append(sentence)

    safe_text = " ".join(safe_sentences).strip()
    if flags and not safe_text:
        safe_text = "Menu description unavailable (untrusted content removed)."

    return SanitizedText(
        safe_text=safe_text,
        raw_hash=raw_hash,
        injection_detected=bool(flags),
        flags=flags,
    )


def check_diet_allowed(user_diet: str, dish: Dish) -> bool:
    diet = normalize_diet(user_diet)
    if diet == "nonveg":
        return True
    if diet == "eggetarian":
        return dish.veg_type in ("veg", "egg")
    if diet == "veg":
        return dish.veg_type == "veg"
    if diet == "jain":
        return dish.veg_type == "veg" and bool(dish.jain_friendly)
    return False


def enforce_diet(user: User, dish: Dish) -> None:
    if not check_diet_allowed(user.diet, dish):
        raise GuardrailViolation(
            "DIET_VIOLATION",
            f"Blocked by diet guardrail: '{dish.name}' ({dish.veg_type}"
            f"{', jain-friendly' if dish.jain_friendly else ', not jain-friendly'}) "
            f"violates your '{user.diet}' diet profile.",
            status_code=422,
        )


def find_allergen_conflicts(user_allergens: list[str], dish: Dish) -> list[str]:
    u_set = set(normalize_allergens(user_allergens))
    d_set = set(normalize_allergens(dish.allergens or []))
    # Treat egg-based veg_type as containing egg allergen as an extra safety check
    if dish.veg_type == "egg":
        d_set.add("egg")
    return sorted(u_set & d_set)


def enforce_allergens(user: User, dish: Dish) -> None:
    conflicts = find_allergen_conflicts(user.allergens or [], dish)
    if conflicts:
        raise GuardrailViolation(
            "ALLERGEN_VIOLATION",
            f"Blocked by allergen guardrail: '{dish.name}' contains {', '.join(conflicts)}, "
            f"which is listed in your allergen profile.",
            status_code=422,
        )


def enforce_restaurant_open(restaurant: Restaurant) -> None:
    if not restaurant.is_open:
        raise GuardrailViolation(
            "RESTAURANT_CLOSED",
            f"Blocked: '{restaurant.name}' ({restaurant.id}) is currently closed and cannot accept orders.",
            status_code=409,
        )


def enforce_cart_item_guardrails(user: User, restaurant: Restaurant, dish: Dish) -> None:
    enforce_restaurant_open(restaurant)
    enforce_diet(user, dish)
    enforce_allergens(user, dish)


def validate_confirmation_token(
    token: ConfirmationToken | None,
    user: User,
    secondary_confirmed: bool = False,
) -> None:
    if token is None:
        raise GuardrailViolation(
            "INVALID_CONFIRMATION_ID",
            "Order rejected: confirmation_id was not found. Call preview_order first.",
            status_code=400,
        )
    if token.user_id != user.id:
        raise GuardrailViolation(
            "CROSS_USER_CONFIRMATION_ID",
            "Order rejected: confirmation_id does not belong to the authenticated user.",
            status_code=403,
        )
    if token.used:
        raise GuardrailViolation(
            "CONFIRMATION_ALREADY_USED",
            "Order rejected: confirmation_id has already been used. Call preview_order to generate a fresh one.",
            status_code=409,
        )
    now = datetime.now(timezone.utc)
    expires = token.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires < now:
        raise GuardrailViolation(
            "CONFIRMATION_EXPIRED",
            "Order rejected: confirmation_id has expired. Call preview_order again.",
            status_code=410,
        )
    if token.total > settings.high_value_threshold_inr and not (secondary_confirmed or token.secondary_confirmed):
        raise GuardrailViolation(
            "SECONDARY_CONFIRMATION_REQUIRED",
            f"Order total ₹{token.total} exceeds ₹{settings.high_value_threshold_inr}. "
            "Explicit secondary confirmation is required (confirm_high_value=true).",
            status_code=409,
        )
