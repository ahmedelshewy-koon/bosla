"""End-to-end processing pipeline tests (sections 13, 14, 17)."""

from __future__ import annotations

from decimal import Decimal

from app.core.constants import Severity, TotalCalculationMode
from app.services.excel_parser import ParsedSheet
from app.services.header_detector import detect_header_row
from app.services.processing_pipeline import run_pipeline


def make_sheet(headers: list[str], rows: list[dict], start_excel_row: int = 2) -> ParsedSheet:
    excel_rows = list(range(start_excel_row, start_excel_row + len(rows)))
    return ParsedSheet(
        sheet_name="Sheet1",
        header_row_excel=start_excel_row - 1,
        headers=headers,
        rows=rows,
        excel_row_numbers=excel_rows,
        header_candidate=detect_header_row([headers]),
        total_data_rows=len(rows),
    )


HEADERS = ["Order Number", "Created At", "Order Status", "Vendor Name", "Product Name",
           "Total", "Unit Price", "Cost Price", "Qty", "Payment Brand", "Customer Name", "Mobile"]

MAPPING = {
    "Order Number": "order_number", "Created At": "created_at", "Order Status": "order_status",
    "Vendor Name": "vendor_name", "Product Name": "product_name", "Total": "total",
    "Unit Price": "unit_price", "Cost Price": "cost_price", "Qty": "qty",
    "Payment Brand": "payment_brand", "Customer Name": "customer_name", "Mobile": "mobile",
}


def _row(**kw) -> dict:
    base = dict.fromkeys(HEADERS, None)
    base.update(kw)
    return base


def test_multiline_order_counts_once_with_line_totals():
    rows = [
        _row(**{"Order Number": "1001", "Created At": "2026-01-05", "Order Status": "completed",
                "Vendor Name": "A", "Product Name": "P1", "Total": 100, "Qty": 1, "Cost Price": 40, "Unit Price": 100}),
        _row(**{"Order Number": "1001", "Created At": "2026-01-05", "Order Status": "completed",
                "Vendor Name": "A", "Product Name": "P2", "Total": 200, "Qty": 2, "Cost Price": 50, "Unit Price": 100}),
        _row(**{"Order Number": "1001", "Created At": "2026-01-05", "Order Status": "completed",
                "Vendor Name": "A", "Product Name": "P3", "Total": 50, "Qty": 1, "Cost Price": 20, "Unit Price": 50}),
    ]
    result = run_pipeline(make_sheet(HEADERS, rows), MAPPING)
    assert result.distinct_order_count == 1
    order = result.orders[0]
    assert order.item_count == 3
    assert order.total_calculation_mode == TotalCalculationMode.LINE_TOTALS.value
    assert order.order_total == Decimal("350")  # summed line totals


def test_repeated_total_counts_once_as_order_level():
    rows = [
        _row(**{"Order Number": "2002", "Created At": "2026-01-06", "Order Status": "completed",
                "Product Name": "P1", "Total": 500, "Qty": 1, "Unit Price": 250}),
        _row(**{"Order Number": "2002", "Created At": "2026-01-06", "Order Status": "completed",
                "Product Name": "P2", "Total": 500, "Qty": 1, "Unit Price": 250}),
    ]
    result = run_pipeline(make_sheet(HEADERS, rows), MAPPING)
    order = result.orders[0]
    assert order.total_calculation_mode == TotalCalculationMode.ORDER_LEVEL.value
    assert order.order_total == Decimal("500")  # counted once


def test_total_calculated_from_unit_price_times_qty():
    rows = [_row(**{"Order Number": "3003", "Created At": "2026-01-07", "Order Status": "completed",
                   "Product Name": "P", "Unit Price": 30, "Qty": 4, "Cost Price": 10})]
    result = run_pipeline(make_sheet(HEADERS, rows), MAPPING)
    order = result.orders[0]
    assert order.order_total == Decimal("120")
    assert order.total_source == "calculated"


def test_profit_calculated_when_missing():
    rows = [_row(**{"Order Number": "4004", "Created At": "2026-01-08", "Order Status": "completed",
                   "Product Name": "P", "Total": 100, "Qty": 1, "Cost Price": 60, "Unit Price": 100})]
    result = run_pipeline(make_sheet(HEADERS, rows), MAPPING)
    order = result.orders[0]
    assert order.total_cost == Decimal("60")
    assert order.profit == Decimal("40")
    assert order.profit_source == "calculated"
    # calculated cost/profit → LOW issues (section 17)
    assert any(i.severity == Severity.LOW.value for i in result.issues)


def test_missing_order_number_creates_critical_issue_with_row():
    rows = [_row(**{"Created At": "2026-01-09", "Order Status": "completed",
                    "Product Name": "P", "Total": 80, "Qty": 1, "Unit Price": 80})]
    result = run_pipeline(make_sheet(HEADERS, rows, start_excel_row=82), MAPPING)
    critical = [i for i in result.issues if i.severity == Severity.CRITICAL.value and i.field_name == "order_number"]
    assert critical
    assert critical[0].excel_row_number == 82
    assert "غير متوفر" in critical[0].message_ar
    assert "82" in critical[0].message_ar


def test_missing_payment_brand_message_matches_spec():
    rows = [_row(**{"Order Number": "10025", "Created At": "2026-01-05", "Order Status": "completed",
                    "Product Name": "P", "Total": 100, "Qty": 1, "Unit Price": 100, "Payment Brand": ""})]
    result = run_pipeline(make_sheet(HEADERS, rows), MAPPING)
    issue = next(i for i in result.issues if i.field_name == "payment_brand")
    assert issue.message_ar == "الطلب رقم 10025 يحتوي على بيانات ناقصة: payment_brand"
    assert issue.order_number == "10025"


def test_points_order_without_total_is_not_flagged():
    """Loyalty-points redemption: no money, no card brand → no data-quality problem."""
    headers = HEADERS + ["Payment Method", "Payment Type"]
    mapping = {**MAPPING, "Payment Method": "payment_method", "Payment Type": "payment_type"}

    def prow(**kw):
        base = dict.fromkeys(headers, None)
        base.update(kw)
        return base

    rows = [prow(**{"Order Number": "7007", "Created At": "2026-01-10", "Order Status": "completed",
                    "Product Name": "هدية نقاط", "Qty": 1, "Payment Method": "Points",
                    "Payment Brand": "", "Payment Type": ""})]  # no total, no unit price, no brand/type
    result = run_pipeline(make_sheet(headers, rows), mapping)
    order = result.orders[0]
    # Treated as a legitimate zero, not an uncalculable total.
    assert order.order_total == Decimal("0")
    assert order.total_source == "points"
    assert order.profit == Decimal("0")
    assert not any(i.issue_type == "UNCALCULABLE_TOTAL" for i in result.issues)
    # Missing card type/brand is expected for a points redemption → not flagged.
    assert not any(i.field_name in ("payment_brand", "payment_type") for i in result.issues)


def test_points_order_missing_reference_and_payment_dims_not_flagged():
    """POINT redemption: empty reference_number / payment_type / payment_brand is
    expected and must not be counted as a data-quality issue — but a real card
    payment with the same blanks still gets flagged."""
    headers = HEADERS + ["Payment Method", "Payment Type", "Reference Number"]
    mapping = {**MAPPING, "Payment Method": "payment_method",
               "Payment Type": "payment_type", "Reference Number": "reference_number"}

    def prow(**kw):
        base = dict.fromkeys(headers, None)
        base.update(kw)
        return base

    points = prow(**{"Order Number": "7009", "Created At": "2026-01-10", "Order Status": "completed",
                     "Product Name": "استبدال نقاط", "Qty": 1, "Total": 0, "Payment Method": "POINT",
                     "Payment Type": "", "Payment Brand": "", "Reference Number": ""})
    result = run_pipeline(make_sheet(headers, [points]), mapping)
    assert not any(
        i.field_name in ("reference_number", "payment_type", "payment_brand")
        for i in result.issues
    )

    # Sanity: a non-points order with the same empty reference_number IS flagged.
    card = prow(**{"Order Number": "7010", "Created At": "2026-01-10", "Order Status": "completed",
                   "Product Name": "P", "Qty": 1, "Total": 100, "Unit Price": 100,
                   "Payment Method": "Visa", "Payment Type": "", "Payment Brand": "", "Reference Number": ""})
    result2 = run_pipeline(make_sheet(headers, [card]), mapping)
    assert any(i.field_name == "reference_number" for i in result2.issues)


def test_cash_order_without_total_still_flags_uncalculable():
    """A non-points order with no derivable total is still a CRITICAL problem."""
    headers = HEADERS + ["Payment Method"]
    mapping = {**MAPPING, "Payment Method": "payment_method"}

    def prow(**kw):
        base = dict.fromkeys(headers, None)
        base.update(kw)
        return base

    rows = [prow(**{"Order Number": "7008", "Created At": "2026-01-10", "Order Status": "completed",
                    "Product Name": "P", "Qty": 1, "Payment Method": "HyperPay"})]  # no total, no unit price
    result = run_pipeline(make_sheet(headers, rows), mapping)
    assert result.orders[0].order_total is None
    assert any(i.issue_type == "UNCALCULABLE_TOTAL" for i in result.issues)


def test_invalid_date_keeps_row_and_flags_critical():
    rows = [_row(**{"Order Number": "5005", "Created At": "not-a-date", "Order Status": "completed",
                    "Product Name": "P", "Total": 100, "Qty": 1, "Unit Price": 100})]
    result = run_pipeline(make_sheet(HEADERS, rows), MAPPING)
    # Row is kept.
    assert len(result.rows) == 1
    order = result.orders[0]
    assert order.created_at_parsed is None
    invalid = [i for i in result.issues if i.issue_type == "INVALID_DATE"]
    assert invalid and invalid[0].severity == Severity.CRITICAL.value


def test_customer_identity_prefers_mobile():
    rows = [_row(**{"Order Number": "6006", "Created At": "2026-01-05", "Order Status": "completed",
                    "Product Name": "P", "Total": 100, "Qty": 1, "Unit Price": 100,
                    "Customer Name": "أحمد", "Mobile": "0501234567"})]
    result = run_pipeline(make_sheet(HEADERS, rows), MAPPING)
    assert result.customers[0].customer_key == "966501234567"
    assert result.customers[0].display_name == "أحمد"


def test_header_detection_skips_title_rows():
    block = [
        ["تقرير المبيعات"],
        [],
        ["Order Number", "Created At", "Total"],
        ["1001", "2026-01-05", "100"],
        ["1002", "2026-01-06", "200"],
    ]
    candidate = detect_header_row(block)
    assert candidate.row_index == 2  # the real header row
