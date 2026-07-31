"""Import orchestration: storage, preview, mapping, validation, persistence.

The backend is the single source of truth (section 46): parsing, validation,
aggregation, customer classification and analytics all happen here.
"""

from __future__ import annotations

import dataclasses
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy import update as sa_update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.constants import (
    DEFAULT_STATUS_MAP,
    DuplicateAction,
    ImportStatus,
    ImportSourceType,
    OrderStatus,
)
from app.core.store_scope import current_store_id
from app.core.exceptions import (
    DuplicateImportError,
    NotFoundError,
    ValidationAppError,
)
from app.core.audit_taxonomy import AuditResult
from app.services.audit_service import AuditService
from app.models.customer import Customer
from app.models.data_quality import DataQualityIssue
from app.models.imports import Import
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.source_row import SourceRow
from app.models.status_mapping import StatusMapping
from app.services import excel_parser, fingerprint, upload_guard
from app.services.column_mapper import suggest_mapping, validate_manual_mapping
from app.services.processing_pipeline import ProcessingResult, run_pipeline

# Legacy .xls (OLE2) is intentionally unsupported: openpyxl only reads Office
# Open XML (.xlsx). Users get bilingual guidance to re-save as .xlsx.
ALLOWED_EXT = {"xlsx", "csv"}
REJECTED_LEGACY_EXT = {"xls", "xlsb", "xlsm"}
ALLOWED_MIME = {
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.ms-excel",
    "text/csv",
    "application/csv",
    "application/octet-stream",  # browsers often send this for xlsx
    "text/plain",
}


# --------------------------------------------------------------------------- #
# Storage helpers (path-traversal safe)
# --------------------------------------------------------------------------- #
def _upload_dir() -> Path:
    d = Path(settings.UPLOAD_DIR)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _safe_stored_name(original: str) -> str:
    ext = Path(original).suffix.lower().lstrip(".")
    if ext not in ALLOWED_EXT:
        ext = "bin"
    return f"{uuid.uuid4().hex}.{ext}"


def stored_path(stored_filename: str) -> Path:
    # Reject any attempt at path traversal.
    name = os.path.basename(stored_filename)
    return _upload_dir() / name


# --------------------------------------------------------------------------- #
# Upload + validation
# --------------------------------------------------------------------------- #
def save_upload(db: Session, file: UploadFile, user_id: int | None) -> tuple[Import, Import | None]:
    ext = Path(file.filename or "").suffix.lower().lstrip(".")
    if ext in REJECTED_LEGACY_EXT:
        raise ValidationAppError(
            "صيغ Excel القديمة (xls/xlsb/xlsm) غير مدعومة. "
            "افتح الملف في Excel واحفظه بصيغة xlsx ثم أعد الرفع.",
            "Legacy Excel formats (xls/xlsb/xlsm) are not supported. "
            "Open the file in Excel, save it as .xlsx, and upload again.",
            code="IMPORT_LEGACY_XLS",
        )
    if ext not in ALLOWED_EXT:
        raise ValidationAppError(
            "نوع الملف غير مدعوم. الأنواع المسموحة: xlsx و csv.",
            "Unsupported file type. Allowed types: xlsx and csv.",
            code="IMPORT_BAD_EXTENSION",
        )
    if file.content_type and file.content_type not in ALLOWED_MIME:
        # Warn-only: extension already validated; some browsers mislabel MIME.
        pass

    stored = _safe_stored_name(file.filename or "upload")
    dest = stored_path(stored)

    size = 0
    with open(dest, "wb") as out:
        while True:
            chunk = file.file.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if size > settings.max_upload_size_bytes:
                out.close()
                dest.unlink(missing_ok=True)
                raise ValidationAppError(
                    f"حجم الملف يتجاوز الحد الأقصى ({settings.MAX_UPLOAD_SIZE_MB} ميجابايت).",
                    "File too large.", code="IMPORT_TOO_LARGE",
                )
            out.write(chunk)

    # Content must match the claimed extension (magic bytes, zip-bomb guard).
    try:
        upload_guard.verify_upload(dest, ext)
    except Exception:
        dest.unlink(missing_ok=True)
        raise

    file_hash_value = fingerprint.file_hash(str(dest))
    imp = Import(
        store_id=current_store_id(),
        original_filename=file.filename or stored,
        stored_filename=stored,
        file_hash=file_hash_value,
        file_size=size,
        file_type=ext,
        source_type=ImportSourceType.MANUAL_UPLOAD.value,
        status=ImportStatus.UPLOADED.value,
        created_by=user_id,
    )
    db.add(imp)
    db.flush()

    # Clear earlier unfinished attempts at the same file so drafts don't pile up.
    superseded = _supersede_stale_drafts(db, file_hash_value, user_id, keep_id=imp.id)

    duplicate = fingerprint.find_duplicate(db, file_hash_value, exclude_id=imp.id)
    _audit(db, user_id, "import_uploaded", "import", imp.id,
           {"filename": imp.original_filename, "size": size,
            "duplicate_of": duplicate.id if duplicate else None,
            "superseded_drafts": superseded})
    db.commit()
    return imp, duplicate


def get_import(db: Session, import_id: int) -> Import:
    imp = db.get(Import, import_id)
    if not imp or imp.deleted_at is not None:
        raise NotFoundError("لم يتم العثور على عملية الاستيراد.", "Import not found.")
    return imp


def list_sheets(db: Session, import_id: int) -> list[dict]:
    imp = get_import(db, import_id)
    path = stored_path(imp.stored_filename)
    if not path.exists():
        raise NotFoundError("ملف الاستيراد غير موجود على الخادم.", "Stored file missing.")
    sheets = excel_parser.list_sheets(str(path), imp.original_filename)
    return [{"name": s.name, "rows": s.n_rows, "cols": s.n_cols} for s in sheets]


def preview(db: Session, import_id: int, sheet_name: str | None, header_row: int | None, limit: int = 50) -> dict:
    imp = get_import(db, import_id)
    path = stored_path(imp.stored_filename)
    data = excel_parser.preview_sheet(str(path), imp.original_filename, sheet_name, header_row, limit)
    suggestion = suggest_mapping(data["headers"], data["samples"])
    imp.sheet_name = data["sheet_name"]
    imp.header_row = data["header_row_excel"]
    imp.status = ImportStatus.PREVIEWED.value
    db.commit()
    return {
        **data,
        "mapping": {
            "suggestions": [dataclasses.asdict(s) for s in suggestion.suggestions],
            "duplicates": suggestion.duplicates,
            "missing_required": suggestion.missing_required,
        },
    }


def set_mapping(
    db: Session, import_id: int, mapping: dict[str, str],
    sheet_name: str | None, header_row: int | None, settings_json: dict | None,
) -> dict:
    imp = get_import(db, import_id)
    result = validate_manual_mapping(mapping)
    if result.duplicates:
        raise ValidationAppError(
            "يوجد أكثر من عمود مرتبط بنفس الحقل.",
            "Duplicate mapping detected.", code="IMPORT_DUPLICATE_MAPPING",
            details={"duplicates": result.duplicates},
        )
    if result.missing_required:
        raise ValidationAppError(
            "بعض الأعمدة المطلوبة غير مرتبطة: " + "، ".join(result.missing_required),
            "Required columns are not mapped.", code="IMPORT_MISSING_REQUIRED",
            details={"missing_required": result.missing_required},
        )
    imp.mapping_json = mapping
    imp.settings_json = settings_json or {}
    if sheet_name:
        imp.sheet_name = sheet_name
    if header_row:
        imp.header_row = header_row
    imp.status = ImportStatus.MAPPED.value
    db.commit()
    return {"missing_required": result.missing_required, "duplicates": result.duplicates}


def _load_status_map(db: Session) -> dict[str, str]:
    rows = db.execute(select(StatusMapping.original_value, StatusMapping.normalized_status)).all()
    mapping = dict(DEFAULT_STATUS_MAP)
    mapping.update({r[0]: r[1] for r in rows})
    return mapping


def _run(db: Session, imp: Import) -> ProcessingResult:
    if not imp.mapping_json:
        raise ValidationAppError("لم يتم ربط الأعمدة بعد.", "Column mapping is missing.")
    path = stored_path(imp.stored_filename)
    parsed = excel_parser.parse_sheet(str(path), imp.original_filename, imp.sheet_name, imp.header_row)
    total_setting = (imp.settings_json or {}).get("total_calculation", "auto")
    status_map = _load_status_map(db)
    return run_pipeline(
        parsed,
        imp.mapping_json,
        status_map,
        total_setting,
        imp.original_filename,
        store_id=imp.store_id,
        source_type=imp.source_type,
    )


def validate_import(db: Session, import_id: int) -> dict:
    """Run the pipeline in-memory and return a validation summary (no persistence)."""
    imp = get_import(db, import_id)
    result = _run(db, imp)
    imp.status = ImportStatus.VALIDATED.value
    db.commit()
    return _validation_summary(result)


def _validation_summary(result: ProcessingResult) -> dict:
    by_severity: dict[str, int] = {}
    for issue in result.issues:
        by_severity[issue.severity] = by_severity.get(issue.severity, 0) + 1
    date_from, date_to = result.date_range
    return {
        "total_rows": len(result.rows),
        "valid_rows": result.valid_row_count,
        "distinct_orders": result.distinct_order_count,
        "order_items": sum(len(o.items) for o in result.orders),
        "customers": len(result.customers),
        "issues_total": len(result.issues),
        "issues_by_severity": by_severity,
        "date_from": date_from.isoformat() if date_from else None,
        "date_to": date_to.isoformat() if date_to else None,
    }


# --------------------------------------------------------------------------- #
# Confirm + persist
# --------------------------------------------------------------------------- #
def confirm_import(
    db: Session, import_id: int, duplicate_action: str | None, user_id: int | None
) -> dict:
    imp = get_import(db, import_id)

    if duplicate_action == DuplicateAction.CANCEL.value:
        imp.status = ImportStatus.FAILED.value
        imp.duplicate_action = duplicate_action
        _audit(db, user_id, "import_deleted", "import", imp.id, {"reason": "duplicate_cancelled"})
        db.commit()
        return {"status": "cancelled"}

    # ------------------------------------------------------------------ #
    # Concurrency guard (Track H).
    # 1. Atomic claim: only ONE confirm can move this import into
    #    PROCESSING — a concurrent confirm of the same import sees
    #    rowcount 0 and gets a deterministic 409 instead of persisting
    #    the same rows twice.
    # 2. Same-hash guard: with the claim published, a *different* import
    #    of the same file that is PROCESSING/COMPLETED blocks this one
    #    unless the user explicitly chose replace/force/merge. On
    #    PostgreSQL an advisory xact lock serialises claim+recheck so two
    #    same-hash confirms cannot interleave; SQLite's single-writer
    #    model gives the same effect for the atomic claim.
    # ------------------------------------------------------------------ #
    original_status = imp.status
    claim = db.execute(
        sa_update(Import)
        .where(
            Import.id == import_id,
            Import.deleted_at.is_(None),
            Import.status.notin_([ImportStatus.PROCESSING.value, ImportStatus.COMPLETED.value]),
        )
        .values(status=ImportStatus.PROCESSING.value, progress=10,
                progress_stage="قراءة البيانات")
    )
    if (claim.rowcount or 0) == 0:
        db.rollback()
        raise DuplicateImportError(
            "هذا الاستيراد قيد المعالجة أو مكتمل بالفعل.",
            "This import is already being processed or completed.",
            code="IMPORT_ALREADY_PROCESSING",
        )

    if db.bind.dialect.name == "postgresql":
        # Serialise same-hash confirms until this transaction commits.
        db.execute(select(func.pg_advisory_xact_lock(func.hashtext(imp.file_hash))))

    concurrent_dup = db.execute(
        select(Import).where(
            Import.file_hash == imp.file_hash,
            Import.id != imp.id,
            Import.deleted_at.is_(None),
            Import.status.in_([ImportStatus.PROCESSING.value, ImportStatus.COMPLETED.value]),
        ).order_by(Import.id.desc())
    ).scalars().first()
    allows_duplicate = duplicate_action in (
        DuplicateAction.REPLACE.value, DuplicateAction.FORCE.value, DuplicateAction.MERGE.value,
    )
    if concurrent_dup is not None and not allows_duplicate:
        # Release the claim and report a deterministic bilingual conflict.
        db.execute(
            sa_update(Import).where(Import.id == import_id)
            .values(status=original_status, progress=0, progress_stage=None)
        )
        db.commit()
        raise DuplicateImportError(
            "يوجد استيراد آخر لنفس الملف قيد المعالجة أو مكتمل. "
            "اختر استبداله أو الاستيراد رغم التكرار.",
            "Another import of the same file is processing or completed. "
            "Choose replace or force to continue.",
        )

    # Replace a prior duplicate import (soft-delete it) before persisting.
    if duplicate_action == DuplicateAction.REPLACE.value:
        prior = fingerprint.find_duplicate(db, imp.file_hash, exclude_id=imp.id)
        if prior:
            _soft_delete(db, prior, user_id, reason="replaced")
            imp.duplicate_of_id = prior.id

    db.commit()  # publish the claim (and release the advisory lock)
    db.refresh(imp)

    result = _run(db, imp)
    imp.progress = 50
    imp.progress_stage = "حفظ البيانات"
    db.commit()

    _persist(db, imp, result)

    imp.duplicate_action = duplicate_action
    imp.status = ImportStatus.COMPLETED.value
    imp.progress = 100
    imp.progress_stage = "اكتمل"
    _audit(db, user_id, "import_confirmed", "import", imp.id,
           {"orders": imp.order_count, "rows": imp.row_count, "duplicate_action": duplicate_action})
    db.commit()
    return {"status": "completed", **_validation_summary(result)}


def _persist(db: Session, imp: Import, result: ProcessingResult) -> None:
    """Bulk-persist source rows, customers, orders/items and issues."""
    if result.store_id != imp.store_id:
        raise RuntimeError("processing result store does not match its import")
    # 1. Source rows (index-aligned with result.rows).
    source_rows = [
        SourceRow(
            store_id=imp.store_id,
            import_id=imp.id,
            sheet_name=cr.sheet_name,
            excel_row_number=cr.excel_row_number,
            raw_data=cr.raw_data,
        )
        for cr in result.rows
    ]
    db.add_all(source_rows)
    db.flush()
    index_to_source_id = {cr.index: sr.id for cr, sr in zip(result.rows, source_rows)}

    # 2. Customers.
    for customer in result.customers:
        existing = db.execute(
            select(Customer).where(
                Customer.store_id == imp.store_id,
                Customer.customer_key == customer.customer_key,
            )
        ).scalar_one_or_none()
        if existing is None:
            db.add(
                Customer(
                    store_id=imp.store_id,
                    import_id=imp.id,
                    customer_key=customer.customer_key,
                    customer_id=customer.customer_id,
                    display_name=customer.display_name,
                    user_name=customer.user_name,
                    customer_name=customer.customer_name,
                    mobile_original=customer.mobile_original,
                    mobile_normalized=customer.mobile_normalized,
                    first_purchase_at=customer.first_purchase_at,
                    last_purchase_at=customer.last_purchase_at,
                )
            )
            continue
        existing.customer_id = existing.customer_id or customer.customer_id
        existing.display_name = existing.display_name or customer.display_name
        existing.user_name = existing.user_name or customer.user_name
        existing.customer_name = existing.customer_name or customer.customer_name
        existing.mobile_original = (
            existing.mobile_original or customer.mobile_original
        )
        existing.mobile_normalized = (
            existing.mobile_normalized or customer.mobile_normalized
        )
        if customer.first_purchase_at and (
            existing.first_purchase_at is None
            or customer.first_purchase_at < existing.first_purchase_at
        ):
            existing.first_purchase_at = customer.first_purchase_at
        if customer.last_purchase_at and (
            existing.last_purchase_at is None
            or customer.last_purchase_at > existing.last_purchase_at
        ):
            existing.last_purchase_at = customer.last_purchase_at

    # 3. Orders + items.
    index_to_order_id: dict[int, int] = {}
    for agg in result.orders:
        order = Order(
            store_id=imp.store_id,
            import_id=imp.id,
            order_number=agg.order_number,
            reference_number=agg.reference_number,
            customer_key=agg.customer_key,
            country_code=agg.country_code,
            created_at_original=agg.created_at_original,
            created_at_parsed=agg.created_at_parsed,
            has_valid_time=agg.has_valid_time,
            order_status_original=agg.order_status_original,
            order_status_normalized=agg.order_status_normalized,
            payment_method=agg.payment_method,
            payment_type=agg.payment_type,
            payment_brand=agg.payment_brand,
            order_total=agg.order_total,
            total_source=agg.total_source,
            total_calculation_mode=agg.total_calculation_mode,
            total_cost=agg.total_cost,
            cost_source=agg.cost_source,
            profit=agg.profit,
            profit_source=agg.profit_source,
            total_qty=agg.total_qty,
            item_count=agg.item_count,
            calculation_warning=agg.calculation_warning,
            source_file=agg.source_file,
            source_sheet=agg.source_sheet,
        )
        order.items = [
            OrderItem(
                store_id=imp.store_id,
                import_id=imp.id,
                source_row_id=index_to_source_id.get(item.source_row_index),
                product_id=item.product_id, product_name=item.product_name,
                brand_name=item.brand_name, vendor_name=item.vendor_name,
                coins_num=item.coins_num, unit_price=item.unit_price,
                cost_price=item.cost_price, qty=item.qty, line_total=item.line_total,
                cost_sold=item.cost_sold, profit=item.profit, raw_data=item.raw_data,
            )
            for item in agg.items
        ]
        db.add(order)
        db.flush()
        for idx in agg.source_row_indices:
            index_to_order_id[idx] = order.id

    # 4. Data-quality issues (link to source row + order by index).
    db.add_all([
        DataQualityIssue(
            store_id=imp.store_id,
            import_id=imp.id,
            source_row_id=index_to_source_id.get(issue.source_row_index),
            order_id=index_to_order_id.get(issue.source_row_index),
            order_number=issue.order_number,
            reference_number=issue.reference_number,
            excel_row_number=issue.excel_row_number,
            sheet_name=issue.sheet_name,
            field_name=issue.field_name,
            original_value=issue.original_value,
            issue_type=issue.issue_type,
            severity=issue.severity,
            message_ar=issue.message_ar,
            message_en=issue.message_en,
            source_file=imp.original_filename,
        )
        for issue in result.issues
    ])

    # 5. Import metadata.
    date_from, date_to = result.date_range
    completed_sales = sum(
        float(o.order_total or 0)
        for o in result.orders
        if o.order_status_normalized == OrderStatus.COMPLETED.value and o.order_total is not None
    )
    imp.row_count = len(result.rows)
    imp.valid_row_count = result.valid_row_count
    imp.issue_count = len(result.issues)
    imp.order_count = result.distinct_order_count
    imp.total_sales = round(completed_sales, 2)
    imp.date_from = date_from
    imp.date_to = date_to
    db.flush()


# --------------------------------------------------------------------------- #
# Reprocess / delete
# --------------------------------------------------------------------------- #
def reprocess(db: Session, import_id: int, user_id: int | None) -> dict:
    imp = get_import(db, import_id)
    # Clear previously derived rows (keep the Import + audit trail).
    for model in (DataQualityIssue, OrderItem, Order, Customer, SourceRow):
        db.query(model).filter(model.import_id == imp.id).delete(synchronize_session=False)
    db.commit()
    result = _run(db, imp)
    _persist(db, imp, result)
    imp.status = ImportStatus.COMPLETED.value
    _audit(db, user_id, "import_reprocessed", "import", imp.id, {})
    db.commit()
    return {"status": "reprocessed", **_validation_summary(result)}


def soft_delete(db: Session, import_id: int, user_id: int | None) -> None:
    imp = get_import(db, import_id)
    _soft_delete(db, imp, user_id, reason="deleted")
    db.commit()


def _soft_delete(db: Session, imp: Import, user_id: int | None, reason: str) -> None:
    imp.deleted_at = datetime.now(timezone.utc)
    imp.status = ImportStatus.REPLACED.value if reason == "replaced" else imp.status
    _audit(db, user_id, "import_deleted", "import", imp.id, {"reason": reason})


def _supersede_stale_drafts(
    db: Session, file_hash_value: str, user_id: int | None, keep_id: int
) -> int:
    """Soft-delete earlier *unfinished* imports of the same file.

    Re-uploading a file (e.g. after abandoning the wizard midway) used to leave
    the old UPLOADED/PREVIEWED/VALIDATED drafts piling up in the list. We now mark
    those prior drafts as REPLACED so only the newest attempt survives. Completed
    imports are never touched — they hold real data and are handled by the
    duplicate-warning flow instead.
    """
    stmt = select(Import).where(
        Import.file_hash == file_hash_value,
        Import.deleted_at.is_(None),
        Import.status != ImportStatus.COMPLETED.value,
        Import.id != keep_id,
    )
    if user_id is not None:
        stmt = stmt.where(Import.created_by == user_id)
    stale = list(db.execute(stmt).scalars().all())
    for old in stale:
        _soft_delete(db, old, user_id, reason="replaced")
    return len(stale)


def _audit(db: Session, user_id, action, entity_type, entity_id, metadata):
    AuditService.record(
        db, event_type=action, actor_id=user_id, store_id=current_store_id(),
        entity_type=entity_type, entity_id=entity_id, result=AuditResult.SUCCESS,
        metadata=metadata,
    )
