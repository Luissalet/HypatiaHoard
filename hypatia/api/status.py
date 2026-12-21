"""Health (the family contract) and model status for the PWA."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from .. import __version__, ai, knowledge_backend, mopple_shadow
from ..hoard_link import family, tokens
from ..notebook import proof_status
from .deps import services

router = APIRouter(prefix="/api")


@router.get("/health")
def health(request: Request):
    return {"service": "hypatia-hoard", "version": __version__,
            "proofCheckers": proof_status.checker_sources(request.app.state.config.data_dir),
            "dataDirConfigured": request.app.state.config.data_dir_configured, "hoard_link": family.health_block(),
            "knowledgeBackend": mopple_shadow.status(request.app.state.config), "queryEmbedding": _query_embedding(),
            **({"busy": True} if _busy(request) else {})}


def _busy(request: Request) -> bool:
    """Work that goes on after the request that asked for it: the Hub does not close the app meanwhile."""
    try:
        from ..notebook.worker import working
        from ..teacher.jobs import list_jobs

        return working() or bool(list_jobs(services(request), active_only=True, limit=1))
    except Exception:  # noqa: BLE001 - health never fails
        return False


def _query_embedding():
    """Who embeds search queries now: each provider's state, its last error and next retry, and the cache."""
    try:
        from ..notebook import query_embed

        return query_embed.status()
    except Exception as error:  # noqa: BLE001 - health never fails
        return {"error": type(error).__name__}


@router.get("/status")
def status(request: Request):
    svc = services(request)
    try:
        rev = svc.store.current_rev()
    except Exception:  # noqa: BLE001 - status never fails
        rev = None
    return {"service": "hypatia-hoard", "version": __version__, "rev": rev, "models": ai.capabilities(svc)}


class KnowledgeBackendBody(BaseModel):
    backend: str = Field(..., max_length=40)


def _authorised(request: Request):
    svc = services(request)
    if not tokens.check_bearer(request.headers.get("authorization"), svc.token):
        raise HTTPException(401, "Invalid MCP token.")
    return svc


@router.get("/settings/knowledge-backend")
def knowledge_backend_get(request: Request):
    """Effective backend, where it comes from (env | setting | default) and the saved value."""
    return knowledge_backend.state(_authorised(request))


@router.put("/settings/knowledge-backend")
def knowledge_backend_put(request: Request, body: KnowledgeBackendBody):
    """Save local | shadow | mopple and apply it to the next search (no restart). Invalid -> 400, nothing saved."""
    svc = _authorised(request)
    try:
        return knowledge_backend.set_backend(svc, body.backend)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
