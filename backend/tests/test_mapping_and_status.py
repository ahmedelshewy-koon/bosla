"""Column mapping (sections 7, 10) and status normalization (section 15)."""

from __future__ import annotations

from app.core.constants import OrderStatus
from app.services.column_mapper import suggest_mapping, validate_manual_mapping
from app.services.status_normalizer import normalize_status


def test_mapping_exact_and_reversed_aliases():
    result = suggest_mapping(["Order Number", "number_order", "Created At", "Card Brand", "Unknown Column"])
    mapped = {s.source_column: s.system_field for s in result.suggestions}
    assert mapped["Order Number"] == "order_number"
    assert mapped["number_order"] == "order_number"
    assert mapped["Created At"] == "created_at"
    assert mapped["Card Brand"] == "payment_brand"
    assert mapped["Unknown Column"] is None


def test_mapping_arabic_aliases():
    result = suggest_mapping(["رقم الطلب", "اسم العميل", "إجمالي الطلب", "طريقة الدفع"])
    mapped = {s.source_column: s.system_field for s in result.suggestions}
    assert mapped["رقم الطلب"] == "order_number"
    assert mapped["اسم العميل"] == "customer_name"
    assert mapped["إجمالي الطلب"] == "total"
    assert mapped["طريقة الدفع"] == "payment_method"


def test_mapping_detects_duplicates_and_missing_required():
    # Two columns → same field, and no created_at present.
    result = validate_manual_mapping({"col_a": "total", "col_b": "total", "col_c": "order_number"})
    assert "total" in result.duplicates
    assert "created_at" in result.missing_required
    assert result.has_blocking_issues


def test_status_normalization_english_and_arabic():
    assert normalize_status("completed") == OrderStatus.COMPLETED.value
    assert normalize_status("مكتمل") == OrderStatus.COMPLETED.value
    assert normalize_status("قيد التنفيذ") == OrderStatus.PROCESSING.value
    assert normalize_status("cancelled") == OrderStatus.CANCELLED.value
    assert normalize_status("refund") == OrderStatus.REFUNDED.value
    assert normalize_status("something-weird") == OrderStatus.UNKNOWN.value
    assert normalize_status("") == OrderStatus.UNKNOWN.value


def test_status_custom_map_overrides_default():
    custom = {"paid_confirmed": "COMPLETED"}
    assert normalize_status("paid_confirmed", custom) == "COMPLETED"
