"""Multi-threaded worker pool and thread-safe background job tracker."""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
import threading
import time
from typing import Any, Callable, TypeVar
import uuid

from app.config import Settings, get_settings

T = TypeVar("T")


@dataclass
class LocalJobRecord:
    """Thread-safe status record for an in-process threaded background job."""

    job_id: str
    status: str  # queued | processing | completed | failed | blocked | invalid_question
    created_at: float
    result: dict[str, Any] | None = None
    error: dict[str, Any] | None = None


class ThreadPoolManager:
    """Manages a bounded ThreadPoolExecutor for concurrent DB/analytics workloads."""

    def __init__(self, max_workers: int = 8) -> None:
        self._max_workers = max_workers
        self._executor = ThreadPoolExecutor(
            max_workers=max_workers,
            thread_name_prefix="analyst-worker",
        )
        self._jobs_lock = threading.Lock()
        self._jobs: dict[str, LocalJobRecord] = {}

    @property
    def max_workers(self) -> int:
        return self._max_workers

    @property
    def executor(self) -> ThreadPoolExecutor:
        return self._executor

    def submit(self, fn: Callable[..., T], *args: Any, **kwargs: Any) -> Future[T]:
        """Submit a callable to the bounded worker thread pool."""
        return self._executor.submit(fn, *args, **kwargs)

    def submit_tracked_job(
        self,
        job_fn: Callable[[], tuple[str, dict[str, Any] | None, dict[str, Any] | None]],
        job_id: str | None = None,
    ) -> LocalJobRecord:
        """Schedule a background analytics job on the thread pool and track its status."""
        jid = job_id or str(uuid.uuid4())
        record = LocalJobRecord(job_id=jid, status="queued", created_at=time.monotonic())

        with self._jobs_lock:
            self._evict_old_jobs()
            self._jobs[jid] = record

        def _runner() -> None:
            with self._jobs_lock:
                rec = self._jobs.get(jid)
                if rec:
                    rec.status = "processing"
            try:
                status_val, result_data, error_data = job_fn()
                with self._jobs_lock:
                    rec = self._jobs.get(jid)
                    if rec:
                        rec.status = status_val
                        rec.result = result_data
                        rec.error = error_data
            except Exception as exc:
                with self._jobs_lock:
                    rec = self._jobs.get(jid)
                    if rec:
                        rec.status = "failed"
                        rec.error = {
                            "error": "InternalWorkerError",
                            "message": str(exc),
                        }

        self._executor.submit(_runner)
        return record

    def get_job(self, job_id: str) -> LocalJobRecord | None:
        with self._jobs_lock:
            return self._jobs.get(job_id)

    def _evict_old_jobs(self, max_keep: int = 500) -> None:
        if len(self._jobs) <= max_keep:
            return
        oldest = sorted(self._jobs.items(), key=lambda kv: kv[1].created_at)
        for jid, _ in oldest[: len(self._jobs) - max_keep]:
            self._jobs.pop(jid, None)

    def shutdown(self, wait: bool = False) -> None:
        self._executor.shutdown(wait=wait)


_pool_singleton: ThreadPoolManager | None = None
_pool_lock = threading.Lock()


def get_thread_pool(settings: Settings | None = None) -> ThreadPoolManager:
    """Return shared bounded ThreadPoolManager."""
    global _pool_singleton
    if _pool_singleton is not None:
        return _pool_singleton

    with _pool_lock:
        if _pool_singleton is not None:
            return _pool_singleton
        cfg = settings or get_settings()
        _pool_singleton = ThreadPoolManager(max_workers=cfg.worker_threads)
        return _pool_singleton
