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
* **The subject's project as well**: when the memory keeps the source in its subject's project (the importer's rule,
  ``hypatia:<subject>`` in the personal sphere), a second question goes to that project alone, and both answers are
  merged (:func:`merge`): one entry per document, the project's first. Both questions stay in the personal sphere,
  so two spheres are never mixed, and each answer keeps only the items of its own scope.
* **Declined on purpose**: a source that is not indexed yet (pending, or its indexing failed) is not final, so the
  route answers :data:`fam_related.DECLINE` (``reason: "declined"``) without asking the memory.

``GET /api/family/related/open`` and ``GET /api/family/related.js`` are the shared ones. :func:`install` also mounts the
family links (``hoard_link.fam_open``: ``GET``/``POST /api/family/open``, ``GET /api/family/open/describe`` and
``GET /api/family/uri-links.js``), which turn the ``hoard://`` addresses written in notebook answers and notes into
links «app · title»."""

from __future__ import annotations

import asyncio
from typing import Any, Optional
from urllib.parse import quote, unquote

from .hoard_link import fam_open, fam_related

APP = "hypatia"
SCOPE = {"sphere": "personal"}
URI_PREFIX = "hoard://hypatia/document/"     # the memory's URI of a notebook source (its importer's form)
TEXT_CHUNKS = 3
TEXT_CHARS = 2400
TITLE_CHARS = 120
PROJECT_PREFIX = APP + ":"                    # the memory's project of a subject's library (the importer's rule)


def source_uri(source_id: Any) -> str:
    return URI_PREFIX + quote(str(source_id), safe="")


def source_id_of(uri: Any) -> Optional[str]:
    text = str(uri or "").strip()
    if not text.startswith(URI_PREFIX):
        return None
    ident = unquote(text[len(URI_PREFIX):]).strip()
    return ident or None


def project_scope(subject_id: Any) -> Optional[dict[str, str]]:
    """The memory scope of a subject's project, in the same sphere as :data:`SCOPE` (None without a subject)."""
    ident = str(subject_id or "").strip()
    return {"sphere": SCOPE["sphere"], "project": PROJECT_PREFIX + ident} if ident else None


def _clip(value: Any, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit].rstrip()


def question_for(services: Any, uri: Any, page_title: Any = None) -> dict[str, Any]:
    """``{"uri", "title", "text", "subject", "status"}`` for a source: its title, the start of its indexed text, its
    subject (whose project is also asked) and its indexing status (``None`` for an unknown source)."""
    ident = source_id_of(uri)
    source = None
    chunks: list[dict[str, Any]] = []
    if ident and services is not None:
        try:
            from .notebook.schema import row, rows
            source = row(services, "SELECT id, subject_id, title, filename, status FROM sources WHERE id=?", (ident,))
            if source:
                chunks = rows(services, "SELECT text FROM chunks WHERE source_id=? ORDER BY ord, id LIMIT ?",
                              (ident, TEXT_CHUNKS))
        except Exception:  # noqa: BLE001 - no notebook (optional dependencies missing): ask with the page's title
            source = None
    if not source:
        return {"uri": None, "title": _clip(page_title, TITLE_CHARS) or None, "text": None, "subject": None,
                "status": None}
    title = source.get("title") or str(source.get("filename") or "").rsplit(".", 1)[0]
    text = _clip(" ".join(str(c.get("text") or "") for c in chunks), TEXT_CHARS)
    return {"uri": source_uri(source["id"]), "title": _clip(title, TITLE_CHARS) or None, "text": text or None,
            "subject": source.get("subject_id") or None, "status": source.get("status") or None}


def merge(general: dict[str, Any], project: Optional[dict[str, Any]], limit: int) -> dict[str, Any]:
    """One answer from the personal-sphere answer and the subject project's one: the project's items first, one entry
    per document, at most :func:`fam_related.per_app_cap` per app and ``limit`` in all, grouped by app (apps in the
    order of their first item). A failed side is ignored; both failed gives the general answer as it was."""
    if not isinstance(project, dict) or not project.get("ok"):
        return general
    if not general.get("ok"):
        return project
    cap = fam_related.per_app_cap(limit)
    taken: dict[str, int] = {}
    seen: set[str] = set()
    chosen: list[dict[str, Any]] = []
    for item in [*(project.get("items") or []), *(general.get("items") or [])]:
        uri = item.get("uri") if isinstance(item, dict) else None
        if not uri or uri in seen:
            continue
        seen.add(uri)
        app = item.get("app") or ""
        if taken.get(app, 0) >= cap:
            continue
        taken[app] = taken.get(app, 0) + 1
        chosen.append(item)
        if len(chosen) >= limit:
            break
    order: dict[str, int] = {}
    for item in chosen:
        order.setdefault(item.get("app") or "", len(order))
    chosen.sort(key=lambda item: order[item.get("app") or ""])
    known = {row["app"]: row for row in [*(general.get("apps") or []), *(project.get("apps") or [])]
             if isinstance(row, dict) and row.get("app")}
    apps: dict[str, dict[str, Any]] = {}
    for item in chosen:
        app = item.get("app") or ""
        if app not in apps:
            apps[app] = {**known.get(app, {"app": app, "name": app.capitalize(), "url": ""}), "count": 0}
        apps[app]["count"] += 1
    terms = list(dict.fromkeys([*(general.get("terms") or []), *(project.get("terms") or [])]))
    return {**general, "items": chosen, "apps": list(apps.values()), "terms": terms,
            "took_ms": max(int(general.get("took_ms") or 0), int(project.get("took_ms") or 0)),
            "project": True}


def install(app: Any) -> dict[str, Any]:
    """The shared routes (open, element) plus Hypatia's own ``GET /api/family/related`` in front of the shared one."""
    from starlette.responses import JSONResponse

    installed = fam_related.install_fastapi(app, scope=SCOPE, exclude_app=APP)
    links = fam_open.install_fastapi(app)        # family links: hoard:// addresses in answers and notes

    async def related_route(request: Any) -> Any:
        q = request.query_params
        try:
            limit = int(q.get("limit") or fam_related.DEFAULT_LIMIT)
        except ValueError:
            limit = fam_related.DEFAULT_LIMIT
        services = getattr(request.app.state, "services", None)
        asked = await asyncio.to_thread(question_for, services, q.get("uri"), q.get("title"))
        if asked["uri"] and asked["status"] != "indexed":
            # Not final yet (pending, or its indexing failed): refused on purpose, the memory is not asked.
            return JSONResponse(fam_related.declined("not_indexed"), headers={"Cache-Control": "no-store"})

        def ask(scope: dict[str, Any]) -> dict[str, Any]:
            return fam_related.related(uri=asked["uri"], title=asked["title"], text=asked["text"], scope=scope,
                                       exclude_app=APP, limit=limit)

        extra = project_scope(asked["subject"]) if asked["uri"] else None
        if extra is None:
            body = await asyncio.to_thread(ask, SCOPE)
        else:
            general, project = await asyncio.gather(asyncio.to_thread(ask, SCOPE), asyncio.to_thread(ask, extra))
            body = merge(general, project, max(1, min(limit, fam_related.MAX_LIMIT)))
        return JSONResponse(body, headers={"Cache-Control": "no-store"})

    routes = app.router.routes
    before = len(routes)
    app.add_route(fam_related.RELATED_PATH, related_route, methods=["GET"], include_in_schema=False)
    ours = routes[before:]
    del routes[before:]
    routes[0:0] = ours                  # ahead of the shared route of the same path and of the SPA catch-all
    return {**installed, "question": "source title and start", "scope": SCOPE, "project_scope": PROJECT_PREFIX + "<subject>",
            "links": links}
