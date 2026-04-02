import logging
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends

from revenuecat.security import verify_revenuecat_webhook
from revenuecat.service import RevenueCatWebhookHandler

logger = logging.getLogger(__name__)

router = APIRouter(tags=["revenuecat"])

_webhook_handler = RevenueCatWebhookHandler()


@router.post("/webhook")
async def handle_revenuecat_webhook(
    background_tasks: BackgroundTasks,
    verified_payload: dict[str, Any] = Depends(verify_revenuecat_webhook),
) -> dict[str, bool]:
    """
    Receive and acknowledge RevenueCat webhook events.

    Supported event types:
    - INITIAL_PURCHASE / RENEWAL / UNCANCELLATION / NON_RENEWING_PURCHASE → premium
    - CANCELLATION → cancelled
    - SUBSCRIPTION_PAUSED → paused
    - EXPIRATION → expired
    - BILLING_ISSUE → billing_issue
    - PRODUCT_CHANGE → updates product, keeps premium
    - TRANSFER → reassigns subscription between users

    Authorization is verified via the dependency before this handler runs.
    Processing is dispatched to a background task so RevenueCat receives
    a fast 200 acknowledgment.
    """
    event = verified_payload.get("event", {})
    logger.info(
        "Received RevenueCat webhook",
        extra={
            "event_type": event.get("type", "UNKNOWN"),
            "app_user_id": event.get("app_user_id", "UNKNOWN"),
        },
    )

    background_tasks.add_task(_webhook_handler.process_webhook, verified_payload)

    return {"received": True}
