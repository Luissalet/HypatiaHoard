"""An agent proposes changes to a subject; the person keeps some, discards others and takes one back."""

import pytest
from fastapi.testclient import TestClient

from hypatia.agent_tools import call_tool
from hypatia.config import Config
from hypatia.main import create_app


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("HYPATIA_NOTEBOOK_AUTOSCAN", "0")
    with TestClient(create_app(Config(data_dir=tmp_path / "data", resources_dir=tmp_path / "res", port=5187)), base_url="http://127.0.0.1:5187") as client:
        svc = client.app.state.services
        client.headers["Authorization"] = f"Bearer {svc.token}"
        yield client, svc


def agent(client, name, proposal=None, status=200, **arguments):
    headers = {"X-Agent-Id": "faustus", "X-Agent-Session": "run-1"}
    body = {"name": name, "arguments": arguments, **({"proposal": proposal} if proposal else {})}
    r = client.post("/api/agent/call", json=body, headers=headers)
    assert r.status_code == status, r.text
    return r.json()


def test_keep_discard_and_undo(app):
    client, svc = app
    call_tool(svc, "subject_create", {"name": "Historia"})
    ids = [q["id"] for q in call_tool(svc, "questions_add", {"subject": "Historia", "topic": "Roma", "questions": [
        {"type": "TEST", "prompt": "¿Quién cruzó el Rubicón?", "options": [{"id": "a", "text": "Pompeyo"}, {"id": "b", "text": "Cesar"}], "correctOptionIds": ["b"]},
        {"type": "DESARROLLO", "prompt": "¿Qué fue la pax romana?", "modelAnswer": "Dos siglos de paz. Empieza con Tiberio."},
        {"type": "DESARROLLO", "prompt": "Pregunta repetida", "modelAnswer": "Sobra."}]})["questions"]]
    call_tool(svc, "card_review", {"id": ids[2], "grade": "good"})
    uri = f"hoard://hypatia/subject/{svc.resolve_subject('Historia')['id']}"

    pid = agent(client, "proposal_open", uri=uri, request="Corrige los errores y quita lo repetido")["id"]
    agent(client, "question_update", id=ids[0], options=[{"id": "a", "text": "Pompeyo"}, {"id": "b", "text": "César"}], reason="Falta la tilde")
    agent(client, "question_update", id=ids[1], modelAnswer="Dos siglos de paz. Empieza con Augusto.", reason="Es Augusto")
    agent(client, "question_delete", id=ids[2])
    added = agent(client, "questions_add", subject="Historia", topic="Grecia", questions=[
        {"type": "DESARROLLO", "prompt": "¿Qué fue la Liga de Delos?", "modelAnswer": "Una alianza dirigida por Atenas."}])
    assert added["proposal"]["applied"] is False
    # the agent sees its branch; the person sees the bank as it was
    assert "Augusto" in agent(client, "question_get", id=ids[1])["question"]["modelAnswer"]
    assert "Tiberio" in svc.store.get("question", ids[1])["modelAnswer"]
    assert svc.store.count("question") == 3
    assert client.post(f"/api/family/proposals/{pid}/ready", json={"summary": "Una tilde, un nombre y una repetida"}).json()["proposal"]["status"] == "ready"

    changes = client.get(f"/api/family/proposals/{pid}").json()
    changes = changes.get("proposal", changes)["changes"]
    find = lambda op, text: next(c for c in changes if c["op"] == op and text in c["path"])
    tilde, name = find("set", f"questions/{ids[0]}/options"), find("set", f"questions/{ids[1]}/modelAnswer")
    gone, new = find("delete", f"questions/{ids[2]}"), find("insert", "questions/")
    assert "Augusto" in name["after"] and name["reason"] == "Es Augusto"

    decide = lambda **body: client.post(f"/api/family/proposals/{pid}/decide", json=body).json()
    out = decide(keep=[name["id"], gone["id"], new["id"]], discard=[tilde["id"]])
    assert not out["failed"] and not out["stale"], out
    assert svc.store.get("question", ids[1])["modelAnswer"] == "Dos siglos de paz. Empieza con Augusto."
    assert svc.store.get("question", ids[0])["options"][1]["text"] == "Cesar"
    assert svc.store.get("question", ids[2]) is None
    kept = [q for q in svc.store.list("question") if "Delos" in q["prompt"]]
    assert len(kept) == 1 and kept[0]["contentHash"] and svc.store.get("topic", kept[0]["topicId"])["title"] == "Grecia"

    undo = client.post(f"/api/family/proposals/{pid}/undo", json={"changes": [gone["id"]]}).json()
    assert undo["ok"], undo
    back = svc.store.get("question", ids[2])
    assert back["modelAnswer"] == "Sobra." and back["stats"]["seen"] == 1


def test_a_removed_question_or_topic_comes_back_whole(app):
    client, svc = app
    ids = [q["id"] for q in call_tool(svc, "questions_add", {"subject": call_tool(svc, "subject_create", {"name": "Historia"}) and "Historia", "topic": "Roma", "questions": [
        {"type": "DESARROLLO", "prompt": "¿Qué fue la pax romana?", "modelAnswer": "Dos siglos de paz."}, {"type": "DESARROLLO", "prompt": "¿Quién fue Tiberio?", "modelAnswer": "Un emperador."}]})["questions"]]
    first = svc.store.get("question", ids[0])
    svc.store.put("question", {**first, "imageDataUrls": ["data:image/png;base64,AA=="], "topicIds": [first["topicId"], "otro"], "pdfAnchorId": "ancla"})
    call_tool(svc, "card_review", {"id": ids[0], "grade": "good"})
    whole = lambda: {kind: {r["id"]: {k: v for k, v in r.items() if k != "updatedAt"} for r in svc.store.list(kind)} for kind in ("question", "topic")}
    before, proposals = whole(), client.app.state.proposals
    for path, left in ((f"questions/{ids[0]}", 1), (f"topics/{first['topicId']}", 0)):
        pid = proposals.open(f"hoard://hypatia/subject/{first['subjectId']}", "Quitar", changes=[{"path": path, "op": "delete"}])["id"]
        proposals.decide(pid, keep="all")
        assert svc.store.count("question") == left
        assert proposals.undo(pid)["conflicts"] == [] and whole() == before


def test_a_change_made_after_the_proposal_is_not_overwritten(app):
    client, svc = app
    q = call_tool(svc, "cards_add", {"deck": "Física", "cards": [{"front": "Unidad de fuerza", "back": "El newton"}]})["cards"][0]["id"]
    r = client.post("/api/agent/call", json={"name": "question_update", "mode": "propose", "arguments": {"id": q, "modelAnswer": "N"}}).json()
    call_tool(svc, "question_update", {"id": q, "modelAnswer": "El newton (kg·m/s²)"})
    out = client.post(f"/api/family/proposals/{r['proposal']['id']}/decide", json={"keep": "all"}).json()
    assert out["kept"] == [] and out["proposal"]["counts"]["stale"] == 1
    assert svc.store.get("question", q)["modelAnswer"] == "El newton (kg·m/s²)"


def test_generating_is_kept_as_a_call(app):
    client, svc = app
    call_tool(svc, "cards_add", {"deck": "Física", "cards": [{"front": "a", "back": "b"}]})
    r = client.post("/api/agent/call", json={"name": "exam_mock", "mode": "propose", "arguments": {"subject": "Física", "n": 1}}).json()
    assert r["proposed"] is True and svc.store.count("exam") == 0
    out = client.post(f"/api/family/proposals/{r['proposal']['id']}/decide", json={"keep": "all"}).json()
    assert len(out["kept"]) == 1 and svc.store.count("exam") == 1
