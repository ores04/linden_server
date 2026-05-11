from unittest.mock import MagicMock

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from auth_config import assert_auth_enabled_in_production, auth_disabled
from db import supabase

assert_auth_enabled_in_production()

_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
):
    """Verify the Bearer token against Supabase and return the authenticated user."""
    assert_auth_enabled_in_production()
    if auth_disabled():
        return MagicMock(id="dev-user")
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing token")
    response = supabase.auth.get_user(credentials.credentials)
    if response is None or response.user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session token",
        )
    return response.user


def is_premium_user(token: str):
    """Check if a token is valid for a premium user."""
    return True  # TODO: query linden_public.users.account_status
