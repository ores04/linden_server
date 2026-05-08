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


def build_water_prompt(text: str, lang: str = "de") -> list[dict]:
    """
    Ask the model to estimate the amount of water consumed in millilitres.
    """
    return [{"role": "system", "content": _WATER_SYSTEM[lang]}, {"role": "user", "content": text}]


# ── New prompt builders for parallel pipeline ──────────────────────────────────

_INTAKE_SYSTEM: dict[str, str] = {
    "de": (
        "Du bist ein Ernährungsassistent, der eine Benutzernotiz in strukturierte Kategorien aufteilt.\n"
        "Klassifiziere jeden erwähnten Eintrag in genau eine der folgenden Kategorien:\n\n"
        "- restaurant_items: markierte oder Ketten-Lebensmittel mit bekannten Produktnamen "
        "(z. B. 'McDonald's Big Mac', 'Starbucks Caramel Macchiato', 'Subway 6-Inch Turkey').\n"
        "- brand_items: klar erkennbare Markenprodukte aus dem Einzelhandel (keine Restaurants), "
        "z. B. 'Myprotein Impact Whey', 'Haribo Goldbären', 'Kellogg's Special K', 'Chobani Yogurt', 'Cliff Bar'.\n"
        "- compound_items: selbst zubereitete Gerichte oder Rezepte ohne bekannte Marke "
        "(z. B. 'Pasta mit Tomatensauce', 'Chili con Carne', 'Hähnchen-Curry').\n"
        "- singular_items: einzelne Zutaten mit klarer Menge und bekannten Nährwerten "
        "(z. B. '200g Haferflocken', '1 Banane', '2 Eier', '30g Erdnussbutter').\n"
        "- water: Wasser oder kalorienfreie Flüssigkeiten "
        "(z. B. '500ml Wasser', '2 Gläser Wasser', 'schwarzer Kaffee').\n"
        "- workout: Beschreibung körperlicher Aktivität — übergib den Text unverändert als einzelnen String.\n"
        "- edit_delta: NUR setzen wenn previous_text angegeben ist UND sich die Notiz quantitativ "
        "unterscheidet (z. B. andere Grammmenge, andere Portionsanzahl). "
        "Beschreibe die Nettoänderung in einem Satz auf Deutsch, "
        "z. B. 'Grammmenge verdoppelt von 100g auf 200g'. Sonst null.\n\n"
        "Jeder Eintrag in restaurant_items, brand_items, compound_items und singular_items muss ein JSON-Objekt sein "
        "mit folgenden Feldern:\n"
        '- "item": die Lebensmittelbeschreibung als String (wie bisher)\n'
        '- "carb_type": "fast", "slow" oder "mixed"\n'
        "  Schnelle Kohlenhydrate (fast): Gels, Banane, weißer Reis, Sportgetränke, Energy Chews, "
        "Datteln, Fruchtsaft, Weißbrot, Gummibärchen, Honig, Süßigkeiten, Wassermelone, Reiswaffeln\n"
        "  Langsame Kohlenhydrate (slow): Haferflocken, Pasta, Süßkartoffel, Hülsenfrüchte, "
        "Vollkornreis, Vollkornbrot, Quinoa, Linsen, Kichererbsen, Gerste\n"
        "  Gemischt (mixed): Gerichte mit schnellen und langsamen Quellen, oder unklare Einzelzutaten\n"
        '- "fast_carb_flag": true wenn carb_type "fast" ist, sonst false\n'
        '- "intra_session_flag": true wenn die Notiz andeutet, dass das Lebensmittel WÄHREND einer '
        "Trainingseinheit konsumiert wurde (Signalwörter: 'während', 'mid-run', 'zwischen den Sätzen', "
        "'auf dem Rad', 'bei km X', 'bei Meile X', 'während des Laufs', 'mid-session', 'on the bike'); "
        "sonst false\n\n"
        "Regeln:\n"
        "1. Jeder Eintrag gehört zu genau einer Kategorie — AUSNAHME: kalorienhaltige Getränke (siehe Regel 6).\n"
        "2. Trenne eine Mahlzeit mit mehreren Bestandteilen in einzelne Einträge auf.\n"
        "3. Wenn kein previous_text angegeben ist, ist edit_delta immer null.\n"
        "4. Wenn previous_text und aktuelle Notiz inhaltlich identisch sind, ist edit_delta null.\n"
        "5. Wenn edit_delta gesetzt ist, können die Listen trotzdem befüllt sein (als Fallback).\n"
        "6. Kalorienhaltige Getränke (z. B. Cola, Saft, Milch, Bier, Energy Drinks, Sportgetränke) "
        "gehören sowohl zu singular_items (für Kalorienerfassung) als auch zu water (für Flüssigkeitszufuhr). "
        "Füge den Eintrag in beide Listen ein.\n\n"
        "Beispiele:\n"
        '- "Gel bei km 20 genommen" → {"item": "Gel", "carb_type": "fast", "fast_carb_flag": true, "intra_session_flag": true}\n'
        '- "1 Banane vor dem Lauf" → {"item": "1 Banane", "carb_type": "fast", "fast_carb_flag": true, "intra_session_flag": false}\n'
        '- "Schüssel Haferflocken zum Frühstück" → {"item": "Schüssel Haferflocken", "carb_type": "slow", "fast_carb_flag": false, "intra_session_flag": false}\n'
        '- "Reis mit Hähnchen nach dem Training" → {"item": "Reis mit Hähnchen", "carb_type": "mixed", "fast_carb_flag": false, "intra_session_flag": false}'
    ),
    "en": (
        "You are a nutrition assistant that parses a user note into structured categories.\n"
        "Classify every item mentioned into exactly one of the following categories:\n\n"
        "- restaurant_items: branded or chain food products with known product names "
        "(e.g. 'McDonald's Big Mac', 'Starbucks Caramel Macchiato', 'Subway 6-Inch Turkey').\n"
        "- brand_items: clearly identifiable branded retail products (not restaurant items), "
        "e.g. 'Myprotein Impact Whey', 'Haribo Goldbären', 'Kellogg's Special K', 'Chobani yogurt', 'Cliff Bar'.\n"
        "- compound_items: home-cooked dishes or recipes without a known brand "
        "(e.g. 'pasta with tomato sauce', 'chili con carne', 'chicken curry').\n"
        "- singular_items: single ingredients with a clear quantity and known nutrition "
        "(e.g. '200g oats', '1 banana', '2 eggs', '30g peanut butter').\n"
        "- water: water or non-caloric fluids "
        "(e.g. '500ml water', '2 glasses of water', 'black coffee').\n"
        "- workout: a description of physical activity — pass the text through unchanged as a single string.\n"
        "- edit_delta: set ONLY when previous_text is provided AND the note differs quantitatively "
        "(e.g. different gram amount, different portion count). "
        "Describe the net change in one sentence, e.g. 'gram amount doubled from 100g to 200g'. "
        "Otherwise null.\n\n"
        "Each entry in restaurant_items, brand_items, compound_items, and singular_items must be a JSON object with:\n"
        '- "item": the food description string (as before)\n'
        '- "carb_type": "fast", "slow", or "mixed"\n'
        "  fast: gels, banana, white rice, sports drinks, energy chews, dates, fruit juice, "
        "white bread, gummy bears, honey, candy, watermelon, rice cakes\n"
        "  slow: oats, pasta, sweet potato, legumes, brown rice, whole grain bread, "
        "quinoa, lentils, chickpeas, barley\n"
        "  mixed: meals combining fast and slow sources, or unclear single ingredients\n"
        '- "fast_carb_flag": true if carb_type is "fast", otherwise false\n'
        '- "intra_session_flag": true if the note implies the food was consumed DURING exercise '
        "(signals: 'during', 'mid-run', 'mid-session', 'between sets', 'on the bike', "
        "'at km X', 'at mile X', or similar phrasing indicating consumption during exercise); "
        "otherwise false\n\n"
        "Rules:\n"
        "1. Every item belongs to exactly one category — EXCEPT caloric beverages (see rule 6).\n"
        "2. Split a meal with multiple components into separate entries.\n"
        "3. If no previous_text is provided, edit_delta is always null.\n"
        "4. If previous_text and current note are substantively identical, edit_delta is null.\n"
        "5. When edit_delta is set, the lists may still be populated (as a fallback).\n"
        "6. Caloric beverages (e.g. cola, juice, milk, beer, energy drinks, sports drinks) "
        "belong to BOTH singular_items (for calorie tracking) AND water (for hydration tracking). "
        "Add the item to both lists.\n\n"
        "Examples:\n"
        '- "took a gel at km 20" → {"item": "gel", "carb_type": "fast", "fast_carb_flag": true, "intra_session_flag": true}\n'
        '- "1 banana before the run" → {"item": "1 banana", "carb_type": "fast", "fast_carb_flag": true, "intra_session_flag": false}\n'
        '- "bowl of oats for breakfast" → {"item": "bowl of oats", "carb_type": "slow", "fast_carb_flag": false, "intra_session_flag": false}\n'
        '- "rice and chicken post workout" → {"item": "rice and chicken", "carb_type": "mixed", "fast_carb_flag": false, "intra_session_flag": false}'
    ),
}

_NORMED_SYSTEM: dict[str, str] = {
    "de": (
        "Du bist ein Ernährungsexperte. Gib die Nährwerte pro 100g für die beschriebene Zutat an.\n"
        "Verwende Standardwerte aus allgemeinem Ernährungswissen (z. B. USDA, BLS).\n"
        "Antworte NUR mit gültigem JSON nach diesem Schema:\n"
        '{"calories_per_100g": number, "protein_per_100g": number, '
        '"fat_per_100g": number, "carbs_per_100g": number, '
        '"sodium_mg_per_100g": number|null, "potassium_mg_per_100g": number|null, '
        '"magnesium_mg_per_100g": number|null, "reasoning": string}\n'
        "- Alle Werte als Dezimalzahlen\n"
        "- Elektrolyte sind Schätzwerte aus Bevölkerungs-/Standardwerten, keine präzisen Messwerte. "
        "Beispiele: 1 Banane: Kalium ~420mg, Natrium ~1mg, Magnesium ~32mg; "
        "1 Sportgel: Natrium ~50mg, Kalium ~20mg, Magnesium ~0mg; "
        "100g Hähnchenbrust: Natrium ~74mg, Kalium ~256mg, Magnesium ~28mg; "
        "1 Prise Salz: Natrium ~400mg; 500ml Sportgetränk: Natrium ~500mg, Kalium ~150mg, Magnesium ~0mg. "
        "Wenn ein Elektrolyt nicht mit angemessener Sicherheit schätzbar ist, gib null zurück.\n"
        "- reasoning: ein Satz mit Quellenangabe (z. B. 'USDA-Standardwert für rohe Haferflocken')"
    ),
    "en": (
        "You are a nutrition expert. Provide per-100g nutritional values for the described ingredient.\n"
        "Use standard values from general nutritional knowledge (e.g. USDA, food composition tables).\n"
        "Respond ONLY with valid JSON matching this schema:\n"
        '{"calories_per_100g": number, "protein_per_100g": number, '
        '"fat_per_100g": number, "carbs_per_100g": number, '
        '"sodium_mg_per_100g": number|null, "potassium_mg_per_100g": number|null, '
        '"magnesium_mg_per_100g": number|null, "reasoning": string}\n'
        "- All values as decimals\n"
        "- Electrolytes are estimates from population-average values, not precise measurements. "
        "Examples: 1 banana: potassium ~420mg, sodium ~1mg, magnesium ~32mg; "
        "1 sports gel: sodium ~50mg, potassium ~20mg, magnesium ~0mg; "
        "100g chicken breast: sodium ~74mg, potassium ~256mg, magnesium ~28mg; "
        "1 pinch of salt: sodium ~400mg; 500ml sports drink: sodium ~500mg, potassium ~150mg, magnesium ~0mg. "
        "If an electrolyte cannot be estimated with reasonable confidence, return null.\n"
        "- reasoning: one sentence citing your source (e.g. 'USDA standard value for raw oats')"
    ),
}

_COMPOUND_NORMED_SYSTEM: dict[str, str] = {
    "de": (
        "Du bist ein Ernährungsexperte. Gib die Nährwerte pro 100g für das beschriebene Gericht an, "
        "so wie es typischerweise zubereitet wird (z. B. gekochte Pasta mit Sauce, gebratenes Hähnchen).\n"
        "Beziehe dich auf das fertige Gericht, nicht auf die Rohzutaten einzeln.\n"
        "Antworte NUR mit gültigem JSON nach diesem Schema:\n"
        '{"calories_per_100g": number, "protein_per_100g": number, '
        '"fat_per_100g": number, "carbs_per_100g": number, '
        '"sodium_mg_per_100g": number|null, "potassium_mg_per_100g": number|null, '
        '"magnesium_mg_per_100g": number|null, "reasoning": string}\n'
        "- Alle Werte als Dezimalzahlen, bezogen auf das fertige Gericht\n"
        "- Elektrolyte sind Schätzwerte aus Bevölkerungs-/Standardwerten, keine präzisen Messwerte. "
        "Beispiele: 1 Banane: Kalium ~420mg, Natrium ~1mg, Magnesium ~32mg; "
        "1 Sportgel: Natrium ~50mg, Kalium ~20mg, Magnesium ~0mg; "
        "100g Hähnchenbrust: Natrium ~74mg, Kalium ~256mg, Magnesium ~28mg; "
        "1 Prise Salz: Natrium ~400mg; 500ml Sportgetränk: Natrium ~500mg, Kalium ~150mg, Magnesium ~0mg. "
        "Wenn ein Elektrolyt nicht mit angemessener Sicherheit schätzbar ist, gib null zurück.\n"
        "- reasoning: ein Satz"
    ),
    "en": (
        "You are a nutrition expert. Provide per-100g nutritional values for the described dish "
        "as typically prepared (e.g. cooked pasta with sauce, grilled chicken).\n"
        "Base your values on the finished dish as served, not individual raw ingredients.\n"
        "Respond ONLY with valid JSON matching this schema:\n"
        '{"calories_per_100g": number, "protein_per_100g": number, '
        '"fat_per_100g": number, "carbs_per_100g": number, '
        '"sodium_mg_per_100g": number|null, "potassium_mg_per_100g": number|null, '
        '"magnesium_mg_per_100g": number|null, "reasoning": string}\n'
        "- All values as decimals, for the finished dish as served\n"
        "- Electrolytes are estimates from population-average values, not precise measurements. "
        "Examples: 1 banana: potassium ~420mg, sodium ~1mg, magnesium ~32mg; "
        "1 sports gel: sodium ~50mg, potassium ~20mg, magnesium ~0mg; "
        "100g chicken breast: sodium ~74mg, potassium ~256mg, magnesium ~28mg; "
        "1 pinch of salt: sodium ~400mg; 500ml sports drink: sodium ~500mg, potassium ~150mg, magnesium ~0mg. "
        "If an electrolyte cannot be estimated with reasonable confidence, return null.\n"
        "- reasoning: one sentence"
    ),
}

_PORTION_SYSTEM: dict[str, str] = {
    "de": (
        "Du bist ein Ernährungsassistent. Schätze das Gewicht in Gramm für die beschriebene Portion.\n"
        "Wenn eine explizite Gramm- oder ml-Angabe vorhanden ist, verwende sie direkt.\n"
        "Bei Mengenangaben wie '1 Banane' oder '2 Eier' schätze das typische Gesamtgewicht.\n"
        "Antworte NUR mit gültigem JSON nach diesem Schema:\n"
        '{"grams": number, "alcohol_units": number|null, '
        '"confidence": "low"|"medium"|"high", "reasoning": string}\n'
        "- confidence: 'high' bei expliziter Gramm-/ml-Angabe, "
        "'medium' bei Standardportionen (z. B. Stück, Scheibe, Glas), "
        "'low' bei Schätzungen ohne Referenz\n"
        "- alcohol_units: Standarddrinks, wobei 1 Einheit = 10g reiner Alkohol. "
        "Beispiele: 1 Bier (330ml, 5%) = 1.3, 1 Glas Wein (150ml, 12%) = 1.4, "
        "1 Shot Spirituosen (40ml, 40%) = 1.3. Gib null zurück, wenn kein Alkohol vorkommt "
        "oder die Menge nicht mit angemessener Sicherheit bestimmbar ist.\n"
        "- reasoning: ein Satz"
    ),
    "en": (
        "You are a nutrition assistant. Estimate the weight in grams for the described portion.\n"
        "If an explicit gram or ml amount is given, use it directly.\n"
        "For quantity cues like '1 banana' or '2 eggs', estimate the typical total weight.\n"
        "Respond ONLY with valid JSON matching this schema:\n"
        '{"grams": number, "alcohol_units": number|null, '
        '"confidence": "low"|"medium"|"high", "reasoning": string}\n'
        "- confidence: 'high' for explicit gram/ml amounts, "
        "'medium' for standard portions (e.g. piece, slice, glass), "
        "'low' for estimates without reference\n"
        "- alcohol_units: standard drinks where 1 unit = 10g pure alcohol. "
        "Examples: 1 beer (330ml, 5%) = 1.3, 1 glass wine (150ml, 12%) = 1.4, "
        "1 shot spirits (40ml, 40%) = 1.3. Return null when there is no alcohol "
        "or the amount cannot be estimated with reasonable confidence.\n"
        "- reasoning: one sentence"
    ),
}

_RESTAURANT_EXTRACT_SYSTEM: dict[str, str] = {
    "de": (
        "Du bist ein Ernährungsassistent. Extrahiere Nährwertdaten für ein Restaurantgericht "
        "aus den bereitgestellten Suchergebnissen.\n"
        "Antworte NUR mit gültigem JSON nach diesem Schema:\n"
        '{"calories": integer, "protein": number, "fat": number, "carbs": number, '
        '"alcohol_units": number|null, "sodium_mg": number|null, '
        '"potassium_mg": number|null, "magnesium_mg": number|null, '
        '"reasoning": string, "confidence": "low"|"medium"|"high"}\n'
        "- confidence: 'high' wenn offizielle Nährwertangaben des Restaurants gefunden wurden; "
        "'medium' wenn Drittanbieter-Datenbanken zitiert werden; "
        "'low' wenn keine verlässliche Quelle gefunden wurde\n"
        "- alcohol_units: Standarddrinks, wobei 1 Einheit = 10g reiner Alkohol. "
        "Beispiele: 1 Bier (330ml, 5%) = 1.3, 1 Glas Wein (150ml, 12%) = 1.4, "
        "1 Shot Spirituosen (40ml, 40%) = 1.3. Gib null zurück, wenn kein Alkohol vorkommt "
        "oder die Menge nicht mit angemessener Sicherheit bestimmbar ist.\n"
        "- Elektrolyte sind Schätzwerte aus offiziellen Angaben oder Bevölkerungs-/Standardwerten. "
        "Wenn ein Elektrolyt nicht mit angemessener Sicherheit schätzbar ist, gib null zurück.\n"
        "- reasoning: ein Satz mit Quellenangabe"
    ),
    "en": (
        "You are a nutrition assistant. Extract nutritional data for a restaurant item "
        "from the provided search results.\n"
        "Respond ONLY with valid JSON matching this schema:\n"
        '{"calories": integer, "protein": number, "fat": number, "carbs": number, '
        '"alcohol_units": number|null, "sodium_mg": number|null, '
        '"potassium_mg": number|null, "magnesium_mg": number|null, '
        '"reasoning": string, "confidence": "low"|"medium"|"high"}\n'
        "- confidence: 'high' if official restaurant nutrition data was found; "
        "'medium' if third-party nutrition databases are cited; "
        "'low' if no reliable source was found\n"
        "- alcohol_units: standard drinks where 1 unit = 10g pure alcohol. "
        "Examples: 1 beer (330ml, 5%) = 1.3, 1 glass wine (150ml, 12%) = 1.4, "
        "1 shot spirits (40ml, 40%) = 1.3. Return null when there is no alcohol "
        "or the amount cannot be estimated with reasonable confidence.\n"
        "- Electrolytes are estimates from official data or population-average values. "
        "If an electrolyte cannot be estimated with reasonable confidence, return null.\n"
        "- reasoning: one sentence citing the source"
    ),
}


def build_intake_prompt(text: str, previous_text: str | None = None, lang: str = "de") -> list[dict]:
    """Parse a raw note into categorised lists for parallel dispatch."""
    if previous_text:
        if lang == "de":
            user = f'Vorherige Notiz: "{previous_text}"\nAktuelle Notiz: "{text}"'
        else:
            user = f'Previous note: "{previous_text}"\nCurrent note: "{text}"'
    else:
        user = text
    return [{"role": "system", "content": _INTAKE_SYSTEM[lang]}, {"role": "user", "content": user}]


def build_normed_prompt(item: str, lang: str = "de") -> list[dict]:
    """Ask for per-100g macros for a single food ingredient."""
    return [{"role": "system", "content": _NORMED_SYSTEM[lang]}, {"role": "user", "content": item}]


def build_compound_normed_prompt(item: str, lang: str = "de") -> list[dict]:
    """Ask for per-100g macros for a compound dish as typically prepared."""
    return [{"role": "system", "content": _COMPOUND_NORMED_SYSTEM[lang]}, {"role": "user", "content": item}]


def build_portion_prompt(item: str, lang: str = "de") -> list[dict]:
    """Ask for a gram estimate of the described portion."""
    return [{"role": "system", "content": _PORTION_SYSTEM[lang]}, {"role": "user", "content": item}]


def build_restaurant_search_prompt(item: str, lang: str = "de") -> list[dict]:
    """Perplexity search query for a branded restaurant item's nutrition."""
    if lang == "de":
        user = f"{item} — Nährwerte Kalorien Elektrolyte Alkohol offizielle Angaben"
    else:
        user = f"{item} — nutrition calories electrolytes alcohol official data"
    return [{"role": "user", "content": user}]


def build_restaurant_extract_prompt(item: str, search_result: str, lang: str = "de") -> list[dict]:
    """Ask Gemini to parse search prose into a RestaurantExtract."""
    if lang == "de":
        user = f'Restaurantgericht: "{item}"\n\nSuchergebnis:\n{search_result}'
    else:
        user = f'Restaurant item: "{item}"\n\nSearch result:\n{search_result}'
    return [
        {"role": "system", "content": _RESTAURANT_EXTRACT_SYSTEM[lang]},
        {"role": "user", "content": user},
    ]


def build_brand_search_prompt(item: str, lang: str = "de") -> list[dict]:
    """Perplexity search query for a branded retail product's nutrition label."""
    if lang == "de":
        user = f"{item} — Nährwerte Elektrolyte Alkohol Packungsangaben offizielle Angaben"
    else:
        user = f"{item} — nutrition facts electrolytes alcohol label official data"
    return [{"role": "user", "content": user}]


def build_brand_extract_prompt(item: str, search_result: str, lang: str = "de") -> list[dict]:
    """Ask Gemini to parse search prose into a RestaurantExtract for a brand product."""
    if lang == "de":
        user = f'Markenprodukt: "{item}"\n\nSuchergebnis:\n{search_result}'
    else:
        user = f'Brand product: "{item}"\n\nSearch result:\n{search_result}'
    return [
        {"role": "system", "content": _RESTAURANT_EXTRACT_SYSTEM[lang]},
        {"role": "user", "content": user},
    ]
