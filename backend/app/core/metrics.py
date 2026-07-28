"""Cross-worker application metrics (Track G).

Prometheus-based so counters/histograms are **globally correct across every API
worker and the RQ worker**, not per-process. Two modes, chosen at runtime:

- ``PROMETHEUS_MULTIPROC_DIR`` set (production, multi-worker): each process
  writes to mmap files in that directory; the exposition endpoint aggregates
  every process's files with ``MultiProcessCollector``. This is what makes the
  numbers accurate behind gunicorn/uvicorn ``--workers`` and a separate worker
  container that shares the volume.
- unset (dev, tests, single process): the default global registry.

**Label discipline (Track G):** labels are strictly low-cardinality and never
carry identifiers — no user id, email, IP, request id, import id, job id, or
raw URL. Route labels are *templates* (``/api/jobs/{public_id}``), and unmatched
paths collapse to ``"unmatched"`` so a scanner cannot explode the series count.
``tests/test_metrics.py`` asserts these invariants.
"""

from __future__ import annotations

import os

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
    multiprocess,
)

_MULTIPROC_DIR = os.environ.get("PROMETHEUS_MULTIPROC_DIR")
if _MULTIPROC_DIR:
    # prometheus_client raises if the directory is missing; create it so a bare
    # `PROMETHEUS_MULTIPROC_DIR=/tmp/prom` env var is enough to enable the mode.
    os.makedirs(_MULTIPROC_DIR, exist_ok=True)
_MULTIPROC = bool(_MULTIPROC_DIR)

# --------------------------------------------------------------------------- #
# Metric definitions — registered on the default (global) registry.
# --------------------------------------------------------------------------- #
_http_requests = Counter(
    "bosla_http_requests_total", "HTTP requests handled.",
    ["method", "route", "status_class"],
)
_http_latency = Histogram(
    "bosla_http_request_duration_seconds", "HTTP request latency (seconds).",
    ["method", "route"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
)
_rate_limit_rejections = Counter(
    "bosla_rate_limit_rejections_total", "Requests rejected by the rate limiter.",
    ["scope"],
)
_login_attempts = Counter(
    "bosla_login_attempts_total", "Login attempts by result.", ["result"],
)
_refresh_replays = Counter(
    "bosla_refresh_replay_total", "Refresh-token replay events detected.",
)
_jobs = Counter(
    "bosla_jobs_total", "Background jobs finished, by type and terminal status.",
    ["type", "status"],
)
_job_duration = Histogram(
    "bosla_job_duration_seconds", "Background job duration (seconds).", ["type"],
    buckets=(0.1, 0.5, 1, 2.5, 5, 10, 30, 60, 120, 300),
)
_imports = Counter("bosla_imports_total", "Import jobs by result.", ["result"])
_import_duration = Histogram(
    "bosla_import_duration_seconds", "Import job duration (seconds).",
    buckets=(0.1, 0.5, 1, 2.5, 5, 10, 30, 60, 120, 300),
)
_exports = Counter("bosla_exports_total", "Export jobs by result.", ["result"])
_export_duration = Histogram(
    "bosla_export_duration_seconds", "Export job duration (seconds).",
    buckets=(0.1, 0.5, 1, 2.5, 5, 10, 30, 60, 120, 300),
)
_worker_failures = Counter(
    "bosla_worker_failures_total", "Jobs failed because a worker died mid-run.",
)
_orphans_recovered = Counter(
    "bosla_orphans_recovered_total", "Orphan jobs recovered on worker startup.",
)
# Gauges are per-process; 'max' means the scrape reports the highest value any
# live worker published (ready if at least one worker is ready).
_readiness = Gauge(
    "bosla_ready", "Readiness: 1 if the process's dependencies are reachable.",
    multiprocess_mode="max",
)


# --------------------------------------------------------------------------- #
# Recording API (called from the app; keeps prometheus specifics in one place).
# --------------------------------------------------------------------------- #
def record_request(method: str, route: str, status_code: int, duration: float) -> None:
    status_class = f"{status_code // 100}xx"
    _http_requests.labels(method=method, route=route, status_class=status_class).inc()
    _http_latency.labels(method=method, route=route).observe(duration)


def record_rate_limit_rejection(scope: str) -> None:
    _rate_limit_rejections.labels(scope=scope).inc()


def record_login(*, success: bool) -> None:
    _login_attempts.labels(result="success" if success else "failure").inc()


def record_refresh_replay() -> None:
    _refresh_replays.inc()


def set_ready(ready: bool) -> None:
    _readiness.set(1 if ready else 0)


def record_job(type_: str, status: str, duration: float) -> None:
    _jobs.labels(type=type_, status=status).inc()
    _job_duration.labels(type=type_).observe(duration)
    if type_ in ("import_confirm", "import_reprocess"):
        _imports.labels(result=status).inc()
        _import_duration.observe(duration)
    elif type_ == "export":
        _exports.labels(result=status).inc()
        _export_duration.observe(duration)


def record_worker_failures(n: int) -> None:
    if n > 0:
        _worker_failures.inc(n)


def record_orphans_recovered(n: int) -> None:
    if n > 0:
        _orphans_recovered.inc(n)


# --------------------------------------------------------------------------- #
# Exposition
# --------------------------------------------------------------------------- #
def render_latest() -> tuple[bytes, str]:
    """Return (body, content_type) in Prometheus text format.

    In multiprocess mode the body aggregates every process's samples; otherwise
    it reflects this process only.
    """
    if _MULTIPROC:
        registry = CollectorRegistry()
        multiprocess.MultiProcessCollector(registry)
        return generate_latest(registry), CONTENT_TYPE_LATEST
    return generate_latest(), CONTENT_TYPE_LATEST
