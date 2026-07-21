from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class SuggestionActionRequest(BaseModel):
    status: Literal["applied", "dismissed", "pending"]
    note: str | None = None
