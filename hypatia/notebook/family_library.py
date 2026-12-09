"""Find material in the central memory and index a selected excerpt."""

from hashlib import sha256
from urllib.parse import quote

from ..hoard_link import atomic, fam_know, fam_open, fam_related
from . import sources, worker


SCOPE = {"sphere": "personal"}


def search(query: str, limit: int) -> dict:
    response = fam_know.recall(query, scope=SCOPE, match="text", limit=min(100, limit * 3), timeout_s=4)
    if not response.get("ok"):
        return {"available": False, "items": []}
    found = (response.get("result") or {}).get("hits") or []
    return {"available": True, "items": fam_related.select(found, exclude=["hypatia"], scope=fam_related.normalize_scope(SCOPE), limit=limit)}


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
