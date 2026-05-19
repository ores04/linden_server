from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

PlanId = Literal["starter", "growth", "business"]
BillingInterval = Literal["monthly", "yearly"]


class IncludedQuotas(BaseModel):
    screens_indexed: int
    questions_answered: int


class UsageBucket(BaseModel):
    used: int = 0
    included: int


class BillingUsageResponse(BaseModel):
    period_start: datetime
    period_end: datetime
    screens_indexed: UsageBucket
    questions_answered: UsageBucket
    amount_due_cents: int = 0
    currency: str = "EUR"


class PlanPrice(BaseModel):
    billing: BillingInterval
    unit_amount_cents: int | None = None
    currency: str | None = None


class BillingPlan(BaseModel):
    id: PlanId
    name: str
    included: IncludedQuotas
    prices: list[PlanPrice] = []
    billing: BillingInterval | None = None
    status: str | None = None
    current: bool = False
    current_period_start: datetime | None = None
    current_period_end: datetime | None = None


class BillingPlanEnvelope(BaseModel):
    plan: BillingPlan


class BillingPlansEnvelope(BaseModel):
    plans: list[BillingPlan]


class CheckoutSessionRequest(BaseModel):
    plan_id: PlanId
    billing: BillingInterval


class BillingUrlResponse(BaseModel):
    url: str


class WebhookAckResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    received: bool = True
