"""Data-quality issue construction and per-row validation (sections 14, 17)."""

from __future__ import annotations

from dataclasses import dataclass, field as dc_field

from app.core.constants import (
    FIELD_SEVERITY,
    IssueType,
    NOT_AVAILABLE_AR,
    PAYMENT_FIELDS,
    Severity,
    SystemField,
)


@dataclass(slots=True)
class Issue:
    """A plain (non-ORM) data-quality finding, easy to test and serialize."""

    excel_row_number: int | None
    sheet_name: str | None
    order_number: str | None
    reference_number: str | None
    field_name: str | None
    original_value: str | None
    issue_type: str
    severity: str
    message_ar: str
    message_en: str
    source_row_index: int | None = None  # index into the parsed row list


# --------------------------------------------------------------------------- #
# Message builders (section 17 — must always cite order number or Excel row)
# --------------------------------------------------------------------------- #
def _missing_message(order_number: str | None, excel_row: int | None, field_name: str) -> tuple[str, str]:
    if order_number:
        ar = f"الطلب رقم {order_number} يحتوي على بيانات ناقصة: {field_name}"
        en = f"Order {order_number} has missing data: {field_name}"
    else:
        ar = f"رقم الطلب غير متوفر — صف Excel رقم {excel_row}: {field_name}"
        en = f"Order number unavailable — Excel row {excel_row}: {field_name}"
    return ar, en


def missing_issue(
    field_name: str,
    *,
    excel_row: int | None,
    sheet_name: str | None,
    order_number: str | None,
    reference_number: str | None,
    original_value: str | None,
    severity: Severity | None = None,
    source_row_index: int | None = None,
) -> Issue:
    sev = (severity or FIELD_SEVERITY.get(field_name, Severity.MEDIUM)).value
    ar, en = _missing_message(order_number, excel_row, field_name)
    return Issue(
        excel_row_number=excel_row,
        sheet_name=sheet_name,
        order_number=order_number,
        reference_number=reference_number,
        field_name=field_name,
        original_value=original_value,
        issue_type=IssueType.MISSING_VALUE.value,
        severity=sev,
        message_ar=ar,
        message_en=en,
        source_row_index=source_row_index,
    )


def custom_issue(
    *,
    field_name: str | None,
    issue_type: IssueType,
    severity: Severity,
    message_ar: str,
    message_en: str,
    excel_row: int | None,
    sheet_name: str | None,
    order_number: str | None,
    reference_number: str | None = None,
    original_value: str | None = None,
    source_row_index: int | None = None,
) -> Issue:
    return Issue(
        excel_row_number=excel_row,
        sheet_name=sheet_name,
        order_number=order_number,
        reference_number=reference_number,
        field_name=field_name,
        original_value=original_value,
        issue_type=issue_type.value,
        severity=severity.value,
        message_ar=message_ar,
        message_en=message_en,
        source_row_index=source_row_index,
    )


# Fields whose per-row presence is validated when the column exists.
_VALIDATE_PRESENCE = [
    SystemField.ORDER_STATUS.value,
    SystemField.USER_NAME.value,
    SystemField.VENDOR_NAME.value,
    SystemField.PRODUCT_NAME.value,
    *PAYMENT_FIELDS,
    SystemField.REFERENCE_NUMBER.value,
]

# Customer identity fields — a HIGH issue only when *all* are missing.
_IDENTITY_FIELDS = [
    SystemField.MOBILE.value,
    SystemField.PHONE.value,
    SystemField.CUSTOMER_ID.value,
    SystemField.CUSTOMER_NAME.value,
    SystemField.USER_NAME.value,
]


def identity_missing_issue(
    *, excel_row, sheet_name, order_number, reference_number, source_row_index
) -> Issue:
    if order_number:
        ar = f"الطلب رقم {order_number} لا يحتوي على أي بيانات لتعريف العميل"
        en = f"Order {order_number} has no customer identity fields"
    else:
        ar = f"صف Excel رقم {excel_row}: لا توجد بيانات لتعريف العميل"
        en = f"Excel row {excel_row}: no customer identity fields"
    return custom_issue(
        field_name="customer_identity",
        issue_type=IssueType.MISSING_IDENTITY,
        severity=Severity.HIGH,
        message_ar=ar,
        message_en=en,
        excel_row=excel_row,
        sheet_name=sheet_name,
        order_number=order_number,
        reference_number=reference_number,
        source_row_index=source_row_index,
    )
