"""Text that SQLite cannot store (lone UTF-16 surrogates, control characters) and jobs that keep failing.

A PDF whose text layer maps a glyph to half of a surrogate pair makes the extractor return a lone surrogate; the
chunk INSERT then raised UnicodeEncodeError, the source stayed 'pending' and every start-up and rescan retried it.
"""

from __future__ import annotations

import json
import threading
import time

import pytest

from hypatia.notebook import chats, sources, studio, worker as nb_worker
from hypatia.notebook.schema import row, rows

from nbfakes import PAGE_TEXTS, make_pdf

HI, LO = "\ud835", "\udc00"           # the two halves of U+1D400 (MATHEMATICAL BOLD CAPITAL A)
PAIRED = "\U0001d400"
BAD = "\ufffd"


def _surrogates(text: str) -> int:
    return sum(1 for c in text if 0xD800 <= ord(c) <= 0xDFFF)


def _register_pdf(svc, tmp_path, name="broken.pdf"):
    path = make_pdf(tmp_path / "in" / name, PAGE_TEXTS)
    src, _ = sources.register_file(svc, "sub1", path, "path")
    return src


def _fake_pages(pages):
    def read(_path):
        return list(pages)
    return read


# ---------------------------------------------------------------- the live defect, reproduced

def test_lone_surrogate_from_the_extractor_is_indexed_not_raised(svc, tmp_path, monkeypatch):
    src = _register_pdf(svc, tmp_path)
    body = "Producto escalar de vectores en el espacio de rasgos de la red. " * 4
    pages = [body + " simbolo " + HI + " suelto y " + HI + HI + " doble.", body, body]
    monkeypatch.setattr(sources, "_pdf_pages", _fake_pages(pages))
    out = sources.index_source(svc, src["id"], embed=False)
    assert out["status"] == "indexed", out.get("error")
    chunks = rows(svc, "SELECT text, heading FROM chunks WHERE source_id=?", (src["id"],))
    assert chunks and all(_surrogates(c["text"]) == 0 for c in chunks)
    assert sum(c["text"].count(BAD) for c in chunks) == 3
    hits = rows(svc, "SELECT rowid FROM chunks_fts WHERE chunks_fts MATCH ?", ("suelto",))
    assert hits


def test_surrogate_halves_side_by_side_are_rebuilt(svc, tmp_path, monkeypatch):
    src = _register_pdf(svc, tmp_path)
    pages = ["La matriz " + HI + LO + " es simetrica y definida positiva en todo el dominio de trabajo." * 3] * 3
    monkeypatch.setattr(sources, "_pdf_pages", _fake_pages(pages))
    assert sources.index_source(svc, src["id"], embed=False)["status"] == "indexed"
    texts = [c["text"] for c in rows(svc, "SELECT text FROM chunks WHERE source_id=?", (src["id"],))]
    assert any(PAIRED in t for t in texts) and not any(BAD in t for t in texts)

def test_pair_split_at_a_chunk_boundary_is_rebuilt_before_chunking(svc, tmp_path, monkeypatch):
    src = _register_pdf(svc, tmp_path)
    words = ("palabra " * 400)
    cut = sources.CHUNK_CHARS - 1          # the halves sit where the chunker would cut a raw page
    page = words[:cut] + HI + LO + words[cut:]
    monkeypatch.setattr(sources, "_pdf_pages", _fake_pages([page, "otra pagina con texto suficiente " * 5, "fin " * 30]))
    assert sources.index_source(svc, src["id"], embed=False)["status"] == "indexed"
    texts = [c["text"] for c in rows(svc, "SELECT text FROM chunks WHERE source_id=? ORDER BY ord", (src["id"],))]
    assert len(texts) > 2 and any(PAIRED in t for t in texts)
    assert not any(BAD in t or _surrogates(t) for t in texts)


def test_halves_already_split_into_two_chunks_never_reach_the_insert(svc, tmp_path, monkeypatch):
    src = _register_pdf(svc, tmp_path)
    split = [{"page": 1, "heading": "Tema " + LO, "text": "final del trozo " + HI},
             {"page": 1, "heading": None, "text": LO + " principio del siguiente"}]
    monkeypatch.setattr(sources, "extract_chunks", lambda _p, _k: (1, split))
    assert sources.index_source(svc, src["id"], embed=False)["status"] == "indexed"
    got = rows(svc, "SELECT heading, text FROM chunks WHERE source_id=? ORDER BY ord", (src["id"],))
    assert [g["text"] for g in got] == ["final del trozo " + BAD, BAD + " principio del siguiente"]
    assert got[0]["heading"] == "Tema " + BAD


def test_control_characters_are_dropped(svc, tmp_path, monkeypatch):
    src = _register_pdf(svc, tmp_path)
    page = ("Linea uno\x00\x01 con\x0b control\x1b\x7f\x85 y\r\nsalto. " * 20)
    # pages differ (identical lines on every page are dropped as headers/footers)
    monkeypatch.setattr(sources, "_pdf_pages", _fake_pages([w + " " + page for w in ("alfa", "beta", "gamma")]))
    assert sources.index_source(svc, src["id"], embed=False)["status"] == "indexed"
    for c in rows(svc, "SELECT text FROM chunks WHERE source_id=?", (src["id"],)):
        assert not any((ord(ch) < 0x20 and ch not in "\n\t") or 0x7F <= ord(ch) <= 0x9F for ch in c["text"])
        assert "\r" not in c["text"] and "control" in c["text"]  # line feeds and tabs: test_safe_text_rules


def test_safe_text_rules():
    from hypatia.notebook.textsafe import safe_json, safe_text, safe_values

    assert safe_text(None) is None
    assert safe_text(HI + LO) == PAIRED
    assert safe_text("a" + HI + "b") == "a" + BAD + "b"
    assert safe_text(LO + HI) == BAD + BAD          # reversed halves are not a pair
    assert safe_text("x" + HI) == "x" + BAD          # a high half at the very end
    assert safe_text("a\x00\x08b\x0e\x1f\x7f\x9fc\td\r\ne\rf") == "abc\td\ne\nf"
    assert safe_text("e\u0301") == "\u00e9"        # NFC, as query_embed.normalize
    assert safe_text("\U0001d400") == "\U0001d400"  # NFC keeps compatibility characters
    assert json.loads(safe_json({"k": "v" + HI, "c": "\x01"})) == {"k": "v" + BAD, "c": "\x01"}
    assert safe_values(["a" + HI, 3, None, b"\x00"]) == ("a" + BAD, 3, None, b"\x00")
    for s in ["\ud800", "\udfff\ud800", "ok"]:
        safe_text(s).encode("utf-8")


# ---------------------------------------------------------------- other notebook writes

def test_chat_and_studio_writes_survive_unsafe_text(svc):
    chat = chats.get_or_create(svc, None, "sub1", "sources", "Pregunta " + HI)
    chats.add_message(svc, chat["id"], "assistant", "respuesta " + HI, citations=[{"text": LO}],
                      meta={"m": "\x01"}, state={"s": HI + LO})
    got = chats.get_chat(svc, chat["id"])
    assert got["title"] == "Pregunta " + BAD
    msg = got["messages"][0]
    assert msg["content"] == "respuesta " + BAD and msg["citations"] == [{"text": BAD}]
    assert json.loads(row(svc, "SELECT state FROM chats WHERE id=?", (chat["id"],))["state"]) == {"s": PAIRED}
    with svc.db.tx() as conn:
        conn.execute("INSERT INTO studio_items(id, subject_id, kind, status, created_at) VALUES('st_x','sub1','guide','running','x')")
    studio._update(svc, "st_x", status="done", content="# Guia " + HI + "\n\ntexto " + HI + LO, title="T" + LO)
    item = row(svc, "SELECT content, title FROM studio_items WHERE id='st_x'")
    assert item["content"] == "# Guia " + BAD + "\n\ntexto " + PAIRED and item["title"] == "T" + BAD


# ---------------------------------------------------------------- jobs that keep failing

def _two_sources(svc, tmp_path):
    bad = sources.register_file(svc, "sub1", make_pdf(tmp_path / "in" / "bad.pdf", PAGE_TEXTS), "path")[0]
    good = sources.register_file(svc, "sub1", make_pdf(tmp_path / "in" / "good.pdf", PAGE_TEXTS + ["Otra pagina."]),
                                 "path")[0]
    return bad, good


def test_deterministic_job_failure_is_marked_and_does_not_loop(svc, tmp_path, monkeypatch):
    bad, good = _two_sources(svc, tmp_path)
    calls: list[str] = []
    real = sources.index_source

    def flaky(services, sid, **kw):
        calls.append(sid)
        if sid == bad["id"]:
            raise UnicodeEncodeError("utf-8", HI, 0, 1, "surrogates not allowed")
        return real(services, sid, **kw)

    monkeypatch.setattr(sources, "index_source", flaky)
    monkeypatch.setattr(nb_worker, "RETRY_BASE_S", 0.05, raising=False)
    w = nb_worker.start_worker(svc, initial_scan=False)          # start-up requeues both pending sources
    assert w.wait_idle(15)
    attempts = getattr(nb_worker, "MAX_ATTEMPTS", 3)
    assert calls.count(bad["id"]) == attempts
    assert calls.count(good["id"]) == 1
    # the good source did not wait behind the failing one's back-off
    assert calls.index(good["id"]) < [i for i, c in enumerate(calls) if c == bad["id"]][1]
    b = row(svc, "SELECT status, error, fail_count FROM sources WHERE id=?", (bad["id"],))
    assert b["status"] == "error" and "UnicodeEncodeError" in b["error"] and b["fail_count"] == attempts
    assert row(svc, "SELECT status FROM sources WHERE id=?", (good["id"],))["status"] == "indexed"
    public = {s["id"]: s for s in sources.list_sources(svc, "sub1")}[bad["id"]]
    assert public["status"] == "error" and public["error"]
    # neither a restart nor a rescan of the unchanged file starts it again
    nb_worker.stop_worker()
    calls.clear()
    w = nb_worker.start_worker(svc, initial_scan=False)
    assert w.wait_idle(5) and calls == []
    from pathlib import Path
    _src, change = sources.register_file(svc, "sub1", Path(bad["path"]), "path")
    assert change == "unchanged"
    # Reintentar: back to pending and run again (the fixed code path indexes it)
    monkeypatch.setattr(sources, "index_source", real)
    assert sources.reset_for_retry(svc, bad["id"])
    nb_worker.submit_index(svc, [bad["id"]], fresh=True)
    assert w.wait_idle(10)
    assert row(svc, "SELECT status, fail_count FROM sources WHERE id=?", (bad["id"],)) == {"status": "indexed",
                                                                                         "fail_count": None}


def test_given_up_source_is_retried_when_the_rules_change(svc, tmp_path, monkeypatch):
    bad, _good = _two_sources(svc, tmp_path)
    from pathlib import Path
    sources.mark_failed(svc, bad["id"], "ValueError: boom", 3)
    assert sources.register_file(svc, "sub1", Path(bad["path"]), "path")[1] == "unchanged"
    monkeypatch.setattr(sources, "INDEX_VERSION", sources.INDEX_VERSION + 1)
    src, change = sources.register_file(svc, "sub1", Path(bad["path"]), "path")
    assert change == "changed" and src["status"] == "pending" and src["fail_count"] is None


def test_failing_studio_job_gives_up_as_error(svc, monkeypatch):
    with svc.db.tx() as conn:
        conn.execute("INSERT INTO studio_items(id, subject_id, kind, status, created_at) VALUES('st_y','sub1','guide','queued','x')")

    def boom(*_a, **_k):
        raise RuntimeError("model said no")

    monkeypatch.setattr(studio, "run", boom)
    monkeypatch.setattr(nb_worker, "RETRY_BASE_S", 0.01, raising=False)
    w = nb_worker.start_worker(svc, initial_scan=False)
    assert w.wait_idle(10)
    item = row(svc, "SELECT status, error FROM studio_items WHERE id='st_y'")
    assert item["status"] == "error" and "model said no" in item["error"]


def test_stuck_pending_source_is_indexed_by_the_next_start(svc, tmp_path, monkeypatch):
    """The live state: a 'pending' source whose text holds a lone surrogate; a start-up indexes it."""
    src = _register_pdf(svc, tmp_path)
    monkeypatch.setattr(sources, "_pdf_pages", _fake_pages([w + " texto " + HI + " con suficiente contenido " * 5
                                                              for w in ("alfa", "beta", "gamma")]))
    w = nb_worker.start_worker(svc, initial_scan=False)
    assert w.wait_idle(10)
    assert row(svc, "SELECT status FROM sources WHERE id=?", (src["id"],))["status"] == "indexed"