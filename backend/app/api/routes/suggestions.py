from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_store_writer
from app.database.session import get_db
from app.models.user import User
from app.schemas.common import ok
from app.schemas.filters import AnalyticsFilter, analytics_filter_params
from app.schemas.suggestions import SuggestionActionRequest
from app.services import suggestions_service

router = APIRouter()


@router.get("")
def list_suggestions(
    include_handled: bool = Query(False),
    limit: int = Query(suggestions_service.DEFAULT_LIMIT, ge=1, le=100),
    f: AnalyticsFilter = Depends(analytics_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(suggestions_service.suggestions(db, f, include_handled, limit))


@router.post("/{product_name}/action")
def act_on_suggestion(
    product_name: str,
    body: SuggestionActionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_store_writer),
):
    return ok(suggestions_service.set_action(db, product_name, body.status, body.note, user.id))
