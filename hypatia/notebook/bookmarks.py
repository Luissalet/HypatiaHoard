"""Saved passages in the owner's notebook library."""

from __future__ import annotations

from hashlib import sha256
from uuid import uuid4

from . import locate, retrieval
from .schema import row


KEY = "notebookBookmarks"


def _fingerprint(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()


def save(services, source_id: str, chunk_id: int, note: str | None) -> dict:
    with services.db.tx():
        located = locate.locate(services, "source", source_id, chunk=chunk_id)
        passage = located["passage"]
        if not passage:
            raise LookupError("Passage not found in this source.")
        entries = services.store.kv_get(KEY) or {}
        fingerprint = _fingerprint(passage["text"])
        current = next((value for value in entries.values()
                        if (value["sourceId"], value["ord"], value["fingerprint"])
                        == (source_id, passage["ord"], fingerprint)), None)
        entry = {
            "id": current["id"] if current else uuid4().hex,
            "sourceId": source_id, "subjectId": located["subjectId"], "title": located["title"],
            "ord": passage["ord"], "fingerprint": fingerprint, "snippet": retrieval.snippet(passage["text"]),
            "note": (note or "").strip(), "savedAt": services.now_iso(),
        }
        entries[entry["id"]] = entry
        services.store.kv_set(KEY, entries)
    return _public(entry, chunk_id, passage["page"])


def _public(entry: dict, chunk_id: int | None, page: int | None) -> dict:
    uri = retrieval.passage_address(entry["sourceId"], entry["ord"], chunk_id, page) if chunk_id is not None else None
    return {**{k: v for k, v in entry.items() if k not in {"ord", "fingerprint"}},
            "chunkId": chunk_id, "page": page, "uri": uri}


def list_saved(services, subject_id: str | None = None) -> list[dict]:
    entries = services.store.kv_get(KEY) or {}
    subjects = {s["id"]: s.get("name") for s in services.store.list("subject")}
    found = []
    for entry in sorted(entries.values(), key=lambda value: value["savedAt"], reverse=True):
        if subject_id is not None and entry["subjectId"] != subject_id:
            continue
        chunk = row(services, "SELECT id, page, text FROM chunks WHERE source_id=? AND ord=?",
                    (entry["sourceId"], entry["ord"]))
        if chunk and _fingerprint(chunk["text"][:locate.PASSAGE_CHARS]) != entry["fingerprint"]:
            chunk = None
        found.append({**_public(entry, chunk["id"] if chunk else None, chunk["page"] if chunk else None),
                      "subjectName": subjects.get(entry["subjectId"])})
    return found


def remove(services, bookmark_id: str) -> bool:
    with services.db.tx():
        entries = services.store.kv_get(KEY) or {}
        if entries.pop(bookmark_id, None) is None:
            return False
        services.store.kv_set(KEY, entries)
    return True
