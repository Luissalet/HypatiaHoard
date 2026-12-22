"""The changes an agent makes to a subject, kept apart until the person keeps or discards each one.

A subject is one document: its questions, topics, key concepts and deliverables, without the study history. The tools that
only write the bank are rehearsed; the rest are kept as calls. The contract is ``docs/commons/proposals.md`` of the Hub.
"""

from __future__ import annotations

import json
from typing import Any, Mapping

from . import bank, records
from .hashing import compute_concept_hash, compute_content_hash
from .hoard_link import fam_proposals
from .hoard_link.fam_proposals import MISSING

QUESTION_FIELDS = ("type", "topicId", "prompt", "options", "correctOptionIds", "clozeText", "blanks", "modelAnswer", "numericAnswer",
                   "keywords", "explanation", "difficulty", "tags", "notes", "starred", "pageHtml", "sourceRef")
TOPIC_FIELDS = ("title", "order", "pdfFilename")
CONCEPT_FIELDS = ("category", "topicId", "title", "content", "tags")
DELIVERABLE_FIELDS = ("name", "type", "status", "dueDate", "dueTime")
SUBJECT_FIELDS = ("name", "examDate", "color")
#: The lists of the document: ``{name: (record kind, fields)}``.
LISTS = {"topics": ("topic", TOPIC_FIELDS), "questions": ("question", QUESTION_FIELDS), "concepts": ("keyConcept", CONCEPT_FIELDS),
         "deliverables": ("deliverable", DELIVERABLE_FIELDS)}
TRASH = "proposalTrash:{}"
WITH_IT = "@questions"                  # what the trash of a topic keeps of its questions, which go away with it
REHEARSE = frozenset({
    "questions_add", "question_update", "question_delete", "questions_suggest_accept", "cards_add", "cards_import", "page_card_add",
    "key_concept_add", "deliverable_add", "subject_create", "record_patch",
    "subjects_list", "topics_list", "questions_search", "question_get", "key_concepts", "pages_list", "deliverables_upcoming", "record_get"})
LABELS = {"prompt": "enunciado", "options": "opciones", "correctOptionIds": "respuesta correcta", "clozeText": "texto", "blanks": "huecos",
          "modelAnswer": "respuesta", "numericAnswer": "resultado", "keywords": "palabras clave", "explanation": "explicación",
          "difficulty": "dificultad", "tags": "etiquetas", "notes": "nota", "starred": "marca", "topicId": "tema", "pageHtml": "página", "sourceRef": "origen",
          "title": "título", "content": "contenido", "category": "tipo", "order": "orden", "name": "nombre", "examDate": "fecha de examen",
          "color": "color", "status": "estado", "dueDate": "fecha", "dueTime": "hora", "type": "tipo"}


def _row(record: Mapping[str, Any], fields: tuple[str, ...]) -> dict[str, Any]:
    return {"id": record["id"], **{k: record[k] for k in fields if record.get(k) not in (None, "", [])}}


def load(svc: Any, subject_id: str) -> dict[str, Any] | None:
    subject = svc.store.get("subject", subject_id)
    if subject is None:
        return None
    doc = {k: subject.get(k) for k in SUBJECT_FIELDS}
    for name, (kind, fields) in LISTS.items():
        found = svc.store.list(kind, subject_id)
        found.sort(key=lambda r: ((r.get("order") or 0) if name == "topics" else 0, r.get("createdAt") or "", r["id"]))
        doc[name] = [_row(r, fields) for r in found]
    return doc


def read(svc: Any, ref: fam_proposals.Ref) -> Any:
    """One place, without reading the rest of the bank."""
    parts = ref.parts
    if not parts:
        return load(svc, ref.id) or MISSING
    if len(parts) == 1 and parts[0] in SUBJECT_FIELDS:
        subject = svc.store.get("subject", ref.id)
        return MISSING if subject is None else subject.get(parts[0])
    if len(parts) < 2 or parts[0] not in LISTS or parts[-1].startswith("@"):
        return fam_proposals.walk(load(svc, ref.id), parts)
    kind, fields = LISTS[parts[0]]
    record = svc.store.get(kind, parts[1])
    if record is None or record.get("subjectId") != ref.id:
        return MISSING
    return fam_proposals.walk(_row(record, fields), parts[2:]) if len(parts) > 2 else _row(record, fields)


def _with_topic(svc: Any, subject_id: str, topic_id: Any, new_topic: Any) -> None:
    """A question can be kept before the new topic it was written for: the topic comes with it."""
    if topic_id and not svc.store.get("topic", topic_id):
        proposed = new_topic(topic_id)
        if proposed:
            _insert(svc, subject_id, "topics", topic_id, proposed, new_topic)


def _insert(svc: Any, subject_id: str, name: str, ident: str, value: Mapping[str, Any], new_topic: Any) -> None:
    kind, fields = LISTS[name]
    now = svc.now_iso()
    kept = svc.store.kv_get(TRASH.format(ident)) or {}             # an undone removal brings back what the document does not show: history, pictures…
    record = {**{k: v for k, v in kept.items() if k not in (*fields, WITH_IT) or k in ("order", "sourceRef")}, **value, "id": ident, "subjectId": subject_id, "updatedAt": now}
    record.setdefault("createdAt", now)
    if kind == "question":
        record.setdefault("stats", {"seen": 0, "correct": 0, "wrong": 0})
        _with_topic(svc, subject_id, record.get("topicId"), new_topic)
        if not svc.store.get("topic", record.get("topicId") or ""):
            record["topicId"] = bank.ensure_topic(svc, subject_id, None)["id"]
        bank.validate_question(record)
        record["contentHash"] = compute_content_hash(record)
    elif kind == "keyConcept":
        record.setdefault("order", len(svc.store.list("keyConcept", subject_id)))
        record["contentHash"] = compute_concept_hash(record["category"], record["title"], record["content"])
    elif kind == "deliverable":
        record.setdefault("status", "pending")
        record.setdefault("continuousPoints", 0)
    svc.store.put(kind, record)
    for question in kept.get(WITH_IT) or []:
        if not svc.store.get("question", question["id"]):
            svc.store.put("question", {**question, "updatedAt": now})


def _edited(node: Any, parts: tuple[str, ...], value: Any) -> Any:
    """``node`` with ``value`` at ``parts`` (lists of items by their id)."""
    if not parts:
        return None if value is MISSING else value
    if isinstance(node, list):
        out, found = [], False
        for item in node:
            if isinstance(item, dict) and str(item.get("id")) == parts[0]:
                found = True
                changed = _edited(item, parts[1:], value)
                if changed is not None:
                    out.append(changed)
            else:
                out.append(item)
        if not found and len(parts) == 1 and value is not MISSING:
            out.append({**value, "id": parts[0]} if isinstance(value, Mapping) else value)
        return out
    out = dict(node or {})
    if len(parts) == 1 and value is MISSING:
        out.pop(parts[0], None)
    else:
        out[parts[0]] = _edited(out.get(parts[0]), parts[1:], value)
    return out


def apply(svc: Any, ref: fam_proposals.Ref, value: Any, new_topic: Any = lambda ident: None) -> str | None:
    parts = ref.parts
    if len(parts) == 1 and parts[0] in SUBJECT_FIELDS:
        records.patch_record(svc, "subject", ref.id, {parts[0]: None if value is MISSING else value})
        return None
    if len(parts) < 2 or parts[0] not in LISTS:
        raise ValueError(f"Nothing can be written at {ref.path!r}.")
    kind, _ = LISTS[parts[0]]
    if len(parts) == 2:
        if value is MISSING:
            record = svc.store.get(kind, parts[1])
            if record is not None:
                if kind == "topic":
                    record = {**record, WITH_IT: [q for q in svc.store.list("question", ref.id) if q.get("topicId") == parts[1]]}
                svc.store.kv_set(TRASH.format(parts[1]), record)
                svc.store.delete(kind, parts[1])
            return None
        _insert(svc, ref.id, parts[0], parts[1], value, new_topic)
        return None
    if parts[2].startswith("@"):                       # the order inside a list follows the creation date: nothing to move
        return None
    field = parts[2]
    if len(parts) > 3:
        value = _edited(records.get_record(svc, kind, parts[1]).get(field), parts[3:], value)
    if field == "topicId":
        _with_topic(svc, ref.id, value, new_topic)
    records.patch_record(svc, kind, parts[1], {field: None if value is MISSING else value})
    return None


def label(doc: Mapping[str, Any], path: str) -> str:
    parts = fam_proposals.split_path(path)
    if len(parts) < 2:
        return LABELS.get(parts[0], parts[0]).capitalize() if parts else "Asignatura"
    items = doc.get(parts[0]) or []
    item = next((i for i in items if i["id"] == parts[1]), {})
    name = item.get("prompt") or item.get("title") or item.get("name") or {"questions": "Pregunta nueva", "concepts": "Concepto nuevo",
                                                                         "topics": "Tema nuevo", "deliverables": "Entrega nueva"}.get(parts[0], "")
    name = " ".join(str(name).split())
    name = name if len(name) <= 60 else name[:57].rstrip() + "…"
    return f"{name} · {LABELS.get(parts[2], parts[2])}" if len(parts) > 2 else name


def url(subject_id: str, path: str) -> str:
    parts = fam_proposals.split_path(path)
    if len(parts) > 1 and parts[0] == "questions":
        return f"/#/open/question/{parts[1]}"
    return f"/#/subject/{subject_id}"


def _things(svc: Any, name: str, arguments: Mapping[str, Any], result: Any) -> list[str]:
    """The subject a call touches: by its name, or through the question or record it edits."""
    ref = arguments.get("subject") or arguments.get("deck") or (arguments.get("name") if name == "subject_create" else None)
    if name == "record_patch":
        record = svc.store.get(arguments.get("kind"), str(arguments.get("id"))) if arguments.get("kind") in {k for k, _ in LISTS.values()} | {"subject"} else None
        ident = (record or {}).get("subjectId") or (record or {}).get("id")
        return [f"hoard://hypatia/subject/{ident}"] if ident else []
    if ref:
        try:
            return [f"hoard://hypatia/subject/{svc.resolve_subject(str(ref))['id']}"]
        except LookupError:
            return []
    if arguments.get("id"):
        question = svc.store.get("question", str(arguments["id"]))
        if question:
            return [f"hoard://hypatia/subject/{question['subjectId']}"]
    return []


def build(data_dir: Any, ctx: Any) -> fam_proposals.Proposals:
    from .agent_tools import TOOLS, call_tool

    proposals = fam_proposals.Proposals(data_dir, app="hypatia", ctx=ctx, sandbox=lambda svc: svc.db.tx())

    def new_topic(ident: str) -> Any:
        row = proposals.db.one("SELECT after FROM changes WHERE path = ? AND op = 'insert' ORDER BY id DESC LIMIT 1", (f"topics/{ident}",))
        return json.loads(row["after"]) if row and row["after"] else None

    proposals.kind("subject", load=load, apply=lambda svc, ref, value: apply(svc, ref, value, new_topic), read=read, title=lambda svc, ident: (svc.store.get("subject", ident) or {}).get("name") or "",
                   label=label, url=url)
    proposals.tools(TOOLS, call=call_tool, rehearse=REHEARSE, covers={"records", "tombstones", "questions_fts*", "kv"},
                    things=lambda name, args, result: _things(ctx(), name, args, result))
    return proposals
