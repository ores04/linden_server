import os
from unittest.mock import MagicMock

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from cs.supabase_client import get_cs_anon_client

_DISABLE_AUTH = os.getenv("DISABLE_AUTH", "").lower() in ("1", "true", "yes")
_bearer = HTTPBearer(auto_error=False)


async def get_cs_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
):
    """Verify the Bearer token against the CS Supabase project."""
    if _DISABLE_AUTH:
        return MagicMock(id="dev-user")
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing token")
    response = get_cs_anon_client().auth.get_user(credentials.credentials)
    if response is None or response.user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session token",
        )
    return response.user
