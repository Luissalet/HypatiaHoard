"""What Hypatia has for the rest of the family: its things, their preview and their exports (``x-family.materials``).

Subjects, notebook sources, studio results, practice exams, teacher exams, evidence reports and deliverables. Listing
reads columns and counters, never the text of the questions, so it stays quick with a large bank.
"""

from __future__ import annotations

import csv
import io
import json
from collections import defaultdict
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any

from . import bank, plan
from .hoard_link import fam_materials as fm
from .hoard_link.ics import build_ics
from .notebook import evidence, studio
from .notebook.schema import row, rows

FILE_FORMATS = {"pdf": "document/pdf", "docx": "document/docx", "epub": "document/epub"}
TYPE_NAMES = {"TEST": "Test", "DESARROLLO": "Desarrollo", "COMPLETAR": "Completar", "PRACTICO": "Práctico"}
STATUS_NAMES = {"pending": "Pendiente", "in_progress": "En progreso", "done": "Hecho", "submitted": "Entregado"}


def _n(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def _short_hash(*parts: Any) -> str:
    return sha256("\0".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:16]


# ---------- things ----------

def _subjects(svc: Any) -> list[dict]:
    with svc.db.lock:
        found = svc.db.conn.execute("SELECT kind, subject_id, content_hash, updated_at FROM records "
                                    "WHERE kind IN ('topic', 'question', 'keyConcept')").fetchall()
        due = dict(svc.db.conn.execute(
            "SELECT subject_id, COUNT(*) FROM records WHERE kind='question' AND substr(json_extract(data, '$.stats.nextReviewAt'), 1, 10) <= ? "
            "GROUP BY subject_id", (svc.today(),)).fetchall())
    counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    marks: dict[str, list[str]] = defaultdict(list)
    latest: dict[str, str] = {}
    for r in found:
        counts[r["subject_id"]][r["kind"]] += 1
        marks[r["subject_id"]].append(f"{r['kind']}:{r['content_hash']}")
        latest[r["subject_id"]] = max(latest.get(r["subject_id"], ""), r["updated_at"] or "")
    out = []
    for s in svc.store.list("subject"):
        parts = [_n(counts[s["id"]]["question"], "pregunta", "preguntas")]
        if due.get(s["id"]):
            parts.append(f"{due[s['id']]} para hoy")
        if s.get("examDate"):
            parts.append(f"examen el {str(s['examDate'])[:10]}")
        out.append(fm.thing("subject", s["id"], s.get("name"), updated=max(latest.get(s["id"], ""), s.get("updatedAt") or ""),
                            created=s.get("createdAt"), revision=_short_hash(s.get("name"), s.get("examDate"), *sorted(marks[s["id"]])),
                            summary=", ".join(parts)))
    return out


def _subject_names(svc: Any) -> dict[str, str]:
    return {s["id"]: s.get("name") or "" for s in svc.store.list("subject")}


def _source_formats(r: dict) -> list[str]:
    file = FILE_FORMATS.get(str(r["kind"] or "").lower())
    return ([file] if file else []) + ["text/markdown", "text/plain"]


def things(svc: Any, q: fm.Query) -> list[dict]:
    names = _subject_names(svc)
    out: list[dict] = []
    if q.wants("subject"):
        out += _subjects(svc)
    if q.wants("document"):
        for r in rows(svc, "SELECT s.id, s.subject_id, s.title, s.filename, s.kind, s.pages, s.sha256, s.added_at, s.indexed_at, s.status, "
                           "(SELECT COUNT(*) FROM chunks c WHERE c.source_id=s.id) AS n FROM sources s ORDER BY COALESCE(s.indexed_at, s.added_at) DESC LIMIT 1000"):
            size = _n(r["pages"], "página", "páginas") if r["pages"] and r["pages"] > 1 else _n(r["n"], "pasaje", "pasajes")
            out.append(fm.thing("document", r["id"], r["title"] or r["filename"], updated=r["indexed_at"] or r["added_at"], created=r["added_at"],
                                revision=(r["sha256"] or "")[:16] or None, summary=f"{names.get(r['subject_id'], '')}, {size}",
                                formats=_source_formats(r)))
    if q.wants("studio"):
        for r in rows(svc, "SELECT id, subject_id, kind, title, status, audio_path, created_at, finished_at FROM studio_items "
                           "WHERE status='done' ORDER BY COALESCE(finished_at, created_at) DESC LIMIT 500"):
            out.append(fm.thing("studio", r["id"], r["title"], updated=r["finished_at"] or r["created_at"], created=r["created_at"],
                                revision=r["finished_at"], summary=f"{studio.KINDS.get(r['kind'], r['kind'])} de {names.get(r['subject_id'], '')}",
                                type="audio" if r["audio_path"] else "text", formats=(["audio/wav"] if r["audio_path"] else []) + ["text/markdown"]))
    if q.wants("citation"):
        for e in evidence.listing(svc)["reports"]:
            out.append(fm.thing("citation", f"evidence:{e['id']}", e["title"], updated=e["createdAt"], created=e["createdAt"],
                                revision=e["id"], summary=f"Informe de {e['subjectName']}"))
    if q.wants("exam"):
        for e in svc.store.list("exam"):
            ids = e.get("questionIds") or []
            out.append(fm.thing("exam", e["id"], e.get("name"), updated=e.get("updatedAt"), created=e.get("createdAt"),
                                revision=_short_hash(e.get("name"), *ids), summary=f"{names.get(e.get('subjectId'), '')}, {_n(len(ids), 'pregunta', 'preguntas')}"))
    if q.wants("teacherExam"):
        for e in _teacher(svc).list("teacherExam"):
            versions = len(e.get("versions") or [])
            out.append(fm.thing("teacherExam", e["id"], e.get("title"), updated=e.get("updatedAt"), created=e.get("createdAt"),
                                summary=f"{names.get(e.get('subjectId'), '')}, {_n(len(e.get('items') or []), 'pregunta', 'preguntas')}, {_n(versions, 'versión', 'versiones')}"))
    if q.wants("deliverable"):
        for d in svc.store.list("deliverable"):
            when = f", {d['dueDate']}" if d.get("dueDate") else ""
            out.append(fm.thing("deliverable", d["id"], d.get("name"), updated=d.get("updatedAt"), created=d.get("createdAt"),
                                summary=f"{names.get(d.get('subjectId'), '')}{when}, {STATUS_NAMES.get(d.get('status'), 'Pendiente').lower()}"))
    return [t for t in out if not q.id or t["id"] == q.id]


def _teacher(svc: Any):
    from .teacher.store import teacher_store

    return teacher_store(svc)


# ---------- texts ----------

def answer_text(q: dict) -> str:
    """The answer of a question in one Markdown text, whatever its type."""
    if q.get("type") == "TEST":
        right = set(q.get("correctOptionIds") or [])
        body = "; ".join(o.get("text") or "" for o in q.get("options") or [] if o.get("id") in right)
    elif q.get("type") == "COMPLETAR":
        body = q.get("clozeText") or ""
        for b in q.get("blanks") or []:
            body = body.replace("{{" + b["id"] + "}}", (b.get("accepted") or [""])[0])
    else:
        body = q.get("modelAnswer") or q.get("numericAnswer") or ""
    extra = q.get("explanation") or ""
    return f"{body}\n\n{extra}".strip() if extra else body


def question_front(q: dict) -> str:
    text = q.get("prompt") or ""
    if q.get("type") == "TEST":
        text += "\n" + "\n".join(f"{o['id']}) {o['text']}" for o in q.get("options") or [])
    elif q.get("type") == "COMPLETAR" and q.get("clozeText"):
        cloze = q["clozeText"]
        for b in q.get("blanks") or []:
            cloze = cloze.replace("{{" + b["id"] + "}}", "_____")
        text += "\n" + cloze
    return text


def _by_topic(svc: Any, subject_id: str) -> list[tuple[dict, list[dict]]]:
    questions: dict[str, list[dict]] = defaultdict(list)
    for q in svc.store.list("question", subject_id):
        questions[q.get("topicId")].append(q)
    return [(t, sorted(questions.get(t["id"], []), key=lambda q: q.get("createdAt") or "")) for t in svc.topics_of(subject_id)]


def subject_markdown(svc: Any, subject: dict) -> str:
    out = [f"# {subject.get('name')}"]
    concepts = svc.store.list("keyConcept", subject["id"])
    for topic, items in _by_topic(svc, subject["id"]):
        out.append(f"## {topic.get('title')}")
        out += [f"**{c['title']}**. {c['content']}" for c in concepts if c.get("topicId") == topic["id"]]
        for q in items:
            out.append(f"### {question_front(q)}\n\n{answer_text(q)}")
    loose = [c for c in concepts if not c.get("topicId")]
    if loose:
        out.append("## Conceptos clave")
        out += [f"**{c['title']}**. {c['content']}" for c in loose]
    return "\n\n".join(out) + "\n"


def cards_csv(cards: list[dict]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["front", "back", "topic", "tags"])
    writer.writerows([c["front"], c["back"], c["topic"], " ".join(c["tags"])] for c in cards)
    return buffer.getvalue()


def _cards(svc: Any, questions: list[dict]) -> list[dict]:
    titles = bank.topic_titles(svc)
    return [{"front": question_front(q), "back": answer_text(q), "topic": titles.get(q.get("topicId")) or "", "tags": q.get("tags") or [],
             "type": q.get("type"), "uri": f"hoard://hypatia/question/{q['id']}"} for q in questions]


def source_markdown(svc: Any, source_id: str) -> str | None:
    src = row(svc, "SELECT title, filename, path, kind FROM sources WHERE id=?", (source_id,))
    if not src:
        return None
    if str(src["kind"]).lower() in ("md", "markdown", "txt", "text"):
        try:
            return Path(src["path"]).read_text(encoding="utf-8", errors="replace")
        except OSError:
            pass
    out, heading, page = [f"# {src['title'] or src['filename']}"], None, None
    for c in rows(svc, "SELECT page, heading, text FROM chunks WHERE source_id=? ORDER BY ord", (source_id,)):
        if c["heading"] and c["heading"] != heading:
            heading = c["heading"]
            out.append(f"## {heading}")
        elif c["page"] and c["page"] != page and not c["heading"]:
            out.append(f"## Página {c['page']}")
        page = c["page"]
        out.append(c["text"])
    return "\n\n".join(out) + "\n"


def _questions(svc: Any, ids: list[str]) -> list[dict]:
    return [q for q in (svc.store.get("question", i) for i in ids) if q]


def _exam_markdown(title: str, questions: list[dict], answers: bool) -> str:
    out = [f"# {title}"]
    for n, q in enumerate(questions, 1):
        out.append(f"{n}. {question_front(q)}")
    if answers:
        out.append("## Respuestas")
        out += [f"{n}. {answer_text(q)}" for n, q in enumerate(questions, 1)]
    return "\n\n".join(out) + "\n"


def subject_calendar(svc: Any, subject: dict) -> str:
    """The exam, the pending deliverables and the days of the study plan of one subject, as iCalendar."""
    today = svc.now().date()
    events = []

    def add(ident: str, title: str, start: str, all_day: bool = True) -> None:
        events.append({"uid": f"hypatia-{_short_hash(ident)}@local.hypatia", "title": title, "start": start, "all_day": all_day,
                       "categories": ["Estudio"], "transp": "TRANSPARENT"})

    name = subject.get("name") or "Asignatura"
    if subject.get("examDate"):
        add(f"exam:{subject['id']}", f"Examen: {name}", str(subject["examDate"])[:10])
    for d in svc.store.list("deliverable", subject["id"]):
        if d.get("dueDate") and d.get("status") not in ("done", "submitted"):
            clock = d.get("dueTime")
            add(f"deliverable:{d['id']}", f"Entrega: {d.get('name')}", f"{d['dueDate']}T{clock}:00" if clock else d["dueDate"], not clock)
    prefix = f"hypatia:plan:{subject['id']}"
    for item in plan.agenda_items(svc, today, today + timedelta(days=366)):
        if str(item["id"]).startswith(prefix) and item.get("kind") != "exam":
            add(item["id"], item["title"], str(item["start"])[:10])
    return build_ics(events, name=f"{name} · estudio", prodid="-//Hypatia's Hoard//Study calendar//ES", now=svc.now())


# ---------- preview ----------

def _percent(q: list[dict]) -> str:
    seen = sum((x.get("stats") or {}).get("seen") or 0 for x in q)
    good = sum((x.get("stats") or {}).get("correct") or 0 for x in q)
    return f"{round(100 * good / seen)} %" if seen else ""


def _fact(es: str, en: str, value: Any) -> dict:
    return {"label": {"es": es, "en": en}, "value": str(value)}


def preview(svc: Any, ref: fm.Ref) -> list[dict] | None:
    if ref.kind == "subject":
        subject = svc.store.get("subject", ref.id)
        if not subject:
            return None
        today, groups = svc.today(), _by_topic(svc, ref.id)
        due = [sum(1 for q in qs if ((q.get("stats") or {}).get("nextReviewAt") or "9")[:10] <= today) for _, qs in groups]
        facts = [_fact("Preguntas", "Questions", sum(len(qs) for _, qs in groups)), _fact("Para hoy", "Due today", sum(due))]
        if subject.get("examDate"):
            facts.insert(0, _fact("Examen", "Exam", str(subject["examDate"])[:10]))
        return [fm.table(["Tema", "Preguntas", "Acierto", "Para hoy"],
                         [[t.get("title"), len(qs), _percent(qs), n or ""] for (t, qs), n in zip(groups, due)]), fm.facts(facts)]
    if ref.kind == "document":
        src = row(svc, "SELECT path, kind, pages FROM sources WHERE id=?", (ref.id,))
        if not src:
            return None
        blocks = [fm.document(src["path"], pages=src["pages"])] if str(src["kind"]).lower() == "pdf" and Path(src["path"]).is_file() else []
        return blocks + [fm.text(source_markdown(svc, ref.id), format="markdown")]
    if ref.kind == "studio":
        item = studio.get_item(svc, ref.id)
        if not item:
            return None
        audio = studio.audio_path(svc, ref.id)
        return ([fm.audio(audio)] if audio else []) + [fm.text(_studio_text(item), format="markdown")]
    if ref.kind == "citation":
        report = _report(svc, ref.id)
        if not report:
            return None
        quotes = [f"> {p['text']}\n>\n> {p['title']}" + (f"\n\n{p['note']}" if p.get("note") else "") for p in _passages(report)]
        return [fm.text("\n\n".join([f"**{report['claim']}**", *quotes, *(f"- {q}" for q in report.get("questions") or [])]), format="markdown")]
    if ref.kind == "exam":
        exam = svc.store.get("exam", ref.id)
        return exam and [fm.text(_exam_markdown(exam.get("name") or "", _questions(svc, exam.get("questionIds") or []), False), format="markdown")]
    if ref.kind == "question":
        question = svc.store.get("question", ref.id)
        return question and [fm.text(f"**{question_front(question)}**\n\n{answer_text(question)}", format="markdown")]
    if ref.kind == "concept":
        concept = svc.store.get("keyConcept", ref.id)
        return concept and [fm.text(f"**{concept.get('title') or ''}**\n\n{concept.get('content') or ''}", format="markdown")]
    if ref.kind == "teacherExam":
        exam = _teacher(svc).get("teacherExam", ref.id)
        return exam and [fm.text(_exam_markdown(exam.get("title") or "", _questions(svc, [i["questionId"] for i in exam.get("items") or []]), False), format="markdown")]
    if ref.kind == "deliverable":
        d = svc.store.get("deliverable", ref.id)
        if not d:
            return None
        facts = [_fact("Asignatura", "Subject", (svc.store.get("subject", d.get("subjectId")) or {}).get("name") or ""),
                 _fact("Estado", "Status", STATUS_NAMES.get(d.get("status"), "Pendiente"))]
        if d.get("dueDate"):
            facts.insert(0, _fact("Fecha", "Due", f"{d['dueDate']} {d.get('dueTime') or ''}".strip()))
        if d.get("grade") is not None:
            facts.append(_fact("Nota", "Grade", d["grade"]))
        return [fm.facts(facts)]
    return None


def _report(svc: Any, ident: str) -> dict | None:
    if not ident.startswith("evidence:"):
        return None
    try:
        return evidence.get(svc, ident.split(":")[1])
    except LookupError:
        return None


def _passages(report: dict) -> list[dict]:
    return [{"uri": p.get("uri") or "", "title": p.get("title") or report["title"], "text": p.get("text") or p.get("excerpt") or p.get("snippet") or "",
             "note": p.get("note") or "", **({"locator": f"page:{p['page']}"} if p.get("page") else {})} for p in report.get("passages") or []]


def _mindmap(node: Any, depth: int = 0) -> str:
    if not isinstance(node, dict):
        return ""
    label = node.get("title") or node.get("label") or node.get("name") or ""
    line = f"{'  ' * depth}- {label}\n" if label else ""
    return line + "".join(_mindmap(c, depth + 1) for c in node.get("children") or [])


def _studio_text(item: dict) -> str:
    if item.get("content"):
        return item["content"]
    data = item.get("data")
    if isinstance(data, list):
        return "\n\n".join(f"**{x.get('q') or x.get('term') or x.get('speaker') or x.get('date') or ''}**\n\n{x.get('a') or x.get('definition') or x.get('text') or x.get('event') or ''}"
                           for x in data if isinstance(x, dict))
    return _mindmap((data or {}).get("root") or data) if isinstance(data, dict) else ""


# ---------- material ----------

def material(svc: Any, ref: fm.Ref, type_: str) -> dict | None:
    kind, fmt = type_.split("/")
    if ref.kind == "subject":
        subject = svc.store.get("subject", ref.id)
        if not subject:
            return None
        if kind == "card":
            cards = _cards(svc, [q for _, qs in _by_topic(svc, ref.id) for q in qs])
            return fm.content(cards_csv(cards)) if fmt == "csv" else fm.data({"subject": subject.get("name"), "cards": cards})
        return fm.content(subject_calendar(svc, subject) if kind == "deadline" else subject_markdown(svc, subject))
    if ref.kind == "document":
        src = row(svc, "SELECT path, title, filename FROM sources WHERE id=?", (ref.id,))
        if not src:
            return None
        return fm.file(src["path"], title=src["title"] or src["filename"]) if kind == "document" else fm.content(source_markdown(svc, ref.id))
    if ref.kind == "studio":
        item = studio.get_item(svc, ref.id)
        if not item:
            return None
        return fm.file(studio.audio_path(svc, ref.id)) if kind == "audio" else fm.content(_studio_text(item))
    if ref.kind == "citation":
        report = _report(svc, ref.id)
        if not report:
            return None
        if kind == "quote":
            uri = report["reportRef"]["uri"]
            text = "\n\n".join([report["claim"], *(f"«{p['text']}» ({p['title']})" for p in _passages(report))])
            return fm.data({"uri": uri, "title": report["title"], "text": text, "claim": report["claim"], "passages": _passages(report)})
        return fm.content(evidence.markdown_export(svc, evidence.EvidenceMarkdownArgs(id=report["id"]))["markdown"])
    if ref.kind == "exam":
        exam = svc.store.get("exam", ref.id)
        if not exam:
            return None
        questions = _questions(svc, exam.get("questionIds") or [])
        return fm.content(cards_csv(_cards(svc, questions)) if kind == "card" else _exam_markdown(exam.get("name") or "", questions, True))
    if ref.kind == "teacherExam":
        from .teacher.tools import ExportPdfArgs, run_export_pdf

        if not _teacher(svc).get("teacherExam", ref.id):
            return None
        return fm.file(run_export_pdf(svc, ExportPdfArgs(exam=ref.id))["path"])
    if ref.kind == "deliverable":
        d = svc.store.get("deliverable", ref.id)
        if not d:
            return None
        name = (svc.store.get("subject", d.get("subjectId")) or {}).get("name") or ""
        when = d.get("dueDate") or ""
        start = f"{when}T{d['dueTime']}:00" if when and d.get("dueTime") else when
        if fmt == "ics":
            events = [{"uid": f"hypatia-{_short_hash(d['id'])}@local.hypatia", "title": f"Entrega: {d.get('name')} · {name}", "start": start,
                       "all_day": not d.get("dueTime"), "categories": ["Estudio"], "transp": "TRANSPARENT"}] if when else []
            return fm.content(build_ics(events, name="Hypatia", prodid="-//Hypatia's Hoard//Study calendar//ES", now=svc.now()))
        return fm.data({"title": d.get("name"), "date": when, "time": d.get("dueTime"), "detail": name, "status": d.get("status"), "uri": ref.uri})
    return None


def install(app: Any) -> None:
    def bound(fn):
        return lambda *args: fn(app.state.services, *args)

    fm.install_fastapi(app, "hypatia", things=bound(things), preview=bound(preview), material=bound(material))
