"""Upload hardening tests: extension policy, magic bytes, shape limits."""
from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from openpyxl import Workbook

from app.core.config import settings
from app.core.exceptions import ValidationAppError
from app.services import excel_parser, upload_guard


def _write_xlsx(path: Path, rows: list[list[object]], sheets: int = 1) -> None:
    wb = Workbook()
    for extra in range(sheets - 1):
        wb.create_sheet(f"S{extra + 2}")
    ws = wb.active
    for row in rows:
        ws.append(row)
    wb.save(path)


def test_valid_xlsx_passes(tmp_path):
    p = tmp_path / "ok.xlsx"
    _write_xlsx(p, [["رقم الطلب", "الإجمالي"], ["1001", 50]])
    upload_guard.verify_upload(p, "xlsx")  # no raise
    parsed = excel_parser.parse_sheet(str(p), "ok.xlsx")
    assert parsed.total_data_rows == 1


def test_ole2_payload_named_xlsx_rejected(tmp_path):
    p = tmp_path / "fake.xlsx"
    p.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 100)
    with pytest.raises(ValidationAppError) as exc:
        upload_guard.verify_upload(p, "xlsx")
    assert exc.value.code == "IMPORT_LEGACY_XLS"


def test_random_bytes_named_xlsx_rejected(tmp_path):
    p = tmp_path / "junk.xlsx"
    p.write_bytes(b"not a workbook at all")
    with pytest.raises(ValidationAppError) as exc:
        upload_guard.verify_upload(p, "xlsx")
    assert exc.value.code == "IMPORT_BAD_SIGNATURE"


def test_zip_without_content_types_rejected(tmp_path):
    p = tmp_path / "plain.xlsx"
    with zipfile.ZipFile(p, "w") as zf:
        zf.writestr("data.txt", "hello")
    with pytest.raises(ValidationAppError) as exc:
        upload_guard.verify_upload(p, "xlsx")
    assert exc.value.code == "IMPORT_BAD_SIGNATURE"


def test_zip_bomb_total_size_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MAX_UNCOMPRESSED_SIZE_MB", 1)
    p = tmp_path / "bomb.xlsx"
    with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("huge.xml", "A" * (2 * 1024 * 1024))
    with pytest.raises(ValidationAppError) as exc:
        upload_guard.verify_upload(p, "xlsx")
    assert exc.value.code == "IMPORT_ARCHIVE_BOMB"


def test_csv_disguised_zip_rejected(tmp_path):
    p = tmp_path / "fake.csv"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("x", "y")
    p.write_bytes(buf.getvalue())
    with pytest.raises(ValidationAppError) as exc:
        upload_guard.verify_upload(p, "csv")
    assert exc.value.code == "IMPORT_BAD_SIGNATURE"


def test_arabic_cp1256_csv_still_parses(tmp_path):
    p = tmp_path / "arabic.csv"
    p.write_bytes("رقم الطلب,الإجمالي\n1001,50\n".encode("cp1256"))
    upload_guard.verify_upload(p, "csv")
    parsed = excel_parser.parse_sheet(str(p), "arabic.csv")
    assert parsed.total_data_rows == 1
    assert "رقم الطلب" in parsed.headers


def test_too_many_columns_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MAX_IMPORT_COLUMNS", 5)
    p = tmp_path / "wide.csv"
    p.write_text(",".join(f"c{i}" for i in range(10)) + "\n", encoding="utf-8")
    with pytest.raises(ValidationAppError) as exc:
        excel_parser.parse_sheet(str(p), "wide.csv")
    assert exc.value.code == "IMPORT_TOO_MANY_COLUMNS"


def test_too_many_rows_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MAX_IMPORT_ROWS", 3)
    p = tmp_path / "long.csv"
    p.write_text("a\n" * 10, encoding="utf-8")
    with pytest.raises(ValidationAppError) as exc:
        excel_parser.parse_sheet(str(p), "long.csv")
    assert exc.value.code == "IMPORT_TOO_MANY_ROWS"


def test_too_many_sheets_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MAX_IMPORT_SHEETS", 2)
    p = tmp_path / "many.xlsx"
    _write_xlsx(p, [["h"], [1]], sheets=3)
    with pytest.raises(ValidationAppError) as exc:
        excel_parser.list_sheets(str(p), "many.xlsx")
    assert exc.value.code == "IMPORT_TOO_MANY_SHEETS"


def test_oversized_cell_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MAX_CELL_CHARS", 100)
    p = tmp_path / "cell.csv"
    p.write_text("h\n" + "x" * 500 + "\n", encoding="utf-8")
    with pytest.raises(ValidationAppError) as exc:
        excel_parser.parse_sheet(str(p), "cell.csv")
    assert exc.value.code == "IMPORT_CELL_TOO_LONG"
