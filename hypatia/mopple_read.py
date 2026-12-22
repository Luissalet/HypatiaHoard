"""`knowledge_backend = mopple`: the library search ranked by Mopple's Hoard and answered from the local notebook.

Mopple ranks, Hypatia's own chunks answer. Mopple is asked in a background thread, in the subject's scope
(`hypatia:<subject id>`, documents only) and, when it supports it, in passage mode (`PASSAGE_PARAM` = `PASSAGE_VALUE`:
several passages of one document, repeated passages folded into one). A Mopple that refuses that argument, or answers
without saying it ranked passages, is asked again for documents (one cited passage each) and is not asked for passages
again for `PROBE_AGAIN_S`. Meanwhile only the cheap part of the local search runs: the scope and the lexical (FTS)
candidates.

Every hit carries the importer's locator `ord:N/chunk:<id>[/page:P]`: the chunk id is read from it and the passage is
loaded from the local database, in Mopple's order. Chunks that no longer exist, that belong to another source than the
hit's document, and documents outside the search's scope (subject, topic, chosen sources) are dropped; a passage that
Mopple folded from several documents is taken from the first of them in scope. When fewer than `k` passages are left
(usual in document mode), the answer is completed with the best lexical passages of the documents Mopple named. The
answer has exactly the local shape (`passages`, `note`, `scope`, `reranked` = false); `score` is Mopple's for the
passages it chose and the lexical one for the passages that complete them.

As soon as Mopple answers with at least one passage that hydrates within the scope, that answer is returned: the full
local search is never run. Its expensive step is embedding the query (seconds when the family embedder is down), so it
starts only when the local answer is needed: Mopple failed, took longer than `TIMEOUT_S`, found nothing, or
`MAX_IN_FLIGHT` questions are already waiting on it ("busy"). That local answer is then served and counted as a fallback
(not when it is empty too: then the empty answer counts as served). A blank query stays local (`localOnly`). At most
`MAX_IN_FLIGHT` Mopple questions run at once; a question that outlives its deadline ends on its own (the Hub call has
its own timeout) and its answer is dropped. Nothing here writes and no query text is kept.

Mopple's paged matching options are not used: on the 150 evaluation questions (Spanish and English, scoped to the
subject, passages, 5 hits) none matched the wanted passage better than the default recall (2026-12-09: default r@5
0.45 / 0.32; `match: all` alone, with `with_title` or with `prefix` and `match: phrase` found nothing for 147 to 150 of
150 questions; `match: text` 0.44 / 0.17 and with `prefix` 0.43 / 0.25, both about 60 % slower)."""

from __future__ import annotations

import re
import threading
import time
from typing import Any, Callable, Optional

from .mopple_shadow import scope_of, source_id_of

#: The argument of `mopple_recall` that asks for passages instead of documents, and its value. Mopple echoes it in
#: its answer (`{"granularity": "passage", "hits": [...]}`) when it ranked passages. Change it here only.
PASSAGE_PARAM = "granularity"
PASSAGE_VALUE = "passage"
TIMEOUT_S = 2.5         # longer than this (both calls together) and the local answer is served
PROBE_AGAIN_S = 600.0   # after Mopple refused passage mode, documents are asked for this long before trying again
MAX_IN_FLIGHT = 4       # Mopple questions running at once; past this the local answer is served ("busy")
MAX_LIMIT = 100         # Mopple's own maximum
THREAD_NAME = "hypatia-mopple-read"
_CHUNK_RE = re.compile(r"(?:^|/)chunk:(\d+)(?:/|$)")
_REFUSAL_WORDS = ("extra", "not permitted", "unsupported", "unknown", "unexpected")

_lock = threading.Lock()
_stats: dict[str, Any] = {}
_passages: dict[str, Any] = {}
_slots = threading.BoundedSemaphore(MAX_IN_FLIGHT)


def _reset() -> None:
    """Forget counters and what is known of Mopple's passage mode (tests)."""
    global _slots
    with _lock:
        _stats.clear()
        _stats.update({"servedByMopple": 0, "fallbacks": 0, "lastFallbackReason": None, "localOnly": 0,
                       "lastMoppleMs": None, "lastGranularity": None})
        _passages.clear()
        _passages.update({"supported": None, "at": 0.0})
        _slots = threading.BoundedSemaphore(MAX_IN_FLIGHT)


_reset()


def limit_for(k: int) -> int:
    """Hits asked of Mopple: room for the scope filters (topic, sources) that apply after it answers."""
    return min(MAX_LIMIT, max(3 * max(1, int(k)), 20))


def chunk_id_of(locator: Any) -> Optional[int]:
    """`ord:N/chunk:ID[/page:P]` -> ID."""
    m = _CHUNK_RE.search(locator) if isinstance(locator, str) else None
    return int(m.group(1)) if m else None


# ---------------------------------------------------------------- asking Mopple (background thread)

def _call(query: str, subject: str, limit: int, passages: bool, timeout_s: float) -> dict[str, Any]:
    from .hoard_link import fam_know  # imported here: `local` never loads the family client for this

    mode = {PASSAGE_PARAM: PASSAGE_VALUE} if passages else {}
    return fam_know.recall(query, scope=scope_of(subject), kinds=["document"], limit=limit, timeout_s=timeout_s, **mode)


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

# ---------------------------------------------------------------- the request side

def start(subject_id: str, query: str, k: int) -> dict[str, Any]:
    """Ask Mopple in a background thread; `finish` collects the answer. Never raises."""
    text = str(query or "").strip()
    if not text:
        return {"skip": True}
    slots = _slots
    if not slots.acquire(blocking=False):
        return {"error": "busy"}
    deadline = time.monotonic() + float(TIMEOUT_S)
    box: dict[str, Any] = {}
    done = threading.Event()

    def run() -> None:
        try:
            box["value"] = _ask(text, str(subject_id), limit_for(k), deadline)
        except BaseException as exc:  # noqa: BLE001 - handed to the request thread
            box["error"] = exc
        finally:
            slots.release()
            done.set()

    try:
        threading.Thread(target=run, name=THREAD_NAME, daemon=True).start()
    except Exception as exc:  # noqa: BLE001
        slots.release()
        return {"error": f"error: {type(exc).__name__}"}
    return {"done": done, "box": box, "deadline": deadline}


def search(services: Any, subject_id: str, query: str, *, topic: Optional[str] = None,
           source_ids: Optional[list[str]] = None, k: int) -> dict[str, Any]:
    """`retrieval.search` for the `mopple` backend (same arguments, same answer shape)."""
    from .notebook import retrieval

    pending = start(subject_id, query, k)
    scope = retrieval.resolve_scope(services, subject_id, topic, source_ids)
    lex = retrieval._fts(services, query, scope["sourceIds"], retrieval.FTS_CANDIDATES)  # cheap: milliseconds
    return finish(services, pending, query, scope, lex, lambda: retrieval.answer(services, query, scope, k, lex), k=k)


def finish(services: Any, pending: dict[str, Any], query: str, scope: dict[str, Any], lex: dict[int, float],
           local: Callable[[], dict[str, Any]], *, k: int) -> dict[str, Any]:
    """Mopple's answer in the local shape, or `local()` (the full local search, run only now) when Mopple cannot
    answer. Raises only what the local search itself raises."""
    try:
        reason, answer = _finish(services, pending, query, scope, lex, k)
    except Exception as exc:  # noqa: BLE001 - a bug here must never cost the search
        reason, answer = f"error: {type(exc).__name__}", None
    if reason == "localOnly":
        _count("localOnly")
        return local()
    if answer is not None:
        _served(answer.pop("_granularity"))
        return answer
    result = local()
    if reason == "empty" and not result.get("passages"):  # nothing anywhere: the (empty) answer is served
        _served(None)
        return result
    with _lock:
        _stats["fallbacks"] += 1
        _stats["lastFallbackReason"] = reason
    return result


def _finish(services: Any, pending: dict[str, Any], query: str, scope: dict[str, Any], lex: dict[int, float],
            k: int) -> tuple[Optional[str], Optional[dict[str, Any]]]:
    if pending.get("skip"):
        return "localOnly", None
    if pending.get("error"):
        return pending["error"], None
    if not pending["done"].wait(max(0.0, pending["deadline"] - time.monotonic())):
        return "timeout", None
    box = pending["box"]
    if "error" in box:
        return f"error: {type(box['error']).__name__}", None
    envelope, granularity, mopple_ms = box["value"]
    with _lock:
        _stats["lastMoppleMs"] = mopple_ms
    if not isinstance(envelope, dict):
        return "error: bad_envelope", None
    if not envelope.get("ok"):
        return "error: " + str(envelope.get("kind") or "error")[:120], None
    hits = [h for h in (_body(envelope).get("hits") or []) if isinstance(h, dict)]
    answer = answer_from_hits(services, query, scope, hits, k, lex)
    if not answer["passages"]:
        return "empty", None
    answer["_granularity"] = granularity
    return None, answer


def answer_from_hits(services: Any, query: str, scope: dict[str, Any], hits: list[dict[str, Any]], k: int,
                     lex: Optional[dict[int, float]] = None) -> dict[str, Any]:
    """Mopple's hits translated to local passages (see the module docstring), in the local answer's shape. Empty
    `passages` when no hit hydrates within the scope (the caller then needs the local answer)."""
    from .notebook import retrieval
    from .notebook.schema import rows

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
    wanted = list(dict.fromkeys([cid for _, cid, _ in picks] + list(lex or {})))
    owner: dict[int, str] = {}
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
    if chosen and len(chosen) < k:  # completed only around a real Mopple passage, never instead of one
        named = set(documents)
        known = {cid: s for cid, s in (lex or {}).items() if owner.get(cid) in named}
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
    return {"passages": passages, "note": retrieval.search_note(scope, passages), "scope": scope, "reranked": False,
            "wordsOnly": None}


def _count(key: str) -> None:
    with _lock:
        _stats[key] += 1


def _served(granularity: Optional[str]) -> None:
    with _lock:
        _stats["servedByMopple"] += 1
        if granularity:
            _stats["lastGranularity"] = granularity


def summary() -> dict[str, Any]:
    """The counters of the `mopple` backend since this process started (for the health block)."""
    with _lock:
        return {**_stats, "timeoutS": TIMEOUT_S, "passageMode": _passages["supported"]}


__all__ = ["PASSAGE_PARAM", "PASSAGE_VALUE", "TIMEOUT_S", "MAX_IN_FLIGHT", "search", "start", "finish",
           "answer_from_hits", "chunk_id_of", "refuses_passages", "limit_for", "summary"]