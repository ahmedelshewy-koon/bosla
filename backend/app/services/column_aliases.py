"""Safe alias dictionary mapping normalized source headers → system fields.

Keys are already normalized via ``normalize_column_name`` (lowercase, underscores).
Both English and Arabic aliases are included, plus the "reversed word order"
variants the spec calls out (e.g. ``number_order`` for ``order_number``).
"""

from __future__ import annotations

from app.core.constants import SystemField
from app.utils.text import normalize_column_name

# field -> list of raw alias strings (will be normalized on load)
_RAW_ALIASES: dict[str, list[str]] = {
    SystemField.CREATED_AT.value: [
        "created_at", "created at", "createdat", "create_at", "date", "order_date",
        "date_created", "purchase_date", "transaction_date", "timestamp",
        "تاريخ", "تاريخ الطلب", "تاريخ الإنشاء", "تاريخ الانشاء", "التاريخ",
        "تاريخ الطلب والوقت", "تاريخ العملية",
    ],
    SystemField.ORDER_NUMBER.value: [
        "order_number", "order number", "order_no", "order_id", "orderid",
        "number_order", "order#", "no_order", "invoice_number", "invoice_no",
        "رقم الطلب", "رقم الفاتورة", "رقم العملية", "الطلب",
    ],
    SystemField.ORDER_STATUS.value: [
        "order_status", "order status", "status", "status_order", "state",
        "order_state", "payment_status",
        "حالة الطلب", "الحالة", "حالة", "حالة الدفع",
    ],
    SystemField.USER_NAME.value: [
        "user_name", "user name", "username", "name_user", "user", "buyer",
        "buyer_name", "account_name",
        "اسم المستخدم", "المستخدم", "المشتري",
    ],
    SystemField.VENDOR_NAME.value: [
        "vendor_name", "vendor name", "vendor", "name_vendor", "supplier",
        "supplier_name", "merchant", "merchant_name", "seller", "store",
        "اسم المورد", "المورد", "التاجر", "المتجر", "البائع",
    ],
    SystemField.PRODUCT_NAME.value: [
        "product_name", "product name", "product", "name_product", "item",
        "item_name", "service", "service_name",
        "اسم المنتج", "المنتج", "الصنف", "الخدمة",
    ],
    SystemField.PAYMENT_METHOD.value: [
        "payment_method", "payment method", "method_payment", "gateway",
        "payment_gateway", "payment_channel", "channel",
        "طريقة الدفع", "بوابة الدفع", "قناة الدفع",
    ],
    SystemField.PAYMENT_TYPE.value: [
        "payment_type", "payment type", "type_payment", "transaction_type",
        "pay_type",
        "نوع الدفع", "نوع العملية", "نوع المعاملة",
    ],
    SystemField.PAYMENT_BRAND.value: [
        "payment_brand", "payment brand", "brand_payment", "card_brand",
        "card_type", "scheme", "card_scheme",
        "علامة الدفع", "علامة البطاقة", "نوع البطاقة", "ماركة البطاقة",
    ],
    SystemField.TOTAL.value: [
        "total", "total_amount", "amount", "grand_total", "order_total",
        "net_total", "final_amount", "value", "price_total",
        "الإجمالي", "اجمالي الطلب", "إجمالي الطلب", "المبلغ", "الاجمالي",
        "القيمة", "المجموع",
    ],
    SystemField.REFERENCE_NUMBER.value: [
        "reference_number", "reference number", "number_reference", "reference",
        "ref", "ref_no", "ref_number", "transaction_reference", "txn_ref",
        "الرقم المرجعي", "المرجع", "رقم المرجع", "رقم مرجعي",
    ],
    SystemField.CUSTOMER_ID.value: [
        "customer_id", "customer id", "cust_id", "client_id",
        "رقم العميل", "معرف العميل",
    ],
    SystemField.CUSTOMER_NAME.value: [
        "customer_name", "customer name", "name_customer", "customer", "client",
        "client_name", "full_name",
        "اسم العميل", "العميل", "اسم الزبون",
    ],
    SystemField.MOBILE.value: [
        "mobile", "mobile_number", "mobile_no", "cell", "cellphone", "gsm",
        "customer_phone", "customer phone", "customer_mobile", "customer mobile",
        "رقم الجوال", "الجوال", "الموبايل", "جوال",
        "جوال العميل", "رقم جوال العميل", "رقم جوال",
    ],
    SystemField.PHONE.value: [
        "phone", "phone_number", "phone_no", "tel", "telephone", "contact",
        "رقم الهاتف", "الهاتف", "التليفون",
    ],
    SystemField.BRAND_NAME.value: [
        "brand_name", "brand name", "brand", "manufacturer",
        "العلامة التجارية", "الماركة", "العلامة",
    ],
    SystemField.PRODUCT_ID.value: [
        "product_id", "product id", "sku", "item_id", "item_code", "product_code",
        "رقم المنتج", "معرف المنتج", "كود المنتج",
    ],
    SystemField.COINS_NUM.value: [
        "coins_num", "coins", "coins_number", "points",
        "عدد النقاط", "النقاط", "عدد العملات",
    ],
    SystemField.UNIT_PRICE.value: [
        "unit_price", "unit price", "price", "selling_price", "sale_price",
        "price_unit", "unit_cost_sale",
        "سعر الوحدة", "السعر", "سعر البيع", "سعر القطعة",
    ],
    SystemField.COST_PRICE.value: [
        "cost_price", "cost price", "cost", "buy_price", "purchase_price",
        "price_cost", "unit_cost",
        "سعر التكلفة", "التكلفة", "سعر الشراء", "تكلفة الوحدة",
    ],
    SystemField.QTY.value: [
        "qty", "quantity", "qnty", "count", "units", "no_of_items", "pieces",
        "الكمية", "العدد", "الكميه",
    ],
    SystemField.COST_SOLD.value: [
        "cost_sold", "cost of goods sold", "cogs", "total_cost", "cost_of_sales",
        "تكلفة المبيعات", "تكلفة البضاعة المباعة", "اجمالي التكلفة",
    ],
    SystemField.PROFIT.value: [
        "profit", "net_profit", "margin", "gain", "earnings",
        "الربح", "صافي الربح", "الأرباح", "المكسب",
    ],
}


def build_alias_index() -> dict[str, str]:
    """Return ``{normalized_alias: system_field}``. Exact-match lookup table."""
    index: dict[str, str] = {}
    for field, aliases in _RAW_ALIASES.items():
        for alias in aliases:
            index[normalize_column_name(alias)] = field
    return index


ALIAS_INDEX: dict[str, str] = build_alias_index()

# Fields that legitimately may appear more than once in a single source column
# set are none — mapping is 1:1 by default. Kept explicit for clarity.
ALLOW_DUPLICATE_TARGET: set[str] = set()
