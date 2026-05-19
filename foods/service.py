from __future__ import annotations

import asyncio
import re
from typing import Any

from pydantic import BaseModel

from calories.food import product_nutrition
from foods.models import BarcodeFoodItem, BarcodeLookupResponse
from log_events import ErrorEvent, ProductNutritionEvent, emit


_BARCODE_RE = re.compile(r"^\d{6,14}$")


class BarcodeProductRow(BaseModel):
    code: str
    brands: str | None = None
    product_name: str | None = None
    brand_name: str | None = None
    serving_size: str | None = None


class BarcodeLookupError(RuntimeError):
    def __init__(self, status_code: int, error: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.error = error
        self.message = message


def normalize_barcode(raw_barcode: str) -> str:
    barcode = raw_barcode.strip()
    if not barcode or _BARCODE_RE.fullmatch(barcode) is None:
        raise BarcodeLookupError(
            400,
            "invalid_barcode",
            "Barcode must be 6 to 14 digits.",
        )
    return barcode


async def lookup_barcode_food(raw_barcode: str) -> BarcodeLookupResponse:
    barcode = normalize_barcode(raw_barcode)
    row = await _fetch_product_row(barcode)
    if row is None:
        raise BarcodeLookupError(
            404,
            "product_not_found",
            f"No product found for barcode {barcode}",
        )
    return _row_to_response(barcode, row)


async def _fetch_product_row(barcode: str) -> BarcodeProductRow | None:
    if product_nutrition._pool is None:
        emit(
            ProductNutritionEvent(
                stage="barcode_lookup",
                outcome="unavailable",
                matched_code=barcode,
                detail="Product DB pool not initialized",
            )
        )
        raise BarcodeLookupError(
            502,
            "product_database_unavailable",
            "Product database is not reachable.",
        )

    query = """
        SELECT
            code,
            brands,
            product_name,
            brand_name,
            serving_size
        FROM public.food_products
        WHERE code = %(barcode)s
        ORDER BY
            product_name IS NULL,
            product_name
        LIMIT 1;
    """
    try:
        async with product_nutrition._pool.connection() as conn:
            cursor = await asyncio.wait_for(
                conn.execute(query, {"barcode": barcode}),
                timeout=product_nutrition.PRODUCT_DB_TIMEOUT_SECONDS,
            )
            data = await asyncio.wait_for(
                cursor.fetchone(),
                timeout=product_nutrition.PRODUCT_DB_TIMEOUT_SECONDS,
            )
    except Exception as exc:
        emit(ErrorEvent(state="barcode_lookup", detail=str(exc)))
        raise BarcodeLookupError(
            502,
            "product_database_unavailable",
            "Product database is not reachable.",
        ) from exc

    if data is None:
        emit(ProductNutritionEvent(stage="barcode_lookup", outcome="not_found", matched_code=barcode))
        return None

    return BarcodeProductRow.model_validate(data)


def _row_to_response(barcode: str, row: BarcodeProductRow) -> BarcodeLookupResponse:
    name = _clean(row.product_name)
    if name is None:
        raise BarcodeLookupError(
            404,
            "product_not_found",
            f"No usable product name found for barcode {barcode}",
        )

    brand = _clean(row.brand_name) or _first_brand(row.brands)
    portion_size = _portion_size(row)
    item_name = _item_name(brand, name)
    emit(ProductNutritionEvent(stage="barcode_lookup", outcome="found", item=item_name, matched_code=barcode))

    return BarcodeLookupResponse(
        barcode=barcode,
        brand=brand,
        name=name,
        portion_size=portion_size,
        serving_options=_serving_options(row, portion_size),
        items=[
            BarcodeFoodItem(
                name=item_name,
                portion_size=portion_size,
            )
        ],
    )


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned or None


def _first_brand(brands: str | None) -> str | None:
    if brands is None:
        return None
    for brand in brands.split(","):
        cleaned = _clean(brand)
        if cleaned:
            return cleaned
    return None


def _portion_size(row: BarcodeProductRow) -> str:
    return _clean(row.serving_size) or "100g"


def _item_name(brand: str | None, name: str) -> str:
    if brand is None or brand.lower() in name.lower():
        return name
    return f"{brand} {name}"


def _serving_options(row: BarcodeProductRow, portion_size: str) -> list[str]:
    options = [
        portion_size,
        _clean(row.serving_size),
        "100g",
    ]
    deduped: list[str] = []
    seen: set[str] = set()
    for option in options:
        if option is None:
            continue
        key = option.strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        deduped.append(option)
    return deduped
