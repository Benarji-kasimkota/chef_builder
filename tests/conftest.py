

"""
Shared fixtures for the Chef Builder test suite.

DATABASE_URL must be set before app.py is imported so that load_dotenv()
(which doesn't override existing env vars) picks up our test database
instead of the production one.
"""
import os
import sys

# ── Override env vars BEFORE any app imports ───────────────────────────────
os.environ["DATABASE_URL"] = "sqlite:////tmp/test_chefbuilder.db"
os.environ.setdefault("GEMINI_API_KEY", "test-key-placeholder")
os.environ.setdefault("SECRET_KEY", "test-secret-key")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from app import app as flask_app
from database import db as _db
from models import (
    UserProfile, FoodLog, WaterLog, WeightLog, MindfulnessLog, ChatMessage,
    SavedRecipe, PantryItem,
)

# ── Sample pre-scaled nutrition payload (200 g chicken breast) ─────────────
CHICKEN_200G = {
    "food_name": "Chicken Breast (cooked)",
    "food_key": "chicken_breast",
    "quantity_g": 200,
    "meal_type": "lunch",
    "nutrition": {
        "calories": 330.0, "protein": 62.0, "carbs": 0.0,
        "fat": 7.2, "fiber": 0.0, "sugar": 0.0,
        "saturated_fat": 2.0, "omega3": 0.10, "omega6": 1.40,
        "vitamins": {"b3": 25.0, "b6": 1.6, "d": 0.2},
        "minerals": {"phosphorus": 440, "potassium": 512, "selenium": 48},
        "amino_acids": {"leucine": 5.2, "lysine": 5.6, "isoleucine": 3.2}
    }
}


TEST_PROFILE = dict(
    name="Test User", age=28, gender="male", weight_kg=75.0, height_cm=175.0,
    activity_level="moderate", goal="maintain", dietary_preference="omnivore",
    allergies="", custom_calories=0, custom_protein=0, custom_carbs=0, custom_fat=0,
    water_goal_ml=2500, onboarding_complete=True,
)


def _reset_profile(profile):
    for k, v in TEST_PROFILE.items():
        setattr(profile, k, v)


# ── Keep the suite offline: no real USDA / Open Food Facts calls ───────────
@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    import httpx

    def _blocked(*args, **kwargs):
        raise httpx.ConnectError("network disabled in tests")

    monkeypatch.setattr(httpx, "get", _blocked)


# ── Session-scoped: build the test DB once ─────────────────────────────────
@pytest.fixture(scope="session")
def app():
    flask_app.config["TESTING"] = True
    flask_app.config["WTF_CSRF_ENABLED"] = False
    return flask_app


@pytest.fixture(scope="session")
def _db_session(app):
    """
    Ensure the test DB has a fully-configured profile so the dashboard
    renders without redirecting to onboarding.
    """
    with app.app_context():
        _db.create_all()
        profile = UserProfile.query.first()
        if not profile:
            profile = UserProfile()
            _db.session.add(profile)
            _db.session.commit()
        # Patch the default profile to be onboarding-complete
        _reset_profile(profile)
        _db.session.commit()

    yield

    # tear-down: remove the temp DB file
    try:
        os.unlink("/tmp/test_chefbuilder.db")
    except FileNotFoundError:
        pass


# ── Function-scoped: fresh client + clean log tables per test ──────────────
@pytest.fixture()
def client(app, _db_session):
    with app.test_client() as c:
        yield c


@pytest.fixture(autouse=True)
def clean_logs(app, _db_session):
    """Delete all transient rows after every test; keep the profile intact."""
    yield
    with app.app_context():
        FoodLog.query.delete()
        WaterLog.query.delete()
        WeightLog.query.delete()
        MindfulnessLog.query.delete()
        ChatMessage.query.delete()
        SavedRecipe.query.delete()
        PantryItem.query.delete()
        # Tests that edit the profile must not leak into later tests
        _reset_profile(UserProfile.query.first())
        _db.session.commit()


# ── Helper fixture: one food log entry already in the DB ───────────────────
@pytest.fixture()
def one_food_log(client):
    r = client.post("/api/food/log", json=CHICKEN_200G)
    return r.get_json()["id"]
