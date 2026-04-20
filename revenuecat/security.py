import os

from fastapi import HTTPException, Request, status

# Set this in your environment to the authorization key configured in the
# RevenueCat dashboard under Project Settings → Webhooks → Authorization header.
_WEBHOOK_SECRET = os.getenv("REVENUECAT_WEBHOOK_SECRET")


async def verify_revenuecat_webhook(request: Request) -> dict:
    """
    FastAPI dependency that validates the RevenueCat webhook Authorization header
    and returns the parsed JSON body.

    RevenueCat sends the configured secret verbatim in the Authorization header.
    Raises HTTP 401 if the header is missing or does not match.
    """
    if not _WEBHOOK_SECRET:
        raise RuntimeError(
            "REVENUECAT_WEBHOOK_SECRET is not set. "
            "Configure it in the RevenueCat dashboard and add it to your environment."
        )

    authorization = request.headers.get("Authorization")
    token = authorization.removeprefix("Bearer ") if authorization else None
    if not token or token != _WEBHOOK_SECRET:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing RevenueCat webhook authorization",
        )

    return await request.json()
