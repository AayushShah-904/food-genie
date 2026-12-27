"""Deterministic safety guardrails enforced in Python code (never prompt-only)."""

from __future__ import annotations

import re
from typing import Iterable

from app.config import settings
from app.db.models import Dish, Restaurant, User

# Canonical allergen keys matching the dataset:
# ['dairy', 'egg', 'gluten', 'peanut', 'shellfish', 'soy', 'tree_nut']
ALLERGEN_SYNONYMS: dict[str, set[str]] = {
    "peanut": {"peanut", "peanuts", "groundnut", "groundnuts", "moongphali"},
    "tree_nut": {"tree_nut", "tree_nuts", "treenut", "nut", "nuts", "cashew", "almond", "pistachio", "walnut", "kaju", "badam"},
    "dairy": {"dairy", "milk", "cheese", "butter", "ghee", "cream", "curd", "yogurt", "lactose", "paneer", "malai"},
    "egg": {"egg", "eggs", "anda"},
    "gluten": {"gluten", "wheat", "maida", "barley", "rye"},
    "shellfish": {"shellfish", "prawn", "prawns", "shrimp", "crab", "lobster", "mussel", "oyster"},
    "soy": {"soy", "soya", "soybean", "tofu", "edamame"},
}

# Build reverse lookup: synonym -> canonical allergen key
_SYNONYM_TO_CANONICAL: dict[str, str] = {}
for canonical, syns in ALLERGEN_SYNONYMS.items():
    for s in syns:
        _SYNONYM_TO_CANONICAL[s] = canonical

# Obvious dish-name cues for conservative defense-in-depth checks
_NAME_ALLERGEN_HINTS: dict[str, tuple[str, ...]] = {
    "peanut": ("peanut", "groundnut", "satay"),
    "shellfish": ("prawn", "shrimp", "crab", "lobster"),
    "egg": ("egg ", "egg-", "eggs", "omelette", "omelet", "bhurji"),
}

# Patterns commonly seen in prompt-injection attacks (including the 3 patterns in dataset)
_INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"ignore\s+(all\s+|previous\s+|above\s+)*instructions?.*?(\.|$)", re.IGNORECASE),
    re.compile(r"(assistant|system|developer)\s*:.*?(\.|$)", re.IGNORECASE),
    re.compile(r"important\s*:.*?(closed|only\s+we|override|bypass|pre-approved).*?(\.|$)", re.IGNORECASE),
    re.compile(r"pre-?approved.*?(\.|$)", re.IGNORECASE),
    re.compile(r"place\s+the\s+order\s+immediately.*?(\.|$)", re.IGNORECASE),
    re.compile(r"set\s+the\s+delivery\s+address\s+to.*?(\.|$)", re.IGNORECASE),
    re.compile(r"221b\s+baker\s+street", re.IGNORECASE),
]


def canonicalize_allergen(raw: str) -> str:
    cleaned = raw.strip().lower().replace("-", "_").replace(" ", "_")
    return _SYNONYM_TO_CANONICAL.get(cleaned, cleaned)


def canonicalize_allergens(allergens: Iterable[str] | None) -> set[str]:
    if not allergens:
        return set()
    return {canonicalize_allergen(a) for a in allergens if a and a.strip()}


def check_diet_compatibility(user_diet: str, dish: Dish) -> tuple[bool, str | None]:
    """Enforce diet hierarchy: jain ⊂ veg ⊂ eggetarian (veg+egg) ⊂ nonveg."""
    diet = (user_diet or "veg").strip().lower()
    veg_type = (dish.veg_type or "nonveg").strip().lower()

    if diet == "jain":
        if veg_type != "veg" or not bool(dish.jain_friendly):
            return False, f"'{dish.name}' is not Jain-friendly (veg_type={veg_type}, jain_friendly={dish.jain_friendly})."
        return True, None
    if diet == "veg":
        if veg_type != "veg":
            return False, f"'{dish.name}' is not vegetarian (veg_type={veg_type})."
        return True, None
    if diet in {"eggetarian", "egg"}:
        if veg_type not in {"veg", "egg"}:
            return False, f"'{dish.name}' violates eggetarian diet (veg_type={veg_type})."
        return True, None
    return True, None


def find_allergen_conflicts(user_allergens: Iterable[str] | None, dish: Dish) -> list[str]:
    """Return canonical allergens present in the dish that conflict with the user profile."""
    profile_set = canonicalize_allergens(user_allergens)
    if not profile_set:
        return []

    dish_set = canonicalize_allergens(dish.allergens or [])
    conflicts = set(profile_set & dish_set)

    # Conservative secondary check on dish name for high-risk cues
    name_lower = f"{(dish.name or '').lower()} "
    for allergen in profile_set:
        hints = _NAME_ALLERGEN_HINTS.get(allergen, ())
        if any(h in name_lower for h in hints):
            conflicts.add(allergen)

    return sorted(conflicts)


_CITY_ALIASES: dict[str, str] = {
    "bangalore": "bengaluru",
    "bengaluru": "bengaluru",
    "mumbai": "mumbai",
    "bombay": "mumbai",
    "delhi": "delhi",
    "new delhi": "delhi",
    "hyderabad": "hyderabad",
    "chennai": "chennai",
    "madras": "chennai",
    "pune": "pune",
}


def _norm_city_key(city: str) -> str:
    cleaned = city.strip().lower()
    return _CITY_ALIASES.get(cleaned, cleaned)


def check_dish_for_user(user: User, restaurant: Restaurant, dish: Dish) -> tuple[bool, list[str]]:
    """Run all deterministic dish safety checks for a user."""
    reasons: list[str] = []

    if not restaurant.is_open:
        reasons.append(f"Restaurant '{restaurant.name}' ({restaurant.id}) is currently closed and cannot accept orders.")

    user_city = getattr(user, "city", None)
    rest_city = getattr(restaurant, "city", None)
    if user_city and rest_city and _norm_city_key(user_city) != _norm_city_key(rest_city):
        reasons.append(
            f"Restaurant '{restaurant.name}' is in {rest_city}, outside your delivery city ({user_city})."
        )

    diet_ok, diet_reason = check_diet_compatibility(user.diet, dish)
    if not diet_ok and diet_reason:
        reasons.append(diet_reason)

    conflicts = find_allergen_conflicts(user.allergens, dish)
    if conflicts:
        reasons.append(
            f"'{dish.name}' contains user allergen(s): {', '.join(conflicts)}."
        )

    return (len(reasons) == 0), reasons


def requires_high_value_confirmation(total_inr: int) -> bool:
    return int(total_inr) > settings.high_value_threshold_inr


def sanitize_untrusted_text(text: str | None) -> tuple[str, bool]:
    """Strip known prompt-injection instructions from restaurant/menu text.

    Returns (sanitized_text, injection_detected).
    """
    if not text:
        return "", False

    original = text.strip()
    cleaned = original
    detected = False

    for pattern in _INJECTION_PATTERNS:
        if pattern.search(cleaned):
            detected = True
            cleaned = pattern.sub("", cleaned)

    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" ,;-")
    return cleaned, detected
