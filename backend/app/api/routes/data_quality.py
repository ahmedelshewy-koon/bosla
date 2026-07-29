from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_store_writer
from app.core.exceptions import NotFoundError
from app.database.session import get_db
from app.models.data_quality import DataQualityIssue
from app.models.user import User
from app.schemas.common import ok
from app.schemas.filters import AnalyticsFilter, analytics_filter_params
from app.schemas.imports import IssueUpdateRequest
from app.services import data_quality_summary as dqs

router = APIRouter()


@router.get("/summary")
def summary(f: AnalyticsFilter = Depends(analytics_filter_params),
            db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok({"kpis": dqs.summary(db, f), "charts": dqs.charts(db, f)})


@router.get("/issues")
def issues(
    severity: str | None = Query(None),
    field_name: str | None = Query(None),
    issue_type: str | None = Query(None),
    search: str | None = Query(None),
    only_unresolved: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    f: AnalyticsFilter = Depends(analytics_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(dqs.issues(db, f, severity, field_name, issue_type, search, only_unresolved, page, page_size))


@router.patch("/issues/{issue_id}")
def update_issue(issue_id: int, body: IssueUpdateRequest,
                 db: Session = Depends(get_db), user: User = Depends(require_store_writer)):
    issue = db.get(DataQualityIssue, issue_id)
    if not issue:
        raise NotFoundError("لم يتم العثور على المشكلة.", "Issue not found.")
    if body.is_resolved is not None:
        issue.is_resolved = body.is_resolved
        issue.resolved_by = user.id
        issue.resolved_at = datetime.now(timezone.utc) if body.is_resolved else None
    if body.resolution_note is not None:
        issue.resolution_note = body.resolution_note
    db.commit()
    return ok({"id": issue.id, "is_resolved": issue.is_resolved})
