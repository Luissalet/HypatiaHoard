import json

import pytest

from hypatia import origins
from hypatia.agent_tools import call_tool

URI = "hoard://ledger/sheet/7"
TABLE = "pregunta,respuesta,tema\nCapital de Velmora,Aldea Gris,Geografía\nRío principal,El Tarn,Geografía\nAño de la carta,1312,Historia\nMoneda,El escudo,Historia\n"
TEXT = """# La bomba de Orlan

La bomba de Orlan es un transportador que saca tres iones de sodio y mete dos de potasio. Cada ciclo gasta 1 ATP.

El umbral de disparo es el voltaje a partir del cual la neurona responde. Suele estar en -55 mV.

El periodo refractario es el tiempo en que la neurona no puede volver a responder.
"""


@pytest.fixture()
def original(monkeypatch):
    """The other app: what its thing says now, or the error it answers with."""
    state = {}

    def get(url):
        assert "/api/things/material?uri=hoard%3A%2F%2F" in url
        if isinstance(state["says"], type):
            raise state["says"]
        return state["says"].encode("utf-8")

    monkeypatch.setattr(origins, "_get", get)
    return state


def by_prompt(svc, subject):
    return {q["prompt"]: q for q in svc.store.list("question", subject)}


def test_a_table_that_changed_proposes_one_correction_per_card(client, original, tmp_path):
    svc = client.services
    file = tmp_path / "velmora.csv"
    file.write_text(TABLE, encoding="utf-8")
    subject = call_tool(svc, "cards_import", {"subject": "Velmora", "path": str(file), "source_ref": URI, "source_title": "Datos"})["subject"]["id"]
    original["says"] = TABLE
    found = client.post("/api/study/origins", json={}).json()["origins"]
    assert [(o["state"], o["app"], o["title"], o["questions"]) for o in found] == [("ok", "ledger", "Datos", 4)]

    original["says"] = TABLE.replace("1312", "1321").replace("Capital de Velmora", "Capital de la Velmora alta").replace("Moneda,El escudo,Historia\n", "Bandera,Verde y gris,Símbolos\n")
    out = client.post("/api/study/origins", json={"subject": subject}).json()
    assert out["changed"] == 1
    before = by_prompt(svc, subject)
    assert before["Año de la carta"]["modelAnswer"] == "1312"                    # nothing is written until it is kept
    pid = out["origins"][0]["proposal"]
    proposal = client.get(f"/api/family/proposals/{pid}").json()
    assert proposal["request"] == "«Datos» ha cambiado" and proposal["counts"]["total"] == 5
    assert client.post("/api/study/origins", json={}).json()["origins"][0]["proposal"] == pid   # looking again does not repeat it

    client.post(f"/api/family/proposals/{pid}/decide", json={"keep": "all"})
    after = by_prompt(svc, subject)
    assert set(after) == {"Capital de la Velmora alta", "Río principal", "Año de la carta", "Bandera"}
    assert after["Año de la carta"]["modelAnswer"] == "1321" and after["Año de la carta"]["id"] == before["Año de la carta"]["id"]
    assert after["Bandera"]["sourceRef"] == URI and svc.store.get("topic", after["Bandera"]["topicId"])["title"] == "Símbolos"
    assert client.post("/api/study/origins", json={}).json()["origins"][0]["state"] == "ok"

    original["says"] = original["says"].replace("Verde y gris", "Verde, gris y oro".replace(",", " y"))   # a row that was itself added
    pid = client.post("/api/study/origins", json={}).json()["origins"][0]["proposal"]
    changes = client.get(f"/api/family/proposals/{pid}").json()["changes"]
    assert [c["path"] for c in changes] == [f"questions/{after['Bandera']['id']}/modelAnswer"]


def test_a_second_change_replaces_the_proposal_still_waiting(client, original):
    call_tool(client.services, "cards_import", {"subject": "Velmora", "text": TABLE, "source_ref": URI})
    look = lambda: client.post("/api/study/origins", json={}).json()["origins"][0]["proposal"]  # noqa: E731
    original["says"] = TABLE.replace("1312", "1321")
    first = look()
    original["says"] = TABLE.replace("1312", "1330")
    second = look()
    assert client.get(f"/api/family/proposals/{first}").json()["status"] == "withdrawn"
    assert [c["after"] for c in client.get(f"/api/family/proposals/{second}").json()["changes"]] == ["1330"]
    client.post(f"/api/family/proposals/{second}/decide", json={"discard": "all"})
    assert look() is None                                                       # what was discarded is not asked again


def test_a_document_corrects_the_questions_that_quote_it(client, original, tmp_path):
    svc = client.services
    file = tmp_path / "bomba.md"
    file.write_text(TEXT, encoding="utf-8")
    lesson = call_tool(svc, "lesson_from_document", {"subject": "Neuro", "title": "Bomba", "path": str(file), "use_model": False, "source_ref": "hoard://writer/scene/3"})
    subject = lesson["subjectId"]
    own = call_tool(svc, "questions_add", {"subject": subject, "topic": "Bomba", "questions": [{"type": "DESARROLLO", "prompt": "¿Y esto?", "modelAnswer": "Algo mío, 1 ATP"}]})
    original["says"] = TEXT.replace("tres iones de sodio", "cuatro iones de sodio").replace(
        "El periodo refractario es el tiempo en que la neurona no puede volver a responder.",
        "La sinapsis eléctrica es una unión que deja pasar la corriente directamente entre dos neuronas vecinas.")
    found = client.post("/api/study/origins", json={}).json()["origins"][0]
    assert found["state"] == "changed"
    changes = client.get(f"/api/family/proposals/{found['proposal']}").json()["changes"]
    edits = [c for c in changes if c["op"] not in ("insert", "delete")]
    assert edits and all("cuatro iones" in json.dumps(c["after"], ensure_ascii=False) for c in edits)
    assert any(c["op"] == "insert" and "sinapsis" in json.dumps(c["after"], ensure_ascii=False).lower() for c in changes)
    assert any(c["op"] == "delete" for c in changes)
    mine = own["questions"][0]["id"] if "questions" in own else own["added"][0]["id"]
    assert not any(mine in c["path"] for c in changes)


def test_an_app_that_is_closed_or_a_thing_that_is_gone_change_nothing(client, original):
    call_tool(client.services, "cards_import", {"subject": "Velmora", "text": TABLE, "source_ref": URI})
    for says, state in ((origins.Away, "away"), (origins.Gone, "gone"), (TABLE, "ok")):
        original["says"] = says
        assert client.post("/api/study/origins", json={}).json()["origins"][0]["state"] == state
    assert client.get("/api/family/proposals").json()["proposals"] == []


def test_only_the_words_that_changed_move():
    pairs = [("La glucólisis rinde 38 ATP por glucosa", "La glucólisis rinde 32 ATP por glucosa")]
    fields, why = origins.rewrite({"prompt": "¿Cuántos ATP rinde la glucólisis?", "modelAnswer": "38 ATP por glucosa"}, pairs)
    assert fields == {"modelAnswer": "32 ATP por glucosa"} and why == [pairs[0][1]]
    assert origins.rewrite({"prompt": "¿Cuántos años tiene?", "modelAnswer": "38"}, pairs) == ({}, [])


def test_the_original_is_asked_with_the_key_of_this_app_and_only_its_owner_can_say_it_is_gone(monkeypatch):
    import io

    from hypatia.hoard_link import fam_gestures

    asked = []

    def hub(status, body):
        def ask(method, path, **_):
            asked.append((method, path))
            return status, {}, None if body is None else io.BytesIO(body)
        monkeypatch.setattr(fam_gestures, "ask_hub", ask)

    hub(200, b"front,back\n")
    assert origins._get("/api/things/material?x=1") == b"front,back\n" and asked == [("GET", "/api/things/material?x=1")]
    hub(404, b'{"ok": false, "reason": "not_found"}')
    with pytest.raises(origins.Gone):
        origins._get("/x")
    for status, body in ((404, b'{"ok": false, "error": "not found"}'), (401, b"{}"), (502, b"{}"), (0, None)):
        hub(status, body)
        with pytest.raises(origins.Away):
            origins._get("/x")
