"""Central audit event taxonomy, categories, and severity/result classification
(Phase 7, sections 3-4). Backend logic — never the frontend — assigns severity
and result.

Only events for operations that actually exist in this codebase are listed
here. A handful of legacy call sites (the flat, pre-tenant admin user API in
``app/api/routes/users.py``) use their own historical action strings
(``users.create`` etc.) predating this taxonomy; those still work (any string
is accepted by ``AuditService.record``) and fall back to
``DEFAULT_CATEGORY``/``info`` classification rather than being force-migrated,
since renaming them has no functional benefit and would touch unrelated code.
"""

from __future__ import annotations

from enum import StrEnum


class AuditCategory(StrEnum):
    AUTHENTICATION = "authentication"
    INVITATION = "invitation"
    USER_PERMISSION = "user_permission"
    ADMIN_ACCESS = "admin_access"
    IMPORT_DATA = "import_data"
    SETTINGS_INTEGRATION = "settings_integration"


class AuditSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class AuditResult(StrEnum):
    SUCCESS = "success"
    FAILURE = "failure"
    BLOCKED = "blocked"


class AuditEventType(StrEnum):
    # Authentication
    LOGIN_SUCCEEDED = "login_succeeded"
    LOGIN_FAILED = "login_failed"
    LOGOUT = "logout"
    REFRESH_SUCCEEDED = "refresh_succeeded"
    REFRESH_FAILED = "refresh_failed"
    PASSWORD_CHANGED = "password_changed"
    ACCOUNT_ACTIVATED = "account_activated"
    SESSION_REVOKED = "session_revoked"

    # Invitations
    INVITATION_CREATED = "invitation_created"
    INVITATION_SENT = "invitation_sent"
    INVITATION_SEND_FAILED = "invitation_send_failed"
    INVITATION_RESENT = "invitation_resent"
    INVITATION_CANCELLED = "invitation_cancelled"
    INVITATION_EXPIRED = "invitation_expired"
    INVITATION_ACCEPTED = "invitation_accepted"

    # Users & permissions
    USER_CREATED = "user_created"
    USER_ACTIVATED = "user_activated"
    USER_DEACTIVATED = "user_deactivated"
    MEMBERSHIP_ADDED = "membership_added"
    MEMBERSHIP_ROLE_CHANGED = "membership_role_changed"
    MEMBERSHIP_DEACTIVATED = "membership_deactivated"
    MEMBERSHIP_REACTIVATED = "membership_reactivated"
    STORE_MEMBERSHIP_ADDED = "store_membership_added"
    STORE_MEMBERSHIP_ROLE_CHANGED = "store_membership_role_changed"
    STORE_MEMBERSHIP_DEACTIVATED = "store_membership_deactivated"
    STORE_MEMBERSHIP_REACTIVATED = "store_membership_reactivated"

    # Administrative access
    ADMIN_STORE_ACCESS = "admin_store_access"
    ORGANIZATION_SWITCHED = "organization_switched"
    STORE_SWITCHED = "store_switched"
    PERMISSION_DENIED = "permission_denied"
    CROSS_SCOPE_ACCESS_BLOCKED = "cross_scope_access_blocked"

    # Import / data
    IMPORT_UPLOADED = "import_uploaded"
    IMPORT_CONFIRMED = "import_confirmed"
    IMPORT_REPROCESSED = "import_reprocessed"
    IMPORT_DELETED = "import_deleted"
    DUPLICATE_IMPORT_DETECTED = "duplicate_import_detected"
    DATA_EXPORTED = "data_exported"
    DATA_QUALITY_ISSUE_RESOLVED = "data_quality_issue_resolved"

    # Settings & integrations
    SETTING_CHANGED = "setting_changed"
    STATUS_MAPPING_CHANGED = "status_mapping_changed"
    MAPPING_TEMPLATE_CHANGED = "mapping_template_changed"
    INTEGRATION_CONNECTED = "integration_connected"
    INTEGRATION_DISCONNECTED = "integration_disconnected"
    INTEGRATION_TESTED = "integration_tested"
    INTEGRATION_SYNC_FAILED = "integration_sync_failed"

    # Security alert lifecycle (recorded by the alert service itself)
    SECURITY_ALERT_ACKNOWLEDGED = "security_alert_acknowledged"
    SECURITY_ALERT_RESOLVED = "security_alert_resolved"
    SECURITY_ALERT_DISMISSED = "security_alert_dismissed"


DEFAULT_CATEGORY = AuditCategory.USER_PERMISSION
DEFAULT_SEVERITY = AuditSeverity.INFO

# event_type -> (category, severity-on-success, severity-on-non-success)
# A non-success severity of None means "use the success severity" (most
# informational events don't get scarier just because they failed to send an
# email, say) — the ones that do are the security-relevant escalations
# spelled out in section 4's examples.
_CATALOG: dict[str, tuple[AuditCategory, AuditSeverity, AuditSeverity]] = {
    AuditEventType.LOGIN_SUCCEEDED: (AuditCategory.AUTHENTICATION, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.LOGIN_FAILED: (AuditCategory.AUTHENTICATION, AuditSeverity.WARNING, AuditSeverity.WARNING),
    AuditEventType.LOGOUT: (AuditCategory.AUTHENTICATION, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.REFRESH_SUCCEEDED: (AuditCategory.AUTHENTICATION, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.REFRESH_FAILED: (AuditCategory.AUTHENTICATION, AuditSeverity.WARNING, AuditSeverity.CRITICAL),
    AuditEventType.PASSWORD_CHANGED: (AuditCategory.AUTHENTICATION, AuditSeverity.INFO, AuditSeverity.WARNING),
    AuditEventType.ACCOUNT_ACTIVATED: (AuditCategory.AUTHENTICATION, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.SESSION_REVOKED: (AuditCategory.AUTHENTICATION, AuditSeverity.INFO, AuditSeverity.INFO),

    AuditEventType.INVITATION_CREATED: (AuditCategory.INVITATION, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.INVITATION_SENT: (AuditCategory.INVITATION, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.INVITATION_SEND_FAILED: (AuditCategory.INVITATION, AuditSeverity.WARNING, AuditSeverity.WARNING),
    AuditEventType.INVITATION_RESENT: (AuditCategory.INVITATION, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.INVITATION_CANCELLED: (AuditCategory.INVITATION, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.INVITATION_EXPIRED: (AuditCategory.INVITATION, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.INVITATION_ACCEPTED: (AuditCategory.INVITATION, AuditSeverity.INFO, AuditSeverity.WARNING),

    AuditEventType.USER_CREATED: (AuditCategory.USER_PERMISSION, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.USER_ACTIVATED: (AuditCategory.USER_PERMISSION, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.USER_DEACTIVATED: (AuditCategory.USER_PERMISSION, AuditSeverity.WARNING, AuditSeverity.WARNING),
    AuditEventType.MEMBERSHIP_ADDED: (AuditCategory.USER_PERMISSION, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.MEMBERSHIP_ROLE_CHANGED: (AuditCategory.USER_PERMISSION, AuditSeverity.CRITICAL, AuditSeverity.CRITICAL),
    AuditEventType.MEMBERSHIP_DEACTIVATED: (AuditCategory.USER_PERMISSION, AuditSeverity.WARNING, AuditSeverity.CRITICAL),
    AuditEventType.MEMBERSHIP_REACTIVATED: (AuditCategory.USER_PERMISSION, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.STORE_MEMBERSHIP_ADDED: (AuditCategory.USER_PERMISSION, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.STORE_MEMBERSHIP_ROLE_CHANGED: (AuditCategory.USER_PERMISSION, AuditSeverity.CRITICAL, AuditSeverity.CRITICAL),
    AuditEventType.STORE_MEMBERSHIP_DEACTIVATED: (AuditCategory.USER_PERMISSION, AuditSeverity.WARNING, AuditSeverity.CRITICAL),
    AuditEventType.STORE_MEMBERSHIP_REACTIVATED: (AuditCategory.USER_PERMISSION, AuditSeverity.INFO, AuditSeverity.INFO),

    AuditEventType.ADMIN_STORE_ACCESS: (AuditCategory.ADMIN_ACCESS, AuditSeverity.WARNING, AuditSeverity.WARNING),
    AuditEventType.ORGANIZATION_SWITCHED: (AuditCategory.ADMIN_ACCESS, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.STORE_SWITCHED: (AuditCategory.ADMIN_ACCESS, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.PERMISSION_DENIED: (AuditCategory.ADMIN_ACCESS, AuditSeverity.WARNING, AuditSeverity.WARNING),
    AuditEventType.CROSS_SCOPE_ACCESS_BLOCKED: (AuditCategory.ADMIN_ACCESS, AuditSeverity.WARNING, AuditSeverity.WARNING),

    AuditEventType.IMPORT_UPLOADED: (AuditCategory.IMPORT_DATA, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.IMPORT_CONFIRMED: (AuditCategory.IMPORT_DATA, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.IMPORT_REPROCESSED: (AuditCategory.IMPORT_DATA, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.IMPORT_DELETED: (AuditCategory.IMPORT_DATA, AuditSeverity.WARNING, AuditSeverity.WARNING),
    AuditEventType.DUPLICATE_IMPORT_DETECTED: (AuditCategory.IMPORT_DATA, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.DATA_EXPORTED: (AuditCategory.IMPORT_DATA, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.DATA_QUALITY_ISSUE_RESOLVED: (AuditCategory.IMPORT_DATA, AuditSeverity.INFO, AuditSeverity.INFO),

    AuditEventType.SETTING_CHANGED: (AuditCategory.SETTINGS_INTEGRATION, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.STATUS_MAPPING_CHANGED: (AuditCategory.SETTINGS_INTEGRATION, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.MAPPING_TEMPLATE_CHANGED: (AuditCategory.SETTINGS_INTEGRATION, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.INTEGRATION_CONNECTED: (AuditCategory.SETTINGS_INTEGRATION, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.INTEGRATION_DISCONNECTED: (AuditCategory.SETTINGS_INTEGRATION, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.INTEGRATION_TESTED: (AuditCategory.SETTINGS_INTEGRATION, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.INTEGRATION_SYNC_FAILED: (AuditCategory.SETTINGS_INTEGRATION, AuditSeverity.WARNING, AuditSeverity.WARNING),

    AuditEventType.SECURITY_ALERT_ACKNOWLEDGED: (AuditCategory.ADMIN_ACCESS, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.SECURITY_ALERT_RESOLVED: (AuditCategory.ADMIN_ACCESS, AuditSeverity.INFO, AuditSeverity.INFO),
    AuditEventType.SECURITY_ALERT_DISMISSED: (AuditCategory.ADMIN_ACCESS, AuditSeverity.INFO, AuditSeverity.INFO),
}

# Legacy action strings predating this taxonomy (see module docstring) — mapped
# to a category only, so old and new rows still group sensibly in the UI.
_LEGACY_CATEGORY_PREFIXES: tuple[tuple[str, AuditCategory], ...] = (
    ("auth.", AuditCategory.AUTHENTICATION),
    ("invitation_", AuditCategory.INVITATION),
    ("users.", AuditCategory.USER_PERMISSION),
    ("membership_", AuditCategory.USER_PERMISSION),
    ("ga4.", AuditCategory.SETTINGS_INTEGRATION),
    ("import.", AuditCategory.IMPORT_DATA),
    ("memberships.", AuditCategory.USER_PERMISSION),
    ("stores.", AuditCategory.SETTINGS_INTEGRATION),
    ("organizations.", AuditCategory.SETTINGS_INTEGRATION),
)


def classify(event_type: str, result: AuditResult) -> tuple[AuditCategory, AuditSeverity]:
    """Resolve (category, severity) for an event. Backend-only — the
    frontend never computes this."""
    entry = _CATALOG.get(event_type)
    if entry is not None:
        category, severity_ok, severity_bad = entry
        severity = severity_ok if result == AuditResult.SUCCESS else severity_bad
        return category, severity
    for prefix, category in _LEGACY_CATEGORY_PREFIXES:
        if event_type.startswith(prefix):
            return category, DEFAULT_SEVERITY
    return DEFAULT_CATEGORY, DEFAULT_SEVERITY


# --------------------------------------------------------------------------- #
# Bilingual labels (sections 20-22) — used by the frontend i18n bundle *and*
# server-rendered exports (Excel/PDF), which have no access to i18next.
# --------------------------------------------------------------------------- #
EVENT_LABELS_AR: dict[str, str] = {
    AuditEventType.LOGIN_SUCCEEDED: "تسجيل دخول ناجح",
    AuditEventType.LOGIN_FAILED: "فشل تسجيل الدخول",
    AuditEventType.LOGOUT: "تسجيل خروج",
    AuditEventType.REFRESH_SUCCEEDED: "تجديد الجلسة",
    AuditEventType.REFRESH_FAILED: "فشل تجديد الجلسة",
    AuditEventType.PASSWORD_CHANGED: "تغيير كلمة المرور",
    AuditEventType.ACCOUNT_ACTIVATED: "تفعيل الحساب",
    AuditEventType.SESSION_REVOKED: "إلغاء الجلسة",
    AuditEventType.INVITATION_CREATED: "إنشاء دعوة",
    AuditEventType.INVITATION_SENT: "إرسال الدعوة",
    AuditEventType.INVITATION_SEND_FAILED: "فشل إرسال الدعوة",
    AuditEventType.INVITATION_RESENT: "إعادة إرسال الدعوة",
    AuditEventType.INVITATION_CANCELLED: "إلغاء الدعوة",
    AuditEventType.INVITATION_EXPIRED: "انتهاء صلاحية الدعوة",
    AuditEventType.INVITATION_ACCEPTED: "قبول الدعوة",
    AuditEventType.USER_CREATED: "إنشاء مستخدم",
    AuditEventType.USER_ACTIVATED: "تفعيل مستخدم",
    AuditEventType.USER_DEACTIVATED: "إلغاء تفعيل مستخدم",
    AuditEventType.MEMBERSHIP_ADDED: "إضافة عضوية منظمة",
    AuditEventType.MEMBERSHIP_ROLE_CHANGED: "تم تغيير دور المستخدم",
    AuditEventType.MEMBERSHIP_DEACTIVATED: "إلغاء تفعيل عضوية منظمة",
    AuditEventType.MEMBERSHIP_REACTIVATED: "إعادة تفعيل عضوية منظمة",
    AuditEventType.STORE_MEMBERSHIP_ADDED: "إضافة عضوية متجر",
    AuditEventType.STORE_MEMBERSHIP_ROLE_CHANGED: "تغيير دور عضوية متجر",
    AuditEventType.STORE_MEMBERSHIP_DEACTIVATED: "إلغاء تفعيل عضوية متجر",
    AuditEventType.STORE_MEMBERSHIP_REACTIVATED: "إعادة تفعيل عضوية متجر",
    AuditEventType.ADMIN_STORE_ACCESS: "دخول إداري إلى متجر",
    AuditEventType.ORGANIZATION_SWITCHED: "تبديل المنظمة",
    AuditEventType.STORE_SWITCHED: "تبديل المتجر",
    AuditEventType.PERMISSION_DENIED: "تم منع إجراء غير مصرح",
    AuditEventType.CROSS_SCOPE_ACCESS_BLOCKED: "تم حظر وصول خارج النطاق",
    AuditEventType.IMPORT_UPLOADED: "رفع ملف استيراد",
    AuditEventType.IMPORT_CONFIRMED: "تأكيد الاستيراد",
    AuditEventType.IMPORT_REPROCESSED: "إعادة معالجة الاستيراد",
    AuditEventType.IMPORT_DELETED: "حذف استيراد",
    AuditEventType.DUPLICATE_IMPORT_DETECTED: "اكتشاف استيراد مكرر",
    AuditEventType.DATA_EXPORTED: "تصدير بيانات",
    AuditEventType.DATA_QUALITY_ISSUE_RESOLVED: "حل مشكلة جودة بيانات",
    AuditEventType.SETTING_CHANGED: "تغيير إعداد",
    AuditEventType.STATUS_MAPPING_CHANGED: "تغيير تخطيط الحالات",
    AuditEventType.MAPPING_TEMPLATE_CHANGED: "تغيير قالب التخطيط",
    AuditEventType.INTEGRATION_CONNECTED: "ربط تكامل",
    AuditEventType.INTEGRATION_DISCONNECTED: "فصل تكامل",
    AuditEventType.INTEGRATION_TESTED: "اختبار تكامل",
    AuditEventType.INTEGRATION_SYNC_FAILED: "فشل مزامنة التكامل",
    AuditEventType.SECURITY_ALERT_ACKNOWLEDGED: "الإقرار بتنبيه أمني",
    AuditEventType.SECURITY_ALERT_RESOLVED: "حل تنبيه أمني",
    AuditEventType.SECURITY_ALERT_DISMISSED: "تجاهل تنبيه أمني",
}

EVENT_LABELS_EN: dict[str, str] = {
    AuditEventType.LOGIN_SUCCEEDED: "Login succeeded",
    AuditEventType.LOGIN_FAILED: "Login failed",
    AuditEventType.LOGOUT: "Logout",
    AuditEventType.REFRESH_SUCCEEDED: "Session refreshed",
    AuditEventType.REFRESH_FAILED: "Session refresh failed",
    AuditEventType.PASSWORD_CHANGED: "Password changed",
    AuditEventType.ACCOUNT_ACTIVATED: "Account activated",
    AuditEventType.SESSION_REVOKED: "Session revoked",
    AuditEventType.INVITATION_CREATED: "Invitation created",
    AuditEventType.INVITATION_SENT: "Invitation sent",
    AuditEventType.INVITATION_SEND_FAILED: "Invitation send failed",
    AuditEventType.INVITATION_RESENT: "Invitation resent",
    AuditEventType.INVITATION_CANCELLED: "Invitation cancelled",
    AuditEventType.INVITATION_EXPIRED: "Invitation expired",
    AuditEventType.INVITATION_ACCEPTED: "Invitation accepted",
    AuditEventType.USER_CREATED: "User created",
    AuditEventType.USER_ACTIVATED: "User activated",
    AuditEventType.USER_DEACTIVATED: "User deactivated",
    AuditEventType.MEMBERSHIP_ADDED: "Organization membership added",
    AuditEventType.MEMBERSHIP_ROLE_CHANGED: "User role changed",
    AuditEventType.MEMBERSHIP_DEACTIVATED: "Organization membership deactivated",
    AuditEventType.MEMBERSHIP_REACTIVATED: "Organization membership reactivated",
    AuditEventType.STORE_MEMBERSHIP_ADDED: "Store membership added",
    AuditEventType.STORE_MEMBERSHIP_ROLE_CHANGED: "Store membership role changed",
    AuditEventType.STORE_MEMBERSHIP_DEACTIVATED: "Store membership deactivated",
    AuditEventType.STORE_MEMBERSHIP_REACTIVATED: "Store membership reactivated",
    AuditEventType.ADMIN_STORE_ACCESS: "Administrative store access",
    AuditEventType.ORGANIZATION_SWITCHED: "Organization switched",
    AuditEventType.STORE_SWITCHED: "Store switched",
    AuditEventType.PERMISSION_DENIED: "Unauthorized action blocked",
    AuditEventType.CROSS_SCOPE_ACCESS_BLOCKED: "Cross-scope access blocked",
    AuditEventType.IMPORT_UPLOADED: "Import uploaded",
    AuditEventType.IMPORT_CONFIRMED: "Import confirmed",
    AuditEventType.IMPORT_REPROCESSED: "Import reprocessed",
    AuditEventType.IMPORT_DELETED: "Import deleted",
    AuditEventType.DUPLICATE_IMPORT_DETECTED: "Duplicate import detected",
    AuditEventType.DATA_EXPORTED: "Data exported",
    AuditEventType.DATA_QUALITY_ISSUE_RESOLVED: "Data quality issue resolved",
    AuditEventType.SETTING_CHANGED: "Setting changed",
    AuditEventType.STATUS_MAPPING_CHANGED: "Status mapping changed",
    AuditEventType.MAPPING_TEMPLATE_CHANGED: "Mapping template changed",
    AuditEventType.INTEGRATION_CONNECTED: "Integration connected",
    AuditEventType.INTEGRATION_DISCONNECTED: "Integration disconnected",
    AuditEventType.INTEGRATION_TESTED: "Integration tested",
    AuditEventType.INTEGRATION_SYNC_FAILED: "Integration sync failed",
    AuditEventType.SECURITY_ALERT_ACKNOWLEDGED: "Security alert acknowledged",
    AuditEventType.SECURITY_ALERT_RESOLVED: "Security alert resolved",
    AuditEventType.SECURITY_ALERT_DISMISSED: "Security alert dismissed",
}

CATEGORY_LABELS_AR: dict[str, str] = {
    AuditCategory.AUTHENTICATION: "المصادقة",
    AuditCategory.INVITATION: "الدعوات",
    AuditCategory.USER_PERMISSION: "المستخدمون والصلاحيات",
    AuditCategory.ADMIN_ACCESS: "الوصول الإداري",
    AuditCategory.IMPORT_DATA: "الاستيراد والبيانات",
    AuditCategory.SETTINGS_INTEGRATION: "الإعدادات والتكاملات",
}
CATEGORY_LABELS_EN: dict[str, str] = {
    AuditCategory.AUTHENTICATION: "Authentication",
    AuditCategory.INVITATION: "Invitations",
    AuditCategory.USER_PERMISSION: "Users & Permissions",
    AuditCategory.ADMIN_ACCESS: "Administrative Access",
    AuditCategory.IMPORT_DATA: "Import & Data",
    AuditCategory.SETTINGS_INTEGRATION: "Settings & Integrations",
}

SEVERITY_LABELS_AR: dict[str, str] = {
    AuditSeverity.INFO: "معلومة", AuditSeverity.WARNING: "تحذير", AuditSeverity.CRITICAL: "حرج",
}
SEVERITY_LABELS_EN: dict[str, str] = {
    AuditSeverity.INFO: "Info", AuditSeverity.WARNING: "Warning", AuditSeverity.CRITICAL: "Critical",
}
RESULT_LABELS_AR: dict[str, str] = {
    AuditResult.SUCCESS: "نجاح", AuditResult.FAILURE: "فشل", AuditResult.BLOCKED: "محظور",
}
RESULT_LABELS_EN: dict[str, str] = {
    AuditResult.SUCCESS: "Success", AuditResult.FAILURE: "Failure", AuditResult.BLOCKED: "Blocked",
}


def event_label(event_type: str, locale: str = "ar") -> str:
    labels = EVENT_LABELS_AR if locale.startswith("ar") else EVENT_LABELS_EN
    return labels.get(event_type, event_type)
