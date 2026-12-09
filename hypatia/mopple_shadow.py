"""Shadow comparison of the library search against Mopple's Hoard (the family's central memory).

Backend flag `knowledge_backend` (env HYPATIA_KNOWLEDGE_BACKEND, else the saved setting, see knowledge_backend.py): `local` (default, today's behaviour and this
module is never imported), `shadow` (the local store answers; the same question is also asked to Mopple in a
background worker and the two answers are compared in `<data dir>/mopple-shadow.jsonl`) and `mopple`, where
Mopple ranks and the local chunks answer, with the local answer as the fallback (mopple_read.py; no comparison is
recorded then).

The request path only calls `observe`, which never blocks and never raises. Standard library only at import time;
the family client is imported inside the worker.

Each row also names its `lane` (`subject`: the whole library of the subject; `topic`: narrowed to a topic; `sources`:
narrowed to chosen sources) and its `local_recall`: the share of the local source ids the central answer also lists
(the same number as `overlap`, under the name every app's shadow log uses; null when the local answer is empty or the
call failed).
"""

from __future__ import annotations

import hashlib
import json
import os
import queue
import re
import threading
import time
from pathlib import Path
from typing import Any, Optional
from urllib.parse import quote, unquote

from .config import KNOWLEDGE_BACKENDS

APP = "hypatia"
FILE_NAME = "mopple-shadow.jsonl"
URI_PREFIX = f"hoard://{APP}/document/"
QUEUE_SIZE = 32
CALL_TIMEOUT_S = 3.0
MAX_BYTES = 1_000_000  # past this the file is cut to its last KEEP_LINES lines
KEEP_LINES = 1000
_ORD_RE = re.compile(r"(?:^|/)ord:(\d+)(?:/|$)")
LANES = ("subject", "topic", "sources")

_lock = threading.Lock()
_jobs: "queue.Queue[dict[str, Any]]" = queue.Queue(maxsize=QUEUE_SIZE)
_worker: Optional[threading.Thread] = None
_stats: dict[str, Any] = {}


def _reset() -> None:
    """Forget counters and drop queued work (tests)."""
    with _lock:
        while True:  # the same queue object: a live worker is blocked on it
            try:
                _jobs.get_nowait()
            except queue.Empty:
                break
        _stats.clear()
        _stats.update({"comparisons": 0, "overlapSum": 0.0, "overlapN": 0, "errors": 0, "dropped": 0,
                       "lastError": None, "reachable": None, "lastAt": None})


_reset()


# ---------------------------------------------------------------- the importer's rules

def source_uri(source_id: str) -> str:
    """Mopple URI of a Hypatia source (the importer's rule: hoard://hypatia/document/<quoted id>)."""
    return URI_PREFIX + quote(str(source_id), safe="")


def source_id_of(uri: Any) -> Optional[str]:
    if not isinstance(uri, str) or not uri.startswith(URI_PREFIX) or len(uri) == len(URI_PREFIX):
        return None
    return unquote(uri[len(URI_PREFIX):])


def scope_of(subject_id: str) -> dict[str, str]:
    """Mopple scope of a subject's library (the importer's rule: project `hypatia:<subject id>`, sphere personal)."""
    return {"sphere": "personal", "project": f"{APP}:{subject_id}"}


def chunk_ordinal(locator: Any) -> Optional[int]:
    """`ord:N/chunk:ID[/page:P]` -> N."""
    m = _ORD_RE.search(locator) if isinstance(locator, str) else None
    return int(m.group(1)) if m else None


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def compare(local_ids: list[str], hits: list[dict[str, Any]], in_scope: Optional[list[str]]) -> dict[str, Any]:
    """Map Mopple hits back to Hypatia ids and compare with the local source ids (both in rank order)."""
    local = _unique(local_ids)
    mapped: list[str] = []
    chunks: list[dict[str, Any]] = []
    unmapped: list[str] = []
    outside: list[str] = []
    allowed = set(in_scope) if in_scope is not None else None
    for hit in hits:
        uri = hit.get("uri") if isinstance(hit, dict) else None
        sid = source_id_of(uri)
        if sid is None:
            unmapped.append(str(uri))
        elif allowed is not None and sid not in allowed:
            outside.append(sid)  # the local question was narrowed (topic / sources) and Mopple's was not
        else:
            mapped.append(sid)
            ordinal = chunk_ordinal(hit.get("locator"))
            if ordinal is not None:
                chunks.append({"sourceId": sid, "ord": ordinal})
    theirs = _unique(mapped)
    common = [s for s in local if s in set(theirs)]
    return {"mopple": theirs, "mopplePassages": chunks, "overlap": round(len(common) / len(local), 4) if local else None,
            "missingInMopple": [s for s in local if s not in set(theirs)],
            "missingLocally": [s for s in theirs if s not in set(local)],
            "unmapped": _unique(unmapped), "outOfScope": _unique(outside)}

# ---------------------------------------------------------------- the request side

def effective_backend(backend: str) -> str:
    """What actually runs: `shadow` or `mopple` as asked; anything else is local."""
    return backend if backend in ("shadow", "mopple") else "local"


def lane_of(topic: Optional[str], source_ids: Optional[list[str]]) -> str:
    """`sources` (chosen sources), `topic` (one topic) or `subject` (the whole library)."""
    return "sources" if source_ids else ("topic" if topic else "subject")


def observe(services: Any, subject_id: str, query: str, found: dict[str, Any], *, k: int,
            local_ms: float, in_scope: Optional[list[str]] = None, lane: str = "subject") -> None:
    """Queue one comparison for the worker. Never blocks, never raises."""
    try:
        passages = found.get("passages") or []
        job = {"query": str(query), "subject": str(subject_id), "k": int(k), "localMs": round(local_ms, 2),
               "lane": lane if lane in LANES else "subject",
               "local": [str(p["sourceId"]) for p in passages], "inScope": list(in_scope) if in_scope is not None else None,
               "dataDir": str(services.config.data_dir)}
        _jobs.put_nowait(job)
        _ensure_worker()
    except queue.Full:
        with _lock:
            _stats["dropped"] += 1
    except Exception as exc:  # noqa: BLE001 - the shadow must never touch the answer
        _note_error(f"observe: {exc}")


def _ensure_worker() -> None:
    global _worker
    with _lock:
        if _worker is not None and _worker.is_alive():
            return
        _worker = threading.Thread(target=_run, name="mopple-shadow", daemon=True)
        _worker.start()


def _note_error(message: str) -> None:
    with _lock:
        _stats["errors"] += 1
        _stats["lastError"] = message[:300]


# ---------------------------------------------------------------- the worker

def _recall(query: str, subject: str, limit: int) -> dict[str, Any]:
    from .hoard_link import fam_know  # imported here: `local` never loads the family client for this

    return fam_know.recall(query, scope=scope_of(subject), kinds=["document"], limit=limit, timeout_s=CALL_TIMEOUT_S)


def _run() -> None:
    global _worker
    while True:
        try:
            job = _jobs.get(timeout=30)
        except queue.Empty:
            with _lock:
                if _jobs.empty():
                    _worker = None
                    return
            continue
        try:
            _process(job)
        except Exception as exc:  # noqa: BLE001
            _note_error(f"worker: {exc}")


def _process(job: dict[str, Any]) -> None:
    start = time.perf_counter()
    error: Optional[str] = None
    hits: list[dict[str, Any]] = []
    try:
        res = _recall(job["query"], job["subject"], max(job["k"] * 2, 10))
        if isinstance(res, dict) and res.get("ok"):
            body = res.get("result") if isinstance(res.get("result"), dict) else {}
            hits = [h for h in (body.get("hits") or []) if isinstance(h, dict)]
        else:
            res = res if isinstance(res, dict) else {}
            error = f"{res.get('kind') or 'error'}: {str(res.get('error') or 'no answer')[:200]}"
    except Exception as exc:  # noqa: BLE001
        error = f"exception: {str(exc)[:200]}"
    mopple_ms = round((time.perf_counter() - start) * 1000, 2)
    row = {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "query_sha": hashlib.sha256(job["query"].strip().lower().encode("utf-8")).hexdigest()[:12],
           "query_len": len(job["query"]), "subject": job["subject"], "lane": job.get("lane") or "subject", "k": job["k"],
           "local": _unique(job["local"]), "localMs": job["localMs"], "moppleMs": mopple_ms, "error": error}
    row.update(compare(job["local"], hits, job["inScope"]) if error is None else
               {"mopple": [], "mopplePassages": [], "overlap": None, "missingInMopple": [], "missingLocally": [],
                "unmapped": [], "outOfScope": []})
    row["local_recall"] = row["overlap"]
    with _lock:
        _stats["comparisons"] += 1
        _stats["lastAt"] = row["at"]
        _stats["reachable"] = error is None
        if error is None and row["overlap"] is not None:
            _stats["overlapSum"] += row["overlap"]
            _stats["overlapN"] += 1
        if error is not None:
            _stats["errors"] += 1
            _stats["lastError"] = error
    try:
        _append(Path(job["dataDir"]) / FILE_NAME, row)
    except OSError as exc:
        _note_error(f"file: {exc}")


def _append(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "ab") as f:
        f.write((json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8"))
    if path.stat().st_size > MAX_BYTES:
        lines = path.read_bytes().splitlines(keepends=True)[-KEEP_LINES:]
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(b"".join(lines))
        os.replace(tmp, path)


# ---------------------------------------------------------------- the status surface

def status(config: Any) -> dict[str, Any]:
    """Backend, effective backend, what the shadow has seen and what the `mopple` backend served since this process
    started (`servedByMopple`, `fallbacks`, `lastFallbackReason`, `lastMoppleMs`, `timeoutS`, ...)."""
    from . import mopple_read

    backend = getattr(config, "knowledge_backend", "local")
    invalid = getattr(config, "knowledge_backend_invalid", None)
    with _lock:
        n = _stats["overlapN"]
        out = {"backend": backend, "effectiveBackend": effective_backend(backend),
               "source": getattr(config, "knowledge_backend_source", "default"), "comparisons": _stats["comparisons"],
               "meanOverlap": round(_stats["overlapSum"] / n, 4) if n else None, "errors": _stats["errors"],
               "lastError": _stats["lastError"], "dropped": _stats["dropped"], "moppleReachable": _stats["reachable"],
               "lastComparisonAt": _stats["lastAt"]}
    out.update(mopple_read.summary())
    if invalid:
        out["note"] = f"unknown HYPATIA_KNOWLEDGE_BACKEND {invalid!r}: ignored, using {backend}"
    return out