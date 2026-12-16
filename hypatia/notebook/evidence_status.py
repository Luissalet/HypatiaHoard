"""Whether the passages an evidence report cites are still what their sources say, and a revision with the corrected text."""

from __future__ import annotations

import re
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from ..hoard_link import fam_open, family
from . import evidence, sources, worker
from .schema import row, rows

KEY = "studyEvidenceCheck:{}"
OUTDATED = ("changed", "missing")
CLOSE_ENOUGH = 0.25  # below this nothing in the document resembles the quote: it was removed, not corrected


class ReferenceStatusArgs(BaseModel):
    quotes: list[evidence.EvidenceQuote]


class EvidenceRefreshBody(BaseModel):
    positions: list[int] | None = Field(None, description="Citations to bring up to date. All the changed ones by default.")


class EvidenceRefreshArgs(EvidenceRefreshBody):
    id: str


def _fold(text: str) -> str:
    return " ".join(str(text or "").split()).casefold()


def _reread(services: Any, source: dict[str, Any]) -> dict[str, Any]:
    """The source as its file is now: an edited file is indexed again before it is compared."""
    path = Path(source["path"])
    try:
        changed = path.is_file() and sources.sha256_file(path) != source["sha256"]
    except OSError:
        changed = False
    if changed:
        sources.register_file(services, source["subject_id"], path, source["origin"])
    elif source["status"] != "pending":
        return source
    fresh = sources.index_source(services, source["id"], embed=False)
    worker.submit_index(services, [source["id"]])
    return fresh


def _ordinal(locator: str | None) -> int | None:
    found = re.search(r"(?:^|/)ord:(\d+)", locator or "")
    return int(found[1]) if found else None


def _closest(chunks: list[dict[str, Any]], quoted: str, ordinal: int | None) -> dict[str, Any] | None:
    words = quoted.split()
    wanted = set(words)
    scored = []
    for chunk in chunks:
        held = _fold(chunk["text"]).split()
        shared = len(wanted & set(held)) / max(1, len(wanted))
        if shared >= CLOSE_ENOUGH:
            scored.append((shared + (0.1 if chunk["ord"] == ordinal else 0), chunk, held))
    best = max(((SequenceMatcher(None, words, held, autojunk=False).ratio() + (0.05 if chunk["ord"] == ordinal else 0), chunk)
                for _, chunk, held in sorted(scored, key=lambda item: -item[0])[:8]), key=lambda item: item[0], default=None)
    return best[1] if best and best[0] >= CLOSE_ENOUGH else None


def _document(services: Any, ident: str, source_ref: dict[str, Any], excerpt: str) -> dict[str, Any]:
    from .retrieval import passage_address

    source = row(services, "SELECT * FROM sources WHERE id=?", (ident,))
    if not source:
        return {"state": "missing"}
    source = _reread(services, source)
    revision = source.get("sha256")
    if source.get("status") == "error":
        return {"state": "unavailable"}
    if revision == source_ref["revision"]:
        return {"state": "current", "current_revision": revision}
    chunks = rows(services, "SELECT id, ord, page, text FROM chunks WHERE source_id=? ORDER BY ord", (ident,))
    quoted, ordinal = _fold(excerpt), _ordinal(source_ref.get("locator"))
    same = [chunk for chunk in chunks if quoted and quoted in _fold(chunk["text"])]
    found = min(same, key=lambda chunk: abs(chunk["ord"] - (ordinal or 0)), default=None) if same else _closest(chunks, quoted, ordinal)
    if not found:
        return {"state": "missing", "current_revision": revision}
    locator = passage_address(ident, found["ord"], found["id"], found["page"]).partition("#")[2]
    out = {"state": "kept" if same else "changed", "current_revision": revision, "current_locator": locator}
    return out if same else {**out, "current_excerpt": found["text"]}


def _own(services: Any, source: dict[str, Any], excerpt: str) -> dict[str, Any]:
    target = fam_open.parse(source["uri"])
    kind, ident = target["kind"], target["id"]
    if kind in ("document", "source"):
        return _document(services, ident, {**source, "locator": source.get("locator") or target["locator"]}, excerpt)
    if kind == "citation" and ident.startswith("evidence:"):
        report = services.store.kv_get("studyEvidence:" + ident.split(":")[1])
        return {"state": "current", "current_revision": report["reference"]["revision"]} if report else {"state": "missing"}
    if kind in ("subject", "topic", "question"):
        record = services.store.get(kind, ident)
        if not record:
            return {"state": "missing"}
        revision = record.get("updatedAt") or record.get("createdAt")
        return {"state": "current" if revision == source["revision"] else "changed", "current_revision": revision}
    return {"state": "unsupported"}


def reference_status(services: Any, args: ReferenceStatusArgs) -> dict[str, Any]:
    """For the other apps: each Hypatia passage they quote, against the document as it is now."""
    items = []
    for quote in args.quotes:
        source = quote.source.model_dump(exclude_none=True)
        target = fam_open.parse(source["uri"])
        state = _own(services, source, quote.excerpt) if target and target["app"] == "hypatia" else {"state": "unsupported"}
        items.append({"uri": source["uri"], "revision": source["revision"], **state})
    return {"items": items}


def _ask(services: Any, app: str, passages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    quotes = [{"source": {k: v for k, v in p["source"].items() if v is not None}, "excerpt": p["excerpt"]} for p in passages]
    if app == "hypatia":
        return [_own(services, quote["source"], quote["excerpt"]) for quote in quotes]
    answer = family.call(app, "family_reference_status", {"quotes": quotes}, timeout=20)
    items = (answer.get("result") or {}).get("items") if answer.get("ok") else None
    if isinstance(items, list) and len(items) == len(quotes):
        kept = ("state", "current_revision", "current_locator", "current_excerpt")
        return [{key: item[key] for key in kept if item.get(key)} for item in items]
    unknown = answer.get("status") in (404, 422) and "tool" in str(answer.get("error")).lower()
    return [{"state": "unsupported" if unknown else "unavailable"} for _ in quotes]


def check(services: Any, args: evidence.EvidenceGetArgs) -> dict[str, Any]:
    """Compare every passage of a report with its source now. The report itself is never altered."""
    report = evidence.get(services, args.id)
    by_app: dict[str, list[int]] = defaultdict(list)
    for index, passage in enumerate(report["passages"]):
        target = fam_open.parse(passage["source"]["uri"])
        by_app[target["app"] if target else ""].append(index)
    states: list[dict[str, Any]] = [{"state": "unsupported"} for _ in report["passages"]]
    for app, indexes in by_app.items():
        if app:
            for index, state in zip(indexes, _ask(services, app, [report["passages"][i] for i in indexes])):
                states[index] = state
    result = {"checkedAt": services.now_iso(), "passages": [{"position": i, **state} for i, state in enumerate(states, 1)],
              "outdated": sum(state["state"] in OUTDATED for state in states)}
    services.store.kv_set(KEY.format(args.id), result)
    return result


def refresh(services: Any, args: EvidenceRefreshArgs) -> dict[str, Any]:
    """Save a linked revision of the report whose citations carry the text their sources have now."""
    checked = check(services, evidence.EvidenceGetArgs(id=args.id))
    report = evidence.get(services, args.id)
    movable = {item["position"]: item for item in checked["passages"] if item["state"] in ("changed", "kept") and item.get("current_revision")}
    chosen = set(movable if args.positions is None else args.positions) & set(movable)
    if not chosen:
        raise ValueError("No citation of this report has a newer text.")
    passages = []
    for position, passage in enumerate(report["passages"], 1):
        item = movable.get(position)
        if position in chosen and item:
            source = {**passage["source"], "revision": item["current_revision"],
                      **({"locator": item["current_locator"]} if item.get("current_locator") else {})}
            passage = {**passage, "source": source, "excerpt": item.get("current_excerpt") or passage["excerpt"]}
            chunk = re.search(r"chunk:(\d+)", source.get("locator") or "")
            if passage.get("chunkId") is not None and chunk:
                passage["chunkId"] = int(chunk[1])
        passages.append(passage)
    with services.db.tx():
        subject = services.resolve_subject(report["subjectId"])
        saved = evidence._save(services, subject, report["title"], report["claim"], report["questions"], passages, report["context"],
                               {**report["reportRef"], "id": report["id"]}, report.get("incoming"))
        evidence._inherit_review_cards(services, report, saved)
    evidence._indexed(services, saved)
    check(services, evidence.EvidenceGetArgs(id=saved["id"]))
    return evidence.get(services, saved["id"])
