"""The vector of a search query, without paying for providers that are not there.

The notebook search embeds every query to rerank the lexical candidates. Three providers can do it, tried in order:

1. ``mopple``: the family memory's embedder, through the hub. Used only when its model is the model of the vectors
   already stored for the scope (vectors of two models cannot be compared); its model is read with ``embed_status``
   and remembered for :data:`STATUS_TTL_S`.
2. ``borges``: the family embedder (the owner of the ``embed`` service), through the hub.
3. ``link``: this app's own Hoard Link embedding backend.

A provider that fails because it is *not there* (hub or app down, nothing resolved, connection refused, timeout) is
not asked again for :data:`COOLDOWN_S` seconds: the search goes on to the next one, or to the lexical ranking, in
milliseconds. A provider that answers with a real error (bad input, refused) is not put to rest. A success clears
its state. Before calling an app through the hub, the hub is asked whether the app runs, with a short
:data:`CONNECT_TIMEOUT_S` (the hub needs about two seconds to find out by itself that an app's port is closed);
the time a provider may take to compute the vector is a separate, longer :data:`EMBED_TIMEOUT_S`.

Query vectors are kept in a small LRU (:data:`CACHE_SIZE`) keyed by (model of the stored vectors, normalized text).
:func:`status` is what ``/api/health`` shows (``queryEmbedding``).
"""

from __future__ import annotations

import asyncio
import threading
import time
import unicodedata
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Any, Optional

from ..hoard_link import _famsvc, family
from ..hoard_link._hubclient import fetch

COOLDOWN_S = 60.0          # a provider that is not there is not asked again for this long
CONNECT_TIMEOUT_S = 0.5    # asking the hub whether an app runs (a local service)
EMBED_TIMEOUT_S = 20.0     # computing one query vector once the provider is known to be there
STATUS_TTL_S = 300.0       # how long the model a provider announced is trusted
RECENT_OK_S = 60.0         # a provider that answered this recently is called without asking the hub first
CACHE_SIZE = 256
PROVIDERS = ("mopple", "borges", "link")
_ERROR_CHARS = 160

#: hub failure kinds that mean "nobody there" (plus a timeout): these put a provider to rest
_DOWN_KINDS = frozenset(_famsvc.UNAVAILABLE) | {"timeout"}


class _Down(Exception):
    """The provider is not there: put it to rest for COOLDOWN_S."""


class _Refused(Exception):
    """The provider is there and answered with an error: report it, do not put it to rest."""


class _Skip(Exception):
    """The provider is there but cannot serve this query (another model than the stored vectors)."""


def _now() -> float:
    return time.monotonic()


def _wall(at_monotonic: Optional[float]) -> Optional[str]:
    if at_monotonic is None:
        return None
    moment = time.time() + (at_monotonic - _now())
    return datetime.fromtimestamp(moment, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


_lock = threading.Lock()
_state: dict[str, dict[str, Any]] = {}
_cache: "OrderedDict[tuple[str, str], tuple[Optional[str], list[float]]]" = OrderedDict()
_stats = {"hits": 0, "misses": 0}
_indexed_model: dict[str, Optional[str]] = {"model": None}


def reset() -> None:
    """Forget every provider state and cached vector (tests, or after changing the hub)."""
    with _lock:
        _state.clear()
        _cache.clear()
        _stats.update(hits=0, misses=0)
        _indexed_model["model"] = None


def _entry(name: str) -> dict[str, Any]:
    return _state.setdefault(name, {"failing_since": None, "last_error": "", "retry_at": None, "last_ok": None,
                                    "failures": 0, "model": None, "model_at": None, "skipped": ""})


def _resting(name: str) -> bool:
    with _lock:
        retry = _entry(name)["retry_at"]
    return retry is not None and _now() < retry


def _mark_down(name: str, error: str) -> None:
    now = _now()
    with _lock:
        e = _entry(name)
        if e["failing_since"] is None:
            e["failing_since"] = now
        e["last_error"] = (error or "unavailable")[:_ERROR_CHARS]
        e["retry_at"] = now + COOLDOWN_S
        e["failures"] += 1


def _mark_ok(name: str, model: Optional[str]) -> None:
    now = _now()
    with _lock:
        e = _entry(name)
        e.update(failing_since=None, last_error="", retry_at=None, failures=0, last_ok=now, skipped="")
        if model:
            e["model"], e["model_at"] = model, now


def _mark_refused(name: str, error: str) -> None:
    with _lock:
        _entry(name)["last_error"] = (error or "failed")[:_ERROR_CHARS]


def normalize(text: str) -> str:
    """The cache key of a query: NFC, whitespace collapsed (case kept: models are case sensitive)."""
    return " ".join(unicodedata.normalize("NFC", str(text or "")).split())


# ---------------------------------------------------------------- providers

def _owner_state(owner: str) -> str:
    """``running`` / ``down`` / ``hub_down`` / ``unknown``: what the hub says of an app, asked with a short timeout."""
    status, body = fetch(family._hub() + "/api/apps/" + owner, timeout=CONNECT_TIMEOUT_S, headers=family._headers())
    if status is None:
        return "hub_down"
    if status == 404:
        return "down"
    if status == 200 and isinstance(body, dict):
        if body.get("status_stale") or body.get("state") in (None, "unknown"):
            return "unknown"
        return "running" if body.get("state") == "running" else "down"
    return "unknown"


def _ask_hub(name: str, owner: str, tool: str, args: dict[str, Any]) -> Any:
    with _lock:
        last_ok = _entry(name)["last_ok"]
    if last_ok is None or _now() - last_ok > RECENT_OK_S:
        where = _owner_state(owner)
        if where == "hub_down":
            raise _Down("hub unreachable")
        if where == "down":
            raise _Down(f"{owner} is not running")
    res = _famsvc.call_tool(owner, tool, args, timeout_s=EMBED_TIMEOUT_S)
    if res.get("ok"):
        return res.get("data")
    error = str(res.get("error") or res.get("kind") or "failed")
    if res.get("kind") in _DOWN_KINDS or "embeddings_disabled" in error:
        raise _Down(error)
    raise _Refused(error)


def _one_vector(data: Any) -> tuple[Optional[str], list[float]]:
    if not isinstance(data, dict):
        raise _Refused("unexpected answer")
    vectors = data.get("vectors")
    vector = vectors[0] if isinstance(vectors, list) and vectors else data.get("vector")
    if not isinstance(vector, list) or not vector:
        raise _Refused("no vector in the answer")
    try:
        return (str(data.get("model") or "") or None), [float(x) for x in vector]
    except (TypeError, ValueError) as exc:
        raise _Refused("malformed vector") from exc


def _hub_embed(name: str, owner: str, text: str) -> tuple[Optional[str], list[float]]:
    return _one_vector(_ask_hub(name, owner, "embed_texts", {"texts": [text], "kind": "query", "normalize": True}))


def _mopple(services: Any, text: str, want: Optional[str]) -> tuple[Optional[str], list[float]]:
    now = _now()
    with _lock:
        e = _entry("mopple")
        known = e["model"] if e["model_at"] is not None and now - e["model_at"] < STATUS_TTL_S else None
    if known is None:
        data = _ask_hub("mopple", "mopple", "embed_status", {})
        if isinstance(data, dict) and str(data.get("state") or "ready") == "disabled":
            raise _Down("embeddings_disabled")
        known = str(data.get("model") or "") if isinstance(data, dict) else ""
        with _lock:
            e = _entry("mopple")
            e["model"], e["model_at"], e["last_ok"] = known or None, _now(), _now()
    if want and known != want:
        raise _Skip(f"its model ({known or 'unknown'}) is not the model of the indexed vectors ({want})")
    return _hub_embed("mopple", "mopple", text)


def _borges(services: Any, text: str, want: Optional[str]) -> tuple[Optional[str], list[float]]:
    return _hub_embed("borges", _famsvc.OWNERS.get("embed", "borges"), text)


def _is_unavailable(exc: BaseException) -> bool:
    name = type(exc).__name__
    if name == "Unavailable" or isinstance(exc, (asyncio.TimeoutError, TimeoutError, ConnectionError)):
        return True
    if name == "BackendError" and getattr(exc, "status", None) in (0, 502, 503, 504):
        return True
    return type(exc).__module__.startswith("httpx") and any(k in name for k in ("Connect", "Timeout", "Network"))


def _reachable(url: str) -> bool:
    """Does anything accept a TCP connection at the URL's host and port within CONNECT_TIMEOUT_S?"""
    import socket
    from urllib.parse import urlsplit

    parts = urlsplit(url)
    if not parts.hostname:
        return True  # nothing to check: let the Link decide
    port = parts.port or (443 if parts.scheme == "https" else 80)
    try:
        socket.create_connection((parts.hostname, port), timeout=CONNECT_TIMEOUT_S).close()
        return True
    except OSError:
        return False


def _link_has_nobody(link: Any) -> bool:
    """True when a real Hoard Link has no explicit embedding server, no recent Faustus registry, and neither
    Faustus nor Ollama accepts a connection: its resolution would only find that out after seconds of probing.
    Anything unexpected answers False (the Link then decides, as before)."""
    try:
        from ..hoard_link import Link
        from ..hoard_link._probes import OLLAMA_PORT

        if not isinstance(link, Link) or link.config.capability("embeddings").explicit:
            return False
        if link._known_registry() is not None:  # Faustus listed its servers moments ago: they may still answer
            return False
        targets = [*link.config.faustus_candidates(), f"http://127.0.0.1:{OLLAMA_PORT}"]
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(max_workers=len(targets)) as pool:
            return not any(pool.map(_reachable, targets))
    except Exception:  # noqa: BLE001
        return False


def _link(services: Any, text: str, want: Optional[str]) -> tuple[Optional[str], list[float]]:
    link_obj = services.link()
    if _link_has_nobody(link_obj):
        close = getattr(link_obj, "aclose", None)
        if close is not None:
            try:
                services.run_async(close())
            except Exception:  # noqa: BLE001 - closing an unused client must not hide the answer
                pass
        raise _Down("no embedding server answers (Faustus, Ollama)")

    async def run() -> tuple[Optional[str], list[list[float]]]:
        async with link_obj as link:
            res = await link.resolve("embeddings")
            if not getattr(res, "resolved", False):
                raise _Down(str(getattr(res, "reason", "") or "no embedding backend resolved"))
            return getattr(res, "model", None), list(await link.embed([text]))

    async def bounded() -> tuple[Optional[str], list[list[float]]]:
        return await asyncio.wait_for(run(), EMBED_TIMEOUT_S)

    try:
        model, vectors = services.run_async(bounded())
    except (_Down, _Refused):
        raise
    except Exception as exc:  # noqa: BLE001 - Unavailable, BackendError, transport errors
        detail = str(exc) or type(exc).__name__
        raise (_Down if _is_unavailable(exc) else _Refused)(detail) from exc
    if not vectors or not vectors[0]:
        raise _Refused("no vector in the answer")
    return model, [float(x) for x in vectors[0]]


_CALLS = {"mopple": "_mopple", "borges": "_borges", "link": "_link"}  # looked up at call time
#: a real error from these ends the chain (another model must not paper over it); mopple's does not
_STOP_ON_REFUSAL = frozenset({"borges", "link"})


def embed_query(services: Any, text: str, want: Optional[str] = None) -> tuple[Optional[str], list[float]]:
    """(model, vector) of one query. ``want`` is the model of the stored vectors (a provider known to use another
    model is skipped). Raises ``llm.NoModel`` when no provider can do it now."""
    from .llm import NoModel

    key = (want or "", normalize(text))
    with _lock:
        _indexed_model["model"] = want
        hit = _cache.get(key)
        if hit is not None:
            _cache.move_to_end(key)
            _stats["hits"] += 1
            return hit[0], list(hit[1])
        _stats["misses"] += 1
    reasons: list[str] = []
    for name in PROVIDERS:
        if _resting(name):
            with _lock:
                reasons.append(f"{name}: resting ({_entry(name)['last_error']})")
            continue
        try:
            model, vector = globals()[_CALLS[name]](services, text, want)
        except _Skip as exc:
            with _lock:
                _entry(name)["skipped"] = str(exc)
            reasons.append(f"{name}: {exc}")
            continue
        except _Down as exc:
            _mark_down(name, str(exc))
            reasons.append(f"{name}: {exc}")
            continue
        except _Refused as exc:
            _mark_refused(name, str(exc))
            reasons.append(f"{name}: {exc}")
            if name in _STOP_ON_REFUSAL:
                break
            continue
        _mark_ok(name, model)
        if not want or not model or model == want:
            with _lock:
                _cache[key] = (model, list(vector))
                _cache.move_to_end(key)
                while len(_cache) > CACHE_SIZE:
                    _cache.popitem(last=False)
        return model, vector
    raise NoModel("embeddings", "; ".join(reasons) or "no provider")


def status() -> dict[str, Any]:
    """Each provider's state (ok / resting / failing / skipped / untried), the cache and the timeouts."""
    now = _now()
    out = []
    with _lock:
        for name in PROVIDERS:
            e = _state.get(name)
            if e is None:
                out.append({"provider": name, "state": "untried"})
                continue
            resting = e["retry_at"] is not None and now < e["retry_at"]
            if e["failing_since"] is not None:
                state = "resting" if resting else "failing"
            else:
                state = "skipped" if e["skipped"] else "ok" if e["last_ok"] is not None else "untried"
            item: dict[str, Any] = {"provider": name, "state": state, "model": e["model"]}
            if e["failing_since"] is not None:
                item.update(failingSince=_wall(e["failing_since"]), lastError=e["last_error"],
                            nextRetry=_wall(e["retry_at"]), failures=e["failures"])
            elif e["last_error"]:
                item["lastError"] = e["last_error"]
            if e["skipped"]:
                item["note"] = e["skipped"]
            if e["last_ok"] is not None:
                item["lastOk"] = _wall(e["last_ok"])
            out.append(item)
        return {"providers": out, "indexedModel": _indexed_model["model"], "cooldownS": COOLDOWN_S,
                "connectTimeoutS": CONNECT_TIMEOUT_S, "embedTimeoutS": EMBED_TIMEOUT_S,
                "cache": {"size": len(_cache), "max": CACHE_SIZE, **_stats}}
