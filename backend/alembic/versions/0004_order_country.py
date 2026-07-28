"""add orders.country_code (phone-derived buyer country) + backfill

The buyer's country used to be resolved in Python on every analytics request
(customer_key -> mobile -> calling-code prefix). It is now stored on the order
at import time so country slicing/aggregation happens in SQL. This migration
adds the indexed column and backfills existing orders using the exact same
attribution: the customer's stored mobile first, else the key itself when it
*is* a phone number (digits-only); identity keys (id:/name:/user:) resolve to
"XX" (unknown); orders with no customer_key keep NULL.

Revision ID: 0004_order_country
Revises: 0003_refresh_sessions
Create Date: 2026-07-22
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.utils.country import country_from_phone

revision = "0004_order_country"
down_revision = "0003_refresh_sessions"
branch_labels = None
depends_on = None

_BATCH = 500


def upgrade() -> None:
    op.add_column("orders", sa.Column("country_code", sa.String(length=8), nullable=True))
    op.create_index(op.f("ix_orders_country_code"), "orders", ["country_code"], unique=False)
    _backfill(op.get_bind())


def _backfill(bind) -> None:
    """Populate country_code for pre-existing orders (no-op on an empty DB)."""
    keys = [
        r[0]
        for r in bind.execute(sa.text(
            "SELECT DISTINCT customer_key FROM orders WHERE customer_key IS NOT NULL"
        ))
    ]
    if not keys:
        return

    # Stored mobile per key (first non-null wins — keys can recur across imports),
    # mirroring the legacy analytics_service._key_to_mobile resolution.
    key_to_mobile: dict[str, str | None] = {}
    for key, mobile in bind.execute(
        sa.text("SELECT customer_key, mobile_normalized FROM customers")
    ):
        if key not in key_to_mobile or (key_to_mobile[key] is None and mobile):
            key_to_mobile[key] = mobile

    keys_by_code: dict[str, list[str]] = {}
    for key in keys:
        mobile = key_to_mobile.get(key) or (key if str(key).isdigit() else None)
        keys_by_code.setdefault(country_from_phone(mobile).code, []).append(key)

    stmt = sa.text(
        "UPDATE orders SET country_code = :code WHERE customer_key IN :keys"
    ).bindparams(sa.bindparam("keys", expanding=True))
    for code, code_keys in keys_by_code.items():
        for i in range(0, len(code_keys), _BATCH):
            bind.execute(stmt, {"code": code, "keys": code_keys[i:i + _BATCH]})


def downgrade() -> None:
    op.drop_index(op.f("ix_orders_country_code"), table_name="orders")
    op.drop_column("orders", "country_code")
