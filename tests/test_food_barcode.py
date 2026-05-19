import pytest

from auth import get_current_user
from main import app


class FakeCursor:
    def __init__(self, row):
        self.row = row

    async def fetchone(self):
        return self.row


class FakeConnection:
    def __init__(self, row=None, exc=None):
        self.row = row
        self.exc = exc
        self.query = None
        self.params = None

    async def execute(self, query, params):
        if self.exc is not None:
            raise self.exc
        self.query = query
        self.params = params
        return FakeCursor(self.row)


class FakeConnectionContext:
    def __init__(self, connection):
        self.connection = connection

    async def __aenter__(self):
        return self.connection

    async def __aexit__(self, exc_type, exc, tb):
        return None


class FakePool:
    def __init__(self, row=None, exc=None):
        self.connection_obj = FakeConnection(row=row, exc=exc)
        self.closed = False

    def connection(self):
        return FakeConnectionContext(self.connection_obj)

    async def close(self):
        self.closed = True


@pytest.fixture
def product_pool(monkeypatch):
    from calories.food import product_nutrition

    def apply(row=None, exc=None):
        pool = FakePool(row=row, exc=exc)
        monkeypatch.setattr(product_nutrition, "_pool", pool)
        return pool

    return apply


def test_barcode_lookup_returns_known_product(client, product_pool):
    pool = product_pool(
        row={
            "code": "4001234567890",
            "brands": "Linden Foods, Example",
            "product_name": "Granola",
            "brand_name": None,
            "serving_size": "1 serving",
        }
    )

    response = client.get("/v2/foods/barcode/4001234567890")

    assert response.status_code == 200
    data = response.json()
    assert data["source"] == "barcode"
    assert data["barcode"] == "4001234567890"
    assert data["brand"] == "Linden Foods"
    assert data["name"] == "Granola"
    assert data["portion_size"] == "1 serving"
    assert data["serving_options"] == ["1 serving", "100g"]
    assert data["items"] == [{"name": "Linden Foods Granola", "portion_size": "1 serving"}]
    assert data["is_recipe"] is False
    assert pool.connection_obj.params == {"barcode": "4001234567890"}
    assert "WHERE code = %(barcode)s" in pool.connection_obj.query
    assert "generic_name" not in pool.connection_obj.query
    assert "quantity" not in pool.connection_obj.query
    assert "unique_scans_n" not in pool.connection_obj.query
    assert "completeness" not in pool.connection_obj.query


def test_barcode_lookup_trims_without_losing_leading_zeroes(client, product_pool):
    pool = product_pool(
        row={
            "code": "01234565",
            "brands": None,
            "product_name": "Zero Lead Bar",
            "brand_name": "Linden Foods",
            "serving_size": None,
        }
    )

    response = client.get("/v2/foods/barcode/%2001234565%20")

    assert response.status_code == 200
    assert response.json()["barcode"] == "01234565"
    assert pool.connection_obj.params == {"barcode": "01234565"}


def test_barcode_lookup_unknown_returns_404(client, product_pool):
    product_pool(row=None)

    response = client.get("/v2/foods/barcode/4001234567890")

    assert response.status_code == 404
    assert response.json()["error"] == "product_not_found"


def test_barcode_lookup_requires_auth(product_pool):
    from fastapi.testclient import TestClient

    product_pool(row=None)
    previous_override = app.dependency_overrides.get(get_current_user)
    app.dependency_overrides.pop(get_current_user, None)
    try:
        with TestClient(app) as unauthenticated_client:
            response = unauthenticated_client.get("/v2/foods/barcode/4001234567890")
    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_current_user, None)
        else:
            app.dependency_overrides[get_current_user] = previous_override

    assert response.status_code == 401


@pytest.mark.parametrize("barcode", ["abc123", "12345", "123456789012345"])
def test_barcode_lookup_invalid_format_returns_400(client, barcode, product_pool):
    product_pool(row=None)

    response = client.get(f"/v2/foods/barcode/{barcode}")

    assert response.status_code == 400
    assert response.json()["error"] == "invalid_barcode"


def test_barcode_lookup_unavailable_pool_returns_502(client, monkeypatch):
    from calories.food import product_nutrition

    monkeypatch.setattr(product_nutrition, "_pool", None)

    response = client.get("/v2/foods/barcode/4001234567890")

    assert response.status_code == 502
    assert response.json()["error"] == "product_database_unavailable"


def test_barcode_lookup_query_failure_returns_502(client, product_pool):
    product_pool(exc=RuntimeError("database down"))

    response = client.get("/v2/foods/barcode/4001234567890")

    assert response.status_code == 502
    assert response.json()["error"] == "product_database_unavailable"


def test_barcode_lookup_works_without_optional_metadata(client, product_pool):
    product_pool(
        row={
            "code": "4001234567890",
            "brands": None,
            "product_name": "Haferflocken",
            "brand_name": None,
            "serving_size": None,
        }
    )

    response = client.get("/v2/foods/barcode/4001234567890")

    assert response.status_code == 200
    data = response.json()
    assert "brand" not in data
    assert data["name"] == "Haferflocken"
    assert data["portion_size"] == "100g"
    assert data["serving_options"] == ["100g"]
    assert data["items"] == [{"name": "Haferflocken", "portion_size": "100g"}]
