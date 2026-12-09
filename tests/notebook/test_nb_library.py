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
