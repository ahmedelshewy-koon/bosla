"""Structured JSON logging with per-request correlation IDs (Track I).

Every log line is a single JSON object with a ``request_id`` when emitted
inside a request. Sensitive material (passwords, tokens, Authorization
headers, cookies, raw uploaded rows) is never logged by these helpers — only
route/method/status/duration and ids.
"""

from __future__ import annotations

import contextvars
import json
import logging
import sys
from datetime import datetime, timezone

# Correlation id for the in-flight request (empty outside a request).
request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        rid = request_id_var.get()
        if rid:
            payload["request_id"] = rid
        # Allow structured extras via logger.info(..., extra={"extra_fields": {...}}).
        extra = getattr(record, "extra_fields", None)
        if isinstance(extra, dict):
            payload.update(extra)
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    # uvicorn's access log duplicates our request log — quiet it.
    logging.getLogger("uvicorn.access").disabled = True
