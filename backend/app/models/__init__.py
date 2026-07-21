"""ORM models. Importing this package registers every table on ``Base.metadata``."""

from app.models.audit_log import AuditLog
from app.models.customer import Customer
from app.models.data_quality import DataQualityIssue
from app.models.imports import Import
from app.models.mapping_template import MappingTemplate
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.product_suggestion import ProductSuggestionAction
from app.models.source_row import SourceRow
from app.models.status_mapping import StatusMapping
from app.models.user import User

__all__ = [
    "AuditLog",
    "Customer",
    "DataQualityIssue",
    "Import",
    "MappingTemplate",
    "Order",
    "OrderItem",
    "ProductSuggestionAction",
    "SourceRow",
    "StatusMapping",
    "User",
]
