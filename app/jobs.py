"""In-memory background jobs for the crawler (page 2).

A crawl of up to 150 pages with a 1 s politeness delay takes minutes, so it
cannot run inside a single HTTP request. The browser POSTs a job, then polls
/api/status/<job_id> until the crawl is finished.
"""
from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Optional

from config import CRAWL_JOB_TTL_SECONDS

_LOCK = threading.Lock()
_JOBS: dict[str, "CrawlJob"] = {}
_ACTIVE: Optional[str] = None


@dataclass
class CrawlJob:
    job_id: str
    seeds: list[str]
    max_pages: int
    max_depth: int
    status: str = "pending"  # pending | running | done | error
    created_at: float = field(default_factory=time.time)
    started_at: Optional[float] = None
    finished_at: Optional[float] = None
    count: int = 0
    total: int = 0
    current_url: str = ""
    current_depth: int = 0
    error: str = ""
    result: object = None

    def snapshot(self) -> dict:
        return {
            "job_id": self.job_id,
            "status": self.status,
            "count": self.count,
            "total": self.total,
            "percent": round((self.count / self.total) * 100, 1) if self.total else 0.0,
            "current_url": self.current_url,
            "current_depth": self.current_depth,
            "error": self.error,
            "seeds": self.seeds,
            "max_pages": self.max_pages,
            "max_depth": self.max_depth,
            "elapsed": round((self.finished_at or time.time()) - (self.started_at or time.time()), 1),
        }


def _cleanup() -> None:
    cutoff = time.time() - CRAWL_JOB_TTL_SECONDS
    for job_id, job in list(_JOBS.items()):
        if job.finished_at and job.finished_at < cutoff:
            _JOBS.pop(job_id, None)


def start_crawl(seeds: list[str], max_pages: int, max_depth: int) -> CrawlJob:
    """Create a job and run the crawl in a daemon thread."""
    global _ACTIVE
    from services.crawl_service import run_crawl

    with _LOCK:
        _cleanup()
        if _ACTIVE and _JOBS.get(_ACTIVE) and _JOBS[_ACTIVE].status in ("pending", "running"):
            raise RuntimeError("Masih ada proses crawling yang berjalan. Tunggu sampai selesai.")

        job = CrawlJob(
            job_id=uuid.uuid4().hex[:12],
            seeds=list(seeds),
            max_pages=int(max_pages),
            max_depth=int(max_depth),
        )
        _JOBS[job.job_id] = job
        _ACTIVE = job.job_id

    def progress(count: int, total: int, url: str, depth: int) -> None:
        job.count, job.total = count, total
        job.current_url, job.current_depth = url, depth

    def worker() -> None:
        job.status = "running"
        job.started_at = time.time()
        try:
            job.result = run_crawl(
                seeds=job.seeds,
                max_pages=job.max_pages,
                max_depth=job.max_depth,
                progress_callback=progress,
            )
            job.status = "done"
        except Exception as exc:  # noqa: BLE001 - surface message to the UI
            job.status = "error"
            job.error = str(exc)
        finally:
            job.finished_at = time.time()

    threading.Thread(target=worker, name=f"crawl-{job.job_id}", daemon=True).start()
    return job


def get_job(job_id: str) -> Optional[CrawlJob]:
    with _LOCK:
        _cleanup()
        return _JOBS.get(job_id)
