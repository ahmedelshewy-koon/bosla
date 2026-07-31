"""Central Audit Trail write + read service (Phase 7, section 5).

``AuditService.record`` is the only place an ``AuditLog`` row is ever
constructed for new code. It resolves category/severity from the taxonomy,
sanitizes metadata, and captures request correlation (ip/user-agent/request
id) consistently — no route or helper should build an ``AuditLog`` "by hand"
going forward. There is deliberately no update/delete method: audit rows are
immutable, and the only way to extend history is to record a new event.

Transactional policy (documented per section 5): an audit row is written in
the *same* database transaction as the business operation it describes and
shares its commit/rollback — the strongest guarantee available (they succeed
or fail atomically together) — so no special-case retry/guarantee logic is
needed on top. The one thing that must never break the primary operation is
the *security-alert evaluation* that runs after recording (a detection-rule
bug is a lesser concern than the write itself), so that step alone is
isolated in a try/except.
"""

from __future__ import annotations

import logging

from fastapi import Request
from sqlalchemy import Select, false, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.core.audit_taxonomy import AuditResult, AuditSeverity, classify
from app.core.logging_config import request_id_var
from app.core.metadata_sanitizer import sanitize_metadata
from app.core.permissions import AuditScope
from app.core.request_security import client_ip
from app.models.audit_log import AuditLog
from app.models.tenant import Organization, Store
from app.models.user import User
from app.schemas.audit import AuditEventFilter

logger = logging.getLogger("bosla.audit")

# Full metadata is bounded by the sanitizer already; this caps how much of it
# rides along in *list* rows (section 11: list responses stay small — full
# sanitized metadata is only ever returned by the detail endpoint).
_LIST_METADATA_PREVIEW_KEYS = 6


class AuditService:
    @staticmethod
    def record(
        db: Session,
        *,
        event_type: str,
        actor_id: int | None,
        target_user_id: int | None = None,
        organization_id: int | None = None,
        store_id: int | None = None,
        entity_type: str = "system",
        entity_id: int | None = None,
        result: AuditResult = AuditResult.SUCCESS,
        severity: AuditSeverity | None = None,
        metadata: dict | None = None,
        request: Request | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        request_id: str | None = None,
        session_id: str | None = None,
    ) -> AuditLog:
        category, resolved_severity = classify(event_type, result)
        if severity is not None:
            resolved_severity = severity

        if request is not None:
            ip_address = ip_address or client_ip(request)
            user_agent = user_agent or request.headers.get("user-agent")
        request_id = request_id or (request_id_var.get() or None)

        event = AuditLog(
            user_id=actor_id,
            target_user_id=target_user_id,
            organization_id=organization_id,
            store_id=store_id,
            action=event_type,
            category=category.value,
            entity_type=entity_type,
            entity_id=entity_id,
            severity=resolved_severity.value,
            result=result.value,
            ip_address=ip_address,
            user_agent=(user_agent or "")[:512] or None,
            request_id=request_id,
            session_id=session_id,
            audit_metadata=sanitize_metadata(metadata),
        )
        db.add(event)
        # Autoflush is disabled project-wide (see database/session.py), so the
        # row's id would otherwise stay unset for the rest of this request —
        # explicit flush (no commit) is the established pattern here for
        # exactly this need (see invitation_service.issue_invitation).
        db.flush()

        try:
            from app.services import security_alert_service

            security_alert_service.evaluate(db, event)
        except Exception:  # noqa: BLE001 - a detection-rule bug must never break the write
            logger.exception(
                "security alert evaluation failed",
                extra={"extra_fields": {"event_type": event_type}},
            )

        return event


# --------------------------------------------------------------------------- #
# Scope resolution for data queries (distinct from the coarse permission gate
# in ``app.api.audit_deps`` — this expands "which orgs/stores may this user
# see events for", including stores that belong to an org the user
# administers, per section 8: "Organization Admin ... across stores within
# their organization").
# --------------------------------------------------------------------------- #
def resolve_visible_scope(db: Session, scope: AuditScope) -> tuple[frozenset[int], frozenset[int]]:
    """Returns (visible_organization_ids, visible_store_ids)."""
    if scope.is_global_admin:
        return frozenset(), frozenset()  # unrestricted — caller checks is_global_admin first
    store_ids = set(scope.store_ids)
    if scope.organization_ids:
        expanded = db.execute(
            select(Store.id).where(Store.organization_id.in_(scope.organization_ids))
        ).scalars()
        store_ids |= set(expanded)
    return frozenset(scope.organization_ids), frozenset(store_ids)


def _apply_scope(stmt: Select, scope: AuditScope, org_ids: frozenset[int], store_ids: frozenset[int]) -> Select:
    if scope.is_global_admin:
        return stmt
    conditions = []
    if org_ids:
        conditions.append(AuditLog.organization_id.in_(org_ids))
    if store_ids:
        conditions.append(AuditLog.store_id.in_(store_ids))
    if not conditions:
        return stmt.where(false())  # denied elsewhere already, but never leak rows
    return stmt.where(or_(*conditions))


def _apply_filters(stmt: Select, f: AuditEventFilter) -> Select:
    if f.date_from:
        stmt = stmt.where(AuditLog.created_at >= f.date_from)
    if f.date_to:
        stmt = stmt.where(AuditLog.created_at <= f.date_to)
    if f.event_type:
        stmt = stmt.where(AuditLog.action == f.event_type)
    if f.category:
        stmt = stmt.where(AuditLog.category == f.category)
    if f.severity:
        stmt = stmt.where(AuditLog.severity == f.severity)
    if f.result:
        stmt = stmt.where(AuditLog.result == f.result)
    if f.actor_user_id:
        stmt = stmt.where(AuditLog.user_id == f.actor_user_id)
    if f.target_user_id:
        stmt = stmt.where(AuditLog.target_user_id == f.target_user_id)
    if f.entity_type:
        stmt = stmt.where(AuditLog.entity_type == f.entity_type)
    if f.entity_id is not None:
        stmt = stmt.where(AuditLog.entity_id == f.entity_id)
    if f.request_id:
        stmt = stmt.where(AuditLog.request_id == f.request_id)
    return stmt


def _apply_search(stmt: Select, search: str | None, actor, target, org, store) -> Select:
    if not search:
        return stmt
    needle = f"%{search.strip().lower()}%"
    return stmt.where(or_(
        func.lower(actor.name).like(needle),
        func.lower(actor.email).like(needle),
        func.lower(target.name).like(needle),
        func.lower(target.email).like(needle),
        func.lower(AuditLog.action).like(needle),
        func.lower(AuditLog.request_id).like(needle),
        func.lower(org.name).like(needle),
        func.lower(store.name).like(needle),
    ))


def _actor_summary(user: User | None) -> dict | None:
    if user is None:
        return None
    return {"id": user.id, "name": user.name, "email": user.email}


def _metadata_preview(metadata: dict | None) -> dict | None:
    if not metadata:
        return None
    items = list(metadata.items())[:_LIST_METADATA_PREVIEW_KEYS]
    preview = dict(items)
    if len(metadata) > _LIST_METADATA_PREVIEW_KEYS:
        preview["__more__"] = len(metadata) - _LIST_METADATA_PREVIEW_KEYS
    return preview


def _scoped_filtered_query(db: Session, scope: AuditScope, f: AuditEventFilter) -> Select:
    """The single query-building path shared by list/export, so the two can
    never drift (section 9's explicit requirement)."""
    org_ids, store_ids = resolve_visible_scope(db, scope)
    if not scope.is_global_admin:
        if f.organization_id is not None and f.organization_id not in org_ids:
            from app.core.exceptions import ForbiddenError
            raise ForbiddenError(
                "لا تملك صلاحية عرض أحداث هذه المنظمة.", "You cannot view events for this organization.",
            )
        if f.store_id is not None and f.store_id not in store_ids:
            from app.core.exceptions import ForbiddenError
            raise ForbiddenError(
                "لا تملك صلاحية عرض أحداث هذا المتجر.", "You cannot view events for this store.",
            )

    actor = aliased(User)
    target = aliased(User)
    org = aliased(Organization)
    store = aliased(Store)

    base = (
        select(AuditLog, actor, target, org, store)
        .outerjoin(actor, actor.id == AuditLog.user_id)
        .outerjoin(target, target.id == AuditLog.target_user_id)
        .outerjoin(org, org.id == AuditLog.organization_id)
        .outerjoin(store, store.id == AuditLog.store_id)
    )
    base = _apply_scope(base, scope, org_ids, store_ids)
    base = _apply_filters(base, f)
    base = _apply_search(base, f.search, actor, target, org, store)
    if f.organization_id is not None:
        base = base.where(AuditLog.organization_id == f.organization_id)
    if f.store_id is not None:
        base = base.where(AuditLog.store_id == f.store_id)
    return base


def list_events(
    db: Session, scope: AuditScope, f: AuditEventFilter,
) -> tuple[list[dict], int]:
    """Two queries total: one COUNT, one paginated SELECT with outer-joined
    actor/target/organization/store summaries (no N+1 regardless of page
    size). Filters requiring org/store scope resolution add at most one more
    (store-expansion) query for organization admins — see
    ``resolve_visible_scope``."""
    base = _scoped_filtered_query(db, scope, f)
    total = db.execute(select(func.count()).select_from(base.with_only_columns(AuditLog.id).subquery())).scalar_one()

    sort_column = {
        "created_at": AuditLog.created_at, "severity": AuditLog.severity,
        "result": AuditLog.result, "event_type": AuditLog.action, "category": AuditLog.category,
    }[f.sort_by]
    order = sort_column.asc() if f.sort_order == "asc" else sort_column.desc()
    rows = db.execute(
        base.order_by(order, AuditLog.id.desc())
        .offset((f.page - 1) * f.page_size).limit(f.page_size)
    ).all()

    items = [_list_row(event, actor_row, target_row, org_row, store_row, full_metadata=False)
             for event, actor_row, target_row, org_row, store_row in rows]
    return items, total


# A sync export is a "small/filtered workload" per exports.py's own convention
# — larger reports belong on a background job, not built in this phase.
EXPORT_ROW_CAP = 10_000


def export_events(db: Session, scope: AuditScope, f: AuditEventFilter) -> list[dict]:
    """Same scope/filter path as ``list_events`` (never a second
    implementation), unpaginated up to ``EXPORT_ROW_CAP``, full sanitized
    metadata included per row."""
    base = _scoped_filtered_query(db, scope, f)
    rows = db.execute(
        base.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(EXPORT_ROW_CAP)
    ).all()
    return [_list_row(event, actor_row, target_row, org_row, store_row, full_metadata=True)
            for event, actor_row, target_row, org_row, store_row in rows]


def _list_row(event, actor_row, target_row, org_row, store_row, *, full_metadata: bool) -> dict:
    return {
        "id": event.id,
        "event_type": event.action,
        "category": event.category,
        "severity": event.severity,
        "result": event.result,
        "actor": _actor_summary(actor_row),
        "target": _actor_summary(target_row),
        "organization": {"id": org_row.id, "name": org_row.name} if org_row else None,
        "store": {"id": store_row.id, "name": store_row.name} if store_row else None,
        "entity_type": event.entity_type,
        "entity_id": event.entity_id,
        "ip_address": event.ip_address,
        "request_id": event.request_id,
        "created_at": event.created_at,
        **(
            {"metadata": event.audit_metadata}
            if full_metadata else
            {"metadata_preview": _metadata_preview(event.audit_metadata)}
        ),
    }


def get_event_detail(db: Session, scope: AuditScope, event_id: int) -> dict | None:
    """Three bounded queries: the event (+ joined summaries), events sharing
    its request id, and events sharing its entity — never proportional to
    total table size."""
    org_ids, store_ids = resolve_visible_scope(db, scope)

    actor = aliased(User)
    target = aliased(User)
    org = aliased(Organization)
    store = aliased(Store)
    stmt = (
        select(AuditLog, actor, target, org, store)
        .outerjoin(actor, actor.id == AuditLog.user_id)
        .outerjoin(target, target.id == AuditLog.target_user_id)
        .outerjoin(org, org.id == AuditLog.organization_id)
        .outerjoin(store, store.id == AuditLog.store_id)
        .where(AuditLog.id == event_id)
    )
    stmt = _apply_scope(stmt, scope, org_ids, store_ids)
    row = db.execute(stmt).first()
    if row is None:
        return None
    event, actor_row, target_row, org_row, store_row = row

    related_by_request: list[dict] = []
    if event.request_id:
        related_rows = db.execute(
            select(AuditLog.id, AuditLog.action, AuditLog.created_at)
            .where(AuditLog.request_id == event.request_id, AuditLog.id != event.id)
            .order_by(AuditLog.created_at.asc()).limit(20)
        ).all()
        related_by_request = [{"id": r.id, "event_type": r.action, "created_at": r.created_at} for r in related_rows]

    related_by_entity: list[dict] = []
    if event.entity_id is not None:
        related_rows = db.execute(
            select(AuditLog.id, AuditLog.action, AuditLog.created_at)
            .where(
                AuditLog.entity_type == event.entity_type,
                AuditLog.entity_id == event.entity_id,
                AuditLog.id != event.id,
            )
            .order_by(AuditLog.created_at.desc()).limit(20)
        ).all()
        related_by_entity = [{"id": r.id, "event_type": r.action, "created_at": r.created_at} for r in related_rows]

    return {
        "id": event.id,
        "event_type": event.action,
        "category": event.category,
        "severity": event.severity,
        "result": event.result,
        "actor": _actor_summary(actor_row),
        "target": _actor_summary(target_row),
        "organization": {"id": org_row.id, "name": org_row.name} if org_row else None,
        "store": {"id": store_row.id, "name": store_row.name} if store_row else None,
        "entity_type": event.entity_type,
        "entity_id": event.entity_id,
        "ip_address": event.ip_address,
        "user_agent": event.user_agent,
        "request_id": event.request_id,
        "session_id": event.session_id,
        "created_at": event.created_at,
        "metadata": event.audit_metadata,
        "related_by_request_id": related_by_request,
        "related_by_entity": related_by_entity,
    }


def get_summary(db: Session, scope: AuditScope, f: AuditEventFilter) -> dict:
    """A handful of bounded aggregate queries (never per-row)."""
    org_ids, store_ids = resolve_visible_scope(db, scope)
    base = select(AuditLog)
    base = _apply_scope(base, scope, org_ids, store_ids)
    if f.date_from:
        base = base.where(AuditLog.created_at >= f.date_from)
    if f.date_to:
        base = base.where(AuditLog.created_at <= f.date_to)
    if f.organization_id is not None:
        base = base.where(AuditLog.organization_id == f.organization_id)
    if f.store_id is not None:
        base = base.where(AuditLog.store_id == f.store_id)

    scoped_ids = select(base.with_only_columns(AuditLog.id).subquery())

    def count_where(*conditions) -> int:
        stmt = select(func.count()).select_from(
            select(AuditLog.id).where(AuditLog.id.in_(scoped_ids), *conditions).subquery()
        )
        return db.execute(stmt).scalar_one()

    total = count_where()
    critical = count_where(AuditLog.severity == "critical")
    blocked = count_where(AuditLog.result == "blocked")
    failed_logins = count_where(AuditLog.action == "login_failed")
    permission_changes = count_where(AuditLog.action.in_([
        "membership_role_changed", "store_membership_role_changed",
    ]))
    data_exports = count_where(AuditLog.action == "data_exported")
    admin_store_access = count_where(AuditLog.action == "admin_store_access")

    top_event_types = db.execute(
        select(AuditLog.action, func.count().label("n"))
        .where(AuditLog.id.in_(scoped_ids))
        .group_by(AuditLog.action).order_by(func.count().desc()).limit(10)
    ).all()

    top_actors = db.execute(
        select(AuditLog.user_id, func.count().label("n"))
        .where(AuditLog.id.in_(scoped_ids), AuditLog.user_id.isnot(None))
        .group_by(AuditLog.user_id).order_by(func.count().desc()).limit(10)
    ).all()
    actor_ids = [row.user_id for row in top_actors]
    actor_names = (
        {u.id: u.name for u in db.execute(select(User).where(User.id.in_(actor_ids))).scalars()}
        if actor_ids else {}
    )

    daily_trend = db.execute(
        select(func.date(AuditLog.created_at).label("day"), func.count().label("n"))
        .where(AuditLog.id.in_(scoped_ids))
        .group_by(func.date(AuditLog.created_at)).order_by(func.date(AuditLog.created_at))
    ).all()

    return {
        "total_events": total,
        "critical_events": critical,
        "blocked_actions": blocked,
        "failed_logins": failed_logins,
        "permission_changes": permission_changes,
        "data_exports": data_exports,
        "admin_store_access": admin_store_access,
        "top_event_types": [{"event_type": r.action, "count": r.n} for r in top_event_types],
        "top_actors": [{"user_id": r.user_id, "name": actor_names.get(r.user_id), "count": r.n} for r in top_actors],
        "daily_trend": [{"day": str(r.day), "count": r.n} for r in daily_trend],
    }
