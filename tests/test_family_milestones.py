"""What was studied between two dates, as the Hub's yearbook asks it."""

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


def test_a_subject_by_its_reviews_and_the_day_of_its_exam(app):
    client, svc = app
    out = call_tool(svc, "cards_import", {"subject": "Portugués", "text": "olá\thola\nobrigado\tgracias\n"})
    for card, at in ((0, "2026-01-08T10:00:00Z"), (1, "2026-01-09T10:00:00Z"), (0, "2026-03-02T10:00:00Z")):
        with svc.db.tx() as conn:
            conn.execute("INSERT INTO reviews(question_id, grade, result, at, via) VALUES (?,?,?,?,?)", (out["ids"][card], "good", "right", at, "test"))
    subject = {**svc.store.get("subject", out["subject"]["id"]), "examDate": "2026-03-26"}
    with svc.db.tx():
        svc.store.put("subject", subject)
    svc.now = lambda real=svc.now: real().replace(year=2026, month=12, day=1)
    body = client.get("/api/family/milestones", params={"from": "2026-01-01", "to": "2026-12-31"}).json()
    thread = body["threads"][0]
    assert (thread["title"], thread["months"], thread["state"], thread["ended"]) == ("Portugués", {"2026-01": 2, "2026-03": 1}, "finished", "2026-03-26")
    assert [(m["what"], m["at"], m["note"]["es"]) for m in body["milestones"]] == [("finished", "2026-03-26", "El día del examen")]
    assert client.get("/api/family/milestones", params={"from": "2025-01-01", "to": "2025-12-31"}).json()["threads"] == []
