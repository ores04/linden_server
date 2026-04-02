from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

# Mirrors the linden_public.account_status enum in the database.
AccountStatus = Literal["free", "premium", "cancelled", "paused", "billing_issue", "expired"]


class User(BaseModel):
    """
    Represents a row in linden_public.users.

    Linked 1-to-1 with auth.users via `id`.
    Created automatically when a new auth user signs up (see on_auth_user_created trigger).
    """

    id: UUID
    phone_number: str | None = None
    account_status: AccountStatus = "free"
    revenuecat_app_user_id: str | None = None
    subscription_product_id: str | None = None
    subscription_expires_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
