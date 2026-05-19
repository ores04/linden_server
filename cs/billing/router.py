from fastapi import APIRouter, Depends, HTTPException, Request, status

from cs.auth import get_cs_user
from cs.billing.models import (
    BillingPlanEnvelope,
    BillingPlansEnvelope,
    BillingUsageResponse,
    BillingUrlResponse,
    CheckoutSessionRequest,
    WebhookAckResponse,
)
from cs.billing import service

router = APIRouter(tags=["billing"])


@router.get("/billing/usage", response_model=BillingUsageResponse)
@router.get("/cs/billing/usage", response_model=BillingUsageResponse)
async def get_billing_usage(user=Depends(get_cs_user)) -> BillingUsageResponse:
    return await service.get_usage(str(user.id))


@router.get("/billing/plan", response_model=BillingPlanEnvelope)
@router.get("/cs/billing/plan", response_model=BillingPlanEnvelope)
async def get_billing_plan(user=Depends(get_cs_user)) -> BillingPlanEnvelope:
    return BillingPlanEnvelope(plan=await service.get_current_plan(str(user.id)))


@router.get("/billing/plans", response_model=BillingPlansEnvelope)
@router.get("/cs/billing/plans", response_model=BillingPlansEnvelope)
async def get_billing_plans(user=Depends(get_cs_user)) -> BillingPlansEnvelope:
    return BillingPlansEnvelope(plans=await service.get_plan_catalog(str(user.id)))


@router.post("/billing/checkout-session", response_model=BillingUrlResponse)
@router.post("/cs/billing/checkout-session", response_model=BillingUrlResponse)
async def create_billing_checkout_session(
    body: CheckoutSessionRequest,
    user=Depends(get_cs_user),
) -> BillingUrlResponse:
    try:
        url = await service.create_checkout_session(
            owner_id=str(user.id),
            email=getattr(user, "email", None),
            plan_id=body.plan_id,
            billing=body.billing,
        )
    except service.BillingConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except service.BillingNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except service.BillingConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc
    return BillingUrlResponse(url=url)


@router.post("/billing/portal-session", response_model=BillingUrlResponse)
@router.post("/cs/billing/portal-session", response_model=BillingUrlResponse)
async def create_billing_portal_session(user=Depends(get_cs_user)) -> BillingUrlResponse:
    try:
        url = await service.create_portal_session(owner_id=str(user.id))
    except service.BillingNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except service.BillingConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc
    return BillingUrlResponse(url=url)


@router.post("/stripe/webhook", response_model=WebhookAckResponse)
async def handle_stripe_webhook(request: Request) -> WebhookAckResponse:
    payload = await request.body()
    signature = request.headers.get("stripe-signature")
    if not signature:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing Stripe-Signature header",
        )

    try:
        service.configure_stripe()
        event = service.stripe.Webhook.construct_event(
            payload,
            signature,
            service._required_env("STRIPE_WEBHOOK_SECRET"),
        )
    except Exception as exc:
        message = str(exc) or "Invalid webhook signature"
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Webhook Error: {message}",
        ) from exc

    event_id = service._get(event, "id")
    event_type = service._get(event, "type")
    if event_id and await service.has_processed_stripe_event(str(event_id)):
        return WebhookAckResponse()

    data = service._get(service._get(event, "data") or {}, "object")
    if event_type == "checkout.session.completed":
        await service.handle_checkout_completed(data)
    elif event_type in {"customer.subscription.created", "customer.subscription.updated"}:
        await service.sync_subscription(data)
    elif event_type == "customer.subscription.deleted":
        await service.mark_subscription_canceled(data)
    elif event_type == "invoice.paid":
        await service.mark_invoice_paid(data)
    elif event_type == "invoice.payment_failed":
        await service.mark_invoice_payment_failed(data)

    if event_id and event_type:
        await service.record_processed_stripe_event(str(event_id), str(event_type))
    return WebhookAckResponse()
