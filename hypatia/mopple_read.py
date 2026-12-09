"""`knowledge_backend = mopple`: the library search ranked by Mopple's Hoard and answered from the local notebook.

Mopple ranks, Hypatia's own chunks answer. Mopple is asked in the background while the local search runs (the local
answer is the fallback), in the subject's scope (`hypatia:<subject id>`, documents only) and, when it supports it, in
passage mode (`PASSAGE_PARAM` = `PASSAGE_VALUE`: several passages of one document, repeated passages folded into one).
A Mopple that refuses that argument, or answers without saying it ranked passages, is asked again for documents (one
cited passage each) and is not asked for passages again for `PROBE_AGAIN_S`.

Every hit carries the importer's locator `ord:N/chunk:<id>[/page:P]`: the chunk id is read from it and the passage is
loaded from the local database, in Mopple's order. Chunks that no longer exist, that belong to another source than the
hit's document, and documents outside the search's scope (subject, topic, chosen sources) are dropped; a passage that
Mopple folded from several documents is taken from the first of them in scope. When fewer than `k` passages are left
(usual in document mode), the answer is completed with the best local passages of the documents Mopple named: first
from the scores the local search already computed, then from a lexical search over those documents (no second
embedding of the query).
The answer has exactly the local shape (`passages`, `note`, `scope`, `reranked`); `score` is Mopple's for the passages
it chose and the local one for the passages that complete them.

The local answer is served instead, and counted as a fallback, when Mopple fails, takes longer than `TIMEOUT_S` or
finds nothing where the local search finds something. A blank query stays local (`localOnly`). Nothing here writes and
no query text is kept."""

from __future__ import annotations

import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from typing import Any, Optional

from .mopple_shadow import scope_of, source_id_of

#: The argument of `mopple_recall` that asks for passages instead of documents, and its value. Mopple echoes it in
#: its answer (`{"granularity": "passage", "hits": [...]}`) when it ranked passages. Change it here only.
PASSAGE_PARAM = "granularity"
PASSAGE_VALUE = "passage"
TIMEOUT_S = 2.5         # longer than this (both calls together) and the local answer is served
PROBE_AGAIN_S = 600.0   # after Mopple refused passage mode, documents are asked for this long before trying again
WORKERS = 4
MAX_LIMIT = 100         # Mopple's own maximum
_CHUNK_RE = re.compile(r"(?:^|/)chunk:(\d+)(?:/|$)")
_REFUSAL_WORDS = ("extra", "not permitted", "unsupported", "unknown", "unexpected")

_lock = threading.Lock()
_pool: Optional[ThreadPoolExecutor] = None
_stats: dict[str, Any] = {}
_passages: dict[str, Any] = {}


def _reset() -> None:
    """Forget counters and what is known of Mopple's passage mode (tests)."""
    with _lock:
        _stats.clear()
        _stats.update({"servedByMopple": 0, "fallbacks": 0, "lastFallbackReason": None, "localOnly": 0,
                       "lastMoppleMs": None, "lastGranularity": None})
        _passages.clear()
        _passages.update({"supported": None, "at": 0.0})


_reset()


def limit_for(k: int) -> int:
    """Hits asked of Mopple: room for the scope filters (topic, sources) that apply after it answers."""
    return min(MAX_LIMIT, max(3 * max(1, int(k)), 20))


def chunk_id_of(locator: Any) -> Optional[int]:
    """`ord:N/chunk:ID[/page:P]` -> ID."""
    m = _CHUNK_RE.search(locator) if isinstance(locator, str) else None
    return int(m.group(1)) if m else None


# ---------------------------------------------------------------- asking Mopple (worker thread)

def _call(query: str, subject: str, limit: int, passages: bool, timeout_s: float) -> dict[str, Any]:
    from .hoard_link import fam_know  # imported here: `local` never loads the family client for this

    scope = scope_of(subject)
    if not passages:
        return fam_know.recall(query, scope=scope, kinds=["document"], limit=limit, timeout_s=timeout_s)
    args = {"query": query, "scope": scope, "kinds": ["document"], "limit": limit, PASSAGE_PARAM: PASSAGE_VALUE}
    return fam_know._read("recall", args, timeout_s)  # recall() has no slot for the passage argument


def refuses_passages(envelope: Any) -> bool:
    """Did Mopple refuse the passage argument (an older Mopple), rather than fail for another reason?"""
    if not isinstance(envelope, dict) or envelope.get("ok"):
        return False
    text = f"{envelope.get('error') or ''} {envelope.get('detail') or ''}".lower()
    return PASSAGE_PARAM.lower() in text and any(word in text for word in _REFUSAL_WORDS)


def _body(envelope: Any) -> dict[str, Any]:
    body = envelope.get("result") if isinstance(envelope, dict) else None
    return body if isinstance(body, dict) else {}


def _wants_passages() -> bool:
    with _lock:
        return _passages["supported"] is not False or time.monotonic() - _passages["at"] >= PROBE_AGAIN_S


def _note_passages(supported: bool) -> None:
    with _lock:
        _passages["supported"], _passages["at"] = supported, time.monotonic()


def _ask(query: str, subject: str, limit: int, deadline: float) -> tuple[Any, str, float]:
    started = time.perf_counter()
    left = lambda: max(0.1, deadline - time.monotonic())  # noqa: E731
    granularity = "document"
    if _wants_passages():
        envelope = _call(query, subject, limit, True, left())
        if refuses_passages(envelope):
            _note_passages(False)
            envelope = _call(query, subject, limit, False, left())
        elif isinstance(envelope, dict) and envelope.get("ok"):
            if _body(envelope).get(PASSAGE_PARAM) == PASSAGE_VALUE:
                granularity = "passage"
            _note_passages(granularity == "passage")  # an answer without the marker ignored the argument
    else:
        envelope = _call(query, subject, limit, False, left())
    return envelope, granularity, round((time.perf_counter() - started) * 1000, 1)


def _executor() -> ThreadPoolExecutor:
    global _pool
    with _lock:
        if _pool is None:
            _pool = ThreadPoolExecutor(max_workers=WORKERS, thread_name_prefix="hypatia-mopple-read")
        return _pool


# ---------------------------------------------------------------- the request side

def start(subject_id: str, query: str, k: int) -> dict[str, Any]:
    """Ask Mopple in the background; `finish` collects the answer. Never raises."""
    text = str(query or "").strip()
    if not text:
        return {"skip": True}
    deadline = time.monotonic() + float(TIMEOUT_S)
    try:
        future = _executor().submit(_ask, text, str(subject_id), limit_for(k), deadline)
    except Exception as exc:  # noqa: BLE001
        return {"error": f"error: {type(exc).__name__}"}
    return {"future": future, "deadline": deadline}


def finish(services: Any, pending: dict[str, Any], query: str, local: dict[str, Any], *, k: int,
           local_scores: Optional[dict[int, float]] = None) -> dict[str, Any]:
    """Mopple's answer in the local shape, or `local` (already computed, with its chunk scores `local_scores`) when
    Mopple cannot answer. Never raises."""
    try:
        return _finish(services, pending, query, local, k, local_scores or {})
    except Exception as exc:  # noqa: BLE001 - a bug here must never cost the search
        return _fallback(local, f"error: {type(exc).__name__}")


def _finish(services: Any, pending: dict[str, Any], query: str, local: dict[str, Any], k: int,
            local_scores: dict[int, float]) -> dict[str, Any]:
    if pending.get("skip"):
        _count("localOnly")
        return local
    if pending.get("error"):
        return _fallback(local, pending["error"])
    future = pending["future"]
    try:
        envelope, granularity, mopple_ms = future.result(timeout=max(0.0, pending["deadline"] - time.monotonic()))
    except FutureTimeout:
        future.cancel()
        return _fallback(local, "timeout")
    except Exception as exc:  # noqa: BLE001
        return _fallback(local, f"error: {type(exc).__name__}")
    with _lock:
        _stats["lastMoppleMs"] = mopple_ms
    if not isinstance(envelope, dict):
        return _fallback(local, "error: bad_envelope")
    if not envelope.get("ok"):
        return _fallback(local, "error: " + str(envelope.get("kind") or "error")[:120])
    hits = [h for h in (_body(envelope).get("hits") or []) if isinstance(h, dict)]
    answer = answer_from_hits(services, query, local, hits, k, local_scores)
    if not answer["passages"] and local.get("passages"):
        return _fallback(local, "empty")
    with _lock:
        _stats["servedByMopple"] += 1
        _stats["lastGranularity"] = granularity
    return answer


def answer_from_hits(services: Any, query: str, local: dict[str, Any], hits: list[dict[str, Any]],
                     k: int, local_scores: Optional[dict[int, float]] = None) -> dict[str, Any]:
    """Mopple's hits translated to local passages (see the module docstring), in the local answer's shape."""
    from .notebook import retrieval
    from .notebook.schema import rows

    scope = local["scope"]
    in_scope = set(scope.get("sourceIds") or [])
    k = max(1, int(k))
    picks: list[tuple[str, int, float]] = []
    documents: list[str] = []
    for hit in hits:
        candidates = [(hit.get("uri"), hit.get("locator"))]
        candidates += [(o.get("uri"), o.get("locator")) for o in (hit.get("also_in") or []) if isinstance(o, dict)]
        for uri, locator in candidates:
            sid = source_id_of(uri)
            if sid is None or sid not in in_scope:
                continue
            if sid not in documents:
                documents.append(sid)
            cid = chunk_id_of(locator)
            if cid is not None:
                try:
                    score = round(float(hit.get("score") or 0.0), 4)
                except (TypeError, ValueError):
                    score = 0.0
                picks.append((sid, cid, score))
            break
    owner: dict[int, str] = {}
    wanted = list(dict.fromkeys(cid for _, cid, _ in picks))
    wanted += [cid for cid in (local_scores or {}) if cid not in set(wanted)]
    for start_at in range(0, len(wanted), 500):
        part = wanted[start_at:start_at + 500]
        for r in rows(services, f"SELECT id, source_id FROM chunks WHERE id IN ({','.join('?' * len(part))})", part):
            owner[r["id"]] = r["source_id"]
    chosen: dict[int, float] = {}
    for sid, cid, score in picks:
        if len(chosen) >= k:
            break
        if owner.get(cid) == sid and cid not in chosen:
            chosen[cid] = score
    if len(chosen) < k and documents:
        named = set(documents)
        known = {cid: s for cid, s in (local_scores or {}).items() if owner.get(cid) in named}
        for scores in (known, None):
            if scores is None:  # still short: a lexical search over the named documents only
                scores = retrieval._fts(services, query, documents, retrieval.FTS_CANDIDATES)
            for cid, score in sorted(scores.items(), key=lambda kv: kv[1], reverse=True):
                if len(chosen) >= k:
                    break
                if cid not in chosen:
                    chosen[cid] = round(score, 4)
            if len(chosen) >= k:
                break
    passages = retrieval.load_passages(services, list(chosen))
    for p in passages:
        p["score"] = chosen.get(p["chunkId"], 0.0)
    return {"passages": passages, "note": retrieval.search_note(scope, passages), "scope": scope,
            "reranked": local.get("reranked", False)}


def _count(key: str) -> None:
    with _lock:
        _stats[key] += 1


def _fallback(local: dict[str, Any], reason: str) -> dict[str, Any]:
    with _lock:
        _stats["fallbacks"] += 1
        _stats["lastFallbackReason"] = reason
    return local


def summary() -> dict[str, Any]:
    """The counters of the `mopple` backend since this process started (for the health block)."""
    with _lock:
        return {**_stats, "timeoutS": TIMEOUT_S, "passageMode": _passages["supported"]}


__all__ = ["PASSAGE_PARAM", "PASSAGE_VALUE", "TIMEOUT_S", "start", "finish", "answer_from_hits", "chunk_id_of",
           "refuses_passages", "limit_for", "summary"]