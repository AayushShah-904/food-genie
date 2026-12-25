"""Unit & integration tests for time-of-day & weather-aware suggestions."""

from datetime import datetime, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.services.suggestions import classify_wmo_weather, fetch_city_weather, get_ist_meal_slot


def test_ist_meal_slots():
    # IST = UTC + 5:30
    assert get_ist_meal_slot(datetime(2026, 12, 25, 2, 0, tzinfo=timezone.utc))[0] == "breakfast"   # 07:30 IST
    assert get_ist_meal_slot(datetime(2026, 12, 25, 7, 30, tzinfo=timezone.utc))[0] == "lunch"      # 13:00 IST
    assert get_ist_meal_slot(datetime(2026, 12, 25, 11, 30, tzinfo=timezone.utc))[0] == "snacks"    # 17:00 IST
    assert get_ist_meal_slot(datetime(2026, 12, 25, 15, 0, tzinfo=timezone.utc))[0] == "dinner"     # 20:30 IST
    assert get_ist_meal_slot(datetime(2026, 12, 25, 18, 30, tzinfo=timezone.utc))[0] == "late_night"  # 00:00 IST


def test_wmo_weather_classification():
    assert classify_wmo_weather(63, 24.0)[0] == "rainy"
    assert classify_wmo_weather(95, 27.0)[0] == "rainy"
    assert classify_wmo_weather(0, 36.0)[0] == "hot"
    assert classify_wmo_weather(1, 18.0)[0] == "cool"
    assert classify_wmo_weather(3, 26.0)[0] == "cloudy"
    assert classify_wmo_weather(0, 26.0)[0] == "clear"


def test_weather_fallback_on_network_error():
    with patch("app.services.suggestions.httpx.get", side_effect=RuntimeError("offline")):
        w = fetch_city_weather("TestFallbackCity", 12.97, 77.59)
    assert w["available"] is False
    assert w["temp_c"] is None
    assert w["mood"] == "clear"


def test_suggestions_endpoint_respects_guardrails():
    mock_weather = {"available": True, "mood": "rainy", "label": "Rainy", "temp_c": 22.5, "icon": "rain"}
    with patch("app.services.suggestions.fetch_city_weather", return_value=mock_weather):
        client = TestClient(app)
        tok = client.post(
            "/api/eval/token",
            json={"diet": "jain", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
        ).json()["token"]
        res = client.get("/api/suggestions", headers={"Authorization": f"Bearer {tok}"})
        assert res.status_code == 200
        data = res.json()
        assert data["weather"]["mood"] == "rainy"
        assert data["city"] == "Bengaluru"
        assert len(data["quick_prompts"]) == 3
        assert len(data["dishes"]) > 0
        # Verify zero diet / closed-restaurant violations in suggested dishes
        closed_ids = {"R013", "R026", "R039", "R052", "R065", "R078", "R091", "R104", "R117"}
        for d in data["dishes"]:
            assert d["veg_type"] == "veg"
            assert d["jain_friendly"] is True
            assert d["restaurant_id"] not in closed_ids
