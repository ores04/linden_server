import os

_TRUE_VALUES = {"1", "true", "yes", "on"}
_PRODUCTION_VALUES = {"prod", "production"}
_ENVIRONMENT_KEYS = ("ENVIRONMENT", "APP_ENV", "FASTAPI_ENV")


def auth_disabled() -> bool:
    return os.getenv("DISABLE_AUTH", "").strip().lower() in _TRUE_VALUES


def deployment_environment() -> str:
    for key in _ENVIRONMENT_KEYS:
        value = os.getenv(key, "").strip().lower()
        if value:
            return value
    return ""


def production_environment() -> bool:
    return deployment_environment() in _PRODUCTION_VALUES


def assert_auth_enabled_in_production() -> None:
    if auth_disabled() and production_environment():
        raise RuntimeError("DISABLE_AUTH cannot be enabled in production.")
