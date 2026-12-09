"""Search-query embeddings: providers that are not there rest for a minute, a success clears them, query vectors are
cached, the state is in /api/health, and the results do not change when embedding works."""
from __future__ import annotations

import time

import pytest
from nbfakes import fake_vector
from test_nb_family import FakeHub

from hypatia.hoard_link import family
from hypatia.notebook import llm, query_embed, retrieval, sources

QUERY = "filtros compartidos para imágenes convolucionales"


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture
def qclock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(query_embed, "_now", c)
    return c


@pytest.fixture
def hub(monkeypatch):
    h = FakeHub()
    h.probes = []
    monkeypatch.setattr(family, "call", h)

    def owner_state(owner):
        h.probes.append(owner)
        return "down" if owner in h.down else "running"

    monkeypatch.setattr(query_embed, "_owner_state", owner_state)
    return h


@pytest.fixture
def embedded(svc, resources, fake, hub):
    """Every chunk embedded by the family embedder (model ``borges-model``); Hypatia's own Link has no embedder."""
    fake.caps["embeddings"] = False
    counts = sources.scan_subject(svc, svc.store.get("subject", "sub1"))
    for sid in counts["pending"]:
        sources.index_source(svc, sid)
    hub.calls.clear()
    query_embed.reset()
    return svc


def _query_calls(hub, app=None):
    return [c for c in hub.calls if c[1] == "embed_texts" and c[2].get("kind") == "query" and (app is None or c[0] == app)]


def _by_name():
    return {p["provider"]: p for p in query_embed.status()["providers"]}


def test_a_provider_that_is_not_there_is_not_asked_again_for_a_minute(embedded, hub, fake, qclock, monkeypatch):
    hub.down.add("borges")
    slow = {"n": 0}
    real = query_embed._owner_state

    def slow_state(owner):  # the hub answering slowly: the first search pays for it, the second must not
        slow["n"] += 1
        time.sleep(0.2)
        return real(owner)

    monkeypatch.setattr(query_embed, "_owner_state", slow_state)
    first = retrieval.search(embedded, "sub1", QUERY)
    assert first["reranked"] is False and first["passages"]
    asked = slow["n"]
    assert asked >= 1
    started = time.perf_counter()
    second = retrieval.search(embedded, "sub1", "perceptrón y descenso de gradiente")
    assert time.perf_counter() - started < 0.15
    assert second["reranked"] is False and second["passages"]
    assert slow["n"] == asked and not _query_calls(hub)
    state = _by_name()
    assert state["borges"]["state"] == "resting" and "not running" in state["borges"]["lastError"]
    assert state["borges"]["nextRetry"] and state["borges"]["failingSince"]
    assert state["link"]["state"] == "resting"


def test_a_rested_provider_is_tried_again_after_the_cooldown_and_a_success_clears_it(embedded, hub, qclock):
    hub.down.add("borges")
    assert retrieval.search(embedded, "sub1", QUERY)["reranked"] is False
    hub.down.clear()  # the family embedder comes back...
    qclock.t += query_embed.COOLDOWN_S - 1
    assert retrieval.search(embedded, "sub1", "otra consulta")["reranked"] is False  # ...still resting
    assert not _query_calls(hub, "borges")
    qclock.t += 2
    again = retrieval.search(embedded, "sub1", "otra consulta más")
    assert again["reranked"] is True and _query_calls(hub, "borges")
    borges = _by_name()["borges"]
    assert borges["state"] == "ok" and "failingSince" not in borges and "lastError" not in borges
    assert borges["model"] == "borges-model"


def test_an_error_that_is_not_unavailability_does_not_rest_the_provider(embedded, hub, qclock):
    hub.fail["embed_texts"] = "input too long"
    with pytest.raises(llm.NoModel):
        llm.embed_query(embedded, "uno", model="borges-model")
    borges = _by_name()["borges"]
    assert borges["state"] != "resting" and "failingSince" not in borges
    assert borges["lastError"] == "input too long"
    before = len(_query_calls(hub, "borges"))
    with pytest.raises(llm.NoModel):
        llm.embed_query(embedded, "dos", model="borges-model")
    assert len(_query_calls(hub, "borges")) == before + 1  # asked again at once


def test_query_vectors_are_cached_by_model_and_normalized_text(embedded, hub, qclock):
    one = llm.embed_query(embedded, "redes  convolucionales", model="borges-model")
    two = llm.embed_query(embedded, " redes convolucionales ", model="borges-model")
    assert one == two and len(_query_calls(hub)) == 1
    cache = query_embed.status()["cache"]
    assert cache["hits"] == 1 and cache["misses"] == 1 and cache["size"] == 1
    # another vector space is another key; a vector of a model that is not the one asked for is never cached
    assert llm.embed_query(embedded, "redes convolucionales", model="otro-modelo")[0] == "borges-model"
    assert len(_query_calls(hub)) == 2 and query_embed.status()["cache"]["size"] == 1


def test_the_cache_is_bounded(embedded, hub, qclock, monkeypatch):
    monkeypatch.setattr(query_embed, "CACHE_SIZE", 3)
    for i in range(5):
        llm.embed_query(embedded, f"consulta {i}", model="borges-model")
    assert query_embed.status()["cache"]["size"] == 3
    llm.embed_query(embedded, "consulta 4", model="borges-model")
    llm.embed_query(embedded, "consulta 0", model="borges-model")
    assert len(_query_calls(hub)) == 6  # 0 had been evicted, 4 had not


def test_results_do_not_change_when_embedding_works(embedded, hub, qclock, monkeypatch):
    first = retrieval.search(embedded, "sub1", QUERY)
    cached = retrieval.search(embedded, "sub1", QUERY)
    monkeypatch.setattr(llm, "embed_query", lambda services, text, model=None: ("borges-model", fake_vector(text)))
    direct = retrieval.search(embedded, "sub1", QUERY)
    assert first["reranked"] and cached["reranked"] and direct["reranked"]
    key = [(p["chunkId"], p["score"]) for p in direct["passages"]]
    assert [(p["chunkId"], p["score"]) for p in first["passages"]] == key
    assert [(p["chunkId"], p["score"]) for p in cached["passages"]] == key


def test_the_family_memory_embeds_first_when_its_model_is_the_indexed_one(embedded, hub, qclock):
    hub.embedders["mopple"] = "borges-model"
    assert retrieval.search(embedded, "sub1", QUERY)["reranked"] is True
    assert _query_calls(hub, "mopple") and not _query_calls(hub, "borges")
    assert _by_name()["mopple"]["state"] == "ok"


def test_the_family_memory_is_skipped_when_its_model_differs(embedded, hub, qclock):
    hub.embedders["mopple"] = "another-model"
    assert retrieval.search(embedded, "sub1", QUERY)["reranked"] is True
    assert not _query_calls(hub, "mopple") and _query_calls(hub, "borges")
    mopple = _by_name()["mopple"]
    assert mopple["state"] == "skipped" and "another-model" in mopple["note"]
    status_calls = [c for c in hub.calls if c[0] == "mopple" and c[1] == "embed_status"]
    retrieval.search(embedded, "sub1", "otra consulta")
    assert len([c for c in hub.calls if c[0] == "mopple" and c[1] == "embed_status"]) == len(status_calls)


def test_health_shows_the_query_embedding_state(client):
    query_embed._mark_down("borges", "borges unreachable")
    body = client.get("/api/health").json()["queryEmbedding"]
    assert body["cooldownS"] == 60 and body["connectTimeoutS"] <= 0.5
    borges = next(p for p in body["providers"] if p["provider"] == "borges")
    assert borges["state"] == "resting" and borges["lastError"] == "borges unreachable"
    assert borges["failingSince"] and borges["nextRetry"]
    assert {p["provider"] for p in body["providers"]} == {"mopple", "borges", "link"}
