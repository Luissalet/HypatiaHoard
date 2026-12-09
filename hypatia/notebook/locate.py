"""Open by URI: where an item the central memory names lives in the interface.

The memory knows Hypatia's items by URI (``hoard://hypatia/document/<source id>`` with the passage locator
``ord:N/chunk:<id>[/page:P]``, ``hoard://hypatia/citation/<message|studio>:<id>``) and Cicero's defects carry
``hoard://hypatia/question/<id>``. None of them carries the subject, while every page of the interface lives under
one (``/subject/<id>/...``). The manifest (``x-family.open``) sends them to ``/#/open/<kind>/<id>``; that page asks
:func:`locate` (``GET /api/notebook/locate``) for the subject and the place, then moves to the subject's page with
the item selected. Read only: nothing is created, indexed or changed.
"""

from __future__ import annotations

from typing import Any, Optional

from .schema import row

KINDS = ("source", "citation", "question")
PASSAGE_CHARS = 4000


def _source(services: Any, source_id: str, chunk_id: Optional[int]) -> dict[str, Any]:
    src = row(services, "SELECT id, subject_id, title, filename FROM sources WHERE id=?", (source_id,))
    if not src:
        raise LookupError("Fuente no encontrada")
    out: dict[str, Any] = {"kind": "source", "subjectId": src["subject_id"], "sourceId": src["id"],
                           "title": src["title"] or src["filename"], "passage": None}
    if chunk_id is not None:
        chunk = row(services, "SELECT id, ord, page, heading, text FROM chunks WHERE id=? AND source_id=?",
                    (chunk_id, src["id"]))
        if chunk:
            out["passage"] = {"chunk": chunk["id"], "ord": chunk["ord"], "page": chunk["page"],
                              "heading": chunk["heading"], "text": str(chunk["text"] or "")[:PASSAGE_CHARS]}
    return out


def _citation(services: Any, ref: str) -> dict[str, Any]:
    kind, _, ident = ref.partition(":")
    if kind == "message" and ident.isdigit():
        msg = row(services, "SELECT m.id, m.chat_id, c.subject_id, c.mode FROM chat_messages m "
                            "JOIN chats c ON c.id = m.chat_id WHERE m.id=?", (int(ident),))
        if msg:
            return {"kind": "citation", "subjectId": msg["subject_id"], "tab": "tutor" if msg["mode"] == "tutor" else "chat",
                    "chatId": msg["chat_id"], "messageId": msg["id"]}
    elif kind == "studio" and ident:
        item = row(services, "SELECT id, subject_id FROM studio_items WHERE id=?", (ident,))
        if item:
            return {"kind": "citation", "subjectId": item["subject_id"], "tab": "studio", "itemId": item["id"]}
    raise LookupError("Cita no encontrada")


def _question(services: Any, question_id: str) -> dict[str, Any]:
    question = services.store.get("question", question_id)
    if not question or not question.get("subjectId"):
        raise LookupError("Pregunta no encontrada")
    return {"kind": "question", "subjectId": question["subjectId"], "questionId": question["id"]}


def locate(services: Any, kind: str, ident: str, chunk: Optional[int] = None) -> dict[str, Any]:
    """``{kind, subjectId (server id), ...}`` of one item; ``LookupError`` when it is not there."""
    ident = str(ident or "").strip()
    if kind not in KINDS or not ident or len(ident) > 200:
        raise ValueError("kind must be source, citation or question, with an id")
    if kind == "source":
        return _source(services, ident, chunk)
    if kind == "citation":
        return _citation(services, ident)
    return _question(services, ident)