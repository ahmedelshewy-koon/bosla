"""Stage 2 of the pipeline: group canonical rows into orders + items and apply
the total / cost / profit calculation rules (sections 13, 14).

Pure and DB-free — the import service maps these dataclasses onto ORM objects.
"""

from __future__ import annotations

from dataclasses import dataclass, field as dc_field
from datetime import datetime
from decimal import Decimal

from app.core.constants import (
    IssueType,
    Severity,
    TotalCalculationMode,
    ValueSource,
)
from app.services import data_quality_service as dq
from app.services.row_processor import CanonicalRow
from app.utils.country import country_from_phone
from app.utils.payment import is_loyalty_points_payment


@dataclass(slots=True)
class AggregatedItem:
    source_row_index: int
    excel_row_number: int
    product_id: str | None
    product_name: str | None
    brand_name: str | None
    vendor_name: str | None
    coins_num: Decimal | None
    unit_price: Decimal | None
    cost_price: Decimal | None
    qty: Decimal | None
    line_total: Decimal | None
    cost_sold: Decimal | None
    profit: Decimal | None
    raw_data: dict


@dataclass(slots=True)
class AggregatedOrder:
    order_number: str | None
    reference_number: str | None
    customer_key: str | None
    created_at_original: str | None
    created_at_parsed: datetime | None
    has_valid_time: bool
    order_status_original: str | None
    order_status_normalized: str
    payment_method: str | None
    payment_type: str | None
    payment_brand: str | None

    order_total: Decimal | None
    total_source: str
    total_calculation_mode: str

    total_cost: Decimal | None
    cost_source: str

    profit: Decimal | None
    profit_source: str

    total_qty: Decimal | None
    item_count: int
    calculation_warning: str | None
    source_file: str | None
    source_sheet: str | None
    # ISO alpha-2 country of the buyer, derived from the phone prefix of the
    # customer key ("XX" = unknown country, None = no customer identity).
    country_code: str | None = None
    items: list[AggregatedItem] = dc_field(default_factory=list)
    source_row_indices: list[int] = dc_field(default_factory=list)


def _line_total(row: CanonicalRow) -> tuple[Decimal | None, str]:
    """Per-item line total: original ``total`` else ``unit_price * qty``."""
    if row.total is not None:
        return row.total, ValueSource.ORIGINAL.value
    if row.unit_price is not None and row.qty is not None:
        return row.unit_price * row.qty, ValueSource.CALCULATED.value
    return None, ValueSource.MISSING.value


def _item_cost(row: CanonicalRow) -> tuple[Decimal | None, str]:
    if row.cost_sold is not None:
        return row.cost_sold, ValueSource.ORIGINAL.value
    if row.cost_price is not None and row.qty is not None:
        return row.cost_price * row.qty, ValueSource.CALCULATED.value
    return None, ValueSource.MISSING.value


def _item_profit(
    row: CanonicalRow, line_total: Decimal | None, cost: Decimal | None
) -> tuple[Decimal | None, str]:
    if row.profit is not None:
        return row.profit, ValueSource.ORIGINAL.value
    if line_total is not None and cost is not None:
        return line_total - cost, ValueSource.CALCULATED.value
    return None, ValueSource.MISSING.value


def _detect_total_mode(rows: list[CanonicalRow], setting: str) -> str:
    if setting == TotalCalculationMode.PER_ROW_FORCED.value:
        return TotalCalculationMode.LINE_TOTALS.value
    if setting == TotalCalculationMode.PER_ORDER_FORCED.value:
        return TotalCalculationMode.ORDER_LEVEL.value

    totals = [r.total for r in rows if r.total is not None]
    if len(rows) <= 1 or not totals:
        return TotalCalculationMode.LINE_TOTALS.value
    distinct = {t for t in totals}
    if len(distinct) == 1 and len(totals) == len(rows):
        # Every row carries the same total → repeated order-level total.
        return TotalCalculationMode.ORDER_LEVEL.value
    if len(distinct) == len(totals):
        return TotalCalculationMode.LINE_TOTALS.value
    return TotalCalculationMode.NEEDS_REVIEW.value


def aggregate_orders(
    rows: list[CanonicalRow],
    total_setting: str = "auto",
    source_file: str | None = None,
) -> tuple[list[AggregatedOrder], list[dq.Issue]]:
    """Group rows by ``order_number`` and compute order-level figures."""
    issues: list[dq.Issue] = []
    groups: dict[str, list[CanonicalRow]] = {}
    order_key_display: dict[str, str | None] = {}

    for row in rows:
        # Rows without an order number each form their own singleton order.
        key = row.order_number or f"__row_{row.excel_row_number}"
        groups.setdefault(key, []).append(row)
        order_key_display.setdefault(key, row.order_number)

    orders: list[AggregatedOrder] = []
    for key, group in groups.items():
        order = _build_order(key, group, total_setting, source_file, issues)
        orders.append(order)
    return orders, issues


def _build_order(
    group_key: str,
    group: list[CanonicalRow],
    total_setting: str,
    source_file: str | None,
    issues: list[dq.Issue],
) -> AggregatedOrder:
    head = group[0]
    mode = _detect_total_mode(group, total_setting)

    items: list[AggregatedItem] = []
    line_totals: list[tuple[Decimal | None, str]] = []
    costs: list[tuple[Decimal | None, str]] = []
    profits: list[tuple[Decimal | None, str]] = []
    total_qty: Decimal | None = None

    for row in group:
        lt, lt_src = _line_total(row)
        cost, cost_src = _item_cost(row)
        prof, prof_src = _item_profit(row, lt, cost)
        line_totals.append((lt, lt_src))
        costs.append((cost, cost_src))
        profits.append((prof, prof_src))
        if row.qty is not None:
            total_qty = (total_qty or Decimal(0)) + row.qty
        items.append(AggregatedItem(
            source_row_index=row.index, excel_row_number=row.excel_row_number,
            product_id=row.product_id, product_name=row.product_name,
            brand_name=row.brand_name, vendor_name=row.vendor_name,
            coins_num=row.coins_num, unit_price=row.unit_price,
            cost_price=row.cost_price, qty=row.qty, line_total=lt,
            cost_sold=cost, profit=prof, raw_data=row.raw_data,
        ))

    # --- Order total ---
    order_total, total_source, warning = _resolve_total(mode, group, line_totals)

    # --- Order cost ---
    cost_values = [c for c, _ in costs if c is not None]
    total_cost = sum(cost_values, Decimal(0)) if cost_values else None
    if total_cost is not None and all(s == ValueSource.ORIGINAL.value for _, s in costs if _ is not None):
        cost_source = ValueSource.ORIGINAL.value
    elif total_cost is not None:
        cost_source = ValueSource.CALCULATED.value
    else:
        cost_source = ValueSource.MISSING.value

    # --- Order profit ---
    # Only sum per-item profit when every item carried an ORIGINAL profit value.
    # Otherwise derive from order_total − total_cost so ORDER_LEVEL orders (whose
    # repeated total is counted once) are never inflated by per-line arithmetic.
    all_original_profit = bool(profits) and all(
        p is not None and s == ValueSource.ORIGINAL.value for p, s in profits
    )
    if all_original_profit:
        order_profit = sum(p for p, _ in profits)
        profit_source = ValueSource.ORIGINAL.value
    elif order_total is not None and total_cost is not None:
        order_profit = order_total - total_cost
        profit_source = ValueSource.CALCULATED.value
    else:
        order_profit = None
        profit_source = ValueSource.MISSING.value

    # --- Loyalty-points redemption (section 14) ---
    # When an order is paid with loyalty points, no money changes hands, so a
    # missing monetary total is expected — not a defect. Treat it as a legitimate
    # zero (0 revenue, 0 profit) instead of raising an "uncalculable total" issue.
    if order_total is None and any(is_loyalty_points_payment(r.payment_method) for r in group):
        order_total = Decimal(0)
        total_source = ValueSource.POINTS.value
        order_profit = Decimal(0)
        profit_source = ValueSource.POINTS.value
        warning = warning or "طلب مدفوع بنقاط الولاء — لا توجد قيمة نقدية"

    customer_key = next((r.customer_key for r in group if r.customer_key), None)
    # Country attribution (section 12): the customer key IS the normalized mobile
    # whenever a phone was present (mobile-first key priority in row_processor);
    # identity keys (id:/name:/user:) carry no phone → UNKNOWN ("XX"). Orders with
    # no customer identity at all get no country (NULL). This mirrors the legacy
    # Python-side resolution formerly done in analytics_service._keys_for_country.
    country_code = (
        None
        if customer_key is None
        else country_from_phone(customer_key if customer_key.isdigit() else None).code
    )

    order = AggregatedOrder(
        order_number=head.order_number,
        reference_number=next((r.reference_number for r in group if r.reference_number), None),
        customer_key=customer_key,
        country_code=country_code,
        created_at_original=head.created_at_original,
        created_at_parsed=next((r.created_at_parsed for r in group if r.created_at_parsed), None),
        has_valid_time=any(r.has_valid_time for r in group),
        order_status_original=head.order_status_original,
        order_status_normalized=_dominant_status(group),
        payment_method=next((r.payment_method for r in group if r.payment_method), None),
        payment_type=next((r.payment_type for r in group if r.payment_type), None),
        payment_brand=next((r.payment_brand for r in group if r.payment_brand), None),
        order_total=order_total,
        total_source=total_source,
        total_calculation_mode=mode,
        total_cost=total_cost,
        cost_source=cost_source,
        profit=order_profit,
        profit_source=profit_source,
        total_qty=total_qty,
        item_count=len(items),
        calculation_warning=warning,
        source_file=source_file,
        source_sheet=head.sheet_name,
        items=items,
        source_row_indices=[r.index for r in group],
    )

    _emit_aggregation_issues(order, head, issues)
    return order


def _resolve_total(mode, group, line_totals):
    warning = None
    if mode == TotalCalculationMode.ORDER_LEVEL.value:
        value = next((r.total for r in group if r.total is not None), None)
        return value, ValueSource.ORIGINAL.value, "إجمالي على مستوى الطلب (قيمة مكررة تُحتسب مرة واحدة)"
    if mode == TotalCalculationMode.NEEDS_REVIEW.value:
        values = [lt for lt, _ in line_totals if lt is not None]
        total = sum(values, Decimal(0)) if values else None
        warning = "نمط الإجمالي غير واضح — يحتاج مراجعة يدوية"
        src = ValueSource.CALCULATED.value if total is not None else ValueSource.MISSING.value
        return total, src, warning
    # LINE_TOTALS (default)
    values = [lt for lt, _ in line_totals if lt is not None]
    if not values:
        return None, ValueSource.MISSING.value, warning
    total = sum(values, Decimal(0))
    src = (
        ValueSource.ORIGINAL.value
        if all(s == ValueSource.ORIGINAL.value for _, s in line_totals)
        else ValueSource.CALCULATED.value
    )
    return total, src, warning


def _dominant_status(group: list[CanonicalRow]) -> str:
    """Order status = the head row's status (multi-line orders share a status)."""
    from collections import Counter

    counts = Counter(r.order_status_normalized for r in group)
    return counts.most_common(1)[0][0]


def _emit_aggregation_issues(order: AggregatedOrder, head: CanonicalRow, issues: list[dq.Issue]):
    common = dict(
        excel_row=head.excel_row_number, sheet_name=head.sheet_name,
        order_number=order.order_number, reference_number=order.reference_number,
        source_row_index=head.index,
    )
    # total missing & uncalculable → CRITICAL (section 14)
    if order.order_total is None:
        issues.append(dq.custom_issue(
            field_name="total", issue_type=IssueType.UNCALCULABLE_TOTAL,
            severity=Severity.CRITICAL,
            message_ar=(f"الطلب رقم {order.order_number} — تعذر حساب الإجمالي"
                        if order.order_number
                        else f"صف Excel رقم {head.excel_row_number} — تعذر حساب الإجمالي"),
            message_en="Order total is missing and cannot be calculated",
            original_value=None, **common,
        ))
    # ambiguous total pattern → MEDIUM review flag
    if order.total_calculation_mode == TotalCalculationMode.NEEDS_REVIEW.value:
        issues.append(dq.custom_issue(
            field_name="total", issue_type=IssueType.AMBIGUOUS_ORDER_TOTAL,
            severity=Severity.MEDIUM,
            message_ar=f"الطلب رقم {order.order_number}: نمط احتساب الإجمالي غير واضح",
            message_en="Ambiguous order-total pattern — needs review",
            original_value=None, **common,
        ))
    # calculated cost / profit → LOW (section 17)
    if order.cost_source == ValueSource.CALCULATED.value:
        issues.append(dq.custom_issue(
            field_name="cost_sold", issue_type=IssueType.CALCULATED_VALUE,
            severity=Severity.LOW,
            message_ar=f"الطلب رقم {order.order_number}: تم حساب التكلفة تلقائيًا",
            message_en="cost_sold was calculated (cost_price × qty)",
            original_value=None, **common,
        ))
    if order.profit_source == ValueSource.CALCULATED.value:
        issues.append(dq.custom_issue(
            field_name="profit", issue_type=IssueType.CALCULATED_VALUE,
            severity=Severity.LOW,
            message_ar=f"الطلب رقم {order.order_number}: تم حساب الربح تلقائيًا",
            message_en="profit was calculated (total − cost)",
            original_value=None, **common,
        ))
