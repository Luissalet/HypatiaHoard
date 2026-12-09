"""«Related across the family» for the notebook source selected in the Sources panel.

The shared package (``hoard_link.fam_related``) asks the central memory and serves the ``<hoard-related>`` element.
Hypatia adds two rules on top of :func:`fam_related.install_fastapi`:

* **The question is built here, from the stored source**: its title (or file name) and the beginning of its indexed
  text (the first :data:`TEXT_CHUNKS` chunks, at most :data:`TEXT_CHARS` characters, read locally). Only the title
  and a few distinctive words of that text reach the memory (the shared rule); the page sends no text at all and a
  ``text`` parameter is ignored for a known source.
* **The scope is imposed**: the personal sphere, without a project. A subject's sources live in the memory under the
  project ``hypatia:<subject>``, which only Hypatia uses; the other apps' items live in the personal sphere without a
  project, so that is where related things are asked for (scopes are never mixed: an item of another project or
  sphere never comes back). Hypatia itself is left out.

``GET /api/family/related/open`` and ``GET /api/family/related.js`` are the shared ones."""

from __future__ import annotations

import asyncio
from typing import Any, Optional
from urllib.parse import quote, unquote

from .hoard_link import fam_related

APP = "hypatia"
SCOPE = {"sphere": "personal"}
URI_PREFIX = "hoard://hypatia/document/"     # the memory's URI of a notebook source (its importer's form)
TEXT_CHUNKS = 3
TEXT_CHARS = 2400
TITLE_CHARS = 120


def source_uri(source_id: Any) -> str:
    return URI_PREFIX + quote(str(source_id), safe="")


def source_id_of(uri: Any) -> Optional[str]:
    text = str(uri or "").strip()
    if not text.startswith(URI_PREFIX):
        return None
    ident = unquote(text[len(URI_PREFIX):]).strip()
    return ident or None


def _clip(value: Any, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit].rstrip()


def question_for(services: Any, uri: Any, page_title: Any = None) -> dict[str, Any]:
    """``{"uri", "title", "text"}`` for a source: its title and the start of its indexed text."""
    ident = source_id_of(uri)
    source = None
    chunks: list[dict[str, Any]] = []
    if ident and services is not None:
        try:
            from .notebook.schema import row, rows
            source = row(services, "SELECT id, title, filename FROM sources WHERE id=?", (ident,))
            if source:
                chunks = rows(services, "SELECT text FROM chunks WHERE source_id=? ORDER BY ord, id LIMIT ?",
                              (ident, TEXT_CHUNKS))
        except Exception:  # noqa: BLE001 - no notebook (optional dependencies missing): ask with the page's title
            source = None
    if not source:
        return {"uri": None, "title": _clip(page_title, TITLE_CHARS) or None, "text": None}
    title = source.get("title") or str(source.get("filename") or "").rsplit(".", 1)[0]
    text = _clip(" ".join(str(c.get("text") or "") for c in chunks), TEXT_CHARS)
    return {"uri": source_uri(source["id"]), "title": _clip(title, TITLE_CHARS) or None, "text": text or None}


def install(app: Any) -> dict[str, Any]:
    """The shared routes (open, element) plus Hypatia's own ``GET /api/family/related`` in front of the shared one."""
    from starlette.responses import JSONResponse

    installed = fam_related.install_fastapi(app, scope=SCOPE, exclude_app=APP)

    async def related_route(request: Any) -> Any:
        q = request.query_params
        try:
            limit = int(q.get("limit") or fam_related.DEFAULT_LIMIT)
        except ValueError:
            limit = fam_related.DEFAULT_LIMIT
        services = getattr(request.app.state, "services", None)
        asked = await asyncio.to_thread(question_for, services, q.get("uri"), q.get("title"))
        body = await asyncio.to_thread(fam_related.related, uri=asked["uri"], title=asked["title"], text=asked["text"],
                                       scope=SCOPE, exclude_app=APP, limit=limit)
        return JSONResponse(body, headers={"Cache-Control": "no-store"})

    routes = app.router.routes
    before = len(routes)
    app.add_route(fam_related.RELATED_PATH, related_route, methods=["GET"], include_in_schema=False)
    ours = routes[before:]
    del routes[before:]
    routes[0:0] = ours                  # ahead of the shared route of the same path and of the SPA catch-all
    return {**installed, "question": "source title and start", "scope": SCOPE}
