"""Development-only demo data generator (section 41).

Builds an Excel workbook that exercises every edge case (completed/pending/failed/
cancelled, missing payment/vendor/product, invalid date, duplicate + multi-line
orders, repeated totals, calculated profit) and imports it through the real
pipeline. Never used by production analytics after real data exists.
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta
from pathlib import Path

from openpyxl import Workbook

from app.core.constants import ImportStatus
from app.database.session import SessionLocal
from app.models.imports import Import
from app.services import fingerprint, import_service
from app.services.column_mapper import suggest_mapping

HEADERS = [
    "Created At", "Order Number", "Order Status", "User Name", "Vendor Name",
    "Product Name", "Payment Method", "Payment Type", "Payment Brand", "Total",
    "Customer Name", "Mobile", "Unit Price", "Cost Price", "Qty", "Reference Number",
]

VENDORS = ["متجر الأناقة", "سوق التقنية", "دار الكتب", "بيت العطور", "الركن الرياضي"]
PRODUCTS = ["سماعات لاسلكية", "حقيبة جلد", "كتاب إدارة", "عطر شرقي", "حذاء رياضي",
            "ساعة ذكية", "لوحة مفاتيح", "قميص قطني"]
METHODS = ["HyperPay", "Geidea", "Salla", "Points"]
TYPES = ["online", "pos", "wallet"]
BRANDS = ["Mada", "Visa", "Mastercard", "Apple Pay", "STC Pay"]
STATUSES = ["completed", "مكتمل", "pending", "processing", "failed", "cancelled", "refunded", "قيد التنفيذ"]
NAMES = ["أحمد العتيبي", "سارة القحطاني", "محمد الدوسري", "نورة الشمري", "خالد الحربي",
         "ريم السالم", "فهد المطيري", "لمى الغامدي"]

# Calling codes for the demo customer base — Saudi-heavy with a Gulf/Arab spread
# so the per-country purchasing breakdown has multiple countries to show.
INTL_DIALS = ["966", "971", "965", "974", "973", "968", "20", "962", "961"]


def _mobile(rng: random.Random) -> str:
    """Mostly Saudi local numbers, with some international Gulf/Arab numbers."""
    if rng.random() < 0.6:
        return f"05{rng.randint(10000000, 99999999)}"  # Saudi local (05XXXXXXXX)
    return f"+{rng.choice(INTL_DIALS)}{rng.randint(500000000, 599999999)}"


def _rows() -> list[list]:
    rng = random.Random(42)
    rows: list[list] = []
    base = datetime(2026, 1, 5, 9, 0, 0)
    order_no = 10000

    for i in range(60):
        order_no += 1
        created = base + timedelta(days=i % 30, hours=rng.randint(0, 12), minutes=rng.randint(0, 59))
        status = rng.choice(STATUSES)
        name = rng.choice(NAMES)
        mobile = _mobile(rng)
        vendor = rng.choice(VENDORS)
        method = rng.choice(METHODS)
        ptype = rng.choice(TYPES)
        brand = rng.choice(BRANDS)
        ref = f"REF-{rng.randint(100000, 999999)}"

        # Multi-line order every 7th → 3 product rows sharing one repeated total.
        if i % 7 == 0:
            shared_total = rng.choice([300, 450, 600])
            for _ in range(3):
                product = rng.choice(PRODUCTS)
                qty = rng.randint(1, 3)
                unit = round(shared_total / 3, 2)
                cost = round(unit * 0.6, 2)
                rows.append([created.strftime("%Y-%m-%d %H:%M"), order_no, status, name,
                             vendor, product, method, ptype, brand, shared_total,
                             name, mobile, unit, cost, qty, ref])
            continue

        product = rng.choice(PRODUCTS)
        qty = rng.randint(1, 5)
        unit = rng.choice([49.9, 99, 149.5, 199, 249, 320])
        cost = round(unit * rng.uniform(0.5, 0.75), 2)
        total = round(unit * qty, 2)

        # Inject edge cases.
        payment_brand = brand
        vendor_cell = vendor
        product_cell = product
        date_cell = created.strftime("%Y-%m-%d %H:%M")
        total_cell = total
        if i % 11 == 0:
            payment_brand = ""            # missing payment brand
        if i % 13 == 0:
            vendor_cell = ""              # missing vendor
        if i % 17 == 0:
            product_cell = ""             # missing product
        if i % 19 == 0:
            date_cell = "not-a-date"      # invalid date
        if i % 23 == 0:
            total_cell = ""               # missing total → calculated from unit*qty

        rows.append([date_cell, order_no, status, name, vendor_cell, product_cell,
                     method, ptype, payment_brand, total_cell, name, mobile,
                     unit, cost, qty, ref])

    # Date-only rows (no time component) to exercise "الوقت غير متوفر".
    for i in range(5):
        order_no += 1
        d = (base + timedelta(days=40 + i)).strftime("%Y-%m-%d")
        rows.append([d, order_no, "completed", NAMES[i % len(NAMES)], VENDORS[0], PRODUCTS[0],
                     "HyperPay", "online", "Mada", 150, NAMES[i % len(NAMES)],
                     f"05{10000000 + i}", 150, 90, 1, f"REF-{200000 + i}"])

    # Loyalty-points redemptions: paid with points, so there is no monetary total
    # and no card type/brand. These must NOT be flagged as data-quality problems.
    for i in range(3):
        order_no += 1
        d = (base + timedelta(days=20 + i, hours=14)).strftime("%Y-%m-%d %H:%M")
        rows.append([d, order_no, "completed", NAMES[i % len(NAMES)], VENDORS[i % len(VENDORS)],
                     PRODUCTS[i % len(PRODUCTS)], "Points", "", "", "", NAMES[i % len(NAMES)],
                     f"05{20000000 + i}", "", "", 1, f"REF-{300000 + i}"])
    return rows


def generate_file(path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Sales"
    # A report title + blank row before the header, to exercise header detection.
    ws.append(["تقرير المبيعات - نماء"])
    ws.append([])
    ws.append(HEADERS)
    for row in _rows():
        ws.append(row)
    wb.save(path)


def generate_and_import() -> None:
    db = SessionLocal()
    try:
        upload_dir = Path(import_service.settings.UPLOAD_DIR)
        upload_dir.mkdir(parents=True, exist_ok=True)
        stored = "demo_namaa.xlsx"
        path = upload_dir / stored
        generate_file(path)

        imp = Import(
            original_filename="نماء - بيانات تجريبية.xlsx",
            stored_filename=stored,
            file_hash=fingerprint.file_hash(str(path)),
            file_size=path.stat().st_size,
            file_type="xlsx",
            status=ImportStatus.UPLOADED.value,
        )
        db.add(imp)
        db.flush()

        preview = import_service.preview(db, imp.id, "Sales", None)
        mapping = {
            s["source_column"]: s["system_field"]
            for s in preview["mapping"]["suggestions"]
            if s["system_field"]
        }
        import_service.set_mapping(db, imp.id, mapping, "Sales", preview["header_row_excel"], {"total_calculation": "auto"})
        result = import_service.confirm_import(db, imp.id, "force", None)
        print(f"[OK] demo import #{imp.id} completed: {result}")
    finally:
        db.close()


if __name__ == "__main__":
    generate_and_import()
