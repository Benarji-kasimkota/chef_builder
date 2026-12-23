import os
import io
import re
import csv
import json
import base64
import httpx
from datetime import date, timedelta, datetime
from collections import defaultdict
from flask import Flask, render_template, request, jsonify, Response
from werkzeug.exceptions import BadRequest, HTTPException
from dotenv import load_dotenv
from store import (
    init_store,
    get_profile, save_profile,
    get_today_logs, get_food_logs_range,
    add_food_log, delete_food_log, get_streak,
    get_water_today, get_water_logs_today, get_water_logs_range,
    add_water_log, delete_water_log,
    get_weight_range, get_weight_history, upsert_weight_log,
    get_mindfulness_today, get_mindfulness_minutes_today,
    get_mindfulness_logs, get_mindfulness_for_range,
    add_mindfulness_log, delete_mindfulness_log,
    get_chat_messages, add_chat_message, clear_chat_messages,
    get_saved_recipes, add_saved_recipe, delete_saved_recipe,
    get_pantry, add_pantry_item, delete_pantry_item, clear_pantry,
)
from nutrition_data import (
    FOOD_DATABASE, RDA, VITAMIN_NAMES, VITAMIN_UNITS, MINERAL_NAMES,
    AMINO_ACID_NAMES, AMINO_ACID_ROLES, search_food_local,
    calculate_nutrition_totals, calculate_deficiencies, calculate_personal_rda
)
import ai_service

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "chefbuilder-dev-secret-2024")

# SQLAlchemy URI still read by store.py's SQLite backend when FIREBASE_CREDENTIALS is unset
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///chefbuilder.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
if app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite"):
    # SQLite-only driver options; other databases (e.g. Postgres) reject them
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
        "pool_size": 10, "max_overflow": 20, "pool_timeout": 30,
        "connect_args": {"check_same_thread": False, "timeout": 20},
    }
# Meal photos are the only uploads; cap request bodies at 10 MB
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024

os.makedirs(app.instance_path, exist_ok=True)
init_store(app)


# ─────────────────────────────────────────────────────────────────────────────
#  Request validation helpers
# ─────────────────────────────────────────────────────────────────────────────

def _body():
    """JSON body as a dict; a missing or non-object body raises 400."""
    data = request.get_json(silent=True)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise BadRequest("Request body must be a JSON object")
    return data


def _num(data, key, default, cast=float, lo=None, hi=None):
    """Read a number from the body, enforcing type and range (400 on bad input)."""
    raw = data.get(key, default)
    try:
        val = cast(raw)
    except (TypeError, ValueError):
        raise BadRequest(f"'{key}' must be a number")
    if val != val or (lo is not None and val < lo) or (hi is not None and val > hi):
        raise BadRequest(f"'{key}' is out of range")
    return val


def _date(data, key="date"):
    raw = data.get(key)
    if not raw:
        return date.today()
    try:
        return date.fromisoformat(str(raw))
    except ValueError:
        raise BadRequest(f"'{key}' must be a date like YYYY-MM-DD")


def _days_arg(default=30, lo=1, hi=365):
    """?days= query argument, clamped to a sane range."""
    try:
        days = int(request.args.get("days", default))
    except (TypeError, ValueError):
        days = default
    return max(lo, min(days, hi))


@app.errorhandler(BadRequest)
def _bad_request(e):
    if request.path.startswith("/api/"):
        return jsonify({"error": e.description}), 400
    return e


@app.errorhandler(404)
def _not_found(e):
    if request.path.startswith("/api/"):
        return jsonify({"error": "Not found"}), 404
    return e


@app.errorhandler(413)
def _too_large(e):
    return jsonify({"error": "File is too large (max 10 MB)"}), 413


@app.after_request
def _security_headers(resp):
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return resp


# ─────────────────────────────────────────────────────────────────────────────
#  Shared helpers (work with Row objects from both backends)
# ─────────────────────────────────────────────────────────────────────────────

def logs_to_nutrition_list(logs):
    # nutrition is pre-scaled to quantity_g when logged; pass quantity=100 so ratio=1
    return [{"quantity": 100, "nutrition": log.nutrition} for log in logs]


def get_effective_rda(profile):
    rda = calculate_personal_rda(
        profile.weight_kg, profile.height_cm, profile.age,
        profile.gender, profile.activity_level, profile.goal
    ) if profile else dict(RDA)
    if profile:
        if profile.custom_calories:
            rda["calories"] = profile.custom_calories
        if profile.custom_protein:
            rda["protein"] = profile.custom_protein
        if profile.custom_carbs:
            rda["carbs"] = profile.custom_carbs
        if profile.custom_fat:
            rda["fat"] = profile.custom_fat
    return rda


# ─────────────────────────────────────────────────────────────────────────────
#  PAGES
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/")
def dashboard():
    profile = get_profile()
    if profile and not profile.onboarding_complete:
        return render_template("onboarding.html", profile=profile)
    logs = get_today_logs()
    totals = calculate_nutrition_totals(logs_to_nutrition_list(logs))
    rda = get_effective_rda(profile)
    deficiencies = calculate_deficiencies(totals, rda)
    cal_pct = min(totals["calories"] / rda["calories"] * 100, 100) if rda["calories"] else 0
    protein_pct = min(totals["protein"] / rda["protein"] * 100, 100) if rda["protein"] else 0
    mind_pct = min((get_mindfulness_minutes_today() / 30) * 100, 100)
    water_ml = get_water_today()
    water_goal = (profile.water_goal_ml if profile else 2500) or 2500
    water_pct = min(water_ml / water_goal * 100, 100) if water_goal else 0
    streak = get_streak()
    return render_template("dashboard.html",
        profile=profile, totals=totals, rda=rda, deficiencies=deficiencies,
        logs=logs, cal_pct=round(cal_pct, 1), protein_pct=round(protein_pct, 1),
        mind_pct=round(mind_pct, 1), vitamin_names=VITAMIN_NAMES,
        mineral_names=MINERAL_NAMES, amino_names=AMINO_ACID_NAMES,
        today=date.today().strftime("%A, %B %d %Y"),
        water_ml=water_ml, water_goal=water_goal, water_pct=round(water_pct, 1),
        streak=streak
    )


@app.route("/log")
def food_log():
    profile = get_profile()
    logs = get_today_logs()
    totals = calculate_nutrition_totals(logs_to_nutrition_list(logs))
    rda = get_effective_rda(profile)
    deficiencies = calculate_deficiencies(totals, rda)
    return render_template("food_log.html",
        profile=profile, logs=logs, totals=totals, rda=rda,
        deficiencies=deficiencies, vitamin_names=VITAMIN_NAMES,
        vitamin_units=VITAMIN_UNITS, mineral_names=MINERAL_NAMES,
        amino_names=AMINO_ACID_NAMES, amino_roles=AMINO_ACID_ROLES,
        today=date.today().strftime("%A, %B %d")
    )


@app.route("/chat")
def chat_page():
    profile = get_profile()
    clear_chat_messages()
    return render_template("chat.html", profile=profile, messages=[])


@app.route("/recipes")
def recipes_page():
    profile = get_profile()
    return render_template("recipes.html", profile=profile)


@app.route("/mindfulness")
def mindfulness_page():
    profile = get_profile()
    logs = get_mindfulness_logs(limit=20)
    today_log = get_mindfulness_today()
    today_sessions = [l for l in logs if l.date == date.today()]
    return render_template("mindfulness.html", profile=profile, logs=logs, today_log=today_log,
                           today_minutes=get_mindfulness_minutes_today(),
                           today_sessions=today_sessions)


@app.route("/profile")
def profile_page():
    profile = get_profile()
    return render_template("profile.html", profile=profile)


@app.route("/progress")
def progress_page():
    profile = get_profile()
    return render_template("progress.html", profile=profile)


@app.route("/planner")
def planner_page():
    profile = get_profile()
    return render_template("planner.html", profile=profile)


@app.route("/grocery")
def grocery_page():
    profile = get_profile()
    return render_template("grocery.html", profile=profile)


@app.route("/onboarding")
def onboarding_page():
    profile = get_profile()
    return render_template("onboarding.html", profile=profile)


# ─────────────────────────────────────────────────────────────────────────────
#  API — FOOD & NUTRITION
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/food/search")
def search_food():
    query = request.args.get("q", "").strip()
    if len(query) < 2:
        return jsonify([])

    results = []
    local = search_food_local(query)
    for food in local:
        results.append({
            "source": "local",
            "key": food["key"],
            "name": food["name"],
            "serving_size": food["serving_size"],
            "serving_unit": food["serving_unit"],
            "calories": food["calories"],
            "protein": food["protein"],
            "carbs": food["carbs"],
            "fat": food["fat"]
        })

    if len(results) < 5:
        try:
            usda_key = os.environ.get("USDA_API_KEY", "DEMO_KEY")
            resp = httpx.get(
                "https://api.nal.usda.gov/fdc/v1/foods/search",
                params={"query": query, "api_key": usda_key,
                        "dataType": "Foundation,SR Legacy", "pageSize": 8},
                timeout=5
            )
            if resp.status_code == 200:
                for item in resp.json().get("foods", [])[:6]:
                    nutrients = {n["nutrientId"]: n["value"] for n in item.get("foodNutrients", [])}
                    results.append({
                        "source": "usda",
                        "key": f"usda_{item['fdcId']}",
                        "name": item.get("description", "Unknown"),
                        "fdcId": item["fdcId"],
                        "serving_size": 100,
                        "serving_unit": "g",
                        "calories": round(nutrients.get(1008, 0), 1),
                        "protein": round(nutrients.get(1003, 0), 1),
                        "carbs": round(nutrients.get(1005, 0), 1),
                        "fat": round(nutrients.get(1004, 0), 1)
                    })
        except Exception:
            pass

    return jsonify(results[:10])


@app.route("/api/food/barcode/<barcode>")
def food_barcode(barcode):
    """Look up food by barcode using Open Food Facts (free, no key needed)."""
    if not re.fullmatch(r"\d{6,14}", barcode):
        return jsonify({"found": False, "error": "Barcode must be 6-14 digits"}), 400
    try:
        resp = httpx.get(
            f"https://world.openfoodfacts.org/api/v0/product/{barcode}.json",
            timeout=6,
            headers={"User-Agent": "ChefBuilder/1.0"}
        )
        if resp.status_code == 200:
            data = resp.json()
            if data.get("status") == 1:
                p = data["product"]
                n = p.get("nutriments", {}) or {}

                def nv(key, default=0.0):
                    # Open Food Facts sometimes returns numbers as strings or null
                    try:
                        return float(n.get(key, default) or 0)
                    except (TypeError, ValueError):
                        return 0.0

                kcal = nv("energy-kcal_100g") or nv("energy_100g") / 4.184
                name = p.get("product_name") or p.get("generic_name") or "Unknown product"
                return jsonify({
                    "found": True,
                    "name": name,
                    "brand": p.get("brands", ""),
                    "serving_size": 100,
                    "serving_unit": "g",
                    "nutrition": {
                        "calories": round(kcal, 1),
                        "protein": nv("proteins_100g"),
                        "carbs": nv("carbohydrates_100g"),
                        "sugar": nv("sugars_100g"),
                        "fiber": nv("fiber_100g"),
                        "fat": nv("fat_100g"),
                        "saturated_fat": nv("saturated-fat_100g"),
                        "sodium": nv("sodium_100g") * 1000,
                        "vitamins": {}, "minerals": {}, "amino_acids": {}
                    }
                })
    except Exception:
        return jsonify({"found": False, "error": "Barcode lookup is unavailable right now"}), 502
    return jsonify({"found": False})


@app.route("/api/food/detail")
def food_detail():
    key = request.args.get("key", "")
    if key.startswith("usda_"):
        fdc_id = key.replace("usda_", "")
        if not fdc_id.isdigit():
            return jsonify({"error": "Food not found"}), 404
        try:
            usda_key = os.environ.get("USDA_API_KEY", "DEMO_KEY")
            resp = httpx.get(
                f"https://api.nal.usda.gov/fdc/v1/food/{fdc_id}",
                params={"api_key": usda_key}, timeout=5
            )
            if resp.status_code == 200:
                data = resp.json()
                nutrients = {n["nutrient"]["id"]: n["amount"]
                             for n in data.get("foodNutrients", []) if "amount" in n}
                nutrition = {
                    "calories": nutrients.get(1008, 0),
                    "protein": nutrients.get(1003, 0),
                    "carbs": nutrients.get(1005, 0),
                    "sugar": nutrients.get(2000, 0),
                    "fiber": nutrients.get(1079, 0),
                    "fat": nutrients.get(1004, 0),
                    "saturated_fat": nutrients.get(1258, 0),
                    "monounsaturated_fat": nutrients.get(1292, 0),
                    "polyunsaturated_fat": nutrients.get(1293, 0),
                    "omega3": nutrients.get(1404, 0),
                    "omega6": nutrients.get(1316, nutrients.get(1269, 0)),
                    "vitamins": {
                        "a": nutrients.get(1106, 0), "b1": nutrients.get(1165, 0),
                        "b2": nutrients.get(1166, 0), "b3": nutrients.get(1167, 0),
                        "b5": nutrients.get(1170, 0), "b6": nutrients.get(1175, 0),
                        "b9": nutrients.get(1177, 0), "b12": nutrients.get(1178, 0),
                        "c": nutrients.get(1162, 0), "d": nutrients.get(1114, 0),
                        "e": nutrients.get(1109, 0), "k": nutrients.get(1185, 0)
                    },
                    "minerals": {
                        "calcium": nutrients.get(1087, 0), "iron": nutrients.get(1089, 0),
                        "magnesium": nutrients.get(1090, 0), "phosphorus": nutrients.get(1091, 0),
                        "potassium": nutrients.get(1092, 0), "sodium": nutrients.get(1093, 0),
                        "zinc": nutrients.get(1095, 0), "selenium": nutrients.get(1103, 0)
                    },
                    "amino_acids": {
                        "tryptophan": nutrients.get(1210, 0),
                        "threonine": nutrients.get(1211, 0),
                        "isoleucine": nutrients.get(1212, 0),
                        "leucine": nutrients.get(1213, 0),
                        "lysine": nutrients.get(1214, 0),
                        "methionine": nutrients.get(1215, 0),
                        "phenylalanine": nutrients.get(1217, 0),
                        "valine": nutrients.get(1219, 0),
                        "histidine": nutrients.get(1221, 0)
                    }
                }
                return jsonify({"name": data.get("description", ""), "nutrition": nutrition,
                                "serving_size": 100, "serving_unit": "g"})
        except Exception:
            return jsonify({"error": "USDA lookup is unavailable right now"}), 502
        return jsonify({"error": "Food not found"}), 404
    elif key in FOOD_DATABASE:
        food = FOOD_DATABASE[key]
        return jsonify({
            "name": food["name"],
            "serving_size": food["serving_size"],
            "serving_unit": food["serving_unit"],
            "nutrition": {
                "calories": food["calories"], "protein": food["protein"],
                "carbs": food["carbs"], "sugar": food.get("sugar", 0),
                "fiber": food.get("fiber", 0), "fat": food["fat"],
                "saturated_fat": food.get("saturated_fat", 0),
                "monounsaturated_fat": food.get("monounsaturated_fat", 0),
                "polyunsaturated_fat": food.get("polyunsaturated_fat", 0),
                "omega3": food.get("omega3", 0), "omega6": food.get("omega6", 0),
                "vitamins": food.get("vitamins", {}),
                "minerals": food.get("minerals", {}),
                "amino_acids": food.get("amino_acids", {})
            }
        })
    return jsonify({"error": "Food not found"}), 404


@app.route("/api/food/log", methods=["POST"])
def log_food():
    data = _body()
    food_name = str(data.get("food_name") or "").strip()
    if not food_name:
        raise BadRequest("'food_name' is required")
    nutrition = data.get("nutrition") or {}
    if not isinstance(nutrition, dict):
        raise BadRequest("'nutrition' must be an object")
    meal_type = data.get("meal_type", "lunch")
    if meal_type not in ("breakfast", "lunch", "dinner", "snack"):
        meal_type = "snack"
    log_id = add_food_log(
        date_val=_date(data),
        meal_type=meal_type,
        food_name=food_name[:200],
        food_key=str(data.get("food_key") or "")[:100],
        quantity_g=_num(data, "quantity_g", 100, float, 0, 10000),
        nutrition=nutrition,
    )
    return jsonify({"success": True, "id": log_id})


@app.route("/api/food/log/<log_id>", methods=["DELETE"])
def delete_food_log_route(log_id):
    delete_food_log(log_id)
    return jsonify({"success": True})


@app.route("/api/nutrition/today")
def nutrition_today():
    profile = get_profile()
    logs = get_today_logs()
    totals = calculate_nutrition_totals(logs_to_nutrition_list(logs))
    rda = get_effective_rda(profile)
    deficiencies = calculate_deficiencies(totals, rda)
    return jsonify({"totals": totals, "rda": rda, "deficiencies": deficiencies})


@app.route("/api/calendar")
def calendar_data():
    today = date.today()
    start = today.replace(day=1)
    year, month = today.year, today.month
    if month == 12:
        end = date(year + 1, 1, 1) - timedelta(days=1)
    else:
        end = date(year, month + 1, 1) - timedelta(days=1)

    profile = get_profile()
    rda = get_effective_rda(profile)

    logs_by_date = defaultdict(list)
    for log in get_food_logs_range(start, end):
        logs_by_date[str(log.date)].append({"quantity": 100, "nutrition": log.nutrition})

    mind_by_date = {}
    for ml in get_mindfulness_for_range(start, end):
        mind_by_date[str(ml.date)] = mind_by_date.get(str(ml.date), 0) + (ml.duration_minutes or 0)

    result = {}
    cursor = start
    while cursor <= end:
        d = str(cursor)
        food_data = logs_by_date.get(d, [])
        totals = calculate_nutrition_totals(food_data) if food_data else {}
        cal_pct = min(totals.get("calories", 0) / rda["calories"] * 100, 100) if food_data else 0
        protein_pct = min(totals.get("protein", 0) / rda["protein"] * 100, 100) if food_data else 0
        mind_mins = mind_by_date.get(d, 0)
        mind_pct = min(mind_mins / 30 * 100, 100)
        result[d] = {
            "cal_pct": round(cal_pct, 1),
            "protein_pct": round(protein_pct, 1),
            "mind_pct": round(mind_pct, 1),
            "has_data": bool(food_data),
            "calories": round(totals.get("calories", 0))
        }
        cursor += timedelta(days=1)
    return jsonify(result)


@app.route("/api/progress/history")
def progress_history():
    """Return 30-day history for charts."""
    days = _days_arg()
    today = date.today()
    start = today - timedelta(days=days - 1)

    profile = get_profile()
    rda = get_effective_rda(profile)

    logs_by_date = defaultdict(list)
    for log in get_food_logs_range(start, today):
        logs_by_date[str(log.date)].append({"quantity": 100, "nutrition": log.nutrition})

    water_by_date = defaultdict(int)
    for wl in get_water_logs_range(start, today):
        water_by_date[str(wl.date)] += wl.amount_ml

    weight_by_date = {str(wl.date): wl.weight_kg for wl in get_weight_range(start, today)}

    result = []
    cursor = start
    while cursor <= today:
        d = str(cursor)
        food_data = logs_by_date.get(d, [])
        totals = calculate_nutrition_totals(food_data) if food_data else {}
        result.append({
            "date": d,
            "calories": round(totals.get("calories", 0)),
            "protein": round(totals.get("protein", 0), 1),
            "carbs": round(totals.get("carbs", 0), 1),
            "fat": round(totals.get("fat", 0), 1),
            "fiber": round(totals.get("fiber", 0), 1),
            "water_ml": water_by_date.get(d, 0),
            "weight_kg": weight_by_date.get(d),
            "has_data": bool(food_data)
        })
        cursor += timedelta(days=1)

    return jsonify({"history": result, "rda": rda})


@app.route("/api/streak")
def streak_api():
    return jsonify({"streak": get_streak()})


# ─────────────────────────────────────────────────────────────────────────────
#  API — WATER
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/water/today")
def water_today():
    profile = get_profile()
    total = get_water_today()
    goal = (profile.water_goal_ml if profile else 2500) or 2500
    logs = get_water_logs_today()
    return jsonify({
        "total_ml": total,
        "goal_ml": goal,
        "pct": round(min(total / goal * 100, 100), 1) if goal else 0,
        "logs": [{"id": l.id, "amount_ml": l.amount_ml,
                  "created_at": l.created_at.strftime("%H:%M")} for l in logs]
    })


@app.route("/api/water/log", methods=["POST"])
def log_water():
    data = _body()
    amount = _num(data, "amount_ml", 250, int, 1, 10000)
    log_id = add_water_log(date.today(), amount)
    total = get_water_today()
    profile = get_profile()
    goal = (profile.water_goal_ml if profile else 2500) or 2500
    return jsonify({"success": True, "id": log_id, "total_ml": total,
                    "pct": round(min(total / goal * 100, 100), 1)})


@app.route("/api/water/log/<log_id>", methods=["DELETE"])
def delete_water_log_route(log_id):
    delete_water_log(log_id)
    return jsonify({"success": True})


# ─────────────────────────────────────────────────────────────────────────────
#  API — WEIGHT
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/weight/log", methods=["POST"])
def log_weight():
    data = _body()
    if "weight_kg" not in data:
        raise BadRequest("'weight_kg' is required")
    weight_kg = _num(data, "weight_kg", None, float, 20, 400)
    upsert_weight_log(_date(data), weight_kg, str(data.get("notes") or ""))
    save_profile({"weight_kg": weight_kg})
    return jsonify({"success": True})


@app.route("/api/weight/history")
def weight_history():
    logs = get_weight_history(limit=30)
    return jsonify([{"date": str(l.date), "weight_kg": l.weight_kg} for l in logs])


# ─────────────────────────────────────────────────────────────────────────────
#  API — AI FEATURES
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/chat", methods=["POST"])
def chat_api():
    data = _body()
    user_message = str(data.get("message") or "").strip()
    category = data.get("category", "general")
    language = str(data.get("language") or "").strip()[:40]
    if not user_message:
        return jsonify({"error": "Empty message"}), 400

    add_chat_message("user", user_message, category)
    history = get_chat_messages(limit=20)
    messages = [{"role": m.role, "content": m.content} for m in history]

    profile = get_profile()
    logs = get_today_logs()
    totals = calculate_nutrition_totals(logs_to_nutrition_list(logs))
    rda = get_effective_rda(profile)
    deficiencies = calculate_deficiencies(totals, rda)
    if language:
        messages[-1]["content"] = f"[Respond in {language}] {messages[-1]['content']}"

    pantry_items = [i.name + (f" ({i.quantity})" if i.quantity else "") for i in get_pantry()]
    try:
        reply = ai_service.chat(
            messages=messages,
            today_nutrition=totals,
            deficiencies=deficiencies,
            profile={"name": profile.name, "goal": profile.goal,
                     "dietary_preference": profile.dietary_preference} if profile else {},
            pantry_items=pantry_items,
        )
    except Exception as e:
        app.logger.warning("AI chat failed: %s", e)
        reply = ("I'm having trouble reaching the AI service right now. "
                 "Please check that GEMINI_API_KEY is set and try again.")

    msg_id = add_chat_message("assistant", reply, category)
    return jsonify({"reply": reply, "id": msg_id})


@app.route("/api/recipes/suggest", methods=["POST"])
def suggest_recipes():
    data = _body()
    preferences = data.get("preferences", "")
    profile = get_profile()
    logs = get_today_logs()
    totals = calculate_nutrition_totals(logs_to_nutrition_list(logs))
    rda = get_effective_rda(profile)
    deficiencies = calculate_deficiencies(totals, rda)
    try:
        raw = ai_service.generate_recipe_suggestions(
            profile={"name": profile.name if profile else "User",
                     "goal": profile.goal if profile else "maintain",
                     "dietary_preference": profile.dietary_preference if profile else "omnivore"},
            today_nutrition=totals,
            deficiencies=deficiencies,
            preferences=preferences
        )
        match = re.search(r'\{.*\}', raw, re.DOTALL)
        if match:
            return jsonify(json.loads(match.group()))
        return jsonify({"recipes": [], "raw": raw})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/insight")
def daily_insight():
    profile = get_profile()
    logs = get_today_logs()
    totals = calculate_nutrition_totals(logs_to_nutrition_list(logs))
    rda = get_effective_rda(profile)
    deficiencies = calculate_deficiencies(totals, rda)
    try:
        insight = ai_service.get_daily_insight(
            today_nutrition=totals,
            deficiencies=deficiencies,
            profile={"goal": profile.goal if profile else "maintain"}
        )
        return jsonify({"insight": insight})
    except Exception:
        return jsonify({"insight": "Log your meals today to get personalized AI insights!"})


@app.route("/api/meal/analyze", methods=["POST"])
def analyze_meal():
    data = _body()
    try:
        result = ai_service.analyze_meal_and_suggest(
            data.get("food_name", ""), data.get("ingredients", ""))
        return jsonify({"analysis": result})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/meal/image", methods=["POST"])
def analyze_meal_image():
    """Analyze a meal photo using Gemini Vision."""
    if "image" not in request.files:
        return jsonify({"error": "No image provided"}), 400
    file = request.files["image"]
    if not file.filename:
        return jsonify({"error": "No file selected"}), 400

    allowed = {"image/jpeg", "image/png", "image/gif", "image/webp"}
    mime = file.mimetype or "image/jpeg"
    if mime not in allowed:
        return jsonify({"error": "Unsupported image type"}), 400

    image_data = base64.standard_b64encode(file.read()).decode("utf-8")
    profile = get_profile()
    try:
        result = ai_service.analyze_meal_image(
            image_data=image_data,
            mime_type=mime,
            profile={"goal": profile.goal if profile else "maintain",
                     "dietary_preference": profile.dietary_preference if profile else "omnivore"}
        )
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/weekly-report")
def weekly_report():
    today = date.today()
    start = today - timedelta(days=6)

    profile = get_profile()

    food_by_date = defaultdict(list)
    for log in get_food_logs_range(start, today):
        food_by_date[str(log.date)].append({"quantity": 100, "nutrition": log.nutrition})

    water_by_date = defaultdict(int)
    for wl in get_water_logs_range(start, today):
        water_by_date[str(wl.date)] += wl.amount_ml

    week_data = []
    cursor = start
    while cursor <= today:
        d = str(cursor)
        food_data = food_by_date.get(d, [])
        totals = calculate_nutrition_totals(food_data) if food_data else {}
        week_data.append({
            "date": cursor.strftime("%A %b %d"),
            "calories": totals.get("calories", 0),
            "protein": totals.get("protein", 0),
            "water_ml": water_by_date.get(d, 0)
        })
        cursor += timedelta(days=1)

    try:
        report = ai_service.generate_weekly_report(
            week_data=week_data,
            profile={"name": profile.name if profile else "User",
                     "goal": profile.goal if profile else "maintain",
                     "dietary_preference": profile.dietary_preference if profile else "omnivore"}
        )
        return jsonify({"report": report})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/grocery/generate", methods=["POST"])
def generate_grocery():
    data = _body()
    preferences = data.get("preferences", "")
    profile = get_profile()

    today = date.today()
    start = today - timedelta(days=6)
    all_deficiencies = {"vitamins": {}, "minerals": {}}

    food_by_date = defaultdict(list)
    for log in get_food_logs_range(start, today):
        food_by_date[str(log.date)].append({"quantity": 100, "nutrition": log.nutrition})

    rda = get_effective_rda(profile)
    for food_data in food_by_date.values():
        totals = calculate_nutrition_totals(food_data)
        defics = calculate_deficiencies(totals, rda)
        for k, v in defics.get("vitamins", {}).items():
            all_deficiencies["vitamins"][k] = all_deficiencies["vitamins"].get(k, 0) + v
        for k, v in defics.get("minerals", {}).items():
            all_deficiencies["minerals"][k] = all_deficiencies["minerals"].get(k, 0) + v

    try:
        result = ai_service.generate_grocery_list(
            profile={"goal": profile.goal if profile else "maintain",
                     "dietary_preference": profile.dietary_preference if profile else "omnivore",
                     "allergies": profile.allergies if profile else ""},
            week_deficiencies=all_deficiencies,
            preferences=preferences
        )
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/meal-plan/generate", methods=["POST"])
def generate_meal_plan():
    data = _body()
    days = _num(data, "days", 7, int, 1, 14)
    preferences = data.get("preferences", "")
    profile = get_profile()
    logs = get_today_logs()
    totals = calculate_nutrition_totals(logs_to_nutrition_list(logs))
    rda = get_effective_rda(profile)
    deficiencies = calculate_deficiencies(totals, rda)
    try:
        result = ai_service.generate_meal_plan(
            profile={"goal": profile.goal if profile else "maintain",
                     "dietary_preference": profile.dietary_preference if profile else "omnivore",
                     "allergies": profile.allergies if profile else ""},
            today_nutrition=totals,
            deficiencies=deficiencies,
            days=days,
            preferences=preferences
        )
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/meal-recipe", methods=["POST"])
def get_meal_recipe():
    data = _body()
    meal_name = str(data.get("name") or "").strip()
    meal_description = str(data.get("description") or "").strip()
    if not meal_name:
        return jsonify({"error": "Meal name required"}), 400
    profile = get_profile()
    dietary_preference = profile.dietary_preference if profile else "omnivore"
    try:
        result = ai_service.get_meal_recipe(meal_name, meal_description, dietary_preference)
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/dish/calculate", methods=["POST"])
def calculate_dish():
    data = _body()
    dish_name = str(data.get("dish_name") or "Custom Dish").strip()
    ingredients = data.get("ingredients", [])
    if not ingredients:
        return jsonify({"error": "No ingredients provided"}), 400
    try:
        result = ai_service.calculate_dish_nutrition(
            dish_name=dish_name,
            ingredients=ingredients,
            cooking_method=data.get("cooking_method", ""),
            servings=_num(data, "servings", 1, int, 1, 50)
        )
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/translate", methods=["POST"])
def translate_ingredient():
    data = _body()
    text = str(data.get("text") or "").strip()
    if not text:
        return jsonify({"error": "No text provided"}), 400
    try:
        result = ai_service.translate_ingredient(text)
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e), "english_name": text}), 500


@app.route("/api/recipes/from-ingredients", methods=["POST"])
def recipes_from_ingredients():
    data = _body()
    ingredients = data.get("ingredients", [])
    if isinstance(ingredients, str):
        ingredients = [i.strip() for i in ingredients.split(",") if i.strip()]
    if not ingredients:
        return jsonify({"error": "No ingredients provided"}), 400
    try:
        result = ai_service.generate_from_ingredients(
            ingredients=ingredients,
            dietary_prefs=data.get("dietary_prefs", ""),
            cuisine_hint=data.get("cuisine_hint", "")
        )
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/recipes/variations", methods=["POST"])
def recipe_variations():
    data = _body()
    recipe_name = str(data.get("recipe_name") or "").strip()
    if not recipe_name:
        return jsonify({"error": "No recipe name provided"}), 400
    try:
        result = ai_service.generate_recipe_variations(
            recipe_name=recipe_name,
            base_ingredients=data.get("base_ingredients", ""),
            dietary_prefs=data.get("dietary_prefs", "")
        )
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/recipes/ayurvedic-check", methods=["POST"])
def ayurvedic_check():
    data = _body()
    ingredients = data.get("ingredients", [])
    if isinstance(ingredients, str):
        ingredients = [i.strip() for i in ingredients.split(",") if i.strip()]
    if not ingredients:
        return jsonify({"error": "No ingredients provided"}), 400
    try:
        result = ai_service.check_ayurvedic_compatibility(
            ingredients=ingredients,
            dosha=data.get("dosha", "")
        )
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/recipes/dosha", methods=["POST"])
def dosha_recipes():
    data = _body()
    dosha = str(data.get("dosha") or "").strip()
    if dosha not in ("vata", "pitta", "kapha", "tridoshic"):
        return jsonify({"error": "Invalid dosha. Use: vata, pitta, kapha, tridoshic"}), 400
    try:
        result = ai_service.get_dosha_recipes(
            dosha=dosha,
            dietary_pref=data.get("dietary_pref", ""),
            season=data.get("season", "")
        )
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ─────────────────────────────────────────────────────────────────────────────
#  API — MINDFULNESS
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/mindfulness/log", methods=["POST"])
def log_mindfulness():
    data = _body()
    log_id = add_mindfulness_log(
        date_val=_date(data),
        activity_type=str(data.get("activity_type") or "meditation")[:50],
        duration_minutes=_num(data, "duration_minutes", 0, int, 0, 1440),
        notes=str(data.get("notes") or ""),
        mood_before=_num(data, "mood_before", 5, int, 1, 10),
        mood_after=_num(data, "mood_after", 5, int, 1, 10),
    )
    return jsonify({"success": True, "id": log_id})


@app.route("/api/mindfulness/log/<log_id>", methods=["DELETE"])
def delete_mindfulness_log_route(log_id):
    delete_mindfulness_log(log_id)
    return jsonify({"success": True})


# ─────────────────────────────────────────────────────────────────────────────
#  API — PROFILE
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/profile", methods=["GET", "POST"])
def profile_api():
    profile = get_profile()
    if request.method == "GET":
        if not profile:
            return jsonify({"error": "Profile not found"}), 404
        return jsonify({
            "name": profile.name, "age": profile.age, "gender": profile.gender,
            "weight_kg": profile.weight_kg, "height_cm": profile.height_cm,
            "activity_level": profile.activity_level, "goal": profile.goal,
            "dietary_preference": profile.dietary_preference, "allergies": profile.allergies,
            "custom_calories": profile.custom_calories, "custom_protein": profile.custom_protein,
            "custom_carbs": profile.custom_carbs, "custom_fat": profile.custom_fat,
            "water_goal_ml": profile.water_goal_ml
        })
    data = _body()
    updates = {}
    for field in ["name", "gender", "activity_level", "goal", "dietary_preference", "allergies"]:
        if field in data:
            updates[field] = str(data[field] or "").strip()[:200]
    int_ranges = {"age": (1, 120), "custom_calories": (0, 10000), "custom_protein": (0, 1000),
                  "custom_carbs": (0, 2000), "custom_fat": (0, 1000), "water_goal_ml": (250, 10000)}
    for field, (lo, hi) in int_ranges.items():
        if field in data:
            updates[field] = _num(data, field, None, int, lo, hi)
    float_ranges = {"weight_kg": (20, 400), "height_cm": (50, 260)}
    for field, (lo, hi) in float_ranges.items():
        if field in data:
            updates[field] = _num(data, field, None, float, lo, hi)
    if "onboarding_complete" in data:
        updates["onboarding_complete"] = bool(data["onboarding_complete"])
    save_profile(updates)
    return jsonify({"success": True})


# ─────────────────────────────────────────────────────────────────────────────
#  API — EXPORT
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/export/csv")
def export_csv():
    days = _days_arg()
    today = date.today()
    start = today - timedelta(days=days - 1)
    logs = sorted(get_food_logs_range(start, today), key=lambda l: (l.date, l.created_at))

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Date", "Meal Type", "Food", "Quantity (g)",
                     "Calories", "Protein (g)", "Carbs (g)", "Fat (g)",
                     "Fiber (g)", "Sugar (g)"])
    for log in logs:
        n = log.nutrition
        writer.writerow([
            str(log.date), log.meal_type, log.food_name, log.quantity_g,
            round(n.get("calories", 0)), round(n.get("protein", 0), 1),
            round(n.get("carbs", 0), 1), round(n.get("fat", 0), 1),
            round(n.get("fiber", 0), 1), round(n.get("sugar", 0), 1)
        ])

    output.seek(0)
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=chefbuilder_food_log_{today}.csv"}
    )


# ─────────────────────────────────────────────────────────────────────────────
#  API — SAVED RECIPES
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/recipes/saved", methods=["GET", "POST"])
def saved_recipes_api():
    if request.method == "GET":
        recipes = get_saved_recipes()
        return jsonify([{
            "id": r.id, "name": r.name, "content": r.content,
            "source": r.source, "created_at": r.created_at.strftime("%b %d, %Y")
        } for r in recipes])
    data = _body()
    if not data.get("name") or not data.get("content"):
        return jsonify({"error": "name and content required"}), 400
    recipe_id = add_saved_recipe(
        name=data["name"].strip(),
        content=data["content"].strip(),
        source=data.get("source", "ai_coach"),
    )
    return jsonify({"success": True, "id": recipe_id})


@app.route("/api/recipes/saved/<recipe_id>", methods=["DELETE"])
def delete_saved_recipe_route(recipe_id):
    delete_saved_recipe(recipe_id)
    return jsonify({"success": True})


@app.route("/api/chat/clear", methods=["DELETE"])
def clear_chat():
    clear_chat_messages()
    return jsonify({"success": True})


@app.route("/api/pantry", methods=["GET"])
def pantry_list():
    items = get_pantry()
    return jsonify([{"id": i.id, "name": i.name, "quantity": i.quantity} for i in items])


@app.route("/api/pantry", methods=["POST"])
def pantry_add():
    data = _body()
    name = str(data.get("name") or "").strip()[:200]
    quantity = str(data.get("quantity") or "").strip()[:50]
    if not name:
        return jsonify({"error": "Name required"}), 400
    item_id = add_pantry_item(name, quantity)
    return jsonify({"id": item_id, "name": name, "quantity": quantity})


@app.route("/api/pantry/<item_id>", methods=["DELETE"])
def pantry_delete(item_id):
    delete_pantry_item(item_id)
    return jsonify({"ok": True})


@app.route("/api/pantry/clear", methods=["DELETE"])
def pantry_clear():
    clear_pantry()
    return jsonify({"ok": True})


# ─────────────────────────────────────────────────────────────────────────────
#  TEMPLATE FILTERS & CONTEXT
# ─────────────────────────────────────────────────────────────────────────────

@app.template_filter("pct_color")
def pct_color(pct):
    if pct >= 80:
        return "green"
    elif pct >= 40:
        return "amber"
    return "red"


@app.template_filter("fmt_num")
def fmt_num(val):
    if val is None:
        return "0"
    if isinstance(val, float):
        return f"{val:.1f}" if val < 100 else f"{val:.0f}"
    return str(val)


@app.context_processor
def inject_now():
    return {"now": datetime.now()}


if __name__ == "__main__":
    # Debug mode (with its interactive debugger) only when explicitly asked for,
    # and bound to localhost unless HOST is set.
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1",
            host=os.environ.get("HOST", "127.0.0.1"),
            port=int(os.environ.get("PORT", 5000)))
