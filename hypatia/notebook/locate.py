"""Resolve stable family addresses to existing study and notebook views."""

from __future__ import annotations

from typing import Any, Optional
from urllib.parse import quote

from .schema import row

RECORD_KINDS = {"subject": "subject", "topic": "topic", "question": "question", "concept": "keyConcept",
                "exam": "exam", "session": "session", "deliverable": "deliverable"}
KINDS = ("source", "citation", "chat", "studio", *RECORD_KINDS)
PASSAGE_CHARS = 4000


def address(kind: str, ident: str, passage: Optional[dict[str, Any]] = None) -> str:
    uri_type = "document" if kind == "source" else kind
    uri = f"hoard://hypatia/{uri_type}/{quote(ident, safe='')}"
    if passage:
        uri += f"#ord:{passage['ord']}/chunk:{passage['chunk']}"
        if passage.get("page"):
            uri += f"/page:{passage['page']}"
    return uri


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
    if kind == "message" and ident.isascii() and ident.isdigit() and int(ident) < 2**63:
        msg = row(services, "SELECT m.id, m.chat_id, c.subject_id, c.mode FROM chat_messages m "
                            "JOIN chats c ON c.id = m.chat_id WHERE m.id=?", (int(ident),))
        if msg:
            return {"kind": "citation", "subjectId": msg["subject_id"], "tab": "tutor" if msg["mode"] == "tutor" else "chat",
                    "chatId": msg["chat_id"], "messageId": msg["id"]}
    elif kind == "studio" and ident:
        return {**_notebook_item(services, "studio", ident), "kind": "citation"}
    raise LookupError("Cita no encontrada")


def _notebook_item(services: Any, kind: str, ident: str) -> dict[str, Any]:
    if kind == "studio":
        item = row(services, "SELECT id, subject_id FROM studio_items WHERE id=?", (ident,))
        if item:
            return {"kind": kind, "subjectId": item["subject_id"], "tab": "studio", "itemId": item["id"]}
    else:
        chat = row(services, "SELECT id, subject_id, mode FROM chats WHERE id=?", (ident,))
        if chat:
            return {"kind": kind, "subjectId": chat["subject_id"], "tab": "tutor" if chat["mode"] == "tutor" else "chat",
                    "chatId": chat["id"]}
    raise LookupError("Notebook item not found")


def _record(services: Any, kind: str, ident: str) -> dict[str, Any]:
    record = services.store.get(RECORD_KINDS[kind], ident)
    subject_id = (record or {}).get("id" if kind == "subject" else "subjectId")
    if not record or (not subject_id and kind != "session"):
        raise LookupError("Study item not found")
    if kind == "question":
        return {"kind": kind, "subjectId": subject_id, "questionId": record["id"]}
    result = {"kind": kind, "subjectId": subject_id, "itemId": record["id"]}
    if kind == "session":
        result["completed"] = bool(record.get("finishedAt"))
    return result


def locate(services: Any, kind: str, ident: str, chunk: Optional[int] = None) -> dict[str, Any]:
    """Return the item's location without changing it or searching another app."""
    if (kind not in KINDS or not ident or len(ident) > 200 or ident != ident.strip()
            or ident in (".", "..") or any(c in ident for c in "/\\?#") or any(ord(c) < 32 for c in ident)):
        raise ValueError("Invalid study item address")
    if kind == "source":
        return _source(services, ident, chunk)
    if kind == "citation":
        return _citation(services, ident)
    if kind in ("chat", "studio"):
        return _notebook_item(services, kind, ident)
    return _record(services, kind, ident)
