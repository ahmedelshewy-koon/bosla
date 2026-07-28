"""Background worker entrypoint (Track E).

Run with:  python -m app.worker

Startup sequence:
1. Reconcile orphans — jobs stuck in ``running`` from a dead worker become
   retryable failures (and their imports are unlocked); ``queued`` jobs are
   re-enqueued so nothing is lost across restarts.
2. Opportunistic cleanup of expired jobs/artifacts and auth sessions.
3. Work the Redis queue (RQ). On Windows (no fork) SimpleWorker is used.
"""

from __future__ import annotations

import logging
import sys

from app.core.config import settings
from app.core.queue import _redis_connection, get_queue
from app.database.session import SessionLocal
from app.services import auth_service, job_service

logging.basicConfig(
    level=logging.INFO,
    format='{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","message":"%(message)s"}',
)
logger = logging.getLogger("bosla.worker")


def main() -> int:
    if not settings.REDIS_URL:
        logger.error("REDIS_URL is required to run the worker.")
        return 2

    queue = get_queue()

    with SessionLocal() as db:
        recovered = job_service.reconcile_orphans(
            db, requeue=lambda pid: queue.enqueue(job_service.run_job, pid, job_timeout=60 * 30)
        )
        cleaned_jobs = job_service.cleanup_expired(db)
        cleaned_sessions = auth_service.cleanup_expired(db)
        logger.info(
            "startup reconcile: recovered=%d cleaned_jobs=%d cleaned_sessions=%d",
            recovered, cleaned_jobs, cleaned_sessions,
        )

    if sys.platform == "win32":
        from rq import SimpleWorker as WorkerCls
    else:
        from rq import Worker as WorkerCls

    worker = WorkerCls([queue], connection=_redis_connection())
    logger.info("worker listening on queue %s", settings.JOB_QUEUE_NAME)
    worker.work()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
