"""Process-level configuration read from the environment (never from the DB; the saved knowledge backend
is applied over it at start-up by knowledge_backend.apply_saved)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from .hoard_link.guard import parse_allowed_hosts

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PORT = 5187
KNOWLEDGE_BACKENDS = ("local", "shadow", "mopple")


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass
class Config:
    """Everything the process needs before the database exists."""

    data_dir: Path = field(default_factory=lambda: REPO_ROOT / "data")
    port: int = DEFAULT_PORT
    port_strict: bool = False
    allowed_hosts: tuple[str, ...] = ()  # extra Host values (exact or *.suffix) besides localhost
    data_dir_configured: bool = False
    resources_dir: Path = field(default_factory=lambda: REPO_ROOT / "resources")
    dist_dir: Path = field(default_factory=lambda: REPO_ROOT / "dist-hoard")
    knowledge_backend: str = "local"  # where library search is answered: local | shadow | mopple (see mopple_shadow.py)
    knowledge_backend_invalid: str = ""  # the rejected value when HYPATIA_KNOWLEDGE_BACKEND was not one of the three
    knowledge_backend_source: str = "default"  # env | setting | default (see knowledge_backend.py)

    @property
    def db_path(self) -> Path:
        return self.data_dir / "hypatia-hoard.db"

    @property
    def token_path(self) -> Path:
        return self.data_dir / "mcp-token"

    @property
    def url_path(self) -> Path:
        """data/url: where this instance listens, for the MCP bridge and the other Hoards."""
        return self.data_dir / "url"

    @classmethod
    def from_env(cls) -> "Config":
        raw_dir = _env("HYPATIA_DATA_DIR")
        port_raw = _env("HYPATIA_PORT") or _env("PORT") or str(DEFAULT_PORT)
        try:
            port = int(port_raw)
        except ValueError:
            port = DEFAULT_PORT
        if not 1 <= port <= 65535:
            port = DEFAULT_PORT
        resources = _env("HYPATIA_RESOURCES_DIR")
        raw_backend = _env("HYPATIA_KNOWLEDGE_BACKEND").lower()
        backend = raw_backend or "local"
        invalid = "" if backend in KNOWLEDGE_BACKENDS else backend
        return cls(
            data_dir=Path(raw_dir).expanduser() if raw_dir else REPO_ROOT / "data",
            port=port,
            port_strict=_env("PORT_STRICT") == "1",
            allowed_hosts=parse_allowed_hosts(_env("HYPATIA_ALLOWED_HOSTS")),
            data_dir_configured=bool(raw_dir),
            resources_dir=Path(resources).expanduser() if resources else REPO_ROOT / "resources",
            knowledge_backend=invalid and "local" or backend,
            knowledge_backend_invalid=invalid,
            knowledge_backend_source="env" if raw_backend and not invalid else "default",
        )
