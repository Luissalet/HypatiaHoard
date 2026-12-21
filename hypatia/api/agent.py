"""/api/agent/* — the bridge used by mcp_server.py (Bearer token from <DATA_DIR>/mcp-token)."""

from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError

from ..agent_tools import AGENT_INSTRUCTIONS, LINK_HEALTH, TOOLS_BY_NAME, call_tool, tool_catalog
from .deps import services
from ..hoard_link import agent_journal, family, tokens
from ..hoard_link.agentkit import AppError

router = APIRouter(prefix="/api/agent")


class CallBody(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    arguments: dict[str, Any] | None = None
    caller: str | None = Field(default=None, max_length=80)  # who asks (the hub's proxy fills it)
    session: str | None = Field(default=None, max_length=120)
    reason: str | None = Field(default=None, max_length=2000)  # why, in one sentence; kept with a proposed change
    mode: str | None = Field(default=None, max_length=20)  # "propose" keeps the change apart (docs/API.md)
    proposal: str | None = Field(default=None, max_length=80)


@router.get("/tools")
def tools(request: Request):
    return {"instructions": AGENT_INSTRUCTIONS, "tools": [*tool_catalog(), *request.app.state.proposals.catalog()]}


def _run(request: Request, svc, body: CallBody):
    """The call as it is, or apart as a proposal when its mode, its proposal or its session say so."""
    proposals = request.app.state.proposals
    arguments = dict(body.arguments or {})
    agent = agent_journal.clean_identity(request.headers.get("x-agent-id")) or agent_journal.clean_identity(body.caller)
    session = agent_journal.clean_identity(request.headers.get("x-agent-session"), 120) or agent_journal.clean_identity(body.session, 120)
    tool = TOOLS_BY_NAME.get(body.name)
    if tool is None and proposals.has_tool(body.name):
        return proposals.call_tool(body.name, arguments, agent=agent, session=session)
    if tool is not None:
        reason = body.reason or ""
        if "reason" not in tool.input_model.model_fields:
            reason = reason or str(arguments.pop("reason", "") or "")
        apart = proposals.plan(body.name, arguments, write=not tool.annotations["readOnlyHint"], agent=agent, session=session,
                               mode=body.mode or request.headers.get("x-hoard-mode") or "",
                               proposal=body.proposal or request.headers.get("x-hoard-proposal") or "", reason=reason.strip()[:400])
        if apart is not None:
            return apart()
    return call_tool(svc, body.name, arguments)


@router.post("/call")
def call(request: Request, body: CallBody):
    svc = services(request)
    if not tokens.check_bearer(request.headers.get("authorization"), svc.token):
        raise HTTPException(401, "Invalid MCP token.")
    if body.name == LINK_HEALTH:
        if body.arguments not in (None, {}):
            raise HTTPException(400, "Link health takes no arguments.")
        return call_tool(svc, body.name, body.arguments)
    t0 = time.monotonic()
    outcome = {"ok": False, "error": ""}
    try:
        result = _run(request, svc, body)
        outcome["ok"] = True
        return result
    except AppError as error:
        outcome["error"] = error.message
        return JSONResponse(error.to_dict(), status_code=error.status)
    except KeyError as error:
        outcome["error"] = str(error.args[0]) if error.args else str(error)
        raise HTTPException(404, str(error.args[0])) from error
    except ValidationError as error:
        outcome["error"] = str(error.args[0]) if error.args else str(error)
        issues = "; ".join(f"{'.'.join(str(p) for p in e['loc']) or 'input'}: {e['msg']}" for e in error.errors())
        raise HTTPException(400, issues) from error
    except (ValueError, LookupError) as error:
        outcome["error"] = str(error.args[0]) if error.args else str(error)
        raise HTTPException(400 if isinstance(error, ValueError) else 404, str(error)) from error
    except Exception as error:  # noqa: BLE001 — recorded, then re-raised as before
        outcome["error"] = f"{type(error).__name__}: {error}"
        raise
    finally:
        # One agent.call event per call on the family bus (the audit trail).
        family.record_call(body.name, outcome["ok"], int((time.monotonic() - t0) * 1000),
                           caller=body.caller or "", error=outcome["error"])
