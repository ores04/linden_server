from types import SimpleNamespace

import anyio
import pytest

from calories.food import product_nutrition
from calories.food.product_nutrition import (
    ProductNutrition,
    ProductNutritionUnavailable,
    estimate_product_backed_food_item,
    get_product_nutrition,
)
from calories.models import PortionEstimate


def test_get_product_nutrition_returns_verified_db_hit(monkeypatch):
    async def fake_embed(item):
        return [0.1] * product_nutrition.PRODUCT_EMBEDDING_DIMENSIONS

    async def fake_lookup(item, embedding):
        return ProductNutrition(
            calories_per_100g=250,
            protein_per_100g=10,
            fat_per_100g=5,
            carbs_per_100g=30,
            reasoning="verified db",
            source="db",
            code="123",
        )

    async def fail_web(item):
        raise AssertionError("web fallback should not run on db hit")

    monkeypatch.setattr(product_nutrition, "_pool", SimpleNamespace())
    monkeypatch.setattr(product_nutrition, "_embed_item", fake_embed)
    monkeypatch.setattr(product_nutrition, "_lookup_product_nutrition", fake_lookup)
    monkeypatch.setattr(product_nutrition, "_fetch_web_nutrition", fail_web)

    result = anyio.run(get_product_nutrition, "test product")

    assert result.source == "db"
    assert result.code == "123"
    assert result.calories_per_100g == 250


def test_get_product_nutrition_writes_confident_web_result_on_db_miss(monkeypatch):
    writes = []

    async def fake_embed(item):
        return [0.2] * product_nutrition.PRODUCT_EMBEDDING_DIMENSIONS

    async def fake_lookup(item, embedding):
        return None

    async def fake_web(item):
        return ProductNutrition(
            calories_per_100g=400,
            protein_per_100g=20,
            fat_per_100g=12,
            carbs_per_100g=45,
            reasoning="official label",
            source="web",
            source_url="https://example.test/product",
        )

    async def fake_write(item, nutrition, embedding):
        writes.append((item, nutrition, embedding))

    monkeypatch.setattr(product_nutrition, "_pool", SimpleNamespace())
    monkeypatch.setattr(product_nutrition, "_embed_item", fake_embed)
    monkeypatch.setattr(product_nutrition, "_lookup_product_nutrition", fake_lookup)
    monkeypatch.setattr(product_nutrition, "_fetch_web_nutrition", fake_web)
    monkeypatch.setattr(product_nutrition, "_write_user_generated_product", fake_write)

    result = anyio.run(get_product_nutrition, "new product")

    assert result.source == "web"
    assert result.source_url == "https://example.test/product"
    assert len(writes) == 1
    assert writes[0][0] == "new product"
    assert writes[0][1].source == "web"
    assert writes[0][2] == [0.2] * product_nutrition.PRODUCT_EMBEDDING_DIMENSIONS


def test_get_product_nutrition_raises_on_untrusted_web_result(monkeypatch):
    writes = []

    async def fake_embed(item):
        return [0.3] * product_nutrition.PRODUCT_EMBEDDING_DIMENSIONS

    async def fake_lookup(item, embedding):
        return None

    async def fake_web(item):
        raise ProductNutritionUnavailable("low confidence")

    async def fake_write(item, nutrition, embedding):
        writes.append((item, nutrition, embedding))

    monkeypatch.setattr(product_nutrition, "_pool", SimpleNamespace())
    monkeypatch.setattr(product_nutrition, "_embed_item", fake_embed)
    monkeypatch.setattr(product_nutrition, "_lookup_product_nutrition", fake_lookup)
    monkeypatch.setattr(product_nutrition, "_fetch_web_nutrition", fake_web)
    monkeypatch.setattr(product_nutrition, "_write_user_generated_product", fake_write)

    with pytest.raises(ProductNutritionUnavailable):
        anyio.run(get_product_nutrition, "unknown product")

    assert writes == []


def test_estimate_product_backed_food_item_scales_by_portion(monkeypatch):
    async def fake_nutrition(item):
        return ProductNutrition(
            calories_per_100g=200,
            protein_per_100g=10,
            fat_per_100g=4,
            carbs_per_100g=30,
            sodium_mg_per_100g=100,
            potassium_mg_per_100g=50,
            magnesium_mg_per_100g=None,
            reasoning="db label",
            source="db",
        )

    async def fake_portion(item, mode, note_text=None):
        assert mode == "singular"
        return PortionEstimate(
            grams=150,
            alcohol_units=None,
            confidence="high",
            reasoning="explicit 150g",
        )

    monkeypatch.setattr(product_nutrition, "get_product_nutrition", fake_nutrition)
    monkeypatch.setattr(product_nutrition, "estimate_food_portion", fake_portion)

    async def run_estimate():
        return await estimate_product_backed_food_item(
            "150g product",
            source="singular",
            portion_mode="singular",
        )

    result = anyio.run(run_estimate)

    assert result.calories == 300
    assert result.protein == 15
    assert result.fat == 6
    assert result.carbs == 45
    assert result.sodium_mg == 150
    assert result.potassium_mg == 75
    assert result.magnesium_mg is None
    assert result.source == "singular"
    assert "[product db]" in result.reasoning
