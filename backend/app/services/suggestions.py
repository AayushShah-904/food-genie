"""Time-of-day (IST) and live Open-Meteo weather-aware food suggestions.

Strictly read-only and guardrail-safe: every returned dish passes
check_dish_for_user() against the authenticated user's diet, allergens,
and restaurant open status.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.db.models import Dish, Restaurant, User
from app.services.commerce import estimate_eta_minutes
from app.services.guardrails import check_dish_for_user

IST = timezone(timedelta(hours=5, minutes=30))
_CACHE_TTL_SECONDS = 600  # 10 minutes
_weather_cache: dict[str, tuple[float, dict[str, Any]]] = {}

_SLOT_CUISINES: dict[str, list[str]] = {
    "breakfast": ["South Indian", "Healthy"],
    "lunch": ["North Indian", "South Indian", "Biryani", "Healthy"],
    "snacks": ["Street Food", "South Indian", "Chinese"],
    "dinner": ["North Indian", "Biryani", "Chinese", "South Indian"],
    "late_night": ["Biryani", "Chinese", "Street Food"],
}

_WEATHER_CUISINE_BOOST: dict[str, list[str]] = {
    "rainy": ["Street Food", "Chinese", "North Indian"],
    "hot": ["Healthy", "Desserts", "South Indian"],
    "cool": ["Street Food", "North Indian", "Biryani"],
    "cloudy": ["South Indian", "Chinese", "Street Food"],
    "clear": [],
}


def get_ist_meal_slot(now_utc: datetime | None = None) -> tuple[str, str]:
    """Return (slot_key, human_label) based on current IST hour."""
    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    hour = now.astimezone(IST).hour

    if 5 <= hour < 11:
        return "breakfast", "Breakfast"
    if 11 <= hour < 16:
        return "lunch", "Lunch"
    if 16 <= hour < 19:
        return "snacks", "Evening Snacks"
    if 19 <= hour < 23:
        return "dinner", "Dinner"
    return "late_night", "Late Night"


def classify_wmo_weather(code: int, temp_c: float) -> tuple[str, str, str]:
    """Map Open-Meteo WMO code & temp (°C) to (mood, label, icon)."""
    if code in set(range(51, 68)) | set(range(80, 83)) | set(range(95, 100)):
        return "rainy", "Rainy", "rain"
    if temp_c >= 33:
        return "hot", "Warm & Sunny", "sun"
    if temp_c <= 22:
        return "cool", "Cool Breeze", "wind"
    if code in {2, 3, 45, 48}:
        return "cloudy", "Cloudy", "cloud"
    return "clear", "Clear Skies", "sun"


def fetch_city_weather(city: str, lat: float, lng: float) -> dict[str, Any]:
    """Fetch live weather from Open-Meteo with 10-min cache and graceful fallback."""
    cache_key = city.strip().lower()
    now_ts = time.time()
    cached = _weather_cache.get(cache_key)
    if cached and (now_ts - cached[0]) < _CACHE_TTL_SECONDS:
        return cached[1]

    fallback = {
        "available": False,
        "mood": "clear",
        "label": "",
        "temp_c": None,
        "icon": "clock",
    }

    try:
        resp = httpx.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": round(lat, 4),
                "longitude": round(lng, 4),
                "current": "temperature_2m,weather_code",
                "timezone": "Asia/Kolkata",
            },
            timeout=2.5,
        )
        resp.raise_for_status()
        current = resp.json().get("current") or {}
        temp_c = float(current.get("temperature_2m"))
        code = int(current.get("weather_code", 0))
        mood, label, icon = classify_wmo_weather(code, temp_c)
        data = {
            "available": True,
            "mood": mood,
            "label": label,
            "temp_c": round(temp_c, 1),
            "icon": icon,
        }
        _weather_cache[cache_key] = (now_ts, data)
        return data
    except Exception:
        return fallback


def _build_reason(slot_key: str, weather_mood: str, spice_level: int) -> str:
    if weather_mood == "rainy":
        return "Warm & comforting for rainy weather" if spice_level >= 3 else "Cozy pick for rainy weather"
    if weather_mood == "hot":
        return "Light & refreshing for warm weather"
    if weather_mood == "cool":
        return "Warm pick for the cool breeze"
    if slot_key == "breakfast":
        return "Fresh breakfast pick"
    if slot_key == "snacks":
        return "Tasty evening bite"
    if slot_key == "late_night":
        return "Popular late-night craving"
    if slot_key == "lunch":
        return "Great lunch pick"
    return "Popular dinner pick"


def build_suggestions(
    db: Session,
    user: User,
    *,
    now_utc: datetime | None = None,
    weather_override: dict[str, Any] | None = None,
    limit: int = 3,
) -> dict[str, Any]:
    """Build safe, contextual time-of-day + weather dish suggestions for a user."""
    slot_key, meal_label = get_ist_meal_slot(now_utc)
    weather = (
        weather_override
        if weather_override is not None
        else fetch_city_weather(user.city, user.lat, user.lng)
    )
    mood = weather.get("mood", "clear") if weather.get("available") else "clear"

    preferred_cuisines = list(_WEATHER_CUISINE_BOOST.get(mood, []))
    for c in _SLOT_CUISINES.get(slot_key, []):
        if c not in preferred_cuisines:
            preferred_cuisines.append(c)

    open_restaurants = (
        db.query(Restaurant)
        .filter(Restaurant.city.ilike(user.city), Restaurant.is_open.is_(True))
        .all()
    )

    candidates: list[tuple[float, Dish, Restaurant, int]] = []
    for r in open_restaurants:
        cuisine_bonus = 1.0 if r.cuisine in preferred_cuisines else 0.0
        for d in r.dishes:
            safe, _ = check_dish_for_user(user, r, d)
            if not safe:
                continue
            eta, _ = estimate_eta_minutes(user, r, d.prep_minutes)
            score = d.rating + cuisine_bonus
            if mood == "rainy" and d.spice_level >= 3:
                score += 0.4
            elif mood == "hot" and d.spice_level <= 2:
                score += 0.4
            elif slot_key == "late_night" and eta <= 30:
                score += 0.4
            if d.price <= user.default_budget:
                score += 0.5
            candidates.append((score, d, r, eta))

    # Deduplicate by restaurant so users get diverse picks
    candidates.sort(key=lambda item: item[0], reverse=True)
    picked: list[dict[str, Any]] = []
    seen_restaurants: set[str] = set()
    for _, d, r, eta in candidates:
        if r.id in seen_restaurants and len(candidates) > limit:
            continue
        seen_restaurants.add(r.id)
        picked.append(
            {
                "dish_id": d.id,
                "name": d.name,
                "restaurant_id": r.id,
                "restaurant_name": r.name,
                "cuisine": r.cuisine,
                "price": d.price,
                "eta_mins": eta,
                "spice_level": d.spice_level,
                "veg_type": d.veg_type,
                "jain_friendly": d.jain_friendly,
                "rating": d.rating,
                "reason": _build_reason(slot_key, mood, d.spice_level),
            }
        )
        if len(picked) >= limit:
            break

    diet_word = "jain" if user.diet == "jain" else "veg" if user.diet == "veg" else ""
    diet_prefix = f"{diet_word} " if diet_word else ""
    if mood == "rainy":
        greeting = f"Rainy {meal_label.lower()} in {user.city} — warm, cozy picks for you"
        prompts = [
            f"Spicy {diet_prefix}comfort food under ₹{user.default_budget}",
            f"Hot {diet_prefix}snacks arriving fast",
            "Kuch garam aur spicy dikhao",
        ]
    elif mood == "hot":
        greeting = f"Warm {meal_label.lower()} in {user.city} — light, refreshing picks"
        prompts = [
            f"Light {diet_prefix}{meal_label.lower()} under ₹{user.default_budget}",
            f"Cool dessert under ₹200",
            "Something fresh and healthy",
        ]
    elif mood == "cool":
        greeting = f"Cool {meal_label.lower()} in {user.city} — warm picks ready now"
        prompts = [
            f"Warm {diet_prefix}{meal_label.lower()} under ₹{user.default_budget}",
            f"Spicy {diet_prefix}biryani near me",
            "Kuch garam aur tasty dikhao",
        ]
    else:
        greeting = f"Smart {meal_label.lower()} picks in {user.city}"
        prompts = [
            f"{diet_prefix.capitalize()}{meal_label.lower()} under ₹{user.default_budget}",
            f"Fast {diet_prefix}food under 30 min",
            "Kuch tasty dikhao",
        ]

    return {
        "meal_slot": slot_key,
        "meal_label": meal_label,
        "city": user.city,
        "greeting": greeting,
        "weather": weather,
        "dishes": picked,
        "quick_prompts": prompts,
    }
