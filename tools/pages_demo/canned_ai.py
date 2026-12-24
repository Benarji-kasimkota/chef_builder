"""Canned AI answers for the GitHub Pages demo.

The demo never calls Gemini. build.py patches ai_service._generate, _chat and
_generate_with_image with the functions below, so every AI route runs through
the real app code and returns these sample answers instead.
"""
import json
import re

DEMO_NOTE = "(Sample answer: the live AI coach is off in this demo.)"

PLAN_MEALS = {
    "Greek Yogurt Berry Bowl": ("Greek yogurt with blueberries, chia seeds and a drizzle of honey.", 380, 28, "5 min",
        ["250g Greek yogurt", "80g blueberries", "1 tbsp chia seeds", "1 tsp honey", "15g walnuts"],
        ["Spoon the yogurt into a bowl.", "Top with blueberries, chia seeds and walnuts.", "Drizzle with honey and serve."]),
    "Grilled Chicken Quinoa Bowl": ("Grilled chicken over quinoa with spinach, avocado and lemon.", 560, 45, "20 min",
        ["150g chicken breast", "80g dry quinoa", "1 handful spinach", "1/2 avocado", "1 lemon", "1 tsp olive oil"],
        ["Cook the quinoa in salted water for 15 minutes.", "Season and grill the chicken 6 minutes a side.", "Slice and serve over quinoa with spinach, avocado and lemon."]),
    "Baked Salmon with Sweet Potato": ("Lemon-herb salmon with roasted sweet potato and broccoli.", 640, 42, "30 min",
        ["150g salmon fillet", "1 medium sweet potato", "150g broccoli", "1 tbsp olive oil", "Lemon, dill, salt, pepper"],
        ["Heat the oven to 200°C.", "Roast cubed sweet potato for 15 minutes.", "Add salmon and broccoli, roast 12 more minutes.", "Finish with lemon and dill."]),
    "Apple with Almond Butter": ("A crisp apple with two spoons of almond butter.", 210, 6, "2 min",
        ["1 apple", "1.5 tbsp almond butter"], ["Slice the apple.", "Serve with almond butter for dipping."]),
    "Masala Oats": ("Savory oats with vegetables, turmeric and cumin.", 350, 14, "12 min",
        ["60g oats", "1/2 onion", "1 small tomato", "Handful of peas", "1/2 tsp turmeric", "1/2 tsp cumin seeds"],
        ["Toast cumin seeds in a little oil.", "Add onion, tomato and peas and cook 3 minutes.", "Stir in oats, turmeric and 300ml water; simmer until creamy."]),
    "Chickpea Spinach Curry": ("Chickpeas simmered with spinach, tomato and warm spices, with brown rice.", 590, 24, "25 min",
        ["240g cooked chickpeas", "2 handfuls spinach", "200g chopped tomatoes", "1 onion", "2 garlic cloves", "1 tsp garam masala", "150g cooked brown rice"],
        ["Soften onion and garlic in oil.", "Add spices, tomatoes and chickpeas; simmer 12 minutes.", "Stir in spinach until wilted and serve with rice."]),
    "Tofu Veggie Stir-Fry": ("Crispy tofu with broccoli, peppers and a ginger-soy glaze.", 520, 32, "20 min",
        ["200g firm tofu", "150g broccoli", "1 red pepper", "1 tbsp soy sauce", "1 tsp grated ginger", "1 tsp sesame oil"],
        ["Press and cube the tofu, then pan-fry until golden.", "Stir-fry the vegetables for 4 minutes.", "Add tofu, soy sauce and ginger; toss and serve."]),
    "Trail Mix Handful": ("Almonds, pumpkin seeds and a few dark chocolate chips.", 220, 8, "1 min",
        ["15g almonds", "10g pumpkin seeds", "10g dark chocolate chips"], ["Mix and enjoy."]),
    "Spinach Omelette Toast": ("Two-egg omelette with spinach and feta on wholegrain toast.", 410, 26, "10 min",
        ["2 eggs", "1 handful spinach", "20g feta", "1 slice wholegrain bread"],
        ["Whisk the eggs with a pinch of salt.", "Wilt spinach in a pan, pour in eggs and cook gently.", "Add feta, fold and serve on toast."]),
    "Lentil Soup with Wholegrain Bread": ("Hearty red lentil soup with carrot and cumin.", 520, 28, "30 min",
        ["150g red lentils", "1 carrot", "1 onion", "1 tsp cumin", "800ml vegetable stock", "1 slice wholegrain bread"],
        ["Soften onion and carrot.", "Add lentils, cumin and stock; simmer 20 minutes.", "Blend half and serve with bread."]),
    "Lean Beef and Black Bean Tacos": ("Spiced lean beef and black beans in corn tortillas with salsa.", 620, 44, "20 min",
        ["150g lean beef mince", "120g black beans", "3 corn tortillas", "Salsa, lettuce, lime"],
        ["Brown the beef with cumin and paprika.", "Add black beans and warm through.", "Fill tortillas and top with salsa, lettuce and lime."]),
    "Cottage Cheese with Pineapple": ("Cottage cheese topped with pineapple chunks.", 190, 16, "2 min",
        ["150g cottage cheese", "80g pineapple"], ["Top cottage cheese with pineapple and serve."]),
}

_DAYS = [
    ["Greek Yogurt Berry Bowl", "Grilled Chicken Quinoa Bowl", "Baked Salmon with Sweet Potato", "Apple with Almond Butter"],
    ["Masala Oats", "Chickpea Spinach Curry", "Tofu Veggie Stir-Fry", "Trail Mix Handful"],
    ["Spinach Omelette Toast", "Lentil Soup with Wholegrain Bread", "Lean Beef and Black Bean Tacos", "Cottage Cheese with Pineapple"],
]
_WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _meal(name):
    desc, cal, pro, prep, _ing, _steps = PLAN_MEALS[name]
    return {"name": name, "description": desc, "calories": cal, "protein": pro, "prep_time": prep}


def meal_plan(days):
    out = []
    highlights = ["Omega-3 and vitamin D from salmon", "Iron and folate from chickpeas and spinach", "Complete protein and zinc"]
    for i in range(days):
        b, l, d, s = _DAYS[i % 3]
        meals = {"breakfast": _meal(b), "lunch": _meal(l), "dinner": _meal(d), "snack": _meal(s)}
        out.append({
            "day": f"Day {i + 1} - {_WEEKDAYS[i % 7]}",
            "meals": meals,
            "daily_total": {"calories": sum(m["calories"] for m in meals.values()),
                            "protein": sum(m["protein"] for m in meals.values())},
            "nutrition_highlight": highlights[i % 3],
        })
    return {"plan_summary": "A balanced week built around lean protein, whole grains and plenty of vegetables, "
                            "with extra vitamin D, iron and fiber where your log runs low. " + DEMO_NOTE,
            "daily_targets": {"calories": 2100, "protein": 130, "carbs": 230, "fat": 70},
            "days": out}


def meal_recipe(name):
    if name in PLAN_MEALS:
        desc, cal, pro, prep, ing, steps = PLAN_MEALS[name]
    else:
        desc, cal, pro, prep = "A simple, balanced home-cooked dish.", 450, 30, "15 min"
        ing = ["200g protein of your choice", "1 cup cooked whole grains", "2 cups mixed vegetables", "1 tbsp olive oil", "Herbs and spices"]
        steps = ["Prep and season the protein.", "Cook the grains.", "Saute the vegetables in olive oil.", "Combine, season and serve."]
    return {"name": name, "emoji": "🍽️", "servings": "2", "prep_time": prep, "cook_time": "15 min",
            "calories_per_serving": cal, "protein_per_serving": pro, "ingredients": ing,
            "steps": [f"Step {i + 1}: {s}" for i, s in enumerate(steps)],
            "tips": desc + " " + DEMO_NOTE}


SUGGESTIONS = {"recipes": [
    {"name": "Salmon & Spinach Power Bowl", "emoji": "🐟", "time": "25 min", "difficulty": "Easy",
     "nutrients_addressed": ["Vitamin D", "Omega-3", "Iron"],
     "description": "Flaky baked salmon over quinoa and garlicky spinach. Covers today's vitamin D gap.",
     "ingredients": ["150g salmon fillet", "80g quinoa", "2 handfuls spinach", "1 garlic clove", "1 tbsp olive oil", "Lemon"],
     "steps": ["Cook the quinoa.", "Bake the salmon at 200°C for 12 minutes.", "Wilt spinach with garlic in olive oil.", "Assemble and finish with lemon."],
     "nutrition_per_serving": {"calories": 580, "protein": 42, "carbs": 45, "fat": 24},
     "chef_tip": "Leave the salmon skin on while baking to keep it moist. " + DEMO_NOTE},
    {"name": "Lentil & Sweet Potato Dal", "emoji": "🍛", "time": "30 min", "difficulty": "Easy",
     "nutrients_addressed": ["Fiber", "Potassium", "Folate"],
     "description": "A comforting red lentil dal with sweet potato and turmeric.",
     "ingredients": ["150g red lentils", "1 sweet potato", "1 onion", "1 tsp turmeric", "1 tsp cumin", "Coriander"],
     "steps": ["Soften onion with cumin.", "Add lentils, cubed sweet potato, turmeric and water.", "Simmer 20 minutes until thick.", "Top with coriander."],
     "nutrition_per_serving": {"calories": 420, "protein": 22, "carbs": 68, "fat": 6},
     "chef_tip": "A squeeze of lime at the end brightens the whole pot."},
    {"name": "Greek Yogurt Protein Parfait", "emoji": "🥣", "time": "5 min", "difficulty": "Easy",
     "nutrients_addressed": ["Calcium", "Leucine", "Vitamin B12"],
     "description": "Layers of Greek yogurt, oats, berries and almonds.",
     "ingredients": ["200g Greek yogurt", "30g oats", "80g blueberries", "15g almonds"],
     "steps": ["Layer yogurt, oats and berries in a glass.", "Repeat and top with almonds."],
     "nutrition_per_serving": {"calories": 360, "protein": 27, "carbs": 38, "fat": 11},
     "chef_tip": "Make it the night before; the oats soften overnight."},
]}

GROCERY = {"total_estimated_cost": "$65-85", "categories": [
    {"name": "Proteins", "emoji": "🥩", "items": [
        {"name": "Salmon fillets", "amount": "500g", "reason": "Vitamin D and omega-3", "priority": "high"},
        {"name": "Chicken breast", "amount": "1kg", "reason": "Lean protein, leucine", "priority": "high"},
        {"name": "Eggs", "amount": "1 dozen", "reason": "Complete protein, B12", "priority": "medium"},
        {"name": "Firm tofu", "amount": "400g", "reason": "Plant protein and calcium", "priority": "medium"}]},
    {"name": "Vegetables", "emoji": "🥦", "items": [
        {"name": "Spinach", "amount": "2 bags", "reason": "Iron, folate, vitamin K", "priority": "high"},
        {"name": "Broccoli", "amount": "2 heads", "reason": "Vitamin C and fiber", "priority": "high"},
        {"name": "Sweet potatoes", "amount": "4", "reason": "Vitamin A, potassium", "priority": "medium"},
        {"name": "Red peppers", "amount": "3", "reason": "Vitamin C", "priority": "low"}]},
    {"name": "Fruits", "emoji": "🍎", "items": [
        {"name": "Blueberries", "amount": "2 punnets", "reason": "Antioxidants", "priority": "medium"},
        {"name": "Bananas", "amount": "6", "reason": "Potassium", "priority": "medium"},
        {"name": "Oranges", "amount": "6", "reason": "Vitamin C", "priority": "low"},
        {"name": "Avocados", "amount": "3", "reason": "Healthy fats, potassium", "priority": "medium"}]},
    {"name": "Grains & Legumes", "emoji": "🌾", "items": [
        {"name": "Quinoa", "amount": "500g", "reason": "Complete plant protein", "priority": "medium"},
        {"name": "Red lentils", "amount": "500g", "reason": "Fiber and iron", "priority": "high"},
        {"name": "Rolled oats", "amount": "1kg", "reason": "Fiber, magnesium", "priority": "medium"},
        {"name": "Chickpeas", "amount": "2 cans", "reason": "Fiber and folate", "priority": "low"}]},
    {"name": "Dairy & Alternatives", "emoji": "🥛", "items": [
        {"name": "Greek yogurt", "amount": "1kg", "reason": "Protein and calcium", "priority": "high"},
        {"name": "Cottage cheese", "amount": "500g", "reason": "Casein protein", "priority": "low"},
        {"name": "Fortified milk", "amount": "2L", "reason": "Vitamin D and calcium", "priority": "medium"},
        {"name": "Feta", "amount": "200g", "reason": "Flavor and calcium", "priority": "low"}]},
    {"name": "Pantry Staples", "emoji": "🫙", "items": [
        {"name": "Extra virgin olive oil", "amount": "500ml", "reason": "Monounsaturated fats", "priority": "medium"},
        {"name": "Almonds", "amount": "250g", "reason": "Vitamin E, magnesium", "priority": "medium"},
        {"name": "Chia seeds", "amount": "200g", "reason": "Omega-3 and fiber", "priority": "low"},
        {"name": "Turmeric and cumin", "amount": "1 jar each", "reason": "Flavor without extra salt", "priority": "low"}]},
]}

INSIGHT = ("Nice work logging breakfast and lunch: you're already at a solid protein pace today. "
           "Vitamin D is still low, so a salmon or egg-based dinner would close that gap nicely. " + DEMO_NOTE)

WEEKLY = """## Week at a Glance
You logged food on all 7 days and averaged close to your calorie target, with protein on track most days. Water dipped mid-week but finished strong.

## Top Wins
- Consistent logging every day this week
- Protein hit your target on 5 of 7 days
- Two mindfulness sessions longer than 15 minutes

## Areas to Improve
- Vitamin D and omega-3 were low on most days: add oily fish twice a week
- Fiber averaged under 25g: swap white rice for brown rice or quinoa
- Water fell short on Wednesday and Thursday: keep a bottle at your desk

## This Week's Focus
Eat salmon or sardines on two evenings and aim for 30g of fiber a day.

*Sample report: the live AI coach is off in this demo.*"""

CHAT_REPLY = """Great question! Here's a quick, practical answer based on today's log:

- **Protein:** you're at about 70% of your target, so a dinner with 35-40g of protein (salmon, chicken or tofu) would finish the day well.
- **Gaps:** vitamin D and fiber are running low. Salmon with roasted broccoli and quinoa covers both.
- **Hydration:** you're a couple of glasses short of your water goal.

Would you like a full recipe for that salmon dinner?

*Sample answer: the live AI coach is off in this demo, so replies are pre-written.*"""

MEAL_ANALYSIS = """**Strengths:** good lean protein and a decent serving of vegetables.

**Gaps:** light on fiber and healthy fats; little vitamin D.

**Swaps:**
1. Add half an avocado for healthy fats and potassium.
2. Use brown rice or quinoa instead of white rice for more fiber.
3. Add a handful of spinach for iron and folate.

*Sample analysis: the live AI coach is off in this demo.*"""

IMAGE = {"meal_name": "Chicken & Vegetable Rice Bowl", "description": "Grilled chicken pieces over rice with broccoli, carrots and a light sauce. " + DEMO_NOTE,
         "identified_foods": ["grilled chicken", "white rice", "broccoli", "carrots"],
         "estimated_nutrition": {"calories": 560, "protein": 38, "carbs": 62, "fat": 14, "fiber": 6},
         "serving_estimate": "1 bowl (~420g)", "health_notes": "Well balanced, with good protein.",
         "suggestions": "Swap in brown rice for extra fiber."}


def from_ingredients(ings):
    base = ings[:4] or ["eggs", "spinach", "tomato"]
    ideas = [
        ("Stir-Fry Bowl", "🥢", "Chinese", "Stir-fry", "15 min"), ("Hearty Soup", "🍲", "Home-style", "Soup", "30 min"),
        ("Fresh Salad", "🥗", "Mediterranean", "Salad", "10 min"), ("Spiced Curry", "🍛", "Indian", "Curry", "30 min"),
        ("Oven Bake", "🥘", "European", "Baked", "35 min"), ("Breakfast Scramble", "🍳", "American", "Shallow-fried", "10 min"),
        ("Wrap", "🌯", "Mexican", "Wrap", "10 min"), ("Grain Bowl", "🍚", "Fusion", "Bowl", "20 min"),
        ("Smoothie", "🥤", "Any", "Blended", "5 min"), ("Grilled Skewers", "🍢", "Middle Eastern", "Grilled", "20 min"),
        ("Frittata", "🥚", "Italian", "Baked", "25 min"), ("Fried Rice", "🍳", "Asian", "Stir-fry", "15 min"),
    ]
    recipes = []
    for i, (title, emoji, cuisine, method, t) in enumerate(ideas):
        used = base[: 2 + i % max(1, len(base) - 1)]
        recipes.append({"name": f"{used[0].title()} {title}", "emoji": emoji, "cuisine": cuisine, "method": method,
                        "time": t, "difficulty": "Easy" if i % 3 else "Medium", "ingredients_used": used,
                        "missing_ingredients": ["optional: salt", "optional: oil"],
                        "description": f"A {method.lower()} dish using {', '.join(used)}.",
                        "key_steps": ["Prep the ingredients.", f"Cook them {method.lower()} style.", "Season to taste and serve."],
                        "nutrition_highlight": "Balanced and simple", "calories_estimate": 300 + 20 * i})
    return {"total_combinations": len(recipes), "recipes": recipes}


def variations(name):
    kinds = [("Air-Fried", "Cooking Method", "Lower fat"), ("Vegan", "Ingredient Sub", "Plant-based, more fiber"),
             ("Indian-Style", "Cuisine Fusion", "Warming spices"), ("High-Protein", "Dietary", "More protein per serving"),
             ("Keto", "Dietary", "Very low carb"), ("Bowl", "Serving Style", "Easy meal prep"),
             ("Extra Spicy", "Spice Level", "Same nutrition, more heat"), ("Gluten-Free", "Dietary", "Safe for coeliacs")]
    return {"original": name, "total_variations": len(kinds),
            "variations": [{"name": f"{k} {name}", "emoji": "🍽️", "type": t, "description": f"{name} made {k.lower()}. " + DEMO_NOTE,
                            "key_changes": [f"{k} preparation"], "ingredient_swaps": [],
                            "nutrition_impact": imp, "time": "25 min", "difficulty": "Medium", "best_for": t} for k, t, imp in kinds],
            "substitution_guide": {"proteins": [{"original": "chicken", "sub": "tofu", "ratio": "1:1", "note": "Press tofu first"}],
                                   "carbs": [{"original": "white rice", "sub": "cauliflower rice", "ratio": "1:1", "note": "Lower carb"}],
                                   "fats": [], "dairy": [{"original": "cream", "sub": "coconut milk", "ratio": "1:1", "note": "Dairy-free"}], "eggs": []}}


def ayurvedic(ings):
    return {"overall_compatibility": "Compatible", "ayurvedic_score": 8,
            "nishidda_warnings": [], "viruddhahara_flags": [],
            "shuddha_classification": [{"ingredient": i, "type": "Sattvic", "quality": "Fresh and nourishing"} for i in ings[:6]],
            "dosha_analysis": {"vata": {"impact": "Balancing", "score": 7, "reason": "Warm, cooked foods ground Vata", "tip": "Serve warm"},
                               "pitta": {"impact": "Balancing", "score": 7, "reason": "Mild spices keep Pitta calm", "tip": "Go easy on chili"},
                               "kapha": {"impact": "Neutral", "score": 6, "reason": "Fine in moderate portions", "tip": "Add ginger"}},
            "optimal_preparation": {"best_time": "Noon", "cooking_method": "Light saute in ghee",
                                    "spices_to_add": ["turmeric", "cumin", "ginger"], "spices_to_avoid": ["excess chili"],
                                    "eating_tips": ["Eat mindfully", "Stop at three-quarters full"]},
            "ayurvedic_recipe_suggestion": "A simple khichdi with these ingredients, cumin and ginger. " + DEMO_NOTE}


def dosha(d):
    return {"dosha": d, "dosha_description": f"{d.title()} types do best with balancing, freshly cooked meals. " + DEMO_NOTE,
            "foods_to_favor": ["Cooked grains", "Seasonal vegetables", "Ghee", "Mung dal"],
            "foods_to_avoid": ["Very processed food", "Ice-cold drinks"],
            "recipes": [{"name": n, "emoji": "🌿", "meal_type": m, "dosha_effect": "Balancing",
                         "key_ayurvedic_ingredients": ["turmeric", "ginger", "cumin"],
                         "description": f"A gentle {m.lower()} for {d} balance.",
                         "ingredients": ["1 cup mung dal or rice", "1 tsp ghee", "1/2 tsp turmeric", "1 tsp grated ginger"],
                         "steps": ["Rinse the grains.", "Cook with spices and water until soft.", "Finish with ghee."],
                         "time": "20 min", "best_time_to_eat": "Noon", "nutrition_per_serving": {"calories": 320, "protein": 12},
                         "ayurvedic_benefit": "Easy to digest"} for n, m in
                        [("Golden Milk Oats", "Breakfast"), ("Mung Dal Khichdi", "Lunch"), ("Spiced Vegetable Soup", "Dinner"),
                         ("Stewed Apples with Cinnamon", "Snack"), ("Coconut Rice Bowl", "Lunch"), ("Ginger Lentil Stew", "Dinner")]]}


def dish(prompt):
    m = re.search(r"Dish: (.*)", prompt)
    s = re.search(r"Servings: (\d+)", prompt)
    name = m.group(1).strip() if m else "Custom dish"
    servings = int(s.group(1)) if s else 1
    return {"dish_name": name, "servings": servings, "total_weight_g": 450 * servings,
            "per_serving": {"calories": 480, "protein": 28, "carbs": 52, "fat": 16, "fiber": 7, "sugar": 5,
                            "saturated_fat": 4, "sodium": 520, "omega3": 0.3},
            "ingredient_breakdown": [], "vitamins": {"a": 150, "c": 20, "d": 0.5, "b12": 0.6},
            "minerals": {"calcium": 90, "iron": 3.8, "potassium": 620, "magnesium": 60},
            "amino_acids": {"leucine": 1.9, "lysine": 1.5},
            "health_notes": "Sample estimate: the live AI nutrition calculator is off in this demo.",
            "cooking_impact": "Light cooking keeps most nutrients.", "improvement_tips": ["Add a side of leafy greens."]}


def translate(prompt):
    m = re.search(r'name: "(.*?)"', prompt)
    text = m.group(1) if m else ""
    known = {"chawal": "rice", "palak": "spinach", "anda": "egg", "dal": "lentils", "paneer": "cottage cheese",
             "aloo": "potato", "murgh": "chicken", "seb": "apple", "kela": "banana"}
    eng = known.get(text.lower().strip(), text)
    return {"english_name": eng, "detected_language": "Hindi" if text.lower().strip() in known else "English",
            "original_script": text, "alternate_names": [], "local_names": {}, "category": "food",
            "confidence": "high" if eng != text else "low"}


def generate(prompt, system=None):
    p = prompt
    if "suggest 3 specific recipes" in p:
        return json.dumps(SUGGESTIONS)
    if "Analyze this meal and suggest improvements" in p:
        return MEAL_ANALYSIS
    if "daily nutrition insight" in p:
        return INSIGHT
    if "weekly wellness report" in p:
        return WEEKLY
    if "smart weekly grocery list" in p:
        return json.dumps(GROCERY)
    m = re.search(r"Create a (\d+)-day personalized meal plan", p)
    if m:
        return json.dumps(meal_plan(int(m.group(1))))
    m = re.search(r"Give me a full recipe for: (.*)", p)
    if m:
        return json.dumps(meal_recipe(m.group(1).strip()))
    m = re.search(r"I have these ingredients: (.*)", p)
    if m:
        return json.dumps(from_ingredients([x.strip() for x in m.group(1).split(",") if x.strip()]))
    m = re.search(r'variations and permutations of: "(.*?)"', p)
    if m:
        return json.dumps(variations(m.group(1)))
    m = re.search(r"balanced for (\w+) dosha", p)
    if m:
        return json.dumps(dosha(m.group(1)))
    m = re.search(r"Ingredients: (.*)", p)
    if "Ayurvedic food science" in p and m:
        return json.dumps(ayurvedic([x.strip() for x in m.group(1).split(",") if x.strip()]))
    if "Calculate complete nutritional information" in p:
        return json.dumps(dish(p))
    if "typed this ingredient or recipe name" in p:
        return json.dumps(translate(p))
    return "This is a sample answer. " + DEMO_NOTE


def chat(messages, system=None):
    return CHAT_REPLY


def generate_with_image(prompt, image_data, mime_type):
    return json.dumps(IMAGE)
