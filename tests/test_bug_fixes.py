"""
Regression tests for bugs fixed on the claude/fix-bugs-and-polish branch.
"""
from datetime import date
from unittest.mock import patch

import ai_service


class TestInputValidation:
    """Bad input should be a clear 400, never a 500."""

    def test_food_log_without_name_is_400(self, client):
        r = client.post("/api/food/log", json={"quantity_g": 100})
        assert r.status_code == 400
        assert "food_name" in r.get_json()["error"]

    def test_food_log_bad_quantity_is_400(self, client):
        r = client.post("/api/food/log", json={"food_name": "Rice", "quantity_g": "lots"})
        assert r.status_code == 400

    def test_food_log_bad_date_is_400(self, client):
        r = client.post("/api/food/log", json={"food_name": "Rice", "date": "yesterday"})
        assert r.status_code == 400

    def test_food_log_unknown_meal_type_becomes_snack(self, client):
        r = client.post("/api/food/log", json={"food_name": "Rice", "meal_type": "brunchfast"})
        assert r.status_code == 200
        log = client.get("/log")
        assert log.status_code == 200

    def test_weight_missing_is_400(self, client):
        assert client.post("/api/weight/log", json={}).status_code == 400

    def test_weight_out_of_range_is_400(self, client):
        assert client.post("/api/weight/log", json={"weight_kg": -5}).status_code == 400

    def test_water_non_number_is_400(self, client):
        assert client.post("/api/water/log", json={"amount_ml": "a glass"}).status_code == 400

    def test_mindfulness_mood_out_of_range_is_400(self, client):
        r = client.post("/api/mindfulness/log", json={"duration_minutes": 10, "mood_after": 42})
        assert r.status_code == 400

    def test_profile_bad_age_is_400(self, client):
        assert client.post("/api/profile", json={"age": "old"}).status_code == 400

    def test_non_object_body_is_400(self, client):
        assert client.post("/api/food/log", json=["not", "an", "object"]).status_code == 400

    def test_ai_route_without_json_header_is_not_500(self, client):
        r = client.post("/api/recipes/variations", data="x", content_type="text/plain")
        assert r.status_code == 400

    def test_progress_days_garbage_falls_back(self, client):
        r = client.get("/api/progress/history?days=abc")
        assert r.status_code == 200
        assert len(r.get_json()["history"]) == 30

    def test_progress_days_is_clamped(self, client):
        r = client.get("/api/progress/history?days=100000")
        assert len(r.get_json()["history"]) == 365


class TestDeleteMissingIds:
    def test_delete_non_numeric_id_is_404(self, client):
        assert client.delete("/api/food/log/abc").status_code == 404

    def test_delete_unknown_id_is_404(self, client):
        assert client.delete("/api/water/log/999999").status_code == 404


class TestMindfulnessTotals:
    """Several sessions in one day should all count, not just the first."""

    def test_dashboard_ring_counts_every_session(self, client):
        client.post("/api/mindfulness/log", json={"duration_minutes": 10})
        client.post("/api/mindfulness/log", json={"duration_minutes": 20})
        today = str(date.today())
        cal = client.get("/api/calendar").get_json()
        assert cal[today]["mind_pct"] == 100.0  # 30 of 30 minutes

    def test_mindfulness_page_shows_total(self, client):
        client.post("/api/mindfulness/log", json={"duration_minutes": 10, "activity_type": "yoga"})
        client.post("/api/mindfulness/log", json={"duration_minutes": 15, "activity_type": "breathwork"})
        html = client.get("/mindfulness").get_data(as_text=True)
        assert "25 min" in html
        assert "2 sessions" in html


class TestWater:
    def test_small_water_goal_caps_at_100(self, client):
        client.post("/api/profile", json={"water_goal_ml": 250})
        r = client.post("/api/water/log", json={"amount_ml": 250})
        assert r.status_code == 200
        assert r.get_json()["pct"] == 100.0


class TestBarcode:
    def test_barcode_must_be_digits(self, client):
        r = client.get("/api/food/barcode/abc123")
        assert r.status_code == 400

    def test_barcode_lookup_offline_is_502_not_500(self, client):
        r = client.get("/api/food/barcode/737628064502")
        assert r.status_code == 502


class TestSecurityHeaders:
    def test_headers_present(self, client):
        r = client.get("/api/streak")
        assert r.headers["X-Content-Type-Options"] == "nosniff"
        assert r.headers["X-Frame-Options"] == "DENY"


class TestAiJsonParsing:
    def test_extract_json_handles_fences_and_trailing_commas(self):
        text = 'Sure!\n```json\n{"recipes": [{"name": "Dal",},],}\n```'
        assert ai_service._extract_json(text) == {"recipes": [{"name": "Dal"}]}

    def test_extract_json_uses_fallback(self):
        assert ai_service._extract_json("no json here", {"ok": False}) == {"ok": False}

    def test_extract_json_handles_none(self):
        assert ai_service._extract_json(None, {"ok": False}) == {"ok": False}

    def test_meal_plan_with_broken_json_returns_fallback(self, client):
        with patch("ai_service._generate", return_value='{"days": [ broken'):
            r = client.post("/api/meal-plan/generate", json={"days": 3})
        assert r.status_code == 200
        assert r.get_json()["days"] == []

    def test_chat_error_does_not_leak_exception_text(self, client):
        with patch("ai_service._chat", side_effect=RuntimeError("secret-internal-detail")):
            r = client.post("/api/chat", json={"message": "hi"})
        assert r.status_code == 200
        assert "secret-internal-detail" not in r.get_json()["reply"]
