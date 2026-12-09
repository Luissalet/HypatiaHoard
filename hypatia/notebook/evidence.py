"""Evidence reports backed by ordinary indexed notebook sources."""

import json
from hashlib import sha256
from urllib.parse import quote
from typing import Literal

from pydantic import BaseModel

from ..hoard_link import fam_open
from . import bookmarks, sources, worker
from .schema import row


CATALOGUE = "studyEvidenceCatalogue"


class EvidenceRef(BaseModel):
    uri: str
    revision: str
    locator: str | None = None


class EvidenceQuote(BaseModel):
    source: EvidenceRef
    excerpt: str


class EvidenceScope(BaseModel):
    sphere: str
    project: str | None = None
    world: str | None = None


class EvidenceEnvelope(BaseModel):
    v: Literal[1]
    request_id: str
    flow_id: str
    origin: EvidenceRef
    scope: EvidenceScope
    project: EvidenceRef


class EvidenceImportPayload(BaseModel):
    passages: list[EvidenceQuote]
    notebook: EvidenceRef


class EvidenceImportArgs(EvidenceEnvelope):
    payload: EvidenceImportPayload


class DeliveryGetArgs(BaseModel):
    request_id: str


class EvidenceCreateArgs(BaseModel):
    subject: str
    title: str
    claim: str
    questions: list[str]
    bookmark_ids: list[str]


class EvidenceListArgs(BaseModel):
    pass


class EvidenceGetArgs(BaseModel):
    id: str


def _digest(value) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(text.encode("utf-8")).hexdigest()


def _uri(kind: str, ident: str) -> str:
    return f"hoard://hypatia/{kind}/{quote(ident, safe='')}"


def _address(ref: dict) -> str:
    locator = ref.get("locator")
    return ref["uri"] + ("#" + quote(locator, safe=":/-") if locator else "")


def _indexed(services, report: dict) -> None:
    source = row(services, "SELECT status FROM sources WHERE id=?", (report["sourceId"],))
    if source and source["status"] == "pending":
        worker.submit_index(services, [report["sourceId"]])


def get(services, report_id: str) -> dict:
    report = services.store.kv_get(f"studyEvidence:{report_id}")
    if not report:
        raise LookupError("Evidence report not found.")
    return report


def listing(services) -> dict:
    entries = services.store.kv_get(CATALOGUE) or {}
    return {"reports": sorted(entries.values(), key=lambda entry: (entry["createdAt"], entry["id"]), reverse=True)}


def _save(services, subject: dict, title: str, claim: str, questions: list[str], passages: list[dict],
          context: dict | None = None) -> dict:
    title = " ".join(title.split())
    if not title or not passages:
        raise ValueError("An evidence report needs a title and at least one passage.")
    fields = {"subjectId": subject["id"], "title": title, "claim": claim.strip(),
              "questions": [value.strip() for value in questions if value.strip()], "passages": passages,
              "context": context}
    report_id = _digest(fields)[:32]
    key = f"studyEvidence:{report_id}"
    existing = services.store.kv_get(key)
    if existing:
        return existing
    blocks = [f"# {title}"]
    if fields["claim"]:
        blocks.append(fields["claim"])
    blocks.extend("\n\n".join(filter(None, [
        passage.get("title"), passage["excerpt"], passage.get("note"), _address(passage["source"]),
        f"Revision: {passage['source']['revision']}",
    ])) for passage in passages)
    if fields["questions"]:
        blocks.append("\n".join(f"- {question}" for question in fields["questions"]))
    if context:
        blocks.append(_address(context["origin"]))
    source, _ = sources.save_markdown(services, subject["id"], f"evidence-{report_id}.md", title, "\n\n".join(blocks) + "\n")
    report = {**fields, "id": report_id, "subjectName": subject["name"], "sourceId": source["id"],
              "reference": {"uri": _uri("document", source["id"]), "revision": source["sha256"]},
              "createdAt": services.now_iso()}
    catalogue = services.store.kv_get(CATALOGUE) or {}
    catalogue[report_id] = {key: report[key] for key in ("id", "title", "subjectName", "createdAt")}
    services.store.kv_set(key, report)
    services.store.kv_set(CATALOGUE, catalogue)
    return report


def create(services, args: EvidenceCreateArgs) -> dict:
    with services.db.tx():
        subject = services.resolve_subject(args.subject)
        saved = {entry["id"]: entry for entry in bookmarks.list_saved(services)}
        passages = []
        for ident in dict.fromkeys(args.bookmark_ids):
            entry = saved.get(ident)
            if not entry or not entry["uri"]:
                continue
            original = fam_open.parse(entry["uri"])
            chunk = row(services, "SELECT text FROM chunks WHERE id=?", (entry["chunkId"],))
            source = row(services, "SELECT sha256 FROM sources WHERE id=?", (entry["sourceId"],))
            passages.append({"source": {"uri": original["uri"], "locator": original["locator"], "revision": source["sha256"]},
                             "excerpt": chunk["text"], "note": entry["note"], "title": entry["title"],
                             "sourceId": entry["sourceId"], "chunkId": entry["chunkId"]})
        report = _save(services, subject, args.title, args.claim, args.questions, passages)
    _indexed(services, report)
    return report


def _receipt_key(request_id: str) -> str:
    return f"studyEvidenceDelivery:{_digest(request_id)}"


def delivery_get(services, args: DeliveryGetArgs) -> dict:
    receipt = services.store.kv_get(_receipt_key(args.request_id))
    return receipt["reply"] if receipt else {"status": "missing", "request_id": args.request_id}


def import_passages(services, args: EvidenceImportArgs) -> dict:
    key = _receipt_key(args.request_id)
    digest = _digest(args.model_dump(exclude_none=True))
    with services.db.tx():
        existing = services.store.kv_get(key)
        if existing:
            if existing["digest"] != digest:
                return {"status": "failed", "request_id": args.request_id, "code": "request_mismatch", "retryable": False}
            reply = existing["reply"]
            report = get(services, reply["details"]["report_id"])
        else:
            target = fam_open.parse(args.payload.notebook.uri)
            if not target or target["app"].lower() != "hypatia" or target["kind"] != "subject":
                return {"status": "failed", "request_id": args.request_id, "code": "notebook_missing", "retryable": False}
            subject = services.store.get("subject", target["id"])
            if subject is None:
                return {"status": "failed", "request_id": args.request_id, "code": "notebook_missing", "retryable": False}
            if not args.payload.passages:
                return {"status": "failed", "request_id": args.request_id, "code": "passages_missing", "retryable": False}
            context = args.model_dump(exclude={"payload", "v"}, exclude_none=True)
            origin = fam_open.parse(args.origin.uri)
            label = origin["app"] if origin else args.origin.uri
            passages = [value.model_dump(exclude_none=True) for value in args.payload.passages]
            report = _save(services, subject, f"Evidence · {label}", "", [], passages, context)
            reply = {
                "status": "done",
                "request_id": args.request_id,
                "result": {"uri": _uri("subject", subject["id"]),
                           "revision": subject.get("updatedAt") or subject.get("createdAt") or _digest(subject)},
                "outputs": [report["reference"]],
                "details": {"report_id": report["id"], "passages": len(passages)},
            }
            services.store.kv_set(key, {"digest": digest, "reply": reply})
    _indexed(services, report)
    return reply
