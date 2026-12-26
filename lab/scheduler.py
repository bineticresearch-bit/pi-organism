"""Parallel job scheduler with priorities, budgets, retries and a dead-letter queue."""

from __future__ import annotations

import heapq
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class Job:
    id: str
    name: str
    fn: Callable[..., Any]
    args: tuple = ()
    kwargs: dict[str, Any] = field(default_factory=dict)
    priority: int = 5               # lower = more urgent
    budget_s: float = 10.0
    max_attempts: int = 2
    attempts: int = 0
    status: str = "queued"          # queued | done | failed | dead_letter | budget_exceeded
    result: Any = None
    error: str = ""
    wall_s: float = 0.0


class Scheduler:
    """Priority queue + worker pool. Each job is an independent callable."""

    def __init__(self, workers: int = 4):
        self.workers = workers
        self._jobs: list[Job] = []
        self._heap: list[tuple[int, int, Job]] = []
        self._seq = 0
        self._lock = threading.Lock()
        self.dead_letters: list[Job] = []
        self.tokens_used = 0

    def submit(self, name: str, fn: Callable[..., Any], args: tuple = (),
               kwargs: dict[str, Any] | None = None, priority: int = 5,
               budget_s: float = 10.0, max_attempts: int = 2) -> Job:
        with self._lock:
            self._seq += 1
            job = Job(id=f"job-{self._seq:04d}", name=name, fn=fn, args=args,
                      kwargs=kwargs or {}, priority=priority,
                      budget_s=budget_s, max_attempts=max_attempts)
            self._jobs.append(job)
            heapq.heappush(self._heap, (job.priority, self._seq, job))
            return job

    def _run_one(self, job: Job) -> Job:
        job.attempts += 1
        t0 = time.time()
        try:
            job.result = job.fn(*job.args, **job.kwargs)
            job.wall_s = time.time() - t0
            if job.wall_s > job.budget_s:
                job.status = "budget_exceeded"
            else:
                job.status = "done"
        except Exception as e:  # noqa: BLE001
            job.wall_s = time.time() - t0
            job.error = f"{type(e).__name__}: {e}"
            job.status = "failed"
        return job

    def run_all(self) -> list[Job]:
        def worker(job: Job) -> Job:
            out = self._run_one(job)
            if out.status == "failed" and out.attempts < out.max_attempts:
                out.status = "queued"
                out.error = ""
                return self._run_one(out)
            return out

        drained: list[Job] = []
        with self._lock:
            while self._heap:
                _, _, job = heapq.heappop(self._heap)
                drained.append(job)

        with ThreadPoolExecutor(max_workers=self.workers) as ex:
            futs = {ex.submit(worker, j): j for j in drained}
            for f in as_completed(futs):
                j = f.result()
                if j.status == "failed":
                    self.dead_letters.append(j)

        for j in drained:
            if j.result and isinstance(j.result, dict):
                self.tokens_used += int(j.result.get("tokens", 0))
        return drained

    def stats(self) -> dict[str, Any]:
        by = {}
        for j in self._jobs:
            by[j.status] = by.get(j.status, 0) + 1
        return {"jobs": len(self._jobs), "by_status": by,
                "dead_letters": len(self.dead_letters),
                "tokens_used": self.tokens_used}
