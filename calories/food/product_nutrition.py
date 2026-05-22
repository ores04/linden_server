from __future__ import annotations

import asyncio
import hashlib
import math
import os
import re
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, field_validator
from pydantic_ai import Agent
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

import logfire

from calories._agent_base import (
    MODEL_GEMINI_FLASH_LITE,
    MODEL_PERPLEXITY_SONAR,
    make_agent,
    run_agent,
)
from calories.food.portion import PortionMode, estimate_food_portion
from calories.models import FoodComponent
from calories.prompts import (
    build_product_match_prompt,
    build_product_web_extract_prompt,
    build_product_web_search_prompt,
)
from log_events import ErrorEvent, ProductDbCandidatesEvent, ProductNutritionEvent, emit
from openrouter import router_client

PRODUCT_EMBEDDING_MODEL = "google/gemini-embedding-2-preview"
PRODUCT_EMBEDDING_DIMENSIONS = 768
PRODUCT_TOP_K = 10
PRODUCT_DB_TIMEOUT_SECONDS = 5.0

FoodSource = Literal["singular", "compound", "brand"]

_pool: AsyncConnectionPool | None = None


class ProductNutritionUnavailable(RuntimeError):
    """Raised when no trusted product nutrition source can be found."""


class ProductCandidate(BaseModel):
    code: str
    brands: str | None = None
    product_name: str | None = None
    brand_name: str | None = None
    energy_kcal_100g: float = 0.0
    proteins_100g: float = 0.0
    carbohydrates_100g: float = 0.0
    fat_100g: float = 0.0
    serving_size: str | None = None
    image_url: str | None = None
    similarity: float

    @field_validator("energy_kcal_100g", "proteins_100g", "carbohydrates_100g", "fat_100g", mode="before")
    @classmethod
    def coerce_none_to_zero(cls, v: object) -> float:
        return 0.0 if v is None else v


class ProductMatchDecision(BaseModel):
    is_match: bool
    matched_code: str | None
    confidence: Literal["low", "medium", "high"]
    reasoning: str


class ProductWebExtract(BaseModel):
    calories_per_100g: float
    protein_per_100g: float
    fat_per_100g: float
    carbs_per_100g: float
    sodium_mg_per_100g: float | None = None
    potassium_mg_per_100g: float | None = None
    magnesium_mg_per_100g: float | None = None
    source_url: str | None = None
    confidence: Literal["low", "medium", "high"]
    reasoning: str


class ProductNutrition(BaseModel):
    calories_per_100g: float
    protein_per_100g: float
    fat_per_100g: float
    carbs_per_100g: float
    sodium_mg_per_100g: float | None = None
    potassium_mg_per_100g: float | None = None
    magnesium_mg_per_100g: float | None = None
    reasoning: str
    source: Literal["db", "web"]
    code: str | None = None
    source_url: str | None = None


@lru_cache(maxsize=1)
def _product_match_agent() -> Agent[None, ProductMatchDecision]:
    return make_agent(
        MODEL_GEMINI_FLASH_LITE,
        output_type=ProductMatchDecision,
        name="calories.product.match",
        retries=2,
    )


@lru_cache(maxsize=1)
def _product_search_agent() -> Agent[None, str]:
    return make_agent(
        MODEL_PERPLEXITY_SONAR,
        output_type=str,
        name="calories.product.search",
        retries=1,
    )


@lru_cache(maxsize=1)
def _product_extract_agent() -> Agent[None, ProductWebExtract]:
    return make_agent(
        MODEL_GEMINI_FLASH_LITE,
        output_type=ProductWebExtract,
        name="calories.product.extract",
        retries=2,
    )


async def init_product_db_pool() -> None:
    """Open the product DB pool if DATABASE_URL is configured."""
    global _pool
    if _pool is not None:
        return

    if os.getenv("DISABLE_PRODUCT_DB", "").lower() in {"1", "true", "yes"}:
        emit(ProductNutritionEvent(stage="db_pool", outcome="disabled", detail="DISABLE_PRODUCT_DB set"))
        return

    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        emit(ProductNutritionEvent(stage="db_pool", outcome="disabled", detail="DATABASE_URL missing"))
        return

    pool = AsyncConnectionPool(
        database_url,
        min_size=1,
        max_size=5,
        timeout=PRODUCT_DB_TIMEOUT_SECONDS,
        open=False,
        kwargs={
            "autocommit": True,
            "connect_timeout": PRODUCT_DB_TIMEOUT_SECONDS,
            "row_factory": dict_row,
        },
    )
    try:
        await pool.open()
        await pool.wait(timeout=PRODUCT_DB_TIMEOUT_SECONDS)
    except Exception as exc:
        await pool.close()
        emit(
            ProductNutritionEvent(
                stage="db_pool",
                outcome="disabled",
                detail=str(exc),
            )
        )
        return

    _pool = pool
    emit(ProductNutritionEvent(stage="db_pool", outcome="ready"))


async def close_product_db_pool() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


def _scale_optional_per_100g(value: float | None, factor: float) -> float | None:
    return round(value * factor, 1) if value is not None else None


def _vector_literal(embedding: list[float]) -> str:
    return "[" + ",".join(str(float(v)) for v in embedding) + "]"


def _normalize_item(item: str) -> str:
    normalized = re.sub(r"\s+", " ", item.strip().lower())
    return normalized


def _generated_code(item: str) -> str:
    digest = hashlib.sha256(_normalize_item(item).encode("utf-8")).hexdigest()[:32]
    return f"user_generated:{digest}"


def _nutrition_is_finite(nutrition: ProductNutrition | ProductWebExtract) -> bool:
    values = [
        nutrition.calories_per_100g,
        nutrition.protein_per_100g,
        nutrition.fat_per_100g,
        nutrition.carbs_per_100g,
    ]
    return all(math.isfinite(float(value)) and float(value) >= 0 for value in values)


async def _embed_item(item: str) -> list[float]:
    embedding = (
        await router_client.embed(
            [item],
            model=PRODUCT_EMBEDDING_MODEL,
            dimensions=PRODUCT_EMBEDDING_DIMENSIONS,
        )
    )[0]
    if len(embedding) != PRODUCT_EMBEDDING_DIMENSIONS:
        raise ProductNutritionUnavailable(
            f"Product embedding dimension mismatch: {len(embedding)}"
        )
    return embedding


async def _lookup_db_candidates(item: str, embedding: list[float]) -> list[ProductCandidate]:
    if _pool is None:
        return []

    query = """
        SELECT
            code,
            url,
            brands,
            product_name,
            brand_name,
            energy_kcal_100g,
            proteins_100g,
            carbohydrates_100g,
            fat_100g,
            serving_size,
            image_url,
            similarity
        FROM public.match_food_products(%s::vector, %s);
    """
    vector = _vector_literal(embedding)
    async with _pool.connection() as conn:
        rows = await asyncio.wait_for(
            conn.execute(query, (vector, PRODUCT_TOP_K)),
            timeout=PRODUCT_DB_TIMEOUT_SECONDS,
        )
        data = await rows.fetchall()

    candidates: list[ProductCandidate] = []
    for row in data:
        try:
            candidates.append(ProductCandidate.model_validate(row))
        except Exception as exc:
            emit(
                ErrorEvent(
                    state="product_lookup_row",
                    detail=f"Invalid product row for {item}: {exc}",
                )
            )
    return candidates


async def _verify_product_match(
    item: str,
    candidates: list[ProductCandidate],
) -> ProductCandidate | None:
    if not candidates:
        return None

    candidate_payload = [
        {
            "code": candidate.code,
            "brands": candidate.brands,
            "product_name": candidate.product_name,
            "brand_name": candidate.brand_name,
            "serving_size": candidate.serving_size,
            "similarity": round(candidate.similarity, 4),
        }
        for candidate in candidates
    ]
    msgs = build_product_match_prompt(item, candidate_payload)
    decision = await run_agent(
        _product_match_agent(),
        step="product.match",
        model_name=MODEL_GEMINI_FLASH_LITE,
        user_prompt=msgs[1]["content"],
        instructions=msgs[0]["content"],
    )
    if not decision.is_match or decision.confidence == "low":
        emit(
            ProductNutritionEvent(
                stage="db_match",
                outcome="rejected",
                item=item,
                detail=decision.reasoning,
            )
        )
        return None

    if decision.matched_code:
        for candidate in candidates:
            if candidate.code == decision.matched_code:
                emit(
                    ProductNutritionEvent(
                        stage="db_match",
                        outcome="accepted",
                        item=item,
                        matched_code=candidate.code,
                    )
                )
                return candidate

    best = candidates[0]
    emit(
        ProductNutritionEvent(
            stage="db_match",
            outcome="accepted",
            item=item,
            matched_code=best.code,
            detail="Verifier accepted without matched_code; using top candidate",
        )
    )
    return best


async def _lookup_product_nutrition(item: str, embedding: list[float]) -> ProductNutrition | None:
    try:
        candidates = await _lookup_db_candidates(item, embedding)
        top5 = [
            {
                "code": c.code,
                "name": c.product_name,
                "brands": c.brands,
                "similarity": round(c.similarity, 4),
            }
            for c in candidates[:5]
        ]
        emit(ProductDbCandidatesEvent(item=item, count=len(candidates), top_candidates=top5))
        match = await _verify_product_match(item, candidates)
    except Exception as exc:
        emit(
            ProductNutritionEvent(
                stage="db_lookup",
                outcome="failed",
                item=item,
                detail=str(exc),
            )
        )
        return None

    if match is None:
        return None

    return ProductNutrition(
        calories_per_100g=match.energy_kcal_100g,
        protein_per_100g=match.proteins_100g,
        fat_per_100g=match.fat_100g,
        carbs_per_100g=match.carbohydrates_100g,
        reasoning=f"Verified product DB match: {match.brand_name or match.product_name or match.code}",
        source="db",
        code=match.code,
    )


async def _fetch_web_nutrition(item: str) -> ProductNutrition:
    search_msgs = build_product_web_search_prompt(item)
    search_result = await run_agent(
        _product_search_agent(),
        step="product.search",
        model_name=MODEL_PERPLEXITY_SONAR,
        user_prompt=search_msgs[0]["content"],
        instructions=(
            "Search exhaustively for sourced per-100g nutrition facts. Prefer official labels, "
            "Open Food Facts, retailer nutrition tables, and reputable nutrition databases. "
            "Return concise prose with source URLs when available. Do not return JSON."
        ),
    )

    extract_msgs = build_product_web_extract_prompt(item, search_result)
    extract = await run_agent(
        _product_extract_agent(),
        step="product.extract",
        model_name=MODEL_GEMINI_FLASH_LITE,
        user_prompt=extract_msgs[1]["content"],
        instructions=extract_msgs[0]["content"],
    )
    if extract.confidence == "low" or not _nutrition_is_finite(extract):
        raise ProductNutritionUnavailable(
            f"Low-confidence product nutrition for {item}: {extract.reasoning}"
        )

    return ProductNutrition(
        calories_per_100g=extract.calories_per_100g,
        protein_per_100g=extract.protein_per_100g,
        fat_per_100g=extract.fat_per_100g,
        carbs_per_100g=extract.carbs_per_100g,
        sodium_mg_per_100g=extract.sodium_mg_per_100g,
        potassium_mg_per_100g=extract.potassium_mg_per_100g,
        magnesium_mg_per_100g=extract.magnesium_mg_per_100g,
        reasoning=extract.reasoning,
        source="web",
        source_url=extract.source_url,
    )


async def _write_user_generated_product(
    item: str,
    nutrition: ProductNutrition,
    embedding: list[float] | None,
) -> None:
    if _pool is None or embedding is None:
        return

    code = _generated_code(item)
    query = """
        INSERT INTO public.products (
            code,
            product_name,
            brand_name,
            energy_kcal_100g,
            proteins_100g,
            carbohydrates_100g,
            fat_100g,
            embedding
        )
        VALUES (
            %(code)s,
            %(product_name)s,
            %(brand_name)s,
            %(energy_kcal_100g)s,
            %(proteins_100g)s,
            %(carbohydrates_100g)s,
            %(fat_100g)s,
            %(embedding)s::vector
        )
        ON CONFLICT (code) DO UPDATE SET
            product_name = EXCLUDED.product_name,
            brand_name = EXCLUDED.brand_name,
            energy_kcal_100g = EXCLUDED.energy_kcal_100g,
            proteins_100g = EXCLUDED.proteins_100g,
            carbohydrates_100g = EXCLUDED.carbohydrates_100g,
            fat_100g = EXCLUDED.fat_100g,
            embedding = EXCLUDED.embedding,
            updated_at = now();
    """
    params = {
        "code": code,
        "product_name": item,
        "brand_name": item,
        "energy_kcal_100g": nutrition.calories_per_100g,
        "proteins_100g": nutrition.protein_per_100g,
        "carbohydrates_100g": nutrition.carbs_per_100g,
        "fat_100g": nutrition.fat_per_100g,
        "embedding": _vector_literal(embedding),
    }
    food_products_query = """
        INSERT INTO public.food_products (
            id,
            code,
            url,
            product_name,
            brand_name,
            energy_kcal_100g,
            proteins_100g,
            carbohydrates_100g,
            fat_100g,
            embedding
        )
        VALUES (
            %(code)s,
            %(code)s,
            'https://effort-less.de',
            %(product_name)s,
            %(brand_name)s,
            %(energy_kcal_100g)s,
            %(proteins_100g)s,
            %(carbohydrates_100g)s,
            %(fat_100g)s,
            %(embedding)s::vector
        )
        ON CONFLICT (id) DO UPDATE SET
            product_name = EXCLUDED.product_name,
            brand_name = EXCLUDED.brand_name,
            energy_kcal_100g = EXCLUDED.energy_kcal_100g,
            proteins_100g = EXCLUDED.proteins_100g,
            carbohydrates_100g = EXCLUDED.carbohydrates_100g,
            fat_100g = EXCLUDED.fat_100g,
            embedding = EXCLUDED.embedding;
    """
    try:
        async with _pool.connection() as conn:
            await asyncio.wait_for(
                conn.execute(query, params),
                timeout=PRODUCT_DB_TIMEOUT_SECONDS,
            )
            await asyncio.wait_for(
                conn.execute(food_products_query, params),
                timeout=PRODUCT_DB_TIMEOUT_SECONDS,
            )
    except Exception as exc:
        emit(
            ProductNutritionEvent(
                stage="db_writeback",
                outcome="failed",
                item=item,
                detail=str(exc),
            )
        )
        return

    emit(
        ProductNutritionEvent(
            stage="db_writeback",
            outcome="stored",
            item=item,
            matched_code=code,
        )
    )


async def get_product_nutrition(item: str) -> ProductNutrition:
    embedding: list[float] | None = None
    if _pool is None:
        emit(ErrorEvent(state="db_pool", detail="Product DB pool not initialized; falling back to web search"))
    if _pool is not None:
        try:
            emit(ProductNutritionEvent(stage="db_query", outcome="start", item=item))
            embedding = await _embed_item(item)
            db_nutrition = await _lookup_product_nutrition(item, embedding)
            if db_nutrition is not None:
                return db_nutrition
        except Exception as exc:
            emit(
                ProductNutritionEvent(
                    stage="db_lookup",
                    outcome="failed",
                    item=item,
                    detail=str(exc),
                )
            )

    web_nutrition = await _fetch_web_nutrition(item)
    await _write_user_generated_product(item, web_nutrition, embedding)
    return web_nutrition


async def estimate_product_backed_food_item(
    item: str,
    *,
    source: FoodSource,
    portion_mode: PortionMode,
    note_text: str | None = None,
) -> FoodComponent:
    nutrition, portion = await asyncio.gather(
        get_product_nutrition(item),
        estimate_food_portion(item, portion_mode, note_text=note_text),
    )
    factor = portion.grams / 100.0
    logfire.info(
        "calorie_scaling {item} cal_per_100g={cal_per_100g} grams={grams} factor={factor} -> {calories}",
        item=item,
        cal_per_100g=nutrition.calories_per_100g,
        grams=portion.grams,
        factor=round(factor, 4),
        calories=round(nutrition.calories_per_100g * factor),
    )
    return FoodComponent(
        item=item,
        calories=round(nutrition.calories_per_100g * factor),
        protein=round(nutrition.protein_per_100g * factor, 1),
        fat=round(nutrition.fat_per_100g * factor, 1),
        carbs=round(nutrition.carbs_per_100g * factor, 1),
        alcohol_units=portion.alcohol_units,
        sodium_mg=_scale_optional_per_100g(nutrition.sodium_mg_per_100g, factor),
        potassium_mg=_scale_optional_per_100g(nutrition.potassium_mg_per_100g, factor),
        magnesium_mg=_scale_optional_per_100g(nutrition.magnesium_mg_per_100g, factor),
        reasoning=f"[product {nutrition.source}] {nutrition.reasoning}; {portion.reasoning}",
        source=source,
    )
