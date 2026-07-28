"""Export parity: lifecycle Excel/PDF carry the same numbers as the API."""

from __future__ import annotations

import io
from datetime import datetime

import pytest
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.api.routes.exports import (
    customer_excel,
    customer_lifecycle_excel,
    customer_lifecycle_pdf,
    customer_pdf,
)
from app.database.session import Base
from app.models.imports import Import
from app.models.order import Order
from app.schemas.lifecycle import LifecycleFilter
from app.services import lifecycle_service as svc

JUNE = LifecycleFilter(
    date_from=datetime(2026, 6, 1),
    date_to=datetime(2026, 6, 30, 23, 59, 59),
)


@pytest.fixture()
def db():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def seeded(db):
    imp = Import(original_filename="t.xlsx", stored_filename="x", file_hash="H",
                 file_size=1, file_type="xlsx", status="COMPLETED")
    db.add(imp)
    db.flush()
    data = [
        ("C_new", datetime(2026, 6, 5), 100.0),
        ("C_retained", datetime(2026, 5, 10), 80.0),
        ("C_retained", datetime(2026, 6, 12), 120.0),
        ("C_lost", datetime(2026, 5, 20), 300.0),
        ("C_react", datetime(2026, 3, 1), 50.0),
        ("C_react", datetime(2026, 6, 20), 90.0),
    ]
    for n, (key, dt, total) in enumerate(data):
        db.add(Order(import_id=imp.id, order_number=f"O{n}", customer_key=key,
                     created_at_parsed=dt, has_valid_time=True,
                     order_status_normalized="COMPLETED", order_total=total,
                     total_source="original"))
    db.flush()
    return db


def _summary_sheet_value(content: bytes, label: str):
    wb = load_workbook(io.BytesIO(content), read_only=True)
    ws = wb["الملخص"]
    for row in ws.iter_rows(values_only=True):
        if row and row[0] == label:
            return row[1]
    return None


def test_lifecycle_excel_matches_api(seeded):
    db = seeded
    s = svc.summary(db, JUNE)
    resp = customer_lifecycle_excel(f=JUNE, db=db, user=None)
    assert resp.status_code == 200
    content = resp.body
    assert content[:2] == b"PK"

    assert _summary_sheet_value(content, "عملاء جدد") == s["segments"]["new"]["count"]
    assert _summary_sheet_value(content, "محتفظ بهم") == s["segments"]["retained"]["count"]
    assert _summary_sheet_value(content, "مفقودون") == s["segments"]["lost"]["count"]
    assert _summary_sheet_value(content, "عائدون بعد انقطاع") == s["segments"]["reactivated"]["count"]
    assert (_summary_sheet_value(content, "إيراد معرض للفقد")
            == s["segments"]["lost"]["revenue_at_risk"])

    # Movement sheets exist per segment.
    wb = load_workbook(io.BytesIO(content), read_only=True)
    for sheet in ("عملاء جدد", "محتفظ بهم", "عملاء مفقودون"):
        assert sheet in wb.sheetnames


def test_lifecycle_pdf_generates(seeded):
    resp = customer_lifecycle_pdf(f=JUNE, db=seeded, user=None)
    assert resp.status_code == 200
    assert resp.body[:5] == b"%PDF-"


def test_customer_exports_generate(seeded):
    xls = customer_excel(key="C_react", f=JUNE, db=seeded, user=None)
    assert xls.status_code == 200 and xls.body[:2] == b"PK"
    pdf = customer_pdf(key="C_react", f=JUNE, db=seeded, user=None)
    assert pdf.status_code == 200 and pdf.body[:5] == b"%PDF-"
