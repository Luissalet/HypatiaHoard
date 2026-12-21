"""Study material that came from somewhere else, kept in step with its original.

A table turned into cards or a document turned into a lesson remembers where it came from and what it said that day. When the
original says something else, the difference is worked out here, without a model, and becomes a proposal over the questions it
touches: the person keeps or discards each correction in its place. A card nobody's original changed is never touched.
"""

from __future__ import annotations

import hashlib
import re
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Callable, Iterable

from . import bank
from .hashing import normalize_text
from .hoard_link import _hubclient
from .hoard_link import fam_materials as fm
from .hoard_link.fam_proposals import sentences

KEY = "origins:{}"
EVERY_S = 600                       # opening the app looks again at most this often
MAX_BYTES = 40_000_000
MAX_NEW = 12                        # questions added from new passages of a document in one go
TEXT_FIELDS = ("prompt", "modelAnswer", "explanation", "clozeText", "numericAnswer")
_checking = threading.Lock()


class Away(Exception):
    """The app that has the original does not answer now."""


class Gone(Exception):
    """The original is no longer there."""


# ---------- what is remembered ----------

def of(services: Any, subject_id: str) -> list[dict]:
    return services.store.kv_get(KEY.format(subject_id)) or []


def _save(services: Any, subject_id: str, record: dict) -> None:
    rows = [r for r in of(services, subject_id) if r["uri"] != record["uri"] or r["how"] != record["how"]]
    services.store.kv_set(KEY.format(subject_id), [*rows, record])


def _digest(content: Any) -> str:
    return hashlib.sha256(repr(content).encode("utf-8")).hexdigest()[:24]


def remember(services: Any, subject_id: str, uri: str, title: str, how: str, content: Any, questions: dict[str, str] | list[str], *,
             type_: str = "", topic: str = "", columns: dict | None = None) -> dict | None:
    """Keep where some questions came from. ``content`` is the text, or the cards ``{front, back}``; ``questions``, their ids."""
    uri = str(uri or "").strip()
    if not uri or not questions:
        return None
    before = next((r for r in of(services, subject_id) if r["uri"] == uri and r["how"] == how), None)
    if before and isinstance(questions, list):
        questions = list(dict.fromkeys([*before["questions"], *questions]))
    elif before:
        questions = {**before["questions"], **questions}
    record = {"uri": uri, "title": title or uri.rsplit("/", 1)[-1], "how": how, "type": type_, "topic": topic, "columns": columns or {},
              "questions": questions, "base": content, "seen": _digest(content), "state": "ok", "checked": time.time(), "addedAt": services.now_iso()}
    _save(services, subject_id, record)
    return record


# ---------- reading the original again ----------

def _get(url: str) -> bytes:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url, timeout=60) as answer:  # noqa: S310 - the Hub of this machine
            return answer.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as error:
        if error.code in (404, 410):
            raise Gone from None
        raise Away from None
    except OSError:
        raise Away from None


def read_original(services: Any, record: dict) -> Any:
    """What the original says now, in the form of ``record['base']``."""
    from . import lessons
    from .study_tools import read_cards

    ref = fm.parse_uri(record["uri"])
    if ref and ref.app == "hypatia":
        from .family_materials import source_markdown

        text = source_markdown(services, ref.id)
        if not text:
            raise Gone
        return text
    if ref:
        type_ = record["type"] or ("table/csv" if record["how"] == "table" else "text/markdown")
        query = urllib.parse.urlencode({"uri": record["uri"], "type": type_, "raw": 1})
        body = _get(f"{_hubclient.hub_url()}/api/things/material?{query}")
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / f"original.{fm.suffix_of(type_) or 'txt'}"
            file.write_bytes(body)
            return read_cards(file, record["columns"])[0] if record["how"] == "table" else lessons.read_document(None, str(file))[0]
    file = Path(record["uri"])
    if not file.is_file():
        raise Gone
    return read_cards(file, record["columns"])[0] if record["how"] == "table" else lessons.read_document(None, str(file))[0]


# ---------- what changed, card by card ----------

def _likeness(a: str, b: str) -> float:
    return SequenceMatcher(None, a.lower(), b.lower(), autojunk=False).ratio()


def match_cards(old: list[dict], new: list[dict]) -> tuple[list[tuple[dict, dict]], list[dict], list[dict]]:
    """``(pairs, gone, added)``: by the question, then by the answer, then by the closest of what is left."""
    left, right, pairs = list(old), list(new), []
    for key in ("front", "back"):
        known = {normalize_text(c[key]): c for c in reversed(right)}
        for card in list(left):
            twin = known.pop(normalize_text(card[key]), None)
            if twin is not None:
                pairs.append((card, twin))
                left.remove(card)
                right.remove(twin)
    for card in list(left):
        best = max(right, key=lambda c: _likeness(card["front"], c["front"]), default=None)
        if best and _likeness(card["front"], best["front"]) >= 0.72:
            pairs.append((card, best))
            left.remove(card)
            right.remove(best)
    return pairs, left, right


def _plain(text: Any) -> str:
    return re.sub(r"\s+", " ", re.sub(r"(?m)^\s*(#{1,6}|[-*>]|\d+\.)\s+|\*\*|__|`", " ", str(text or ""))).strip()


def _lines(text: str) -> list[str]:
    out = []
    for block in re.split(r"\n\s*\n|\n(?=\s*(?:#|[-*>]\s|\d+\.\s))", text):
        out += [s for s in (_plain(x) for x in sentences(block)) if len(s) > 3]
    return out


def match_sentences(old: str, new: str) -> tuple[list[tuple[str, str]], list[str], list[str]]:
    """``(rewritten, gone, added)`` between two versions of a text."""
    before, after = _lines(old), _lines(new)
    pairs, gone, added = [], [], []
    for op, i1, i2, j1, j2 in SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        left, right = before[i1:i2], after[j1:j2]
        for sentence in list(left):
            best = max(right, key=lambda s: _likeness(sentence, s), default=None)
            if best and _likeness(sentence, best) >= 0.55:
                pairs.append((sentence, best))
                left.remove(sentence)
                right.remove(best)
        gone += left
        added += right
    moved = {normalize_text(s) for s in after}
    return pairs, [s for s in gone if normalize_text(s) not in moved], added


_TOKEN = re.compile(r"\w+(?:[.,:/-]\w+)*%?|[^\w\s]")
_SMALL = frozenset("que del los las una uno con por para como más pero the and for with from that this are was were has have".split())


def spans(old: str, new: str) -> list[tuple[str, str]]:
    """The words that went out of a sentence, each with what came in."""
    a, b = list(_TOKEN.finditer(old)), list(_TOKEN.finditer(new))
    out = []
    for op, i1, i2, j1, j2 in SequenceMatcher(None, [m[0].lower() for m in a], [m[0].lower() for m in b], autojunk=False).get_opcodes():
        if op == "replace":
            out.append((old[a[i1].start():a[i2 - 1].end()], new[b[j1].start():b[j2 - 1].end()]))
    return out


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"\w{4,}|\d+", normalize_text(text)) if w not in _SMALL}


def _telling(value: str) -> bool:
    return bool(re.search(r"\d", value)) or any(len(w) > 3 and w.lower() not in _SMALL for w in re.findall(r"\w+", value))


def _swap(text: str, old: str, new: str) -> str:
    return re.sub(rf"(?<!\w){re.escape(old)}(?!\w)", lambda _: new, text)


def _filled(question: dict) -> str:
    accepted = {b.get("id"): (b.get("accepted") or [""])[0] for b in question.get("blanks") or []}
    return re.sub(r"\{\{([^}]+)\}\}", lambda m: accepted.get(m[1], m[1]), question.get("clozeText") or "")


def _everything(question: dict) -> str:
    return " ".join([str(question.get(f) or "") for f in TEXT_FIELDS if f != "clozeText"] + [_filled(question)]
                    + [str(o.get("text") or "") for o in question.get("options") or []])


def rewrite(question: dict, pairs: Iterable[tuple[str, str]]) -> tuple[dict, list[str]]:
    """The fields of a question that a rewritten sentence changes, and those sentences as they are now."""
    now, why = {k: question.get(k) for k in (*TEXT_FIELDS, "options", "blanks", "keywords")}, []
    for old, new in pairs:
        said, touched = _words(old), False
        about = len(said & _words(_everything({**question, **now}))) / max(1, len(said))
        for field in TEXT_FIELDS:
            value = now.get(field)
            if value and field != "clozeText" and old in _plain(value):
                now[field], touched = (_plain(value).replace(old, new) if value.count(old) == 0 else value.replace(old, new)), True
        if touched or about < 0.5:
            if touched:
                why.append(new)
            continue
        for a, b in spans(old, new):
            if not _telling(a):
                continue
            for field in TEXT_FIELDS:
                if now.get(field):
                    value = _swap(now[field], a, b)
                    touched, now[field] = touched or value != now[field], value
            for name, key in (("options", "text"), ("blanks", "accepted")):
                fresh = []
                for item in now.get(name) or []:
                    kept = item.get(key)
                    value = [_swap(str(x), a, b) for x in kept] if isinstance(kept, list) else _swap(str(kept or ""), a, b)
                    touched = touched or value != kept
                    fresh.append({**item, key: value})
                if fresh:
                    now[name] = fresh
            if now.get("keywords"):
                value = [_swap(k, a, b) for k in now["keywords"]]
                touched, now["keywords"] = touched or value != now["keywords"], value
        if touched:
            why.append(new)
    return {k: v for k, v in now.items() if v != question.get(k)}, why


# ---------- the proposal ----------

def _table_changes(services: Any, subject: dict, record: dict, cards: list[dict]) -> tuple[list[dict], dict[str, str]]:
    pairs, gone, added = match_cards(record["base"], cards)
    ids, changes, where = record["questions"], [], {}
    name = record["title"]
    for old, new in pairs:
        ident = ids.get(normalize_text(old["front"]))
        question = ident and services.store.get("question", ident)
        if not question:
            continue
        where[normalize_text(new["front"])] = ident
        if old["front"] != new["front"] and question.get("prompt") != new["front"]:
            changes.append({"path": f"questions/{ident}/prompt", "after": new["front"], "reason": f"En «{name}» se pregunta así ahora"})
        if old["back"] != new["back"] and question.get("modelAnswer") != new["back"]:
            edited = question.get("modelAnswer") != old["back"]
            changes.append({"path": f"questions/{ident}/modelAnswer", "after": new["back"],
                            "reason": f"En «{name}» pone ahora otra cosa" + (". Tú la habías cambiado" if edited else "")})
    for old in gone:
        ident = ids.get(normalize_text(old["front"]))
        if ident and services.store.get("question", ident):
            changes.append({"op": "delete", "path": f"questions/{ident}", "reason": f"Ya no está en «{name}»"})
            where[normalize_text(old["front"])] = ident
    topics = {normalize_text(t["title"]): t["id"] for t in bank.list_topics(services, subject["id"])}
    for card in added:
        topic = card.get("topic") or "Tarjetas"
        if normalize_text(topic) not in topics:
            topics[normalize_text(topic)] = made = bank.new_id()
            changes.append({"op": "insert", "path": f"topics/{made}", "after": {"title": topic, "order": len(topics)}, "reason": f"Tema nuevo en «{name}»"})
        ident = bank.new_id()
        where[normalize_text(card["front"])] = ident
        changes.append({"op": "insert", "path": f"questions/{ident}", "reason": f"Fila nueva en «{name}»", "after": {
            "type": "DESARROLLO", "topicId": topics[normalize_text(topic)], "prompt": card["front"], "modelAnswer": card["back"],
            **({"tags": card["tags"]} if card.get("tags") else {}), "sourceRef": record["uri"]}})
    return changes, where


def _text_changes(services: Any, subject: dict, record: dict, text: str) -> tuple[list[dict], list[str]]:
    from . import lessons

    pairs, gone, added = match_sentences(record["base"], text)
    name, changes, ids = record["title"], [], list(record["questions"])
    lost = [normalize_text(s) for s in gone]
    topic = record["topic"]
    for ident in record["questions"]:
        question = services.store.get("question", ident)
        if not question:
            continue
        topic = topic or question.get("topicId") or ""
        fields, why = rewrite(question, pairs)
        reason = f"«{why[0]}»" if why else ""
        changes += [{"path": f"questions/{ident}/{field}", "after": value, "reason": reason} for field, value in fields.items()]
        answer = normalize_text(_plain(question.get("modelAnswer") or _filled(question)))
        if not fields and answer and any(s and (s in answer or answer in s) for s in lost) and answer not in normalize_text(_plain(text)):
            changes.append({"op": "delete", "path": f"questions/{ident}", "reason": f"«{name}» ya no lo dice"})
    if added and len(" ".join(added)) >= 40:
        language = lessons.detect_language(text)
        _, concepts, _ = lessons.build_outline(services, "\n\n".join(added), name, language, 10, False, name)
        have = {normalize_text(q.get("prompt") or "") for q in services.store.list("question", subject["id"])}
        for concept in concepts[:MAX_NEW]:
            draft = bank.clean_question_input(concept["question"])
            if normalize_text(draft.get("prompt") or "") in have:
                continue
            ident = bank.new_id()
            ids.append(ident)
            changes.append({"op": "insert", "path": f"questions/{ident}", "reason": f"Es nuevo en «{name}»",
                            "after": {**draft, "topicId": topic, "sourceRef": record["uri"]}})
    return changes, ids


def _app_name(uri: str) -> str:
    ref = fm.parse_uri(uri)
    return ref.app if ref and ref.app != "hypatia" else ""


def check(services: Any, proposals: Any, subject: dict, record: dict) -> dict:
    """Look at one original again. Opens (or replaces) its proposal when it says something else. Returns the record, saved."""
    sid = subject["id"]
    open_one = None
    if record.get("proposal"):
        try:
            open_one = proposals.get(record["proposal"], check=False)
        except Exception:  # noqa: BLE001 - a proposal somebody threw away is a decided one
            open_one = None
        if not open_one or not (open_one.get("counts") or {}).get("pending"):
            # Everything was kept or discarded: what the original said then is the new starting point.
            record = {**record, "base": record.pop("next", record["base"]), "questions": record.pop("nextQuestions", record["questions"]), "proposal": None}
            open_one = None
            if record["state"] == "changed":
                record["state"] = "ok"
    try:
        now = read_original(services, record)
    except Away:
        record = {**record, "away": True, "checked": time.time()}
        _save(services, sid, record)
        return record
    except (Gone, ValueError):
        record = {**record, "state": "gone", "away": False, "checked": time.time()}
        _save(services, sid, record)
        return record
    record = {**record, "away": False, "checked": time.time(), **({"state": "ok"} if record["state"] == "gone" else {})}
    seen = _digest(now)
    if seen != record["seen"]:
        changes, questions = (_table_changes if record["how"] == "table" else _text_changes)(services, subject, record, now)
        if open_one:
            proposals.withdraw(open_one["id"])
        record = {**record, "seen": seen, "changedAt": services.now_iso(), "proposal": None}
        if changes:
            title = record["title"]
            made = proposals.open(f"hoard://hypatia/subject/{sid}", f"«{title}» ha cambiado", agent=_app_name(record["uri"]), changes=changes)
            proposals.ready(made["id"], _summary(changes))
            record = {**record, "state": "changed", "proposal": made["id"], "next": now, "nextQuestions": questions}
        else:
            record = {**record, "state": "ok", "base": now, "questions": questions}
    _save(services, sid, record)
    return record


def _summary(changes: list[dict]) -> str:
    edited = len({c["path"].split("/")[1] for c in changes if "op" not in c})
    counts = [(edited, "por corregir", "por corregir"), (sum(c.get("op") == "delete" for c in changes), "que sobra", "que sobran"),
              (sum(c.get("op") == "insert" and c["path"].startswith("questions/") for c in changes), "nueva", "nuevas")]
    return ", ".join(f"{n} {one if n == 1 else many}" for n, one, many in counts if n)


def public(record: dict, ids: bool = False) -> dict:
    ref, own = fm.parse_uri(record["uri"]), record["questions"]
    return {"uri": record["uri"], "title": record["title"], "app": ref.app if ref else "", "how": record["how"], "questions": len(record["questions"]),
            "state": "away" if record.get("away") else record["state"], "proposal": record.get("proposal"),
            "checked": fm.iso(record["checked"]), "changed": record.get("changedAt"), "added": record["addedAt"],
            **({"questionIds": list(own.values() if isinstance(own, dict) else own)} if ids else {})}


def check_all(services: Any, proposals: Any, subject_id: str | None = None, uri: str | None = None, *, older_than: float = 0,
              ids: bool = False) -> list[dict]:
    """Look again at the originals of one subject, or of every subject."""
    out = []
    with _checking:
        for subject in services.store.list("subject"):
            if subject_id and subject["id"] != subject_id:
                continue
            for record in of(services, subject["id"]):
                if uri and record["uri"] != uri:
                    continue
                if older_than and time.time() - record["checked"] < older_than:
                    continue
                out.append({"subject": {"id": subject["id"], "name": subject["name"]}, **public(check(services, proposals, subject, record), ids)})
    return out


def check_later(services: Any, proposals: Any, done: Callable[[], Any] | None = None) -> bool:
    """When the app opens: look, without making anyone wait, at what has not been looked at for a while."""
    due = any(time.time() - r["checked"] > EVERY_S for s in services.store.list("subject") for r in of(services, s["id"]))
    if not due or _checking.locked():
        return False
    threading.Thread(target=lambda: check_all(services, proposals, older_than=EVERY_S), name="origins", daemon=True).start()
    return True
