from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.api.deps import require_viewer
from app.database.session import get_db
from app.models.user import User
from app.schemas.filters import AnalyticsFilter, analytics_filter_params
from app.services import analytics_service as az
from app.services import customer_analytics, data_quality_summary, incomplete_service
from app.services import orders_service
from app.services.excel_export_service import ExcelReport
from app.services.pdf_export_service import PdfReport

router = APIRouter()

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M")


def _filters_display(f: AnalyticsFilter) -> dict:
    d = f.model_dump(exclude_none=True)
    d.pop("sales_status_scope", None)
    return {k: str(v) for k, v in d.items()} or {"النطاق": "كل البيانات"}


def _xlsx(content: bytes, name: str) -> Response:
    return Response(
        content=content, media_type=XLSX_MIME,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


def _pdf(content: bytes, name: str) -> Response:
    return Response(
        content=content, media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


# --------------------------------------------------------------------------- #
# Dashboard
# --------------------------------------------------------------------------- #
@router.post("/dashboard/excel")
def dashboard_excel(f: AnalyticsFilter = Depends(analytics_filter_params),
                    db: Session = Depends(get_db), user: User = Depends(require_viewer)):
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
    _vendor_sheet(report, db, f)
    _product_sheet(report, db, f)
    return _xlsx(report.finish(), f"namaa_dashboard_{_stamp()}.xlsx")


def _vendor_sheet(report: ExcelReport, db, f):
    vendors = az.vendors(db, f, limit=100)
    report.add_table_sheet(
        "الموردون",
        ["اسم المورد", "المبيعات", "الطلبات", "الكمية", "الربح", "الحصة %"],
        [[v["vendor_name"], v["total_sales"], v["distinct_orders"], v["quantity"], v["total_profit"], v["sales_share"]] for v in vendors],
        currency_columns={1, 4}, number_columns={2, 3},
    )


def _product_sheet(report: ExcelReport, db, f):
    products = az.products(db, f, limit=100)
    report.add_table_sheet(
        "المنتجات",
        ["اسم المنتج", "المورد", "المبيعات", "الطلبات", "الكمية", "الربح"],
        [[p["product_name"], p["vendor_name"], p["total_sales"], p["distinct_orders"], p["quantity"], p["total_profit"]] for p in products],
        currency_columns={2, 5}, number_columns={3, 4},
    )


@router.post("/dashboard/pdf")
@router.post("/report/pdf")
def dashboard_pdf(f: AnalyticsFilter = Depends(analytics_filter_params),
                  db: Session = Depends(get_db), user: User = Depends(require_viewer)):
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
    return _pdf(report.finish(), f"namaa_report_{_stamp()}.pdf")


# --------------------------------------------------------------------------- #
# Tabular Excel exports
# --------------------------------------------------------------------------- #
@router.post("/orders/excel")
def orders_excel(f: AnalyticsFilter = Depends(analytics_filter_params),
                 db: Session = Depends(get_db), user: User = Depends(require_viewer)):
    data = orders_service.list_orders(db, f, page=1, page_size=100000)
    report = ExcelReport("تقرير الطلبات")
    report.add_table_sheet(
        "الطلبات",
        ["رقم الطلب", "الرقم المرجعي", "التاريخ", "الإجمالي", "التكلفة", "الربح", "الحالة", "طريقة الدفع"],
        [[o["order_number"], o["reference_number"], o["created_at"], o["order_total"],
          o["total_cost"], o["profit"], o["status_normalized"], o["payment_method"]] for o in data["items"]],
        currency_columns={3, 4, 5},
    )
    return _xlsx(report.finish(), f"namaa_orders_{_stamp()}.xlsx")


@router.post("/incomplete-orders/excel")
def incomplete_excel(f: AnalyticsFilter = Depends(analytics_filter_params),
                     db: Session = Depends(get_db), user: User = Depends(require_viewer)):
    data = incomplete_service.listing(db, f, page=1, page_size=100000)
    report = ExcelReport("تقرير الطلبات غير المكتملة")
    report.add_table_sheet(
        "غير المكتملة",
        ["رقم الطلب", "الرقم المرجعي", "التاريخ", "عمر الطلب (ساعة)", "الإجمالي", "الحالة الأصلية", "الحالة المصنفة"],
        [[o["order_number"], o["reference_number"], o["created_at"], o["age_hours"],
          o["order_total"], o["status_original"], o["status_normalized"]] for o in data["items"]],
        currency_columns={4},
    )
    return _xlsx(report.finish(), f"namaa_incomplete_{_stamp()}.xlsx")


@router.post("/customers/excel")
def customers_excel(f: AnalyticsFilter = Depends(analytics_filter_params),
                    db: Session = Depends(get_db), user: User = Depends(require_viewer)):
    rows = customer_analytics.list_customers(db, f)
    report = ExcelReport("تقرير العملاء")
    report.add_table_sheet(
        "العملاء",
        ["اسم العميل", "عدد الطلبات", "إجمالي المشتريات", "متوسط الطلب", "إجمالي الربح", "أول شراء", "آخر شراء", "الحالة"],
        [[c["display_name"], c["orders"], c["total_purchases"], c["average_order"], c["total_profit"],
          c["first_purchase"], c["last_purchase"], c["segment"]] for c in rows],
        currency_columns={2, 3, 4}, number_columns={1},
    )
    return _xlsx(report.finish(), f"namaa_customers_{_stamp()}.xlsx")


@router.post("/vendors/excel")
def vendors_excel(f: AnalyticsFilter = Depends(analytics_filter_params),
                  db: Session = Depends(get_db), user: User = Depends(require_viewer)):
    report = ExcelReport("تقرير الموردين")
    _vendor_sheet(report, db, f)
    return _xlsx(report.finish(), f"namaa_vendors_{_stamp()}.xlsx")


@router.post("/products/excel")
def products_excel(f: AnalyticsFilter = Depends(analytics_filter_params),
                   db: Session = Depends(get_db), user: User = Depends(require_viewer)):
    report = ExcelReport("تقرير المنتجات")
    _product_sheet(report, db, f)
    return _xlsx(report.finish(), f"namaa_products_{_stamp()}.xlsx")


@router.post("/data-quality/excel")
def data_quality_excel(f: AnalyticsFilter = Depends(analytics_filter_params),
                       db: Session = Depends(get_db), user: User = Depends(require_viewer)):
    issues = data_quality_summary.issues(db, f, page=1, page_size=100000)
    report = ExcelReport("تقرير جودة البيانات")
    report.add_table_sheet(
        "المشكلات",
        ["درجة الخطورة", "رقم الطلب", "تاريخ الطلب", "رقم الصف", "اسم الحقل", "القيمة الحالية", "وصف المشكلة", "اسم الملف"],
        [[i["severity"], i["order_number"], i["order_date"], i["excel_row_number"], i["field_name"],
          i["original_value"], i["message_ar"], i["source_file"]] for i in issues["items"]],
        totals_row=False,
    )
    return _xlsx(report.finish(), f"namaa_data_quality_{_stamp()}.xlsx")
