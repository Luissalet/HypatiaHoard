from pathlib import Path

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


def test_save_and_reopen_a_bookmarked_passage(client):
    svc = client.services
    svc.store.put("subject", {"id": "sub1", "name": "Invented optics", "createdAt": "x", "updatedAt": "x"})
    source, _ = sources.save_upload(svc, "sub1", "Blue prism.md", b"# Invented concept\nThe prism splits light.")
    sources.index_source(svc, source["id"])
    hit = call_tool(svc, "notebook_search", {"query": "prism"})["passages"][0]

    args = {"source_id": hit["sourceId"], "chunk_id": hit["chunkId"], "note": "Summarize for next review"}
    saved = client.post("/api/notebook/library/bookmarks", json=args).json()["bookmark"]
    [listed] = call_tool(svc, "notebook_bookmarks", {"subject": "sub1"})["bookmarks"]
    assert listed["id"] == saved["id"] and listed["note"] == args["note"]
    assert listed["uri"] == hit["uri"] and listed["chunkId"] == hit["chunkId"]
    assert sources.delete_source(svc, source["id"])
    [missing] = client.get("/api/notebook/library/bookmarks").json()["bookmarks"]
    assert missing["uri"] is None and missing["snippet"] == listed["snippet"]
    assert call_tool(svc, "notebook_bookmark_remove", {"id": saved["id"]})["removed"]
    assert client.get("/api/notebook/library/bookmarks").json() == {"bookmarks": []}


def test_add_an_excerpt_from_the_central_memory(client, monkeypatch):
    from hypatia.notebook import family_library

    client.services.store.put("subject", {"id": "sub1", "name": "Invented optics"})
    origin = "hoard://sample/document/blue-prism"
    hit = {"uri": origin, "title": "Invented prism", "kind": "document", "locator": "page:3",
           "snippet": "The fictitious family prism splits light.", "scope": {"sphere": "personal"}}
    monkeypatch.setattr(family_library.fam_know, "recall", lambda *a, **k: {"ok": True, "result": {"hits": [hit]}})
    result = client.get("/api/notebook/library/family", params={"q": "prism"}).json()
    assert result["available"]
    [item] = result["items"]
    assert item["uri"] == origin and item["locator"] == "page:3"

    args = {"subject": "sub1", "uri": item["uri"], "title": item["title"],
            "locator": item["locator"], "excerpt": item["snippet"]}
    added = client.post("/api/notebook/library/family/excerpt", json=args)
    assert added.status_code == 200
    receipt = added.json()
    assert receipt["sourceRef"] == origin + "#page:3"
    same = call_tool(client.services, "notebook_family_add_excerpt", args)
    assert same["sourceId"] == receipt["sourceId"]
    indexed = sources.index_source(client.services, receipt["sourceId"], embed=False)
    assert indexed["title"] == "Invented prism" and indexed["status"] == "indexed"
    [passage] = call_tool(client.services, "notebook_search", {"query": "fictitious"})["passages"]
    assert passage["sourceId"] == receipt["sourceId"]


def test_publish_finished_study_material_with_a_stable_address(client, monkeypatch):
    from hypatia.notebook import family_library

    svc = client.services
    svc.store.put("subject", {"id": "sub1", "name": "Invented optics"})
    with svc.db.tx() as conn:
        conn.execute(
            "INSERT INTO studio_items(id, subject_id, kind, status, title, content, created_at) VALUES (?,?,?,?,?,?,?)",
            ("qa-guide", "sub1", "study_guide", "done", "Prism guide", "This invented prism refracts light.", "x"),
        )
    sent = []

    def remember(record, *, idempotency_key, timeout_s):
        sent.append((record, idempotency_key))
        return {"ok": True} if len(sent) == 1 else {"ok": False, "queued": True}

    monkeypatch.setattr(family_library.fam_know, "remember", remember)
    published = client.post("/api/notebook/library/studio/qa-guide/publish")
    assert published.status_code == 200 and published.json()["status"] == "published"
    assert call_tool(svc, "notebook_studio_publish", {"id": "qa-guide"})["status"] == "pending"
    assert sent[0] == sent[1]
    record = sent[0][0]
    assert record["uri"] == published.json()["uri"] == "hoard://hypatia/citation/studio%3Aqa-guide"
    assert record["scope"] == {"sphere": "personal", "project": "hypatia:sub1"}
    assert record["text"] == "This invented prism refracts light."
    assert locate.locate(svc, "citation", "studio:qa-guide")["itemId"] == "qa-guide"


def test_compile_saved_passages_with_notes_and_citations(client):
    svc = client.services
    svc.store.put("subject", {"id": "sub1", "name": "Invented optics"})
    svc.store.put("subject", {"id": "sub2", "name": "Review sheets"})
    original, _ = sources.save_upload(svc, "sub1", "Lamp.md", b"# Invented concept\nThe brass lamp was used for optics.")
    sources.index_source(svc, original["id"], embed=False)
    hit = call_tool(svc, "notebook_search", {"query": "brass"})["passages"][0]
    saved = call_tool(svc, "notebook_bookmark_save", {
        "source_id": hit["sourceId"], "chunk_id": hit["chunkId"], "note": "Try a second configuration",
    })["bookmark"]

    args = {"subject": "sub2", "title": "Lamp review", "bookmark_ids": [saved["id"]]}
    response = client.post("/api/notebook/library/bookmarks/source", json=args)
    assert response.status_code == 200 and response.json()["included"] == 1
    source_id = response.json()["sourceId"]
    assert call_tool(svc, "notebook_bookmarks_to_source", args)["sourceId"] == source_id
    indexed = sources.index_source(svc, source_id, embed=False)
    text = Path(indexed["path"]).read_text(encoding="utf-8")
    assert indexed["subject_id"] == "sub2"
    assert all(value in text for value in ("The brass lamp", "Try a second configuration", hit["uri"]))


def test_import_document_pages_with_original_addresses(client, monkeypatch):
    from hypatia.notebook import family_library

    svc = client.services
    svc.store.put("subject", {"id": "sub1", "name": "Invented optics"})
    ref = "hoard://kafka/document/d_qa_prism"

    def read_document(app, tool, args, *, timeout):
        assert (app, tool, args) == ("kafka", "doc_get", {"doc": "d_qa_prism"})
        return {"ok": True, "result": {"document": {"title": "Invented lamp manual"}, "pages": [
            {"page": 2, "text": "The brass lamp illuminates the prism."},
            {"page": 5, "text": "The movable holder adjusts the angle."},
        ]}}

    monkeypatch.setattr(family_library.family, "call", read_document)
    args = {"subject": "sub1", "uri": ref + "#page:5"}
    response = client.post("/api/notebook/library/family/document", json=args)
    assert response.status_code == 200 and response.json()["pages"] == 2
    source_id = response.json()["sourceId"]
    assert call_tool(svc, "notebook_family_add_document", args)["sourceId"] == source_id
    indexed = sources.index_source(svc, source_id, embed=False)
    text = Path(indexed["path"]).read_text(encoding="utf-8")
    assert all(value in text for value in ("brass lamp", "movable holder", ref + "#page:2", ref + "#page:5"))


def test_archive_study_material_with_a_link_back(client, monkeypatch):
    from hypatia.notebook import family_library

    svc = client.services
    svc.store.put("subject", {"id": "sub1", "name": "Invented optics"})
    with svc.db.tx() as conn:
        conn.execute(
            "INSERT INTO studio_items(id, subject_id, kind, status, title, content, created_at) VALUES (?,?,?,?,?,?,?)",
            ("qa-guide", "sub1", "study_guide", "done", "Prism guide", "This invented prism refracts light.", "x"),
        )
    calls = []

    def store_document(app, tool, args, *, timeout):
        assert (app, tool) == ("kafka", "doc_add_text")
        calls.append(args)
        return {"ok": True, "result": {"documents": [{"id": "d_qa_guide"}], "created": len(calls) == 1}}

    monkeypatch.setattr(family_library.family, "call", store_document)
    first = client.post("/api/notebook/library/studio/qa-guide/archive")
    assert first.status_code == 200 and first.json()["created"]
    second = call_tool(svc, "notebook_studio_archive", {"id": "qa-guide"})
    assert not second["created"] and first.json()["uri"] == second["uri"] == "hoard://kafka/document/d_qa_guide"
    assert calls[0] == calls[1]
    assert calls[0]["text"].endswith("hoard://hypatia/citation/studio%3Aqa-guide")


def test_start_practice_for_the_selected_questions(client):
    svc = client.services
    for subject_id, question_id in (("sub1", "prism-a"), ("sub2", "prism-b")):
        svc.store.put("subject", {"id": subject_id, "name": f"Invented optics {subject_id}"})
        svc.store.put("question", {
            "id": question_id, "subjectId": subject_id, "type": "DESARROLLO",
            "prompt": "What does this fictitious prism do?", "modelAnswer": "Private review answer",
        })
    args = {"question_ids": ["prism-b", "missing", "prism-a", "prism-b"]}
    response = client.post("/api/study/selection", json=args)
    assert response.status_code == 200 and response.json()["skipped"] == ["missing"]
    session = response.json()["session"]
    assert session["questionIds"] == ["prism-b", "prism-a"]
    assert session["subjectIds"] == ["sub2", "sub1"] and session["answers"] == []
    assert svc.store.get("session", session["id"]) == session
    assert "modelAnswer" not in response.text
    assert call_tool(svc, "notebook_practice_selection", args)["session"]["questionIds"] == session["questionIds"]


def test_find_family_material_from_an_exact_passage(client, monkeypatch):
    from hypatia.notebook import family_library

    svc = client.services
    svc.store.put("subject", {"id": "sub1", "name": "Invented optics"})
    source, _ = sources.save_upload(svc, "sub1", "Blue prism.md", b"# Invented concept\nThe prism splits light.")
    sources.index_source(svc, source["id"], embed=False)
    hit = call_tool(svc, "notebook_search", {"query": "prism"})["passages"][0]
    related = [{"uri": "hoard://sample/document/fictitious-prism", "locator": "page:4"}]
    calls = []

    def find(**kwargs):
        calls.append(kwargs)
        return {"ok": True, "items": related}

    monkeypatch.setattr(family_library.fam_related, "related", find)
    args = {"source_id": hit["sourceId"], "chunk_id": hit["chunkId"]}
    response = client.post("/api/notebook/library/passage/related", json=args)
    assert response.status_code == 200 and response.json() == {"available": True, "items": related}
    assert call_tool(svc, "notebook_passage_related", args) == response.json()
    assert calls[0] == calls[1]
    assert calls[0]["uri"] == hit["uri"] and "The prism splits light." in calls[0]["text"]


def test_open_a_cited_passage_or_its_source(client):
    svc = client.services
    svc.store.put("subject", {"id": "sub1", "name": "Invented optics"})
    source, _ = sources.save_upload(svc, "sub1", "Blue prism.md", b"# Invented concept\nThe prism splits light.")
    sources.index_source(svc, source["id"], embed=False)
    hit = call_tool(svc, "notebook_search", {"query": "prism"})["passages"][0]
    svc.db.conn.execute("INSERT INTO chunks (source_id, ord, text) VALUES (?, ?, ?)",
                        (source["id"], 10, "The same prism can also reflect light."))
    args = {"source_id": hit["sourceId"], "page": hit["page"], "excerpt": hit["snippet"]}
    destination = client.post("/api/notebook/library/citation-target", json=args)
    assert destination.status_code == 200 and destination.json()["uri"] == hit["uri"]
    assert call_tool(svc, "notebook_citation_target", args) == destination.json()
    fallback = call_tool(svc, "notebook_citation_target", {**args, "excerpt": "A quote from an older copy"})
    assert fallback["chunkId"] is None and fallback["uri"] == hit["uri"].split("#")[0]


def test_save_and_reuse_a_named_practice_set(client):
    svc = client.services
    for qid in ("optics-one", "optics-two"):
        svc.store.put("question", {"id": qid, "subjectId": "sub1", "prompt": "Invented prism question"})
    data = {"name": "  Prism review ", "question_ids": ["optics-two", "optics-one", "optics-two"]}
    response = client.post("/api/study/practice-sets", json=data)
    assert response.status_code == 200
    saved = response.json()["set"]
    assert saved["name"] == "Prism review" and saved["questionIds"] == ["optics-two", "optics-one"]
    assert call_tool(svc, "notebook_practice_set_save", data)["set"] == saved
    assert client.get("/api/study/practice-sets").json() == call_tool(svc, "notebook_practice_sets", {}) == {"sets": [saved]}
    sessions = [call_tool(svc, "notebook_practice_selection", {"question_ids": saved["questionIds"]})["session"] for _ in range(2)]
    assert sessions[0]["id"] != sessions[1]["id"] and sessions[1]["questionIds"] == saved["questionIds"]
    assert client.delete("/api/study/practice-sets/" + saved["id"]).json() == {"removed": True}
    assert client.get("/api/study/practice-sets").json() == {"sets": []}
    assert all(svc.store.get("session", session["id"]) for session in sessions)


def test_archive_saved_passages_with_notes_and_exact_links(client, monkeypatch):
    from hypatia.notebook import family_library

    svc = client.services
    svc.store.put("subject", {"id": "sub1", "name": "Invented optics"})
    source, _ = sources.save_upload(svc, "sub1", "Prism.md", b"# Invented concept\nThe prism splits light.")
    sources.index_source(svc, source["id"], embed=False)
    hit = call_tool(svc, "notebook_search", {"query": "prism"})["passages"][0]
    saved = call_tool(svc, "notebook_bookmark_save", {"source_id": hit["sourceId"], "chunk_id": hit["chunkId"],
                                                       "note": "Check the spectrum next time."})["bookmark"]
    calls = []

    def archive(app, tool, args, **kwargs):
        assert (app, tool) == ("kafka", "doc_add_text")
        calls.append(args)
        result = {"created": True, "documents": [{"id": "prism-archive"}]} if len(calls) == 1 else {
            "created": False, "duplicate_of": "prism-archive",
        }
        return {"ok": True, "result": result}

    monkeypatch.setattr(family_library.family, "call", archive)
    args = {"title": "Prism notes", "bookmark_ids": [saved["id"], saved["id"], "missing"]}
    response = client.post("/api/notebook/library/bookmarks/archive", json=args)
    assert response.status_code == 200 and response.json() == {
        "status": "archived", "created": True, "uri": "hoard://kafka/document/prism-archive", "included": 1, "skipped": 1,
    }
    receipt = call_tool(svc, "notebook_bookmarks_archive", args)
    assert receipt["uri"] == response.json()["uri"] and not receipt["created"]
    assert calls[0] == calls[1] and hit["uri"] in calls[0]["text"] and "Check the spectrum next time." in calls[0]["text"]


def test_save_an_evidence_report_from_an_annotated_passage(client, monkeypatch):
    from hypatia.notebook import evidence

    svc = client.services
    monkeypatch.setattr(evidence.worker, "submit_index", lambda *args: None)
    svc.store.put("subject", {"id": "sub1", "name": "Invented optics"})
    source, _ = sources.save_upload(svc, "sub1", "Evidence.md", b"# Invented concept\nThe prism splits light.")
    sources.index_source(svc, source["id"], embed=False)
    hit = call_tool(svc, "notebook_search", {"query": "prism"})["passages"][0]
    entry = call_tool(svc, "notebook_bookmark_save", {"source_id": hit["sourceId"], "chunk_id": hit["chunkId"],
                                                       "note": "Check the shape of the spectrum."})["bookmark"]
    args = {"subject": "sub1", "title": "Synthetic prism", "claim": "The prism bends light.",
            "questions": ["What changes with angle?"], "bookmark_ids": [entry["id"]]}
    response = client.post("/api/notebook/library/evidence", json=args)
    assert response.status_code == 200
    report = response.json()
    assert report["claim"] == args["claim"] and report["questions"] == args["questions"]
    passage, = report["passages"]
    assert passage["note"] == entry["note"] and passage["chunkId"] == hit["chunkId"]
    assert passage["source"]["revision"] == source["sha256"]
    assert evidence._address(passage["source"]) == hit["uri"]
    assert call_tool(svc, "study_evidence_create", args) == report
    assert client.get("/api/notebook/library/evidence/" + report["id"]).json() == report
    indexed = sources.index_source(svc, report["sourceId"], embed=False)
    assert indexed["status"] == "indexed"


def test_receive_two_pages_and_replay_the_same_delivery(client, monkeypatch):
    from hypatia.notebook import evidence

    svc = client.services
    monkeypatch.setattr(evidence.worker, "submit_index", lambda *args: None)
    svc.store.put("subject", {"id": "sub1", "name": "Invented optics", "updatedAt": "notebook-r3"})
    origin = {"uri": "hoard://kafka/document/prism", "revision": "doc-r7"}
    args = {"v": 1, "request_id": "prism-pages", "flow_id": "study-prism", "origin": origin,
            "scope": {"sphere": "personal"}, "project": {"uri": "hoard://atlas/project/optics", "revision": "p1"},
            "payload": {"notebook": {"uri": "hoard://hypatia/subject/sub1", "revision": "notebook-r2"},
                        "passages": [{"source": {**origin, "locator": "page:2"}, "excerpt": "Two beams."},
                                     {"source": {**origin, "locator": "page:9"}, "excerpt": "Nine bands."}]}}
    receipt = client.post("/api/notebook/library/evidence/import", json=args).json()
    assert receipt["status"] == "done" and receipt["result"] == {
        "uri": "hoard://hypatia/subject/sub1", "revision": "notebook-r3",
    }
    assert call_tool(svc, "study_import_passages", args) == receipt
    assert client.get("/api/notebook/library/evidence/deliveries/prism-pages").json() == receipt
    assert call_tool(svc, "family_delivery_get", {"request_id": "prism-pages"}) == receipt
    record = call_tool(svc, "study_evidence_get", {"id": receipt["details"]["report_id"]})
    assert record["passages"] == args["payload"]["passages"] and record["reference"] == receipt["outputs"][0]
    assert record["context"]["origin"] == origin
    assert len(evidence.listing(svc)["reports"]) == 1


def test_send_evidence_and_keep_destination_receipts(client, monkeypatch):
    from hypatia.notebook import evidence

    svc = client.services
    monkeypatch.setattr(evidence.worker, "submit_index", lambda *args: None)
    svc.store.put("subject", {"id": "sub1", "name": "Invented optics"})
    origin = {"uri": "hoard://kafka/document/prism", "revision": "doc-r4"}
    quotes = [{"source": {**origin, "locator": "page:8"}, "excerpt": "A fictitious beam divides."}]
    imported = call_tool(svc, "study_import_passages", {
        "v": 1, "request_id": "prism-send", "flow_id": "study-prism", "origin": origin,
        "scope": {"sphere": "work", "project": "optics"}, "project": {"uri": "hoard://atlas/project/optics", "revision": "p1"},
        "payload": {"notebook": {"uri": "hoard://hypatia/subject/sub1", "revision": "s1"}, "passages": quotes},
    })
    report_id = imported["details"]["report_id"]
    kinds = {"darwin": "idea", "writer": "project", "coase": "hypothesis"}
    calls = []

    def remote(app, tool, envelope, **kwargs):
        calls.append((app, tool, envelope))
        rid = envelope["request_id"]
        if app == "darwin" and tool != "family_delivery_get":
            return {"ok": True, "result": {"status": "pending", "request_id": rid, "job_id": "synthetic"}}
        return {"ok": True, "result": {"status": "done", "request_id": rid, "outputs": [], "details": {},
                                      "result": {"uri": f"hoard://{app}/{kinds[app]}/optics", "revision": "dst-r1"}}}

    monkeypatch.setattr(evidence.family, "call", remote)
    args = {"app": "darwin", "claim": "A prism divides light."}
    pending = client.post(f"/api/notebook/library/evidence/{report_id}/send", json=args).json()
    assert pending["status"] == "pending"
    status_args = {"id": report_id, "request_id": pending["request_id"]}
    done = call_tool(svc, "study_evidence_send_status", status_args)
    assert done["result"]["uri"] == "hoard://darwin/idea/optics"
    assert call_tool(svc, "study_evidence_send", {"id": report_id, **args}) == done
    for app, kind in (("coase", "case"), ("writer", "project")):
        target = {"uri": f"hoard://{app}/{kind}/optics", "revision": "base-r2"}
        result = call_tool(svc, "study_evidence_send", {"id": report_id, **args, "app": app, "target": target})
        assert result["status"] == "done"
    assert [tool for _, tool, _ in calls] == [
        "discovery_from_evidence", "family_delivery_get", "case_attach_hypothesis", "draft_from_evidence",
    ]
    assert calls[0][2]["payload"]["evidence"] == calls[2][2]["payload"]["evidence"] == quotes
    assert calls[0][2]["flow_id"] == "study-prism" and calls[0][2]["origin"] == imported["outputs"][0]
    assert calls[2][2]["payload"]["case"]["revision"] == "base-r2"
    assert calls[3][2]["payload"]["sections"][0]["citations"] == quotes
    assert {item["app"] for item in evidence.get(svc, report_id)["sent"]} == set(kinds)


def test_send_selected_citations_with_the_exact_page_and_revision(client, monkeypatch):
    from hypatia.notebook import evidence

    svc = client.services
    subject = {"id": "sub1", "name": "Invented optics"}
    svc.store.put("subject", subject)
    document = {"uri": "hoard://kafka/document/prism", "revision": "doc-r4"}
    passages = [{"source": {**document, "locator": f"page:{page}"}, "excerpt": f"Invented page {page}"}
                for page in (2, 8, 11)]
    with svc.db.tx():
        report = evidence._save(svc, subject, "An optical report", "A test claim", [], passages)
    envelopes = []

    def remote(app, tool, envelope, **kwargs):
        envelopes.append(envelope)
        return {"ok": True, "result": {"status": "done",
                                      "result": {"uri": "hoard://writer/project/optics", "revision": "draft-r2"}}}

    monkeypatch.setattr(evidence.family, "call", remote)
    args = {"app": "writer", "project": {"uri": "hoard://atlas/project/optics", "revision": "p1"},
            "target": {"uri": "hoard://writer/project/optics", "revision": "draft-r1"},
            "passage_order": [3, 1]}
    receipt = client.post(f"/api/notebook/library/evidence/{report['id']}/send", json=args).json()
    assert receipt["status"] == "done"
    assert call_tool(svc, "study_evidence_send", {"id": report["id"], **args}) == receipt
    assert len(envelopes) == 1
    assert envelopes[0]["payload"]["sections"][0]["citations"] == [passages[2], passages[0]]
    args["passage_order"] = [2]
    another = call_tool(svc, "study_evidence_send", {"id": report["id"], **args})
    assert another["request_id"] != receipt["request_id"]
    assert envelopes[1]["payload"]["sections"][0]["citations"] == [passages[1]]
    assert evidence.get(svc, report["id"])["passages"] == passages


def test_save_pending_evidence_question_as_a_review_card(client, monkeypatch):
    from hypatia.notebook import evidence

    svc = client.services
    monkeypatch.setattr(evidence.worker, "submit_index", lambda *args: None)
    svc.store.put("subject", {"id": "sub1", "name": "Invented optics"})
    with svc.db.tx():
        report = evidence._save(svc, svc.resolve_subject("sub1"), "Invented refraction", "The prism bends light.",
                                ["What changes when the prism rotates?"],
                                [{"source": {"uri": "hoard://kafka/document/prism", "revision": "doc-r4", "locator": "page:8"},
                                  "excerpt": "A fictitious beam divides."}])
    args = {"index": 0, "answer": "The angle of the refracted ray changes."}
    body = client.post(f"/api/notebook/library/evidence/{report['id']}/review", json=args)
    assert body.status_code == 200 and not body.json()["existing"]
    question_id = body.json()["questionId"]
    question = svc.store.get("question", question_id)
    assert question["subjectId"] == "sub1" and question["prompt"] == report["questions"][0]
    assert question["modelAnswer"] == args["answer"] and report["id"] in question["explanation"]
    assert call_tool(svc, "study_evidence_review_card", {**args, "id": report["id"]}) == {
        "questionId": question_id, "existing": True,
    }
    assert client.get(f"/api/notebook/library/evidence/{report['id']}").json()["reviewCards"] == {"0": question_id}
    with svc.db.tx():
        second = evidence._save(svc, svc.resolve_subject("sub1"), "A second invented study", "Another claim.",
                                report["questions"], report["passages"])
    repeated = call_tool(svc, "study_evidence_review_card", {**args, "id": second["id"]})
    assert repeated == {"questionId": question_id, "existing": True}
    explanation = svc.store.get("question", question_id)["explanation"]
    assert report["id"] in explanation and second["id"] in explanation


def test_evidence_address_is_distinct_from_the_indexed_source_and_available_for_saved_reports(client):
    svc = client.services
    stored = {"id": "fic-report", "reference": {"uri": "hoard://hypatia/document/fic-source", "revision": "doc-r4"}}
    svc.store.kv_set("studyEvidence:fic-report", stored)
    api = client.get("/api/notebook/library/evidence/fic-report")
    assert api.status_code == 200 and api.json() == call_tool(svc, "study_evidence_get", {"id": "fic-report"})
    assert api.json()["reference"] == stored["reference"]
    assert api.json()["reportRef"] == {"uri": "hoard://hypatia/citation/evidence%3Afic-report", "revision": "doc-r4"}


def test_publish_evidence_with_its_project_and_exact_passage_references(client, monkeypatch):
    from hypatia.notebook import evidence

    svc = client.services
    svc.store.put("subject", {"id": "sub1", "name": "Invented optics"})
    origin = {"uri": "hoard://kafka/document/prism", "revision": "doc-r4"}
    scope = {"sphere": "work", "project": "optics"}
    with svc.db.tx():
        report = evidence._save(svc, svc.resolve_subject("sub1"), "Invented refraction", "The prism bends light.",
                                ["What changes when the prism rotates?"],
                                [{"source": {**origin, "locator": "page:8"}, "excerpt": "A fictitious beam divides.",
                                  "note": "The other lens needs checking."}], {"scope": scope, "origin": origin})
    calls = []

    def remember(record, **kwargs):
        calls.append((record, kwargs["idempotency_key"]))
        return {"ok": len(calls) > 1, "queued": len(calls) == 1}

    monkeypatch.setattr(evidence.fam_know, "remember", remember)
    args = {"id": report["id"]}
    pending = client.post(f"/api/notebook/library/evidence/{report['id']}/publish")
    assert pending.status_code == 200 and pending.json()["status"] == "pending"
    published = call_tool(svc, "study_evidence_publish", args)
    assert published["status"] == "published" and published["uri"] == evidence.get(svc, report["id"])["reportRef"]["uri"]
    assert call_tool(svc, "study_evidence_publish", args) == published and len(calls) == 2 and calls[0] == calls[1]
    record, _ = calls[0]
    assert record["scope"] == scope and record["meta"]["revision"] == published["revision"]
    assert {"The other lens needs checking.", origin["uri"] + "#page:8", "Revision: doc-r4"} <= set(record["text"].splitlines())


def test_start_practice_for_evidence_cards_in_report_order(client):
    svc = client.services
    svc.store.kv_set("studyEvidence:prism-report", {
        "id": "prism-report", "reference": {"revision": "doc-r4"},
        "questions": ["Invented first question", "An unanswered question", "Invented last question"],
    })
    for ident in ("first-card", "last-card"):
        svc.store.put("question", {"id": ident, "subjectId": "sub1"})
    svc.store.kv_set("studyEvidenceReview:prism-report", {"2": "last-card", "1": "deleted-card", "0": "first-card"})
    response = client.post("/api/notebook/library/evidence/prism-report/practice")
    assert response.status_code == 200
    session = response.json()["session"]
    assert session["questionIds"] == ["first-card", "last-card"] and session["answers"] == []
    second = call_tool(svc, "study_evidence_start_review", {"id": "prism-report"})["session"]
    assert second["questionIds"] == session["questionIds"] and second["id"] != session["id"]


def test_find_family_material_from_evidence_scope(client, monkeypatch):
    from hypatia.notebook import evidence

    svc = client.services
    scope = {"sphere": "work", "project": "invented-optics"}
    svc.store.kv_set("studyEvidence:prism-report", {
        "id": "prism-report", "reference": {"revision": "doc-r4"}, "title": "Synthetic prisms",
        "claim": "A prism splits one beam.", "context": {"scope": scope},
        "passages": [{"excerpt": "A violet ray appears."}],
    })
    item = {"uri": "hoard://kafka/document/prism", "locator": "page:8", "title": "Synthetic rays",
            "app": "kafka", "snippet": "The example shows two rays."}
    calls = []

    def memory(**kwargs):
        calls.append(kwargs)
        return {"ok": True, "items": [item]}

    monkeypatch.setattr(evidence.fam_related, "related", memory)
    response = client.get("/api/notebook/library/evidence/prism-report/related")
    assert response.status_code == 200 and response.json() == {"available": True, "items": [item]}
    assert call_tool(svc, "study_evidence_related", {"id": "prism-report"}) == response.json()
    assert calls[0] == calls[1] and calls[0]["scope"] == scope
    assert calls[0]["uri"] == "hoard://hypatia/citation/evidence%3Aprism-report"
    assert "A violet ray appears." in calls[0]["text"] and calls[0]["timeout_s"] == 3


def test_filter_evidence_catalogue_including_older_unspecialized_entries(client):
    svc = client.services
    old = {"id": "legacy", "title": "Óptica de prismas", "subjectName": "Laboratorio", "createdAt": "1"}
    other = {"id": "other", "title": "Óptica de lentes", "subjectName": "Física", "createdAt": "2"}
    unrelated = {"id": "other-title", "title": "Mecánica", "subjectName": "Laboratorio", "createdAt": "3"}
    svc.store.kv_set("studyEvidenceCatalogue", {"legacy": old, "other": {**other, "subjectId": "sub2"},
                                                "other-title": {**unrelated, "subjectId": "sub1"}})
    svc.store.kv_set("studyEvidence:legacy", {"subjectId": "sub1"})
    args = {"q": "optica LABORATORIO", "subject": "sub1"}
    response = client.get("/api/notebook/library/evidence", params=args)
    assert response.status_code == 200 and response.json() == {"reports": [old]}
    assert call_tool(svc, "study_evidence_list", args) == response.json()
    assert client.get("/api/notebook/library/evidence").json()["reports"] == [unrelated, other, old]


def test_save_evidence_revision_without_rewriting_the_original(client, monkeypatch):
    from hypatia.notebook import evidence

    svc = client.services
    monkeypatch.setattr(evidence.worker, "submit_index", lambda *args: None)
    svc.store.put("subject", {"id": "sub1", "name": "Invented optics"})
    with svc.db.tx():
        base = evidence._save(svc, svc.resolve_subject("sub1"), "A synthetic study", "Prism claim one.",
                              ["What is the angle?", "What is the speed?"],
                              [{"source": {"uri": "hoard://kafka/document/prism", "revision": "doc-r4", "locator": "page:8"},
                                "excerpt": "A fictitious beam divides.", "note": "Recheck the position."}])
    card = evidence.add_review_card(svc, evidence.EvidenceReviewArgs(id=base["id"], index=0, answer="A fictitious angle."))
    args = {"title": base["title"], "claim": "Prism claim two.", "questions": ["New question?", "What is the angle?"]}
    url = f"/api/notebook/library/evidence/{base['id']}/revisions"
    response = client.post(url, json=args)
    assert response.status_code == 200
    updated = response.json()
    assert updated["id"] != base["id"] and updated["reference"]["revision"] != base["reference"]["revision"]
    assert updated["previous"]["id"] == base["id"] and updated["previous"]["revision"] == base["reference"]["revision"]
    assert updated["passages"] == base["passages"] and updated["reviewCards"] == {"1": card["questionId"]}
    assert evidence.get(svc, base["id"])["claim"] == base["claim"]
    assert call_tool(svc, "study_evidence_revise", {**args, "id": base["id"]}) == updated


def test_archive_evidence_and_reopen_its_saved_receipt(client, monkeypatch):
    from hypatia.notebook import evidence, family_library

    svc = client.services
    svc.store.put("subject", {"id": "sub1", "name": "Invented optics"})
    with svc.db.tx():
        report = evidence._save(svc, svc.resolve_subject("sub1"), "A synthetic study", "An invented prism claim.",
                                ["What is the angle?"],
                                [{"source": {"uri": "hoard://kafka/document/prism", "revision": "doc-r4", "locator": "page:8"},
                                  "excerpt": "A fictitious beam divides.", "note": "Check the spectrum."}])
    calls = []

    def store_document(app, tool, args, **kwargs):
        calls.append((app, tool, args))
        return {"ok": True, "result": {"documents": [{"id": "FictitiousArchive"}], "created": True}}

    monkeypatch.setattr(family_library.family, "call", store_document)
    url = f"/api/notebook/library/evidence/{report['id']}"
    response = client.post(url + "/archive")
    assert response.status_code == 200 and response.json()["uri"] == "hoard://kafka/document/FictitiousArchive"
    assert client.get(url).json()["archive"] == response.json()
    assert call_tool(svc, "study_evidence_archive", {"id": report["id"]}) == response.json() and len(calls) == 1
    app, tool, args = calls[0]
    assert (app, tool) == ("kafka", "doc_add_text")
    assert {"hoard://kafka/document/prism#page:8", "Revision: doc-r4", "Check the spectrum.",
            response.json()["reportRef"]["uri"]} <= set(args["text"].splitlines())


def test_evidence_passage_addresses_preserve_the_order_and_report_revision(client):
    svc = client.services
    origin = {"uri": "hoard://kafka/document/prism", "revision": "doc-r4"}
    passages = [{"source": {**origin, "locator": "page:8"}, "excerpt": "A fictitious beam divides."},
                {"source": {**origin, "locator": "page:11"}, "excerpt": "A fictitious beam reflects."}]
    svc.store.kv_set("studyEvidence:prism-report", {
        "id": "prism-report", "reference": {"revision": "report-r2"}, "passages": passages,
    })
    response = client.get("/api/notebook/library/evidence/prism-report")
    assert response.status_code == 200 and response.json()["passages"] == passages
    refs = response.json()["passageRefs"]
    assert refs == [{"uri": f"hoard://hypatia/citation/evidence%3Aprism-report%3Aquote%3A{n}", "revision": "report-r2"}
                    for n in (1, 2)]
    assert call_tool(svc, "study_evidence_get", {"id": "prism-report"})["passageRefs"] == refs


def test_receive_an_evidence_delivery_into_an_existing_report(client, monkeypatch):
    from hypatia.notebook import evidence

    svc = client.services
    monkeypatch.setattr(evidence.worker, "submit_index", lambda *args: None)
    svc.store.put("subject", {"id": "sub1", "name": "Invented optics", "updatedAt": "s1"})
    origin = {"uri": "hoard://kafka/document/prism", "revision": "doc-r4"}
    existing = {"source": {**origin, "locator": "page:8"}, "excerpt": "A fictitious beam divides.", "note": "Check angle."}
    with svc.db.tx():
        base = evidence._save(svc, svc.resolve_subject("sub1"), "A synthetic study", "An invented prism claim.",
                              ["What is the angle?"], [existing])
    card = evidence.add_review_card(svc, evidence.EvidenceReviewArgs(id=base["id"], index=0, answer="A fictitious angle."))
    original = evidence.get(svc, base["id"])
    second = {"source": {**origin, "locator": "page:9"}, "excerpt": "A fictitious ray reflects."}
    envelope = {"v": 1, "request_id": "incoming-pages", "flow_id": "study-prism", "origin": origin,
                "scope": {"sphere": "personal"}, "project": {"uri": "hoard://atlas/project/optics", "revision": "p1"},
                "payload": {"notebook": original["reportRef"], "passages": [second]}}
    response = client.post("/api/notebook/library/evidence/import", json=envelope)
    receipt = response.json()
    assert response.status_code == 200 and receipt["status"] == "done"
    assert receipt["result"] == {"uri": "hoard://hypatia/subject/sub1", "revision": "s1"}
    assert call_tool(svc, "study_import_passages", envelope) == receipt
    updated = evidence.get(svc, receipt["details"]["report_id"])
    assert updated["previous"]["id"] == base["id"] and receipt["outputs"][1] == updated["reportRef"]
    assert updated["passages"] == [existing, second] and updated["incoming"]["origin"] == origin
    assert updated["reviewCards"] == {"0": card["questionId"]} and evidence.get(svc, base["id"]) == original


def test_select_and_reorder_citations_in_a_new_evidence_revision(client, monkeypatch):
    from hypatia.notebook import evidence

    svc = client.services
    monkeypatch.setattr(evidence.worker, "submit_index", lambda *args: None)
    svc.store.put("subject", {"id": "sub1", "name": "Invented optics"})
    origin = {"uri": "hoard://kafka/document/prism", "revision": "doc-r4"}
    passages = [{"source": {**origin, "locator": f"page:{n}"}, "excerpt": f"Fictitious beam {n}."}
                for n in (2, 5, 9)]
    with svc.db.tx():
        base = evidence._save(svc, svc.resolve_subject("sub1"), "A synthetic study", "An invented prism claim.", [], passages)
    args = {"title": base["title"], "claim": base["claim"], "questions": [], "passage_order": [3, 1]}
    response = client.post(f"/api/notebook/library/evidence/{base['id']}/revisions", json=args)
    assert response.status_code == 200 and response.json()["passages"] == [passages[2], passages[0]]
    assert call_tool(svc, "study_evidence_revise", {**args, "id": base["id"]}) == response.json()
    assert evidence.get(svc, base["id"])["passages"] == passages


def test_evidence_history_includes_previous_and_sibling_revisions(client, monkeypatch):
    from hypatia.notebook import evidence

    svc = client.services
    monkeypatch.setattr(evidence.worker, "submit_index", lambda *args: None)
    svc.store.put("subject", {"id": "sub1", "name": "Invented optics"})
    with svc.db.tx():
        subject = svc.resolve_subject("sub1")
        passages = [{"source": {"uri": "hoard://kafka/document/prism", "revision": "doc-r4", "locator": "page:8"},
                     "excerpt": "A fictitious beam divides."}]
        base = evidence._save(svc, subject, "A synthetic study", "Initial claim.", [], passages)
        evidence._save(svc, subject, "Unrelated study", "Another claim.", [], passages)
    first, sibling = [evidence.revise(svc, evidence.EvidenceRevisionArgs(
        id=base["id"], title=title, claim=base["claim"], questions=[],
    )) for title in ("First follow-up", "Second follow-up")]
    catalogue = svc.store.kv_get(evidence.CATALOGUE)
    catalogue[first["id"]].pop("previousId")
    svc.store.kv_set(evidence.CATALOGUE, catalogue)
    response = client.get(f"/api/notebook/library/evidence/{first['id']}/history")
    assert response.status_code == 200 and response.json() == call_tool(svc, "study_evidence_history", {"id": sibling["id"]})
    versions = response.json()["revisions"]
    assert versions[0]["id"] == base["id"] and versions[0]["previousId"] is None
    assert {version["id"] for version in versions[1:]} == {first["id"], sibling["id"]}
    assert all(version["previousId"] == base["id"] and version["depth"] == 1 for version in versions[1:])


def test_compare_evidence_revisions_with_exact_citation_addresses(client, monkeypatch):
    from hypatia.notebook import evidence

    svc = client.services
    monkeypatch.setattr(evidence.worker, "submit_index", lambda *args: None)
    subject = {"id": "sub1", "name": "Invented optics"}
    svc.store.put("subject", subject)
    document = {"uri": "hoard://kafka/document/prism", "revision": "doc-r4"}
    passages = [{"source": {**document, "locator": f"page:{page}"}, "excerpt": f"Invented page {page}"}
                for page in (2, 8, 11, 12)]
    with svc.db.tx():
        initial = evidence._save(svc, subject, "Old claim", "A test claim", ["What moves?"], passages[:3])
        next_report = evidence._save(svc, subject, "New claim", "A revised claim", ["What stays?"], [
            passages[2], {**passages[1], "note": "The aperture changed."}, passages[3],
        ], previous={**evidence.get(svc, initial["id"])["reportRef"], "id": initial["id"]})
    response = client.get(f"/api/notebook/library/evidence/{next_report['id']}/compare", params={"base": initial["id"]})
    result = call_tool(svc, "study_evidence_compare", {"id": next_report["id"], "base": initial["id"]})
    assert response.status_code == 200 and result == response.json()
    assert result["fields"] == {"title": {"before": "Old claim", "after": "New claim"},
                                "claim": {"before": "A test claim", "after": "A revised claim"},
                                "questions": {"before": ["What moves?"], "after": ["What stays?"]}}
    citations = result["citations"]
    assert [item["passage"]["source"] for item in citations["added"]] == [passages[3]["source"]]
    assert [item["passage"]["source"] for item in citations["removed"]] == [passages[0]["source"]]
    moved, annotated = citations["changed"]
    assert moved["moved"] and moved["before"]["position"] == 3 and moved["after"]["position"] == 1
    assert moved["before"]["ref"] == evidence.get(svc, initial["id"])["passageRefs"][2]
    assert moved["after"]["ref"] == evidence.get(svc, next_report["id"])["passageRefs"][0]
    assert annotated["noteChanged"] and annotated["after"]["passage"]["note"] == "The aperture changed."


def test_filter_evidence_to_the_latest_revision_of_each_branch(client, monkeypatch):
    from hypatia.notebook import evidence

    svc = client.services
    monkeypatch.setattr(evidence.worker, "submit_index", lambda *args: None)
    subject = {"id": "sub1", "name": "Invented optics"}
    svc.store.put("subject", subject)
    passages = [{"source": {"uri": "hoard://kafka/document/prism", "revision": "doc-r4", "locator": "page:8"},
                 "excerpt": "A fictitious beam divides."}]
    with svc.db.tx():
        initial = evidence._save(svc, subject, "First prism", "A test claim", [], passages)
    first, alternative = [evidence.revise(svc, evidence.EvidenceRevisionArgs(
        id=initial["id"], title=title, claim=initial["claim"], questions=[],
    )) for title in ("Prism in light", "Prism in shade")]
    latest = evidence.revise(svc, evidence.EvidenceRevisionArgs(
        id=first["id"], title="Prism in daylight", claim=initial["claim"], questions=[],
    ))
    stored = svc.store.kv_get(evidence.CATALOGUE)
    stored[latest["id"]].pop("previousId")
    svc.store.kv_set(evidence.CATALOGUE, stored)
    query = {"q": "prism", "subject": "sub1", "latest_only": True}
    response = client.get("/api/notebook/library/evidence", params=query)
    assert response.status_code == 200 and response.json() == call_tool(svc, "study_evidence_list", query)
    assert {item["id"] for item in response.json()["reports"]} == {latest["id"], alternative["id"]}
    assert len(evidence.listing(svc)["reports"]) == 4
    assert evidence.listing(svc, q="first", latest_only=True)["reports"] == []


def test_sent_evidence_receipt_keeps_selected_pages_when_confirmed(client, monkeypatch):
    from hypatia.notebook import evidence

    svc = client.services
    subject = {"id": "sub1", "name": "Invented optics"}
    svc.store.put("subject", subject)
    document = {"uri": "hoard://kafka/document/prism", "revision": "doc-r4"}
    passages = [{"source": {**document, "locator": f"page:{page}"}, "excerpt": f"Invented page {page}"}
                for page in (2, 8, 11)]
    with svc.db.tx():
        saved = evidence._save(svc, subject, "Prism report", "Fictitious claim", [], passages)
    report = evidence.get(svc, saved["id"])
    calls = []

    def remote(app, tool, envelope, **kwargs):
        calls.append(tool)
        if tool == "family_delivery_get":
            return {"ok": True, "result": {"status": "done",
                                          "result": {"uri": "hoard://darwin/idea/optics", "revision": "idea-r1"}}}
        return {"ok": True, "result": {"status": "pending", "job_id": "invented-evidence-job"}}

    monkeypatch.setattr(evidence.family, "call", remote)
    args = {"app": "darwin", "claim": "Claim used in the delivery", "passage_order": [3, 1],
            "project": {"uri": "hoard://atlas/project/optics", "revision": "p1"}}
    path = f"/api/notebook/library/evidence/{report['id']}"
    receipt = client.post(f"{path}/send", json=args).json()
    selection = {"claim": args["claim"], "citations": [
        {"position": position, "ref": report["passageRefs"][position - 1],
         "source": passages[position - 1]["source"]} for position in (3, 1)
    ]}
    assert receipt["status"] == "pending" and receipt["sentEvidence"] == selection
    confirmed = client.post(f"{path}/sent/{receipt['request_id']}").json()
    assert confirmed["status"] == "done" and confirmed["sentEvidence"] == selection
    assert call_tool(svc, "study_evidence_send", {"id": report["id"], **args}) == confirmed
    assert client.get(path).json()["sent"] == [confirmed]
    assert calls == ["discovery_from_evidence", "family_delivery_get"]


def test_download_annotated_evidence_markdown_with_exact_links(client):
    from hypatia.notebook import evidence

    svc = client.services
    subject = {"id": "sub1", "name": "Invented optics"}
    svc.store.put("subject", subject)
    document = {"uri": "hoard://kafka/document/prism", "revision": "doc-r4"}
    passages = [{"source": {**document, "locator": "page:8"}, "excerpt": "First line.\nSecond line.", "note": "Fictitious note"},
                {"source": {**document, "locator": "page:11"}, "excerpt": "Another page."}]
    with svc.db.tx():
        saved = evidence._save(svc, subject, "An optical report", "A test claim", ["What moves?"], passages)
    report = evidence.get(svc, saved["id"])
    url = f"/api/notebook/library/evidence/{report['id']}/markdown"
    response = client.get(url, params={"language": "en"})
    export = call_tool(svc, "study_evidence_markdown", {"id": report["id"], "language": "en"})
    assert response.status_code == 200 and response.json() == export
    assert export["filename"] == f"evidence-{report['id']}.md"
    content = export["markdown"]
    assert content.startswith("# An optical report\n")
    for phrase in ("## Claim", "A test claim", "- What moves?", "Fictitious note", "> First line.\n> Second line."):
        assert phrase in content
    assert content.index("#page:8") < content.index("#page:11")
    assert report["reportRef"]["uri"] in content
    for ref, locator in zip(report["passageRefs"], ("page:8", "page:11")):
        assert f"(<{ref['uri']}>)" in content
        assert f"(<{document['uri']}#{locator}>)" in content
    assert "## Pasajes citados" in client.get(url).json()["markdown"]


def test_reuse_selected_report_citations_when_creating_and_revising(client, monkeypatch):
    from hypatia.notebook import evidence

    svc = client.services
    monkeypatch.setattr(evidence.worker, "submit_index", lambda *args: None)
    subject = {"id": "sub1", "name": "Invented optics"}
    svc.store.put("subject", subject)
    document = {"uri": "hoard://kafka/document/prism", "revision": "doc-r4"}
    passages = [{"source": {**document, "locator": f"page:{n}"}, "excerpt": f"Fictitious page {n}.", "note": f"Note {n}."}
                for n in (2, 8, 11)]
    with svc.db.tx():
        first = evidence._save(svc, subject, "First study", "Fictitious claim", [], passages[:2])
        second = evidence._save(svc, subject, "Second study", "Different claim", [], passages[1:])
    first = evidence.get(svc, first["id"])
    second = evidence.get(svc, second["id"])
    args = {"subject": "sub1", "title": "Combined study", "claim": "A test claim", "questions": ["What moves?"],
            "citations": [{"report_id": first["id"], "positions": [2]},
                          {"report_id": second["id"], "positions": [1, 2]}]}
    path = "/api/notebook/library/evidence"
    response = client.post(path, json=args)
    assert response.status_code == 200 and response.json() == call_tool(svc, "study_evidence_create", args)
    created = response.json()
    assert created["passages"] == [
        {**passages[1], "reusedFrom": {"reportId": first["id"], "position": 2, "ref": first["passageRefs"][1]}},
        {**passages[2], "reusedFrom": {"reportId": second["id"], "position": 2, "ref": second["passageRefs"][1]}},
    ]
    edited = call_tool(svc, "study_evidence_revise", {
        "id": created["id"], "title": created["title"], "claim": created["claim"], "questions": created["questions"],
        "citations": [{"report_id": first["id"], "positions": [1]}],
    })
    assert edited["id"] != created["id"] and edited["previous"]["id"] == created["id"]
    assert edited["passages"][2]["reusedFrom"]["ref"] == first["passageRefs"][0]
    assert evidence.get(svc, first["id"]) == first and evidence.get(svc, second["id"]) == second
    assert evidence.get(svc, created["id"]) == created


def test_revise_citation_notes_without_modifying_the_source_revision(client, monkeypatch):
    from hypatia.notebook import evidence

    svc = client.services
    monkeypatch.setattr(evidence.worker, "submit_index", lambda *args: None)
    subject = {"id": "sub1", "name": "Invented optics"}
    svc.store.put("subject", subject)
    document = {"uri": "hoard://kafka/document/prism", "revision": "doc-r4"}
    passages = [{"source": {**document, "locator": f"page:{n}"}, "excerpt": f"Fictitious page {n}.", "note": f"Note {n}."}
                for n in (2, 8)]
    with svc.db.tx():
        saved = evidence._save(svc, subject, "A prism study", "Fictitious claim", [], passages)
    args = {"title": saved["title"], "claim": saved["claim"], "questions": [], "passage_order": [2, 1],
            "passage_notes": {"1": "A revised note.", "2": ""}}
    result = client.post(f"/api/notebook/library/evidence/{saved['id']}/revisions", json=args)
    assert result.status_code == 200 and result.json() == call_tool(svc, "study_evidence_revise", {"id": saved["id"], **args})
    revised = result.json()
    assert [item["source"]["locator"] for item in revised["passages"]] == ["page:8", "page:2"]
    assert [item["note"] for item in revised["passages"]] == ["", "A revised note."]
    assert evidence.get(svc, saved["id"])["passages"] == passages


def test_delivery_receipt_keeps_project_and_destination_for_reuse(client, monkeypatch):
    from hypatia.notebook import evidence

    svc = client.services
    subject = {"id": "sub1", "name": "Invented optics"}
    svc.store.put("subject", subject)
    passages = [{"source": {"uri": "hoard://kafka/document/prism", "revision": "doc-r4", "locator": "page:8"},
                 "excerpt": "A fictional beam is bent."}]
    with svc.db.tx():
        saved = evidence._save(svc, subject, "A prism study", "Fictitious claim", [], passages)
    calls = []

    def remote(app, tool, envelope, **kwargs):
        calls.append(tool)
        if tool == "family_delivery_get":
            return {"ok": True, "result": {"status": "done",
                                          "result": {"uri": "hoard://coase/hypothesis/optics", "revision": "hyp-r1"}}}
        return {"ok": True, "result": {"status": "pending", "job_id": "invented-evidence-job"}}

    monkeypatch.setattr(evidence.family, "call", remote)
    destination = {"project": {"uri": "hoard://atlas/project/optics", "revision": "project-r2"},
                   "target": {"uri": "hoard://coase/case/optics", "revision": "case-r5"}}
    args = {"app": "coase", **destination}
    url = f"/api/notebook/library/evidence/{saved['id']}"
    receipt = client.post(f"{url}/send", json=args).json()
    assert receipt["status"] == "pending" and receipt["destination"] == destination
    done = client.post(f"{url}/sent/{receipt['request_id']}").json()
    assert done["status"] == "done" and done["destination"] == destination
    assert client.get(url).json()["sent"] == [done]
    assert call_tool(svc, "study_evidence_send", {"id": saved["id"], **args}) == done
    assert calls == ["case_attach_hypothesis", "family_delivery_get"]


def test_download_one_citation_with_its_original_number_and_note(client):
    from hypatia.notebook import evidence

    svc = client.services
    subject = {"id": "sub1", "name": "Invented optics"}
    svc.store.put("subject", subject)
    document = {"uri": "hoard://kafka/document/prism", "revision": "doc-r4"}
    passages = [{"source": {**document, "locator": f"page:{n}"}, "excerpt": f"Fictitious page {n}.", "note": f"Note {n}."}
                for n in (2, 8)]
    with svc.db.tx():
        saved = evidence._save(svc, subject, "A prism study", "Fictitious claim", ["A test question"], passages)
    path = f"/api/notebook/library/evidence/{saved['id']}/markdown"
    response = client.get(path, params={"position": 2, "language": "en"})
    args = {"id": saved["id"], "position": 2, "language": "en"}
    assert response.status_code == 200 and response.json() == call_tool(svc, "study_evidence_markdown", args)
    content = response.json()["markdown"]
    assert response.json()["filename"].endswith("-citation-2.md")
    assert "Citation 2" in content and "Note 8." in content and "#page:8" in content
    assert "Citation 1" not in content and "Note 2." not in content and "A test question" not in content
