from datetime import datetime, timezone
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

RevenueCatEventType = Literal[
    "INITIAL_PURCHASE",
    "RENEWAL",
    "CANCELLATION",
    "UNCANCELLATION",
    "NON_RENEWING_PURCHASE",
    "SUBSCRIPTION_PAUSED",
    "EXPIRATION",
    "BILLING_ISSUE",
    "PRODUCT_CHANGE",
    "TRANSFER",
]


class RevenueCatEvent(BaseModel):
    """
    Core event object inside a RevenueCat webhook payload.

    Only the fields relevant to subscription management are declared.
    Unknown fields are silently ignored (model_config extra="ignore" default).
    """

    type: RevenueCatEventType
    app_user_id: str
    original_app_user_id: str
    product_id: str | None = None
    entitlement_ids: list[str] = Field(default_factory=list)
    # Millisecond Unix timestamps — converted to datetime via properties below
    expiration_at_ms: int | None = None
    purchased_at_ms: int | None = None
    store: str | None = None         # APP_STORE | PLAY_STORE | STRIPE | …
    environment: str | None = None   # PRODUCTION | SANDBOX

    @property
    def expiration_at(self) -> datetime | None:
        if self.expiration_at_ms is None:
            return None
        return datetime.fromtimestamp(self.expiration_at_ms / 1000, tz=timezone.utc)

    @property
    def purchased_at(self) -> datetime | None:
        if self.purchased_at_ms is None:
            return None
        return datetime.fromtimestamp(self.purchased_at_ms / 1000, tz=timezone.utc)


class RevenueCatWebhookPayload(BaseModel):
    """Top-level RevenueCat webhook body."""

    api_version: str
    event: RevenueCatEvent
