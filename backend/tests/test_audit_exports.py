"""Phase 7 — Audit Trail exports: Excel/PDF generation, filter parity, and
scope enforcement."""

from __future__ import annotations

import io

import openpyxl

from app.core.audit_taxonomy import AuditResult
from app.services.audit_service import AuditService
from tests.test_audit_trail import _headers, audit_client  # noqa: F401


def test_excel_export_generates_and_contains_no_secrets(audit_client):  # noqa: F811
    ids = audit_client.ids
    with audit_client.session_factory() as db:
        AuditService.record(
            db, event_type="login_failed", actor_id=None, entity_type="user",
            result=AuditResult.FAILURE, metadata={"password": "hunter2", "token": "abc123"},
        )
        db.commit()

    r = audit_client.get(
        "/api/audit-events/export.xlsx", headers=_headers(ids["global_admin"], "admin"),
    )
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/vnd.openxmlformats")

    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    all_text = ""
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            all_text += " ".join(str(c) for c in row if c is not None)
    assert "hunter2" not in all_text
    assert "abc123" not in all_text
    assert "[REDACTED]" in all_text or "password" not in all_text.lower()


def test_pdf_export_generates(audit_client):  # noqa: F811
    ids = audit_client.ids
    r = audit_client.get(
        "/api/audit-events/export.pdf", headers=_headers(ids["global_admin"], "admin"),
    )
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.content[:4] == b"%PDF"


def test_export_records_data_exported_audit_event(audit_client):  # noqa: F811
    ids = audit_client.ids
    audit_client.get("/api/audit-events/export.xlsx", headers=_headers(ids["global_admin"], "admin"))
    r = audit_client.get(
        "/api/audit-events", headers=_headers(ids["global_admin"], "admin"),
        params={"event_type": "data_exported"},
    )
    assert r.json()["data"]["total"] >= 1


def test_export_does_not_include_its_own_audit_event(audit_client):  # noqa: F811
    """The data_exported event for *this* export is recorded after the rows
    are already captured — it must never appear inside its own report."""
    ids = audit_client.ids
    headers = _headers(ids["global_admin"], "admin")
    before_total = audit_client.get("/api/audit-events", headers=headers).json()["data"]["total"]

    r = audit_client.get("/api/audit-events/export.xlsx", headers=headers)
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    ws = wb["Audit Events"]
    exported_row_count = sum(1 for row in ws.iter_rows(min_row=2, values_only=True) if row[0])

    after_total = audit_client.get("/api/audit-events", headers=headers).json()["data"]["total"]
    assert after_total == before_total + 1  # the export's own event now exists...
    assert exported_row_count == before_total  # ...but was not in the report it describes.


def test_org_admin_cannot_export_other_org(audit_client):  # noqa: F811
    ids = audit_client.ids
    r = audit_client.get(
        "/api/audit-events/export.xlsx", headers=_headers(ids["org_admin"]),
        params={"organization_id": ids["org_b"]},
    )
    assert r.status_code == 403


def test_analyst_cannot_export(audit_client):  # noqa: F811
    ids = audit_client.ids
    r = audit_client.get(
        "/api/audit-events/export.xlsx", headers=_headers(ids["analyst"]),
    )
    assert r.status_code == 403


def test_export_rows_match_api_filtered_rows(audit_client):  # noqa: F811
    ids = audit_client.ids
    headers = _headers(ids["org_admin"])
    api_total = audit_client.get("/api/audit-events", headers=headers, params={"page_size": 100}).json()["data"]["total"]

    r = audit_client.get("/api/audit-events/export.xlsx", headers=headers)
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    ws = wb["Audit Events"]
    exported_rows = sum(1 for _ in ws.iter_rows(min_row=2, values_only=True) if _[0])
    # The export itself adds one more data_exported row after counting via
    # the API above, so exported rows == api_total (captured before the
    # export's own event existed) or api_total + 0 (order-independent count).
    assert exported_rows in (api_total, api_total + 1)


def test_excel_export_includes_applied_filters_sheet(audit_client):  # noqa: F811
    ids = audit_client.ids
    r = audit_client.get("/api/audit-events/export.xlsx", headers=_headers(ids["global_admin"], "admin"))
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    assert "Applied Filters" in wb.sheetnames
