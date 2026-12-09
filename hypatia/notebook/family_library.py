"""Find material in the central memory and index a selected excerpt."""

import json
from hashlib import sha256
from urllib.parse import quote

from ..hoard_link import atomic, fam_know, fam_open, fam_related, family
from ..mopple_shadow import scope_of
from . import bookmarks, locate, retrieval, sources, studio, worker


SCOPE = {"sphere": "personal"}


def search(query: str, limit: int) -> dict:
    response = fam_know.recall(query, scope=SCOPE, match="text", limit=min(100, limit * 3), timeout_s=4)
    if not response.get("ok"):
        return {"available": False, "items": []}
    found = (response.get("result") or {}).get("hits") or []
    return {"available": True, "items": fam_related.select(found, exclude=["hypatia"], scope=fam_related.normalize_scope(SCOPE), limit=limit)}


def related_passage(services, source_id: str, chunk_id: int) -> dict:
    source = locate.locate(services, "source", source_id, chunk=chunk_id)
    passage = source["passage"]
    if passage is None:
        raise LookupError("Passage not found in this source.")
    ref = retrieval.passage_address(source_id, passage["ord"], passage["chunk"], passage["page"])
    result = fam_related.related(uri=ref, title=passage["heading"] or source["title"], text=passage["text"],
                                 scope=SCOPE, exclude_app="hypatia", limit=6)
    return {"available": result["ok"], "items": result.get("items") or []}


def add_excerpt(services, subject: str, uri: str, title: str, excerpt: str, locator: str | None = None) -> dict:
    original = fam_open.parse(uri)
    if original is None:
        raise ValueError("A family address is needed for the excerpt.")
    excerpt = excerpt.strip()
    if not excerpt:
        raise ValueError("The item has no excerpt.")
    fragment = locator or original["locator"]
    original_ref = original["uri"] + ("#" + quote(fragment, safe=":/-") if fragment else "")
    heading = " ".join(title.split()) or original["uri"]
    subject_id = services.resolve_subject(subject)["id"]
    filename = "excerpt-" + sha256(original_ref.encode("utf-8")).hexdigest()[:20] + ".md"
    target = sources.uploads_dir(services, subject_id) / filename
    data = f"# {heading}\n\n{excerpt}\n\n{original_ref}\n".encode("utf-8")
    with services.db.tx():
        atomic.write_bytes_atomic(target, data)
        source, change = sources.register_file(services, subject_id, target, "upload", title=heading)
    if source["status"] == "pending":
        worker.submit_index(services, [source["id"]])
    return {"sourceId": source["id"], "sourceRef": original_ref, "status": source["status"], "change": change}


def add_document(services, subject: str, uri: str) -> dict:
    original = fam_open.parse(uri)
    if original is None or original["app"].lower() != "kafka" or original["kind"].lower() != "document":
        raise ValueError("Select an archived document address.")
    subject_id = services.resolve_subject(subject)["id"]
    outcome = family.call("kafka", "doc_get", {"doc": original["id"]}, timeout=15)
    if not outcome.get("ok"):
        return {"status": "unavailable"}
    result = outcome["result"]
    ref = original["uri"]
    title = " ".join((result["document"].get("title") or original["id"]).split())
    pages = []
    for page in result.get("pages", []):
        text = (page.get("text") or "").strip()
        if text:
            number = page["page"]
            pages.append(f"## {number}\n\n{text}\n\n{ref}#page:{number}")
    if not pages:
        return {"status": "no_text"}
    filename = f"document-{sha256(ref.encode('utf-8')).hexdigest()[:20]}.md"
    content = "\n\n".join([f"# {title}", *pages]) + "\n"
    source, change = sources.save_markdown(services, subject_id, filename, title, content)
    if source["status"] == "pending":
        worker.submit_index(services, [source["id"]])
    return {"sourceId": source["id"], "sourceRef": ref, "status": source["status"], "change": change, "pages": len(pages)}


def _finished_studio(services, item_id: str) -> tuple[dict, str]:
    item = studio.get_item(services, item_id)
    if item is None:
        raise LookupError("Studio item not found.")
    if item["status"] != "done" or item["kind"] not in ("study_guide", "glossary") or not item["content"]:
        raise ValueError("Select a finished study guide or glossary.")
    return item, f"hoard://hypatia/citation/{quote(f'studio:{item_id}', safe='')}"


def _archive_text(title: str, text: str) -> dict:
    result = family.call("kafka", "doc_add_text", {
        "title": title[:160], "text": text, "kind": "other",
        "reason": "Archivar material de estudio desde el cuaderno.",
    }, timeout=25)
    if not result.get("ok"):
        return {"status": "unavailable"}
    payload = result["result"]
    documents = payload.get("documents") or []
    doc_id = documents[0]["id"] if documents else payload.get("duplicate_of")
    if not doc_id:
        return {"status": "unavailable"}
    return {"status": "archived", "created": bool(payload.get("created")),
            "uri": f"hoard://kafka/document/{quote(doc_id, safe='')}"}


def archive_bookmarks(services, title: str, bookmark_ids: list[str]) -> dict:
    heading, text, included, skipped = bookmarks.compile_text(services, title, bookmark_ids)
    return {**_archive_text(heading, text), "included": included, "skipped": skipped}


def archive_studio(services, item_id: str) -> dict:
    item, source_ref = _finished_studio(services, item_id)
    title = item["title"] or studio.KINDS[item["kind"]]
    result = _archive_text(title, f"{item['content']}\n\n{source_ref}")
    if result["status"] == "archived":
        result["sourceRef"] = source_ref
    return result


def publish_studio(services, item_id: str) -> dict:
    item, uri = _finished_studio(services, item_id)
    record = {
        "uri": uri, "kind": "citation", "title": item["title"] or studio.KINDS[item["kind"]],
        "text": item["content"], "scope": scope_of(item["subjectId"]), "by_app": "hypatia",
        "meta": {"studioKind": item["kind"]},
    }
    revision = sha256(json.dumps(record, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    outcome = fam_know.remember(record, idempotency_key=f"hypatia-studio-{revision}", timeout_s=6)
    status = "published" if outcome.get("ok") else "pending" if outcome.get("queued") else "unavailable"
    return {"uri": uri, "status": status}
