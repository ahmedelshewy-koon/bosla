from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database.session import Base
from app.models.imports import Import
from app.models.order import Order
from app.schemas.filters import AnalyticsFilter
from app.services import analytics_service
from app.utils.payment import normalize_payment_brand


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Visa", "Visa"),
        ("VISA", "Visa"),
        ("visa", "Visa"),
        ("MasterCard", "Mastercard"),
        ("mastercard", "Mastercard"),
        ("MASTER", "Mastercard"),
        ("mada", "Mada"),
        ("MADA", "Mada"),
        ("apple_pay", "Apple Pay"),
        ("APPLEPAY - MASTER", "Apple Pay"),
        ("APPLEPAY - VISA", "Apple Pay"),
        ("APPLEPAY - MADA", "Apple Pay"),
        ("STC_PAY", "STC Pay"),
        ("URPAY", "urpay"),
        ("credit_card", "Credit Card"),
        ("POINT", "POINT"),
        ("VISA_MASTER", "Visa / Mastercard"),
    ],
)
def test_normalize_payment_brand(raw, expected):
    assert normalize_payment_brand(raw) == expected


@pytest.fixture()
def db():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()


def test_payment_analytics_groups_legacy_brand_variants(db):
    imported = Import(
        original_filename="payments.xlsx",
        stored_filename="payments.xlsx",
        file_hash="payment-groups",
        file_size=1,
        file_type="xlsx",
        status="COMPLETED",
    )
    db.add(imported)
    db.flush()

    brands = [
        "apple_pay",
        "APPLEPAY - MASTER",
        "APPLEPAY - VISA",
        "APPLEPAY - MADA",
        "Visa",
        "VISA",
        "MasterCard",
        "mastercard",
        "MASTER",
        "mada",
        "MADA",
    ]
    for index, brand in enumerate(brands, start=1):
        db.add(
            Order(
                import_id=imported.id,
                order_number=f"PAY-{index}",
                created_at_parsed=datetime(2026, 7, 1),
                has_valid_time=True,
                order_status_normalized="COMPLETED",
                order_total=100,
                profit=20,
                total_source="original",
                payment_brand=brand,
            )
        )
    db.flush()

    rows = analytics_service.payments(
        db,
        AnalyticsFilter(sales_status_scope="all"),
        "payment_brand",
    )
    by_brand = {row["value"]: row for row in rows}

    assert by_brand["Apple Pay"]["orders"] == 4
    assert by_brand["Apple Pay"]["total_sales"] == 400
    assert by_brand["Visa"]["orders"] == 2
    assert by_brand["Mastercard"]["orders"] == 3
    assert by_brand["Mada"]["orders"] == 2

    apple_pay_only = analytics_service.payments(
        db,
        AnalyticsFilter(sales_status_scope="all", payment_brand="Apple Pay"),
        "payment_brand",
    )
    assert len(apple_pay_only) == 1
    assert apple_pay_only[0]["value"] == "Apple Pay"
    assert apple_pay_only[0]["orders"] == 4
