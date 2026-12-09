"""Search indexed notebook passages across the study bank."""

from fastapi import APIRouter, HTTPException, Query, Request

from ..notebook.retrieval import search_library
from ..notebook.tools import PassageCardArgs, run_passage_card
from .deps import services


router = APIRouter(prefix="/api/notebook/library")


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
