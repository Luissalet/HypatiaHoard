"""Family relations use only saved source metadata and retain the scope of each answer."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from hypatia import family_related
from hypatia.hoard_link import fam_related

P = {"sphere": "personal", "project": None, "world": None}


def hit(uri, title, scope=P):
    return {"uri": uri, "title": title, "kind": uri.split("/")[3], "by_app": uri.split("/")[2], "snippet": "Invented",
            "scope": scope, "score": 0.5, "source": {}}


@pytest.fixture
def memory(monkeypatch):
    calls = []
    hits = [hit("hoard://links/link/l1", "Invented article on perceptrons"),
            hit("hoard://hypatia/document/other", "Another source of this app"),
            hit("hoard://hypatia/document/proj", "A subject's source", {"sphere": "personal", "project": "hypatia:sub1", "world": None}),
            hit("hoard://talos/minutes/m1", "Work minutes", {"sphere": "work", "project": None, "world": None}),
            hit("hoard://darwin/source/9", "Invented neural tool"),
            hit("hoard://talos/minutes/m2", "Invented study session minutes", {"sphere": "personal", "project": "hypatia:sub1", "world": None}),
            hit("hoard://links/link/l9", "Invented link of another subject", {"sphere": "personal", "project": "hypatia:sub2", "world": None}),
            hit("hoard://links/link/w1", "Invented work link of the subject", {"sphere": "work", "project": "hypatia:sub1", "world": None})]

    def recall(query, scope=None, **kw):
        calls.append({"query": query, "scope": scope, **kw})
        return {"ok": True, "result": {"hits": hits}}

    monkeypatch.setattr(fam_related._know, "recall", recall)
    monkeypatch.setattr(fam_related, "_apps", lambda timeout: {})
    fam_related.forget()
    yield calls
    fam_related.forget()


@pytest.fixture
def rel_client(indexed):
    app = FastAPI()
    app.state.services = indexed
    family_related.install(app)
    with TestClient(app) as c:
        yield c


def _source(svc):
    from hypatia.notebook.schema import row
    return row(svc, "SELECT id, title, filename FROM sources WHERE filename LIKE 'Tema 1%' LIMIT 1")


def test_question_comes_from_the_indexed_source(rel_client, indexed, memory):
    src = _source(indexed)
    uri = family_related.source_uri(src["id"])
    with indexed.db.tx() as conn:
        conn.execute("UPDATE chunks SET text='PRIVATE_CHAPTER_MARKER' WHERE source_id=?", (src["id"],))
    r = rel_client.get("/api/family/related", params={"uri": uri, "title": "Ignored page title",
                                                      "text": "PAGESECRETWORD " * 50, "scope": "work"})
    assert r.status_code == 200 and r.json()["ok"] is True
    assert len(memory) == 2                                  # the personal sphere, then the subject's project
    title = src["title"] or src["filename"].rsplit(".", 1)[0]
    assert [call["query"] for call in memory] == [title, title]


def test_scope_is_personal_without_project_and_hypatia_is_left_out(rel_client, indexed, memory):
    src = _source(indexed)
    body = rel_client.get("/api/family/related", params={"uri": family_related.source_uri(src["id"]),
                                                         "scope": '{"sphere":"work"}'}).json()
    scopes = sorted((c["scope"] for c in memory), key=lambda s: str(s.get("project")))
    assert scopes == [{"sphere": "personal"}, {"sphere": "personal", "project": "hypatia:sub1"}]
    # The project's own item first; another subject's project, the work sphere and Hypatia itself never come back.
    assert [i["uri"] for i in body["items"]] == ["hoard://talos/minutes/m2", "hoard://links/link/l1",
                                                 "hoard://darwin/source/9"]
    assert body["project"] is True
    assert {a["app"]: a["count"] for a in body["apps"]} == {"talos": 1, "links": 1, "darwin": 1}


def test_merge_keeps_one_entry_per_document_and_the_caps():
    item = lambda uri: {"uri": uri, "app": uri.split("/")[2], "title": uri}
    general = {"ok": True, "items": [item("hoard://links/link/1"), item("hoard://links/link/2"),
                                     item("hoard://darwin/source/1")],
               "apps": [{"app": "links", "name": "Links", "url": "", "count": 2}], "terms": ["a"], "took_ms": 5}
    project = {"ok": True, "items": [item("hoard://links/link/2"), item("hoard://links/link/3"),
                                     item("hoard://links/link/4")], "apps": [], "terms": ["b"], "took_ms": 9}
    body = family_related.merge(general, project, limit=4)
    # per-app cap of a limit of 4 is 2: the project's two links, then darwin; no document twice.
    assert [i["uri"] for i in body["items"]] == ["hoard://links/link/2", "hoard://links/link/3", "hoard://darwin/source/1"]
    assert body["apps"][0] == {"app": "links", "name": "Links", "url": "", "count": 2}
    assert body["terms"] == ["a", "b"] and body["took_ms"] == 9
    failed = {"ok": False, "items": [], "apps": [], "terms": [], "took_ms": 0, "reason": "timeout"}
    assert family_related.merge(general, failed, 4) is general
    assert family_related.merge(failed, project, 4) is project


def test_a_source_that_is_not_indexed_is_declined_without_asking(rel_client, indexed, memory):
    src = _source(indexed)
    with indexed.db.tx() as conn:
        conn.execute("UPDATE sources SET status='pending' WHERE id=?", (src["id"],))
    body = rel_client.get("/api/family/related", params={"uri": family_related.source_uri(src["id"])}).json()
    assert body["ok"] is False and body["reason"] == "declined" and body["items"] == []
    assert memory == []


@pytest.mark.parametrize("uri", ["hoard://hypatia/document/nope", "hoard://other/document/example", "",
                                 "hoard://hypatia/document/%2F", "hoard://hypatia/document/%00"])
def test_unknown_source_cannot_route_browser_supplied_text(rel_client, memory, uri):
    response = rel_client.get("/api/family/related", params={"uri": uri, "title": "Invented private notes",
                                                            "text": "PRIVATE_CHAPTER_MARKER"})
    assert response.json()["reason"] == "declined"
    assert memory == []


def test_a_title_without_distinctive_terms_does_not_query_memory(rel_client, indexed, memory):
    src = _source(indexed)
    with indexed.db.tx() as conn:
        conn.execute("UPDATE sources SET title='Introduction' WHERE id=?", (src["id"],))
    body = rel_client.get("/api/family/related", params={"uri": family_related.source_uri(src["id"])}).json()
    assert body["ok"] and body["reason"] == "no_query" and memory == []


def test_partial_memory_failure_is_visible_when_the_other_scope_is_empty():
    empty = {"ok": True, "items": []}
    stopped = {"ok": False, "items": [], "reason": "memory_unavailable"}
    assert family_related.merge(empty, stopped, 6) is stopped
    assert family_related.merge(stopped, empty, 6) is stopped


def test_script_and_open_routes_are_the_shared_ones(rel_client):
    r = rel_client.get("/api/family/related.js")
    assert r.status_code == 200 and "customElements.define" in r.text
    paths = [getattr(route, "path", "") for route in rel_client.app.router.routes]
    assert paths.index("/api/family/related") < paths.index("/api/family/related/open")


def test_family_links_routes_are_mounted_by_the_app(client, monkeypatch):
    """create_app mounts the family links (resolve, open, describe and the browser script) ahead of the SPA catch-all."""
    from hypatia.hoard_link import fam_open
    monkeypatch.setattr(fam_open, "open_target", lambda uri, locator=None, **kw: {
        "ok": True, "url": "http://127.0.0.1:1/x", "uri": uri, "locator": locator, "action": "open"})
    paths = [getattr(route, "path", "") for route in client.app.router.routes]
    for path in ("/api/family/open", "/api/family/open/describe", "/api/family/uri-links.js"):
        assert path in paths and paths.index(path) < paths.index("/{path:path}")
    js = client.get("/api/family/uri-links.js")
    assert js.status_code == 200 and "enhance" in js.text
    assert client.get("/api/family/open", params={"uri": "nope"}).json() == {"ok": False, "reason": "bad_uri"}
    ok = client.get("/api/family/open", params={"uri": "hoard://links/link/1", "locator": "p:2"}).json()
    assert ok["ok"] is True and ok["locator"] == "p:2"

@pytest.mark.parametrize("url", ["https://example.invalid/item", "http://127.example.invalid/item",
                                 "//example.invalid/item", "file:///item"])
def test_open_route_rejects_non_local_destinations(rel_client, monkeypatch, url):
    monkeypatch.setattr(fam_related, "open_target", lambda *args: {"ok": True, "url": url, "exact": True})
    response = rel_client.get("/api/family/related/open", params={"uri": "hoard://links/link/demo"})
    assert response.json() == {"ok": False, "reason": "unavailable"}


def test_open_route_preserves_same_host_destinations(rel_client, monkeypatch):
    url = f"{rel_client.base_url}/exact"
    monkeypatch.setattr(fam_related, "open_target", lambda *args: {"ok": True, "url": url, "exact": True})
    response = rel_client.get("/api/family/related/open", params={"uri": "hoard://links/link/demo"})
    assert response.json() == {"ok": True, "url": url, "exact": True}
