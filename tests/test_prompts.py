from calories.prompts import build_intake_prompt, build_portion_prompt


def test_intake_prompt_prevents_parent_child_duplicate_food_scoring():
    system = build_intake_prompt("Brötchen mit Nutella")[0]["content"]

    assert "Jeder verzehrte Lebensmittelanteil darf genau einmal" in system
    assert "Gib niemals gleichzeitig einen übergeordneten Eintrag und dessen Zutaten aus" in system
    assert "Brötchen mit Nutella" in system
    assert 'nicht zusätzlich "Brötchen" oder "Nutella"' in system


def test_portion_prompt_includes_original_note_and_target_item_context():
    user = build_portion_prompt(
        "Brötchen mit Nutella",
        note_text="Ich hatte ein Brötchen mit Nutella und danach Kaffee.",
    )[1]["content"]

    assert 'Original note: "Ich hatte ein Brötchen mit Nutella und danach Kaffee."' in user
    assert 'Target food item to estimate: "Brötchen mit Nutella"' in user
    assert "Schätze nur das Ziel-Lebensmittel" in user
