"""Build deduplicated customer records from canonical rows (section 12)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.services.row_processor import CanonicalRow


@dataclass(slots=True)
class CustomerRecord:
    customer_key: str
    customer_id: str | None
    display_name: str | None
    user_name: str | None
    customer_name: str | None
    mobile_original: str | None
    mobile_normalized: str | None
    first_purchase_at: datetime | None
    last_purchase_at: datetime | None


def build_customers(rows: list[CanonicalRow]) -> list[CustomerRecord]:
    by_key: dict[str, CustomerRecord] = {}
    for row in rows:
        if not row.customer_key:
            continue
        rec = by_key.get(row.customer_key)
        if rec is None:
            rec = CustomerRecord(
                customer_key=row.customer_key,
                customer_id=row.customer_id,
                display_name=row.customer_display_name,
                user_name=row.user_name,
                customer_name=row.customer_name,
                mobile_original=row.mobile_original,
                mobile_normalized=row.mobile_normalized,
                first_purchase_at=row.created_at_parsed,
                last_purchase_at=row.created_at_parsed,
            )
            by_key[row.customer_key] = rec
        else:
            # Enrich missing attributes and widen the purchase window.
            rec.customer_id = rec.customer_id or row.customer_id
            rec.display_name = rec.display_name or row.customer_display_name
            rec.customer_name = rec.customer_name or row.customer_name
            rec.user_name = rec.user_name or row.user_name
            rec.mobile_original = rec.mobile_original or row.mobile_original
            rec.mobile_normalized = rec.mobile_normalized or row.mobile_normalized
            if row.created_at_parsed:
                if rec.first_purchase_at is None or row.created_at_parsed < rec.first_purchase_at:
                    rec.first_purchase_at = row.created_at_parsed
                if rec.last_purchase_at is None or row.created_at_parsed > rec.last_purchase_at:
                    rec.last_purchase_at = row.created_at_parsed
    return list(by_key.values())
