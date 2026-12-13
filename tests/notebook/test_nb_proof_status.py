"""Published result, available formalization and local check stay separate; a formal file alone never proves anything."""
import os
import subprocess

from hypatia.agent_tools import call_tool
from hypatia.notebook import evidence, proof_status


def _report(svc, claim="Every invented widget has an even number of corners."):
    svc.store.put("subject", {"id": "sub1", "name": "Invented algebra"})
    with svc.db.tx():
        return evidence._save(svc, svc.resolve_subject("sub1"), "Invented widget theorem (prueba)", claim, [],
                              [{"source": {"uri": "hoard://kafka/document/widgets", "revision": "ms-v1", "locator": "page:3"},
                                "excerpt": "Theorem 2. Every invented widget has an even number of corners."}])


def _lean_project(root, body="theorem widget_even : True := trivial\n"):
    root.mkdir(parents=True, exist_ok=True)
    (root / "lakefile.lean").write_text("import Lake\nopen Lake DSL\npackage widgets\n", encoding="utf-8")
    (root / "Widgets.lean").write_text(body, encoding="utf-8")
    return root


def _fake_checker(monkeypatch, returncode=0):
    calls = []
    monkeypatch.setattr(proof_status.shutil, "which", lambda name: f"C:/fake/{name}.exe" if name == "lake" else None)

    def run(command, cwd, timeout_s):
        calls.append(command)
        out = "Lake version 5.0.0 (prueba)" if command[-1] == "--version" else ("" if returncode == 0 else "error: widget")
        return subprocess.CompletedProcess(command, 0 if command[-1] == "--version" else returncode, out, "")

    monkeypatch.setattr(proof_status, "_run", run)
    return calls


def _formal(report_id, project, **extra):
    return {"id": report_id, "version": "v1", "formal_url": "https://example.org/widgets.lean", "formal_path": str(project),
            "formal_theorem": "widget_even", "formal_coverage": "complete", **extra}


def test_manuscript_without_formal_proof_is_only_a_published_result(client, monkeypatch):
    svc = client.services
    monkeypatch.setattr(evidence.worker, "submit_index", lambda *args: None)
    report = _report(svc)
    state = call_tool(svc, "study_evidence_proof_record", {"id": report["id"], "version": "v1",
                                                           "manuscript_url": "https://example.org/widgets-v1"})
    assert state["level"] == "manuscript" and state["label"] == "Solo manuscrito publicado"
    assert state["statement"] == report["claim"]
    assert state["formalization"]["available"] is False and state["check"]["result"] == "not_run"
    response = client.post(f"/api/notebook/library/evidence/{report['id']}/proof/check")
    assert response.status_code == 400   # nothing to check: no formalization recorded
    assert client.get(f"/api/notebook/library/evidence/{report['id']}").json()["proof"]["level"] == "manuscript"


def test_a_lean_file_is_not_a_proof_until_the_local_check_passes(client, monkeypatch, tmp_path):
    svc = client.services
    monkeypatch.setattr(evidence.worker, "submit_index", lambda *args: None)
    report = _report(svc)
    project = _lean_project(tmp_path / "widgets")
    state = call_tool(svc, "study_evidence_proof_record", _formal(report["id"], project))
    assert state["level"] == "formalization_unchecked" and "warning" in state

    monkeypatch.setattr(proof_status.shutil, "which", lambda name: None)
    state = call_tool(svc, "study_evidence_proof_check", {"id": report["id"]})
    assert state["check"]["result"] == "not_run" and "installed" in state["check"]["reason"]
    assert state["level"] == "formalization_unchecked"

    _fake_checker(monkeypatch, returncode=1)
    assert call_tool(svc, "study_evidence_proof_check", {"id": report["id"]})["level"] == "check_failed"

    calls = _fake_checker(monkeypatch)
    state = call_tool(svc, "study_evidence_proof_check", {"id": report["id"]})
    assert calls[0][-1] == "build" and state["level"] == "compiled" and state["check"]["current"]
    assert state["check"]["theorem_found"] and "caveat" in state
    assert state["check"]["tool_version"].startswith("Lake version")

    (project / "Widgets.lean").write_text("theorem widget_even : True := by sorry\n", encoding="utf-8")
    state = call_tool(svc, "study_evidence_proof_status", {"id": report["id"]})
    assert state["check"]["stale"] == ["files"] and state["level"] == "formalization_unchecked"
    state = call_tool(svc, "study_evidence_proof_check", {"id": report["id"]})
    assert state["check"]["holes"] == 1 and state["level"] == "compiled_partial"


def test_an_unrelated_file_that_compiles_is_not_linked_to_the_statement(client, monkeypatch, tmp_path):
    svc = client.services
    monkeypatch.setattr(evidence.worker, "submit_index", lambda *args: None)
    report = _report(svc, claim="2 + 2 = 5 for every invented widget.")
    project = _lean_project(tmp_path / "other", "theorem other : True := by trivial\n")
    _fake_checker(monkeypatch)
    call_tool(svc, "study_evidence_proof_record", _formal(report["id"], project))
    state = call_tool(svc, "study_evidence_proof_check", {"id": report["id"]})
    assert state["level"] == "compiled_unlinked" and not state["check"]["theorem_found"]
    call_tool(svc, "study_evidence_proof_record", _formal(report["id"], project, formal_theorem=""))
    assert call_tool(svc, "study_evidence_proof_status", {"id": report["id"]})["check"]["stale"] == ["formal_theorem"]


def test_a_new_version_or_a_missing_file_makes_the_run_stale(client, monkeypatch, tmp_path):
    svc = client.services
    monkeypatch.setattr(evidence.worker, "submit_index", lambda *args: None)
    report = _report(svc)
    project = _lean_project(tmp_path / "widgets")
    _fake_checker(monkeypatch)
    call_tool(svc, "study_evidence_proof_record", _formal(report["id"], project))
    assert call_tool(svc, "study_evidence_proof_check", {"id": report["id"]})["level"] == "compiled"
    state = call_tool(svc, "study_evidence_proof_record", _formal(report["id"], project, version="v2"))
    assert state["check"]["stale"] == ["version"] and state["level"] == "formalization_unchecked"
    assert call_tool(svc, "study_evidence_proof_check", {"id": report["id"]})["level"] == "compiled"
    for file in project.iterdir():
        file.unlink()
    project.rmdir()
    state = call_tool(svc, "study_evidence_proof_status", {"id": report["id"]})
    assert state["check"]["stale"] == ["missing"] and state["level"] == "formalization_unchecked"


def test_two_revisions_of_a_result_keep_their_own_standing(client, monkeypatch, tmp_path):
    svc = client.services
    monkeypatch.setattr(evidence.worker, "submit_index", lambda *args: None)
    first = _report(svc)
    project = _lean_project(tmp_path / "widgets")
    call_tool(svc, "study_evidence_proof_record", _formal(first["id"], project))
    _fake_checker(monkeypatch)
    assert call_tool(svc, "study_evidence_proof_check", {"id": first["id"]})["level"] == "compiled"

    second = call_tool(svc, "study_evidence_revise", {"id": first["id"], "title": first["title"],
                                                      "claim": "Every invented widget with a hinge has an even number of corners.",
                                                      "questions": []})
    assert second["id"] != first["id"]
    assert second["proof"]["level"] == "formalization_unchecked" and second["proof"]["check"]["stale"] == ["statement"]
    assert evidence.get(svc, first["id"])["proof"]["level"] == "compiled"

    call_tool(svc, "study_evidence_proof_record", _formal(second["id"], project, version="v2", formal_coverage="partial"))
    state = call_tool(svc, "study_evidence_proof_check", {"id": second["id"]})
    assert state["level"] == "compiled_partial" and state["manuscript"]["version"] == "v2"
    assert call_tool(svc, "study_evidence_proof_status", {"id": first["id"]})["manuscript"]["version"] == "v1"


def test_portable_lean_is_for_standalone_files_and_never_takes_precedence(client, monkeypatch, tmp_path):
    svc = client.services
    folder = svc.config.data_dir / "tools" / "lean" / "bin"
    folder.mkdir(parents=True)
    file = tmp_path / "space in name.lean"
    file.write_text("theorem exact_result : 2 + 2 = 4 := by decide", encoding="utf-8")
    initial_path = os.environ.get("PATH")
    monkeypatch.setattr(proof_status.shutil, "which", lambda name: None)
    assert client.get("/api/health").json()["proofCheckers"] == {"lean": None, "lake": None}
    runtime = folder / ("lean.exe" if os.name == "nt" else "lean")
    runtime.touch()
    runtime.chmod(0o755)
    assert client.get("/api/health").json()["proofCheckers"] == {"lean": "portable", "lake": None}
    checker = proof_status._checker
    assert checker(file, svc.config.data_dir)[0] == [str(runtime.resolve()), str(file.resolve())]
    assert os.environ.get("PATH") == initial_path
    monkeypatch.setattr(proof_status.shutil, "which", lambda name: "user-lean" if name == "lean" else None)
    assert checker(file, svc.config.data_dir)[0] == ["user-lean", str(file)]
    assert client.get("/api/health").json()["proofCheckers"]["lean"] == "path"

    monkeypatch.setattr(proof_status.shutil, "which", lambda name: None)
    project = _lean_project(tmp_path / "project")
    (folder / runtime.name.replace("lean", "lake")).touch()
    assert checker(project, svc.config.data_dir)[0] is None
    assert checker(project / "Widgets.lean", svc.config.data_dir)[0] is None
    (tmp_path / "lean-toolchain").write_text("leanprover/lean4:v4.20.0", encoding="utf-8")
    assert checker(file, svc.config.data_dir)[0] is None
    monkeypatch.chdir(tmp_path)
    assert checker(file.relative_to(tmp_path), svc.config.data_dir)[0] is None


def test_portable_relative_file_recorded_and_checked_from_api(client, monkeypatch, tmp_path):
    svc = client.services
    monkeypatch.setattr(evidence.worker, "submit_index", lambda *args: None)
    monkeypatch.setattr(proof_status.shutil, "which", lambda name: None)
    monkeypatch.chdir(tmp_path)
    report = _report(svc)
    file = tmp_path / "subdirectory" / "Widgets.lean"
    file.parent.mkdir()
    file.write_text("theorem widget_even : True := trivial", encoding="utf-8")
    relative = file.relative_to(tmp_path)
    assert proof_status.scan(relative) == proof_status.scan(file)
    assert proof_status.scan(relative.parent) == proof_status.scan(file.parent)
    runtime = svc.config.data_dir / "tools" / "lean" / "bin" / ("lean.exe" if os.name == "nt" else "lean")
    runtime.parent.mkdir(parents=True)
    runtime.touch()
    runtime.chmod(0o755)
    calls = []

    def run(command, cwd, timeout_s):
        calls.append((command, cwd))
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(proof_status, "_run", run)
    call_tool(svc, "study_evidence_proof_record", _formal(report["id"], relative))
    response = client.post(f"/api/notebook/library/evidence/{report['id']}/proof/check")
    assert response.status_code == 200 and response.json()["level"] == "compiled"
    assert calls[0] == ([str(runtime.resolve()), str(file.resolve())], file.parent.resolve())
    assert call_tool(svc, "study_evidence_proof_status", {"id": report["id"]})["check"]["current"]
