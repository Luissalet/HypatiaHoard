"""Open by URI (x-family.open): the Hub's own resolver turns each URI the central memory holds for Hypatia (a
notebook source with its passage locator, a citation, a bank question) into /#/open/<kind>/<id>; that page asks
GET /api/notebook/locate for the subject and the place. Locating reads only."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from hypatia.api.notebook import router
from hypatia.notebook.schema import row

ROOT = Path(__file__).resolve().parents[2]
HUB = Path(os.environ.get("HOARD_HUB_DIR") or ROOT.parent / "Hoard Hub")

# (uri, locator, path expected under the app's address): the importer's forms (mopple_hoard/migrate/hypatia.py)
CASES = [
    ("hoard://hypatia/document/src_1", "ord:2/chunk:17/page:3", "/#/open/source/src_1?chunk=17&page=3"),
    ("hoard://hypatia/document/src_1", "ord:0/chunk:9", "/#/open/source/src_1?chunk=9"),
    ("hoard://hypatia/document/src_1", None, "/#/open/source/src_1"),
    ("hoard://hypatia/document/src_1#ord:1/chunk:4", None, "/#/open/source/src_1?chunk=4"),
    ("hoard://hypatia/document/src_1", "chars:0-10", "/#/open/source/src_1"),
    ("hoard://hypatia/source/src_1", None, "/#/open/source/src_1"),
    ("hoard://hypatia/citation/message%3A12", None, "/#/open/citation/message%3A12"),
    ("hoard://hypatia/citation/studio%3Ast_9", None, "/#/open/citation/studio%3Ast_9"),
    ("hoard://hypatia/question/q_5", None, "/#/open/question/q_5"),
]
NEW_KINDS = ("subject", "topic", "concept", "exam", "session", "deliverable", "chat", "studio")
CASES.extend((f"hoard://hypatia/{kind}/sample", None, f"/#/open/{kind}/sample") for kind in NEW_KINDS)
NOT_LINKED = ["hoard://hypatia/unsupported/sample"]

RESOLVER = r'''
import json, sys
sys.path.insert(0, sys.argv[1])
from hoard_link.hub.open_uri import declared_patterns, resolve
data = json.loads(sys.stdin.read())
family = data["manifest"].get("x-family") or {}
patterns, errors = declared_patterns(family)
apps = [{"id": data["manifest"]["id"], "name": data["manifest"]["name"], "url": "http://app.test", "state": "running",
         "launchable": True, "family": family}]
print(json.dumps({"patterns": len(patterns), "errors": errors,
                  "results": [resolve(c[0], c[1], apps) for c in data["cases"]]}))
'''


def _manifest() -> dict:
    return json.loads((ROOT / "faustus-plugin.json").read_text(encoding="utf-8"))


def _hub_resolve(tmp_path: Path, cases: list) -> dict:
    if not (HUB / "hoard_link" / "hub" / "open_uri.py").is_file():
        pytest.skip("set HOARD_HUB_DIR to run the Hub resolver contract")
    script = tmp_path / "resolve_with_hub.py"
    script.write_text(RESOLVER, encoding="utf-8")
    out = subprocess.run([sys.executable, str(script), str(HUB)], input=json.dumps({"manifest": _manifest(), "cases": cases}),
                         capture_output=True, text=True, timeout=120, cwd=str(tmp_path))
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_open_patterns_are_valid_for_the_hub(tmp_path):
    declared = _manifest()["x-family"]["open"]
    answer = _hub_resolve(tmp_path, [])
    assert answer["errors"] == [] and answer["patterns"] == len(declared)


def test_each_uri_opens_the_exact_page(tmp_path):
    answer = _hub_resolve(tmp_path, [[u, loc] for u, loc, _ in CASES] + [[u, None] for u in NOT_LINKED])
    results = answer["results"]
    for (uri, locator, path), res in zip(CASES, results):
        assert res["ok"] and res["exact"], (uri, res)
        assert res["url"] == "http://app.test" + path, (uri, locator, res["url"])
    for uri, res in zip(NOT_LINKED, results[len(CASES):]):
        assert res["exact"] is False and res["url"] == "http://app.test/", uri


def test_hub_does_not_open_a_foreign_address(tmp_path):
    [item] = _hub_resolve(tmp_path, [["hoard://other/document/src_1", None]])["results"]
    assert item["ok"] is False


@pytest.mark.parametrize("ident", ["..", "a/b", r"a\b"])
def test_locator_rejects_an_unsafe_source_id(client, ident):
    response = client.get("/api/notebook/locate", params={"kind": "source", "id": ident})
    assert response.status_code == 400
    assert "Invalid study item address" in response.text


# ---------------------------------------------------------------- GET /api/notebook/locate

@pytest.fixture
def client(indexed):
    app = FastAPI()
    app.state.services = indexed
    app.include_router(router)
    with TestClient(app) as c:
        yield c


def _first_chunk(svc, filename_like="Tema 1%"):
    return row(svc, "SELECT c.id, c.source_id, c.ord, c.page, c.text FROM chunks c JOIN sources s ON s.id = c.source_id "
                    "WHERE s.filename LIKE ? ORDER BY c.ord DESC LIMIT 1", (filename_like,))


def test_a_source_and_its_passage_are_located(client, indexed):
    chunk = _first_chunk(indexed)
    body = client.get("/api/notebook/locate", params={"kind": "source", "id": chunk["source_id"],
                                                      "chunk": chunk["id"]}).json()
    assert body["kind"] == "source" and body["subjectId"] == "sub1" and body["sourceId"] == chunk["source_id"]
    assert body["passage"]["chunk"] == chunk["id"] and body["passage"]["page"] == chunk["page"]
    assert body["passage"]["text"] == chunk["text"][:4000]
    plain = client.get("/api/notebook/locate", params={"kind": "source", "id": chunk["source_id"]}).json()
    assert plain["passage"] is None and plain["subjectId"] == "sub1"


def test_a_chunk_of_another_source_is_not_shown(client, indexed):
    other = _first_chunk(indexed, "resumen%")
    mine = _first_chunk(indexed)
    body = client.get("/api/notebook/locate", params={"kind": "source", "id": mine["source_id"],
                                                      "chunk": other["id"]}).json()
    assert body["sourceId"] == mine["source_id"] and body["passage"] is None


def test_citations_point_to_their_conversation_or_studio_item(client, indexed):
    with indexed.db.tx() as conn:
        conn.execute("INSERT INTO chats(id, subject_id, mode, title, topic_id, state, created_at, updated_at) "
                     "VALUES ('ch_1', 'sub1', 'tutor', 'Invented', NULL, NULL, 'x', 'x')")
        cur = conn.execute("INSERT INTO chat_messages(chat_id, role, content, citations, meta, created_at) "
                           "VALUES ('ch_1', 'assistant', 'Invented answer', '[]', '{}', 'x')")
        message_id = cur.lastrowid
        conn.execute("INSERT INTO studio_items(id, subject_id, kind, title, scope, status, created_at) "
                     "VALUES ('st_9', 'sub1', 'faq', 'Invented FAQ', NULL, 'done', 'x')")
    chat = client.get("/api/notebook/locate", params={"kind": "citation", "id": f"message:{message_id}"}).json()
    assert chat == {"kind": "citation", "subjectId": "sub1", "tab": "tutor", "chatId": "ch_1", "messageId": message_id}
    studio = client.get("/api/notebook/locate", params={"kind": "citation", "id": "studio:st_9"}).json()
    assert studio == {"kind": "citation", "subjectId": "sub1", "tab": "studio", "itemId": "st_9"}
    for missing in ("message:99999", "message:abc", "studio:nope", "other:1"):
        assert client.get("/api/notebook/locate", params={"kind": "citation", "id": missing}).status_code == 404


def test_a_question_is_located_in_its_subject(client, indexed):
    indexed.store.put("question", {"id": "q_5", "subjectId": "sub1", "topicId": "t1", "prompt": "Invented?",
                                   "createdAt": "x", "updatedAt": "x"})
    body = client.get("/api/notebook/locate", params={"kind": "question", "id": "q_5"}).json()
    assert body == {"kind": "question", "subjectId": "sub1", "questionId": "q_5"}
    assert client.get("/api/notebook/locate", params={"kind": "question", "id": "nope"}).status_code == 404


def test_unknown_items_and_kinds_are_refused_without_changes(client, indexed):
    before = row(indexed, "SELECT count(*) AS n FROM sources")["n"]
    assert client.get("/api/notebook/locate", params={"kind": "source", "id": "nope"}).status_code == 404
    assert client.get("/api/notebook/locate", params={"kind": "unsupported", "id": "sub1"}).status_code == 400
    assert client.get("/api/notebook/locate", params={"kind": "source"}).status_code == 422
    assert row(indexed, "SELECT count(*) AS n FROM sources")["n"] == before

@pytest.mark.parametrize(("kind", "record"), [("subject", "subject"), ("topic", "topic"), ("concept", "keyConcept"),
                                             ("exam", "exam"), ("session", "session"), ("deliverable", "deliverable")])
def test_study_item_location_and_address(client, indexed, kind, record):
    from hypatia.agent_tools import call_tool

    sample = {"id": "sample", "subjectId": "sub1", "name": "Invented", "updatedAt": "2026-01-01",
              "createdAt": "2026-01-01"}
    if kind == "session":
        sample["finishedAt"] = "2026-01-02"
    indexed.store.put(record, sample)
    params = {"kind": kind, "id": "sample"}
    response = client.get("/api/notebook/locate", params=params)
    assert response.status_code == 200
    located = response.json()
    assert located["subjectId"] == ("sample" if kind == "subject" else "sub1")
    assert located["itemId"] == "sample"
    if kind == "session":
        assert located["completed"] is True
    assert call_tool(indexed, "study_locate", params) == {**located, "uri": f"hoard://hypatia/{kind}/sample"}


def test_mcp_passage_address_contains_the_locator_and_leaves_out_the_text(indexed):
    from hypatia.agent_tools import call_tool

    chunk = _first_chunk(indexed)
    result = call_tool(indexed, "study_locate", {"kind": "source", "id": chunk["source_id"], "chunk": chunk["id"]})
    assert result["uri"].endswith(f"#ord:{chunk['ord']}/chunk:{chunk['id']}/page:{chunk['page']}")
    assert "passage" not in result and "text" not in result
