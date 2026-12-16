"""Search indexed notebook passages across the study bank."""

from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request

from ..notebook.retrieval import search_library
from ..notebook import bookmarks, evidence, evidence_status, family_library, proof_status
from ..notebook.tools import (
    BookmarkArchiveArgs, BookmarkSaveArgs, BookmarkSourceArgs, CitationTargetArgs, FamilyDocumentArgs, FamilyExcerptArgs,
    PassageArgs, PassageCardArgs, run_citation_target, run_passage_card,
)
from .deps import services


router = APIRouter(prefix="/api/notebook/library")


@router.get("/evidence")
def list_evidence(request: Request, q: str = "", subject: str | None = None, latest_only: bool = False):
    return evidence.listing(services(request), q, subject, latest_only)


@router.post("/evidence/import")
def import_evidence(request: Request, body: evidence.EvidenceImportArgs):
    return evidence.import_passages(services(request), body)


@router.get("/evidence/deliveries/{request_id}")
def get_evidence_delivery(request: Request, request_id: str):
    return evidence.delivery_get(services(request), evidence.DeliveryGetArgs(request_id=request_id))


@router.post("/evidence/{report_id}/send")
def send_evidence(request: Request, report_id: str, body: evidence.EvidenceSendBody):
    try:
        return evidence.send(services(request), evidence.EvidenceSendArgs(id=report_id, **body.model_dump()))
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.post("/evidence/{report_id}/sent/{request_id}")
def refresh_evidence_delivery(request: Request, report_id: str, request_id: str):
    return evidence.send_status(services(request), evidence.EvidenceSendStatusArgs(id=report_id, request_id=request_id))


@router.get("/evidence/{report_id}/markdown")
def export_evidence_markdown(request: Request, report_id: str, language: Literal["es", "en"] = "es",
                             position: int | None = None):
    try:
        args = evidence.EvidenceMarkdownArgs(id=report_id, language=language, position=position)
        return evidence.markdown_export(services(request), args)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


@router.get("/evidence/{report_id}/history")
def evidence_history(request: Request, report_id: str):
    try:
        return evidence.history(services(request), evidence.EvidenceGetArgs(id=report_id))
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


@router.get("/evidence/{report_id}/compare")
def compare_evidence(request: Request, report_id: str, base: str):
    try:
        return evidence.compare(services(request), evidence.EvidenceCompareArgs(id=report_id, base=base))
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


@router.post("/evidence/{report_id}/revisions")
def revise_evidence(request: Request, report_id: str, body: evidence.EvidenceRevisionBody):
    args = evidence.EvidenceRevisionArgs(id=report_id, **body.model_dump())
    try:
        return evidence.revise(services(request), args)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.post("/evidence/{report_id}/check")
def check_evidence(request: Request, report_id: str):
    try:
        return evidence_status.check(services(request), evidence.EvidenceGetArgs(id=report_id))
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


@router.post("/evidence/{report_id}/refresh")
def refresh_evidence(request: Request, report_id: str, body: evidence_status.EvidenceRefreshBody):
    try:
        return evidence_status.refresh(services(request), evidence_status.EvidenceRefreshArgs(id=report_id, **body.model_dump()))
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.get("/evidence/{report_id}/related")
def related_evidence(request: Request, report_id: str):
    try:
        return evidence.related(services(request), evidence.EvidenceGetArgs(id=report_id))
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


@router.post("/evidence/{report_id}/archive")
def archive_evidence(request: Request, report_id: str):
    try:
        return evidence.archive(services(request), evidence.EvidenceGetArgs(id=report_id))
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


@router.post("/evidence/{report_id}/publish")
def publish_evidence(request: Request, report_id: str):
    try:
        return evidence.publish(services(request), evidence.EvidenceGetArgs(id=report_id))
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


@router.post("/evidence/{report_id}/practice")
def practise_evidence(request: Request, report_id: str):
    try:
        return evidence.start_review(services(request), evidence.EvidenceGetArgs(id=report_id))
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


@router.post("/evidence/{report_id}/review")
def add_evidence_review(request: Request, report_id: str, body: evidence.EvidenceReviewBody):
    try:
        args = evidence.EvidenceReviewArgs(id=report_id, index=body.index, answer=body.answer)
        return evidence.add_review_card(services(request), args)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.get("/evidence/{report_id}/proof")
def evidence_proof(request: Request, report_id: str):
    try:
        return proof_status.get(services(request), proof_status.ProofGetArgs(id=report_id))
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


@router.post("/evidence/{report_id}/proof")
def record_evidence_proof(request: Request, report_id: str, body: proof_status.ProofRecordBody):
    try:
        return proof_status.record(services(request), proof_status.ProofRecordArgs(id=report_id, **body.model_dump()))
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


@router.post("/evidence/{report_id}/proof/identity")
def check_evidence_identity(request: Request, report_id: str):
    try:
        return proof_status.check_polynomial(services(request), proof_status.ProofGetArgs(id=report_id))
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.post("/evidence/{report_id}/proof/check")
def check_evidence_proof(request: Request, report_id: str):
    try:
        return proof_status.check(services(request), proof_status.ProofCheckArgs(id=report_id))
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.get("/evidence/{report_id}")
def get_evidence(request: Request, report_id: str):
    try:
        return evidence.get(services(request), report_id)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


@router.post("/evidence")
def create_evidence(request: Request, body: evidence.EvidenceCreateArgs):
    try:
        return evidence.create(services(request), body)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.get("/search")
def search(request: Request, q: str = Query(..., min_length=1, max_length=2000),
           subject: str | None = None, limit: int = Query(8, ge=1, le=20)):
    return search_library(services(request), q, subject_id=subject, k=limit)


@router.post("/passage-card")
def passage_card(request: Request, body: PassageCardArgs):
    try:
        return run_passage_card(services(request), body)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.get("/bookmarks")
def list_bookmarks(request: Request, subject: str | None = None):
    return {"bookmarks": bookmarks.list_saved(services(request), subject)}


@router.post("/bookmarks")
def save_bookmark(request: Request, body: BookmarkSaveArgs):
    try:
        return {"bookmark": bookmarks.save(services(request), body.source_id, body.chunk_id, body.note)}
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


@router.post("/bookmarks/source")
def bookmark_source(request: Request, body: BookmarkSourceArgs):
    try:
        return bookmarks.compile_source(services(request), **body.model_dump())
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.post("/bookmarks/archive")
def archive_bookmarks(request: Request, body: BookmarkArchiveArgs):
    try:
        return family_library.archive_bookmarks(services(request), **body.model_dump())
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.delete("/bookmarks/{bookmark_id}")
def remove_bookmark(request: Request, bookmark_id: str):
    return {"removed": bookmarks.remove(services(request), bookmark_id)}


@router.post("/citation-target")
def citation_target(request: Request, body: CitationTargetArgs):
    try:
        return run_citation_target(services(request), body)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


@router.post("/passage/related")
def passage_related(request: Request, body: PassageArgs):
    try:
        return family_library.related_passage(services(request), body.source_id, body.chunk_id)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


@router.get("/family")
def search_family(q: str = Query(..., min_length=1, max_length=2000), limit: int = Query(8, ge=1, le=20)):
    return family_library.search(q, limit)


@router.post("/family/document")
def add_family_document(request: Request, body: FamilyDocumentArgs):
    try:
        return family_library.add_document(services(request), **body.model_dump())
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.post("/family/excerpt")
def add_family_excerpt(request: Request, body: FamilyExcerptArgs):
    try:
        return family_library.add_excerpt(services(request), **body.model_dump())
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.post("/studio/{item_id}/archive")
def archive_studio(request: Request, item_id: str):
    try:
        return family_library.archive_studio(services(request), item_id)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.post("/studio/{item_id}/publish")
def publish_studio(request: Request, item_id: str):
    try:
        return family_library.publish_studio(services(request), item_id)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
