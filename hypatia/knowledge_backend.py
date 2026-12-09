"""The knowledge backend setting, changeable while the app runs.

Precedence: HYPATIA_KNOWLEDGE_BACKEND (when set to a valid value) wins; otherwise the value saved in the
database (`kv` key `knowledgeBackend`, set through PUT /api/settings/knowledge-backend or the
`knowledge_backend` agent tool); otherwise `local`. The effective value lives on the process config
(`config.knowledge_backend`), which the library search reads on every call, so a change applies to the
next search without a restart. The saved value never travels with the PWA sync.
"""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field

from .config import KNOWLEDGE_BACKENDS

KV_KEY = "knowledgeBackend"


def normalise(value: Any) -> str:
    """The canonical value, or ValueError naming the accepted ones."""
    text = str(value if value is not None else "").strip().lower()
    if text not in KNOWLEDGE_BACKENDS:
        raise ValueError(f"Unknown knowledge backend {str(value)!r}: use one of {', '.join(KNOWLEDGE_BACKENDS)}.")
    return text


def saved(services: Any) -> Optional[str]:
    """The value saved in the database, or None (missing or not one of the three)."""
    try:
        raw = services.store.kv_get(KV_KEY)
    except Exception:  # noqa: BLE001 - a broken read means "nothing saved"
        return None
    try:
        return normalise(raw) if raw is not None else None
    except ValueError:
        return None


def apply_saved(services: Any) -> None:
    """At start-up: unless the environment decided, use the saved value."""
    config = services.config
    if getattr(config, "knowledge_backend_source", "default") == "env":
        return
    value = saved(services)
    if value is not None:
        config.knowledge_backend = value
        config.knowledge_backend_source = "setting"


def state(services: Any) -> dict[str, Any]:
    from .mopple_shadow import effective_backend

    config = services.config
    backend = getattr(config, "knowledge_backend", "local")
    source = getattr(config, "knowledge_backend_source", "default")
    out = {"backend": backend, "effectiveBackend": effective_backend(backend), "source": source,
           "saved": saved(services), "accepted": list(KNOWLEDGE_BACKENDS)}
    if source == "env":
        out["note"] = "HYPATIA_KNOWLEDGE_BACKEND is set and wins over the saved value until it is removed"
    return out


def set_backend(services: Any, value: Any) -> dict[str, Any]:
    """Validate, save and (unless the environment decides) apply at once. Invalid -> ValueError, nothing changed."""
    backend = normalise(value)
    services.store.kv_set(KV_KEY, backend)
    config = services.config
    if getattr(config, "knowledge_backend_source", "default") != "env":
        config.knowledge_backend = backend
        config.knowledge_backend_source = "setting"
    return state(services)


class KnowledgeBackendArgs(BaseModel):
    backend: Optional[str] = Field(None, description="local, shadow or mopple to change it; omit to only read it.")


def run_tool(services: Any, args: KnowledgeBackendArgs) -> dict[str, Any]:
    return state(services) if args.backend is None else set_backend(services, args.backend)


__all__ = ["KV_KEY", "normalise", "saved", "apply_saved", "state", "set_backend", "KnowledgeBackendArgs", "run_tool"]