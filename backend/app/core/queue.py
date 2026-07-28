"""Job queue plumbing (Track E).

Decision (documented): **RQ** on Redis is the smallest dependable option for
this codebase — the processing services are synchronous functions, RQ runs
them unchanged in a separate worker process, and Redis is already required
for distributed rate limiting. Job *state* lives in the ``jobs`` table (the
DB is the source of truth); Redis only transports "run job X".

Development fallback: without ``REDIS_URL`` jobs run on a daemon thread inside
the API process (single-process dev only, logged loudly). Production refuses
to run without Redis (same guard as rate limiting in ``app.main``).
"""

from __future__ import annotations

import logging
import threading

from app.core.config import settings

logger = logging.getLogger("bosla.jobs")


def _redis_connection():
    import redis

    return redis.Redis.from_url(settings.REDIS_URL)


def get_queue():
    """RQ queue when Redis is configured, else None (inline dev execution)."""
    if not settings.REDIS_URL:
        return None
    from rq import Queue

    return Queue(settings.JOB_QUEUE_NAME, connection=_redis_connection())


def enqueue(public_id: str) -> None:
    """Hand a persisted job to the worker (or a dev thread)."""
    queue = get_queue()
    if queue is not None:
        from app.services.job_service import run_job

        queue.enqueue(run_job, public_id, job_timeout=60 * 30)
        return

    logger.warning("REDIS_URL not set — executing job %s on a dev thread", public_id)

    def _run():
        from app.services.job_service import run_job

        run_job(public_id)

    threading.Thread(target=_run, daemon=True).start()
