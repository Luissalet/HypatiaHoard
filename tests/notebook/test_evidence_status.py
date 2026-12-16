from hypatia.agent_tools import call_tool
from hypatia.notebook import evidence_status, sources


def _report(svc, tmp_path, text):
    document = tmp_path / "Offer.md"
    document.write_text(text, encoding="utf-8")
    added = sources.add_paths(svc, "sub1", str(document))["sources"][0]
    sources.index_source(svc, added["id"], embed=False)
    hit = call_tool(svc, "notebook_search", {"query": "supplier"})["passages"][0]
    saved = call_tool(svc, "notebook_bookmark_save", {"source_id": added["id"], "chunk_id": hit["chunkId"], "note": "Key figure"})["bookmark"]
    report = call_tool(svc, "study_evidence_create", {"subject": "sub1", "title": "Purchase", "claim": "Supplier B is cheaper",
                                                      "questions": ["Does it include shipping?"], "bookmark_ids": [saved["id"]]})
    return document, report


def test_a_corrected_source_marks_the_citation_and_a_revision_takes_the_new_text(client, tmp_path, monkeypatch):
    svc = client.services
    svc.store.put("subject", {"id": "sub1", "name": "Invented purchasing"})
    monkeypatch.setattr(evidence_status.worker, "submit_index", lambda *args, **kwargs: None)
    document, report = _report(svc, tmp_path, "# Offer\nThe invented supplier B lowers the cost by 12 percent in the first year.\n")
    passage = report["passages"][0]
    quote = {"source": passage["source"], "excerpt": passage["excerpt"]}
    assert call_tool(svc, "study_evidence_check", {"id": report["id"]})["passages"][0]["state"] == "current"

    document.write_text("# Offer\nThe invented supplier B lowers the cost by 12 percent in the first year.\n\nAn added remark.\n", encoding="utf-8")
    assert call_tool(svc, "family_reference_status", {"quotes": [quote]})["items"][0]["state"] in ("kept", "changed")

    document.write_text("# Offer\nThe invented supplier B lowers the cost by 4 percent in the first year.\n", encoding="utf-8")
    checked = call_tool(svc, "study_evidence_check", {"id": report["id"]})
    assert checked["outdated"] == 1 and "4 percent" in checked["passages"][0]["current_excerpt"]
    assert call_tool(svc, "study_evidence_get", {"id": report["id"]})["passages"][0]["excerpt"] == passage["excerpt"]

    revised = call_tool(svc, "study_evidence_refresh", {"id": report["id"]})
    assert "4 percent" in revised["passages"][0]["excerpt"] and revised["passages"][0]["note"] == "Key figure"
    assert revised["previous"]["id"] == report["id"] and revised["check"]["outdated"] == 0

    document.write_text("# Other\nNothing alike remains here, only weather notes.\n", encoding="utf-8")
    assert call_tool(svc, "family_reference_status", {"quotes": [quote]})["items"][0]["state"] == "missing"


def test_other_apps_answer_for_their_own_passages(client, monkeypatch):
    svc = client.services
    svc.store.put("subject", {"id": "sub1", "name": "Invented purchasing"})
    monkeypatch.setattr(evidence_status.evidence.worker, "submit_index", lambda *args, **kwargs: None)
    origin = {"uri": "hoard://kafka/document/prism", "revision": "r1"}
    imported = call_tool(svc, "study_import_passages", {
        "v": 1, "request_id": "r", "flow_id": "f", "origin": origin, "scope": {"sphere": "personal"},
        "project": {"uri": "hoard://atlas/project/p", "revision": "1"},
        "payload": {"notebook": {"uri": "hoard://hypatia/subject/sub1", "revision": "1"},
                    "passages": [{"source": {**origin, "locator": "page:2"}, "excerpt": "Two beams."}]}})
    report = {"id": imported["details"]["report_id"]}
    monkeypatch.setattr(evidence_status.family, "call", lambda *args, **kwargs: {"ok": False, "status": None, "error": "stopped"})
    assert call_tool(svc, "study_evidence_check", report)["passages"][0]["state"] == "unavailable"
    monkeypatch.setattr(evidence_status.family, "call", lambda *args, **kwargs: {"ok": True, "result": {"items": [{"state": "changed", "current_revision": "r2"}]}})
    assert call_tool(svc, "study_evidence_check", report)["outdated"] == 1
