"""Request/response schemas for the GA4 OAuth reporting integration.

Kept separate from ``schemas/integrations.py`` (which stays generic across
every provider) because GA4's connected state carries several provider-
specific fields. ``GA4StatusOut`` is the one and only shape returned for GA4
status — it is exhaustively safe (no token/secret field exists on it, so
there is nothing to accidentally serialize).
"""

from __future__ import annotations

from datetime import date, datetime

from fastapi import Query
from pydantic import BaseModel, Field, model_validator


class GA4StatusOut(BaseModel):
    provider: str = "ga4"
    status: str
    enabled: bool
    google_subject_id: str | None
    google_account_email: str | None
    ga4_account_id: str | None
    ga4_property_id: str | None
    ga4_property_name: str | None
    site_domain: str | None
    last_tested_at: datetime | None
    last_success_at: datetime | None
    last_sync_at: datetime | None
    last_error: str | None
    updated_at: datetime | None


class GA4PropertyOption(BaseModel):
    account_id: str
    account_name: str
    property_id: str
    property_name: str
    site_domain: str | None
    suggested: bool


class GA4SelectPropertyRequest(BaseModel):
    account_id: str = Field(min_length=1)
    property_id: str = Field(min_length=1)


class GA4TestResult(BaseModel):
    provider: str = "ga4"
    ok: bool
    status: str
    tested_at: datetime
    message_code: str


# --------------------------------------------------------------------------- #
# Site Analytics reports
# --------------------------------------------------------------------------- #
def site_analytics_filter_params(
    date_from: date = Query(..., description="بداية الفترة"),
    date_to: date = Query(..., description="نهاية الفترة"),
    compare: bool = Query(False, description="مقارنة بالفترة السابقة"),
) -> "SiteAnalyticsFilter":
    return SiteAnalyticsFilter(date_from=date_from, date_to=date_to, compare=compare)


class SiteAnalyticsFilter(BaseModel):
    date_from: date
    date_to: date
    compare: bool = False

    @model_validator(mode="after")
    def validate_window(self) -> "SiteAnalyticsFilter":
        if self.date_from > self.date_to:
            raise ValueError("date_from must not be after date_to")
        if (self.date_to - self.date_from).days > 366:
            raise ValueError("GA4 report window cannot exceed 366 days")
        return self


class MetricComparison(BaseModel):
    current: float
    previous: float | None = None
    difference: float | None = None
    growth_pct: float | None = None


class OverviewOut(BaseModel):
    date_from: date
    date_to: date
    compare: bool
    users: MetricComparison
    new_users: MetricComparison
    sessions: MetricComparison
    engagement_rate: MetricComparison
    views: MetricComparison


class RealtimeOut(BaseModel):
    active_users: int


class GA4Row(BaseModel):
    dimensions: dict[str, str]
    metrics: dict[str, float]


class FunnelStep(BaseModel):
    name: str
    event_name: str
    count: int
    drop_off_pct: float | None


class PurchasesRevenueOut(BaseModel):
    date_from: date
    date_to: date
    compare: bool
    transactions: MetricComparison
    revenue: MetricComparison
    average_revenue: MetricComparison


class ReconciledOrder(BaseModel):
    order_number: str
    bosla_total: float | None
    ga4_revenue: float | None
    difference: float | None
    source_medium: str | None


class ReconciliationOut(BaseModel):
    date_from: date
    date_to: date
    matched_count: int
    missing_from_ga4_count: int
    missing_from_bosla_count: int
    revenue_diff_count: int
    matched: list[ReconciledOrder]
    missing_from_ga4: list[ReconciledOrder]
    missing_from_bosla: list[ReconciledOrder]
    conversion_by_source: list[GA4Row]
