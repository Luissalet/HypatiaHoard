"""What was studied between two dates, for the Hub's yearbook (``hoard_link/fam_milestones.py``).

Each subject by its reviews month by month, the deliverables that were handed in and the exams made with an exam date. A date of
an exam says that it was that day, not that it was passed: no result is claimed."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Iterator

from .hoard_link import fam_milestones as ms


def milestones(svc: Any, q: ms.Span) -> Iterator[dict[str, Any]]:
    subjects = {s["id"]: s for s in svc.store.list("subject")}
    with svc.db.lock:
        found = svc.db.conn.execute("SELECT r.at, c.subject_id FROM reviews r JOIN records c ON c.kind='question' AND c.id=r.question_id "
                                    "WHERE r.at IS NOT NULL ORDER BY r.at").fetchall()
    dates: dict[str, list[str]] = defaultdict(list)
    for r in found:
        dates[r["subject_id"]].append(r["at"])
    for sid, when in dates.items():
        subject = subjects.get(sid)
        if subject is None:
            continue
        exam = ms.day_of(subject.get("examDate"))
        over = bool(exam and exam < svc.now().date() and (ms.day_of(when[-1]) or exam) <= exam)
        yield ms.thread("subject", sid, subject.get("name"), unit="cards", months=ms.by_month(when), started=when[0], last=when[-1], total=len(when),
                        ended=exam if over else None, state="finished" if over else "open", type="card")
    for sid, subject in subjects.items():
        exam = ms.day_of(subject.get("examDate"))
        if exam and exam < svc.now().date():
            yield ms.milestone("finished", "subject", sid, subject.get("name"), at=exam, rank=4, note=("El día del examen", "The day of the exam"), of=("subject", sid), type="card")
    for d in svc.store.list("deliverable"):
        if d.get("status") in ("done", "submitted") and d.get("updatedAt"):
            yield ms.milestone("finished", "deliverable", d["id"], d.get("name"), at=d["updatedAt"], rank=3, note=subjects.get(d.get("subjectId"), {}).get("name"), type="document")


def install(app: Any) -> None:
    ms.install_fastapi(app, "hypatia", lambda q: milestones(app.state.services, q))
