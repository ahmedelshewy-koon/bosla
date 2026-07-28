"""Customer-lifecycle filter: the shared analytics filter plus cohort knobs.

``cohort_scope`` controls how a customer's *history* (first purchase, previous
purchase, historical presence) is resolved:

- ``GLOBAL``: history uses all qualifying transactions; entity/payment filters
  scope only the current view. A customer who bought another brand before is
  NOT "new" under a brand filter.
- ``FILTERED``: history is computed inside the entity/payment filters — the UI
  must label results "New to brand/scope".
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from fastapi import Depends, Query

from app.schemas.filters import AnalyticsFilter, analytics_filter_params


class CohortScope(str, Enum):
    GLOBAL = "global"
    FILTERED = "filtered"


class LifecycleFilter(AnalyticsFilter):
    reactivation_gap_days: int = 30
    inactivity_days: int = 90
    cohort_scope: CohortScope = CohortScope.GLOBAL
    comparison_start: datetime | None = None
    comparison_end: datetime | None = None


def lifecycle_filter_params(
    f: AnalyticsFilter = Depends(analytics_filter_params),
    reactivation_gap_days: int = Query(30, ge=1, le=3650, description="فجوة العودة بالأيام"),
    inactivity_days: int = Query(90, ge=1, le=3650, description="أيام عدم النشاط"),
    cohort_scope: CohortScope = Query(CohortScope.GLOBAL),
    comparison_start: datetime | None = Query(None),
    comparison_end: datetime | None = Query(None),
) -> LifecycleFilter:
    return LifecycleFilter(
        **f.model_dump(),
        reactivation_gap_days=reactivation_gap_days,
        inactivity_days=inactivity_days,
        cohort_scope=cohort_scope,
        comparison_start=comparison_start,
        comparison_end=comparison_end,
    )
