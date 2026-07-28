"""Excel / CSV reading: workbook inspection, sheet listing, preview & row extraction.

Uses openpyxl (read-only, data-only, external links stripped) for .xlsx and the
stdlib csv module for .csv. Legacy .xls is rejected at upload time. All row
extraction tracks the *real* Excel row number (1-based, including the offset
introduced by the detected header row) so data-quality issues can always cite
the source row. Workbook shape is bounded (sheets/rows/columns/cell length) to
keep hostile or malformed files from exhausting the worker.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook

from app.core.config import settings
from app.core.exceptions import ValidationAppError
from app.services.header_detector import HeaderCandidate, detect_header_row
from app.utils.text import strip_invisible


def _load_workbook(path: str):
    return load_workbook(path, read_only=True, data_only=True, keep_links=False)


def _check_shape(n_sheets: int | None = None, n_rows: int | None = None,
                 n_cols: int | None = None) -> None:
    if n_sheets is not None and n_sheets > settings.MAX_IMPORT_SHEETS:
        raise ValidationAppError(
            f"عدد الأوراق في الملف يتجاوز الحد الأقصى ({settings.MAX_IMPORT_SHEETS}).",
            "Too many sheets in workbook.", code="IMPORT_TOO_MANY_SHEETS",
        )
    if n_rows is not None and n_rows > settings.MAX_IMPORT_ROWS:
        raise ValidationAppError(
            f"عدد الصفوف يتجاوز الحد الأقصى ({settings.MAX_IMPORT_ROWS:,}).",
            "Too many rows.", code="IMPORT_TOO_MANY_ROWS",
        )
    if n_cols is not None and n_cols > settings.MAX_IMPORT_COLUMNS:
        raise ValidationAppError(
            f"عدد الأعمدة يتجاوز الحد الأقصى ({settings.MAX_IMPORT_COLUMNS}).",
            "Too many columns.", code="IMPORT_TOO_MANY_COLUMNS",
        )


def _check_cell(value: object, row_number: int) -> None:
    if isinstance(value, str) and len(value) > settings.MAX_CELL_CHARS:
        raise ValidationAppError(
            f"قيمة خلية في الصف {row_number} تتجاوز الطول المسموح "
            f"({settings.MAX_CELL_CHARS:,} حرفًا).",
            f"A cell in row {row_number} exceeds the allowed length.",
            code="IMPORT_CELL_TOO_LONG",
        )


@dataclass(slots=True)
class SheetInfo:
    name: str
    n_rows: int
    n_cols: int


@dataclass(slots=True)
class ParsedSheet:
    sheet_name: str
    header_row_excel: int            # 1-based Excel row where the header sits
    headers: list[str]
    rows: list[dict[str, object]]    # list of {header: value}
    excel_row_numbers: list[int]     # parallel to `rows`, 1-based
    header_candidate: HeaderCandidate
    total_data_rows: int


def _ext(filename: str) -> str:
    return Path(filename).suffix.lower().lstrip(".")


def list_sheets(path: str, filename: str) -> list[SheetInfo]:
    """List the sheets in a workbook (CSV → single synthetic sheet)."""
    if _ext(filename) == "csv":
        rows = _read_csv_rows(path)
        n_cols = max((len(r) for r in rows[:50]), default=0)
        return [SheetInfo("CSV", len(rows), n_cols)]

    wb = _load_workbook(path)
    _check_shape(n_sheets=len(wb.worksheets))
    infos: list[SheetInfo] = []
    for ws in wb.worksheets:
        infos.append(SheetInfo(ws.title, ws.max_row or 0, ws.max_column or 0))
    wb.close()
    return infos


def _raw_rows(path: str, filename: str, sheet_name: str | None) -> list[list[object]]:
    if _ext(filename) == "csv":
        return _read_csv_rows(path)
    wb = _load_workbook(path)
    _check_shape(n_sheets=len(wb.worksheets))
    ws = wb[sheet_name] if sheet_name and sheet_name in wb.sheetnames else wb.worksheets[0]
    rows: list[list[object]] = []
    for row in ws.iter_rows(values_only=True):
        _check_shape(n_rows=len(rows) + 1, n_cols=len(row))
        for value in row:
            _check_cell(value, len(rows) + 1)
        rows.append(list(row))
    wb.close()
    return rows


def _read_csv_rows(path: str) -> list[list[object]]:
    # Try utf-8-sig first (handles BOM), then fall back to cp1256 (Arabic Windows).
    for encoding in ("utf-8-sig", "utf-8", "cp1256", "latin-1"):
        try:
            with open(path, "r", encoding=encoding, newline="") as fh:
                sample = fh.read(8192)
                fh.seek(0)
                try:
                    dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
                except csv.Error:
                    dialect = csv.excel
                reader = csv.reader(fh, dialect)
                rows: list[list[object]] = []
                for r in reader:
                    _check_shape(n_rows=len(rows) + 1, n_cols=len(r))
                    for value in r:
                        _check_cell(value, len(rows) + 1)
                    rows.append(list(r))
                return rows
        except (UnicodeDecodeError, UnicodeError):
            continue
    return []


def _dedupe_headers(headers: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out: list[str] = []
    for i, h in enumerate(headers):
        name = strip_invisible(str(h)).strip() if h not in (None, "") else f"عمود_{i + 1}"
        if not name:
            name = f"عمود_{i + 1}"
        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 0
        out.append(name)
    return out


def parse_sheet(
    path: str,
    filename: str,
    sheet_name: str | None = None,
    header_row_excel: int | None = None,
) -> ParsedSheet:
    """Parse a sheet into header + row dicts, detecting the header row if needed."""
    raw = _raw_rows(path, filename, sheet_name)
    if not raw:
        return ParsedSheet(sheet_name or "CSV", 1, [], [], [], detect_header_row([]), 0)

    if header_row_excel is None:
        candidate = detect_header_row(raw)
        header_idx = candidate.row_index
    else:
        header_idx = max(0, header_row_excel - 1)
        candidate = detect_header_row(raw)

    headers = _dedupe_headers(raw[header_idx])
    data_rows = raw[header_idx + 1 :]

    rows: list[dict[str, object]] = []
    excel_row_numbers: list[int] = []
    for offset, values in enumerate(data_rows):
        # Skip fully-empty rows entirely (section 17: empty rows are ignored).
        if all(v is None or str(v).strip() == "" for v in values):
            continue
        record: dict[str, object] = {}
        for col_idx, header in enumerate(headers):
            record[header] = values[col_idx] if col_idx < len(values) else None
        rows.append(record)
        # Excel row = header row (1-based) + 1 (first data row) + offset
        excel_row_numbers.append(header_idx + 2 + offset)

    return ParsedSheet(
        sheet_name=sheet_name or "CSV",
        header_row_excel=header_idx + 1,
        headers=headers,
        rows=rows,
        excel_row_numbers=excel_row_numbers,
        header_candidate=candidate,
        total_data_rows=len(rows),
    )


def preview_sheet(
    path: str,
    filename: str,
    sheet_name: str | None = None,
    header_row_excel: int | None = None,
    limit: int = 50,
) -> dict:
    """Return the first ``limit`` rows plus header diagnostics for the UI."""
    parsed = parse_sheet(path, filename, sheet_name, header_row_excel)
    samples: dict[str, list[str]] = {h: [] for h in parsed.headers}
    for row in parsed.rows[:limit]:
        for h in parsed.headers:
            val = row.get(h)
            if val is not None and str(val).strip():
                if len(samples[h]) < 5:
                    samples[h].append(str(val))
    return {
        "sheet_name": parsed.sheet_name,
        "header_row_excel": parsed.header_row_excel,
        "headers": parsed.headers,
        "rows": parsed.rows[:limit],
        "excel_row_numbers": parsed.excel_row_numbers[:limit],
        "total_data_rows": parsed.total_data_rows,
        "samples": samples,
        "header_detection": {
            "recognized": parsed.header_candidate.recognized,
            "non_empty": parsed.header_candidate.non_empty,
            "unique_values": parsed.header_candidate.unique_values,
            "score": parsed.header_candidate.score,
        },
    }
