"""Map raw source rows to canonical, parsed rows + emit per-row data-quality issues.

This is stage 1 of the processing pipeline: pure, DB-free, and heavily tested.
Output feeds the order-aggregation stage.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from app.core.constants import (
    IssueType,
    NUMERIC_FIELDS,
    OrderStatus,
    Severity,
    SystemField,
)
from app.services import data_quality_service as dq
from app.services.excel_parser import ParsedSheet
from app.services.status_normalizer import normalize_status
from app.utils.dates import parse_date
from app.utils.numbers import is_empty_token, parse_number
from app.utils.payment import is_loyalty_points_payment, normalize_payment_brand
from app.utils.phone import normalize_phone


@dataclass(slots=True)
class CanonicalRow:
    index: int
    excel_row_number: int
    sheet_name: str | None
    raw_data: dict[str, object]

    order_number: str | None = None
    reference_number: str | None = None

    created_at_original: str | None = None
    created_at_parsed: datetime | None = None
    has_valid_time: bool = False

    order_status_original: str | None = None
    order_status_normalized: str = OrderStatus.UNKNOWN.value

    payment_method: str | None = None
    payment_type: str | None = None
    payment_brand: str | None = None

    total: Decimal | None = None
    unit_price: Decimal | None = None
    cost_price: Decimal | None = None
    qty: Decimal | None = None
    cost_sold: Decimal | None = None
    profit: Decimal | None = None
    coins_num: Decimal | None = None

    customer_id: str | None = None
    customer_name: str | None = None
    user_name: str | None = None
    mobile_original: str | None = None
    mobile_normalized: str | None = None

    product_id: str | None = None
    product_name: str | None = None
    brand_name: str | None = None
    vendor_name: str | None = None

    customer_key: str | None = None
    customer_display_name: str | None = None


def _clean_str(value: object) -> str | None:
    if value is None or is_empty_token(value):
        return None
    return str(value).strip()


def _invert_mapping(mapping: dict[str, str]) -> dict[str, str]:
    """``{source_column: system_field}`` → ``{system_field: source_column}``.

    First writer wins for a given system field (duplicate mapping is blocked
    earlier, but we stay defensive here).
    """
    out: dict[str, str] = {}
    for source, field_name in mapping.items():
        if field_name and field_name != "__ignore__" and field_name not in out:
            out[field_name] = source
    return out


def _compute_customer_key(row: CanonicalRow) -> tuple[str | None, str | None]:
    """Priority: normalized mobile/phone → customer_id → customer_name → user_name."""
    if row.mobile_normalized:
        key = row.mobile_normalized
    elif row.customer_id:
        key = f"id:{row.customer_id}"
    elif row.customer_name:
        key = f"name:{row.customer_name}"
    elif row.user_name:
        key = f"user:{row.user_name}"
    else:
        return None, None
    display = (
        row.customer_name
        or row.user_name
        or (row.mobile_original if row.mobile_normalized else None)
        or row.customer_id
    )
    return key, display


def process_rows(
    parsed: ParsedSheet,
    mapping: dict[str, str],
    status_map: dict[str, str] | None = None,
    source_file: str | None = None,
) -> tuple[list[CanonicalRow], list[dq.Issue]]:
    """Convert parsed rows into canonical rows and collect per-row issues."""
    field_to_source = _invert_mapping(mapping)
    mapped_fields = set(field_to_source.keys())
    rows: list[CanonicalRow] = []
    issues: list[dq.Issue] = []

    def src(row_dict: dict, field_name: str):
        col = field_to_source.get(field_name)
        return row_dict.get(col) if col else None

    for i, raw in enumerate(parsed.rows):
        excel_row = parsed.excel_row_numbers[i]
        cr = CanonicalRow(
            index=i,
            excel_row_number=excel_row,
            sheet_name=parsed.sheet_name,
            raw_data={str(k): _jsonable(v) for k, v in raw.items()},
        )

        cr.order_number = _clean_str(src(raw, SystemField.ORDER_NUMBER.value))
        cr.reference_number = _clean_str(src(raw, SystemField.REFERENCE_NUMBER.value))

        # --- Date (section 11) ---
        if SystemField.CREATED_AT.value in mapped_fields:
            raw_date = src(raw, SystemField.CREATED_AT.value)
            pd = parse_date(raw_date)
            cr.created_at_original = pd.original or None
            cr.created_at_parsed = pd.value
            cr.has_valid_time = pd.has_valid_time
            if raw_date is not None and not is_empty_token(raw_date) and pd.value is None:
                issues.append(dq.custom_issue(
                    field_name=SystemField.CREATED_AT.value,
                    issue_type=IssueType.INVALID_DATE,
                    severity=Severity.CRITICAL,
                    message_ar=f"تعذر تحويل تاريخ الطلب: «{pd.original}»",
                    message_en=f"Could not parse created_at: '{pd.original}'",
                    excel_row=excel_row, sheet_name=parsed.sheet_name,
                    order_number=cr.order_number, reference_number=cr.reference_number,
                    original_value=pd.original, source_row_index=i,
                ))

        # --- Status (section 15) ---
        raw_status = src(raw, SystemField.ORDER_STATUS.value)
        cr.order_status_original = _clean_str(raw_status)
        cr.order_status_normalized = normalize_status(raw_status, status_map)
        if (
            cr.order_status_original
            and cr.order_status_normalized == OrderStatus.UNKNOWN.value
        ):
            issues.append(dq.custom_issue(
                field_name=SystemField.ORDER_STATUS.value,
                issue_type=IssueType.UNKNOWN_STATUS, severity=Severity.MEDIUM,
                message_ar=f"حالة طلب غير معروفة: «{cr.order_status_original}»",
                message_en=f"Unknown order status: '{cr.order_status_original}'",
                excel_row=excel_row, sheet_name=parsed.sheet_name,
                order_number=cr.order_number, reference_number=cr.reference_number,
                original_value=cr.order_status_original, source_row_index=i,
            ))

        # --- Payment dimensions (kept separate, section 26) ---
        cr.payment_method = _clean_str(src(raw, SystemField.PAYMENT_METHOD.value))
        cr.payment_type = _clean_str(src(raw, SystemField.PAYMENT_TYPE.value))
        cr.payment_brand = normalize_payment_brand(
            _clean_str(src(raw, SystemField.PAYMENT_BRAND.value))
        )

        # --- Numeric fields (section 11) ---
        for field_name in NUMERIC_FIELDS:
            if field_name not in mapped_fields:
                continue
            raw_val = src(raw, field_name)
            parsed_val = parse_number(raw_val)
            setattr(cr, field_name, parsed_val)
            if raw_val is not None and not is_empty_token(raw_val) and parsed_val is None:
                issues.append(dq.custom_issue(
                    field_name=field_name,
                    issue_type=IssueType.INVALID_NUMBER, severity=Severity.HIGH,
                    message_ar=f"قيمة رقمية غير صالحة في «{field_name}»: «{raw_val}»",
                    message_en=f"Invalid numeric value in '{field_name}': '{raw_val}'",
                    excel_row=excel_row, sheet_name=parsed.sheet_name,
                    order_number=cr.order_number, reference_number=cr.reference_number,
                    original_value=str(raw_val), source_row_index=i,
                ))

        # --- Customer identity (section 12) ---
        cr.customer_id = _clean_str(src(raw, SystemField.CUSTOMER_ID.value))
        cr.customer_name = _clean_str(src(raw, SystemField.CUSTOMER_NAME.value))
        cr.user_name = _clean_str(src(raw, SystemField.USER_NAME.value))
        mobile_raw = src(raw, SystemField.MOBILE.value) or src(raw, SystemField.PHONE.value)
        if mobile_raw is not None:
            np = normalize_phone(mobile_raw)
            cr.mobile_original = np.original or None
            cr.mobile_normalized = np.normalized
        cr.customer_key, cr.customer_display_name = _compute_customer_key(cr)

        # --- Product / vendor ---
        cr.product_id = _clean_str(src(raw, SystemField.PRODUCT_ID.value))
        cr.product_name = _clean_str(src(raw, SystemField.PRODUCT_NAME.value))
        cr.brand_name = _clean_str(src(raw, SystemField.BRAND_NAME.value))
        cr.vendor_name = _clean_str(src(raw, SystemField.VENDOR_NAME.value))

        # --- Missing-value checks (section 17) ---
        _validate_presence(cr, mapped_fields, issues, i)

        rows.append(cr)

    return rows, issues


def _validate_presence(
    cr: CanonicalRow, mapped_fields: set[str], issues: list[dq.Issue], index: int
) -> None:
    common = dict(
        excel_row=cr.excel_row_number, sheet_name=cr.sheet_name,
        order_number=cr.order_number, reference_number=cr.reference_number,
        source_row_index=index,
    )
    # order_number is CRITICAL if the column exists but the cell is empty.
    if SystemField.ORDER_NUMBER.value in mapped_fields and not cr.order_number:
        issues.append(dq.missing_issue(SystemField.ORDER_NUMBER.value,
                                       original_value=None, **common))
    if SystemField.CREATED_AT.value in mapped_fields and not cr.created_at_original:
        issues.append(dq.missing_issue(SystemField.CREATED_AT.value,
                                       original_value=None, **common))

    # Note: user_name is NOT validated on its own — it is a customer-identity
    # field, covered holistically by the identity check below. Flagging it
    # individually is redundant noise when the customer is already identified
    # by mobile / customer_id / customer_name.
    presence_fields = {
        SystemField.ORDER_STATUS.value: cr.order_status_original,
        SystemField.VENDOR_NAME.value: cr.vendor_name,
        SystemField.PRODUCT_NAME.value: cr.product_name,
        SystemField.PAYMENT_METHOD.value: cr.payment_method,
        SystemField.PAYMENT_TYPE.value: cr.payment_type,
        SystemField.PAYMENT_BRAND.value: cr.payment_brand,
        SystemField.REFERENCE_NUMBER.value: cr.reference_number,
    }
    # Loyalty-points redemptions are not real payments, so they carry no reference
    # number, card type, or brand — those absences are expected and must not be
    # flagged (section 14/17). The payment method itself is still checked.
    points_paid = is_loyalty_points_payment(cr.payment_method)
    exempt_when_points = {
        SystemField.REFERENCE_NUMBER.value,
        SystemField.PAYMENT_TYPE.value,
        SystemField.PAYMENT_BRAND.value,
    }
    for field_name, value in presence_fields.items():
        if field_name in mapped_fields and not value:
            if points_paid and field_name in exempt_when_points:
                continue
            issues.append(dq.missing_issue(field_name, original_value=None, **common))

    # Customer identity: HIGH only when every identity field is empty.
    identity_present = any([
        cr.mobile_normalized, cr.customer_id, cr.customer_name, cr.user_name
    ])
    identity_mapped = bool(mapped_fields & {
        SystemField.MOBILE.value, SystemField.PHONE.value,
        SystemField.CUSTOMER_ID.value, SystemField.CUSTOMER_NAME.value,
        SystemField.USER_NAME.value,
    })
    if identity_mapped and not identity_present:
        issues.append(dq.identity_missing_issue(
            excel_row=cr.excel_row_number, sheet_name=cr.sheet_name,
            order_number=cr.order_number, reference_number=cr.reference_number,
            source_row_index=index,
        ))


def _jsonable(value: object):
    """Make openpyxl cell values JSON-serialisable for raw_data storage."""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value
