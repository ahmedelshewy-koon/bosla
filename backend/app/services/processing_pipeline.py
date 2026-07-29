"""End-to-end processing pipeline (pure, DB-free).

    parsed sheet + mapping  ->  ProcessingResult
        1. row_processor       — canonical rows + per-row issues
        2. order_aggregation   — orders/items + total/cost/profit + issues
        3. customer_service    — deduplicated customers

The import service consumes ``ProcessingResult`` and persists it in bulk.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.services import data_quality_service as dq
from app.services.customer_service import CustomerRecord, build_customers
from app.services.excel_parser import ParsedSheet
from app.services.order_aggregation_service import AggregatedOrder, aggregate_orders
from app.services.row_processor import CanonicalRow, process_rows


@dataclass(slots=True)
class ProcessingResult:
    rows: list[CanonicalRow]
    orders: list[AggregatedOrder]
    customers: list[CustomerRecord]
    issues: list[dq.Issue]
    store_id: int | None = None
    source_type: str = "MANUAL_UPLOAD"

    @property
    def valid_row_count(self) -> int:
        """Rows with no CRITICAL issue attached."""
        critical_rows = {
            i.source_row_index for i in self.issues
            if i.severity == "CRITICAL" and i.source_row_index is not None
        }
        return len(self.rows) - len(critical_rows)

    @property
    def distinct_order_count(self) -> int:
        numbers = {o.order_number for o in self.orders if o.order_number}
        singleton_null = sum(1 for o in self.orders if not o.order_number)
        return len(numbers) + singleton_null

    @property
    def date_range(self) -> tuple[datetime | None, datetime | None]:
        dates = [o.created_at_parsed for o in self.orders if o.created_at_parsed]
        return (min(dates), max(dates)) if dates else (None, None)


def run_pipeline(
    parsed: ParsedSheet,
    mapping: dict[str, str],
    status_map: dict[str, str] | None = None,
    total_setting: str = "auto",
    source_file: str | None = None,
    store_id: int | None = None,
    source_type: str = "MANUAL_UPLOAD",
) -> ProcessingResult:
    rows, row_issues = process_rows(parsed, mapping, status_map, source_file)
    orders, agg_issues = aggregate_orders(rows, total_setting, source_file)
    customers = build_customers(rows)
    return ProcessingResult(
        rows=rows,
        orders=orders,
        customers=customers,
        issues=row_issues + agg_issues,
        store_id=store_id,
        source_type=source_type,
    )
