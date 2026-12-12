"""Indexed source lessons share the notebook, the question bank and the review schedule."""

import pytest

from hypatia.agent_tools import call_tool
from hypatia.notebook import sources
from hypatia.notebook.schema import init_schema
from nbfakes import make_pdf


@pytest.fixture
def document(services, tmp_path):
    init_schema(services.db.conn)
    services.store.put("subject", {"id": "science", "name": "Ciencias"})
    pdf = make_pdf(tmp_path / "rutas.pdf", [
        "La ruta del valle recorre 34 kilómetros. La pendiente máxima alcanza el 7 por ciento.",
        "La ruta de la costa recorre 38 kilómetros. La pendiente máxima alcanza el 9 por ciento.",
    ])
    source, _ = sources.save_upload(services, "science", pdf.name, pdf.read_bytes())
    sources.index_source(services, source["id"], embed=False)
    return {"subject": "science", "source_id": source["id"]}


def test_read_practice_and_republish_preserve_review(services, document):
    preview = call_tool(services, "lesson_from_document", {**document, "save": False})
    assert not services.store.list("question")
    assert not call_tool(services, "lesson_get", {})["count"]
    assert "38 kilómetros" in preview["lesson"]["sections"][1]["summary"]
    args = {**document, "source_revision": preview["sourceRevision"]}
    saved = call_tool(services, "lesson_from_document", args)["lesson"]
    assert call_tool(services, "cards_due", {})["count"] == 4
    first, second = [c["questionIds"][0] for c in saved["concepts"] if c["section"] == 2]
    lesson = call_tool(services, "lesson_get", {"lesson": saved["id"], "section": 2})
    q = lesson["flow"][1]["question"]
    assert q["id"] == first and "blanks" not in q and "explanation" not in q
    assert "Universidad" not in q["prompt"] and "38" not in lesson["flow"][1]["concept"]
    evidence = call_tool(services, "question_get", {"id": first})["evidence"]
    assert evidence["locations"][0]["page"] == 2 and evidence["relatedQuestionIds"] == [second]
    assert call_tool(services, "answer_grade", {"id": first, "answer": "38"})["verdict"] == "correct"
    call_tool(services, "card_review", {"id": first, "grade": "good"})
    before = services.store.get("question", first)
    assert before["stats"]["nextReviewAt"] and before["stats"]["seen"] == 1
    assert call_tool(services, "lesson_from_document", args)["lesson"] == saved
    assert services.store.get("question", first) == before
    assert call_tool(services, "cards_due", {})["count"] == 3


def test_stale_preview_and_wrong_subject_are_read_only(services, document):
    preview = call_tool(services, "lesson_from_document", {**document, "save": False})
    with services.db.tx() as conn:
        conn.execute("UPDATE chunks SET text='Una edición posterior' WHERE page=2")
    with pytest.raises(ValueError, match="ha cambiado"):
        call_tool(services, "lesson_from_document", {**document, "source_revision": preview["sourceRevision"]})
    services.store.put("subject", {"id": "other", "name": "Otra asignatura"})
    with pytest.raises(ValueError, match="indexada"):
        call_tool(services, "lesson_from_document", {**document, "subject": "other"})
    with pytest.raises(ValueError, match="Elige"):
        call_tool(services, "lesson_from_document", {**document, "text": "otro"})
    sources.delete_source(services, document["source_id"])
    with pytest.raises(ValueError, match="indexada"):
        call_tool(services, "lesson_from_document", document)
    assert services.store.list("question") == services.store.list("topic") == []


def test_unpaged_notes_and_short_text(services, document):
    for text in ["La fotosíntesis transforma la energía solar en energía química.", "Breve nota."]:
        note, _ = sources.save_upload(services, "science", "notas.md", text.encode())
        sources.index_source(services, note["id"], embed=False)
        args = {**document, "source_id": note["id"]}
        if text.startswith("Breve"):
            with pytest.raises(ValueError, match="Faltan frases"):
                call_tool(services, "lesson_from_document", args)
        else:
            lesson = call_tool(services, "lesson_from_document", args)["lesson"]
            assert lesson["sections"][0]["title"] == "Fragmento 1"
            qid = lesson["concepts"][0]["questionIds"][0]
            ref = call_tool(services, "question_get", {"id": qid})["evidence"]["locations"][0]
            assert ref["page"] is None and ref["status"] == "verified"
