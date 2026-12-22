"""Thin sync wrappers over Hoard Link for the notebook, plus tolerant JSON parsing.

Every model call opens its own `services.link()` (an async context manager) and
runs through `services.run_async`, so callers stay synchronous (worker thread,
FastAPI sync endpoints, tools). A missing or failing model is reported as
`NoModel`, which every feature turns into a degraded answer (material + note).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Callable, Optional

from ..hoard_link import Unavailable, fam_embed

NO_LLM_NOTE = (
    "No hay ningún modelo local disponible (llm). Se devuelven los pasajes/material para que el "
    "asistente redacte la respuesta él mismo, citando con [n]."
)


class NoModel(Exception):
    """No model resolved for a capability, or the resolved backend failed."""

    def __init__(self, capability: str, detail: str):
        self.capability = capability
        self.detail = detail
        super().__init__(f"{capability}: {detail}")

    def note(self) -> str:
        if self.capability == "llm":
            return f"{NO_LLM_NOTE} ({self.detail})"
        return f"Capacidad '{self.capability}' no disponible: {self.detail}"


@dataclass
class Reply:
    text: str
    model: Optional[str]


def _wrap(capability: str, exc: BaseException) -> NoModel:
    return NoModel(capability, str(exc) or exc.__class__.__name__)


def chat(services: Any, messages: list[dict[str, Any]], *, max_tokens: int = 2048,
         temperature: float = 0.3, json_mode: bool = False, effort: Optional[str] = None) -> Reply:
    kwargs: dict[str, Any] = {"max_tokens": max_tokens, "temperature": temperature, "effort": effort}
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    async def run() -> Any:
        from ..ai import link_chat  # long timeout + the call's reasoning level for a resident llama.cpp

        async with services.link() as link:
            return await link_chat(link, messages, **kwargs)

    try:
        result = services.run_async(run())
    except Exception as exc:  # noqa: BLE001 - Unavailable, BackendError, transport errors
        raise _wrap("llm", exc) from exc
    return Reply(text=(getattr(result, "text", "") or "").strip(), model=getattr(result, "model", None))


# Kinds of failure that mean "the family embedder is not there": only these send an embedding to Hypatia's own Link.
_NOBODY = frozenset({"hub_down", "app_down", "app_missing", "tool_missing"})


_STOPPED = frozenset({"hub_down", "app_down"})  # ...and these, that it will be back


def _borges_missing(res: dict[str, Any]) -> bool:
    return str(res.get("kind") or "") in _NOBODY or "embeddings_disabled" in str(res.get("error") or "")


def _link_embed(services: Any, batches: list[list[str]]) -> tuple[Optional[str], list[list[list[float]]]]:
    async def run() -> Any:
        async with services.link() as link:
            res = await link.resolve("embeddings")
            if not getattr(res, "resolved", False):
                raise Unavailable("embeddings", [str(getattr(res, "reason", "unresolved"))])
            out = []
            for batch in batches:
                out.append(list(await link.embed(batch)))
            return getattr(res, "model", None), out

    return services.run_async(run())


def embed(services: Any, batches: list[list[str]], *, kind: str = "document",
          own_model: Optional[Callable[[], bool]] = None) -> tuple[Optional[str], list[list[list[float]]]]:
    """Embed several batches: (model, [vectors per batch]). Raises NoModel.

    The family's embedder (through the hub) answers first; only when nobody there answers
    does Hypatia's own Hoard Link embedding backend do it. The two are different models, so the model name
    returned is the one that really made the vectors and is stored next to them. ``own_model`` is asked when the
    family's is only stopped (not absent): False waits for it instead of mixing two models."""
    flat = [t for batch in batches for t in batch]
    if not flat:
        return None, [[] for _ in batches]
    try:
        got = fam_embed.embed_texts(flat, kind=kind, local_fallback=False)
    except Exception as exc:  # noqa: BLE001 - the client never raises; belt and braces
        got = {"ok": False, "kind": "client_error", "error": str(exc)}
    if got.get("ok"):
        vectors = got["vectors"]
        out, at = [], 0
        for batch in batches:
            out.append(vectors[at:at + len(batch)])
            at += len(batch)
        return got.get("model") or None, out
    if not _borges_missing(got):
        raise NoModel("embeddings", str(got.get("error") or "El motor de vectores no pudo calcular los vectores"))
    if own_model is not None and str(got.get("kind") or "") in _STOPPED and not own_model():
        raise NoModel("embeddings", "El motor de vectores de la familia está parado")
    try:
        return _link_embed(services, batches)
    except Exception as exc:  # noqa: BLE001 - Unavailable, BackendError, transport errors
        raise _wrap("embeddings", exc) from exc


def embed_query(services: Any, text: str, *, model: Optional[str] = None) -> tuple[Optional[str], list[float]]:
    """(model, vector) of one search query. ``model`` is the model of the stored vectors. The family memory, the
    family embedder and this app's Link are tried in that order; one that is not there rests for a minute, and
    vectors are cached (see query_embed.py). Raises NoModel. Documents still go through :func:`embed`."""
    from . import query_embed

    return query_embed.embed_query(services, text, want=model)


def embedding_model(services: Any) -> Optional[str]:
    """The model the next `embed` call would use (None when nothing embeds). Cheap: no text is embedded."""
    status = fam_embed.status(timeout_s=5.0)
    if status.get("ok") and str(status.get("state") or "ready") != "disabled" and status.get("model"):
        return str(status["model"])
    if status.get("ok") is False and not _borges_missing(status):
        return None
    ok, model, _reason = resolve(services, "embeddings")
    return model if ok else None


def resolve(services: Any, capability: str) -> tuple[bool, Optional[str], str]:
    """(resolved, model, reason). Never raises."""

    async def run() -> Any:
        async with services.link() as link:
            return await link.resolve(capability)

    try:
        res = services.run_async(run())
    except Exception as exc:  # noqa: BLE001 - resolution must never break a feature
        return False, None, str(exc) or exc.__class__.__name__
    return bool(getattr(res, "resolved", False)), getattr(res, "model", None), str(getattr(res, "reason", ""))


def tts_many(services: Any, pieces: list[tuple[str, Optional[str]]]) -> list[bytes]:
    """Synthesize several (text, voice) pieces. Hoard Link's `tts` when it resolves
    (explicit config or Faustus); otherwise Prospero's Hoard, the family's voice
    studio. Raises NoModel when neither is available."""

    async def resolved() -> bool:
        async with services.link() as link:
            return bool(getattr(await link.resolve("tts"), "resolved", False))

    try:
        use_link = services.run_async(resolved())
    except Exception:  # noqa: BLE001 - resolution must not break the podcast
        use_link = False
    if use_link:
        async def run() -> list[bytes]:
            out: list[bytes] = []
            async with services.link() as link:
                for text, voice in pieces:
                    out.append(await link.tts(text, None if voice in ("@A", "@B") else voice))
            return out

        try:
            return services.run_async(run())
        except Exception as exc:  # noqa: BLE001 - Unavailable, BackendError, transport errors
            raise _wrap("tts", exc) from exc

    from .. import voice

    if not voice.prospero_available():
        raise NoModel("tts", "ni Hoard Link resuelve tts ni Prospero's Hoard responde a través del hub")
    engine, (va, vb) = voice.podcast_settings(services.config.data_dir)
    out: list[bytes] = []
    for text, ref in pieces:
        ref = va if ref in (None, "@A") else vb if ref == "@B" else ref
        try:
            out.append(voice.speak(text, ref, engine))
        except voice.VoiceError as exc:
            if ref and ref != va:  # second voice not downloaded in Prospero: fall back to the first
                try:
                    out.append(voice.speak(text, va, engine))
                    continue
                except voice.VoiceError:
                    pass
            raise NoModel("tts", str(exc)) from exc
    return out


# ---------------------------------------------------------------- JSON parsing

_FENCE_RE = re.compile(r"```(?:json|JSON)?\s*(.*?)```", re.DOTALL)


def parse_json(text: str) -> Any:
    """Parse a model's JSON reply tolerantly; returns None when nothing parses.

    Strips ``` fences, then tries the whole text, then the span from the first
    `[` or `{` to its matching last bracket, trimming trailing garbage.
    """
    if not text:
        return None
    candidates: list[str] = []
    m = _FENCE_RE.search(text)
    if m:
        candidates.append(m.group(1).strip())
    candidates.append(text.strip())
    for cand in candidates:
        try:
            return json.loads(cand)
        except ValueError:
            pass
        starts = [i for i in (cand.find("["), cand.find("{")) if i >= 0]
        if not starts:
            continue
        start = min(starts)
        closer = "]" if cand[start] == "[" else "}"
        end = cand.rfind(closer)
        while end > start:
            try:
                return json.loads(cand[start:end + 1])
            except ValueError:
                end = cand.rfind(closer, start, end)
        decoder = json.JSONDecoder()
        try:
            obj, _ = decoder.raw_decode(cand[start:])
            return obj
        except ValueError:
            continue
    return None
