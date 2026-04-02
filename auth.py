import os

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from supabase import Client, create_client

_supabase: Client = create_client(
    os.environ["SUPABASE_URL"],
    os.environ["SUPABASE_API_KEY"],
)

_bearer = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
):
    """Verify the Bearer token against Supabase and return the authenticated user."""
    response = _supabase.auth.get_user(credentials.credentials)
    if response is None or response.user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session token",
        )
    return response.user


def is_premium_user(token: str):
    """Check if a token is valid for a premium user."""
    return True # Change when actually impleemted TODO