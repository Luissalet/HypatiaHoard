"""The notebook's single background thread: source indexing and studio jobs.

One thread consumes a priority queue, so at most one studio (LLM) job runs at a
time. Priorities: explicit index requests (uploads, source_add) 0, studio jobs 1,
background rescans and their indexing 2.

A job that raises is retried with back-off (``RETRY_BASE_S`` x ``RETRY_FACTOR`` ** n) while the queue keeps
moving; after ``MAX_ATTEMPTS`` the worker gives up and records why where the user sees it (the source or the
studio item turns 'error', with «Reintentar» for a source). A given-up source is not queued again by start-up or
by a rescan until its file changes or the user retries it.
"""

from __future__ import annotations

import itertools
import logging
import os
import queue
import threading
import time
from typing import Any, Optional

log = logging.getLogger("hypatia.notebook")

P_INDEX, P_STUDIO, P_BACKGROUND = 0, 1, 2
_STOP = object()
MAX_ATTEMPTS = 3        # runs of one job before the worker gives up on it
RETRY_BASE_S = 5.0      # first back-off; then x RETRY_FACTOR per failure (5 s, 20 s)
RETRY_FACTOR = 4.0
_POLL_S = 0.5


class Worker:
    def __init__(self, services: Any):
        self.services = services
        self.stop_event = threading.Event()
        self.queue: "queue.PriorityQueue[tuple[int, int, Any, Any]]" = queue.PriorityQueue()
        self._seq = itertools.count()
        self._queued: set[tuple[str, Any]] = set()
        self._attempts: dict[tuple[str, Any], int] = {}  # failed runs of a job not yet done or given up
        self._delayed: dict[tuple[str, Any], tuple[float, int]] = {}  # job -> (due monotonic time, priority)
        self._qlock = threading.Lock()
        self.idle = threading.Event()
        self.idle.set()
        self.thread = threading.Thread(target=self._loop, name="hypatia-notebook", daemon=True)

    # ---- queueing
    def put(self, priority: int, op: str, arg: Any, *, fresh: bool = False) -> None:
        """Queue a job (once: a job already queued or waiting for its retry is not added again). ``fresh`` forgets
        its failures and any pending retry, for a retry the user asked for."""
        key = (op, arg)
        with self._qlock:
            if fresh:
                self._attempts.pop(key, None)
                self._delayed.pop(key, None)
            if key in self._queued or key in self._delayed:
                return
            self._queued.add(key)
            self.idle.clear()
        self.queue.put((priority, next(self._seq), op, arg))

    def start(self) -> "Worker":
        self.thread.start()
        return self

    def stop(self, timeout: float = 10.0) -> None:
        self.stop_event.set()
        self.queue.put((-1, -1, _STOP, None))
        if self.thread.is_alive() and threading.current_thread() is not self.thread:
            self.thread.join(timeout)

    def alive(self) -> bool:
        return self.thread.is_alive() and not self.stop_event.is_set()

    def wait_idle(self, timeout: float = 30.0) -> bool:
        return self.idle.wait(timeout)

    def attempts(self, op: str, arg: Any) -> int:
        with self._qlock:
            return self._attempts.get((op, arg), 0)

    # ---- loop
    def _release_due(self) -> float:
        """Queue the retries that are due; returns how long the loop may wait for the next one."""
        now = time.monotonic()
        with self._qlock:
            due = [(k, p) for k, (t, p) in self._delayed.items() if t <= now]
            for k, _p in due:
                del self._delayed[k]
            wait = min([t - now for t, _p in self._delayed.values()] + [_POLL_S])
        for (op, arg), prio in due:
            self.put(prio, op, arg)
        return max(0.01, wait)

    def _loop(self) -> None:
        while not self.stop_event.is_set():
            wait = self._release_due()
            try:
                prio, _seq, op, arg = self.queue.get(timeout=wait)
            except queue.Empty:
                continue
            if op is _STOP:
                break
            key = (op, arg)
            with self._qlock:
                self._queued.discard(key)
            try:
                self._run(op, arg)
            except Exception as exc:  # noqa: BLE001 - the worker must survive any job
                self._failed(prio, op, arg, exc)
            else:
                with self._qlock:
                    self._attempts.pop(key, None)
            with self._qlock:
                if not self._queued and not self._delayed:
                    self.idle.set()
        self.idle.set()

    def _failed(self, prio: int, op: str, arg: Any, exc: Exception) -> None:
        key = (op, arg)
        with self._qlock:
            n = self._attempts.get(key, 0) + 1
            if n < MAX_ATTEMPTS:
                self._attempts[key] = n
                delay = RETRY_BASE_S * (RETRY_FACTOR ** (n - 1))
                self._delayed[key] = (time.monotonic() + delay, prio)
            else:
                self._attempts.pop(key, None)
        if n < MAX_ATTEMPTS:
            log.warning("notebook job %s(%r) failed (attempt %d/%d), retrying in %.0f s: %s: %s",
                        op, arg, n, MAX_ATTEMPTS, delay, exc.__class__.__name__, exc)
            return
        log.error("notebook job %s(%r) failed %d times, giving up", op, arg, n, exc_info=exc)
        try:
            self._give_up(op, arg, exc, n)
        except Exception:  # noqa: BLE001
            log.exception("could not record the failure of %s(%r)", op, arg)

    def _give_up(self, op: str, arg: Any, exc: Exception, attempts: int) -> None:
        """Leave the failure where the user sees it, so start-up and rescans stop picking the job up again."""
        reason = f"{exc.__class__.__name__}: {exc}"
        if op == "index":
            from . import sources

            sources.mark_failed(self.services, arg, reason, attempts)
        elif op == "studio":
            from .textsafe import safe_text

            with self.services.db.tx() as conn:
                conn.execute("UPDATE studio_items SET status='error', error=?, finished_at=? WHERE id=?"
                             " AND status IN ('queued','running')",
                             ((safe_text(reason) or "")[:1000], self.services.now_iso(), arg))

    def _run(self, op: str, arg: Any) -> None:
        from . import sources, studio

        if op == "index":
            sources.index_source(self.services, arg)
        elif op == "rescan":
            self._rescan(arg)
        elif op == "embed":
            sources.embed_source(self.services, arg)
        elif op == "studio":
            studio.run(self.services, arg, self.stop_event)
        elif op == "teacher":  # teacher role jobs (hypatia/teacher/jobs.py) share this one model thread
            from ..teacher import jobs as teacher_jobs

            teacher_jobs.run(self.services, arg, self.stop_event)

    def _rescan(self, subject_id: Optional[str]) -> None:
        from . import llm, sources

        subjects = self.services.store.list("subject") or []
        current = llm.embedding_model(self.services)  # the model that embeds now: vectors of another one are re-made
        if subject_id:
            subjects = [s for s in subjects if s.get("id") == subject_id]
        for subject in subjects:
            if self.stop_event.is_set():
                return
            try:
                counts = sources.scan_subject(self.services, subject)
            except Exception:  # noqa: BLE001
                log.exception("rescan of %s failed", subject.get("id"))
                continue
            for sid in counts.get("pending", []):
                self.put(P_BACKGROUND, "index", sid)
            pending = set(counts.get("pending", []))
            for sid in sources.sources_missing_vectors(self.services, subject["id"], current):
                if sid not in pending:
                    self.put(P_BACKGROUND, "embed", sid)


_worker: Optional[Worker] = None
_lock = threading.Lock()


def _requeue(services: Any, w: Worker) -> None:
    from .schema import rows

    for r in rows(services, "SELECT id FROM studio_items WHERE status IN ('queued','running') ORDER BY created_at"):
        with services.db.tx() as conn:
            conn.execute("UPDATE studio_items SET status='queued' WHERE id=?", (r["id"],))
        w.put(P_STUDIO, "studio", r["id"])
    for r in rows(services, "SELECT id FROM sources WHERE status='pending'"):
        w.put(P_BACKGROUND, "index", r["id"])


def start_worker(services: Any, *, initial_scan: Optional[bool] = None) -> Worker:
    """Start (or return) the worker for these services; requeues interrupted jobs and,
    unless HYPATIA_NOTEBOOK_AUTOSCAN=0, rescans every subject's resources."""
    global _worker
    with _lock:
        if _worker is not None and _worker.alive() and _worker.services is services:
            return _worker
        if _worker is not None:
            _worker.stop()
        w = Worker(services)
        _requeue(services, w)
        if initial_scan is None:
            initial_scan = os.environ.get("HYPATIA_NOTEBOOK_AUTOSCAN", "1").strip() != "0"
        if initial_scan:
            w.put(P_BACKGROUND, "rescan", None)
        _worker = w.start()
        return w


def get_worker(services: Any) -> Worker:
    with _lock:
        w = _worker
    if w is not None and w.alive() and w.services is services:
        return w
    return start_worker(services, initial_scan=False)


def working() -> bool:
    """Whether the running worker has something to do now."""
    w = _worker
    return w is not None and w.alive() and not w.idle.is_set()


def stop_worker(timeout: float = 10.0) -> None:
    global _worker
    with _lock:
        w, _worker = _worker, None
    if w is not None:
        w.stop(timeout)


def submit_index(services: Any, source_ids: list[str], priority: int = P_INDEX, *, fresh: bool = False) -> None:
    w = get_worker(services)
    for sid in source_ids:
        w.put(priority, "index", sid, fresh=fresh)


#: the vectors of a source are asked to be made again at most once in this time, however many searches find them old
REMAKE_EVERY_S = 600.0
_remade: dict[tuple[str, str], float] = {}


def submit_remake(services: Any, source_ids: list[str], model: str) -> bool:
    """Queue, behind everything else, the sources in ``source_ids`` whose vectors another model than ``model`` made.
    Only the worker that is already running takes them (a script that searches does not start one): False without it."""
    from . import sources
    from .schema import rows

    w = _worker
    if w is None or not w.alive() or w.services is not services:
        return False
    marks = ",".join("?" * len(source_ids))
    stale = [r["id"] for r in rows(services, "SELECT DISTINCT c.source_id AS id FROM chunks c JOIN chunk_vecs v"
                                             f" ON v.chunk_id=c.id WHERE c.source_id IN ({marks})"
                                             " AND COALESCE(v.model,'')<>?", [*source_ids, model])]
    now, queued = time.monotonic(), []
    for sid in stale:
        with _lock:
            if now - _remade.get((sid, model), -REMAKE_EVERY_S) < REMAKE_EVERY_S:
                continue
            if len(_remade) > 5000:
                _remade.clear()
            _remade[(sid, model)] = now
        queued.append(sid)
    if queued:
        sources.forget_miss(services)       # a model just answered: do not wait for the end of an old failure
        for sid in queued:
            w.put(P_BACKGROUND, "embed", sid)
    return True


def submit_rescan(services: Any, subject_id: Optional[str] = None) -> None:
    get_worker(services).put(P_INDEX, "rescan", subject_id)


def submit_studio(services: Any, item_id: str) -> None:
    get_worker(services).put(P_STUDIO, "studio", item_id)
