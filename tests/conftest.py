import os
from unittest.mock import MagicMock, patch

import pytest

# Stub out environment variables and the Supabase client before any app module
# is imported. This prevents db.py from crashing on missing env vars.
_env_patch = patch.dict(os.environ, {
    "SUPABASE_URL": "https://test.supabase.co",
    "SUPABASE_SERVICE_ROLE_KEY": "test-service-role-key",
    "DISABLE_AUTH": "false",
    "OPENROUTER_API_KEY": "test-openrouter-key",
    "DATABASE_URL": "postgresql://test:test@127.0.0.1:1/test",
    "DISABLE_PRODUCT_DB": "true",
    "REVENUECAT_WEBHOOK_SECRET": "test-revenuecat-secret",
    "NOTION_API_KEY": "test-notion-key",
    "NOTION_ISSUES_DATA_SOURCE_ID": "test-data-source-id",
    "NOTION_VERSION": "2026-03-11",
    "STRIPE_SECRET_KEY": "sk_test_123",
    "STRIPE_WEBHOOK_SECRET": "whsec_test",
    "FRONTEND_ORIGIN": "https://example.com",
    "STRIPE_PRICE_STARTER_MONTHLY": "price_starter_monthly",
    "STRIPE_PRICE_STARTER_YEARLY": "price_starter_yearly",
    "STRIPE_PRICE_GROWTH_MONTHLY": "price_growth_monthly",
    "STRIPE_PRICE_GROWTH_YEARLY": "price_growth_yearly",
    "STRIPE_PRICE_BUSINESS_MONTHLY": "price_business_monthly",
    "STRIPE_PRICE_BUSINESS_YEARLY": "price_business_yearly",
})
_supabase_patch = patch("supabase.create_client", return_value=MagicMock())

_env_patch.start()
_supabase_patch.start()

# Now it is safe to import app modules.
from auth import get_current_user  # noqa: E402
from main import app  # noqa: E402


def _fake_user():
    """Stub that bypasses Supabase auth for all tests."""
    return MagicMock()


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    app.dependency_overrides[get_current_user] = _fake_user
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
