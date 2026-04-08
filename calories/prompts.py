"""
Prompt builders for the calorie processing pipeline.

Each function returns a `list[dict]` (OpenAI-style message list) ready to pass
to the OpenRouterClient. Keeping all prompt text here makes iteration fast
without touching service logic.
"""


def build_infer_prompt(previous_text: str, new_text: str) -> list[dict]:
    """
    Ask Gemini whether the new calorie amount can be mathematically inferred
    from the edit — e.g. doubling the gram amount doubles the calories.
    """
    system = (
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
    )
    user = f'Previous note: "{previous_text}"\nUpdated note: "{new_text}"'
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def build_determine_prompt(text: str) -> list[dict]:
    """
    Ask Gemini whether calories can be calculated directly from general
    nutritional knowledge, or whether an internet search is required.
    """
    system = (
        "You are a nutrition assistant. Determine whether you can calculate the "
        "calorie count of the following meal note from general nutritional "
        "knowledge alone, or whether an internet search is required for accuracy.\n"
        "Respond ONLY with valid JSON matching this schema:\n"
        '{"can_determine": boolean, "calories": integer|null, "protein": number|null, "fat": number|null, "carbs": number|null, "reasoning": string, "search_query": string|null}\n'
        "- can_determine: true if the item and quantity give enough information "
        "(e.g. '100g almonds')\n"
        "- calories/protein/fat/carbs: values if can_determine is true, otherwise null\n"
        "- protein/fat/carbs are grams and may be decimals\n"
        "- search_query: a concise search string if a search is needed "
        "(e.g. \"McDonald's Big Mac calories\"), otherwise null\n"
        "- reasoning: one sentence"
    )
    user = f'Meal note: "{text}"'
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def build_search_prompt(search_query: str) -> list[dict]:
    """
    Plain search request for Perplexity Sonar.
    No system prompt or JSON format — Perplexity returns prose that Gemini will parse.
    """
    user = f"{search_query} — nutritional information, calories per serving"
    return [{"role": "user", "content": user}]


def build_extract_prompt(text: str, search_result: str) -> list[dict]:
    """
    Ask Gemini to extract a calorie estimate from Perplexity's prose search result.
    """
    system = (
        "You are a nutrition assistant. Based on the search results provided, "
        "extract the most accurate calorie estimate for the described meal.\n"
        "Respond ONLY with valid JSON matching this schema:\n"
        '{"calories": integer, "protein": number, "fat": number, "carbs": number, "reasoning": string}\n'
        "- calories: your best single integer estimate\n"
        "- protein/fat/carbs: grams and may be decimals\n"
        "- reasoning: one sentence citing which part of the search result you used"
    )
    user = f'Meal note: "{text}"\n\nSearch result:\n{search_result}'
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def build_classify_prompt(text: str) -> list[dict]:
    """
    Ask Gemini to classify the note as food intake, physical exercise, or water intake.
    """
    system = (
        "Classify the user note into exactly one of three categories:\n"
        "- 'food': describing something eaten, a meal, a snack, or caloric intake\n"
        "- 'workout': describing physical exercise, a run, gym session, cycling, swimming, strength training, or similar\n"
        "- 'water': describing water or other non-caloric fluid consumed (e.g. 'drank 500ml water', '2 glasses of water')\n"
        "Respond ONLY with valid JSON matching this schema:\n"
        '{"input_class": "food" | "workout" | "water", "reasoning": string}\n'
        "- input_class: exactly 'food', 'workout', or 'water'\n"
        "- reasoning: one sentence"
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": text}]


def build_water_prompt(text: str) -> list[dict]:
    """
    Ask Gemini to estimate the amount of water consumed in millilitres.
    """
    system = (
        "You are a hydration tracking assistant. Estimate how many millilitres of water "
        "the user consumed based on their note. Use standard reference volumes when exact "
        "amounts are not given (e.g. one glass ≈ 250 ml, one large bottle ≈ 750 ml).\n"
        "Respond ONLY with valid JSON matching this schema:\n"
        '{"amount_ml": integer, "reasoning": string, "source": "direct" | "estimated"}\n'
        "- amount_ml: best single integer estimate in millilitres\n"
        "- source: 'direct' if an explicit volume is stated, 'estimated' if inferred from context\n"
        "- reasoning: one sentence explaining the estimate"
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": text}]


def build_workout_agent_prompt(text: str, weight_kg: float | None) -> list[dict]:
    """
    System + user message for the workout sub-LLM that uses tools to calculate burn.
    """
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
