"""Professional Excel export (section 30) — styled, Arabic, formula-injection safe."""

from __future__ import annotations

import io
from datetime import datetime, timezone

import xlsxwriter

# Cells starting with these are neutralised to prevent Excel formula injection.
_FORMULA_PREFIXES = ("=", "+", "-", "@")


def _sanitize(value: object) -> object:
    if isinstance(value, str) and value and value[0] in _FORMULA_PREFIXES:
        return "'" + value  # leading apostrophe forces text
    return value


class ExcelReport:
    """Builds a multi-sheet workbook with styled headers, filters and totals."""

    def __init__(self, title: str = "تقرير بوصلة"):
        self.buffer = io.BytesIO()
        self.wb = xlsxwriter.Workbook(self.buffer, {"in_memory": True, "rtl": True})
        self.title = title
        self._styles()

    def _styles(self) -> None:
        self.fmt_header = self.wb.add_format({
            "bold": True, "font_color": "#FFFFFF", "bg_color": "#6D28D9",
            "border": 1, "align": "center", "valign": "vcenter", "font_name": "Arial",
        })
        self.fmt_cell = self.wb.add_format({"border": 1, "font_name": "Arial", "valign": "vcenter"})
        self.fmt_currency = self.wb.add_format({"border": 1, "num_format": "#,##0.00 \"⃁\"", "font_name": "Arial"})
        self.fmt_number = self.wb.add_format({"border": 1, "num_format": "#,##0", "font_name": "Arial"})
        self.fmt_total = self.wb.add_format({"bold": True, "border": 1, "bg_color": "#F1EAFF", "font_name": "Arial"})
        self.fmt_title = self.wb.add_format({"bold": True, "font_size": 16, "font_color": "#18181B"})
        self.fmt_meta = self.wb.add_format({"font_color": "#71717A", "font_size": 10})

    def add_summary_sheet(self, kpis: dict[str, tuple[str, object]], filters: dict | None = None) -> None:
        ws = self.wb.add_worksheet("الملخص")
        ws.right_to_left()
        ws.set_column(0, 0, 32)
        ws.set_column(1, 1, 24)
        ws.write(0, 0, self.title, self.fmt_title)
        ws.write(1, 0, f"تاريخ التصدير: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')}", self.fmt_meta)
        row = 3
        if filters:
            ws.write(row, 0, "الفلاتر المطبقة", self.fmt_header)
            ws.write(row, 1, "", self.fmt_header)
            row += 1
            for k, v in filters.items():
                ws.write(row, 0, str(k), self.fmt_cell)
                ws.write(row, 1, _sanitize(str(v)), self.fmt_cell)
                row += 1
            row += 1
        ws.write(row, 0, "المؤشر", self.fmt_header)
        ws.write(row, 1, "القيمة", self.fmt_header)
        row += 1
        for label, value in kpis.values():
            ws.write(row, 0, label, self.fmt_cell)
            ws.write(row, 1, _sanitize(value), self.fmt_cell)
            row += 1

    def add_table_sheet(
        self,
        sheet_name: str,
        headers: list[str],
        rows: list[list[object]],
        currency_columns: set[int] | None = None,
        number_columns: set[int] | None = None,
        totals_row: bool = True,
    ) -> None:
        ws = self.wb.add_worksheet(sheet_name[:31])
        ws.right_to_left()
        currency_columns = currency_columns or set()
        number_columns = number_columns or set()

        for c, header in enumerate(headers):
            ws.write(0, c, header, self.fmt_header)
            ws.set_column(c, c, max(14, min(40, len(str(header)) + 6)))

        for r, row in enumerate(rows, start=1):
            for c, value in enumerate(row):
                if c in currency_columns and isinstance(value, (int, float)):
                    ws.write_number(r, c, float(value), self.fmt_currency)
                elif c in number_columns and isinstance(value, (int, float)):
                    ws.write_number(r, c, float(value), self.fmt_number)
                else:
                    ws.write(r, c, _sanitize(value), self.fmt_cell)

        n = len(rows)
        if n:
            ws.autofilter(0, 0, n, len(headers) - 1)
        ws.freeze_panes(1, 0)

        if totals_row and n and (currency_columns or number_columns):
            tr = n + 1
            ws.write(tr, 0, "الإجمالي", self.fmt_total)
            for c in range(1, len(headers)):
                if c in currency_columns or c in number_columns:
                    col_letter = xlsxwriter.utility.xl_col_to_name(c)
                    ws.write_formula(
                        tr, c, f"=SUM({col_letter}2:{col_letter}{n + 1})", self.fmt_total
                    )

    def finish(self) -> bytes:
        self.wb.close()
        return self.buffer.getvalue()
