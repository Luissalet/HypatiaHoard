import pytest

from hypatia.agent_tools import call_tool
from hypatia.notebook import evidence, proof_status, sources
from hypatia.notebook.local_proof import check_identity


@pytest.mark.parametrize("claim", [
    "x/x=1", "x^(-1)*x=1", "1/0=1/0", "1/(x-x) = 0", "x = x = x",
    "theorem example : True := by sorry", "x=x # note", "x=x\nother", "x=x+0.0", "0x10=16",
    "__import__('os')=0", "x**1000000=1", "(x^16)^16=1", "x//x=1",
])
def test_never_certify_unsupported_claims(claim):
    assert check_identity(claim) == {"status": "unsupported"}


def test_rational_coefficients_and_no_float_rounding():
    assert check_identity("(x + 1/2)^2 = x**2 + x + 1/4")["status"] == "verified"
    assert check_identity("9007199254740993*x = 9007199254740992*x")["difference"] == "x"
    assert check_identity("x^2=x")["status"] == "refuted"


def test_evidence_revision_scopes_checks_to_the_exact_manuscript(client, monkeypatch):
    svc = client.services
    monkeypatch.setattr(evidence.worker, "submit_index", lambda *args: None)
    svc.store.put("subject", {"id": "sub1", "name": "Algebra"})
    source, _ = sources.save_upload(svc, "sub1", "Algebra.md", b"# Binomial\nA polynomial identity.")
    sources.index_source(svc, source["id"], embed=False)
    hit = call_tool(svc, "notebook_search", {"query": "polynomial"})["passages"][0]
    mark = call_tool(svc, "notebook_bookmark_save", {"source_id": hit["sourceId"], "chunk_id": hit["chunkId"]})
    path = "/api/notebook/library/evidence"
    fields = {"title": "Binomial", "claim": "(x+1)^2 = x^2+2*x+1", "questions": []}
    first = call_tool(svc, "study_evidence_create", {**fields, "subject": "sub1", "bookmark_ids": [mark["bookmark"]["id"]]})
    base = path + "/" + first["id"]

    assert client.post(base + "/proof/identity").status_code == 400
    assert client.post(path + "/missing/proof/identity").status_code == 404
    manuscript = {"version": "v1", "manuscript_url": "https://example.org/article"}
    first_state = client.post(base + "/proof", json=manuscript).json()
    assert first_state["level"] == "manuscript" and "identity" not in first_state
    state = call_tool(svc, "study_evidence_identity", {"id": first["id"]})
    proof = state["identity"]
    assert proof["status"] == "verified" and proof["difference"] == "0"
    assert proof["statement"] == fields["claim"] and proof["reportRef"] == first["reportRef"]
    assert client.get(base).json()["proof"]["identity"] == proof
    assert state["level"] == "manuscript" and state["check"]["result"] == "not_run"

    v2 = call_tool(svc, "study_evidence_revise", {**fields, "claim": "x=x+1", "id": first["id"]})
    assert "identity" not in v2["proof"]
    v2ref = {**manuscript, "version": "v2", "formal_url": "https://example.org/proof.lean"}
    call_tool(svc, "study_evidence_proof_record", {"id": v2["id"], **v2ref})
    diff = call_tool(svc, "study_evidence_compare", {"id": v2["id"], "base": first["id"]})
    assert diff["fields"]["version"] == {"before": "v1", "after": "v2"}
    assert diff["fields"]["formal"]["after"] == v2ref["formal_url"]
    state = client.post(path + "/" + v2["id"] + "/proof/identity").json()
    assert state["identity"]["status"] == "refuted"
    assert state["level"] == "formalization_unchecked"
    assert call_tool(svc, "study_evidence_get", {"id": first["id"]})["proof"]["identity"] == proof
    changed = client.post(base + "/proof", json={**manuscript, "version": "v3"}).json()
    assert "identity" not in changed
    updated = client.post(base + "/proof", json={**manuscript, "statement": "x=x"}).json()
    assert "identity" not in updated
    diff = call_tool(svc, "study_evidence_compare", {"id": v2["id"], "base": first["id"]})
    assert diff["fields"]["statement"] == {"before": "x=x", "after": "x=x+1"}


def test_late_compilation_does_not_restore_replaced_metadata(client, monkeypatch, tmp_path):
    svc = client.services
    svc.store.put("subject", {"id": "sub1", "name": "Algebra"})
    with svc.db.tx():
        report = evidence._save(svc, svc.resolve_subject("sub1"), "Identity", "2+2=4", [],
                                [{"source": {"uri": "hoard://hypatia/document/math", "revision": "1"},
                                  "excerpt": "Example"}])
    path = tmp_path / "example.lean"
    path.write_text("theorem exact_result : 2 + 2 = 4 := by decide", encoding="utf-8")
    args = {"id": report["id"], "version": "v1", "formal_path": str(path), "formal_theorem": "exact_result"}
    call_tool(svc, "study_evidence_proof_record", args)

    def revise_during_run(file, data_dir):
        call_tool(svc, "study_evidence_proof_record", {**args, "version": "v2"})
        return None, file.parent, ""

    monkeypatch.setattr(proof_status, "_checker", revise_during_run)
    with pytest.raises(ValueError, match="changed"):
        proof_status.check(svc, proof_status.ProofCheckArgs(id=report["id"]))
    state = call_tool(svc, "study_evidence_proof_status", {"id": report["id"]})
    assert state["manuscript"]["version"] == "v2"
    assert state["check"]["result"] == "not_run"
