"""«Relacionado en la familia» for a notebook source: the question is built from the indexed source (title and the
start of its text, never the page's text), the scope is the personal sphere without a project, and Hypatia and every
other scope are left out. The memory is a fake recall (no hub)."""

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
            hit("hoard://darwin/source/9", "Invented neural tool")]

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
    r = rel_client.get("/api/family/related", params={"uri": uri, "title": "Ignored page title",
                                                      "text": "PAGESECRETWORD " * 50, "scope": "work"})
    assert r.status_code == 200 and r.json()["ok"] is True
    [call] = memory
    title = src["title"] or src["filename"].rsplit(".", 1)[0]
    assert call["query"].startswith(title[:40])
    assert "pagesecretword" not in call["query"].lower() and "ignored" not in call["query"].lower()
    assert len(call["query"]) <= fam_related.MAX_QUERY_CHARS
    asked = family_related.question_for(indexed, uri)
    assert asked["uri"] == uri and asked["text"] and len(asked["text"]) <= family_related.TEXT_CHARS


def test_scope_is_personal_without_project_and_hypatia_is_left_out(rel_client, indexed, memory):
    src = _source(indexed)
    body = rel_client.get("/api/family/related", params={"uri": family_related.source_uri(src["id"]),
                                                         "scope": '{"sphere":"work"}'}).json()
    assert memory[0]["scope"] == {"sphere": "personal"}
    assert [i["uri"] for i in body["items"]] == ["hoard://links/link/l1", "hoard://darwin/source/9"]


def test_unknown_source_uses_the_page_title_only(rel_client, memory):
    rel_client.get("/api/family/related", params={"uri": "hoard://hypatia/document/nope", "title": "Apuntes inventados",
                                                  "text": "PAGESECRETWORD"})
    [call] = memory
    assert call["query"] == "Apuntes inventados"


def test_script_and_open_routes_are_the_shared_ones(rel_client):
    r = rel_client.get("/api/family/related.js")
    assert r.status_code == 200 and "customElements.define" in r.text
    paths = [getattr(route, "path", "") for route in rel_client.app.router.routes]
    assert paths.index("/api/family/related") < paths.index("/api/family/related/open")
