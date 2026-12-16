from __future__ import annotations

import json

from pydantic import BaseModel

from hypatia.notebook import NOTEBOOK_TOOLS, chats, tutor
from hypatia.tooling import Tool

EXPECTED_TOOLS = {"notebook_sources", "source_add", "notebook_search", "notebook_ask", "studio_generate",
                  "studio_get", "studio_to_questions", "studio_list", "tutor_turn",
                  "notebook_passage_card", "notebook_bookmark_save", "notebook_bookmarks",
                  "notebook_bookmark_remove", "notebook_bookmarks_to_source", "notebook_family_search", "notebook_family_add_excerpt",
                  "notebook_studio_publish", "notebook_studio_archive", "notebook_family_add_document", "notebook_practice_selection",
                  "notebook_passage_related", "notebook_citation_target", "notebook_practice_sets",
                  "notebook_practice_set_save", "notebook_practice_set_remove", "notebook_bookmarks_archive",
                  "study_evidence_identity", "study_evidence_create", "study_evidence_list", "study_evidence_get", "study_import_passages", "family_delivery_get",
                  "study_evidence_send", "study_evidence_send_status", "study_evidence_check", "study_evidence_refresh", "family_reference_status", "study_evidence_review_card", "study_evidence_publish", "study_evidence_start_review", "study_evidence_related", "study_evidence_revise", "study_evidence_archive", "study_evidence_history", "study_evidence_compare", "study_evidence_markdown",
                  "study_evidence_proof_status", "study_evidence_proof_record", "study_evidence_proof_check"}


def _questions(svc):
    base = {"subjectId": "sub1", "topicId": "t1", "type": "DESARROLLO", "createdAt": "x", "updatedAt": "x"}
    svc.store.put("question", {**base, "id": "q-good", "prompt": "Bien sabida", "modelAnswer": "a",
                               "stats": {"seen": 5, "correct": 5, "wrong": 0, "lastResult": "CORRECT"}})
    svc.store.put("question", {**base, "id": "q-bad", "prompt": "¿Qué función aplica el perceptrón?",
                               "modelAnswer": "La función escalón",
                               "stats": {"seen": 4, "correct": 1, "wrong": 3, "lastResult": "WRONG"}})
    svc.store.put("question", {**base, "id": "q-new", "prompt": "Nunca vista", "stats": {"seen": 0, "correct": 0, "wrong": 0}})
    svc.store.put("question", {**base, "id": "q-other", "topicId": "t2", "prompt": "Otro tema",
                               "stats": {"seen": 3, "correct": 0, "wrong": 3, "lastResult": "WRONG"}})


def test_weak_questions_order_and_topic(indexed):
    _questions(indexed)
    weak = tutor.weak_questions(indexed, "sub1", "t1")
    assert [w["id"] for w in weak] == ["q-bad", "q-new", "q-good"]
    assert weak[0]["expected"] == "La función escalón" and weak[0]["accuracy"] == 0.25


def test_tutor_three_fails_then_explains(indexed, fake):
    _questions(indexed)
    fake.tutor_assessments = ["none", "wrong", "wrong", "wrong"]
    t1 = tutor.turn(indexed, "sub1", "Empecemos", topic="tema 1")
    cid = t1["chatId"]
    assert t1["reply"].startswith("¿Qué hace el perceptrón?") and "[88]" not in t1["reply"]
    assert t1["citations"] and t1["citations"][0]["n"] == 1
    first_user = fake.calls[0]["user"]
    assert "¿Qué función aplica el perceptrón?" in first_user and "Respuesta esperada (interna)" in first_user
    t2 = tutor.turn(indexed, "sub1", "No sé", chat_id=cid)
    assert t2["state"]["attempts"] == 1 and not t2["explained"]
    t3 = tutor.turn(indexed, "sub1", "¿Suma?", chat_id=cid)
    assert t3["state"]["attempts"] == 2
    t4 = tutor.turn(indexed, "sub1", "Ni idea", chat_id=cid)
    assert t4["explained"] is True and t4["state"]["attempts"] == 0
    assert "combina entradas ponderadas [1]" in t4["reply"]
    assert any("ha fallado" in c["system"] for c in fake.calls)
    chat = chats.get_chat(indexed, cid)
    assert chat["mode"] == "tutor" and len(chat["messages"]) == 8 and chat["topicId"] == "t1"


def test_tutor_correct_resets_attempts(indexed, fake):
    fake.tutor_assessments = ["wrong", "correct"]
    a = tutor.turn(indexed, "sub1", "respuesta mala")
    assert a["state"]["attempts"] == 1
    b = tutor.turn(indexed, "sub1", "respuesta buena", chat_id=a["chatId"])
    assert b["state"]["attempts"] == 0


def test_lesson_reopens_with_stable_actions_and_source_references(indexed, fake):
    fake.tutor_assessments = ["none", "wrong", "wrong", "wrong"]
    first = tutor.turn(indexed, "sub1", "Empecemos")
    cid = first["chatId"]
    for _ in range(3):
        last = tutor.turn(indexed, "sub1", "No sé", chat_id=cid)
    # Close the database connection, then reopen using only persisted records.
    import sqlite3

    path = indexed.db.conn.execute("PRAGMA database_list").fetchone()[2]
    indexed.db.conn.close()
    indexed.db.conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
    indexed.db.conn.row_factory = sqlite3.Row
    calls = len(fake.calls)
    reopened = chats.get_chat(indexed, cid)
    assert reopened["lesson"] == last["lesson"]
    assert len(fake.calls) == calls
    actions = reopened["lesson"]["actions"]
    assert actions[:len(first["lesson"]["actions"])] == first["lesson"]["actions"]
    assert {a["kind"] for a in actions} == {"preguntar", "responder", "corregir", "explicar"}
    ids = {a["id"] for a in actions}
    messages = {m["id"]: m for m in reopened["messages"]}
    for action in actions:
        assert action.get("targetId", action["id"]) in ids
        assert set(action["citationNumbers"]) <= {c["n"] for c in messages[action["messageId"]]["citations"]}
    assert reopened["lesson"]["state"]["lessonVersion"] == 1


def test_lesson_upgrades_legacy_state_and_rejects_future_before_inference(indexed, fake):
    import pytest

    chat = chats.get_or_create(indexed, None, "sub1", "tutor", "Antigua")
    chats.add_message(indexed, chat["id"], "assistant", "¿Qué sabes?", state={"point": "perceptrón", "attempts": 2})
    reopened = chats.get_chat(indexed, chat["id"])
    assert reopened["lesson"]["state"] == {"lessonVersion": 1, "point": "perceptrón", "attempts": 2}
    fake.tutor_assessments = ["wrong"]
    assert tutor.turn(indexed, "sub1", "No sé", chat_id=chat["id"])["explained"]
    chats.add_message(indexed, chat["id"], "user", "Futuro", state={"lessonVersion": 2})
    calls = len(fake.calls)
    with pytest.raises(ValueError, match="Versión"):
        tutor.turn(indexed, "sub1", "Continuar", chat_id=chat["id"])
    assert len(fake.calls) == calls


def test_lesson_rejects_broken_citation_on_reopen(indexed):
    import pytest

    chat = chats.get_or_create(indexed, None, "sub1", "tutor", "Inválida")
    chats.add_message(indexed, chat["id"], "assistant", "Texto [1]", citations=[{"n": 1}])
    with pytest.raises(ValueError, match="Referencia"):
        chats.get_chat(indexed, chat["id"])


def test_tutor_without_model(indexed, fake):
    _questions(indexed)
    fake.caps["llm"] = False
    out = tutor.turn(indexed, "sub1", "Empecemos", topic="t1")
    assert out["reply"] is None and out["passages"] and out["weak"][0]["id"] == "q-bad" and out["note"]
    assert out["lesson"]["actions"][0]["kind"] == "responder"


def test_tool_catalog_shape():
    assert {t.name for t in NOTEBOOK_TOOLS} == EXPECTED_TOOLS
    for t in NOTEBOOK_TOOLS:
        assert isinstance(t, Tool)
        first = t.description.splitlines()[0]
        assert len(first) <= 110, (t.name, len(first))
        assert t.description.splitlines()[-1].startswith("Sinónimos:"), t.name
        assert issubclass(t.input_model, BaseModel)
        json.dumps(t.input_model.model_json_schema())
        assert set(t.annotations) >= {"readOnlyHint", "destructiveHint", "idempotentHint"}
    ro = {t.name for t in NOTEBOOK_TOOLS if t.annotations["readOnlyHint"]}
    assert ro == {"notebook_sources", "notebook_search", "studio_get", "studio_list",
                  "notebook_bookmarks", "notebook_family_search", "notebook_passage_related", "notebook_citation_target",
                  "notebook_practice_sets", "study_evidence_list", "study_evidence_get", "family_reference_status", "family_delivery_get", "study_evidence_related", "study_evidence_history", "study_evidence_compare", "study_evidence_markdown",
                  "study_evidence_proof_status"}


def _tool(name):
    return next(t for t in NOTEBOOK_TOOLS if t.name == name)


def _call(svc, name, **args):
    t = _tool(name)
    return t.run(svc, t.input_model(**args))


def test_tools_end_to_end_with_model(svc, resources, fake, tmp_path):
    from hypatia.notebook import sources

    counts = sources.scan_subject(svc, svc.store.get("subject", "sub1"))
    for sid in counts["pending"]:
        sources.index_source(svc, sid)
    (tmp_path / "extra").mkdir()
    (tmp_path / "extra" / "atencion.md").write_text("# Atención\n\nLa atención pondera tokens.", encoding="utf-8")
    added = _call(svc, "source_add", subject="sub1", path=str(tmp_path / "extra"), wait_s=10)
    assert added["sources"][0]["status"] == "indexed"
    listed = _call(svc, "notebook_sources", subject="Redes Neuronales y Aprendizaje Profundo")
    assert listed["indexed"] == 3
    found = _call(svc, "notebook_search", subject="sub1", query="atención tokens")
    assert found["passages"][0]["filename"] == "atencion.md" and found["passages"][0]["text"]
    ans = _call(svc, "notebook_ask", subject="sub1", question="¿Qué es el perceptrón?")
    assert ans["answer"] and ans["chatId"]
    gen = _call(svc, "studio_generate", subject="sub1", kind="glossary", wait_s=20)
    assert gen["item"]["status"] == "done" and gen["item"]["data"]
    got = _call(svc, "studio_get", id=gen["item"]["id"])
    assert got["item"]["id"] == gen["item"]["id"]
    assert _call(svc, "studio_list", subject="sub1")["items"][0]["kind"] == "glossary"
    turn = _call(svc, "tutor_turn", subject="sub1", message="Hola")
    assert turn["reply"] and turn["chatId"]
    bad = _call(svc, "source_add", subject="sub1", path=str(tmp_path / "no-existe"), wait_s=0)
    assert bad["errors"] and bad["sources"] == []


def test_studio_faq_promotion_is_idempotent_and_updates_question_bank(indexed):
    faq = _call(indexed, "studio_generate", subject="sub1", kind="faq", wait_s=20)["item"]
    assert faq["status"] == "done"
    first = _call(indexed, "studio_to_questions", id=faq["id"])
    assert first["itemId"] == faq["id"] and first["added"] == 2 and first["skipped"] == 0
    questions = indexed.store.list("question", "sub1")
    assert len(questions) == 2
    assert all(q["type"] == "DESARROLLO" and q["origin"] == "alumno" for q in questions)
    second = _call(indexed, "studio_to_questions", id=faq["id"])
    assert second["added"] == 0 and second["skipped"] == 2
    assert len(indexed.store.list("question", "sub1")) == 2

    glossary = _call(indexed, "studio_generate", subject="sub1", kind="glossary", wait_s=20)["item"]
    import pytest
    with pytest.raises(ValueError, match="preguntas frecuentes"):
        _call(indexed, "studio_to_questions", id=glossary["id"])
    assert len(indexed.store.list("question", "sub1")) == 2


def test_tools_degrade_without_model(indexed, fake):
    fake.caps["llm"] = False
    ans = _call(indexed, "notebook_ask", subject="sub1", question="¿Qué es el perceptrón?")
    assert ans["answer"] is None and ans["passages"] and ans["note"]
    gen = _call(indexed, "studio_generate", subject="sub1", kind="podcast", wait_s=5)
    assert gen["item"] is None and gen["material"] and gen["note"]
    turn = _call(indexed, "tutor_turn", subject="sub1", message="Hola")
    assert turn["reply"] is None and turn["note"]
    found = _call(indexed, "notebook_search", subject="sub1", query="perceptrón")
    assert found["passages"]
