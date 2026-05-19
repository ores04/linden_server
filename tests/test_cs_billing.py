from datetime import UTC, datetime
from types import SimpleNamespace

import anyio
from fastapi.testclient import TestClient

from cs.auth import get_cs_user
from cs.billing.models import BillingPlan, IncludedQuotas, PlanPrice
from main import app


def _fake_cs_user():
    return SimpleNamespace(id="user-123", email="user@example.com")


def test_billing_usage_requires_cs_bearer_token():
    with TestClient(app) as client:
        response = client.get("/billing/usage")

    assert response.status_code == 401
    assert response.json()["detail"] == "Missing token"


def test_prefixed_billing_paths_are_available(monkeypatch):
    import cs.billing.router as billing_router

    async def fake_get_usage(owner_id):
        assert owner_id == "user-123"
        return {
            "period_start": "2026-05-01T00:00:00Z",
            "period_end": "2026-06-01T00:00:00Z",
            "screens_indexed": {"used": 30, "included": 50},
            "questions_answered": {"used": 1284, "included": 500},
            "amount_due_cents": 0,
            "currency": "EUR",
        }

    monkeypatch.setattr(billing_router.service, "get_usage", fake_get_usage)
    app.dependency_overrides[get_cs_user] = _fake_cs_user
    try:
        with TestClient(app) as client:
            response = client.get("/cs/billing/usage")
    finally:
        app.dependency_overrides.pop(get_cs_user, None)

    assert response.status_code == 200, response.text
    assert response.json()["screens_indexed"] == {"used": 30, "included": 50}


def test_checkout_session_rejects_unknown_plan():
    app.dependency_overrides[get_cs_user] = _fake_cs_user
    try:
        with TestClient(app) as client:
            response = client.post(
                "/billing/checkout-session",
                json={"plan_id": "enterprise", "billing": "yearly"},
            )
    finally:
        app.dependency_overrides.pop(get_cs_user, None)

    assert response.status_code == 422


def test_checkout_session_returns_stripe_url(monkeypatch):
    import cs.billing.router as billing_router

    async def fake_create_checkout_session(**kwargs):
        assert kwargs == {
            "owner_id": "user-123",
            "email": "user@example.com",
            "plan_id": "growth",
            "billing": "yearly",
        }
        return "https://checkout.stripe.com/c/session_test"

    monkeypatch.setattr(billing_router.service, "create_checkout_session", fake_create_checkout_session)
    app.dependency_overrides[get_cs_user] = _fake_cs_user
    try:
        with TestClient(app) as client:
            response = client.post(
                "/billing/checkout-session",
                json={"plan_id": "growth", "billing": "yearly"},
            )
    finally:
        app.dependency_overrides.pop(get_cs_user, None)

    assert response.status_code == 200, response.text
    assert response.json() == {"url": "https://checkout.stripe.com/c/session_test"}


def test_checkout_session_conflict_for_existing_subscription(monkeypatch):
    import cs.billing.router as billing_router

    async def fake_create_checkout_session(**kwargs):
        raise billing_router.service.BillingConflictError(
            "An active subscription already exists. Use the billing portal."
        )

    monkeypatch.setattr(billing_router.service, "create_checkout_session", fake_create_checkout_session)
    app.dependency_overrides[get_cs_user] = _fake_cs_user
    try:
        with TestClient(app) as client:
            response = client.post(
                "/billing/checkout-session",
                json={"plan_id": "growth", "billing": "yearly"},
            )
    finally:
        app.dependency_overrides.pop(get_cs_user, None)

    assert response.status_code == 409
    assert "billing portal" in response.json()["detail"]


def test_portal_session_requires_existing_customer(monkeypatch):
    import cs.billing.router as billing_router

    async def fake_create_portal_session(**kwargs):
        raise billing_router.service.BillingNotFoundError("No Stripe customer exists for this account.")

    monkeypatch.setattr(billing_router.service, "create_portal_session", fake_create_portal_session)
    app.dependency_overrides[get_cs_user] = _fake_cs_user
    try:
        with TestClient(app) as client:
            response = client.post("/billing/portal-session")
    finally:
        app.dependency_overrides.pop(get_cs_user, None)

    assert response.status_code == 404
    assert response.json()["detail"] == "No Stripe customer exists for this account."


def test_price_id_maps_back_to_plan_and_billing(monkeypatch):
    import cs.billing.service as billing_service

    monkeypatch.setenv("STRIPE_PRICE_GROWTH_YEARLY", "price_growth_yearly_test")

    assert billing_service.plan_and_billing_for_price("price_growth_yearly_test") == (
        "growth",
        "yearly",
    )
    assert billing_service.plan_and_billing_for_price("price_unknown") is None


def test_usage_aggregates_owner_metrics_with_default_starter_plan(monkeypatch):
    import cs.billing.service as billing_service

    async def fake_fetch_billing_account(owner_id):
        assert owner_id == "user-123"
        return None

    async def fake_fetch_owner_metrics(owner_id, period_start, period_end):
        assert owner_id == "user-123"
        return [
            {"screens_indexed": 12, "questions_answered": 200},
            {"screens_indexed": 18, "questions_answered": 1084},
        ]

    monkeypatch.setattr(billing_service, "fetch_billing_account", fake_fetch_billing_account)
    monkeypatch.setattr(billing_service, "_fetch_owner_metrics", fake_fetch_owner_metrics)
    monkeypatch.setattr(
        billing_service,
        "_current_month_bounds",
        lambda: (
            datetime(2026, 5, 1, tzinfo=UTC),
            datetime(2026, 6, 1, tzinfo=UTC),
        ),
    )

    response = anyio.run(billing_service.get_usage, "user-123")

    assert response.screens_indexed.used == 30
    assert response.screens_indexed.included == 50
    assert response.questions_answered.used == 1284
    assert response.questions_answered.included == 500
    assert response.amount_due_cents == 0
    assert response.currency == "EUR"


def test_plan_catalog_is_sanitized_and_marks_current_plan(monkeypatch):
    import cs.billing.service as billing_service

    async def fake_fetch_billing_account(owner_id):
        return {
            "owner_id": owner_id,
            "subscription_status": "active",
            "plan_id": "growth",
            "billing": "yearly",
        }

    async def fake_price_for_plan(plan_id, billing):
        return PlanPrice(billing=billing, unit_amount_cents=1000, currency="EUR")

    monkeypatch.setattr(billing_service, "fetch_billing_account", fake_fetch_billing_account)
    monkeypatch.setattr(billing_service, "_price_for_plan", fake_price_for_plan)

    plans = anyio.run(billing_service.get_plan_catalog, "user-123")
    growth = next(plan for plan in plans if plan.id == "growth")

    assert growth.current is True
    assert growth.included.screens_indexed == 500
    assert growth.prices[0].unit_amount_cents == 1000
    assert "price" not in growth.model_dump()
    assert "stripe_price_id" not in growth.model_dump_json()


def test_ensure_billing_account_reuses_existing_customer(monkeypatch):
    import cs.billing.service as billing_service

    account = {"owner_id": "user-123", "stripe_customer_id": "cus_existing"}

    async def fake_fetch_billing_account(owner_id):
        return account

    def fail_create_customer(*args, **kwargs):
        raise AssertionError("Stripe customer should not be created twice.")

    monkeypatch.setattr(billing_service, "fetch_billing_account", fake_fetch_billing_account)
    monkeypatch.setattr(billing_service.stripe.Customer, "create", fail_create_customer)

    async def run_test():
        return await billing_service.ensure_billing_account(
            owner_id="user-123",
            email="user@example.com",
        )

    response = anyio.run(run_test)

    assert response == account


def test_webhook_rejects_missing_signature():
    with TestClient(app) as client:
        response = client.post("/stripe/webhook", content=b"{}")

    assert response.status_code == 400
    assert response.json()["detail"] == "Missing Stripe-Signature header"


def test_webhook_rejects_invalid_signature(monkeypatch):
    import cs.billing.router as billing_router

    def fake_construct_event(*args, **kwargs):
        raise ValueError("bad signature")

    monkeypatch.setattr(billing_router.service.stripe.Webhook, "construct_event", fake_construct_event)

    with TestClient(app) as client:
        response = client.post(
            "/stripe/webhook",
            content=b"{}",
            headers={"stripe-signature": "sig"},
        )

    assert response.status_code == 400
    assert "Webhook Error: bad signature" in response.json()["detail"]


def test_webhook_noops_duplicate_event(monkeypatch):
    import cs.billing.router as billing_router

    async def fake_has_processed(event_id):
        assert event_id == "evt_123"
        return True

    async def fail_sync_subscription(*args, **kwargs):
        raise AssertionError("Duplicate event should not be handled.")

    monkeypatch.setattr(
        billing_router.service.stripe.Webhook,
        "construct_event",
        lambda *args, **kwargs: {
            "id": "evt_123",
            "type": "customer.subscription.updated",
            "data": {"object": {"id": "sub_123"}},
        },
    )
    monkeypatch.setattr(billing_router.service, "has_processed_stripe_event", fake_has_processed)
    monkeypatch.setattr(billing_router.service, "sync_subscription", fail_sync_subscription)

    with TestClient(app) as client:
        response = client.post(
            "/stripe/webhook",
            content=b"{}",
            headers={"stripe-signature": "sig"},
        )

    assert response.status_code == 200, response.text
    assert response.json() == {"received": True}


def test_webhook_records_unhandled_verified_event(monkeypatch):
    import cs.billing.router as billing_router

    recorded = []

    async def fake_has_processed(event_id):
        return False

    async def fake_record(event_id, event_type):
        recorded.append((event_id, event_type))

    monkeypatch.setattr(
        billing_router.service.stripe.Webhook,
        "construct_event",
        lambda *args, **kwargs: {
            "id": "evt_unhandled",
            "type": "customer.created",
            "data": {"object": {"id": "cus_123"}},
        },
    )
    monkeypatch.setattr(billing_router.service, "has_processed_stripe_event", fake_has_processed)
    monkeypatch.setattr(billing_router.service, "record_processed_stripe_event", fake_record)

    with TestClient(app) as client:
        response = client.post(
            "/stripe/webhook",
            content=b"{}",
            headers={"stripe-signature": "sig"},
        )

    assert response.status_code == 200, response.text
    assert response.json() == {"received": True}
    assert recorded == [("evt_unhandled", "customer.created")]


def test_sync_subscription_maps_price_to_plan_and_updates_account(monkeypatch):
    import cs.billing.service as billing_service

    rows = []
    monkeypatch.setenv("STRIPE_PRICE_GROWTH_YEARLY", "price_growth_yearly_test")

    async def fake_fetch_by_customer(customer_id):
        assert customer_id == "cus_123"
        return {"owner_id": "user-123"}

    async def fake_upsert(row):
        rows.append(row)

    monkeypatch.setattr(billing_service, "_fetch_billing_account_by_customer", fake_fetch_by_customer)
    monkeypatch.setattr(billing_service, "upsert_billing_account", fake_upsert)

    subscription = {
        "id": "sub_123",
        "customer": "cus_123",
        "status": "active",
        "current_period_start": 1777593600,
        "current_period_end": 1780272000,
        "items": {"data": [{"price": {"id": "price_growth_yearly_test"}}]},
    }

    anyio.run(billing_service.sync_subscription, subscription)

    assert rows[0]["owner_id"] == "user-123"
    assert rows[0]["stripe_subscription_id"] == "sub_123"
    assert rows[0]["plan_id"] == "growth"
    assert rows[0]["billing"] == "yearly"
    assert rows[0]["subscription_status"] == "active"


def test_invoice_payment_failed_updates_amount_due(monkeypatch):
    import cs.billing.service as billing_service

    rows = []

    async def fake_fetch(subscription_id, customer_id):
        assert subscription_id == "sub_123"
        assert customer_id == "cus_123"
        return {"owner_id": "user-123"}

    async def fake_upsert(row):
        rows.append(row)

    monkeypatch.setattr(billing_service, "_fetch_billing_account_by_subscription_or_customer", fake_fetch)
    monkeypatch.setattr(billing_service, "upsert_billing_account", fake_upsert)

    invoice = {
        "id": "in_123",
        "subscription": "sub_123",
        "customer": "cus_123",
        "amount_due": 3850,
        "currency": "eur",
    }

    anyio.run(billing_service.mark_invoice_payment_failed, invoice)

    assert rows[0]["owner_id"] == "user-123"
    assert rows[0]["latest_invoice_id"] == "in_123"
    assert rows[0]["last_payment_status"] == "payment_failed"
    assert rows[0]["amount_due_cents"] == 3850
    assert rows[0]["currency"] == "EUR"


def test_current_plan_defaults_to_starter_when_no_subscription(monkeypatch):
    import cs.billing.service as billing_service

    async def fake_fetch_billing_account(owner_id):
        return None

    async def fake_build_plan(plan_id, *, current):
        return BillingPlan(
            id=plan_id,
            name="Starter",
            included=IncludedQuotas(screens_indexed=50, questions_answered=500),
            current=current,
        )

    monkeypatch.setattr(billing_service, "fetch_billing_account", fake_fetch_billing_account)
    monkeypatch.setattr(billing_service, "_build_plan", fake_build_plan)

    plan = anyio.run(billing_service.get_current_plan, "user-123")

    assert plan.id == "starter"
    assert plan.current is True
    assert plan.status == "inactive"
