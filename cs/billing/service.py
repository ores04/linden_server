import asyncio
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import stripe

from cs.billing.models import (
    BillingInterval,
    BillingPlan,
    BillingUsageResponse,
    IncludedQuotas,
    PlanId,
    PlanPrice,
    UsageBucket,
)
from cs.supabase_client import get_supabase_client

STRIPE_API_VERSION = "2026-04-22.dahlia"
DEFAULT_CURRENCY = "EUR"
ACTIVE_SUBSCRIPTION_STATUSES = {"active", "trialing", "past_due"}
CHECKOUT_BLOCKING_STATUSES = {"active", "trialing"}


@dataclass(frozen=True)
class PlanSpec:
    id: PlanId
    name: str
    screens_indexed: int
    questions_answered: int


PLAN_SPECS: dict[PlanId, PlanSpec] = {
    "starter": PlanSpec("starter", "Starter", 50, 500),
    "growth": PlanSpec("growth", "Growth", 500, 5000),
    "business": PlanSpec("business", "Business", 5000, 50000),
}

PRICE_ENV_KEYS: dict[tuple[PlanId, BillingInterval], str] = {
    ("starter", "monthly"): "STRIPE_PRICE_STARTER_MONTHLY",
    ("starter", "yearly"): "STRIPE_PRICE_STARTER_YEARLY",
    ("growth", "monthly"): "STRIPE_PRICE_GROWTH_MONTHLY",
    ("growth", "yearly"): "STRIPE_PRICE_GROWTH_YEARLY",
    ("business", "monthly"): "STRIPE_PRICE_BUSINESS_MONTHLY",
    ("business", "yearly"): "STRIPE_PRICE_BUSINESS_YEARLY",
}


class BillingConfigurationError(RuntimeError):
    pass


class BillingConflictError(RuntimeError):
    pass


class BillingNotFoundError(RuntimeError):
    pass


def configure_stripe() -> None:
    stripe.api_key = _required_env("STRIPE_SECRET_KEY")
    stripe.api_version = STRIPE_API_VERSION


def price_id_for(plan_id: PlanId, billing: BillingInterval, *, required: bool = True) -> str | None:
    env_key = PRICE_ENV_KEYS[(plan_id, billing)]
    value = os.getenv(env_key, "").strip()
    if value:
        return value
    if required:
        raise BillingConfigurationError(f"{env_key} must be configured.")
    return None


def plan_and_billing_for_price(price_id: str | None) -> tuple[PlanId, BillingInterval] | None:
    if not price_id:
        return None
    for key, env_key in PRICE_ENV_KEYS.items():
        if os.getenv(env_key, "").strip() == price_id:
            return key
    return None


async def get_usage(owner_id: str) -> BillingUsageResponse:
    period_start, period_end = _current_month_bounds()
    account, metrics = await asyncio.gather(
        fetch_billing_account(owner_id),
        _fetch_owner_metrics(owner_id, period_start, period_end),
    )
    plan_id = _effective_plan_id(account)
    spec = PLAN_SPECS[plan_id]

    screens_used = sum(int(row.get("screens_indexed") or 0) for row in metrics)
    questions_used = sum(int(row.get("questions_answered") or 0) for row in metrics)
    amount_due = int((account or {}).get("amount_due_cents") or 0)
    currency = str((account or {}).get("currency") or DEFAULT_CURRENCY).upper()

    return BillingUsageResponse(
        period_start=period_start,
        period_end=period_end,
        screens_indexed=UsageBucket(used=screens_used, included=spec.screens_indexed),
        questions_answered=UsageBucket(used=questions_used, included=spec.questions_answered),
        amount_due_cents=amount_due,
        currency=currency,
    )


async def get_current_plan(owner_id: str) -> BillingPlan:
    account = await fetch_billing_account(owner_id)
    plan_id = _effective_plan_id(account)
    plan = await _build_plan(plan_id, current=True)
    if account:
        billing = account.get("billing")
        if billing in ("monthly", "yearly"):
            plan.billing = billing
        plan.status = account.get("subscription_status") or "inactive"
        plan.current_period_start = _parse_datetime(account.get("current_period_start"))
        plan.current_period_end = _parse_datetime(account.get("current_period_end"))
    else:
        plan.status = "inactive"
    return plan


async def get_plan_catalog(owner_id: str) -> list[BillingPlan]:
    account = await fetch_billing_account(owner_id)
    current_plan_id = _effective_plan_id(account)
    return [
        await _build_plan(plan_id, current=plan_id == current_plan_id)
        for plan_id in ("starter", "growth", "business")
    ]


async def create_checkout_session(
    *,
    owner_id: str,
    email: str | None,
    plan_id: PlanId,
    billing: BillingInterval,
) -> str:
    configure_stripe()
    account = await ensure_billing_account(owner_id=owner_id, email=email)
    status = str(account.get("subscription_status") or "")
    if status in CHECKOUT_BLOCKING_STATUSES:
        raise BillingConflictError("An active subscription already exists. Use the billing portal.")

    customer_id = account.get("stripe_customer_id")
    if not customer_id:
        raise BillingNotFoundError("Stripe customer was not created.")

    price_id = price_id_for(plan_id, billing)
    frontend_origin = _required_env("FRONTEND_ORIGIN").rstrip("/")
    metadata = {"owner_id": owner_id, "plan_id": plan_id, "billing": billing}

    def _create() -> Any:
        return stripe.checkout.Session.create(
            mode="subscription",
            customer=customer_id,
            line_items=[{"price": price_id, "quantity": 1}],
            client_reference_id=owner_id,
            metadata=metadata,
            subscription_data={"metadata": metadata},
            success_url=(
                f"{frontend_origin}/billing?checkout=success"
                "&session_id={CHECKOUT_SESSION_ID}"
            ),
            cancel_url=f"{frontend_origin}/billing?checkout=cancelled",
        )

    session = await asyncio.to_thread(_create)
    url = _get(session, "url")
    if not url:
        raise BillingConfigurationError("Stripe did not return a Checkout Session URL.")
    return str(url)


async def create_portal_session(*, owner_id: str) -> str:
    configure_stripe()
    account = await fetch_billing_account(owner_id)
    customer_id = (account or {}).get("stripe_customer_id")
    if not customer_id:
        raise BillingNotFoundError("No Stripe customer exists for this account.")

    frontend_origin = _required_env("FRONTEND_ORIGIN").rstrip("/")

    def _create() -> Any:
        return stripe.billing_portal.Session.create(
            customer=customer_id,
            return_url=f"{frontend_origin}/billing",
        )

    session = await asyncio.to_thread(_create)
    url = _get(session, "url")
    if not url:
        raise BillingConfigurationError("Stripe did not return a Portal Session URL.")
    return str(url)


async def ensure_billing_account(*, owner_id: str, email: str | None) -> dict[str, Any]:
    account = await fetch_billing_account(owner_id)
    if account and account.get("stripe_customer_id"):
        return account

    configure_stripe()

    def _create_customer() -> Any:
        return stripe.Customer.create(email=email, metadata={"owner_id": owner_id})

    customer = await asyncio.to_thread(_create_customer)
    customer_id = _get(customer, "id")
    if not customer_id:
        raise BillingConfigurationError("Stripe did not return a Customer ID.")

    row = {
        "owner_id": owner_id,
        "stripe_customer_id": str(customer_id),
        "subscription_status": (account or {}).get("subscription_status") or "inactive",
        "plan_id": (account or {}).get("plan_id") or "starter",
        "currency": (account or {}).get("currency") or DEFAULT_CURRENCY,
        "amount_due_cents": (account or {}).get("amount_due_cents") or 0,
    }
    await upsert_billing_account(row)
    return await fetch_billing_account(owner_id) or row


async def fetch_billing_account(owner_id: str) -> dict[str, Any] | None:
    def _query() -> dict[str, Any] | None:
        result = (
            get_supabase_client()
            .table("billing_accounts")
            .select("*")
            .eq("owner_id", owner_id)
            .limit(1)
            .execute()
        )
        rows = result.data or []
        return rows[0] if rows else None

    return await asyncio.to_thread(_query)


async def upsert_billing_account(row: dict[str, Any]) -> None:
    clean_row = {key: value for key, value in row.items() if value is not None}
    clean_row["updated_at"] = datetime.now(UTC).isoformat()

    def _query() -> None:
        get_supabase_client().table("billing_accounts").upsert(
            clean_row,
            on_conflict="owner_id",
        ).execute()

    await asyncio.to_thread(_query)


async def has_processed_stripe_event(event_id: str) -> bool:
    def _query() -> bool:
        result = (
            get_supabase_client()
            .table("stripe_events")
            .select("id")
            .eq("id", event_id)
            .limit(1)
            .execute()
        )
        return bool(result.data or [])

    return await asyncio.to_thread(_query)


async def record_processed_stripe_event(event_id: str, event_type: str) -> None:
    def _query() -> None:
        get_supabase_client().table("stripe_events").upsert(
            {"id": event_id, "type": event_type},
            on_conflict="id",
        ).execute()

    await asyncio.to_thread(_query)


async def handle_checkout_completed(session: Any) -> None:
    owner_id = _metadata_value(session, "owner_id") or _get(session, "client_reference_id")
    customer_id = _get(session, "customer")
    subscription_id = _get(session, "subscription")
    plan_id = _metadata_value(session, "plan_id")
    billing = _metadata_value(session, "billing")

    if subscription_id:
        subscription = await _retrieve_subscription(str(subscription_id))
        await sync_subscription(subscription)
        return

    if owner_id and customer_id:
        row: dict[str, Any] = {
            "owner_id": str(owner_id),
            "stripe_customer_id": str(customer_id),
            "subscription_status": "checkout_completed",
        }
        if plan_id in PLAN_SPECS:
            row["plan_id"] = plan_id
        if billing in ("monthly", "yearly"):
            row["billing"] = billing
        await upsert_billing_account(row)


async def sync_subscription(subscription: Any) -> None:
    subscription_id = _get(subscription, "id")
    customer_id = _get(subscription, "customer")
    owner_id = _metadata_value(subscription, "owner_id")
    if not owner_id and customer_id:
        account = await _fetch_billing_account_by_customer(str(customer_id))
        owner_id = (account or {}).get("owner_id")
    if not owner_id:
        return

    price_id = _subscription_price_id(subscription)
    mapped = plan_and_billing_for_price(price_id)
    row: dict[str, Any] = {
        "owner_id": str(owner_id),
        "stripe_customer_id": str(customer_id) if customer_id else None,
        "stripe_subscription_id": str(subscription_id) if subscription_id else None,
        "subscription_status": _get(subscription, "status"),
        "stripe_price_id": price_id,
        "current_period_start": _timestamp_to_datetime(_get(subscription, "current_period_start")),
        "current_period_end": _timestamp_to_datetime(_get(subscription, "current_period_end")),
    }
    if mapped:
        row["plan_id"], row["billing"] = mapped
    await upsert_billing_account(row)


async def mark_subscription_canceled(subscription: Any) -> None:
    await sync_subscription(subscription)
    subscription_id = _get(subscription, "id")
    customer_id = _get(subscription, "customer")
    account = await _fetch_billing_account_by_subscription_or_customer(subscription_id, customer_id)
    if not account:
        return
    await upsert_billing_account(
        {
            "owner_id": account["owner_id"],
            "stripe_subscription_id": str(subscription_id) if subscription_id else None,
            "subscription_status": "canceled",
            "current_period_end": _timestamp_to_datetime(_get(subscription, "current_period_end")),
        }
    )


async def mark_invoice_paid(invoice: Any) -> None:
    await _update_invoice_state(invoice, payment_status="paid", amount_due_cents=0)


async def mark_invoice_payment_failed(invoice: Any) -> None:
    amount = _get(invoice, "amount_remaining")
    if amount is None:
        amount = _get(invoice, "amount_due")
    await _update_invoice_state(
        invoice,
        payment_status="payment_failed",
        amount_due_cents=int(amount or 0),
    )


async def _update_invoice_state(invoice: Any, *, payment_status: str, amount_due_cents: int) -> None:
    subscription_id = _invoice_subscription_id(invoice)
    customer_id = _get(invoice, "customer")
    account = await _fetch_billing_account_by_subscription_or_customer(subscription_id, customer_id)
    if not account:
        return
    await upsert_billing_account(
        {
            "owner_id": account["owner_id"],
            "latest_invoice_id": _get(invoice, "id"),
            "last_payment_status": payment_status,
            "amount_due_cents": amount_due_cents,
            "currency": str(_get(invoice, "currency") or DEFAULT_CURRENCY).upper(),
        }
    )


async def _retrieve_subscription(subscription_id: str) -> Any:
    configure_stripe()

    def _retrieve() -> Any:
        return stripe.Subscription.retrieve(subscription_id, expand=["items.data.price"])

    return await asyncio.to_thread(_retrieve)


async def _fetch_billing_account_by_customer(customer_id: str) -> dict[str, Any] | None:
    def _query() -> dict[str, Any] | None:
        result = (
            get_supabase_client()
            .table("billing_accounts")
            .select("*")
            .eq("stripe_customer_id", customer_id)
            .limit(1)
            .execute()
        )
        rows = result.data or []
        return rows[0] if rows else None

    return await asyncio.to_thread(_query)


async def _fetch_billing_account_by_subscription(subscription_id: str) -> dict[str, Any] | None:
    def _query() -> dict[str, Any] | None:
        result = (
            get_supabase_client()
            .table("billing_accounts")
            .select("*")
            .eq("stripe_subscription_id", subscription_id)
            .limit(1)
            .execute()
        )
        rows = result.data or []
        return rows[0] if rows else None

    return await asyncio.to_thread(_query)


async def _fetch_billing_account_by_subscription_or_customer(
    subscription_id: Any,
    customer_id: Any,
) -> dict[str, Any] | None:
    if subscription_id:
        account = await _fetch_billing_account_by_subscription(str(subscription_id))
        if account:
            return account
    if customer_id:
        return await _fetch_billing_account_by_customer(str(customer_id))
    return None


async def _fetch_owner_metrics(
    owner_id: str,
    period_start: datetime,
    period_end: datetime,
) -> list[dict[str, Any]]:
    def _query() -> list[dict[str, Any]]:
        client = get_supabase_client()
        projects = (
            client.table("projects")
            .select("id")
            .eq("owner_id", owner_id)
            .execute()
            .data
            or []
        )
        project_ids = [str(row["id"]) for row in projects if row.get("id") is not None]
        if not project_ids:
            return []
        response = (
            client.table("project_metrics")
            .select("screens_indexed,questions_answered")
            .in_("project_id", project_ids)
            .gte("period_start", period_start.isoformat())
            .lt("period_start", period_end.isoformat())
            .execute()
        )
        return response.data or []

    return await asyncio.to_thread(_query)


async def _build_plan(plan_id: PlanId, *, current: bool) -> BillingPlan:
    spec = PLAN_SPECS[plan_id]
    prices = [
        await _price_for_plan(plan_id, "monthly"),
        await _price_for_plan(plan_id, "yearly"),
    ]
    return BillingPlan(
        id=plan_id,
        name=spec.name,
        included=IncludedQuotas(
            screens_indexed=spec.screens_indexed,
            questions_answered=spec.questions_answered,
        ),
        prices=prices,
        current=current,
    )


async def _price_for_plan(plan_id: PlanId, billing: BillingInterval) -> PlanPrice:
    price_id = price_id_for(plan_id, billing, required=False)
    if not price_id:
        return PlanPrice(billing=billing)

    configure_stripe()

    def _retrieve() -> Any:
        return stripe.Price.retrieve(price_id)

    price = await asyncio.to_thread(_retrieve)
    currency = _get(price, "currency")
    return PlanPrice(
        billing=billing,
        unit_amount_cents=_get(price, "unit_amount"),
        currency=str(currency).upper() if currency else None,
    )


def _effective_plan_id(account: dict[str, Any] | None) -> PlanId:
    plan_id = (account or {}).get("plan_id")
    status = str((account or {}).get("subscription_status") or "")
    if plan_id in PLAN_SPECS and status in ACTIVE_SUBSCRIPTION_STATUSES:
        return plan_id
    return "starter"


def _current_month_bounds(now: datetime | None = None) -> tuple[datetime, datetime]:
    now = now or datetime.now(UTC)
    start = datetime(now.year, now.month, 1, tzinfo=UTC)
    if now.month == 12:
        end = datetime(now.year + 1, 1, 1, tzinfo=UTC)
    else:
        end = datetime(now.year, now.month + 1, 1, tzinfo=UTC)
    return start, end


def _required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise BillingConfigurationError(f"{name} must be configured.")
    return value


def _get(obj: Any, key: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _metadata_value(obj: Any, key: str) -> str | None:
    metadata = _get(obj, "metadata") or {}
    value = _get(metadata, key)
    return str(value) if value is not None else None


def _subscription_price_id(subscription: Any) -> str | None:
    items = _get(subscription, "items") or {}
    data = _get(items, "data") or []
    if not data:
        return None
    price = _get(data[0], "price") or {}
    price_id = _get(price, "id")
    return str(price_id) if price_id is not None else None


def _invoice_subscription_id(invoice: Any) -> str | None:
    subscription_id = _get(invoice, "subscription")
    if subscription_id:
        return str(subscription_id)
    parent = _get(invoice, "parent") or {}
    details = _get(parent, "subscription_details") or {}
    subscription_id = _get(details, "subscription")
    return str(subscription_id) if subscription_id else None


def _timestamp_to_datetime(value: Any) -> datetime | None:
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(int(value), tz=UTC)
    except (TypeError, ValueError, OSError):
        return None


def _parse_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
