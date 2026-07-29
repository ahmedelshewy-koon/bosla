"""Canonical domain constants shared across parsing, validation and analytics.

Keeping these centralised (rather than scattered as string literals) is what lets
the calculation rules stay testable and consistent — a hard requirement of the spec.
"""

from __future__ import annotations

from enum import Enum


# --------------------------------------------------------------------------- #
# Canonical system fields (the target of column mapping)
# --------------------------------------------------------------------------- #
class SystemField(str, Enum):
    CREATED_AT = "created_at"
    ORDER_NUMBER = "order_number"
    ORDER_STATUS = "order_status"
    USER_NAME = "user_name"
    VENDOR_NAME = "vendor_name"
    PRODUCT_NAME = "product_name"
    PAYMENT_METHOD = "payment_method"
    PAYMENT_TYPE = "payment_type"
    PAYMENT_BRAND = "payment_brand"
    TOTAL = "total"
    # Optional / additional
    CUSTOMER_ID = "customer_id"
    CUSTOMER_NAME = "customer_name"
    MOBILE = "mobile"
    PHONE = "phone"
    BRAND_NAME = "brand_name"
    PRODUCT_ID = "product_id"
    COINS_NUM = "coins_num"
    UNIT_PRICE = "unit_price"
    COST_PRICE = "cost_price"
    QTY = "qty"
    COST_SOLD = "cost_sold"
    PROFIT = "profit"
    REFERENCE_NUMBER = "reference_number"


# Fields that must exist for a safe import (the parser blocks/mandates mapping).
REQUIRED_FIELDS: set[str] = {
    SystemField.ORDER_NUMBER.value,
    SystemField.CREATED_AT.value,
    SystemField.TOTAL.value,
}

# Critical fields for data-quality validation (section 17).
CRITICAL_FIELDS: list[str] = [
    SystemField.CREATED_AT.value,
    SystemField.ORDER_NUMBER.value,
    SystemField.ORDER_STATUS.value,
    SystemField.USER_NAME.value,
    SystemField.VENDOR_NAME.value,
    SystemField.PRODUCT_NAME.value,
    SystemField.TOTAL.value,
]

PAYMENT_FIELDS: list[str] = [
    SystemField.PAYMENT_METHOD.value,
    SystemField.PAYMENT_TYPE.value,
    SystemField.PAYMENT_BRAND.value,
]

NUMERIC_FIELDS: list[str] = [
    SystemField.TOTAL.value,
    SystemField.UNIT_PRICE.value,
    SystemField.COST_PRICE.value,
    SystemField.QTY.value,
    SystemField.COST_SOLD.value,
    SystemField.PROFIT.value,
    SystemField.COINS_NUM.value,
]


# --------------------------------------------------------------------------- #
# Order status normalization (section 15)
# --------------------------------------------------------------------------- #
class OrderStatus(str, Enum):
    COMPLETED = "COMPLETED"
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    REFUNDED = "REFUNDED"
    UNKNOWN = "UNKNOWN"


# Statuses that count as "incomplete" by default (section 16).
DEFAULT_INCOMPLETE_STATUSES: set[str] = {
    OrderStatus.PENDING.value,
    OrderStatus.PROCESSING.value,
    OrderStatus.FAILED.value,
    OrderStatus.UNKNOWN.value,
}
OPTIONAL_INCOMPLETE_STATUSES: set[str] = {
    OrderStatus.CANCELLED.value,
    OrderStatus.REFUNDED.value,
}

# Default seed for the configurable status-mapping table. Keys are already
# normalized (lowercase, trimmed); Arabic variants included.
DEFAULT_STATUS_MAP: dict[str, str] = {
    # COMPLETED
    "completed": "COMPLETED", "complete": "COMPLETED", "success": "COMPLETED",
    "successful": "COMPLETED", "paid": "COMPLETED", "delivered": "COMPLETED",
    "fulfilled": "COMPLETED", "done": "COMPLETED",
    "مكتمل": "COMPLETED", "ناجح": "COMPLETED", "مدفوع": "COMPLETED",
    "تم": "COMPLETED", "تم التنفيذ": "COMPLETED", "تم بنجاح": "COMPLETED",
    # PENDING
    "pending": "PENDING", "created": "PENDING", "waiting": "PENDING",
    "under_review": "PENDING", "on_hold": "PENDING",
    "قيد الانتظار": "PENDING", "معلق": "PENDING", "تحت المراجعة": "PENDING",
    "بانتظار التنفيذ": "PENDING",
    # PROCESSING
    "processing": "PROCESSING", "in_progress": "PROCESSING", "working": "PROCESSING",
    "جاري التنفيذ": "PROCESSING", "قيد التنفيذ": "PROCESSING", "جاري المعالجة": "PROCESSING",
    # FAILED
    "failed": "FAILED", "rejected": "FAILED", "declined": "FAILED", "error": "FAILED",
    "فشل": "FAILED", "فاشل": "FAILED", "مرفوض": "FAILED", "خطأ": "FAILED",
    # CANCELLED
    "cancelled": "CANCELLED", "canceled": "CANCELLED", "cancel": "CANCELLED",
    "ملغي": "CANCELLED", "ملغى": "CANCELLED", "تم الإلغاء": "CANCELLED",
    # REFUNDED
    "refunded": "REFUNDED", "refund": "REFUNDED", "reversed": "REFUNDED",
    "مسترجع": "REFUNDED", "تم الاسترجاع": "REFUNDED", "مرتجع": "REFUNDED",
}


# --------------------------------------------------------------------------- #
# Data-quality issue taxonomy (section 17)
# --------------------------------------------------------------------------- #
class Severity(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class IssueType(str, Enum):
    MISSING_VALUE = "MISSING_VALUE"
    INVALID_DATE = "INVALID_DATE"
    INVALID_NUMBER = "INVALID_NUMBER"
    UNCALCULABLE_TOTAL = "UNCALCULABLE_TOTAL"
    UNKNOWN_STATUS = "UNKNOWN_STATUS"
    MISSING_IDENTITY = "MISSING_IDENTITY"
    DUPLICATE_MAPPING = "DUPLICATE_MAPPING"
    MISSING_REQUIRED_COLUMN = "MISSING_REQUIRED_COLUMN"
    CALCULATED_VALUE = "CALCULATED_VALUE"
    AMBIGUOUS_ORDER_TOTAL = "AMBIGUOUS_ORDER_TOTAL"


# Per-field severity when a value is missing (section 17).
FIELD_SEVERITY: dict[str, Severity] = {
    SystemField.ORDER_NUMBER.value: Severity.CRITICAL,
    SystemField.CREATED_AT.value: Severity.CRITICAL,
    SystemField.TOTAL.value: Severity.CRITICAL,
    SystemField.ORDER_STATUS.value: Severity.HIGH,
    SystemField.USER_NAME.value: Severity.HIGH,
    SystemField.VENDOR_NAME.value: Severity.HIGH,
    SystemField.PRODUCT_NAME.value: Severity.HIGH,
    SystemField.PAYMENT_METHOD.value: Severity.MEDIUM,
    SystemField.PAYMENT_TYPE.value: Severity.MEDIUM,
    SystemField.PAYMENT_BRAND.value: Severity.MEDIUM,
    SystemField.REFERENCE_NUMBER.value: Severity.MEDIUM,
    SystemField.PROFIT.value: Severity.LOW,
    SystemField.COST_SOLD.value: Severity.LOW,
}


# --------------------------------------------------------------------------- #
# Value-source provenance (sections 11, 14)
# --------------------------------------------------------------------------- #
class ValueSource(str, Enum):
    ORIGINAL = "original"
    CALCULATED = "calculated"
    MISSING = "missing"
    POINTS = "points"  # loyalty-points redemption → no monetary value (by design)


class TotalCalculationMode(str, Enum):
    LINE_TOTALS = "line_totals"          # each row is a distinct line total → sum
    ORDER_LEVEL = "order_level"          # total repeated per row → count once
    NEEDS_REVIEW = "needs_review"        # ambiguous
    PER_ROW_FORCED = "per_row"           # import setting override
    PER_ORDER_FORCED = "total_per_order" # import setting override


# --------------------------------------------------------------------------- #
# Tokens treated as "empty" (section 12)
# --------------------------------------------------------------------------- #
EMPTY_TOKENS: set[str] = {
    "", "null", "nan", "n/a", "na", "-", "--", "undefined", "none", "؟", "?",
}


# --------------------------------------------------------------------------- #
# Sales status scope (dashboard revenue rule, section 21)
# --------------------------------------------------------------------------- #
class SalesStatusScope(str, Enum):
    COMPLETED_ONLY = "completed_only"
    ALL = "all"


# --------------------------------------------------------------------------- #
# Import lifecycle
# --------------------------------------------------------------------------- #
class ImportStatus(str, Enum):
    UPLOADED = "UPLOADED"
    PREVIEWED = "PREVIEWED"
    MAPPED = "MAPPED"
    VALIDATED = "VALIDATED"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    REPLACED = "REPLACED"


class ImportSourceType(str, Enum):
    MANUAL_UPLOAD = "MANUAL_UPLOAD"
    API_SYNC = "API_SYNC"


class DuplicateAction(str, Enum):
    CANCEL = "cancel"
    REPLACE = "replace"
    MERGE = "merge"
    FORCE = "force"


class UserRole(str, Enum):
    ADMIN = "admin"
    ANALYST = "analyst"
    VIEWER = "viewer"


# Arabic display labels for statuses (used by exports / server-rendered text).
STATUS_LABELS_AR: dict[str, str] = {
    OrderStatus.COMPLETED.value: "مكتمل",
    OrderStatus.PENDING.value: "قيد الانتظار",
    OrderStatus.PROCESSING.value: "قيد التنفيذ",
    OrderStatus.FAILED.value: "فشل",
    OrderStatus.CANCELLED.value: "ملغي",
    OrderStatus.REFUNDED.value: "مسترجع",
    OrderStatus.UNKNOWN.value: "غير معروف",
}

SEVERITY_LABELS_AR: dict[str, str] = {
    Severity.CRITICAL.value: "حرجة",
    Severity.HIGH.value: "عالية",
    Severity.MEDIUM.value: "متوسطة",
    Severity.LOW.value: "منخفضة",
}

# Arabic labels for canonical fields (issue messages / exports).
FIELD_LABELS_AR: dict[str, str] = {
    SystemField.CREATED_AT.value: "تاريخ الطلب",
    SystemField.ORDER_NUMBER.value: "رقم الطلب",
    SystemField.ORDER_STATUS.value: "حالة الطلب",
    SystemField.USER_NAME.value: "اسم المستخدم",
    SystemField.VENDOR_NAME.value: "اسم المورد",
    SystemField.PRODUCT_NAME.value: "اسم المنتج",
    SystemField.PAYMENT_METHOD.value: "طريقة الدفع",
    SystemField.PAYMENT_TYPE.value: "نوع الدفع",
    SystemField.PAYMENT_BRAND.value: "علامة الدفع",
    SystemField.TOTAL.value: "إجمالي الطلب",
    SystemField.REFERENCE_NUMBER.value: "الرقم المرجعي",
    SystemField.CUSTOMER_NAME.value: "اسم العميل",
    SystemField.MOBILE.value: "رقم الجوال",
    SystemField.UNIT_PRICE.value: "سعر الوحدة",
    SystemField.COST_PRICE.value: "سعر التكلفة",
    SystemField.QTY.value: "الكمية",
    SystemField.COST_SOLD.value: "تكلفة المبيعات",
    SystemField.PROFIT.value: "الربح",
}

# Placeholder shown when a value is unavailable (section 45, scenario 8).
NOT_AVAILABLE_AR = "غير متوفر"
NO_TIME_AR = "الوقت غير متوفر"

# Loyalty-points redemptions carry no card brand by design (see app.utils.payment);
# in the payment-brand breakdown they surface under this label instead of
# NOT_AVAILABLE_AR, which is reserved for a genuinely missing brand.
LOYALTY_POINTS_LABEL = "POINT"
