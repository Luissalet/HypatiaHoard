import json

import pytest

from hypatia.notebook import retrieval, sources, studio
from hypatia.notebook.schema import rows
from nbfakes import make_pdf


def prepare_faq(svc, tmp_path, subject="sub1"):
    pdf = make_pdf(tmp_path / "capacidad.pdf", [
        "Una batería del grupo A almacena 34 unidades de energía. La salida máxima es de 7 unidades.",
        "Una batería del grupo B almacena 38 unidades de energía. La salida máxima es de 9 unidades.",
    ])
    source, _ = sources.save_upload(svc, subject, pdf.name, pdf.read_bytes())
    sources.index_source(svc, source["id"], embed=False)
    chunks = rows(svc, "SELECT id, page FROM chunks WHERE source_id=? ORDER BY ord", (source["id"],))
    assert [c["page"] for c in chunks] == [1, 2]
    pages = retrieval.load_passages(svc, [c["id"] for c in chunks])
    data = [{"q": prompt, "a": answer, "citations": [retrieval.citation(pages[page - 1])]}
            for prompt, answer, page in (("¿Cuánto almacena B?", "38 unidades", 2),
                                         ("¿Cuál es la salida máxima de B?", "9 unidades", 2),
                                         ("¿Cuánto almacena A?", "34 unidades", 1))]
    with svc.db.tx() as conn:
        conn.execute("INSERT INTO studio_items(id,subject_id,kind,status,scope,data) VALUES(?,?,'faq','done','{}',?)",
                     ("faq-test", subject, json.dumps(data)))
    return source["id"], chunks[1]["id"]


def test_link_and_example_use_the_same_page_only(svc, tmp_path):
    source, chunk = prepare_faq(svc, tmp_path)
    one, two, three = studio.to_questions(svc, "faq-test")["ids"]
    result = studio.question_evidence(svc, one)
    assert result["relatedQuestionIds"] == [two]
    legacy = {**svc.store.get("question", three), "notebookSources": [{"chunkId": []}, None]}
    svc.store.put("question", legacy)
    assert studio.question_evidence(svc, one) == result
    assert not studio.question_evidence(svc, three)["relatedQuestionIds"]
    passage, = result["locations"]
    assert passage["sourceId"] == source and passage["chunkId"] == chunk and passage["page"] == 2
    assert f"/chunk:{chunk}/page:2" in passage["uri"]
    assert "unidades" not in json.dumps(result, ensure_ascii=False)
    assert studio.to_questions(svc, "faq-test")["skipped"] == 3
    assert studio.question_evidence(svc, one) == result


def test_reused_chunk_id_and_removed_source_are_not_opened(svc, tmp_path):
    source, chunk = prepare_faq(svc, tmp_path)
    qid = studio.to_questions(svc, "faq-test")["ids"][0]
    with svc.db.tx() as conn:
        conn.execute("UPDATE chunks SET text='Una edición posterior' WHERE id=?", (chunk,))
    changed = studio.question_evidence(svc, qid)
    assert changed["locations"] == [{"status": "changed", "page": 2}]
    assert changed["relatedQuestionIds"] == []
    sources.delete_source(svc, source)
    assert studio.question_evidence(svc, qid)["locations"] == [{"status": "removed", "page": 2}]


def test_ambiguous_excerpt_is_not_linked_by_filename(svc, tmp_path):
    source, chunk = prepare_faq(svc, tmp_path)
    with svc.db.tx() as conn:
        conn.execute("INSERT INTO chunks(source_id,ord,page,text) SELECT source_id,99,page,text FROM chunks WHERE id=?", (chunk,))
    qid = studio.to_questions(svc, "faq-test")["ids"][0]
    q = svc.store.get("question", qid)
    assert "notebookSources" not in q and "p. 2" in q["explanation"]
    assert not studio.question_evidence(svc, qid)["locations"]
    with pytest.raises(LookupError):
        studio.question_evidence(svc, "missing")


def test_faq_keeps_original_stamp_if_a_source_changes_before_conversion(indexed):
    item = studio.create(indexed, "sub1", "faq")["item"]
    done = studio.wait(indexed, item["id"], 20)
    original = done["data"][0]["notebookSources"][0]
    with indexed.db.tx() as conn:
        conn.execute("UPDATE sources SET sha256='different' WHERE id=?", (original["sourceId"],))
    question = studio.to_questions(indexed, item["id"])["ids"][0]
    evidence = studio.question_evidence(indexed, question)
    assert evidence["locations"][0]["status"] == "changed"
    assert "uri" not in evidence["locations"][0]
