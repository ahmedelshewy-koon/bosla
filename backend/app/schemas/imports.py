from __future__ import annotations

from pydantic import BaseModel


class PreviewRequest(BaseModel):
    sheet_name: str | None = None
    header_row: int | None = None
    limit: int = 50


class MappingRequest(BaseModel):
    # {source_column: system_field}  ("__ignore__" to skip an optional column)
    mapping: dict[str, str]
    sheet_name: str | None = None
    header_row: int | None = None
    settings: dict | None = None


class ConfirmRequest(BaseModel):
    duplicate_action: str | None = None  # cancel | replace | merge | force


class MappingTemplateRequest(BaseModel):
    name: str
    column_mapping: dict[str, str]


class StatusMappingRequest(BaseModel):
    original_value: str
    normalized_status: str


class EmployeeRequest(BaseModel):
    name: str


class IssueUpdateRequest(BaseModel):
    is_resolved: bool | None = None
    resolution_note: str | None = None
