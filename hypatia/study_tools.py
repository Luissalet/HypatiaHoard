"""Writes the family needs and the app only had on screen: a new subject, a deck of cards from a table, a deliverable."""

from __future__ import annotations

import csv
import io
import json
import re
from datetime import date
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from . import bank, origins
from .hashing import normalize_text
from .hoard_link.docs.textclean import decode_text
from .hoard_link import fam_materials as fm
from .tooling import Tool, ann

FRONT = ("front", "anverso", "pregunta", "question", "prompt", "termino", "term", "palabra", "word", "concepto", "concept", "frente")
BACK = ("back", "reverso", "respuesta", "answer", "definicion", "definition", "significado", "meaning", "traduccion", "translation", "dorso")
TOPIC = ("topic", "tema", "deck", "mazo", "seccion", "section", "unidad", "unit")
TAGS = ("tags", "etiquetas", "etiqueta", "tag")


class SubjectCreateArgs(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    exam_date: date | None = Field(None, description="Exam date YYYY-MM-DD, if known.")
    color: str | None = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")


class CardsImportArgs(BaseModel):
    subject: str = Field(..., min_length=1, max_length=200, description="Subject name or id; created if missing.")
    path: str | None = Field(None, max_length=2000, description="A local CSV, TSV or JSON file. Or give text.")
    text: str | None = Field(None, max_length=5_000_000, description="The table itself, instead of a file.")
    front: str | None = Field(None, max_length=200, description="Column with the question; found by its name when omitted, otherwise the first.")
    back: str | None = Field(None, max_length=200, description="Column with the answer; found by its name when omitted, otherwise the second.")
    topic: str | None = Field(None, max_length=200, description="Topic for every card; omit to use the topic column, or 'Tarjetas'.")
    source_ref: str = Field("", max_length=500, description="Address of the thing the table came from; kept with each card.")
    source_title: str = Field("", max_length=200, description="Its title.")
    save: bool = Field(True, description="false: preview the cards, nothing stored.")


class DeliverableAddArgs(BaseModel):
    subject: str = Field(..., min_length=1, max_length=200, description="Subject name, slug, prefix or id.")
    name: str = Field(..., min_length=1, max_length=300)
    due_date: date
    due_time: str | None = Field(None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$", description="HH:MM, local time.")
    type: Literal["activity", "test", "exam", "otro"] = "activity"


def subject_create(services: Any, args: SubjectCreateArgs) -> dict:
    subject, created = bank.ensure_subject(services, args.name)
    changes = {k: v for k, v in (("examDate", args.exam_date and args.exam_date.isoformat()), ("color", args.color)) if v and subject.get(k) != v}
    if changes:
        subject = {**subject, **changes, "updatedAt": services.now_iso()}
        services.store.put("subject", subject)
    return {"subject": bank.subject_summary(services, subject), "created": created, "uri": f"hoard://hypatia/subject/{subject['id']}"}


def _table(text: str, name: str = "") -> list[dict[str, str]]:
    body = text.lstrip("\ufeff").strip()
    if body[:1] in "[{" and not name.endswith((".csv", ".tsv")):
        data = json.loads(body)
        found = data if isinstance(data, list) else next((data[k] for k in ("cards", "rows", "items", "data") if isinstance(data.get(k), list)), [data])
        return [{str(k): " ".join(map(str, v)) if isinstance(v, list) else str(v if v is not None else "") for k, v in r.items()} for r in found if isinstance(r, dict)]
    try:
        dialect: Any = csv.Sniffer().sniff(body[:8000], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel_tab if name.endswith(".tsv") else csv.excel
    lines = [r for r in csv.reader(io.StringIO(body), dialect) if any(c.strip() for c in r)]
    if not lines:
        return []
    known = {normalize_text(c) for c in lines[0]} & {*FRONT, *BACK, *TOPIC, *TAGS}
    lines = lines[_title_rows(lines):]
    headed = bool(known) or _is_header(lines)
    header = [c.strip() or f"col{i + 1}" for i, c in enumerate(lines[0])] if headed else [f"col{i + 1}" for i in range(len(lines[0]))]
    return [dict(zip(header, [c.strip() for c in r])) for r in (lines[1:] if headed else lines)]


def _figure(cell: str) -> bool:
    return bool(re.fullmatch(r"[-+]?[\d.,\s]*\d[\d.,\s]*[%€$]?|\d{1,4}[-/]\d{1,2}[-/]\d{1,4}", cell.strip()))


def _title_rows(lines: list[list[str]]) -> int:
    """How many rows over the header only group columns (a spreadsheet's double header)."""
    if len(lines) > 3 and any(not c.strip() for c in lines[0]) and all(c.strip() for c in lines[1]) and not any(_figure(c) for c in lines[0] + lines[1]):
        return 1
    return 0


def _is_header(lines: list[list[str]]) -> bool:
    """A first row with only words over columns of figures or dates."""
    if len(lines) < 2 or any(_figure(c) for c in lines[0]) or len({c.strip() for c in lines[0]}) != len(lines[0]):
        return False
    below = lines[1:21]
    return any(sum(_figure(r[i]) for r in below if i < len(r)) > len(below) / 2 for i in range(len(lines[0])))


def _column(columns: list[str], asked: str | None, names: tuple[str, ...], fallback: int | None, taken: set[str]) -> str | None:
    if asked:
        for c in columns:
            if normalize_text(c) == normalize_text(asked):
                return c
        raise ValueError(f"The table has no column «{asked}». Columns: {', '.join(columns)}.")
    for wanted in names:
        for c in columns:
            if c not in taken and normalize_text(c) == wanted:
                return c
    free = [c for c in columns if c not in taken]
    return free[fallback] if fallback is not None and len(free) > fallback else None


def read_cards(source: Path | str, asked: dict[str, Any]) -> tuple[list[dict], dict, int]:
    """``(cards, columns, skipped)`` of a table, in a file or as text. ``asked``: the columns and the topic somebody chose."""
    table = _table(decode_text(source.read_bytes()), source.name.lower()) if isinstance(source, Path) else _table(source)
    if not table:
        raise ValueError("The table has no rows.")
    columns = list(table[0])
    front = _column(columns, asked.get("front"), FRONT, 0, set())
    back = _column(columns, asked.get("back"), BACK, None, {front} if front else set())
    rest = [c for c in columns if c != front]
    several = back is None and len(rest) > 1                             # no column is the answer: all of them are, each with its name
    back = back or (rest[0] if rest else None)
    if not front or not back:
        raise ValueError(f"Two columns are needed, one with the question and one with the answer. Columns: {', '.join(columns)}.")
    topic_column = None if asked.get("topic") else _column(columns, None, TOPIC, None, {front, back})
    tags_column = _column(columns, None, TAGS, None, {front, back})
    rest = [c for c in rest if c not in (topic_column, tags_column)]
    several = several and len(rest) > 1
    cards, skipped = [], 0
    for r in table:
        question, answer = (r.get(front) or "").strip(), (r.get(back) or "").strip()
        if several:
            answer = "\n".join(f"{c}: {r[c].strip()}" for c in rest if (r.get(c) or "").strip())
        if not question or not answer:
            skipped += 1
            continue
        cards.append({"front": question, "back": answer, "topic": asked.get("topic") or (r.get(topic_column) or "").strip() or "Tarjetas",
                      "tags": (r.get(tags_column) or "").split() if tags_column else []})
    return cards, {"front": front, "back": ", ".join(rest) if several else back, "topic": topic_column}, skipped


def cards_import(services: Any, args: CardsImportArgs) -> dict:
    if bool(args.path) == bool(args.text):
        raise ValueError("Give path or text, not both.")
    if args.path and not Path(args.path).is_file():
        raise ValueError(f"The file does not exist: {args.path}")
    asked = {"front": args.front, "back": args.back, "topic": args.topic}
    cards, columns, skipped = read_cards(Path(args.path) if args.path else args.text or "", asked)
    summary = {"columns": columns, "count": len(cards), "skipped": skipped}
    if not args.save:
        return {**summary, "saved": False, "cards": cards[:50]}
    if not cards:
        raise ValueError("No row has both a question and an answer.")
    with services.db.tx():
        subject, created = bank.ensure_subject(services, args.subject)
        topics: dict[str, dict] = {}
        added, ids = 0, []
        for c in cards:
            topic = topics.get(c["topic"]) or topics.setdefault(c["topic"], bank.ensure_topic(services, subject["id"], c["topic"]))
            data = {"type": "DESARROLLO", "prompt": c["front"], "modelAnswer": c["back"], "origin": "alumno", "tags": c["tags"]}
            q, existing = bank.add_question(services, subject, topic, data, source_ref=args.source_ref)
            added += not existing
            ids.append(q["id"])
        origins.remember(services, subject["id"], args.source_ref or args.path or "", args.source_title or (Path(args.path).stem if args.path else ""), "table",
                         cards, {normalize_text(c["front"]): ident for c, ident in zip(cards, ids)},
                         type_=fm.type_of_file(args.path) if args.path else "", columns={k: v for k, v in asked.items() if v})
    return {**summary, "saved": True, "subject": {"id": subject["id"], "name": subject["name"], "created": created}, "added": added,
            "existing": len(ids) - added, "ids": ids, "uri": f"hoard://hypatia/subject/{subject['id']}"}


def deliverable_add(services: Any, args: DeliverableAddArgs) -> dict:
    subject = services.resolve_subject(args.subject)
    due = args.due_date.isoformat()
    for d in services.store.list("deliverable", subject["id"]):
        if normalize_text(d.get("name") or "") == normalize_text(args.name) and d.get("dueDate") == due:
            return {"deliverable": d, "existing": True, "uri": f"hoard://hypatia/deliverable/{d['id']}"}
    now = services.now_iso()
    item = {"id": bank.new_id(), "subjectId": subject["id"], "name": args.name.strip(), "type": args.type, "status": "pending", "dueDate": due,
            "continuousPoints": 0, "createdAt": now, "updatedAt": now, **({"dueTime": args.due_time} if args.due_time else {})}
    services.store.put("deliverable", item)
    return {"deliverable": item, "existing": False, "uri": f"hoard://hypatia/deliverable/{item['id']}"}


SYN = "\nSinónimos: "

class OriginsArgs(BaseModel):
    subject: str | None = Field(None, max_length=200, description="Subject name, slug, prefix or id. Omit for all.")
    uri: str | None = Field(None, max_length=500, description="Only the questions that came from this original.")
    look: bool = Field(True, description="false: only list what is known, without reading the originals again.")
    ids: bool = Field(False, description="Also the ids of the questions of each original.")


def study_origins(services: Any, args: OriginsArgs) -> dict:
    subject = services.resolve_subject(args.subject) if args.subject else None
    if args.look and getattr(services, "proposals", None) is not None:
        found = origins.check_all(services, services.proposals, subject and subject["id"], args.uri, ids=args.ids)
    else:
        found = [{"subject": {"id": s["id"], "name": s["name"]}, **origins.public(r, args.ids)} for s in services.store.list("subject")
                 if not subject or s["id"] == subject["id"] for r in origins.of(services, s["id"]) if not args.uri or r["uri"] == args.uri]
    return {"origins": found, "changed": sum(o["state"] == "changed" for o in found)}


FAMILY_STUDY_TOOLS: list[Tool] = [
    Tool("study_origins", "Where questions came from and whether the original changed (read; proposes corrections). Keywords: origen.\nReads each original again (a table or document of another app, a file, a notebook source). What changed there "
         "becomes a proposal over the questions it touches, for the person to keep or discard; no question is edited. States: ok, changed, away (its app is closed), gone."
         + SYN + "preguntas al día, de dónde salió, ha cambiado el temario, actualizar tarjetas.", OriginsArgs, ann(True, False, True), study_origins),
    Tool("subject_create", "Create a subject, or set the exam date and colour of one that exists (write). Keywords: nueva asignatura."
         "\nReturns the existing subject when the name is already there." + SYN + "crear asignatura, nueva materia, fecha de examen.",
         SubjectCreateArgs, ann(False, False, True), subject_create),
    Tool("cards_import", "Turn a table (CSV, TSV or JSON) into review cards of a subject (write). Keywords: importar tarjetas, Anki."
         "\nFinds the question and answer columns by name, or takes the first two. Cards already in the subject are not repeated. "
         "save=false previews." + SYN + "importar tarjetas, vocabulario, lista de palabras, convertir tabla en tarjetas, mazo.",
         CardsImportArgs, ann(False, False, True), cards_import),
    Tool("deliverable_add", "Add a deliverable or an exam with its date to a subject (write). Keywords: entrega, trabajo, plazo."
         + SYN + "añadir entrega, apuntar trabajo, fecha de entrega.", DeliverableAddArgs, ann(False, False, True), deliverable_add),
]
