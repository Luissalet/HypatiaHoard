"""Notebook tools for the assistant (Faustus / MCP). Each degrades without a model."""

from __future__ import annotations

import time
from typing import Any, Literal, Optional
from urllib.parse import quote

from pydantic import BaseModel, Field

from .. import bank, study
from ..hoard_link import waiting
from ..tooling import Tool, ann
from . import ask as ask_mod
from . import bookmarks, evidence, evidence_status, family_library, locate, proof_status, retrieval, sources, studio, tutor, worker
from .llm import NoModel
from .schema import rows

StudioKind = Literal["study_guide", "briefing", "faq", "glossary", "timeline", "mindmap", "podcast"]

SUBJECT_DESC = "Subject (asignatura) id, name or slug."
TOPIC_DESC = "Optional topic (tema): id, title, or number like '3' / 'tema 3'."


class PracticeSelectionArgs(BaseModel):
    question_ids: list[str] = Field(..., description="Question ids in the order to practise.")


class PracticeSetSaveArgs(PracticeSelectionArgs):
    name: str


class PracticeSetRef(BaseModel):
    id: str


class PracticeSetListArgs(BaseModel):
    pass


class NotebookSourcesArgs(BaseModel):
    subject: str = Field(..., min_length=1, max_length=200, description=SUBJECT_DESC)


class SourceAddArgs(BaseModel):
    subject: str = Field(..., min_length=1, max_length=200, description=SUBJECT_DESC)
    path: str = Field(..., min_length=1, max_length=2000,
                      description="Local file or folder (PDF, MD, TXT, DOCX), read in place; folders recursively.")
    wait_s: int = Field(20, ge=0, le=150, description="Seconds to wait for indexing to finish (0 = return at once).")


class NotebookSearchArgs(BaseModel):
    subject: Optional[str] = Field(None, min_length=1, max_length=200,
                                   description=SUBJECT_DESC + " Omit to search the whole library.")
    query: str = Field(..., min_length=1, max_length=2000)
    topic: Optional[str] = Field(None, max_length=200, description=TOPIC_DESC)
    source_ids: Optional[list[str]] = Field(None, max_length=50)
    k: int = Field(8, ge=1, le=20, description="How many passages.")


class PassageArgs(BaseModel):
    source_id: str = Field(..., min_length=1, max_length=200)
    chunk_id: int = Field(..., gt=0)


class CitationTargetArgs(BaseModel):
    source_id: str
    page: int | None = None
    excerpt: str | None = None


class PassageCardArgs(PassageArgs):
    prompt: str = Field(..., min_length=1, max_length=2000)
    answer: Optional[str] = Field(None, max_length=8000, description="Defaults to the selected passage text.")


class BookmarkSaveArgs(PassageArgs):
    note: Optional[str] = Field(None, max_length=2000)


class BookmarkListArgs(BaseModel):
    subject: Optional[str] = Field(None, description=SUBJECT_DESC)


class BookmarkRemoveArgs(BaseModel):
    id: str


class BookmarkArchiveArgs(BaseModel):
    title: str
    bookmark_ids: list[str]


class BookmarkSourceArgs(BookmarkArchiveArgs):
    subject: str = Field(..., description=SUBJECT_DESC)


class FamilySearchArgs(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    limit: int = Field(8, ge=1, le=20)


class FamilyExcerptArgs(BaseModel):
    subject: str = Field(..., description=SUBJECT_DESC)
    uri: str
    title: str
    excerpt: str
    locator: Optional[str] = None


class FamilyDocumentArgs(BaseModel):
    subject: str = Field(..., description=SUBJECT_DESC)
    uri: str


class NotebookAskArgs(BaseModel):
    subject: str = Field(..., min_length=1, max_length=200, description=SUBJECT_DESC)
    question: str = Field(..., min_length=1, max_length=4000)
    topic: Optional[str] = Field(None, max_length=200, description=TOPIC_DESC)
    source_ids: Optional[list[str]] = Field(None, max_length=50)
    chat_id: Optional[str] = Field(None, max_length=100, description="Continue an existing notebook chat.")


class StudioGenerateArgs(BaseModel):
    subject: Optional[str] = Field(None, min_length=1, max_length=200, description="Subject name, slug, prefix or id. Omit it with source_ids to use the subject of those sources.")
    kind: StudioKind = Field(..., description="study_guide, briefing, faq, glossary, timeline, mindmap or podcast.")
    topic: Optional[str] = Field(None, max_length=200, description=TOPIC_DESC)
    source_ids: Optional[list[str]] = Field(None, max_length=50)
    instructions: Optional[str] = Field(None, max_length=2000, description="Extra guidance (focus, level, length).")
    add_as_source: bool = Field(False, description="Also add the result as a notebook source when done.")
    wait_s: int = Field(30, ge=0, le=150, description="Seconds to wait for the job (0 = return the job id at once).")


class StudioGetArgs(BaseModel):
    id: str = Field(..., min_length=1, max_length=100)


class StudioListArgs(BaseModel):
    subject: str = Field(..., min_length=1, max_length=200, description=SUBJECT_DESC)
    kind: Optional[StudioKind] = None


class TutorTurnArgs(BaseModel):
    subject: str = Field(..., min_length=1, max_length=200, description=SUBJECT_DESC)
    message: str = Field(..., min_length=1, max_length=4000, description="The student's message or answer.")
    topic: Optional[str] = Field(None, max_length=200, description=TOPIC_DESC)
    chat_id: Optional[str] = Field(None, max_length=100, description="Tutor chat to continue (from the last turn).")


# ---------------------------------------------------------------- runners

def run_practice_sets(services: Any, args: PracticeSetListArgs) -> dict[str, Any]:
    return {"sets": study.list_practice_sets(services)}


def run_practice_set_save(services: Any, args: PracticeSetSaveArgs) -> dict[str, Any]:
    return {"set": study.save_practice_set(services, args.name, args.question_ids)}


def run_practice_set_remove(services: Any, args: PracticeSetRef) -> dict[str, Any]:
    return {"removed": study.remove_practice_set(services, args.id)}


def run_practice_selection(services: Any, args: PracticeSelectionArgs) -> dict[str, Any]:
    return study.start_selection(services, args.question_ids)


def run_notebook_sources(services: Any, args: NotebookSourcesArgs) -> dict[str, Any]:
    subject = services.resolve_subject(args.subject)
    items = sources.list_sources(services, subject["id"])
    return {"subject": {"id": subject["id"], "name": subject.get("name")}, "sources": items,
            "indexed": sum(1 for s in items if s["status"] == "indexed"),
            "pending": sum(1 for s in items if s["status"] == "pending")}


def _wait_sources(services: Any, ids: list[str], wait_s: float) -> None:
    deadline = time.monotonic() + waiting.clamp_wait(wait_s)
    while ids and time.monotonic() < deadline:
        found = rows(services, f"SELECT status FROM sources WHERE id IN ({','.join('?' * len(ids))})", ids)
        if all(r["status"] != "pending" for r in found):
            return
        time.sleep(0.25)


def run_source_add(services: Any, args: SourceAddArgs) -> dict[str, Any]:
    subject = services.resolve_subject(args.subject)
    try:
        result = sources.add_paths(services, subject["id"], args.path)
    except sources.SourceError as exc:
        return {"sources": [], "errors": [{"path": args.path, "error": str(exc)}]}
    ids = [s["id"] for s in result["sources"]]
    pending = [s["id"] for s in result["sources"] if s["status"] == "pending"]
    worker.submit_index(services, pending)
    if args.wait_s and pending:
        _wait_sources(services, pending, args.wait_s)
    listed = {s["id"]: s for s in sources.list_sources(services, subject["id"])}
    result["sources"] = [listed.get(i, {"id": i}) for i in ids]
    if any(s.get("status") == "pending" for s in result["sources"]):
        result["note"] = "Indexando en segundo plano; consulta notebook_sources en un momento."
    return result


def run_notebook_search(services: Any, args: NotebookSearchArgs) -> dict[str, Any]:
    if args.subject is None:
        if args.topic or args.source_ids:
            raise ValueError("Provide a subject to filter by topic or source.")
        return retrieval.search_library(services, args.query, k=args.k)
    subject = services.resolve_subject(args.subject)
    found = retrieval.search(services, subject["id"], args.query, topic=args.topic, source_ids=args.source_ids, k=args.k)
    out: dict[str, Any] = {"passages": [retrieval.addressed_passage(p) for p in found["passages"]]}
    if found["note"]:
        out["note"] = found["note"]
    if found.get("wordsOnly"):
        out["words_only"] = found["wordsOnly"]
    return out


def run_passage_card(services: Any, args: PassageCardArgs) -> dict[str, Any]:
    prompt = args.prompt.strip()
    if not prompt:
        raise ValueError("A question needs a prompt.")
    with services.db.tx():
        located = locate.locate(services, "source", args.source_id, chunk=args.chunk_id)
        passage = located["passage"]
        if passage is None:
            raise LookupError("Passage not found in this source.")
        subject = services.resolve_subject(located["subjectId"])
        topic = bank.ensure_topic(services, subject["id"], None)
        source_ref = retrieval.passage_address(args.source_id, passage["ord"], args.chunk_id, passage["page"])
        source_url = f"/#/open/source/{quote(args.source_id, safe='')}?chunk={args.chunk_id}"
        source_label = located["title"].replace("[", "\\[").replace("]", "\\]")
        question, existing = bank.add_question(
            services, subject, topic, {
                "type": "DESARROLLO",
                "prompt": prompt,
                "modelAnswer": (args.answer or "").strip() or passage["text"],
                "explanation": f"[{source_label}]({source_url})",
            }, origin="alumno", source_ref=source_ref,
        )
    return {"questionId": question["id"], "sourceRef": question["sourceRef"], "existing": existing}


def run_bookmark_save(services: Any, args: BookmarkSaveArgs) -> dict[str, Any]:
    return {"bookmark": bookmarks.save(services, args.source_id, args.chunk_id, args.note)}


def run_bookmark_list(services: Any, args: BookmarkListArgs) -> dict[str, Any]:
    subject_id = services.resolve_subject(args.subject)["id"] if args.subject else None
    return {"bookmarks": bookmarks.list_saved(services, subject_id)}


def run_bookmark_source(services: Any, args: BookmarkSourceArgs) -> dict[str, Any]:
    return bookmarks.compile_source(services, **args.model_dump())


def run_bookmark_remove(services: Any, args: BookmarkRemoveArgs) -> dict[str, Any]:
    return {"removed": bookmarks.remove(services, args.id)}


def run_citation_target(services: Any, args: CitationTargetArgs) -> dict[str, Any]:
    return retrieval.citation_target(services, **args.model_dump())


def run_passage_related(services: Any, args: PassageArgs) -> dict[str, Any]:
    return family_library.related_passage(services, args.source_id, args.chunk_id)


def run_bookmark_archive(services: Any, args: BookmarkArchiveArgs) -> dict[str, Any]:
    return family_library.archive_bookmarks(services, **args.model_dump())


def run_family_search(services: Any, args: FamilySearchArgs) -> dict[str, Any]:
    return family_library.search(args.query, args.limit)


def run_family_document(services: Any, args: FamilyDocumentArgs) -> dict[str, Any]:
    return family_library.add_document(services, **args.model_dump())


def run_family_excerpt(services: Any, args: FamilyExcerptArgs) -> dict[str, Any]:
    return family_library.add_excerpt(services, **args.model_dump())


def run_archive_studio(services: Any, args: StudioGetArgs) -> dict[str, Any]:
    return family_library.archive_studio(services, args.id)


def run_publish_studio(services: Any, args: StudioGetArgs) -> dict[str, Any]:
    return family_library.publish_studio(services, args.id)


def run_notebook_ask(services: Any, args: NotebookAskArgs) -> dict[str, Any]:
    return ask_mod.ask(services, args.subject, args.question, topic=args.topic, source_ids=args.source_ids,
                       chat_id=args.chat_id)


def run_studio_generate(services: Any, args: StudioGenerateArgs) -> dict[str, Any]:
    if not args.subject and not args.source_ids:
        raise ValueError("Indica la asignatura o las fuentes.")
    res = studio.create(services, args.subject or sources.subject_of_sources(services, args.source_ids or []), args.kind, topic=args.topic, source_ids=args.source_ids,
                        instructions=args.instructions, add_as_source=args.add_as_source)
    item = res.get("item")
    if not item:
        return res
    if args.wait_s:
        item = studio.wait(services, item["id"], args.wait_s) or item
    out: dict[str, Any] = {"item": item}
    if item["status"] in ("queued", "running"):
        out["note"] = f"Sigue generándose; consulta studio_get con id {item['id']}."
    return out


def run_studio_get(services: Any, args: StudioGetArgs) -> dict[str, Any]:
    item = studio.get_item(services, args.id)
    if not item:
        raise LookupError(f"No existe el elemento de estudio {args.id}")
    return {"item": item}


def run_studio_to_questions(services: Any, args: StudioGetArgs) -> dict[str, Any]:
    """Promote one completed FAQ using the same conversion as the app."""
    return {"itemId": args.id, **studio.to_questions(services, args.id)}


def run_studio_list(services: Any, args: StudioListArgs) -> dict[str, Any]:
    subject = services.resolve_subject(args.subject)
    return {"items": studio.list_items(services, subject["id"], args.kind)}


def run_tutor_turn(services: Any, args: TutorTurnArgs) -> dict[str, Any]:
    try:
        return tutor.turn(services, args.subject, args.message, topic=args.topic, chat_id=args.chat_id)
    except NoModel as exc:  # pragma: no cover - turn() already degrades
        return {"reply": None, "note": exc.note()}


NOTEBOOK_TOOLS: list[Tool] = [
    Tool(
        "study_evidence_markdown",
        "Export an annotated evidence report as Markdown with exact passage and original source links.\n"
        "Sinónimos: descargar informe en Markdown, exportar evidencias, export evidence report.",
        evidence.EvidenceMarkdownArgs, ann(True), evidence.markdown_export,
    ),
    Tool(
        "study_evidence_compare",
        "Compare two evidence report revisions, including changed text and exact citation references.\n"
        "Sinónimos: comparar revisiones de evidencias, cambios del informe, compare evidence revisions.",
        evidence.EvidenceCompareArgs, ann(True), evidence.compare,
    ),
    Tool(
        "study_evidence_history",
        "Find the original and linked revisions of an evidence report, including different branches.\n"
        "Sinónimos: historial de revisiones, versiones del informe, evidence revision history.",
        evidence.EvidenceGetArgs, ann(True), evidence.history,
    ),
    Tool(
        "study_evidence_revise",
        "Save a linked report revision with updated text, saved passages or selected citations from other reports.\n"
        "Sinónimos: revisar informe de evidencias, nueva versión de informe, revise evidence report.",
        evidence.EvidenceRevisionArgs, ann(False, False, True), evidence.revise,
    ),
    Tool(
        "study_evidence_check",
        "Compare each passage cited by an evidence report with its source as it is now.\n"
        "An edited file is read again first. States: current, kept (the document changed, the quote did not), changed (with the "
        "text it has now), missing, unavailable or unsupported. The report is not altered; the answer is kept with it.\n"
        "Sinónimos: comprobar citas, fuente corregida, citas desfasadas, vigencia de las pruebas, check cited passages, outdated citations.",
        evidence.EvidenceGetArgs, ann(False, False, True), evidence_status.check,
    ),
    Tool(
        "study_evidence_refresh",
        "Save a linked revision of an evidence report whose citations carry the text their sources have now.\n"
        "The earlier revision keeps what it quoted; notes, questions and review cards are carried over.\n"
        "Sinónimos: actualizar citas, poner al día el informe, refresh citations, update outdated passages.",
        evidence_status.EvidenceRefreshArgs, ann(False, False, True), evidence_status.refresh,
    ),
    Tool(
        "family_reference_status",
        "Say whether Hypatia passages quoted by another app still match their source.\n"
        "Takes quotes [{source: {uri, revision, locator}, excerpt}] and answers in the same order.\n"
        "Sinónimos: vigencia de una cita, reference status.",
        evidence_status.ReferenceStatusArgs, ann(True), evidence_status.reference_status,
    ),
    Tool(
        "study_evidence_related",
        "Find family material related to an evidence report in its project scope.\n"
        "Sinónimos: material relacionado con evidencias, buscar pruebas, related evidence.",
        evidence.EvidenceGetArgs, ann(True), evidence.related,
    ),
    Tool(
        "study_evidence_archive",
        "Archive an exact evidence report revision as a family document with links back.\n"
        "Sinónimos: archivar informe de evidencias, guardar revisión en el archivo, archive evidence.",
        evidence.EvidenceGetArgs, ann(False, False, True), evidence.archive,
    ),
    Tool(
        "study_evidence_publish",
        "Publish an evidence report with its exact address and source citations to family memory.\n"
        "Sinónimos: publicar informe en memoria central, compartir evidencias, publish evidence.",
        evidence.EvidenceGetArgs, ann(False, False, True), evidence.publish,
    ),
    Tool(
        "study_evidence_start_review",
        "Start an ordinary practice session with the saved cards of an evidence report in question order.\n"
        "Sinónimos: practicar informe de evidencias, repasar tarjetas del informe, practice evidence report.",
        evidence.EvidenceGetArgs, ann(False, False, False), evidence.start_review,
    ),
    Tool(
        "study_evidence_review_card",
        "Save a pending evidence question as a study card with a reference answer and a link back.\n"
        "Sinónimos: practicar preguntas del informe, tarjeta de evidencia, evidence review card.",
        evidence.EvidenceReviewArgs, ann(False, False, True), evidence.add_review_card,
    ),
    Tool(
        "study_evidence_send",
        "Send all or selected citations from a report to a discovery, case hypothesis or editable draft.\n"
        "Sinónimos: enviar evidencias, transferir informe con citas, send evidence report.",
        evidence.EvidenceSendArgs, ann(False, False, True), evidence.send,
    ),
    Tool(
        "study_evidence_send_status",
        "Check the destination receipt for an evidence report and keep the result.\n"
        "Sinónimos: estado de envío de evidencias, recuperar destino, check evidence handoff.",
        evidence.EvidenceSendStatusArgs, ann(False, False, True), evidence.send_status,
    ),
    Tool(
        "study_import_passages",
        "Add evidence quotes to a subject notebook or an existing report and return its confirmed reference.\n"
        "Sinónimos: recibir citas del exterior, importar pasajes de familia, import evidence quotes.",
        evidence.EvidenceImportArgs, ann(False, False, True), evidence.import_passages,
    ),
    Tool(
        "family_delivery_get",
        "Read the receipt for an evidence delivery received by this app.\n"
        "Sinónimos: recibo de una entrega, consultar envío de citas, evidence delivery receipt.",
        evidence.DeliveryGetArgs, ann(True), evidence.delivery_get,
    ),
    Tool(
        "study_evidence_create",
        "Create a report with a claim, questions, saved passages and selected citations from other reports.\n"
        "Sinónimos: cuaderno de evidencias, informe con pasajes y notas, evidence report.",
        evidence.EvidenceCreateArgs, ann(False, False, True), evidence.create,
    ),
    Tool(
        "study_evidence_list",
        "Find evidence reports by title or subject and optionally keep only the latest revision of each branch.\n"
        "Sinónimos: listar evidencias, informes de evidencias, list evidence reports.",
        evidence.EvidenceListArgs, ann(True), lambda services, args: evidence.listing(services, args.q, args.subject, args.latest_only),
    ),
    Tool(
        "study_evidence_get",
        "Read an evidence report with its open questions and exact source references.\n"
        "Sinónimos: abrir informe de evidencias, ver pasajes citados, get evidence report.",
        evidence.EvidenceGetArgs, ann(True), lambda services, args: evidence.get(services, args.id),
    ),
    Tool(
        "study_evidence_proof_status",
        "Where a report's result stands: published manuscript, formalization available, local check run.\n"
        "Three separate facts and the level they support; a formal file never counts as proof, and a run that compiles is tied "
        "to the statement only through the named declaration.\n"
        "Sinónimos: estado de la demostración, resultado comprobado, formalización, Lean, proof status.",
        proof_status.ProofGetArgs, ann(True), proof_status.get,
    ),
    Tool(
        "study_evidence_proof_record",
        "Record a report's statement, manuscript version and link, and its formal artifact.\n"
        "The artifact: link, local path, declaration that states the result, declared coverage. An earlier local run is kept "
        "and goes stale when any of these, the statement or the files change.\n"
        "Sinónimos: registrar enunciado, versión del manuscrito, enlazar formalización, record proof artifact.",
        proof_status.ProofRecordArgs, ann(False, False, True), proof_status.record,
    ),
    Tool(
        "study_evidence_identity",
        "Check the saved statement as a polynomial identity in x over Q. Does not verify the linked formal proof.\n"
        "Sinónimos: comprobar identidad de un manuscrito, verificar igualdad polinómica, check evidence identity.",
        proof_status.ProofGetArgs, ann(False), proof_status.check_polynomial,
    ),
    Tool(
        "study_evidence_proof_check",
        "Run this machine's proof checker (lake or lean) on the recorded formalization.\n"
        "Keeps what happened: passed, failed or not run, holes (sorry/admit), extra axioms, whether the named declaration "
        "is in the files, tool version and digests.\n"
        "Sinónimos: comprobar demostración, compilar Lean, verificar formalización, check proof locally.",
        proof_status.ProofCheckArgs, ann(False, False, False), proof_status.check,
    ),
    Tool(
        "notebook_practice_sets",
        "List named sets of questions available for practice.\n"
        "Sinónimos: listas de práctica, selecciones guardadas, saved practice sets.",
        PracticeSetListArgs, ann(True), run_practice_sets,
    ),
    Tool(
        "notebook_practice_set_save",
        "Save a named set of questions in the order they will be practised.\n"
        "Sinónimos: guardar lista de práctica, guardar selección, save practice set.",
        PracticeSetSaveArgs, ann(False, False, True), run_practice_set_save,
    ),
    Tool(
        "notebook_practice_set_remove",
        "Remove a saved practice set while keeping its questions and past sessions.\n"
        "Sinónimos: eliminar lista de práctica, quitar selección guardada, remove practice set.",
        PracticeSetRef, ann(False, True, True), run_practice_set_remove,
    ),
    Tool(
        "notebook_practice_selection",
        "Start an ordinary practice session from specific questions across subjects.\n"
        "Pass question ids in study order. Returns a saved session, without the answers to the questions.\n"
        "Sinónimos: practicar selección, repasar preguntas elegidas, practise selected questions.",
        PracticeSelectionArgs, ann(False, False, False), run_practice_selection,
    ),
    Tool(
        "notebook_sources",
        "List a subject's notebook sources and index status (fuentes del cuaderno, PDFs, apuntes indexados).\n"
        "Lists the documents the notebook reads for a subject (repo resources, uploads, added paths, saved studio "
        "items) with status pending/indexed/error, pages and chunk counts.\n"
        "Sinónimos: fuentes, documentos, apuntes, temas en PDF, qué material hay, cuaderno, sources.",
        NotebookSourcesArgs, ann(True), run_notebook_sources,
    ),
    Tool(
        "source_add",
        "Add a local file or folder as notebook source (write; añadir fuente, PDF, apuntes, DOCX al cuaderno).\n"
        "Registers PDF/MD/TXT/DOCX files (a folder is scanned recursively) as sources of a subject; they are read "
        "in place (never copied) and indexed in the background; `wait_s` waits for indexing. Idempotent by content.\n"
        "Sinónimos: añadir fuente, subir apuntes, indexar PDF, importar documento, add source, cargar material.",
        SourceAddArgs, ann(False, False, True), run_source_add,
    ),
    Tool(
        "notebook_search",
        "Search a subject or the whole notebook library for cited passages (buscar en apuntes con citas).\n"
        "Omit subject to search across assignments: each match has its subject and a family address. "
        "With a subject, returns passage text and can filter by topic or source. Prefer it when you can "
        "compose the answer yourself; cite with [n] and never invent sources.\n"
        "Sinónimos: buscar en el temario, buscar en los PDF, dónde dice, pasajes, fragmentos, search notes.",
        NotebookSearchArgs, ann(True), run_notebook_search,
    ),
    Tool(
        "notebook_passage_card",
        "Create a practice card from an indexed notebook passage (crear tarjeta con fuente).\n"
        "Use sourceId and chunkId from a library search, plus the question. The answer can be supplied "
        "or taken from the saved passage. Returns the question id and its source address.\n"
        "Sinónimos: tarjeta con cita, crear pregunta desde pasaje, añadir al repaso, card from passage.",
        PassageCardArgs, ann(False, False, True), run_passage_card,
    ),
    Tool(
        "notebook_bookmark_save",
        "Save a notebook passage for later, with an optional note.\n"
        "Use source_id and chunk_id from notebook_search. Repeating the save updates the note.\n"
        "Sinónimos: guardar pasaje, marcar fragmento, guardar para después, bookmark passage.",
        BookmarkSaveArgs, ann(False, False, True), run_bookmark_save,
    ),
    Tool(
        "notebook_bookmarks",
        "List saved notebook passages and their optional notes.\n"
        "Omit subject for all bookmarks. A missing address means the original passage changed or disappeared.\n"
        "Sinónimos: pasajes guardados, marcadores de lectura, saved passages, bookmarks.",
        BookmarkListArgs, ann(True), run_bookmark_list,
    ),
    Tool(
        "notebook_bookmarks_archive",
        "Archive saved notebook passages and notes as a family document with links back.\n"
        "Sinónimos: archivar pasajes, exportar notas del cuaderno, archive saved passages.",
        BookmarkArchiveArgs, ann(False, False, True), run_bookmark_archive,
    ),
    Tool(
        "notebook_bookmarks_to_source",
        "Combine selected saved passages into an indexed study source.\n"
        "Keeps the passage text, notes and available citations. Use the ids from notebook_bookmarks.\n"
        "Sinónimos: reunir pasajes guardados, recopilar apuntes, combine saved passages.",
        BookmarkSourceArgs, ann(False, False, True), run_bookmark_source,
    ),
    Tool(
        "notebook_bookmark_remove",
        "Remove the saved reference to a notebook passage.\n"
        "Use its bookmark id. The original source and passage stay in the notebook.\n"
        "Sinónimos: quitar marcador, eliminar pasaje guardado, remove bookmark.",
        BookmarkRemoveArgs, ann(False, True, True), run_bookmark_remove,
    ),
    Tool(
        "notebook_citation_target",
        "Find the notebook passage referenced by a citation, or its source when the passage is ambiguous.\n"
        "Sinónimos: abrir cita, localizar pasaje citado, abrir fuente citada.",
        CitationTargetArgs, ann(True), run_citation_target,
    ),
    Tool(
        "notebook_passage_related",
        "Find material in other family apps related to one indexed notebook passage.\n"
        "Pass the source and chunk ids returned by notebook_search.\n"
        "Sinónimos: material relacionado, buscar a partir de un pasaje.",
        PassageArgs, ann(True), run_passage_related,
    ),
    Tool(
        "notebook_family_search",
        "Find passages and original addresses from other apps in the central memory.\n"
        "Searches the personal sphere. Items may include a snippet for notebook_family_add_excerpt.\n"
        "Sinónimos: buscar en la familia, buscar en memoria central, family search for study.",
        FamilySearchArgs, ann(True), run_family_search,
    ),
    Tool(
        "notebook_family_add_document",
        "Add available text from an archived family document to the notebook.\n"
        "Use a hoard://kafka/document address. Keeps the returned pages and their original addresses.\n"
        "Sinónimos: añadir documento, traer texto del archivo, import archived document.",
        FamilyDocumentArgs, ann(False, False, True), run_family_document,
    ),
    Tool(
        "notebook_family_add_excerpt",
        "Add an excerpt from another app to a subject notebook, with its source address.\n"
        "Use the uri, title, locator and snippet from notebook_family_search. It becomes a local indexed source.\n"
        "Sinónimos: añadir extracto, incorporar material de la familia, import family excerpt.",
        FamilyExcerptArgs, ann(False, False, True), run_family_excerpt,
    ),
    Tool(
        "notebook_studio_archive",
        "Archive a finished study guide or glossary as a family document.\n"
        "Returns the archived document address and preserves the link back to the original material.\n"
        "Sinónimos: archivar guía, archivar glosario, enviar al archivo documental, archive study material.",
        StudioGetArgs, ann(False, False, True), run_archive_studio,
    ),
    Tool(
        "notebook_studio_publish",
        "Publish a finished study guide or glossary in central memory.\n"
        "The item keeps its family address and stays in the scope of its subject. "
        "Returns published, pending or unavailable.\n"
        "Sinónimos: publicar guía, publicar glosario, enviar a la memoria central, publish study guide.",
        StudioGetArgs, ann(False, False, True), run_publish_studio,
    ),
    Tool(
        "notebook_ask",
        "Answer a question from the subject's sources with [n] citations (preguntar a los apuntes, chat con fuentes).\n"
        "Grounded Q&A with a local model: answers only from retrieved passages, cites [n] and says when sources do "
        "not cover it; persisted as a notebook chat (chat_id to continue). Without a model returns `answer: null`, "
        "`passages` and a `note`: compose the answer yourself from them, citing [n].\n"
        "Sinónimos: pregunta sobre el tema, qué dicen los apuntes, explícame según el temario, ask sources.",
        NotebookAskArgs, ann(False, False, False), run_notebook_ask,
    ),
    Tool(
        "studio_generate",
        "Generate study guide, briefing, FAQ, glossary, timeline, mind map or podcast (write; guía, resumen, audio).\n"
        "Runs a background job over the subject's (or topic's) sources with citations; `wait_s` (≤150) waits for it, "
        "else poll studio_get. podcast = two-voice Spanish audio (script kept if no TTS). Without a model returns "
        "`item: null`, `material` and a `note`: write it yourself citing [n].\n"
        "Sinónimos: guía de estudio, documento informativo, preguntas frecuentes, glosario, cronología, mapa mental, "
        "pódcast, resumen en audio, esquema.",
        StudioGenerateArgs, ann(False, False, False), run_studio_generate,
    ),
    Tool(
        "studio_get",
        "Get a studio item (guide, FAQ, glossary, mind map, podcast) with status and content (ver resultado).\n"
        "Returns status queued/running/done/error, markdown content, structured data, citations and the audio URL "
        "for podcasts.\n"
        "Sinónimos: ver guía, resultado del estudio, estado del trabajo, abrir mapa mental, escuchar pódcast.",
        StudioGetArgs, ann(True), run_studio_get,
    ),
    Tool(
        "studio_to_questions",
        "Turn a finished studio FAQ into practice questions (write; convertir FAQ en preguntas).\n"
        "Use the id from studio_get/studio_list. Creates development questions in the subject bank with source "
        "citations and skips duplicates; repeating the call reports skipped questions, not new copies. Only a "
        "completed FAQ can be converted.\n"
        "Sinónimos: pasar preguntas frecuentes al banco, convertir FAQ en ejercicios, practicar esta FAQ.",
        StudioGetArgs, ann(False, False, True), run_studio_to_questions,
    ),
    Tool(
        "studio_list",
        "List generated studio items of a subject (listar guías, glosarios, mapas mentales, pódcasts generados).\n"
        "Newest first, without content (use studio_get for one).\n"
        "Sinónimos: materiales generados, mis guías, estudio, historial del cuaderno, studio items.",
        StudioListArgs, ann(True), run_studio_list,
    ),
    Tool(
        "tutor_turn",
        "One Socratic tutor turn on a subject/topic using weak questions and sources (tutor socrático, repaso guiado).\n"
        "Asks one question at a time, never gives the full answer first, evaluates the student's reply, and after 3 "
        "failed attempts on the same point explains with [n] citations. Pass the returned chat_id to continue. "
        "Without a model returns `reply: null`, `passages`, `weak` and a `note`: tutor yourself with the same rules.\n"
        "Sinónimos: tutor, profesor particular, pregúntame, hazme preguntas, repasar conmigo, método socrático.",
        TutorTurnArgs, ann(False, False, False), run_tutor_turn,
    ),
]
