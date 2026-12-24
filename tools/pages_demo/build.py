#!/usr/bin/env python3
"""
Build the GitHub Pages demo of Chef Builder into docs/.

  pip install flask flask-sqlalchemy sqlalchemy httpx python-dotenv
  python tools/pages_demo/build.py

It runs the real Flask app once against a temporary SQLite database filled
with a month of sample data, with Gemini replaced by the canned answers in
canned_ai.py and every outside lookup switched off. It saves each page as
static HTML and records every API answer the pages ask for into
docs/demo-data.js. docs/demo-api.js then answers the pages' fetch('/api/...')
calls in the browser, so the demo runs on GitHub Pages with no server.
"""
import json
import os
import random
import re
import shutil
import sys
import tempfile
import types
from datetime import date, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
OUT = ROOT / "docs"

tmp = tempfile.mkdtemp(prefix="chef-demo-")
os.environ["DATABASE_URL"] = f"sqlite:///{tmp}/demo.db"
os.environ.pop("FIREBASE_CREDENTIALS", None)
os.environ.setdefault("GEMINI_API_KEY", "demo-not-used")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

# The demo never calls Gemini, so the google-genai package is not needed:
# give ai_service an empty stand-in if it is not installed.
try:
    from google import genai as _genai  # noqa: F401
except ImportError:
    _google = sys.modules.setdefault("google", types.ModuleType("google"))
    _gen = types.ModuleType("google.genai")
    _gen.types = types.ModuleType("google.genai.types")
    _gen.Client = lambda *a, **k: None
    _google.genai = _gen
    sys.modules["google.genai"] = _gen
    sys.modules["google.genai.types"] = _gen.types

import canned_ai  # noqa: E402
import ai_service  # noqa: E402

ai_service._generate = canned_ai.generate
ai_service._chat = canned_ai.chat
ai_service._generate_with_image = canned_ai.generate_with_image

import app as appmod  # noqa: E402


def _no_network(*a, **k):
    raise RuntimeError("network is off while building the demo")


appmod.httpx = types.SimpleNamespace(get=_no_network)
app = appmod.app
from nutrition_data import FOOD_DATABASE  # noqa: E402
import store  # noqa: E402

random.seed(7)
TODAY = date.today()


def scaled(key, grams):
    food = FOOD_DATABASE[key]
    r = grams / food["serving_size"]
    out = {}
    for k, v in food.items():
        if isinstance(v, (int, float)) and not isinstance(v, bool) and k not in ("serving_size",):
            out[k] = round(v * r, 3)
        elif isinstance(v, dict):
            out[k] = {kk: round(vv * r, 3) for kk, vv in v.items() if isinstance(vv, (int, float))}
    return out


DAY_MENUS = [
    {"breakfast": [("oats", 60), ("blueberries", 80), ("greek_yogurt", 150)],
     "lunch": [("chicken_breast", 150), ("quinoa", 180), ("spinach", 60), ("avocado", 70)],
     "snack": [("apple", 180), ("almonds", 25)],
     "dinner": [("salmon", 140), ("sweet_potato", 200), ("broccoli", 150)]},
    {"breakfast": [("eggs", 100), ("banana", 120)],
     "lunch": [("lentils", 200), ("brown_rice", 160), ("kale", 50)],
     "snack": [("cottage_cheese", 150), ("walnuts", 20)],
     "dinner": [("tofu_firm", 180), ("white_rice", 150), ("broccoli", 120)]},
    {"breakfast": [("greek_yogurt", 200), ("chia_seeds", 15), ("orange", 140)],
     "lunch": [("tuna_canned", 120), ("pasta", 180), ("olive_oil", 10)],
     "snack": [("dark_chocolate", 20), ("pumpkin_seeds", 20)],
     "dinner": [("beef_lean", 140), ("black_beans", 150), ("sweet_potato", 150)]},
]


def seed():
    with app.app_context():
        store.save_profile({
            "name": "Demo User", "age": 29, "gender": "female", "weight_kg": 64.0, "height_cm": 168.0,
            "activity_level": "moderate", "goal": "maintain", "dietary_preference": "omnivore",
            "allergies": "", "water_goal_ml": 2500, "onboarding_complete": True,
        })
        for back in range(29, -1, -1):
            d = TODAY - timedelta(days=back)
            if back not in (0,) and random.random() < 0.12:
                continue  # a few days with nothing logged, as in real life
            menu = DAY_MENUS[back % 3]
            meals = ["breakfast", "lunch", "snack"] if back == 0 else ["breakfast", "lunch", "snack", "dinner"]
            for meal in meals:
                for key, grams in menu[meal]:
                    g = grams if back == 0 else round(grams * random.uniform(0.85, 1.15))
                    store.add_food_log(d, meal, FOOD_DATABASE[key]["name"], key, g, scaled(key, g))
            glasses = 5 if back == 0 else random.randint(6, 11)
            for _ in range(glasses):
                store.add_water_log(d, 250)
            if back % 3 == 0:
                store.upsert_weight_log(d, round(65.6 - (29 - back) * 0.05 + random.uniform(-0.2, 0.2), 1), "")
            if back % 2 == 0:
                act = random.choice(["meditation", "breathing", "yoga", "gratitude"])
                store.add_mindfulness_log(d, act, random.choice([10, 15, 20]), "", random.randint(4, 6), random.randint(6, 9))
        for name, qty in [("Spinach", "1 bag"), ("Eggs", "6"), ("Chickpeas", "2 cans"), ("Brown rice", "1 kg"),
                          ("Greek yogurt", "500 g"), ("Tomatoes", "4"), ("Onions", "3"), ("Garlic", "1 bulb")]:
            store.add_pantry_item(name, qty)
        store.add_saved_recipe("Salmon & Spinach Power Bowl",
                               "**Ingredients:** salmon, quinoa, spinach, garlic, lemon\n\n1. Cook quinoa.\n2. Bake salmon 12 min.\n3. Wilt spinach with garlic.\n4. Assemble.",
                               "ai_coach")
        store.add_saved_recipe("Lentil & Sweet Potato Dal",
                               "**Ingredients:** red lentils, sweet potato, onion, turmeric, cumin\n\n1. Soften onion.\n2. Simmer everything 20 min.",
                               "recipes")


PAGES = {"/": "index.html", "/log": "log.html", "/chat": "chat.html", "/recipes": "recipes.html",
         "/planner": "planner.html", "/grocery": "grocery.html", "/mindfulness": "mindfulness.html",
         "/progress": "progress.html", "/profile": "profile.html", "/onboarding": "onboarding.html"}
PAGE_NAMES = "|".join(p.strip("/") for p in PAGES if p != "/")

BANNER = ('<div id="demo-banner" style="position:fixed;left:50%;bottom:14px;transform:translateX(-50%);z-index:9999;'
          'max-width:92vw;background:rgba(15,23,42,.92);color:#e2e8f0;border:1px solid rgba(45,212,191,.5);border-radius:999px;'
          'padding:8px 16px;font:13px/1.4 system-ui,sans-serif;box-shadow:0 6px 24px rgba(0,0,0,.35)">'
          'Demo with sample data. AI answers are pre-written, and changes reset when you reload. '
          '<a href="https://github.com/Benarji-kasimkota/chef_builder" style="color:#5eead4">Source code</a>'
          ' <button onclick="this.parentNode.remove()" aria-label="Hide" style="background:none;border:0;color:#94a3b8;cursor:pointer;margin-left:6px">✕</button></div>')


def rewrite(html):
    html = html.replace('href="/static/', 'href="static/').replace('src="/static/', 'src="static/')
    html = re.sub(r"navigator\.serviceWorker\.register\([^)]*\)", "Promise.resolve()", html)
    html = re.sub(r'(["\'`])/(' + PAGE_NAMES + r')(?=[?"\'`])', r'\1\2.html', html)
    html = re.sub(r'href="/"', 'href="index.html"', html)
    html = html.replace('href="/api/export/csv"', 'href="export.csv" download')
    html = html.replace("window.location.href = '/';", "window.location.href = 'index.html';")
    head_js = '<script src="demo-data.js"></script><script src="demo-api.js"></script>'
    html = html.replace("<head>", "<head>\n" + head_js, 1) if "<head>" in html else head_js + html
    html = html.replace("</body>", BANNER + "\n</body>", 1)
    return html


def key_of(method, path):
    return f"{method} {path}"


def record(client):
    rec = {}

    def get(path):
        r = client.get(path)
        rec[key_of("GET", path)] = {"status": r.status_code, "body": r.get_json(silent=True)}

    def post(path, body, as_key=None):
        r = client.post(path, json=body)
        rec[as_key or key_of("POST", path)] = {"status": r.status_code, "body": r.get_json(silent=True)}

    for p in ["/api/nutrition/today", "/api/calendar", "/api/streak", "/api/water/today", "/api/weight/history",
              "/api/insight", "/api/weekly-report", "/api/profile", "/api/recipes/saved", "/api/pantry"]:
        get(p)
    for days in (7, 14, 30, 60, 90, 180, 365):
        get(f"/api/progress/history?days={days}")
    post("/api/recipes/suggest", {"preferences": ""})
    post("/api/meal/analyze", {"food_name": "x", "ingredients": "x"})
    post("/api/grocery/generate", {"preferences": ""})
    for d in (1, 3, 5, 7, 14):
        post("/api/meal-plan/generate", {"days": d}, f"POST /api/meal-plan/generate#{d}")
    for name in canned_ai.PLAN_MEALS:
        post("/api/meal-recipe", {"name": name}, f"POST /api/meal-recipe#{name}")
    post("/api/meal-recipe", {"name": "__NAME__"})
    post("/api/dish/calculate", {"dish_name": "__NAME__", "servings": 1,
                                 "ingredients": [{"name": "x", "quantity": 1, "unit": "g"}]})
    post("/api/recipes/from-ingredients", {"ingredients": ["__I1__", "__I2__", "__I3__", "__I4__"]})
    post("/api/recipes/variations", {"recipe_name": "__NAME__"})
    post("/api/recipes/ayurvedic-check", {"ingredients": [f"__I{i}__" for i in range(1, 7)]})
    for d in ("vata", "pitta", "kapha", "tridoshic"):
        post("/api/recipes/dosha", {"dosha": d}, f"POST /api/recipes/dosha#{d}")
    r = client.post("/api/chat", json={"message": "What should I eat for dinner?"})
    rec["POST /api/chat"] = {"status": r.status_code, "body": r.get_json(silent=True)}
    from io import BytesIO
    r = client.post("/api/meal/image", data={"image": (BytesIO(b"\x89PNG\r\n"), "meal.png", "image/png")},
                    content_type="multipart/form-data")
    rec["POST /api/meal/image"] = {"status": r.status_code, "body": r.get_json(silent=True)}
    return rec


def foods_for_browser():
    out = {}
    for key, f in FOOD_DATABASE.items():
        out[key] = f
    return out


def main():
    seed()
    if OUT.exists():
        for child in ("static",):
            if (OUT / child).exists():
                shutil.rmtree(OUT / child)
    OUT.mkdir(exist_ok=True)
    client = app.test_client()
    for route, fname in PAGES.items():
        r = client.get(route)
        assert r.status_code == 200, (route, r.status_code)
        (OUT / fname).write_text(rewrite(r.get_data(as_text=True)), encoding="utf-8")
    rec = record(client)
    bad = {k: v["status"] for k, v in rec.items() if v["status"] != 200}
    if bad:
        sys.exit(f"some API answers failed while recording: {bad}")
    data = {"built": TODAY.isoformat(), "responses": rec, "foods": foods_for_browser()}
    (OUT / "demo-data.js").write_text("window.CHEF_DEMO = " + json.dumps(data, separators=(",", ":"))
                                      .replace("</", "<\\/") + ";\n", encoding="utf-8")
    shutil.copy(HERE / "demo-api.js", OUT / "demo-api.js")
    shutil.copytree(ROOT / "static", OUT / "static", ignore=shutil.ignore_patterns("test_results.png", "sw.js"))
    man = OUT / "static" / "manifest.json"
    if man.exists():
        m = json.loads(man.read_text(encoding="utf-8"))
        m["start_url"] = "../index.html"
        for icon in m.get("icons", []):
            icon["src"] = icon["src"].replace("/static/", "")
        man.write_text(json.dumps(m, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT / "export.csv").write_bytes(client.get("/api/export/csv").get_data())
    (OUT / ".nojekyll").write_text("")
    print(f"wrote {len(PAGES)} pages and {len(rec)} recorded API answers to {OUT}")


if __name__ == "__main__":
    main()
