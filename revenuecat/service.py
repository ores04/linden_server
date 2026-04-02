import logging

from pydantic import ValidationError

from db import supabase
from models.user import AccountStatus
from revenuecat.models import RevenueCatEvent, RevenueCatEventType, RevenueCatWebhookPayload

logger = logging.getLogger(__name__)

# Maps RevenueCat event types to the account_status value to write.
# Event types absent from this map require custom logic (PRODUCT_CHANGE, TRANSFER).
_EVENT_STATUS_MAP: dict[RevenueCatEventType, AccountStatus] = {
    "INITIAL_PURCHASE": "premium",
    "RENEWAL": "premium",
    "UNCANCELLATION": "premium",
    "NON_RENEWING_PURCHASE": "premium",
    "CANCELLATION": "cancelled",
    "SUBSCRIPTION_PAUSED": "paused",
    "EXPIRATION": "expired",
    "BILLING_ISSUE": "billing_issue",
}


class RevenueCatWebhookHandler:
    """
    Processes incoming RevenueCat webhook payloads and keeps linden_public.users
    in sync with the user's subscription state.

    Each event type is handled by a dedicated method so new event types can be
    added without touching existing logic.
    """

    async def process_webhook(self, raw_payload: dict) -> None:
        """Entry point called from the router background task."""
        try:
            payload = RevenueCatWebhookPayload.model_validate(raw_payload)
        except ValidationError:
            logger.error("Failed to parse RevenueCat payload: %s", raw_payload)
            return

        event = payload.event
        logger.info(
            "Processing RevenueCat event",
            extra={"event_type": event.type, "app_user_id": event.app_user_id},
        )

        handler = self._get_handler(event.type)
        await handler(event)

    # ── Event dispatch ────────────────────────────────────────────────────────

    def _get_handler(self, event_type: RevenueCatEventType):
        if event_type in _EVENT_STATUS_MAP:
            return self._handle_status_change
        if event_type == "PRODUCT_CHANGE":
            return self._handle_product_change
        if event_type == "TRANSFER":
            return self._handle_transfer
        # Fallback — log and ignore unknown types gracefully
        return self._handle_unknown

    async def _handle_status_change(self, event: RevenueCatEvent) -> None:
        """Covers INITIAL_PURCHASE, RENEWAL, CANCELLATION, EXPIRATION, etc."""
        new_status = _EVENT_STATUS_MAP[event.type]
        await self._update_user(
            app_user_id=event.app_user_id,
            updates={
                "account_status": new_status,
                "subscription_product_id": event.product_id,
                "subscription_expires_at": (
                    event.expiration_at.isoformat() if event.expiration_at else None
                ),
            },
        )

    async def _handle_product_change(self, event: RevenueCatEvent) -> None:
        """User upgraded or downgraded — update product ID, keep status premium."""
        await self._update_user(
            app_user_id=event.app_user_id,
            updates={
                "account_status": "premium",
                "subscription_product_id": event.product_id,
                "subscription_expires_at": (
                    event.expiration_at.isoformat() if event.expiration_at else None
                ),
            },
        )

    async def _handle_transfer(self, event: RevenueCatEvent) -> None:
        """
        Subscription transferred from original_app_user_id to app_user_id.
        Move the revenuecat_app_user_id link to the new user.
        """
        # Detach from old user
        await self._update_user(
            app_user_id=event.original_app_user_id,
            updates={"revenuecat_app_user_id": None, "account_status": "free"},
        )
        # Attach to new user
        await self._update_user(
            app_user_id=event.app_user_id,
            updates={"account_status": "premium", "subscription_product_id": event.product_id},
        )

    async def _handle_unknown(self, event: RevenueCatEvent) -> None:
        logger.warning("Unhandled RevenueCat event type: %s", event.type)

    # ── Database helpers ──────────────────────────────────────────────────────

    async def _update_user(self, app_user_id: str, updates: dict) -> None:
        """
        Update a user row matched by revenuecat_app_user_id.
        Logs a warning if no matching row is found.
        """
        # Strip None values so we don't overwrite existing data with nulls
        # unless the caller explicitly wants that (e.g. TRANSFER detach).
        payload = {k: v for k, v in updates.items() if v is not None or k in _NULLABLE_FIELDS}

        try:
            response = (
                supabase.schema("linden_public")
                .table("users")
                .update(payload)
                .eq("revenuecat_app_user_id", app_user_id)
                .execute()
            )
            if not response.data:
                logger.warning(
                    "No linden_public.users row found for revenuecat_app_user_id=%s",
                    app_user_id,
                )
        except Exception:
            logger.exception(
                "Database error while updating user for revenuecat_app_user_id=%s", app_user_id
            )


# Fields that may legitimately be set to None (e.g. detaching a linked ID).
_NULLABLE_FIELDS = {"revenuecat_app_user_id", "subscription_product_id", "subscription_expires_at"}
