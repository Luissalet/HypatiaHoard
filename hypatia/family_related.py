"""Family relations for a selected notebook source.

The related query is built from the saved title or filename. Source text,
browser-supplied terms and browser-supplied scopes are never forwarded.
"""

from __future__ import annotations

import asyncio
from ipaddress import ip_address
from typing import Any, Optional
from urllib.parse import quote, unquote, urlsplit

from .hoard_link import fam_open, fam_related

APP = "hypatia"
SCOPE = {"sphere": "personal"}
URI_PREFIX = "hoard://hypatia/document/"     # the memory's URI of a notebook source (its importer's form)
TITLE_CHARS = 120
PROJECT_PREFIX = APP + ":"                    # the memory's project of a subject's library (the importer's rule)


def source_uri(source_id: Any) -> str:
    return URI_PREFIX + quote(str(source_id), safe="")


def source_id_of(uri: Any) -> Optional[str]:
    text = str(uri or "").strip()
    if not text.startswith(URI_PREFIX):
        return None
    ident = unquote(text[len(URI_PREFIX):]).strip()
    return ident if 0 < len(ident) <= 200 and not any(c in ident for c in "/\\?#\x00") else None


def project_scope(subject_id: Any) -> Optional[dict[str, str]]:
    """The memory scope of a subject's project, in the same sphere as :data:`SCOPE` (None without a subject)."""
    ident = str(subject_id or "").strip()
    return {"sphere": SCOPE["sphere"], "project": PROJECT_PREFIX + ident} if ident else None


def _clip(value: Any, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit].rstrip()


def question_for(services: Any, uri: Any) -> Optional[dict[str, Any]]:
    """Read only the metadata required to look up a saved source."""
    ident = source_id_of(uri)
    if not ident or services is None:
        return None
    from .notebook.schema import row

    source = row(services, "SELECT id, subject_id, title, filename, status FROM sources WHERE id=?", (ident,))
    if not source:
        return None
    title = source["title"] or str(source["filename"] or "").rsplit(".", 1)[0]
    return {"uri": source_uri(source["id"]), "title": _clip(title, TITLE_CHARS),
            "subject": source["subject_id"], "status": source["status"]}


def merge(general: dict[str, Any], project: Optional[dict[str, Any]], limit: int) -> dict[str, Any]:
    """One answer from the personal-sphere answer and the subject project's one: the project's items first, one entry
    per document, at most :func:`fam_related.per_app_cap` per app and ``limit`` in all, grouped by app (apps in the
    order of their first item). If nothing is found and a scope failed, report the failure."""
    if project is None:
        return general
    if not project.get("ok"):
        return general if general.get("items") or not general.get("ok") else project
    if not general.get("ok"):
        return project if project.get("items") else general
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


def _local_url(value: Any, host: str | None) -> str:
    if not isinstance(value, str) or any(c in value for c in "\\\r\n\t"):
        return ""
    try:
        parts = urlsplit(value)
        target = parts.hostname
        if parts.scheme not in ("http", "https") or not target or parts.username is not None:
            return ""
        if target == "localhost" or target == host or ip_address(target).is_loopback:
            return value
    except ValueError:
        pass
    return ""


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
        headers = {"Cache-Control": "no-store"}
        asked = await asyncio.to_thread(question_for, services, q.get("uri"))
        if asked is None or asked["status"] != "indexed":
            return JSONResponse(fam_related.declined("not_indexed" if asked else "unknown_source"), headers=headers)
        if len(fam_related.distinctive_terms(asked["title"], max_terms=2)) < 2:
            return JSONResponse({"ok": True, "items": [], "apps": [], "terms": [], "took_ms": 0,
                                 "reason": "no_query"}, headers=headers)

        def ask(scope: dict[str, Any]) -> dict[str, Any]:
            return fam_related.related(uri=asked["uri"], title=asked["title"], scope=scope,
                                       exclude_app=APP, limit=limit)

        extra = project_scope(asked["subject"])
        if extra is None:
            body = await asyncio.to_thread(ask, SCOPE)
        else:
            general, project = await asyncio.gather(asyncio.to_thread(ask, SCOPE), asyncio.to_thread(ask, extra))
            body = merge(general, project, max(1, min(limit, fam_related.MAX_LIMIT)))
        # The shared element can use the app URL as a fallback and displays its icon.
        host = request.url.hostname
        apps = [{**item, "url": _local_url(item.get("url"), host), "icon": _local_url(item.get("icon"), host)}
                for item in body.get("apps", [])]
        return JSONResponse({**body, "apps": apps}, headers=headers)

    async def open_route(request: Any) -> Any:
        q = request.query_params
        body = await asyncio.to_thread(fam_related.open_target, q.get("uri"), q.get("locator") or None)
        if body.get("ok") and not _local_url(body.get("url"), request.url.hostname):
            body = {"ok": False, "reason": "unavailable"}
        return JSONResponse(body, headers={"Cache-Control": "no-store"})

    routes = app.router.routes
    before = len(routes)
    app.add_route(fam_related.RELATED_PATH, related_route, methods=["GET"], include_in_schema=False)
    app.add_route(fam_related.RELATED_PATH + "/open", open_route, methods=["GET"], include_in_schema=False)
    ours = routes[before:]
    del routes[before:]
    routes[0:0] = ours                  # ahead of the shared route of the same path and of the SPA catch-all
    return {**installed, "question": "source title", "scope": SCOPE, "project_scope": PROJECT_PREFIX + "<subject>",
            "links": links}
