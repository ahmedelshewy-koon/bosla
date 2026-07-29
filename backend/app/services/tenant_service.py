from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog


def audit_tenant_change(
    db: Session,
    *,
    actor_user_id: int,
    action: str,
    entity_type: str,
    entity_id: int,
    changes: dict[str, Any],
) -> None:
    """Append a secret-free record to the existing immutable audit trail."""
    db.add(
        AuditLog(
            user_id=actor_user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            audit_metadata={"changes": changes},
        )
    )
