"""The `knowledge_backend` flag: `local` is untouched, `shadow` compares with Mopple off the request path.
Mopple is faked (`mopple_shadow._recall`): no network, no Hub."""

from __future__ import annotations

import json
import threading
import time
from urllib.parse import quote

import pytest

from hypatia import mopple_shadow as ms
from hypatia.config import Config
from hypatia.notebook import retrieval, sources

QUERY = "perceptrón neuronales"


@pytest.fixture(autouse=True)
def clean():
    ms._reset()
    yield
    ms._reset()


def wait_for(cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def doc_uri(sid: str) -> str:
    # The importer's rule, written out independently of the module under test.
    return "hoard://hypatia/document/" + quote(str(sid), safe="")


def lines(svc):
    path = svc.config.data_dir / "mopple-shadow.jsonl"
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def faking(monkeypatch, hits=None, response=None, gate=None, seen=None):
    def fake(query, subject, limit):
        if seen is not None:
            seen.append((query, subject, limit))
        if gate is not None:
            gate.wait(10)
        return response if response is not None else {"ok": True, "result": {"hits": hits or []}}
    monkeypatch.setattr(ms, "_recall", fake)


def local_answer(svc, **kw):
    svc.config.knowledge_backend = "local"
    return retrieval.search(svc, "sub1", QUERY, **kw)


def test_local_is_the_default_and_calls_nothing(indexed, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("local must not reach Mopple")
    monkeypatch.setattr(ms, "_recall", boom)
    assert not hasattr(indexed.config, "knowledge_backend")  # the stub has no flag: read as local
    found = retrieval.search(indexed, "sub1", QUERY)
    assert found["passages"]
    time.sleep(0.1)
    assert ms._worker is None and ms._jobs.empty() and ms._stats["comparisons"] == 0
    assert lines(indexed) == [] and not (indexed.config.data_dir / "mopple-shadow.jsonl").exists()
    indexed.config.knowledge_backend = "local"
    assert retrieval.search(indexed, "sub1", QUERY) == found and ms._worker is None


def test_shadow_answers_exactly_like_local_and_records_a_comparison(indexed, monkeypatch):
    baseline = local_answer(indexed)
    local_ids = list(dict.fromkeys(p["sourceId"] for p in baseline["passages"]))
    seen = []
    hits = [{"uri": doc_uri(sid), "kind": "document", "locator": f"ord:{i}/chunk:{90 + i}/page:{i + 1}"}
            for i, sid in enumerate(local_ids)]
    faking(monkeypatch, hits=hits, seen=seen)
    indexed.config.knowledge_backend = "shadow"
    assert retrieval.search(indexed, "sub1", QUERY) == baseline
    assert wait_for(lambda: len(lines(indexed)) == 1)
    row = lines(indexed)[0]
    assert "query" not in row and len(row["query_sha"]) == 12 and row["query_len"] == len(QUERY) and row["subject"] == "sub1" and row["error"] is None
    assert row["local"] == local_ids and row["mopple"] == local_ids and row["overlap"] == 1.0
    assert row["lane"] == "subject" and row["local_recall"] == 1.0
    assert row["missingInMopple"] == [] and row["missingLocally"] == [] and row["unmapped"] == []
    assert row["mopplePassages"][0] == {"sourceId": local_ids[0], "ord": 0}
    assert row["localMs"] >= 0 and row["moppleMs"] >= 0 and row["at"]
    assert seen == [(QUERY, "sub1", max(retrieval.DEFAULT_K * 2, 10))]
    st = ms.status(indexed.config)
    assert st["comparisons"] == 1 and st["meanOverlap"] == 1.0 and st["moppleReachable"] is True and st["errors"] == 0


def test_lane_names_how_the_search_was_narrowed():
    assert ms.lane_of(None, None) == "subject" and ms.lane_of("t1", None) == "topic"
    assert ms.lane_of(None, ["a"]) == "sources" and ms.lane_of("t1", ["a"]) == "sources" and ms.lane_of(None, []) == "subject"


def test_a_failed_comparison_has_no_local_recall(indexed, monkeypatch):
    faking(monkeypatch, response={"ok": False, "kind": "hub_down", "error": "hub unreachable"})
    indexed.config.knowledge_backend = "shadow"
    retrieval.search(indexed, "sub1", QUERY)
    assert wait_for(lambda: len(lines(indexed)) == 1)
    row = lines(indexed)[0]
    assert row["lane"] == "subject" and row["local_recall"] is None and row["overlap"] is None


def test_scope_and_kinds_sent_to_mopple(monkeypatch):
    sent = {}
    from hypatia.hoard_link import fam_know

    def fake_recall(query, scope=None, kinds=None, as_of=None, limit=10, *, timeout_s=30):
        sent.update(query=query, scope=scope, kinds=kinds, limit=limit, timeout_s=timeout_s)
        return {"ok": True, "result": {"hits": []}}
    monkeypatch.setattr(fam_know, "recall", fake_recall)
    ms._recall("q", "sub1", 10)
    assert sent["scope"] == {"sphere": "personal", "project": "hypatia:sub1"}
    assert sent["kinds"] == ["document"] and sent["timeout_s"] <= 5


def test_id_mapping_against_the_importer_rule():
    odd = "src/a b#1"
    assert ms.source_uri(odd) == doc_uri(odd) == "hoard://hypatia/document/src%2Fa%20b%231"
    assert ms.source_id_of(doc_uri(odd)) == odd
    assert ms.source_id_of("hoard://hypatia/citation/message%3A1") is None
    assert ms.source_id_of("hoard://other/document/x") is None and ms.source_id_of(None) is None
    assert ms.source_id_of("hoard://hypatia/document/") is None
    assert ms.scope_of("sub1") == {"sphere": "personal", "project": "hypatia:sub1"}
    assert ms.chunk_ordinal("ord:7/chunk:123/page:4") == 7 and ms.chunk_ordinal("ord:0/chunk:5") == 0
    assert ms.chunk_ordinal(None) is None and ms.chunk_ordinal("page:4") is None
    hits = [{"uri": doc_uri("A"), "locator": "ord:3/chunk:9/page:2"}, {"uri": doc_uri("X")},
            {"uri": "hoard://hypatia/citation/z"}, {"uri": doc_uri("OUT")}, {"uri": doc_uri("A")}]
    out = ms.compare(["A", "B", "A"], hits, in_scope=["A", "B", "X"])
    assert out["mopple"] == ["A", "X"] and out["overlap"] == 0.5 and out["missingInMopple"] == ["B"]
    assert out["missingLocally"] == ["X"] and out["unmapped"] == ["hoard://hypatia/citation/z"]
    assert out["outOfScope"] == ["OUT"] and out["mopplePassages"] == [{"sourceId": "A", "ord": 3}]
    assert ms.compare([], [], None)["overlap"] is None


def test_filtered_search_compares_inside_the_same_scope(indexed, monkeypatch):
    md = next(s for s in sources.list_sources(indexed, "sub1") if s["filename"] == "resumen.md")
    others = [s["id"] for s in sources.list_sources(indexed, "sub1") if s["id"] != md["id"]]
    faking(monkeypatch, hits=[{"uri": doc_uri(md["id"])}, {"uri": doc_uri(others[0])}])
    indexed.config.knowledge_backend = "shadow"
    retrieval.search(indexed, "sub1", "convolucionales", source_ids=[md["id"]])
    assert wait_for(lambda: len(lines(indexed)) == 1)
    row = lines(indexed)[0]
    assert row["mopple"] == [md["id"]] and row["outOfScope"] == [others[0]] and row["overlap"] == 1.0


def test_mopple_down_never_changes_the_answer_and_is_recorded(indexed, monkeypatch):
    baseline = local_answer(indexed)
    faking(monkeypatch, response={"ok": False, "kind": "hub_down", "error": "Hub not reachable", "via": "mopple"})
    indexed.config.knowledge_backend = "shadow"
    assert retrieval.search(indexed, "sub1", QUERY) == baseline
    assert wait_for(lambda: len(lines(indexed)) == 1)
    row = lines(indexed)[0]
    assert row["error"].startswith("hub_down") and row["mopple"] == [] and row["overlap"] is None
    st = ms.status(indexed.config)
    assert st["errors"] == 1 and "hub_down" in st["lastError"] and st["moppleReachable"] is False and st["meanOverlap"] is None


def test_a_raising_client_is_recorded_not_raised(indexed, monkeypatch):
    def boom(*a):
        raise RuntimeError("client exploded")
    monkeypatch.setattr(ms, "_recall", boom)
    indexed.config.knowledge_backend = "shadow"
    assert retrieval.search(indexed, "sub1", QUERY)["passages"]
    assert wait_for(lambda: len(lines(indexed)) == 1)
    assert "client exploded" in lines(indexed)[0]["error"]


def test_slow_mopple_does_not_delay_the_answer(indexed, monkeypatch):
    gate = threading.Event()
    faking(monkeypatch, gate=gate)
    indexed.config.knowledge_backend = "shadow"
    t0 = time.perf_counter()
    assert retrieval.search(indexed, "sub1", QUERY)["passages"]
    assert time.perf_counter() - t0 < 1.0 and lines(indexed) == []
    gate.set()
    assert wait_for(lambda: len(lines(indexed)) == 1)


def test_queue_is_bounded_and_drops_when_full(indexed, monkeypatch):
    gate = threading.Event()
    faking(monkeypatch, gate=gate)
    indexed.config.knowledge_backend = "shadow"
    extra = 10
    t0 = time.perf_counter()
    for _ in range(ms.QUEUE_SIZE + extra + 1):  # the worker holds one, the queue holds QUEUE_SIZE
        assert retrieval.search(indexed, "sub1", QUERY)["passages"]
    assert time.perf_counter() - t0 < 5.0
    assert ms._jobs.qsize() <= ms.QUEUE_SIZE
    assert ms.status(indexed.config)["dropped"] >= extra
    gate.set()
    assert wait_for(lambda: ms.status(indexed.config)["comparisons"] >= ms.QUEUE_SIZE)


def test_file_is_capped(tmp_path, monkeypatch):
    monkeypatch.setattr(ms, "MAX_BYTES", 2000)
    monkeypatch.setattr(ms, "KEEP_LINES", 5)
    path = tmp_path / ms.FILE_NAME
    for i in range(60):
        ms._append(path, {"i": i, "pad": "x" * 100})
    kept = [json.loads(x)["i"] for x in path.read_text(encoding="utf-8").splitlines()]
    assert kept[-1] == 59 and len(kept) <= 25 and kept == sorted(kept)


def test_config_validation(monkeypatch):
    def cfg(value):
        monkeypatch.delenv("HYPATIA_KNOWLEDGE_BACKEND", raising=False)
        if value is not None:
            monkeypatch.setenv("HYPATIA_KNOWLEDGE_BACKEND", value)
        return Config.from_env()
    assert cfg(None).knowledge_backend == "local" and cfg("").knowledge_backend == "local"
    assert cfg(" Shadow ").knowledge_backend == "shadow"
    assert cfg("mopple").knowledge_backend == "mopple"
    bad = cfg("bogus")
    assert bad.knowledge_backend == "local" and bad.knowledge_backend_invalid == "bogus"
    assert "bogus" in ms.status(bad)["note"] and ms.status(bad)["effectiveBackend"] == "local"
    m = ms.status(cfg("mopple"))
    assert m["backend"] == "mopple" and m["effectiveBackend"] == "mopple" and "note" not in m
    assert ms.status(cfg(None))["effectiveBackend"] == "local"
    assert ms.status(cfg("shadow"))["effectiveBackend"] == "shadow"


def test_health_reports_the_backend(client):
    body = client.get("/api/health").json()
    assert body["knowledgeBackend"]["backend"] == "local" and body["knowledgeBackend"]["comparisons"] == 0