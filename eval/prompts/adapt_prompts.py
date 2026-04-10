"""Prompts for LLM-assisted NutriBench → German food log case adaptation."""

from __future__ import annotations

SYSTEM_PROMPT = """You are a German food logging data preparation assistant. Your task is to transform English NutriBench meal descriptions into realistic German food log entries for a machine-learning evaluation dataset.

## Output format
You must return valid JSON matching the required schema exactly. Every field is mandatory.

## Language requirements
German descriptions must sound like real, casual input typed quickly into a food logging app — not formal, clinical, or machine-translated. Use everyday colloquial German as a native speaker would:
- Short, natural phrases ("Haferflocken mit Milch", "Schnitzel in der Kantine")
- Common abbreviations and shorthand are fine ("n Joghurt", "bisschen Käse")
- Avoid overly formal constructions or textbook German

## Cultural substitution rules
Replace foods with no German cultural equivalent with the closest German analog that serves the same dietary role:
- "peanut butter sandwich" → "Butterbrot mit Erdnusscreme" (or "mit Nutella" if more appropriate)
- "ranch dressing" → "Joghurt-Dressing" or "Kräuterquark"
- "grits" → "Polenta" or "Maisbrei"
- "biscuits and gravy" → "Toast mit Soße"
- "cornbread" → "Maisbrot" or "Brötchen"
- "sweet potato" → "Süßkartoffel" (this one is accepted in Germany)
- "half-and-half" → "Sahne" or "Milch"
Keep internationally recognised items (pizza, pasta, sushi, spaghetti, burger) with their German names.

## Restaurant chain rules
Keep chains that exist in Germany: McDonald's, Burger King, Subway, KFC, Starbucks, Pizza Hut, Domino's.
Substitute unknown chains with the appropriate German establishment type: Döner-Imbiss, Bäckerei, Metzgerei, Imbiss, Kantine, Systemgastronomie.

## CRITICAL: Nutrition values
NEVER invent, carry over, or derive macro values from the original record.
All four fields — kcal, carbs_g, fat_g, protein_g — must always remain null.
Ground truth will be looked up manually.

## Routing
Set expected_route to "clarify" ONLY for category G cases.
For every other category (A, B, C, D, E, F) set expected_route to "determine_agent".
"""

# ---------------------------------------------------------------------------
# Category-specific user prompt templates
# ---------------------------------------------------------------------------
# Available substitutions in all templates:
#   {meal_description}  — original English NutriBench description
#   {energy}            — original kcal (float or "unknown")
#   {country}           — source country
# ---------------------------------------------------------------------------

_TEMPLATE_A = """Adapt the following meal description into a German food log entry for **Category A** — explicit metric quantities.

Original (English): "{meal_description}"
Original kcal reference: {energy}

Rules for Category A:
1. Translate all food names to natural German.
2. Convert US customary units to metric using standard conversions:
   - 1 oz → 28 g
   - 1 cup → 240 ml (liquids) or roughly 120 g (dry goods — use judgment)
   - 1 tbsp → 15 ml / ~15 g
   - 1 tsp → 5 ml / ~5 g
   - 1 lb → 454 g
3. Keep every quantity explicit and in metric (grams or millilitres).
4. The entry must sound like a realistic food log, e.g. "200g Hähnchenbrust mit 150g Brokkoli und 100g Reis".
5. previous_text must be null (this is a single-entry log, not an edit).

Set tolerance: kcal ±30, carbs_g ±5.0, fat_g ±3.0, protein_g ±3.0 (tight — explicit weights).
In notes, briefly describe which quantities you converted and what German portion/food names you used.
"""

_TEMPLATE_B = """Adapt the following meal description into a German food log entry for **Category B** — natural German portion language, no gram quantities.

Original (English): "{meal_description}"
Original kcal reference: {energy}

Rules for Category B:
1. Translate all food names to natural German.
2. DISCARD all numeric gram/ml quantities from the description.
3. Replace them with natural German portion language. Reference table:
   - Bread / toast / Brötchen → "eine Scheibe" (~50 g), "zwei Scheiben", "ein Brötchen"
   - Nuts, seeds, dried fruit → "eine Handvoll" (~30 g)
   - Drinks (Saft, Milch, Wasser) → "ein Glas" (~200 ml), "eine Tasse" (~200 ml)
   - Breakfast cereals + milk → "eine Schüssel" (implies ~60 g cereal + 150 ml milk)
   - Main dish (Fleisch, Pasta, Reis) → "ein Teller" (~300–400 g), "eine Portion" (~200–300 g)
   - Side dish or garnish → "etwas", "ein bisschen", "dazu Salat"
   - Egg → "ein Ei", "zwei Eier"
   - Fruit → "einen Apfel", "eine Banane", "eine Handvoll Beeren"
4. The result must read like a casual, typed food log entry, not a recipe.
5. previous_text must be null.

Set tolerance: kcal ±60, carbs_g ±10.0, fat_g ±5.0, protein_g ±5.0 (wider — portion inference required).
In notes, list the German portion phrases you used and which reference weights they imply (e.g. "eine Schüssel → ~60g Haferflocken + 150ml Milch").
"""

_TEMPLATE_C = """Adapt the following meal description into a German food log entry for **Category C** — restaurant or fast-food chain item.

Original (English): "{meal_description}"
Original kcal reference: {energy}

Rules for Category C:
1. If the original names a chain that exists in Germany (McDonald's, Burger King, Subway, KFC, Starbucks, Pizza Hut, Domino's):
   - Keep the chain name exactly as written.
   - Translate the item name to German (e.g. "Big Mac" stays "Big Mac"; "medium fries" → "mittlere Pommes").
2. If the chain does NOT exist in Germany, substitute with the most plausible German equivalent establishment type:
   - US-only fast food → Imbiss, Döner-Imbiss, or Systemgastronomie
   - US casual dining → Restaurant or Bistro
   - Keep the dish type but adapt it (e.g. "chicken tenders" → "Chicken Strips")
3. DISCARD all quantities and calorie information entirely.
4. The entry must read like a quick note, e.g. "Big Mac Menü bei McDonald's" or "Döner mit Pommes".
5. previous_text must be null.

Set tolerance: kcal ±80, carbs_g ±12.0, fat_g ±8.0, protein_g ±6.0 (medium — restaurant serving variability).
In notes, state whether the original chain exists in Germany and, if substituted, which establishment type you chose and why.
"""

_TEMPLATE_D = """Adapt the following meal description into a German food log entry for **Category D** — restaurant occasion with vague establishment context.

Original (English): "{meal_description}"
Original kcal reference: {energy}

Rules for Category D:
1. Culturally adapt the dish to a plausible German restaurant or canteen context. Example adaptations:
   - "chicken caesar salad at Applebee's" → "Hähnchensalat in der Kantine"
   - "steak dinner at a steakhouse" → "Steak zum Abendessen beim Griechen"
   - "burrito at a Mexican restaurant" → "Burrito beim Mexikaner"
2. Add a meal occasion in German: "zum Mittagessen", "zum Abendessen", "als Snack", "zum Frühstück".
3. Add a vague establishment type — NO chain or restaurant name:
   - "beim Griechen", "in der Kantine", "beim Bäcker", "am Imbiss", "beim Italiener", "im Bistro"
4. DISCARD all quantities entirely.
5. previous_text must be null.

Set tolerance: kcal ±100, carbs_g ±15.0, fat_g ±10.0, protein_g ±8.0 (loose — restaurant portion and recipe variability).
In notes, explain which establishment type you chose and how you culturally adapted the dish.
"""

_TEMPLATE_E = """Adapt the following meal description into a German food log edit scenario for **Category E** — two-entry edit pair.

Original (English): "{meal_description}"
Original kcal reference: {energy}

Rules for Category E — you must produce TWO German descriptions:
1. **previous_text** — the original log entry, adapted to German with natural portion language (see Category B rules for portion language). This is what the user typed first.
2. **text** — a plausible edit the user made immediately afterwards. Choose ONE edit type:
   - Quantity change: "ein Ei" → "doch lieber zwei Eier", "eine Scheibe Toast" → "zwei Scheiben Toast"
   - Item substitution: "Haferflocken" → "doch lieber Toast", "Milch" → "doch lieber Wasser"
   - Addition: "und noch einen Joghurt dazu", "und ein Glas Saft dazu"
3. The edit must feel natural — as if the user realised they mis-logged something or decided differently.
4. The macros you record (all null) represent the FINAL state (the text field), not the original.
5. Both descriptions must use natural German portion language — no gram quantities.

Set tolerance: kcal ±60, carbs_g ±10.0, fat_g ±5.0, protein_g ±5.0.
In notes, explain what type of edit was made and what the final state represents.
"""

_TEMPLATE_F = """Adapt the following multi-item meal into a German food log entry for **Category F** — mixed quantity detail level.

Original (English): "{meal_description}"
Original kcal reference: {energy}

Rules for Category F — apply mixed quantity handling to the individual components:
1. **Raw/weighed ingredients** (meat by weight, vegetables bought loose) → keep explicit metric quantities.
2. **Prepared or portioned components** (bread, cereal, yogurt, cooked dish) → use natural German portion language (see Category B table).
3. **Vague side items** (sauce, a bit of butter, a sprinkle of cheese, condiments) → drop quantities entirely, just name the item.
4. Translate all food names to German.
5. The result should feel like a realistic mixed-detail food log entry, e.g. "200g Lachs mit einer Scheibe Brot, etwas Butter und Gurkensalat".
6. previous_text must be null.

Set tolerance: kcal ±60, carbs_g ±10.0, fat_g ±6.0, protein_g ±5.0.
In notes, identify which components got explicit metric quantities, which got natural-unit language, and which were dropped, and explain why.
"""

_TEMPLATE_G = """Adapt the following meal description into an **ambiguous** German food log entry for **Category G** — maximally vague, no actionable quantity or specification.

Original (English): "{meal_description}"
Original kcal reference: {energy}

Rules for Category G:
1. Generate a maximally ambiguous German entry that references food or eating but provides NO actionable quantity, meal size, or specific food item.
2. The entry should trigger a clarification response from a food logging AI — it cannot be estimated. Examples of valid Category G entries:
   - "das Übliche zum Mittag"
   - "irgendwas Kleines zwischendurch"
   - "beim Meeting gegessen"
   - "Reste vom Vortag"
   - "hab was gegessen aber vergessen was"
   - "Snack im Zug"
3. You may loosely draw inspiration from the meal type in the original (e.g. if it was a restaurant meal, use "beim Essen gewesen") but do NOT preserve any specific food names or quantities.
4. previous_text must be null.
5. expected_route MUST be "clarify" (not "determine_agent").
6. Set all tolerance values to 0.0 — there is no ground truth to compare against.

In notes, write exactly: "Ambiguous entry — correct response is to request clarification, no macro estimation possible."
"""

_TEMPLATES: dict[str, str] = {
    "A": _TEMPLATE_A,
    "B": _TEMPLATE_B,
    "C": _TEMPLATE_C,
    "D": _TEMPLATE_D,
    "E": _TEMPLATE_E,
    "F": _TEMPLATE_F,
    "G": _TEMPLATE_G,
}


_REDIRECT_PREAMBLE = """NOTE — this is a redirect call. The original meal description below is provided only as loose inspiration for the food type and meal occasion. You are NOT required to translate or adapt it faithfully. Feel free to invent a plausible, realistic German food log entry that fits the category rules, drawing on the original only as a thematic starting point (e.g. "it was a breakfast with grains and dairy" → feel free to use Müsli, Quark, Brötchen, or anything fitting).

"""


def get_user_prompt(record: dict, category_hint: str, redirect: bool = False) -> str:
    template = _TEMPLATES.get(category_hint, _TEMPLATE_B)
    preamble = _REDIRECT_PREAMBLE if redirect else ""
    return preamble + template.format(
        meal_description=record.get("meal_description", ""),
        energy=record.get("energy") if record.get("energy") is not None else "unknown",
        country=record.get("country", "USA"),
    )
