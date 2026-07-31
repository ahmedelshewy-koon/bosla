from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.audit_taxonomy import AuditResult
from app.services.audit_service import AuditService


def audit_tenant_change(
    db: Session,
    *,
    actor_user_id: int,
    action: str,
    entity_type: str,
    entity_id: int,
    changes: dict[str, Any],
    organization_id: int | None = None,
) -> None:
    """Append a secret-free record to the existing immutable audit trail."""
    AuditService.record(
        db, event_type=action, actor_id=actor_user_id, organization_id=organization_id,
        entity_type=entity_type, entity_id=entity_id, result=AuditResult.SUCCESS,
        metadata={"changes": changes},
    )
