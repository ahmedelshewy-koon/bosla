"""Detect the most likely header row in a messy sheet (section 9).

Report titles, blank rows, merged-cell notes etc. may precede the real header.
We inspect the first N rows and score each on: how many cells map to known
system fields, how many non-empty unique string cells it has, and how well the
following rows "look like data".
"""

from __future__ import annotations

from dataclasses import dataclass

from app.services.column_aliases import ALIAS_INDEX
from app.utils.numbers import parse_number
from app.utils.text import normalize_column_name

MAX_INSPECT_ROWS = 20


@dataclass(slots=True)
class HeaderCandidate:
    row_index: int              # 0-based index within the inspected block
    recognized: int             # number of cells matching known aliases
    non_empty: int
    unique_values: int
    data_score: float           # how data-like the rows below look
    score: float
    values: list[str]


def _is_recognized(cell: str) -> bool:
    return normalize_column_name(cell) in ALIAS_INDEX


def _data_likeness(rows: list[list[object]], start: int) -> float:
    """Fraction of cells in the ~5 rows below that look like real data."""
    sample = rows[start + 1 : start + 6]
    if not sample:
        return 0.0
    total = 0
    filled = 0
    for row in sample:
        for cell in row:
            total += 1
            text = "" if cell is None else str(cell).strip()
            if text and (parse_number(text) is not None or len(text) > 0):
                filled += 1
    return filled / total if total else 0.0


def detect_header_row(rows: list[list[object]]) -> HeaderCandidate:
    """Return the best header candidate among the first ``MAX_INSPECT_ROWS``."""
    inspect = rows[:MAX_INSPECT_ROWS]
    best: HeaderCandidate | None = None

    for idx, row in enumerate(inspect):
        cells = [("" if c is None else str(c).strip()) for c in row]
        non_empty = [c for c in cells if c]
        if not non_empty:
            continue

        recognized = sum(1 for c in cells if c and _is_recognized(c))
        unique_values = len(set(non_empty))
        # Headers are mostly text, not numbers.
        numeric_cells = sum(1 for c in non_empty if parse_number(c) is not None)
        text_ratio = 1 - (numeric_cells / len(non_empty))
        data_score = _data_likeness(rows, idx)

        score = (
            recognized * 3.0
            + len(non_empty) * 0.5
            + unique_values * 0.4
            + text_ratio * 2.0
            + data_score * 2.0
        )
        candidate = HeaderCandidate(
            row_index=idx,
            recognized=recognized,
            non_empty=len(non_empty),
            unique_values=unique_values,
            data_score=round(data_score, 3),
            score=round(score, 3),
            values=cells,
        )
        if best is None or candidate.score > best.score:
            best = candidate

    if best is None:
        # Entirely empty block — treat the first row as the header.
        first = [("" if c is None else str(c).strip()) for c in (rows[0] if rows else [])]
        best = HeaderCandidate(0, 0, len(first), len(set(first)), 0.0, 0.0, first)
    return best
