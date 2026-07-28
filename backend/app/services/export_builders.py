"""Export report builders — the single source for every Excel/PDF export.

Both the synchronous export routes and background export jobs call these
builders, so a job-produced file is byte-for-byte the same logic as a direct
download (parity requirement). Each builder returns
``(content_bytes, filename, media_type)``.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.schemas.filters import AnalyticsFilter
from app.schemas.lifecycle import LifecycleFilter
from app.schemas.shift import ShiftFilter
from app.services import analytics_service as az
from app.services import customer_analytics, data_quality_summary, incomplete_service
from app.services import lifecycle_service, orders_service, shift_service
from app.services.excel_export_service import ExcelReport
from app.services.pdf_export_service import PdfReport

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PDF_MIME = "application/pdf"


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M")


def _filters_display(f: AnalyticsFilter) -> dict:
    d = f.model_dump(exclude_none=True)
    d.pop("sales_status_scope", None)
    return {k: str(v) for k, v in d.items()} or {"النطاق": "كل البيانات"}


# --------------------------------------------------------------------------- #
# Shared sheet fragments
# --------------------------------------------------------------------------- #
def vendor_sheet(report: ExcelReport, db: Session, f: AnalyticsFilter) -> None:
    vendors = az.vendors(db, f, limit=100)
    report.add_table_sheet(
        "الموردون",
        ["اسم المورد", "المبيعات", "الطلبات", "الكمية", "الربح", "الحصة %"],
        [[v["vendor_name"], v["total_sales"], v["distinct_orders"], v["quantity"], v["total_profit"], v["sales_share"]] for v in vendors],
        currency_columns={1, 4}, number_columns={2, 3},
    )


def product_sheet(report: ExcelReport, db: Session, f: AnalyticsFilter) -> None:
    products = az.products(db, f, limit=100)
    report.add_table_sheet(
        "المنتجات",
        ["اسم المنتج", "المورد", "المبيعات", "الطلبات", "الكمية", "الربح"],
        [[p["product_name"], p["vendor_name"], p["total_sales"], p["distinct_orders"], p["quantity"], p["total_profit"]] for p in products],
        currency_columns={2, 5}, number_columns={3, 4},
    )


# --------------------------------------------------------------------------- #
# Dashboard
# --------------------------------------------------------------------------- #
def dashboard_excel(db: Session, f: AnalyticsFilter) -> tuple[bytes, str, str]:
    kpis = az.summary(db, f)
    report = ExcelReport("تقرير لوحة المبيعات")
    report.add_summary_sheet(
        {
            "total_sales": ("إجمالي المبيعات", kpis["total_sales"]),
            "distinct_orders": ("عدد الطلبات", kpis["distinct_orders"]),
            "average_order_value": ("متوسط قيمة الطلب", kpis["average_order_value"]),
            "total_profit": ("إجمالي الربح", kpis["total_profit"]),
            "profit_margin": ("هامش الربح %", kpis["profit_margin"]),
            "distinct_customers": ("عدد العملاء", kpis["distinct_customers"]),
            "completed_order_rate": ("نسبة اكتمال الطلبات %", kpis["completed_order_rate"]),
            "incomplete_order_value": ("قيمة الطلبات غير المكتملة", kpis["incomplete_order_value"]),
        },
        _filters_display(f),
    )
    vendor_sheet(report, db, f)
    product_sheet(report, db, f)
    return report.finish(), f"bosla_dashboard_{_stamp()}.xlsx", XLSX_MIME


def dashboard_pdf(db: Session, f: AnalyticsFilter) -> tuple[bytes, str, str]:
    kpis = az.summary(db, f)
    report = PdfReport("تقرير لوحة المبيعات", _filters_display(f))
    report.add_kpi_cards([
        ("إجمالي المبيعات", f"{kpis['total_sales']:,.0f}"),
        ("عدد الطلبات", str(kpis["distinct_orders"])),
        ("متوسط قيمة الطلب", f"{kpis['average_order_value']:,.0f}"),
        ("إجمالي الربح", f"{kpis['total_profit']:,.0f}"),
        ("هامش الربح", f"{kpis['profit_margin']:.1f}%"),
        ("عدد العملاء", str(kpis["distinct_customers"])),
        ("نسبة الاكتمال", f"{kpis['completed_order_rate']:.1f}%"),
        ("طلبات غير مكتملة", str(kpis["incomplete_orders"])),
        ("قيمتها", f"{kpis['incomplete_order_value']:,.0f}"),
    ])
    vendors = az.vendors(db, f, limit=15)
    report.add_table(
        "أعلى الموردين",
        ["المورد", "المبيعات", "الطلبات", "الربح"],
        [[v["vendor_name"], f"{v['total_sales']:,.0f}", v["distinct_orders"], f"{v['total_profit']:,.0f}"] for v in vendors],
    )
    statuses = az.statuses(db, f)
    report.add_table(
        "توزيع حالات الطلبات",
        ["الحالة", "عدد الطلبات", "النسبة %"],
        [[s["status"], s["orders"], f"{s['share']:.1f}"] for s in statuses],
    )
    return report.finish(), f"bosla_report_{_stamp()}.pdf", PDF_MIME


# --------------------------------------------------------------------------- #
# Tabular exports
# --------------------------------------------------------------------------- #
def orders_excel(db: Session, f: AnalyticsFilter) -> tuple[bytes, str, str]:
    data = orders_service.list_orders(db, f, page=1, page_size=100000)
    report = ExcelReport("تقرير الطلبات")
    report.add_table_sheet(
        "الطلبات",
        ["رقم الطلب", "الرقم المرجعي", "التاريخ", "الإجمالي", "التكلفة", "الربح", "الحالة", "طريقة الدفع"],
        [[o["order_number"], o["reference_number"], o["created_at"], o["order_total"],
          o["total_cost"], o["profit"], o["status_normalized"], o["payment_method"]] for o in data["items"]],
        currency_columns={3, 4, 5},
    )
    return report.finish(), f"bosla_orders_{_stamp()}.xlsx", XLSX_MIME


def incomplete_excel(db: Session, f: AnalyticsFilter) -> tuple[bytes, str, str]:
    data = incomplete_service.listing(db, f, page=1, page_size=100000)
    report = ExcelReport("تقرير الطلبات غير المكتملة")
    report.add_table_sheet(
        "غير المكتملة",
        ["رقم الطلب", "الرقم المرجعي", "التاريخ", "عمر الطلب (ساعة)", "الإجمالي", "الحالة الأصلية", "الحالة المصنفة"],
        [[o["order_number"], o["reference_number"], o["created_at"], o["age_hours"],
          o["order_total"], o["status_original"], o["status_normalized"]] for o in data["items"]],
        currency_columns={4},
    )
    return report.finish(), f"bosla_incomplete_{_stamp()}.xlsx", XLSX_MIME


def customers_excel(db: Session, f: AnalyticsFilter) -> tuple[bytes, str, str]:
    rows = customer_analytics.list_customers(db, f)
    report = ExcelReport("تقرير العملاء")
    report.add_table_sheet(
        "العملاء",
        ["اسم العميل", "عدد الطلبات", "إجمالي المشتريات", "متوسط الطلب", "إجمالي الربح", "أول شراء", "آخر شراء", "الحالة"],
        [[c["display_name"], c["orders"], c["total_purchases"], c["average_order"], c["total_profit"],
          c["first_purchase"], c["last_purchase"], c["segment"]] for c in rows],
        currency_columns={2, 3, 4}, number_columns={1},
    )
    return report.finish(), f"bosla_customers_{_stamp()}.xlsx", XLSX_MIME


def vendors_excel(db: Session, f: AnalyticsFilter) -> tuple[bytes, str, str]:
    report = ExcelReport("تقرير الموردين")
    vendor_sheet(report, db, f)
    return report.finish(), f"bosla_vendors_{_stamp()}.xlsx", XLSX_MIME


def products_excel(db: Session, f: AnalyticsFilter) -> tuple[bytes, str, str]:
    report = ExcelReport("تقرير المنتجات")
    product_sheet(report, db, f)
    return report.finish(), f"bosla_products_{_stamp()}.xlsx", XLSX_MIME


def data_quality_excel(db: Session, f: AnalyticsFilter) -> tuple[bytes, str, str]:
    issues = data_quality_summary.issues(db, f, page=1, page_size=100000)
    report = ExcelReport("تقرير جودة البيانات")
    report.add_table_sheet(
        "المشكلات",
        ["درجة الخطورة", "رقم الطلب", "تاريخ الطلب", "رقم الصف", "اسم الحقل", "القيمة الحالية", "وصف المشكلة", "اسم الملف"],
        [[i["severity"], i["order_number"], i["order_date"], i["excel_row_number"], i["field_name"],
          i["original_value"], i["message_ar"], i["source_file"]] for i in issues["items"]],
        totals_row=False,
    )
    return report.finish(), f"bosla_data_quality_{_stamp()}.xlsx", XLSX_MIME


# --------------------------------------------------------------------------- #
# Shift-window report (analytics 'Employees' tab)
# --------------------------------------------------------------------------- #
def _shift_filters_display(f: ShiftFilter) -> dict:
    d = {}
    if f.user_name:
        d["الموظف"] = f.user_name
    d["من تاريخ"] = str(f.date_from)
    d["إلى تاريخ"] = str(f.date_to)
    d["من الساعة"] = f.time_from.strftime("%H:%M")
    d["إلى الساعة"] = f.time_to.strftime("%H:%M")
    if f.brand_name:
        d["البراند"] = f.brand_name
    return d


def shift_excel(db: Session, f: ShiftFilter) -> tuple[bytes, str, str]:
    brands = shift_service.brand_breakdown(db, f)
    daily = shift_service.daily_breakdown(db, f)
    orders = shift_service.listing(db, f, page=1, page_size=100000)
    report = ExcelReport("تقرير الشفت")
    report.add_summary_sheet(
        {
            "total_orders": ("عدد الطلبات", orders["total"]),
            "total_coins": ("إجمالي الكوينز", sum(b["total_coins"] for b in brands)),
        },
        _shift_filters_display(f),
    )
    report.add_table_sheet(
        "البراندات",
        ["البراند", "عدد الطلبات", "إجمالي الكوينز"],
        [[b["brand_name"], b["total_orders"], b["total_coins"]] for b in brands],
        number_columns={1, 2},
    )
    report.add_table_sheet(
        "التقرير اليومي",
        ["اليوم", "عدد الطلبات", "إجمالي الكوينز"],
        [[d["day"], d["total_orders"], d["total_coins"]] for d in daily],
        number_columns={1, 2},
    )
    report.add_table_sheet(
        "الطلبات",
        ["رقم الطلب", "التاريخ", "البراندات", "إجمالي الكوينز", "عدد الأصناف", "الإجمالي", "الحالة"],
        [[o["order_number"], o["created_at"], "، ".join(o["brands"]), o["total_coins"],
          o["item_count"], o["order_total"], o["status_normalized"]] for o in orders["items"]],
        currency_columns={5}, number_columns={3, 4},
    )
    return report.finish(), f"bosla_shift_{_stamp()}.xlsx", XLSX_MIME


# --------------------------------------------------------------------------- #
# Customer lifecycle
# --------------------------------------------------------------------------- #
LIFECYCLE_SEGMENTS = [
    ("new", "عملاء جدد"),
    ("existing", "عملاء حاليون"),
    ("reactivated", "عائدون بعد انقطاع"),
    ("retained", "محتفظ بهم"),
    ("lost", "عملاء مفقودون"),
]

MOVEMENT_HEADERS = [
    "اسم العميل", "الجوال", "عدد الطلبات", "الإيراد",
    "أول شراء", "آخر شراء", "آخر شراء سابق", "تاريخ العودة", "فجوة (يوم)", "إيراد معرض للفقد",
]


def _movement_rows(items: list[dict]) -> list[list]:
    return [[i["display_name"], i["mobile"], i["orders"], i["revenue"],
             i["first_purchase"], i["last_purchase"], i["previous_last_purchase_at"],
             i["reactivated_at"], i["gap_days"], i["revenue_at_risk"]] for i in items]


def lifecycle_kpis(s: dict) -> dict:
    seg = s["segments"]
    totals = s["totals"]
    fmt_rate = lambda v: "—" if v is None else f"{v:.1f}%"  # noqa: E731
    return {
        "new": ("عملاء جدد", seg["new"]["count"]),
        "existing": ("عملاء حاليون", seg["existing"]["count"]),
        "reactivated": ("عائدون بعد انقطاع", seg["reactivated"]["count"]),
        "retained": ("محتفظ بهم", seg["retained"]["count"]),
        "lost": ("مفقودون", seg["lost"]["count"]),
        "retention": ("نسبة الاحتفاظ", fmt_rate(totals["retention_rate"])),
        "churn": ("نسبة الفقد", fmt_rate(totals["churn_rate"])),
        "active": ("نشطون", s["active"]["count"]),
        "inactive": ("غير نشطين", s["inactive"]["count"]),
        "revenue_at_risk": ("إيراد معرض للفقد", seg["lost"]["revenue_at_risk"]),
    }


def customer_lifecycle_excel(db: Session, f: LifecycleFilter) -> tuple[bytes, str, str]:
    s = lifecycle_service.summary(db, f)
    report = ExcelReport("تقرير دورة حياة العملاء")
    report.add_summary_sheet(lifecycle_kpis(s), _filters_display(f))
    for segment, title in LIFECYCLE_SEGMENTS:
        moves = lifecycle_service.movements(db, f, segment, page=1, page_size=100000)
        report.add_table_sheet(
            title, MOVEMENT_HEADERS, _movement_rows(moves["items"]),
            currency_columns={3, 9}, number_columns={2, 8}, totals_row=False,
        )
    return report.finish(), f"bosla_customer_lifecycle_{_stamp()}.xlsx", XLSX_MIME


def customer_lifecycle_pdf(db: Session, f: LifecycleFilter) -> tuple[bytes, str, str]:
    s = lifecycle_service.summary(db, f)
    report = PdfReport("تقرير دورة حياة العملاء", _filters_display(f))
    report.add_kpi_cards([(label, str(value)) for label, value in lifecycle_kpis(s).values()])
    for segment, title in LIFECYCLE_SEGMENTS:
        moves = lifecycle_service.movements(db, f, segment, page=1, page_size=15)
        if not moves["items"]:
            continue
        report.add_table(
            f"{title} (أعلى 15)",
            ["العميل", "الطلبات", "الإيراد", "آخر شراء"],
            [[i["display_name"], i["orders"], f"{i['revenue']:,.0f}",
              (i["last_purchase"] or "")[:10]] for i in moves["items"]],
        )
    return report.finish(), f"bosla_customer_lifecycle_{_stamp()}.pdf", PDF_MIME


def customer_excel(db: Session, f: LifecycleFilter, key: str) -> tuple[bytes, str, str]:
    detail = customer_analytics.customer_detail(db, f, key)
    life = lifecycle_service.customer_lifecycle(db, f, key)
    kpi = detail["kpi"]
    report = ExcelReport("تقرير العميل")
    report.add_summary_sheet(
        {
            "orders": ("عدد الطلبات", kpi["orders"]),
            "purchases": ("إجمالي المشتريات", kpi["total_purchases"]),
            "profit": ("إجمالي الربح", kpi["total_profit"]),
            "avg": ("متوسط الطلب", kpi["average_order"]),
            "first": ("أول شراء", kpi["first_purchase"]),
            "last": ("آخر شراء", kpi["last_purchase"]),
            "segment": ("التصنيف", life["segment"] or "—"),
            "prev_last": ("آخر شراء سابق", life["previous_last_purchase_at"] or "—"),
            "gap": ("فجوة العودة (يوم)", life["gap_days"] if life["gap_days"] is not None else "—"),
            "weekday": ("أفضل يوم شراء",
                        life["best_weekday"]["weekday"] if life["best_weekday"] else "—"),
            "peak_hour": ("ساعة الذروة",
                          life["peak_hour"]["hour"] if life["peak_hour"] else "غير متاح"),
        },
        _filters_display(f),
    )
    report.add_table_sheet(
        "المنتجات",
        ["المنتج", "الكمية", "المبيعات"],
        [[p["product_name"], p["quantity"], p["sales"]] for p in detail["products"]],
        currency_columns={2},
    )
    return report.finish(), f"bosla_customer_{_stamp()}.xlsx", XLSX_MIME


def customer_pdf(db: Session, f: LifecycleFilter, key: str) -> tuple[bytes, str, str]:
    detail = customer_analytics.customer_detail(db, f, key)
    life = lifecycle_service.customer_lifecycle(db, f, key)
    kpi = detail["kpi"]
    report = PdfReport("تقرير العميل", _filters_display(f))
    report.add_kpi_cards([
        ("عدد الطلبات", str(kpi["orders"])),
        ("إجمالي المشتريات", f"{kpi['total_purchases']:,.0f}"),
        ("إجمالي الربح", f"{kpi['total_profit']:,.0f}"),
        ("متوسط الطلب", f"{kpi['average_order']:,.0f}"),
        ("التصنيف", life["segment"] or "—"),
        ("ساعة الذروة", str(life["peak_hour"]["hour"]) if life["peak_hour"] else "غير متاح"),
    ])
    if detail["products"]:
        report.add_table(
            "المنتجات",
            ["المنتج", "الكمية", "المبيعات"],
            [[p["product_name"], p["quantity"], f"{p['sales']:,.0f}"] for p in detail["products"][:20]],
        )
    return report.finish(), f"bosla_customer_{_stamp()}.pdf", PDF_MIME


# --------------------------------------------------------------------------- #
# Registry used by both sync routes and background jobs
# --------------------------------------------------------------------------- #
# kind -> (builder, needs_customer_key)
BUILDERS = {
    "dashboard_excel": (dashboard_excel, False),
    "dashboard_pdf": (dashboard_pdf, False),
    "orders_excel": (orders_excel, False),
    "incomplete_excel": (incomplete_excel, False),
    "customers_excel": (customers_excel, False),
    "vendors_excel": (vendors_excel, False),
    "products_excel": (products_excel, False),
    "data_quality_excel": (data_quality_excel, False),
    "customer_lifecycle_excel": (customer_lifecycle_excel, False),
    "customer_lifecycle_pdf": (customer_lifecycle_pdf, False),
    "customer_excel": (customer_excel, True),
    "customer_pdf": (customer_pdf, True),
}


def build_export(kind: str, db: Session, f: LifecycleFilter,
                 customer_key: str | None = None) -> tuple[bytes, str, str]:
    builder, needs_key = BUILDERS[kind]
    if needs_key:
        return builder(db, f, customer_key)
    return builder(db, f)
