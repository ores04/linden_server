"""
Prompt builders for the calorie processing pipeline.

Each function returns a `list[dict]` (OpenAI-style message list) ready to pass
to the OpenRouterClient. Keeping all prompt text here makes iteration fast
without touching service logic.

Pass `lang="en"` to any builder to switch to English prompts. Default is German.
"""

_INFER_SYSTEM: dict[str, str] = {
    "de": (
        "Du bist ein Ernährungsassistent. Deine Aufgabe ist es festzustellen, ob die "
        "Kalorienzahl einer Mahlzeit mathematisch aus einer Bearbeitung abgeleitet werden kann, "
        "ohne externes Ernährungswissen — z. B. wenn die Grammzahl verdoppelt wurde, "
        "verdoppeln sich die Kalorien.\n"
        "Antworte NUR mit gültigem JSON nach diesem Schema:\n"
        '{"can_infer": boolean, "calories": integer|null, "protein": number|null, "fat": number|null, "carbs": number|null, "reasoning": string}\n'
        "- can_infer: true nur wenn der Zusammenhang klar und eindeutig ist "
        "(z. B. 'verdoppelt', 'halb so viel', '+50 g desselben Lebensmittels')\n"
        "- calories/protein/fat/carbs: berechnete Werte wenn can_infer true ist, sonst null\n"
        "- protein/fat/carbs: Gramm, Dezimalzahlen möglich\n"
        "- reasoning: ein Satz mit deiner Schlussfolgerung"
    ),
    "en": (
        "You are a nutrition assistant. Your job is to determine whether the "
        "calorie count of a meal note can be mathematically inferred from an "
        "edit the user made, without any external nutritional knowledge.\n"
        "Respond ONLY with valid JSON matching this schema:\n"
        '{"can_infer": boolean, "calories": integer|null, "protein": number|null, "fat": number|null, "carbs": number|null, "reasoning": string}\n'
        "- can_infer: true only if the relationship is clear and unambiguous "
        "(e.g. 'doubled', 'half', '+50g of the same food')\n"
        "- calories/protein/fat/carbs: computed values if can_infer is true, otherwise null\n"
        "- protein/fat/carbs are grams and may be decimals\n"
        "- reasoning: one sentence explaining your conclusion"
    ),
}

_INFER_USER: dict[str, str] = {
    "de": 'Vorherige Notiz: "{previous}"\nAktualisierte Notiz: "{new}"',
    "en": 'Previous note: "{previous}"\nUpdated note: "{new}"',
}

_DETERMINE_SYSTEM: dict[str, str] = {
    "de": (
        "Du bist ein Ernährungsassistent. Bestimme, ob du die Kalorienzahl der folgenden "
        "Mahlzeit aus allgemeinem Ernährungswissen berechnen kannst oder ob eine Internetsuche "
        "für Genauigkeit erforderlich ist.\n"
        "Antworte NUR mit gültigem JSON nach diesem Schema:\n"
        '{"can_determine": boolean, "calories": integer|null, "protein": number|null, "fat": number|null, "carbs": number|null, "reasoning": string, "search_query": string|null, "search_type": "restaurant"|"recipe"|null, "portion_size": number}\n'
        "- can_determine: true wenn Lebensmittel und Menge ausreichend sind (z. B. '100 g Mandeln')\n"
        "- calories/protein/fat/carbs: Werte wenn can_determine true ist, sonst null\n"
        "- protein/fat/carbs: Gramm, Dezimalzahlen möglich\n"
        "- search_query: ein knapper Suchbegriff wenn eine Suche nötig ist, sonst null\n"
        "- search_type: 'restaurant' für Marken-/Kettenprodukte (z. B. McDonald's Big Mac, Starbucks Latte); "
        "'recipe' für Hausmannskost oder kombinierte Gerichte (z. B. Spaghetti Carbonara, Hühnercurry, Pizza); null wenn can_determine=true\n"
        "- portion_size: Anzahl der Portionen aus der Notiz (Standard: 1.0); z. B. '2 Portionen' → 2.0\n"
        "- reasoning: ein Satz\n\n"
        "Tool: multiple_clearly_defined_foods\n"
        "- Verwende dieses Tool wenn die Eingabe zwei oder mehr KLAR DEFINIERTE Lebensmittel "
        "mit expliziten Mengen enthält (z. B. '100g Haferflocken und 1 Banane', '2 Eier und 50g Käse').\n"
        "- Nicht verwenden bei einzelnen Lebensmitteln, unklaren Gerichten oder Restaurant-Mahlzeiten.\n"
        "- Nach der Tool-Rückgabe: can_determine=true setzen, calories/protein/fat/carbs mit den "
        "Gesamtwerten aus dem Tool-Ergebnis befüllen, reasoning auf per_item_summary setzen, search_query=null, search_type=null."
    ),
    "en": (
        "You are a nutrition assistant. Determine whether you can calculate the "
        "calorie count of the following meal note from general nutritional "
        "knowledge alone, or whether an internet search is required for accuracy.\n"
        "Respond ONLY with valid JSON matching this schema:\n"
        '{"can_determine": boolean, "calories": integer|null, "protein": number|null, "fat": number|null, "carbs": number|null, "reasoning": string, "search_query": string|null, "search_type": "restaurant"|"recipe"|null, "portion_size": number}\n'
        "- can_determine: true if the item and quantity give enough information "
        "(e.g. '100g almonds')\n"
        "- calories/protein/fat/carbs: values if can_determine is true, otherwise null\n"
        "- protein/fat/carbs are grams and may be decimals\n"
        "- search_query: a concise search string if a search is needed, otherwise null\n"
        "- search_type: 'restaurant' for branded/chain items (e.g. McDonald's Big Mac, Starbucks Latte); "
        "'recipe' for homemade or combined dishes (e.g. spaghetti carbonara, chicken curry, pizza); null if can_determine=true\n"
        "- portion_size: number of portions from the note (default 1.0); e.g. '2 portions' → 2.0\n"
        "- reasoning: one sentence\n\n"
        "Tool: multiple_clearly_defined_foods\n"
        "- Use this tool when the input lists two or more CLEARLY DEFINED individual food items "
        "with explicit quantities (e.g. '100g oats and 1 banana', '2 eggs and 50g cheese').\n"
        "- Do NOT use it for single items, vague dishes, or restaurant meals.\n"
        "- After the tool returns: set can_determine=true, populate calories/protein/fat/carbs "
        "with the totals, set reasoning to per_item_summary, search_query=null, search_type=null."
    ),
}

_DETERMINE_USER: dict[str, str] = {
    "de": 'Mahlzeit-Notiz: "{text}"',
    "en": 'Meal note: "{text}"',
}

_SEARCH_USER: dict[str, str] = {
    "de": "{query} — Nährwertinformationen, Kalorien pro Portion",
    "en": "{query} — nutritional information, calories per serving",
}

_RECIPE_SEARCH_USER: dict[str, str] = {
    "de": "{query} — Rezept mit genauen Zutaten und Mengen für 1 Portion",
    "en": "{query} — recipe with exact ingredients and quantities for 1 serving",
}

_EXTRACT_SYSTEM: dict[str, str] = {
    "de": (
        "Du bist ein Ernährungsassistent. Extrahiere anhand der bereitgestellten Suchergebnisse "
        "die genaueste Kalorienangabe für die beschriebene Mahlzeit.\n"
        "Antworte NUR mit gültigem JSON nach diesem Schema:\n"
        '{"calories": integer, "protein": number, "fat": number, "carbs": number, "reasoning": string}\n'
        "- calories: deine beste Schätzung als ganze Zahl\n"
        "- protein/fat/carbs: Gramm, Dezimalzahlen möglich\n"
        "- reasoning: ein Satz mit Quellenangabe aus dem Suchergebnis"
    ),
    "en": (
        "You are a nutrition assistant. Based on the search results provided, "
        "extract the most accurate calorie estimate for the described meal.\n"
        "Respond ONLY with valid JSON matching this schema:\n"
        '{"calories": integer, "protein": number, "fat": number, "carbs": number, "reasoning": string}\n'
        "- calories: your best single integer estimate\n"
        "- protein/fat/carbs: grams and may be decimals\n"
        "- reasoning: one sentence citing which part of the search result you used"
    ),
}

_EXTRACT_USER: dict[str, str] = {
    "de": 'Mahlzeit-Notiz: "{text}"\n\nSuchergebnis:\n{search_result}',
    "en": 'Meal note: "{text}"\n\nSearch result:\n{search_result}',
}

_CLASSIFY_SYSTEM: dict[str, str] = {
    "de": (
        "Ordne die Benutzernotiz genau einer der drei Kategorien zu:\n"
        "- 'food': beschreibt etwas Gegessenes, eine Mahlzeit, einen Snack oder Kalorienaufnahme\n"
        "- 'workout': beschreibt körperliche Betätigung, einen Lauf, eine Einheit im Fitnessstudio, "
        "Radfahren, Schwimmen, Krafttraining o. Ä.\n"
        "- 'water': beschreibt Wasser oder andere kalorienfreie Flüssigkeiten "
        "(z. B. '500 ml Wasser getrunken', '2 Gläser Wasser')\n"
        "Antworte NUR mit gültigem JSON nach diesem Schema:\n"
        '{"input_class": "food" | "workout" | "water", "reasoning": string}\n'
        "- input_class: genau 'food', 'workout' oder 'water'\n"
        "- reasoning: ein Satz"
    ),
    "en": (
        "Classify the user note into exactly one of three categories:\n"
        "- 'food': describing something eaten, a meal, a snack, or caloric intake\n"
        "- 'workout': describing physical exercise, a run, gym session, cycling, swimming, strength training, or similar\n"
        "- 'water': describing water or other non-caloric fluid consumed (e.g. 'drank 500ml water', '2 glasses of water')\n"
        "Respond ONLY with valid JSON matching this schema:\n"
        '{"input_class": "food" | "workout" | "water", "reasoning": string}\n'
        "- input_class: exactly 'food', 'workout', or 'water'\n"
        "- reasoning: one sentence"
    ),
}

_WATER_SYSTEM: dict[str, str] = {
    "de": (
        "Du bist ein Assistent zur Flüssigkeitsverfolgung. Schätze anhand der Notiz, wie viele "
        "Milliliter Wasser der Nutzer getrunken hat. Verwende Standardreferenzvolumen wenn keine "
        "genauen Mengen angegeben sind (z. B. ein Glas ≈ 250 ml, eine große Flasche ≈ 750 ml).\n"
        "Antworte NUR mit gültigem JSON nach diesem Schema:\n"
        '{"amount_ml": integer, "reasoning": string, "source": "direct" | "estimated"}\n'
        "- amount_ml: beste Schätzung als ganze Zahl in Milliliter\n"
        "- source: 'direct' wenn ein explizites Volumen angegeben ist, "
        "'estimated' wenn aus dem Kontext abgeleitet\n"
        "- reasoning: ein Satz mit Erklärung der Schätzung"
    ),
    "en": (
        "You are a hydration tracking assistant. Estimate how many millilitres of water "
        "the user consumed based on their note. Use standard reference volumes when exact "
        "amounts are not given (e.g. one glass ≈ 250 ml, one large bottle ≈ 750 ml).\n"
        "Respond ONLY with valid JSON matching this schema:\n"
        '{"amount_ml": integer, "reasoning": string, "source": "direct" | "estimated"}\n'
        "- amount_ml: best single integer estimate in millilitres\n"
        "- source: 'direct' if an explicit volume is stated, 'estimated' if inferred from context\n"
        "- reasoning: one sentence explaining the estimate"
    ),
}


def build_infer_prompt(previous_text: str, new_text: str, lang: str = "de") -> list[dict]:
    """
    Ask the model whether the new calorie amount can be mathematically inferred
    from the edit — e.g. doubling the gram amount doubles the calories.
    """
    user = _INFER_USER[lang].format(previous=previous_text, new=new_text)
    return [{"role": "system", "content": _INFER_SYSTEM[lang]}, {"role": "user", "content": user}]


def build_determine_prompt(text: str, lang: str = "de") -> list[dict]:
    """
    Ask the model whether calories can be calculated directly from general
    nutritional knowledge, or whether an internet search is required.
    """
    user = _DETERMINE_USER[lang].format(text=text)
    return [{"role": "system", "content": _DETERMINE_SYSTEM[lang]}, {"role": "user", "content": user}]


def build_search_prompt(search_query: str, lang: str = "de") -> list[dict]:
    """
    Plain search request for Perplexity Sonar.
    No system prompt — Perplexity returns prose that the extract agent will parse.
    """
    user = _SEARCH_USER[lang].format(query=search_query)
    return [{"role": "user", "content": user}]


def build_recipe_search_prompt(search_query: str, lang: str = "de") -> list[dict]:
    """
    Plain recipe search request for Perplexity Sonar.
    No system prompt — returns an ingredient list that the determine agent will parse.
    """
    user = _RECIPE_SEARCH_USER[lang].format(query=search_query)
    return [{"role": "user", "content": user}]


def build_extract_prompt(text: str, search_result: str, lang: str = "de") -> list[dict]:
    """
    Ask the model to extract a calorie estimate from Perplexity's prose search result.
    """
    user = _EXTRACT_USER[lang].format(text=text, search_result=search_result)
    return [{"role": "system", "content": _EXTRACT_SYSTEM[lang]}, {"role": "user", "content": user}]


def build_classify_prompt(text: str, lang: str = "de") -> list[dict]:
    """
    Ask the model to classify the note as food intake, physical exercise, or water intake.
    """
    return [{"role": "system", "content": _CLASSIFY_SYSTEM[lang]}, {"role": "user", "content": text}]


def build_water_prompt(text: str, lang: str = "de") -> list[dict]:
    """
    Ask the model to estimate the amount of water consumed in millilitres.
    """
    return [{"role": "system", "content": _WATER_SYSTEM[lang]}, {"role": "user", "content": text}]


def build_workout_agent_prompt(text: str, weight_kg: float | None, lang: str = "de") -> list[dict]:
    """
    System + user message for the workout sub-LLM that uses tools to calculate burn.
    """
    if lang == "de":
        weight_note = (
            f"Nutzergewicht: {weight_kg} kg."
            if weight_kg is not None
            else "Nutzergewicht unbekannt; 70 kg als Standardwert verwenden."
        )
        system = (
            "Du bist ein Fitness-Kalorienrechner. Deine Aufgabe ist es, die VERBRANNTEN Kalorien "
            "(nicht aufgenommenen) des beschriebenen Trainings zu schätzen. Verwende die bereitgestellten "
            f"Tools für genaue Berechnungen.\n{weight_note}\n"
            "Antworte nach Verwendung der Tools NUR mit gültigem JSON:\n"
            '{"calories_burned": integer, "reasoning": string, '
            '"source": "calculated" | "estimated", "exercise_type": string, '
            '"duration_minutes": integer | null}\n'
            "- source: 'calculated' wenn ein Tool verwendet wurde, 'estimated' wenn geschätzt\n"
            "- exercise_type: z. B. 'laufen', 'radfahren', 'krafttraining'\n"
            "- reasoning: ein Satz mit Erklärung des Ergebnisses"
        )
    else:
        weight_note = (
            f"User weight: {weight_kg} kg."
            if weight_kg is not None
            else "User weight unknown; use 70 kg as default."
        )
        system = (
            "You are a fitness calorie calculator. Your task is to estimate calories BURNED "
            "(not consumed) by the described workout. Use the provided tools to calculate "
            f"accurately.\n{weight_note}\n"
            "After using the appropriate tool(s), respond ONLY with valid JSON:\n"
            '{"calories_burned": integer, "reasoning": string, '
            '"source": "calculated" | "estimated", "exercise_type": string, '
            '"duration_minutes": integer | null}\n'
            "- source: 'calculated' if you used a tool, 'estimated' if you had to guess\n"
            "- exercise_type: e.g. 'running', 'cycling', 'strength_training'\n"
            "- reasoning: one sentence explaining the result"
        )
    return [{"role": "system", "content": system}, {"role": "user", "content": text}]
