import pytest

from auth_config import assert_auth_enabled_in_production


def test_auth_disable_is_rejected_in_production(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DISABLE_AUTH", "1")

    with pytest.raises(RuntimeError, match="DISABLE_AUTH cannot be enabled"):
        assert_auth_enabled_in_production()


def test_auth_disable_is_allowed_outside_production(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "local")
    monkeypatch.setenv("DISABLE_AUTH", "true")

    assert_auth_enabled_in_production() is None
