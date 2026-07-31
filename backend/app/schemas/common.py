"""Shared response wrappers."""

from __future__ import annotations

def ok(data):
    return {"success": True, "data": data}
