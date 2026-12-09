from fastapi import FastAPI
from fastapi.testclient import TestClient

from hypatia.agent_tools import call_tool
from hypatia.api.library import router
from hypatia.notebook import locate, sources


def test_search_library_across_subjects_and_open_a_passage(svc):
    svc.store.put("subject", {"id": "sub2", "name": "Invented optics", "createdAt": "x", "updatedAt": "x"})
    for subject_id, name in (("sub1", "Blue prism"), ("sub2", "Red prism")):
        source, _ = sources.save_upload(svc, subject_id, name + ".md", b"# Invented prism lesson\nThe prism splits light.")
        sources.index_source(svc, source["id"])

    app = FastAPI()
    app.state.services = svc
    app.include_router(router)
    with TestClient(app) as client:
        response = client.get("/api/notebook/library/search", params={"q": "prism"})
        assert response.status_code == 200
        passages = response.json()["passages"]
        assert {hit["subjectId"] for hit in passages} == {"sub1", "sub2"}
        filtered = client.get("/api/notebook/library/search", params={"q": "prism", "subject": "sub2"}).json()
        assert {hit["subjectId"] for hit in filtered["passages"]} == {"sub2"}
        assert client.get("/api/notebook/library/search", params={"q": "qzxqzx"}).json() == {"passages": []}

    assert call_tool(svc, "notebook_search", {"query": "prism"})["passages"] == passages
    hit = filtered["passages"][0]
    assert hit["subjectName"] == "Invented optics"
    assert hit["uri"].startswith(f"hoard://hypatia/document/{hit['sourceId']}#")
    destination = locate.locate(svc, "source", hit["sourceId"], chunk=hit["chunkId"])
    assert destination["passage"]["chunk"] == hit["chunkId"]


def test_create_review_card_from_exact_passage(client):
    svc = client.services
    svc.store.put("subject", {"id": "sub1", "name": "Invented optics", "createdAt": "x", "updatedAt": "x"})
    source, _ = sources.save_upload(svc, "sub1", "Blue prism.md", b"# Invented concept\nThe prism splits light.")
    sources.index_source(svc, source["id"])
    hit = call_tool(svc, "notebook_search", {"query": "prism"})["passages"][0]

    args = {"source_id": hit["sourceId"], "chunk_id": hit["chunkId"], "prompt": "What does this prism do?"}
    response = client.post("/api/notebook/library/passage-card", json=args)
    assert response.status_code == 200
    created = response.json()

    saved = svc.store.get("question", created["questionId"])
    assert saved["subjectId"] == "sub1"
    assert saved["stats"]["seen"] == 0
    assert "splits light" in saved["modelAnswer"]
    assert created["sourceRef"] == saved["sourceRef"] == hit["uri"]
    assert f"?chunk={hit['chunkId']}" in saved["explanation"]
    repeated = call_tool(svc, "notebook_passage_card", args)
    assert repeated["questionId"] == created["questionId"] and repeated["existing"]
