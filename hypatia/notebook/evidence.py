"""Evidence reports backed by ordinary indexed notebook sources."""

import json
from collections import defaultdict, deque
from hashlib import sha256
from urllib.parse import quote
from typing import Literal

from pydantic import BaseModel, Field

from .. import bank, study
from ..hashing import normalize_text
from ..hoard_link import fam_know, fam_open, fam_related, family
from ..mopple_shadow import scope_of
from . import bookmarks, family_library, proof_status, retrieval, sources, worker
from .schema import row


CATALOGUE = "studyEvidenceCatalogue"
HANDOFFS = {
    "darwin": "discovery_from_evidence",
    "coase": "case_attach_hypothesis",
    "writer": "draft_from_evidence",
}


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


class EvidenceSendBody(BaseModel):
    app: Literal["darwin", "coase", "writer"]
    project: EvidenceRef | None = None
    target: EvidenceRef | None = None
    claim: str | None = None
    scope: EvidenceScope | None = None
    passage_order: list[int] | None = None


class EvidenceSendArgs(EvidenceSendBody):
    id: str


class EvidenceSendStatusArgs(DeliveryGetArgs):
    id: str


class EvidenceCitationSelection(BaseModel):
    report_id: str
    positions: list[int]


class EvidenceCreateArgs(BaseModel):
    subject: str
    title: str
    claim: str
    questions: list[str]
    bookmark_ids: list[str] = Field(default_factory=list)
    citations: list[EvidenceCitationSelection] = Field(default_factory=list)


class EvidenceRevisionBody(BaseModel):
    title: str
    claim: str
    questions: list[str]
    bookmark_ids: list[str] = Field(default_factory=list)
    passage_order: list[int] | None = None
    passage_notes: dict[int, str] = Field(default_factory=dict)
    citations: list[EvidenceCitationSelection] = Field(default_factory=list)


class EvidenceRevisionArgs(EvidenceRevisionBody):
    id: str


class EvidenceListArgs(BaseModel):
    q: str = ""
    subject: str | None = None
    latest_only: bool = False


class EvidenceGetArgs(BaseModel):
    id: str


class EvidenceMarkdownArgs(EvidenceGetArgs):
    language: Literal["es", "en"] = "es"
    position: int | None = None


class EvidenceCompareArgs(EvidenceGetArgs):
    base: str


class EvidenceReviewBody(BaseModel):
    index: int
    answer: str


class EvidenceReviewArgs(EvidenceReviewBody):
    id: str


def _digest(value) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(text.encode("utf-8")).hexdigest()


def _uri(kind: str, ident: str) -> str:
    return f"hoard://hypatia/{kind}/{quote(ident, safe='')}"


def _with_report_ref(report: dict) -> dict:
    ident = f"evidence:{report['id']}"
    revision = report["reference"]["revision"]
    return {
        **report,
        "reportRef": {"uri": _uri("citation", ident), "revision": revision},
        "passageRefs": [{"uri": _uri("citation", f"{ident}:quote:{number}"), "revision": revision}
                        for number, _ in enumerate(report.get("passages", []), 1)],
    }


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
    sent = services.store.kv_get(f"studyEvidenceSent:{report_id}")
    cards = services.store.kv_get(f"studyEvidenceReview:{report_id}") or {}
    active_cards = {index: card for index, card in cards.items() if services.store.get("question", card)}
    if sent:
        report = {**report, "sent": list(sent.values())}
    if active_cards:
        report = {**report, "reviewCards": active_cards}
    publication = services.store.kv_get(f"studyEvidencePublication:{report_id}")
    if publication:
        report = {**report, "publication": publication}
    archived = services.store.kv_get(f"studyEvidenceArchive:{report_id}")
    if archived:
        report = {**report, "archive": archived}
    proof = services.store.kv_get(proof_status.KEY.format(report_id))
    if proof:
        report = {**report, "proof": proof_status.status(report, proof)}
    checked = services.store.kv_get(f"studyEvidenceCheck:{report_id}")
    if checked:
        report = {**report, "check": checked}
    return _with_report_ref(report)


def add_review_card(services, args: EvidenceReviewArgs) -> dict:
    key = f"studyEvidenceReview:{args.id}"
    index = str(args.index)
    with services.db.tx():
        report = get(services, args.id)
        if not 0 <= args.index < len(report["questions"]):
            raise LookupError("Evidence question not found.")
        cards = services.store.kv_get(key) or {}
        saved = cards.get(index)
        if saved and services.store.get("question", saved):
            return {"questionId": saved, "existing": True}
        if not args.answer.strip():
            raise ValueError("A reference answer is needed for review.")
        subject = services.resolve_subject(report["subjectId"])
        topic = bank.ensure_topic(services, subject["id"], None)
        label = report["title"].replace("[", "\\[").replace("]", "\\]")
        path = f"/#/?in=evidence&report={quote(report['id'], safe='')}"
        link = f"[{label}]({path})"
        question, existing = bank.add_question(
            services, subject, topic, {
                "type": "DESARROLLO",
                "prompt": report["questions"][args.index],
                "modelAnswer": args.answer.strip(),
                "explanation": link,
            }, origin="alumno", source_ref=report["reference"]["uri"],
        )
        explanation = question.get("explanation") or ""
        if existing and path not in explanation:
            bank.update_question(services, question, {"explanation": "\n\n".join(filter(None, (explanation, link)))})
        cards[index] = question["id"]
        services.store.kv_set(key, cards)
    return {"questionId": question["id"], "existing": existing}


def start_review(services, args: EvidenceGetArgs) -> dict:
    report = get(services, args.id)
    cards = report.get("reviewCards", {})
    ordered = [cards[str(index)] for index in range(len(report["questions"])) if str(index) in cards]
    return study.start_selection(services, ordered)


def _catalogue_lineage(services, entry: dict) -> tuple[str | None, str | None]:
    subject = entry.get("subjectId")
    if subject is not None and "previousId" in entry:
        return subject, entry["previousId"]
    saved = services.store.kv_get(f"studyEvidence:{entry['id']}") or {}
    return subject or saved.get("subjectId"), entry.get("previousId", (saved.get("previous") or {}).get("id"))


def listing(services, q: str = "", subject: str | None = None, latest_only: bool = False) -> dict:
    entries = services.store.kv_get(CATALOGUE) or {}
    superseded = {_catalogue_lineage(services, entry)[1] for entry in entries.values()} if latest_only else set()
    terms = normalize_text(q).split()
    found = []
    for entry in entries.values():
        if entry["id"] in superseded:
            continue
        text = normalize_text(f"{entry['title']} {entry['subjectName']}")
        if terms and not all(term in text for term in terms):
            continue
        if subject and (entry.get("subjectId") or _catalogue_lineage(services, entry)[0]) != subject:
            continue
        found.append({key: entry[key] for key in ("id", "title", "subjectName", "createdAt")})
    return {"reports": sorted(found, key=lambda entry: (entry["createdAt"], entry["id"]), reverse=True)}


def history(services, args: EvidenceGetArgs) -> dict:
    report = get(services, args.id)
    entries = services.store.kv_get(CATALOGUE) or {}
    editions = {}
    children: dict[str, list[str]] = {}
    for entry in entries.values():
        ident = entry["id"]
        subject_id = entry.get("subjectId")
        if subject_id is not None and subject_id != report["subjectId"]:
            continue
        subject_id, previous_id = _catalogue_lineage(services, entry)
        if subject_id != report["subjectId"]:
            continue
        editions[ident] = {"id": ident, "title": entry["title"], "createdAt": entry["createdAt"], "previousId": previous_id}
        if previous_id:
            children.setdefault(previous_id, []).append(ident)
    if args.id not in editions:
        return {"revisions": []}
    root = args.id
    ancestors = {root}
    while (parent := editions[root]["previousId"]) in editions and parent not in ancestors:
        root = parent
        ancestors.add(root)
    pending = [(root, 0)]
    visited = set()
    revisions = []
    while pending:
        ident, depth = pending.pop()
        if ident in visited:
            continue
        visited.add(ident)
        revisions.append({**editions[ident], "depth": depth})
        successors = sorted(children.get(ident, []), key=lambda child: (editions[child]["createdAt"], child), reverse=True)
        pending.extend((child, depth + 1) for child in successors)
    return {"revisions": revisions}


def _comparison_citations(report: dict) -> list[dict]:
    return [{"ref": ref, "position": position, "passage": passage}
            for position, (ref, passage) in enumerate(zip(report["passageRefs"], report["passages"]), 1)]


def _citation_key(citation: dict) -> str:
    passage = citation["passage"]
    return _digest([passage["source"], passage["excerpt"]])


def compare(services, args: EvidenceCompareArgs) -> dict:
    base = get(services, args.base)
    current = get(services, args.id)
    previous = _comparison_citations(base)
    older_by_key = defaultdict(deque)
    for citation in previous:
        older_by_key[_citation_key(citation)].append(citation)
    added, matched = [], []
    for citation in _comparison_citations(current):
        candidates = older_by_key[_citation_key(citation)]
        if candidates:
            matched.append((candidates.popleft(), citation))
        else:
            added.append(citation)
    before_positions = [before["position"] for before, _ in matched]
    old_ranks = {position: rank for rank, position in enumerate(sorted(before_positions))}
    removed = [citation for citation in previous if citation["position"] not in old_ranks]
    changed = []
    for rank, (before, after) in enumerate(matched):
        moved = old_ranks[before["position"]] != rank
        note_changed = before["passage"].get("note", "") != after["passage"].get("note", "")
        if moved or note_changed:
            changed.append({"before": before, "after": after, "moved": moved, "noteChanged": note_changed})
    fields = {key: {"before": base[key], "after": current[key]}
              for key in ("title", "claim", "questions") if base[key] != current[key]}
    before_statement = base.get("proof", {}).get("statement", base["claim"])
    after_statement = current.get("proof", {}).get("statement", current["claim"])
    if before_statement != after_statement and (before_statement != base["claim"] or after_statement != current["claim"]):
        fields["statement"] = {"before": before_statement, "after": after_statement}
    for key, group, name in (("source", "manuscript", "url"), ("version", "manuscript", "version"),
                             ("formal", "formalization", "url")):
        before = base.get("proof", {}).get(group, {}).get(name, "")
        after = current.get("proof", {}).get(group, {}).get(name, "")
        if before != after:
            fields[key] = {"before": before, "after": after}
    return {
        "base": {key: base[key] for key in ("id", "title", "reportRef")},
        "current": {key: current[key] for key in ("id", "title", "reportRef")},
        "fields": fields,
        "citations": {"added": added, "removed": removed, "changed": changed},
    }


MARKDOWN_LABELS = {
    "es": {"report": "Abrir informe", "claim": "Afirmación", "questions": "Preguntas pendientes",
           "passages": "Pasajes citados", "citation": "Cita", "source": "Abrir original",
           "note": "Nota", "revision": "Revisión de origen", "cited_from": "Cita de origen"},
    "en": {"report": "Open report", "claim": "Claim", "questions": "Open questions",
           "passages": "Cited passages", "citation": "Citation", "source": "Open original",
           "note": "Note", "revision": "Original revision", "cited_from": "Original citation"},
}


def markdown_export(services, args: EvidenceMarkdownArgs) -> dict:
    report = get(services, args.id)
    labels = MARKDOWN_LABELS[args.language]
    report_address = _address(report["reportRef"])
    blocks = [f"# {report['title']}", f"[{labels['report']}](<{report_address}>)"]
    if report["claim"]:
        blocks.extend((f"## {labels['claim']}", report["claim"]))
    if args.position is None and report["questions"]:
        blocks.extend((f"## {labels['questions']}", "\n".join(f"- {question}" for question in report["questions"])))
    blocks.append(f"## {labels['passages']}")
    order = None if args.position is None else [args.position]
    for position in _passage_positions(len(report["passages"]), order):
        passage = report["passages"][position - 1]
        ref = report["passageRefs"][position - 1]
        citation_address = _address(ref)
        source = passage["source"]
        source_address = _address(source)
        blocks.append(f"### [{labels['citation']} {position}](<{citation_address}>)")
        if passage.get("title"):
            blocks.append(passage["title"])
        blocks.append("\n".join(f"> {line}" for line in passage["excerpt"].splitlines()))
        if passage.get("note"):
            blocks.append(f"**{labels['note']}**\n\n{passage['note']}")
        blocks.append(f"[{labels['source']}](<{source_address}>) · {labels['revision']} {source['revision']}")
        if passage.get("reusedFrom"):
            origin = _address(passage["reusedFrom"]["ref"])
            blocks.append(f"[{labels['cited_from']}](<{origin}>)")
    suffix = f"-citation-{args.position}" if args.position is not None else ""
    return {"filename": f"evidence-{args.id}{suffix}.md", "markdown": "\n\n".join(blocks) + "\n"}


def _report_text(report: dict) -> str:
    blocks = [f"# {report['title']}"]
    if report["claim"]:
        blocks.append(report["claim"])
    blocks.extend("\n\n".join(filter(None, [
        passage.get("title"), passage["excerpt"], passage.get("note"), _address(passage["source"]),
        f"Revision: {passage['source']['revision']}",
    ])) for passage in report["passages"])
    if report["questions"]:
        blocks.append("\n".join(f"- {question}" for question in report["questions"]))
    if report["context"]:
        blocks.append(_address(report["context"]["origin"]))
    if report.get("incoming") and report["incoming"]["origin"] != (report["context"] or {}).get("origin"):
        blocks.append(_address(report["incoming"]["origin"]))
    if report.get("previous"):
        blocks.append(_address(report["previous"]))
    return "\n\n".join(blocks) + "\n"


def _save(services, subject: dict, title: str, claim: str, questions: list[str], passages: list[dict],
          context: dict | None = None, previous: dict | None = None, incoming: dict | None = None) -> dict:
    title = " ".join(title.split())
    if not title or not passages:
        raise ValueError("An evidence report needs a title and at least one passage.")
    fields = {"subjectId": subject["id"], "title": title, "claim": claim.strip(),
              "questions": [value.strip() for value in questions if value.strip()], "passages": passages,
              "context": context}
    if previous:
        fields["previous"] = previous
    if incoming:
        fields["incoming"] = incoming
    report_id = _digest(fields)[:32]
    key = f"studyEvidence:{report_id}"
    existing = services.store.kv_get(key)
    if existing:
        return existing
    source, _ = sources.save_markdown(services, subject["id"], f"evidence-{report_id}.md", title, _report_text(fields))
    report = {**fields, "id": report_id, "subjectName": subject["name"], "sourceId": source["id"],
              "reference": {"uri": _uri("document", source["id"]), "revision": source["sha256"]},
              "createdAt": services.now_iso()}
    catalogue = services.store.kv_get(CATALOGUE) or {}
    catalogue[report_id] = {
        **{key: report[key] for key in ("id", "title", "subjectId", "subjectName", "createdAt")},
        "previousId": previous["id"] if previous else None,
    }
    services.store.kv_set(key, report)
    services.store.kv_set(CATALOGUE, catalogue)
    return report


def _saved_passages(services, bookmark_ids: list[str]) -> list[dict]:
    if not bookmark_ids:
        return []
    saved = {entry["id"]: entry for entry in bookmarks.list_saved(services)}
    passages = []
    for ident in dict.fromkeys(bookmark_ids):
        entry = saved.get(ident)
        if not entry or not entry["uri"]:
            continue
        original = fam_open.parse(entry["uri"])
        chunk = row(services, "SELECT text FROM chunks WHERE id=?", (entry["chunkId"],))
        source = row(services, "SELECT sha256 FROM sources WHERE id=?", (entry["sourceId"],))
        passages.append({"source": {"uri": original["uri"], "locator": original["locator"], "revision": source["sha256"]},
                         "excerpt": chunk["text"], "note": entry["note"], "title": entry["title"],
                         "sourceId": entry["sourceId"], "chunkId": entry["chunkId"]})
    return passages


def create(services, args: EvidenceCreateArgs) -> dict:
    with services.db.tx():
        subject = services.resolve_subject(args.subject)
        passages = _saved_passages(services, args.bookmark_ids)
        _append_selected_citations(services, passages, args.citations)
        report = _save(services, subject, args.title, args.claim, args.questions, passages)
    _indexed(services, report)
    return _with_report_ref(report)


def _inherit_review_cards(services, base: dict, updated: dict) -> None:
    old_cards = base.get("reviewCards", {})
    by_question = {base["questions"][int(index)]: card for index, card in old_cards.items()}
    inherited = {str(index): by_question[question] for index, question in enumerate(updated["questions"]) if question in by_question}
    if inherited:
        key = f"studyEvidenceReview:{updated['id']}"
        saved = services.store.kv_get(key) or {}
        services.store.kv_set(key, {**inherited, **saved})


def _passage_positions(size: int, order: list[int] | None) -> list[int]:
    if order is None:
        return list(range(1, size + 1))
    if any(position < 1 or position > size for position in order):
        raise LookupError("Evidence passage not found in this revision.")
    return list(dict.fromkeys(order))


def _quote_identity(passage: dict) -> tuple:
    ref = passage["source"]
    return ref["uri"], ref.get("locator"), ref["revision"], passage["excerpt"]


def _append_selected_citations(services, passages: list[dict], selections: list[EvidenceCitationSelection]) -> None:
    seen = {_quote_identity(item) for item in passages}
    for selection in selections:
        donor = get(services, selection.report_id)
        for position in _passage_positions(len(donor["passages"]), selection.positions):
            passage = donor["passages"][position - 1]
            identity = _quote_identity(passage)
            if identity in seen:
                continue
            origin = {"reportId": donor["id"], "position": position, "ref": donor["passageRefs"][position - 1]}
            passages.append({**passage, "reusedFrom": origin})
            seen.add(identity)


def revise(services, args: EvidenceRevisionArgs) -> dict:
    with services.db.tx():
        base = get(services, args.id)
        subject = services.resolve_subject(base["subjectId"])
        title = " ".join(args.title.split())
        claim = args.claim.strip()
        questions = [question.strip() for question in args.questions if question.strip()]
        positions = _passage_positions(len(base["passages"]), args.passage_order)
        passages = []
        for position in positions:
            passage = base["passages"][position - 1]
            if position in args.passage_notes:
                note = args.passage_notes[position].strip()
                if note != (passage.get("note") or ""):
                    passage = {**passage, "note": note}
            passages.append(passage)
        seen = {_digest(item["source"]) for item in passages}
        for item in _saved_passages(services, args.bookmark_ids):
            ref = _digest(item["source"])
            if ref not in seen:
                passages.append(item)
                seen.add(ref)
        _append_selected_citations(services, passages, args.citations)
        if (title, claim, questions, passages) == (base["title"], base["claim"], base["questions"], base["passages"]):
            return base
        previous = {**base["reportRef"], "id": base["id"]}
        updated = _save(services, subject, title, claim, questions, passages, base["context"], previous, base.get("incoming"))
        _inherit_review_cards(services, base, updated)
        proof_status.inherit(services, base["id"], updated["id"])
        updated = get(services, updated["id"])
    _indexed(services, updated)
    return updated


def _receipt_key(request_id: str) -> str:
    return f"studyEvidenceDelivery:{_digest(request_id)}"


def delivery_get(services, args: DeliveryGetArgs) -> dict:
    receipt = services.store.kv_get(_receipt_key(args.request_id))
    return receipt["reply"] if receipt else {"status": "missing", "request_id": args.request_id}


def _import_target(services, uri: str) -> tuple[dict | None, dict | None]:
    target = fam_open.parse(uri)
    if not target or target["app"].lower() != "hypatia":
        return None, None
    if target["kind"] == "subject":
        return services.store.get("subject", target["id"]), None
    if target["kind"] == "citation" and target["id"].startswith("evidence:"):
        ident = target["id"].removeprefix("evidence:")
        try:
            base = get(services, ident)
        except LookupError:
            return None, None
        return services.store.get("subject", base["subjectId"]), base
    return None, None


def _append_incoming(services, subject: dict, base: dict, passages: list[dict], context: dict) -> dict:
    combined = list(base["passages"])
    seen = {_quote_identity(item) for item in combined}
    for item in passages:
        identity = _quote_identity(item)
        if identity not in seen:
            combined.append(item)
            seen.add(identity)
    previous = {**base["reportRef"], "id": base["id"]}
    report = _save(services, subject, base["title"], base["claim"], base["questions"], combined,
                   base["context"] or context, previous, context)
    _inherit_review_cards(services, base, report)
    return report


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
            subject, base = _import_target(services, args.payload.notebook.uri)
            if subject is None:
                return {"status": "failed", "request_id": args.request_id, "code": "notebook_missing", "retryable": False}
            if not args.payload.passages:
                return {"status": "failed", "request_id": args.request_id, "code": "passages_missing", "retryable": False}
            context = args.model_dump(exclude={"payload", "v"}, exclude_none=True)
            passages = [value.model_dump(exclude_none=True) for value in args.payload.passages]
            if base:
                report = _append_incoming(services, subject, base, passages, context)
            else:
                origin = fam_open.parse(args.origin.uri)
                label = origin["app"] if origin else args.origin.uri
                report = _save(services, subject, f"Evidence · {label}", "", [], passages, context)
            reply = {
                "status": "done",
                "request_id": args.request_id,
                "result": {"uri": _uri("subject", subject["id"]),
                           "revision": subject.get("updatedAt") or subject.get("createdAt") or _digest(subject)},
                "outputs": [report["reference"], _with_report_ref(report)["reportRef"]],
                "details": {"report_id": report["id"], "passages": len(passages)},
            }
            services.store.kv_set(key, {"digest": digest, "reply": reply})
    _indexed(services, report)
    return reply


def related(services, args: EvidenceGetArgs) -> dict:
    report = get(services, args.id)
    context = report["context"] or {}
    text = " ".join([report["claim"], *(retrieval.snippet(item["excerpt"]) for item in report["passages"][:3])])
    result = fam_related.related(
        uri=report["reportRef"]["uri"], title=report["title"], text=text,
        scope=context.get("scope") or {"sphere": "personal"}, exclude_app="hypatia", limit=6, timeout_s=3,
    )
    return {"available": result["ok"], "items": result.get("items") or []}


def archive(services, args: EvidenceGetArgs) -> dict:
    report = get(services, args.id)
    previous = report.get("archive")
    if previous:
        return previous
    ref = report["reportRef"]
    text = _report_text(report) + f"\n{_address(ref)}\nRevision: {ref['revision']}\n"
    result = family_library.archive_text(report["title"], text)
    if result["status"] != "archived":
        return result
    receipt = {**result, "reportRef": ref}
    key = f"studyEvidenceArchive:{args.id}"
    with services.db.tx():
        saved = services.store.kv_get(key)
        if saved:
            return saved
        services.store.kv_set(key, receipt)
    return receipt


def publish(services, args: EvidenceGetArgs) -> dict:
    report = get(services, args.id)
    previous = report.get("publication")
    if previous and previous["status"] == "published":
        return previous
    ref = report["reportRef"]
    context = report["context"] or {}
    record = {
        "uri": ref["uri"], "kind": "citation", "title": report["title"], "text": _report_text(report),
        "scope": context.get("scope") or scope_of(report["subjectId"]), "by_app": "hypatia",
        "meta": {"studyKind": "evidence", "revision": ref["revision"]},
    }
    outcome = fam_know.remember(record, idempotency_key=f"hypatia-evidence-{_digest(record)}", timeout_s=6)
    status = "published" if outcome.get("ok") else "pending" if outcome.get("queued") else "unavailable"
    publication = {**ref, "status": status}
    key = f"studyEvidencePublication:{args.id}"
    with services.db.tx():
        saved = services.store.kv_get(key)
        if saved and saved["status"] == "published":
            return saved
        if status != "unavailable":
            services.store.kv_set(key, publication)
    return publication


def _save_remote_reply(services, report_id: str, app: str, request_id: str, response: dict,
                       sent_evidence: dict | None = None, destination: dict | None = None) -> dict:
    key = f"studyEvidenceSent:{report_id}"
    reply = response.get("result") if response.get("ok") else None
    status = reply.get("status") if isinstance(reply, dict) else None
    if status == "done":
        ref = reply.get("result")
        if not isinstance(ref, dict) or not fam_open.parse(ref.get("uri")) or not ref.get("revision"):
            status = None
    if status not in ("done", "pending"):
        return {"app": app, "status": "failed", "request_id": request_id,
                "code": reply.get("code", "destination_unavailable") if isinstance(reply, dict) else "destination_unavailable",
                "retryable": reply.get("retryable", True) if isinstance(reply, dict) else True}
    entry = {**reply, "app": app, "request_id": request_id}
    with services.db.tx():
        sent = services.store.kv_get(key) or {}
        previous = sent.get(request_id)
        if previous and previous["status"] == "done":
            return previous
        for name, value in (("sentEvidence", sent_evidence), ("destination", destination)):
            recorded = (previous or {}).get(name, value)
            if recorded is not None:
                entry[name] = recorded
        sent[request_id] = entry
        services.store.kv_set(key, sent)
    return entry


def send_status(services, args: EvidenceSendStatusArgs) -> dict:
    sent = services.store.kv_get(f"studyEvidenceSent:{args.id}") or {}
    entry = sent.get(args.request_id)
    if entry is None:
        return {"status": "missing", "request_id": args.request_id}
    if entry["status"] == "done":
        return entry
    reply = family.call(entry["app"], "family_delivery_get", {"request_id": args.request_id}, timeout=8)
    return _save_remote_reply(services, args.id, entry["app"], args.request_id, reply)


def send(services, args: EvidenceSendArgs) -> dict:
    report = get(services, args.id)
    context = report["context"] or {}
    project = args.project.model_dump(exclude_none=True) if args.project else context.get("project")
    if not project or not project.get("uri") or not project.get("revision"):
        raise ValueError("Select the Atlas project for this evidence.")
    scope = args.scope.model_dump(exclude_none=True) if args.scope else context.get("scope", {"sphere": "personal"})
    target = args.target.model_dump(exclude_none=True) if args.target else None
    if args.app != "darwin" and (not target or not target.get("uri") or not target.get("revision")):
        raise ValueError("Select the destination and its revision.")
    claim = (args.claim or report["claim"]).strip()
    if not claim:
        raise ValueError("Write the claim supported by the evidence.")
    positions = _passage_positions(len(report["passages"]), args.passage_order)
    passages = [report["passages"][position - 1] for position in positions]
    quotes = [{"source": {key: value for key, value in item["source"].items() if value is not None},
               "excerpt": item["excerpt"]} for item in passages]
    if args.app == "writer":
        body = "\n\n".join([claim, *(f"- {question}" for question in report["questions"])])
        payload = {"project": target, "sections": [{"key": report["id"], "heading": report["title"], "body": body,
                                                    "citations": quotes, "figures": []}]}
    else:
        payload = {"claim": claim, "evidence": quotes}
        if args.app == "coase":
            payload["case"] = target
    envelope = {"v": 1, "flow_id": context.get("flow_id", report["id"]), "origin": report["reference"],
                "scope": scope, "project": project, "payload": payload}
    request_id = "hypatia-evidence-" + _digest([args.app, envelope])[:32]
    envelope["request_id"] = request_id
    previous = next((entry for entry in report.get("sent", []) if entry["request_id"] == request_id), None)
    if previous:
        return send_status(services, EvidenceSendStatusArgs(id=args.id, request_id=request_id))
    sent_evidence = {
        "claim": claim,
        "citations": [{"position": position, "ref": report["passageRefs"][position - 1], "source": item["source"]}
                      for position, item in zip(positions, quotes)],
    }
    response = family.call(args.app, HANDOFFS[args.app], envelope, timeout=20)
    destination = {"project": project}
    if args.app != "darwin" and target is not None:
        destination["target"] = target
    return _save_remote_reply(services, args.id, args.app, request_id, response, sent_evidence, destination)
