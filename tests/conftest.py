import os
from unittest.mock import MagicMock, patch

import pytest

# Stub out environment variables and the Supabase client before any app module
# is imported. This prevents db.py from crashing on missing env vars.
_env_patch = patch.dict(os.environ, {
    "SUPABASE_URL": "https://test.supabase.co",
    "SUPABASE_SERVICE_ROLE_KEY": "test-service-role-key",
    "OPENROUTER_API_KEY": "test-openrouter-key",
    "REVENUECAT_WEBHOOK_SECRET": "test-revenuecat-secret",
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
