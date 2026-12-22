"""What Hypatia offers the family and the writes that receive it."""

import json

import pytest
from fastapi.testclient import TestClient

from hypatia.agent_tools import call_tool
from hypatia.config import Config
from hypatia.main import create_app


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("HYPATIA_NOTEBOOK_AUTOSCAN", "0")
    config = Config(data_dir=tmp_path / "data", resources_dir=tmp_path / "res", port=5187)
    with TestClient(create_app(config), base_url="http://127.0.0.1:5187") as client:
        svc = client.app.state.services
        client.headers["Authorization"] = f"Bearer {svc.token}"
        yield client, svc


def test_a_table_becomes_a_subject_and_comes_back_as_cards(app, tmp_path):
    client, svc = app
    table = tmp_path / "vocab.csv"
    table.write_text("Palabra;Traducción;Unidad;Notas\nHund;perro;Tiere;\nKatze;gato;Tiere;\nBrot;pan;Essen;\nleer;;Essen;\n", encoding="utf-8")
    out = call_tool(svc, "cards_import", {"subject": "Alemán", "path": str(table), "source_ref": "hoard://magellan/deck/1"})
    assert out["columns"] == {"front": "Palabra", "back": "Traducción", "topic": "Unidad"}
    assert (out["added"], out["skipped"], out["subject"]["created"]) == (3, 1, True)
    again = call_tool(svc, "cards_import", {"subject": out["subject"]["id"], "path": str(table)})
    assert (again["added"], again["existing"]) == (0, 3)

    rows = client.get("/api/family/things", params={"kind": "subject"}).json()["things"]
    assert rows[0]["title"] == "Alemán" and rows[0]["summary"].startswith("3 preguntas")
    before = rows[0]["revision"]
    cards = client.get("/api/family/material", params={"uri": rows[0]["uri"], "type": "card/json"}).json()["json"]["cards"]
    assert {(c["front"], c["back"], c["topic"]) for c in cards} == {("Hund", "perro", "Tiere"), ("Katze", "gato", "Tiere"), ("Brot", "pan", "Essen")}
    # a review is not a change of the content; a corrected answer is
    call_tool(svc, "card_review", {"id": out["ids"][0], "grade": "good"})
    assert client.get("/api/family/things", params={"kind": "subject"}).json()["things"][0]["revision"] == before
    call_tool(svc, "question_update", {"id": out["ids"][0], "modelAnswer": "el perro"})
    assert client.get("/api/family/things", params={"kind": "subject"}).json()["things"][0]["revision"] != before


def test_a_table_without_header_and_json_cards(app):
    _, svc = app
    plain = call_tool(svc, "cards_import", {"subject": "Capitales", "text": "Francia\tParís\nItalia\tRoma\n", "save": False})
    assert plain["count"] == 2 and plain["cards"][0]["back"] == "París" and plain["saved"] is False
    data = json.dumps({"cards": [{"front": "H2O", "back": "agua", "tags": ["química"]}]})
    assert call_tool(svc, "cards_import", {"subject": "Química", "text": data})["added"] == 1
    with pytest.raises(ValueError):
        call_tool(svc, "cards_import", {"subject": "Capitales", "text": "solo\nuna\ncolumna\n"})


def test_sources_studio_deliverables_and_exams_are_things(app, tmp_path):
    client, svc = app
    subject = call_tool(svc, "subject_create", {"name": "Biología", "exam_date": "2030-05-02"})["subject"]
    note = tmp_path / "celula.md"
    note.write_text("# La célula\n\n## Membrana\n\nLa membrana separa el citosol del exterior y regula el paso de sustancias.\n", encoding="utf-8")
    call_tool(svc, "source_add", {"subject": "Biología", "path": str(note), "wait_s": 20})
    lesson = call_tool(svc, "lesson_from_document", {"source_id": client.get("/api/family/things", params={"kind": "document"}).json()["things"][0]["uri"].rsplit("/", 1)[1]})
    assert lesson["subjectId"] == subject["id"]
    call_tool(svc, "deliverable_add", {"subject": "Biología", "name": "Póster", "due_date": "2030-04-20", "due_time": "18:00"})
    exam = call_tool(svc, "exam_mock", {"subject": "Biología", "n": 2})["exam"]
    by_kind = {t["kind"]: t for t in client.get("/api/family/things").json()["things"]}
    assert {"subject", "document", "exam", "deliverable"} <= set(by_kind)
    assert by_kind["document"]["formats"] == ["text/markdown", "text/plain"]
    for thing in by_kind.values():
        view = client.get("/api/family/things/preview", params={"uri": thing["uri"]}).json()
        assert view["ok"] and view["blocks"], thing
        for fmt in thing["formats"]:
            assert client.get("/api/family/material", params={"uri": thing["uri"], "type": fmt}).json()["ok"], (thing["uri"], fmt)
    ics = client.get("/api/family/material", params={"uri": by_kind["subject"]["uri"], "type": "deadline/ics"}).json()["text"]
    assert "Examen: Biología" in ics and "20300420T180000" in ics
    assert client.get("/api/family/things/preview", params={"uri": f"hoard://hypatia/exam/{exam['id']}x"}).status_code == 404
    found = call_tool(svc, "notebook_search", {"subject": "Biología", "query": "membrana"})["passages"][0]
    assert call_tool(svc, "notebook_bookmark_save", {"source_id": found["sourceId"], "chunk_id": found["chunkId"]})


def test_a_table_with_no_answer_column_keeps_every_column(app, tmp_path):
    _, svc = app
    table = tmp_path / "ventas.csv"
    table.write_bytes("producto;unidades;ciudad\nCal;3;Logroño\nArena;12;Ávila\n".encode("cp1252"))
    out = call_tool(svc, "cards_import", {"subject": "Ventas", "path": str(table), "save": False})
    assert [(c["front"], c["back"]) for c in out["cards"]] == [("Cal", "unidades: 3\nciudad: Logroño"), ("Arena", "unidades: 12\nciudad: Ávila")]
    table.write_text("\ufeff;Energía;\nMes;kWh punta;kWh valle\nenero;100,5;80,2\nfebrero;107,5;83,2\n", encoding="utf-8")
    out = call_tool(svc, "cards_import", {"subject": "Consumo", "path": str(table), "save": False})
    assert out["count"] == 2 and out["cards"][0] == {"front": "enero", "back": "kWh punta: 100,5\nkWh valle: 80,2", "topic": "Tarjetas", "tags": []}
    one = call_tool(svc, "cards_import", {"subject": "Suelta", "text": '{"question": "¿Qué deja pasar la cal?", "answer": "El vapor"}', "save": False})
    assert one["cards"][0]["back"] == "El vapor"
