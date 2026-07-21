"""Smart column mapping with confidence scoring (sections 7, 10).

Never relies on exact string matching alone: exact alias hits score highest,
then normalized-Arabic fuzzy similarity, then token-overlap heuristics. Low
confidence forces manual mapping in the UI.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from difflib import SequenceMatcher

from app.core.constants import REQUIRED_FIELDS, SystemField
from app.services.column_aliases import ALIAS_INDEX
from app.utils.text import normalize_arabic, normalize_column_name

# Confidence thresholds.
HIGH_CONFIDENCE = 0.9
SUGGEST_THRESHOLD = 0.6

_NORMALIZED_ALIASES: dict[str, list[str]] = {}
for _alias, _field in ALIAS_INDEX.items():
    _NORMALIZED_ALIASES.setdefault(_field, []).append(_alias)


@dataclass(slots=True)
class ColumnSuggestion:
    source_column: str
    normalized: str
    system_field: str | None
    confidence: float
    status: str  # "matched" | "suggested" | "unmapped"
    required: bool
    sample_values: list[str] = field(default_factory=list)


@dataclass(slots=True)
class MappingResult:
    suggestions: list[ColumnSuggestion]
    duplicates: dict[str, list[str]]  # system_field -> [source columns]
    missing_required: list[str]

    @property
    def has_blocking_issues(self) -> bool:
        return bool(self.duplicates) or bool(self.missing_required)


def _similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b).ratio()


def _score_field(normalized_source: str) -> tuple[str | None, float]:
    """Return the best (field, confidence) for a normalized source header."""
    # 1. Exact alias hit.
    if normalized_source in ALIAS_INDEX:
        return ALIAS_INDEX[normalized_source], 1.0

    arabic_source = normalize_arabic(normalized_source)
    best_field: str | None = None
    best_score = 0.0

    for field_name, aliases in _NORMALIZED_ALIASES.items():
        for alias in aliases:
            ratio = _similarity(normalized_source, alias)
            arabic_ratio = _similarity(arabic_source, normalize_arabic(alias))
            score = max(ratio, arabic_ratio)
            # Token containment bonus (e.g. "the_order_number_col").
            if alias in normalized_source or normalized_source in alias:
                score = max(score, 0.85)
            if score > best_score:
                best_score = score
                best_field = field_name

    return best_field, round(best_score, 3)


def suggest_mapping(
    source_columns: list[str],
    samples: dict[str, list[str]] | None = None,
) -> MappingResult:
    """Produce auto-mapping suggestions for a list of source headers."""
    samples = samples or {}
    suggestions: list[ColumnSuggestion] = []
    assigned: dict[str, str] = {}  # system_field -> first source column

    for source in source_columns:
        normalized = normalize_column_name(source)
        field_name, confidence = _score_field(normalized)

        if field_name is None or confidence < SUGGEST_THRESHOLD:
            status, mapped = "unmapped", None
        elif confidence >= HIGH_CONFIDENCE:
            status, mapped = "matched", field_name
        else:
            status, mapped = "suggested", field_name

        suggestions.append(
            ColumnSuggestion(
                source_column=source,
                normalized=normalized,
                system_field=mapped,
                confidence=confidence,
                status=status,
                required=(mapped in REQUIRED_FIELDS) if mapped else False,
                sample_values=[str(v) for v in samples.get(source, [])[:3]],
            )
        )
        if mapped and mapped not in assigned:
            assigned[mapped] = source

    duplicates = _find_duplicates(suggestions)
    mapped_fields = {s.system_field for s in suggestions if s.system_field}
    missing_required = sorted(REQUIRED_FIELDS - mapped_fields)

    return MappingResult(
        suggestions=suggestions,
        duplicates=duplicates,
        missing_required=missing_required,
    )


def _find_duplicates(suggestions: list[ColumnSuggestion]) -> dict[str, list[str]]:
    by_field: dict[str, list[str]] = {}
    for s in suggestions:
        if s.system_field:
            by_field.setdefault(s.system_field, []).append(s.source_column)
    return {f: cols for f, cols in by_field.items() if len(cols) > 1}


def validate_manual_mapping(mapping: dict[str, str]) -> MappingResult:
    """Validate a user-supplied ``{source_column: system_field}`` mapping.

    Returns a lightweight ``MappingResult`` carrying duplicate / missing-required
    diagnostics so the import can be blocked before it persists anything.
    """
    reverse: dict[str, list[str]] = {}
    suggestions: list[ColumnSuggestion] = []
    for source, target in mapping.items():
        if not target or target == "__ignore__":
            suggestions.append(
                ColumnSuggestion(source, normalize_column_name(source), None,
                                 0.0, "unmapped", False)
            )
            continue
        reverse.setdefault(target, []).append(source)
        suggestions.append(
            ColumnSuggestion(
                source, normalize_column_name(source), target, 1.0, "matched",
                target in REQUIRED_FIELDS,
            )
        )

    duplicates = {f: cols for f, cols in reverse.items() if len(cols) > 1}
    missing_required = sorted(REQUIRED_FIELDS - set(reverse.keys()))
    return MappingResult(suggestions, duplicates, missing_required)


SYSTEM_FIELD_VALUES: list[str] = [f.value for f in SystemField]
