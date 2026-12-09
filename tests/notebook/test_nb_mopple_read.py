"""The library search with `knowledge_backend = mopple`: Mopple ranks, the local chunks answer in the local shape and
the local answer is the fallback, computed only when needed. Mopple is faked (`mopple_read._call`): no network, no Hub.
Every test ends with no Mopple question thread left alive."""

from __future__ import annotations

import threading
import time
from urllib.parse import quote

import pytest

from hypatia import mopple_read as mr
from hypatia import mopple_shadow as ms
from hypatia.notebook import retrieval, sources
from hypatia.notebook.schema import rows

QUERY = "perceptr\u00f3n neuronales"
WIDE = "perceptr\u00f3n neuronales convolucionales recurrentes redes"
REFUSAL = {"ok": False, "via": "mopple", "kind": "tool_error",
           "error": "1 validation error for Recall\ngranularity\n  Extra inputs are not permitted [type=extra_forbidden]"}


def reader_threads():
    return [t for t in threading.enumerate() if t.name == mr.THREAD_NAME and t.is_alive()]


@pytest.fixture(autouse=True)
def clean():
    ms._reset()
    mr._reset()
    yield
    end = time.monotonic() + 3.0
    while reader_threads() and time.monotonic() < end:
        time.sleep(0.01)
    assert reader_threads() == []                                   # no question thread outlives its test
    ms._reset()
    mr._reset()


def doc_uri(sid: str) -> str:
    # The importer's rule, written out independently of the module under test.
    return "hoard://hypatia/document/" + quote(str(sid), safe="")


def hit(sid, cid, *, ord_=0, page=None, score=0.5, also_in=None):
    locator = f"ord:{ord_}/chunk:{cid}" + (f"/page:{page}" if page else "")
    out = {"uri": doc_uri(sid), "kind": "document", "title": "x", "locator": locator, "score": score, "snippet": "x"}
    if also_in is not None:
        out["also_in"] = also_in
    return out


class FakeMopple:
    """`passage_hits` answers passage mode (None: an older Mopple that answers documents and ignores the argument),
    `document_hits` answers document mode; `refuses` rejects the passage argument like a strict older Mopple."""

    def __init__(self, passage_hits=None, document_hits=None, *, refuses=False, envelope=None, raises=None, gate=None):
        self.passage_hits, self.document_hits, self.refuses = passage_hits, document_hits, refuses
        self.envelope, self.raises, self.gate = envelope, raises, gate
        self.calls: list[dict] = []

    def __call__(self, query, subject, limit, passages, timeout_s):
        self.calls.append({"query": query, "subject": subject, "limit": limit, "passages": passages, "timeout_s": timeout_s})
        if self.gate is not None:
            self.gate.wait(5)
        if self.raises is not None:
            raise self.raises
        if self.envelope is not None:
            return self.envelope
        if passages and self.refuses:
            return REFUSAL
        if passages and self.passage_hits is not None:
            return {"ok": True, "via": "mopple", "result": {"hits": self.passage_hits, "granularity": "passage"}}
        return {"ok": True, "via": "mopple", "result": {"hits": self.document_hits or []}}


def use(monkeypatch, svc, fake, backend="mopple"):
    monkeypatch.setattr(mr, "_call", fake)
    svc.config.knowledge_backend = backend


def local_answer(svc, query=QUERY, **kw):
    svc.config.knowledge_backend = "local"
    return retrieval.search(svc, "sub1", query, **kw)


def search(svc, query=QUERY, **kw):
    svc.config.knowledge_backend = "mopple"
    return retrieval.search(svc, "sub1", query, **kw)


def chunks_of(svc):
    """{source id: [chunk ids in document order]}."""
    out: dict[str, list[int]] = {}
    for r in rows(svc, "SELECT id, source_id FROM chunks ORDER BY source_id, ord"):
        out.setdefault(r["source_id"], []).append(r["id"])
    return out


def ids(found):
    return [p["chunkId"] for p in found["passages"]]


def source(svc, filename):
    return next(s["id"] for s in sources.list_sources(svc, "sub1") if s["filename"] == filename)


def status(svc):
    return ms.status(svc.config)


def test_same_shape_in_mopple_order(indexed, monkeypatch):
    local = local_answer(indexed, WIDE)
    assert len(local["passages"]) >= 2
    by_chunk = {p["chunkId"]: p for p in local["passages"]}
    order = ids(local)[::-1]
    fake = FakeMopple([hit(by_chunk[c]["sourceId"], c, score=0.9 - i / 100) for i, c in enumerate(order)])
    use(monkeypatch, indexed, fake)
    answer = search(indexed, WIDE)
    assert set(answer) == set(local) and answer["scope"] == local["scope"] and answer["note"] == local["note"]
    assert answer["reranked"] is False                                           # no vector rerank: never computed
    assert ids(answer) == order                                                   # Mopple's order, not the local one
    for n, p in enumerate(answer["passages"], start=1):
        twin = by_chunk[p["chunkId"]]
        assert set(p) == set(twin) and p["n"] == n
        assert {k: v for k, v in p.items() if k not in ("n", "score")} == {k: v for k, v in twin.items() if k not in ("n", "score")}
        assert retrieval.public_passage(p).keys() == retrieval.public_passage(twin).keys()
    assert answer["passages"][0]["score"] == 0.9
    assert len(fake.calls) == 1
    call = fake.calls[0]
    assert call["passages"] is True and call["subject"] == "sub1" and call["query"] == WIDE and 0 < call["timeout_s"] <= mr.TIMEOUT_S
    assert call["limit"] == mr.limit_for(retrieval.DEFAULT_K)
    st = status(indexed)
    assert st["effectiveBackend"] == "mopple" and st["servedByMopple"] == 1 and st["fallbacks"] == 0
    assert st["lastFallbackReason"] is None and st["lastMoppleMs"] is not None and st["lastGranularity"] == "passage"
    assert st["passageMode"] is True and st["comparisons"] == 0
    assert not (indexed.config.data_dir / ms.FILE_NAME).exists()                 # no shadow comparison in this mode

def test_hydration_by_chunk_id_and_unknown_ids_drop(indexed, monkeypatch):
    pdf, md = source(indexed, "Tema 1- Perceptr\u00f3n.pdf"), source(indexed, "resumen.md")
    chunks = chunks_of(indexed)
    good = chunks[pdf][-1]
    hits = [hit(pdf, 999999),                                   # no such chunk
            hit(md, chunks[pdf][0]),                            # a chunk of another source than the hit's
            {"uri": doc_uri("no-such-source"), "locator": f"ord:0/chunk:{good}"},
            {"uri": "hoard://other/document/x", "locator": f"ord:0/chunk:{good}"},
            {"uri": doc_uri(pdf)},                              # no locator
            hit(pdf, good, ord_=5, page=77), hit(pdf, good)]    # the page comes from the database, not the locator
    use(monkeypatch, indexed, FakeMopple(hits))
    answer = search(indexed, k=1)
    assert ids(answer) == [good]
    real_page = rows(indexed, "SELECT page FROM chunks WHERE id=?", [good])[0]["page"]
    assert answer["passages"][0]["page"] == real_page and answer["passages"][0]["sourceId"] == pdf
    assert mr.chunk_id_of("ord:7/chunk:123/page:4") == 123 and mr.chunk_id_of("ord:0/chunk:5") == 5
    assert mr.chunk_id_of("ord:3") is None and mr.chunk_id_of(None) is None and mr.chunk_id_of("chunk:x") is None


def test_topic_and_source_ids_are_respected(indexed, monkeypatch):
    pdf, md = source(indexed, "Tema 1- Perceptr\u00f3n.pdf"), source(indexed, "resumen.md")
    chunks = chunks_of(indexed)
    use(monkeypatch, indexed, FakeMopple([hit(pdf, chunks[pdf][0]), hit(md, chunks[md][0])]))
    only_md = search(indexed, source_ids=[md], k=1)
    assert ids(only_md) == [chunks[md][0]] and only_md["scope"]["sourceIds"] == [md]
    topic = search(indexed, topic="t1", k=1)                    # Tema 1 is the PDF
    assert ids(topic) == [chunks[pdf][0]]
    wide = search(indexed, k=2)
    assert ids(wide) == [chunks[pdf][0], chunks[md][0]]
    for found in (only_md, topic, wide):
        assert {p["sourceId"] for p in found["passages"]} <= set(found["scope"]["sourceIds"])


def test_a_folded_passage_is_taken_from_a_document_in_scope(indexed, monkeypatch):
    pdf, md = source(indexed, "Tema 1- Perceptr\u00f3n.pdf"), source(indexed, "resumen.md")
    chunks = chunks_of(indexed)
    folded = hit(pdf, chunks[pdf][0], also_in=[{"uri": doc_uri(md), "locator": f"ord:0/chunk:{chunks[md][-1]}"}])
    use(monkeypatch, indexed, FakeMopple([folded]))
    assert ids(search(indexed, source_ids=[md], k=1)) == [chunks[md][-1]]
    assert ids(search(indexed, k=1)) == [chunks[pdf][0]]


@pytest.mark.parametrize("older", ["refuses", "ignores"])
def test_document_mode_when_passages_are_not_supported(indexed, monkeypatch, older):
    md = source(indexed, "resumen.md")
    chunks = chunks_of(indexed)
    cited = chunks[md][-1]
    query = "convolucionales recurrentes"
    fake = FakeMopple(None, [hit(md, cited)], refuses=older == "refuses")
    use(monkeypatch, indexed, fake)
    answer = search(indexed, query, k=3)
    assert ids(answer)[0] == cited                               # the passage Mopple cited first
    assert {p["sourceId"] for p in answer["passages"]} == {md}   # completed with local passages of that document only
    best_local = [c for c in ids(local_answer(indexed, query, source_ids=[md], k=3)) if c != cited]
    assert ids(answer)[1:] == best_local[:len(ids(answer)) - 1] and len(ids(answer)) == 1 + len(best_local[:2])
    assert [c["passages"] for c in fake.calls] == ([True, False] if older == "refuses" else [True])
    st = status(indexed)
    assert st["servedByMopple"] == 1 and st["lastGranularity"] == "document" and st["passageMode"] is False
    fake.calls.clear()
    search(indexed, query, k=3)                                  # not asked for passages again for a while
    assert [c["passages"] for c in fake.calls] == [False]
    monkeypatch.setattr(mr, "PROBE_AGAIN_S", 0.0)
    fake.calls.clear()
    search(indexed, query, k=3)
    assert fake.calls[0]["passages"] is True


def test_too_few_passages_are_completed_with_local_ones(indexed, monkeypatch):
    pdf = source(indexed, "Tema 1- Perceptr\u00f3n.pdf")
    chunks = chunks_of(indexed)
    assert len(chunks[pdf]) >= 2
    cited = chunks[pdf][-1]
    use(monkeypatch, indexed, FakeMopple([hit(pdf, cited), hit(pdf, 999999)]))
    answer = search(indexed, k=len(chunks[pdf]))
    assert ids(answer)[0] == cited and len(ids(answer)) > 1 and len(set(ids(answer))) == len(ids(answer))
    assert {p["sourceId"] for p in answer["passages"]} == {pdf}
    assert status(indexed)["lastGranularity"] == "passage"

@pytest.mark.parametrize("fake,reason", [
    (FakeMopple(envelope={"ok": False, "kind": "hub_down", "error": "no hub", "via": "mopple"}), "error: hub_down"),
    (FakeMopple(None, [], refuses=True), "empty"),
    (FakeMopple(raises=RuntimeError("boom")), "error: RuntimeError"),
    (FakeMopple(envelope=["not", "a", "dict"]), "error: bad_envelope"),
    (FakeMopple([]), "empty"),
    (FakeMopple([{"uri": doc_uri("gone"), "locator": "ord:0/chunk:999999"}]), "empty"),
])
def test_fallbacks_serve_the_local_answer(indexed, monkeypatch, fake, reason):
    local = local_answer(indexed)
    assert local["passages"]
    use(monkeypatch, indexed, fake)
    assert search(indexed) == local
    st = status(indexed)
    assert st["fallbacks"] == 1 and st["lastFallbackReason"] == reason and st["servedByMopple"] == 0


def test_a_document_mode_failure_after_a_refusal_falls_back(indexed, monkeypatch):
    local = local_answer(indexed)
    answers = iter([REFUSAL, {"ok": False, "kind": "app_down", "error": "down", "via": "mopple"}])
    use(monkeypatch, indexed, lambda *a: next(answers))
    assert search(indexed) == local
    assert status(indexed)["lastFallbackReason"] == "error: app_down"


def test_a_slow_mopple_falls_back_within_the_threshold(indexed, monkeypatch):
    local = local_answer(indexed)
    gate = threading.Event()
    use(monkeypatch, indexed, FakeMopple([hit("x", 1)], gate=gate))
    monkeypatch.setattr(mr, "TIMEOUT_S", 0.2)
    started = time.perf_counter()
    assert search(indexed) == local
    assert time.perf_counter() - started < 1.5
    gate.set()
    st = status(indexed)
    assert st["fallbacks"] == 1 and st["lastFallbackReason"] == "timeout" and st["timeoutS"] == 0.2
    assert st["lastMoppleMs"] is None


def test_nothing_anywhere_is_served_not_a_fallback(indexed, monkeypatch):
    local = local_answer(indexed, "zzzqqq")
    assert local["passages"] == []
    use(monkeypatch, indexed, FakeMopple([]))
    assert search(indexed, "zzzqqq") == local
    st = status(indexed)
    assert st["servedByMopple"] == 1 and st["fallbacks"] == 0


def test_a_blank_query_stays_local(indexed, monkeypatch):
    fake = FakeMopple([hit("x", 1)])
    use(monkeypatch, indexed, fake)
    local = local_answer(indexed, "  ")
    assert search(indexed, "  ") == local and fake.calls == []
    st = status(indexed)
    assert st["localOnly"] == 1 and st["fallbacks"] == 0 and st["servedByMopple"] == 0


def test_local_and_shadow_never_use_the_reader(indexed, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("only the mopple backend reads through mopple_read")
    monkeypatch.setattr(mr, "_call", boom)
    observed = []
    monkeypatch.setattr(ms, "observe", lambda *a, **k: observed.append(a[1]))  # no worker thread left behind
    baseline = local_answer(indexed)
    indexed.config.knowledge_backend = "shadow"
    assert retrieval.search(indexed, "sub1", QUERY) == baseline and observed == ["sub1"]
    indexed.config.knowledge_backend = "local"
    assert retrieval.search(indexed, "sub1", QUERY) == baseline
    st = status(indexed)
    assert st["servedByMopple"] == st["fallbacks"] == st["localOnly"] == 0 and st["lastMoppleMs"] is None


def test_the_passage_argument_is_sent_only_in_passage_mode(monkeypatch):
    from hypatia.hoard_link import fam_know

    seen = {}

    def fake_read(*args, **kwargs):
        raise AssertionError("the private reader must not be used")

    def fake_recall(query, scope=None, kinds=None, as_of=None, limit=10, *, granularity=None, timeout_s=30, **rest):
        seen["recall"] = {"query": query, "scope": scope, "kinds": kinds, "limit": limit, "granularity": granularity, "t": timeout_s, **rest}
        return {"ok": True}

    monkeypatch.setattr(fam_know, "_read", fake_read)
    monkeypatch.setattr(fam_know, "recall", fake_recall)
    scope = {"sphere": "personal", "project": "hypatia:sub1"}
    mr._call("q", "sub1", 24, True, 2.0)
    assert seen["recall"] == {"query": "q", "scope": scope, "kinds": ["document"], "limit": 24, "granularity": mr.PASSAGE_VALUE, "t": 2.0}
    mr._call("q", "sub1", 24, False, 2.0)
    assert seen["recall"] == {"query": "q", "scope": scope, "kinds": ["document"], "limit": 24, "granularity": None, "t": 2.0}
    assert mr.refuses_passages(REFUSAL)
    assert not mr.refuses_passages({"ok": False, "kind": "hub_down", "error": "hub unreachable"})
    assert not mr.refuses_passages({"ok": True}) and not mr.refuses_passages(None)


def test_health_block_names(client):
    block = client.get("/api/health").json()["knowledgeBackend"]
    for key in ("servedByMopple", "fallbacks", "lastFallbackReason", "lastMoppleMs", "timeoutS"):
        assert key in block
    assert block["timeoutS"] == 2.5 and block["servedByMopple"] == 0 and block["fallbacks"] == 0

def slow_vectors(monkeypatch, delay):
    """The expensive part of the local search (embedding the query, vector scores), slowed down and counted."""
    calls = []
    real = retrieval._vectors

    def slow(*a, **k):
        calls.append(1)
        time.sleep(delay)
        return real(*a, **k)
    monkeypatch.setattr(retrieval, "_vectors", slow)
    return calls


def test_a_fast_mopple_does_not_wait_for_the_local_search(indexed, monkeypatch):
    local = local_answer(indexed, WIDE)
    by_chunk = {p["chunkId"]: p for p in local["passages"]}
    vectors = slow_vectors(monkeypatch, 2.0)
    use(monkeypatch, indexed, FakeMopple([hit(by_chunk[c]["sourceId"], c) for c in ids(local)[:2]]))
    started = time.perf_counter()
    answer = search(indexed, WIDE)
    assert time.perf_counter() - started < 1.0 and vectors == []     # the slow part never ran
    assert ids(answer)[:2] == ids(local)[:2] and len(ids(answer)) == len(ids(local))
    assert status(indexed)["servedByMopple"] == 1


@pytest.mark.parametrize("fake,reason", [
    (FakeMopple(envelope={"ok": False, "kind": "hub_down", "error": "no hub", "via": "mopple"}), "error: hub_down"),
    (FakeMopple([]), "empty"),
])
def test_fallbacks_run_the_full_local_search(indexed, monkeypatch, fake, reason):
    local = local_answer(indexed)
    vectors = slow_vectors(monkeypatch, 0.05)
    use(monkeypatch, indexed, fake)
    assert search(indexed) == local and vectors == [1]
    assert status(indexed)["lastFallbackReason"] == reason


def test_too_many_questions_in_flight_serve_the_local_answer(indexed, monkeypatch):
    local = local_answer(indexed)
    gate = threading.Event()
    fake = FakeMopple([hit("x", 1)], gate=gate)
    use(monkeypatch, indexed, fake)
    monkeypatch.setattr(mr, "TIMEOUT_S", 0.1)
    monkeypatch.setattr(mr, "_slots", threading.BoundedSemaphore(1))
    assert search(indexed) == local                                  # times out; its question is still in flight
    assert search(indexed) == local and len(fake.calls) == 1          # no free slot: not asked at all
    assert status(indexed)["lastFallbackReason"] == "busy" and status(indexed)["fallbacks"] == 2
    gate.set()
    end = time.monotonic() + 3.0
    while reader_threads() and time.monotonic() < end:
        time.sleep(0.01)
    assert reader_threads() == []
    assert search(indexed) == local and len(fake.calls) == 2          # the slot is free again
